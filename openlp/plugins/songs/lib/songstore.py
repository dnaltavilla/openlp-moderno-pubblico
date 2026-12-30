# -*- coding: utf-8 -*-

##########################################################################
# OpenLP - Open Source Lyrics Projection                                 #
# ---------------------------------------------------------------------- #
# Copyright (c) 2008 OpenLP Developers                                   #
# ---------------------------------------------------------------------- #
# This program is free software: you can redistribute it and/or modify   #
# it under the terms of the GNU General Public License as published by   #
# the Free Software Foundation, either version 3 of the License, or      #
# (at your option) any later version.                                    #
#                                                                        #
# This program is distributed in the hope that it will be useful,        #
# but WITHOUT ANY WARRANTY; without even the implied warranty of         #
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the          #
# GNU General Public License for more details.                           #
#                                                                        #
# You should have received a copy of the GNU General Public License      #
# along with this program.  If not, see <https://www.gnu.org/licenses/>. #
##########################################################################

"""
The :mod:`~openlp.plugins.songs.lib.songstore` module reads and saves whole songs as plain data. It is shared by the
features which create songs outside of the song editor: the remote, the text import and the web browser.
"""
import hashlib
import json
import logging

from sqlalchemy.exc import SQLAlchemyError

from openlp.core.common.registry import Registry
from openlp.plugins.songs.lib import VerseType, clean_song
from openlp.plugins.songs.lib.db import Author, AuthorType, Song, SongBook
from openlp.plugins.songs.lib.openlyricsxml import SongXML

log = logging.getLogger(__name__)

TEXT_FIELDS = {'title': 255, 'alternate_title': 255, 'copyright': 255, 'ccli_number': 64, 'comments': 10000,
               'verse_order': 128}
MAX_VERSES = 200
MAX_VERSE_LENGTH = 20000


class SongValidationError(Exception):
    """
    The data of the song is not valid. The errors are a dictionary of field names and error codes.
    """
    def __init__(self, errors):
        super().__init__(', '.join(f'{name}: {code}' for name, code in errors.items()))
        self.errors = errors


class SongConflictError(Exception):
    """
    The song cannot be saved without overwriting something. The reason is "changed" or "duplicate".
    """
    def __init__(self, reason, song_id=None):
        super().__init__(reason)
        self.reason = reason
        self.song_id = song_id


class SongNotFoundError(Exception):
    """
    There is no such song
    """


class SongSaveError(Exception):
    """
    The database refused the song
    """


def song_to_dict(song):
    """
    Convert a song to plain data

    :param song: The song
    :return: A dictionary. The "revision" changes whenever something in the song that can be edited here changes.
    """
    data = {name: getattr(song, name) or '' for name in TEXT_FIELDS}
    data['authors'] = [author.display_name for author in song.authors]
    data['verses'] = [{'type': attributes['type'][0].lower(), 'number': attributes['label'], 'text': text,
                       'lang': attributes.get('lang', '')}
                      for attributes, text in SongXML().get_verses(song.lyrics)]
    data['revision'] = hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()
    data['id'] = song.id
    return data


def _is_storable(text):
    """
    Check that a text can be stored in the XML of a song
    """
    return all(char in '\t\n\r' or 0x20 <= ord(char) < 0xD800 or 0xE000 <= ord(char) < 0xFFFE or ord(char) > 0xFFFF
               for char in text)


def _validate_verses(verses, are_tags_valid):
    """
    Check the verses

    :return: A tuple with the cleaned verses and an error code
    """
    if not isinstance(verses, list) or not verses:
        return [], 'required'
    if len(verses) > MAX_VERSES:
        return [], 'too-long'
    cleaned = []
    for verse in verses:
        if not isinstance(verse, dict) or not isinstance(verse.get('text'), str) or \
                not isinstance(verse.get('lang') or '', str):
            return [], 'invalid'
        tag, number = verse.get('type'), str(verse.get('number', ''))
        if tag not in VerseType.tags or not (number.isascii() and number.isalnum()) or len(number) > 4:
            return [], 'invalid'
        text = verse['text'].replace('\r\n', '\n').strip('\n')
        if not text.strip():
            return [], 'empty-verse'
        if len(text) > MAX_VERSE_LENGTH:
            return [], 'too-long'
        if not _is_storable(text):
            return [], 'invalid-characters'
        if not are_tags_valid(text):
            return [], 'misplaced-tags'
        cleaned.append((tag, number, text, verse.get('lang') or None))
    # The same verse can be there in more languages
    if len({(tag, number, lang) for tag, number, _, lang in cleaned}) != len(cleaned):
        return [], 'duplicate-verse'
    return cleaned, None


def validate(data, are_tags_valid=lambda text: True):
    """
    Check the data of a song

    :param data: The data, as given by :func:`song_to_dict`. Fields which are missing are not checked.
    :param are_tags_valid: A function which checks the formatting tags of a verse
    :raises SongValidationError: Something is wrong
    :return: The cleaned data
    """
    if not isinstance(data, dict):
        raise SongValidationError({'song': 'invalid'})
    errors = {}
    cleaned = {}
    for name, max_length in TEXT_FIELDS.items():
        if name not in data:
            continue
        value = data[name] if data[name] is not None else ''
        if not isinstance(value, str) or not _is_storable(value):
            errors[name] = 'invalid'
        elif len(value.strip()) > max_length:
            errors[name] = 'too-long'
        else:
            cleaned[name] = value.strip()
    if not cleaned.get('title') and 'title' not in errors:
        errors['title'] = 'required'
    cleaned['verses'], verses_error = _validate_verses(data.get('verses'), are_tags_valid)
    if verses_error:
        errors['verses'] = verses_error
    if 'authors' in data:
        authors = data['authors']
        if not isinstance(authors, list) or not all(isinstance(name, str) and len(name) <= 255 and _is_storable(name)
                                                    for name in authors):
            errors['authors'] = 'invalid'
        else:
            cleaned['authors'] = list(dict.fromkeys(name.strip() for name in authors if name.strip()))
    if 'translators' in data:
        translators = data['translators']
        if not isinstance(translators, list) or not all(isinstance(name, str) and len(name) <= 255 and
                                                        _is_storable(name) for name in translators):
            errors['translators'] = 'invalid'
        else:
            cleaned['translators'] = [name.strip() for name in translators if name.strip()]
    if data.get('songbook'):
        songbook = data['songbook']
        values = [songbook.get('name'), songbook.get('number', '')] if isinstance(songbook, dict) else [None]
        if not all(isinstance(value, str) and len(value) <= 255 and _is_storable(value) for value in values):
            errors['songbook'] = 'invalid'
        elif values[0].strip():
            cleaned['songbook'] = tuple(value.strip() for value in values)
    if 'verse_order' in cleaned and not verses_error:
        cleaned['verse_order'] = cleaned['verse_order'].lower()
        known = {f'{tag}{number}'.lower() for tag, number, _, _ in cleaned['verses']}
        if any(name not in known and f'{name}1' not in known for name in cleaned['verse_order'].split()):
            errors['verse_order'] = 'unknown-verse'
    if errors:
        raise SongValidationError(errors)
    return cleaned


def _update_authors(manager, song, names):
    """
    Set the authors of a song, leaving alone those who are already there together with their type
    """
    for author_song in list(song.authors_songs):
        if author_song.author.display_name not in names:
            song.authors_songs.remove(author_song)
    current_names = [author.display_name for author in song.authors]
    for name in names:
        if name in current_names:
            continue
        song.add_author(_get_author(manager, name))


def _get_author(manager, name):
    """
    Get an author, who is a new one if there is none with this name
    """
    author = manager.get_object_filtered(Author, Author.display_name == name)
    if author is None:
        first_name, _, last_name = name.rpartition(' ')
        author = Author(display_name=name, first_name=first_name, last_name=last_name)
    return author


def _add_details(manager, song, cleaned):
    """
    Add what only the songs of other sources have: the translators and the place in a song book
    """
    for name in cleaned.get('translators', []):
        author = next((author for author in song.authors if author.display_name == name), None)
        song.add_author(author or _get_author(manager, name), AuthorType.Translation)
    if 'songbook' in cleaned:
        name, number = cleaned['songbook']
        songbook = manager.get_object_filtered(SongBook, SongBook.name == name)
        song.add_songbook_entry(songbook or SongBook(name=name, publisher=''), number)


def add_song_details(manager, song_id, details):
    """
    Add what was found later about a song. What is there already stays as it is.

    :param manager: The manager of the songs database
    :param song_id: The id of the song. It is not a problem if it has been deleted.
    :param details: A dictionary with the lists authors, translators, rights and notes
    :raises SongSaveError: The database refused the song
    :return: True if something was added
    """
    song = manager.get_object(Song, song_id)
    if song is None:
        return False
    known = {author_song.author.display_name for author_song in song.authors_songs}
    authors = [name for name in details['authors'] if name not in known]
    translators = [name for name in details['translators']
                   if not any(author_song.author.display_name == name and
                              author_song.author_type == AuthorType.Translation for author_song in song.authors_songs)]
    comments = song.comments or ''
    notes = [note for note in details['notes'] if note not in comments]
    rights = '' if song.copyright else ', '.join(details['rights'])[:255]
    if not (authors or translators or notes or rights):
        return False
    try:
        for name in authors:
            song.add_author(_get_author(manager, name))
        _add_details(manager, song, {'translators': translators})
        song.comments = '\n'.join([*notes, *([comments] if comments else [])])
        if rights:
            song.copyright = rights
        saved = manager.save_object(song)
    except (SQLAlchemyError, ValueError) as error:
        manager.session.rollback()
        log.exception('Could not add the details of a song')
        raise SongSaveError() from error
    if not saved:
        raise SongSaveError()
    song.init_on_load(True)
    Registry().execute('song_changed', song.id)
    return True


def save_song(manager, data, song_id=None, allow_duplicate=False, are_tags_valid=lambda text: True):
    """
    Create or change a song. This has to run in the thread of the user interface, as everything that uses the database.

    :param manager: The manager of the songs database
    :param data: The data of the song. To change a song it has to contain the "revision" the user started from.
    :param song_id: The id of the song to change, or None to create a new one
    :param allow_duplicate: Create the song even if there is already one with the same title
    :param are_tags_valid: A function which checks the formatting tags of a verse
    :raises SongValidationError: Something in the data is wrong
    :raises SongConflictError: Somebody else changed the song, or there is already a song with the same title
    :raises SongNotFoundError: The song to change does not exist
    :raises SongSaveError: The database refused the song
    :return: The saved song
    """
    cleaned = validate(data, are_tags_valid)
    if song_id is None:
        existing = manager.get_object_filtered(Song, Song.title == cleaned['title'])
        if existing is not None and not allow_duplicate:
            raise SongConflictError('duplicate', existing.id)
        song = Song(title='', lyrics='', search_title='', search_lyrics='', verse_order='')
    else:
        song = manager.get_object(Song, song_id)
        if song is None:
            raise SongNotFoundError()
        if data.get('revision') != song_to_dict(song)['revision']:
            raise SongConflictError('changed', song.id)
    try:
        song_xml = SongXML()
        for verse in cleaned['verses']:
            song_xml.add_verse_to_lyrics(*verse)
        for name in TEXT_FIELDS:
            if name in cleaned:
                setattr(song, name, cleaned[name])
        song.lyrics = str(song_xml.extract_xml(), 'utf-8')
        if 'authors' in cleaned:
            _update_authors(manager, song, cleaned['authors'])
        _add_details(manager, song, cleaned)
        clean_song(manager, song)
        saved = manager.save_object(song)
    except (SQLAlchemyError, ValueError) as error:
        manager.session.rollback()
        log.exception('Could not save the song')
        raise SongSaveError() from error
    if not saved:
        raise SongSaveError()
    # The list of songs needs values which are otherwise computed only when a song is loaded
    song.init_on_load(True)
    Registry().execute('song_changed', song.id)
    return song
