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
"""
The versions of a song: the same song with other words, or with the verses in another order. Every version is a complete
song, so it can be edited, searched and shown like all the others. What keeps them together is the ``version_group``.
"""
import json
import re
import uuid
from collections import Counter, namedtuple
from functools import lru_cache
from shutil import copyfile

from sqlalchemy.orm import object_session

from openlp.core.common.applocation import AppLocation
from openlp.core.common.i18n import translate
from openlp.core.common.path import create_paths
from openlp.core.common.registry import Registry
from openlp.plugins.songs.lib.db import MediaFile, Song, SongBook, SongBookEntry
from openlp.plugins.songs.lib.hiddenbooks import get_hidden_songs
from openlp.plugins.songs.lib.innari import get_linked_song_id

# What is copied into a new version. The title stays the same, as it is the same song.
COPIED_FIELDS = ('title', 'alternate_title', 'lyrics', 'verse_order', 'copyright', 'comments', 'ccli_number',
                 'theme_name', 'search_title', 'search_lyrics')


# What is needed to know about a version without reading the whole song. The number is the one on Innari.it or None, and
# the books are the names of the song books and the numbers in them.
Version = namedtuple('Version', 'id version_name is_default_version label title number books')
# A song book needs as many songs before the same number for most of them tells that it has no numbers
MIN_NUMBERED_SONGS = 10
# The names which songs got when they were merged. They say nothing about where a version comes from.
AUTOMATIC_NAMES = ('Version {number}', 'Versione {number}', 'Innari.it {number}')


def _get_version_key(version):
    """
    Get the key to sort the versions of a song: the default one first, or else the one without a name

    :param version: A song or what is known about it
    """
    return not version.is_default_version, (version.version_name or '').lower(), version.id


def _find_repeated_numbers(entries):
    """
    Find the song books which give the same number to most of their songs, so that it says nothing

    :param entries: The names of the song books and the numbers in them, for all the songs
    :return: The number for the name of each of these song books
    """
    counters, repeated = {}, {}
    for name, number in entries:
        counters.setdefault(name, Counter())[number] += 1
    for name, counter in counters.items():
        number, count = counter.most_common(1)[0]
        if number and counter.total() >= MIN_NUMBERED_SONGS and count * 2 > counter.total():
            repeated[name] = number
    return repeated


def get_repeated_numbers(session):
    """
    Get the numbers which are not worth being shown

    :param session: The session of the songs database
    :return: The number for the name of each song book which has no real numbers
    """
    return _find_repeated_numbers((name, number) for name, number in session.query(
        SongBook.name, SongBookEntry.entry).join(SongBook, SongBook.id == SongBookEntry.songbook_id))


def get_book_texts(song, repeated):
    """
    Get the song books of a song as they are shown, with the numbers which say something

    :param song: The song
    :param repeated: See get_repeated_numbers
    """
    return [SongBookEntry.get_display_name(
        entry.songbook.name, None if repeated.get(entry.songbook.name) == entry.entry else entry.entry)
        for entry in song.songbook_entries if entry.songbook]


class VersionGroups:
    """
    Knows which songs are versions of each other, so that a list of songs has only one row for all of them. The versions
    are read once, so this is only for one list.
    """
    def __init__(self, manager):
        """
        :param manager: The manager of the songs database
        """
        self.manager = manager
        self.versions = {}
        # The songs which are only in hidden song books are in no list
        self.hidden_songs = get_hidden_songs(manager)
        columns = (Song.id, Song.version_name, Song.is_default_version, Song.version_group, Song.temporary,
                   Song.comments, Song.title)
        found, self.books = {}, {}
        for song_id, name, is_default, group, is_temporary, comments, title in manager.session.query(*columns).filter(
                Song.version_group.isnot(None)):
            if group and not is_temporary and song_id not in self.hidden_songs:
                found.setdefault(group, []).append((song_id, name, is_default, comments, title))
        for song_id, name, entry in manager.session.query(
                SongBookEntry.song_id, SongBook.name, SongBookEntry.entry).join(
                SongBook, SongBook.id == SongBookEntry.songbook_id):
            self.books.setdefault(song_id, []).append((name, entry))
        self.repeated = _find_repeated_numbers(entry for entries in self.books.values() for entry in entries)
        for group, rows in found.items():
            numbers = {song_id: get_linked_song_id(comments) for song_id, _, _, comments, _ in rows}
            labels = _make_labels([(song_id, name, numbers[song_id], [book for book, _ in self.books.get(song_id, ())])
                                   for song_id, name, *_ in rows])
            self.versions[group] = sorted((
                Version(song_id, name, is_default, labels[song_id], title, numbers[song_id],
                        self.books.get(song_id, []))
                for song_id, name, is_default, _, title in rows), key=_get_version_key)
        self.sources = None

    def get(self, song):
        """
        Get all the versions of a song, the default one first

        :param song: The song, or something else which has its id and its group
        :return: A list. It is empty if the song has no other versions.
        """
        versions = self.versions.get(song.version_group, []) if song.version_group else []
        return versions if len(versions) > 1 else []

    def get_books(self, song):
        """
        Get the names of the song books where a song is, and the numbers in them. Of several versions, the one which is
        sent to Innari.it stands for all of them.

        :param song: The song, or one of its versions
        """
        if not self.get(song):
            return self.books.get(song.id, [])
        versions = [version for version in self.get(song) if version.books]
        if len(versions) > 1:
            if self.sources is None:
                self.sources = get_sources()
            source = self.sources.get(song.version_group)
            versions = [version for version in versions if source is not None and version.number == source][:1] or \
                versions
        return list(dict.fromkeys(book for version in versions for book in version.books))

    def describe_books(self, books):
        """
        Get the text for some song books, for example "12 Hymns"

        :param books: Their names and the numbers in them
        """
        return ', '.join(f'{"" if self.repeated.get(name) == number else number or ""} {name}'.strip()
                         for name, number in books)

    def get_default_id(self, song):
        """
        Get the id of the version which stands for all the others

        :param song: One of the versions
        """
        versions = self.get(song)
        return versions[0].id if versions else song.id

    def collapse(self, songs):
        """
        Put the versions of each song together

        :param songs: The songs which were found
        :return: A list of tuples with the default version and all the versions, in the same order as the songs
        """
        rows, used = [], set()
        for song in songs:
            if song.id in self.hidden_songs:
                continue
            song_id = self.get_default_id(song)
            if song_id in used:
                continue
            used.add(song_id)
            default = song if song_id == song.id else self.manager.get_object(Song, song_id)
            rows.append((default or song, self.get(song)))
        return rows


def count_songs(manager):
    """
    Count the songs of the library, without the ones which are only in hidden song books

    :param manager: The manager of the songs database
    :return: A tuple with the number of songs, and the number with all their versions
    """
    hidden_songs = get_hidden_songs(manager)
    groups = [group or song_id for song_id, group, is_temporary in manager.session.query(
        Song.id, Song.version_group, Song.temporary) if not is_temporary and song_id not in hidden_songs]
    return len(set(groups)), len(groups)


def add_version_count(text, versions):
    """
    Add the number of versions to the text of a row

    :param text: The text, without the name of the version
    :param versions: All the versions, or an empty list
    """
    if not versions:
        return text
    return f'{text} \u00b7 ' + translate('SongsPlugin.Versions', '{count} versions').format(count=len(versions))


@lru_cache
def _get_automatic_pattern(translated):
    """
    Get the pattern of the names which the user has not written

    :param translated: The name of a new version in the language of the user
    """
    return re.compile('|'.join(re.escape(name).replace(re.escape('{number}'), r'\d+')
                               for name in (*AUTOMATIC_NAMES, translated)))


def is_automatic_name(name):
    """
    Find out whether the user has not written the name of a version

    :param name: The name
    """
    name = (name or '').strip()
    return not name or _get_automatic_pattern(
        translate('SongsPlugin.Versions', 'Version {number}')).fullmatch(name) is not None


def _make_labels(versions):
    """
    Get the names of all the versions of a song. One which the user has not named says where it comes from.

    :param versions: Tuples with the id, the saved name, the number on Innari.it or None, and the names of the books
    :return: The name for each id
    """
    labels, imported, own = {}, {}, []
    for song_id, name, number, books in sorted(versions, key=lambda version: version[0]):
        if not is_automatic_name(name):
            labels[song_id] = name
        elif number is not None and all(number != other for other, _ in imported.values()):
            imported[song_id] = number, ', '.join(sorted({book.strip() for book in books}, key=str.lower))
        elif number is not None:
            # A copy which was made here
            labels[song_id] = name or translate('SongsPlugin.Versions', 'Original')
        else:
            own.append((song_id, name))
    names = [books for _, books in imported.values()]
    for song_id, (number, books) in imported.items():
        label = translate('SongsPlugin.Versions', 'Imported from {book} \u2013 innari.it').format(book=books) \
            if books else translate('SongsPlugin.Versions', 'Imported from innari.it')
        labels[song_id] = f'{label} ({number})' if names.count(books) > 1 else label
    for index, (song_id, name) in enumerate(own, 1):
        if imported:
            labels[song_id] = f'OpenLP {index}' if len(own) > 1 else 'OpenLP'
        else:
            labels[song_id] = name or translate('SongsPlugin.Versions', 'Original')
    return labels


def get_version_labels(songs):
    """
    Get the names of all the versions of a song for a list

    :param songs: All the versions
    :return: The name for the id of each one
    """
    return _make_labels([(song.id, song.version_name, get_linked_song_id(song.comments),
                          [entry.songbook.name for entry in song.songbook_entries if entry.songbook])
                         for song in songs])


def get_version_label(song):
    """
    Get the name of a version for a list

    :param song: The song, or what VersionGroups knows about it
    """
    if isinstance(song, Version):
        return song.label
    session = object_session(song) if song.version_group else None
    songs = session.query(Song).filter(Song.version_group == song.version_group).all() if session else []
    return get_version_labels([one for one in songs if not one.temporary or one is song] or [song])[song.id]


def get_versions(manager, song):
    """
    Get all the versions of a song, the default one first and then the one without a name

    :param manager: The manager of the songs database
    :param song: One of the versions
    :return: A list of songs. It only has this one if there are no other versions.
    """
    if not song.version_group:
        return [song]
    songs = manager.get_all_objects(Song, Song.version_group == song.version_group)
    return sorted((one for one in songs if not one.temporary), key=_get_version_key)


def get_sources():
    """
    Get the songs of Innari.it which the user has chosen for the groups of versions
    """
    saved = Registry().get('settings').value('songs/innari sources')
    if isinstance(saved, str):
        try:
            saved = json.loads(saved)
        except ValueError:
            saved = {}
    return saved if isinstance(saved, dict) else {}


def set_source_id(song, source_id):
    """
    Choose the song of Innari.it which stands for all the versions

    :param song: One of the versions
    :param source_id: Its number there
    """
    Registry().get('settings').setValue('songs/innari sources',
                                        json.dumps({**get_sources(), song.version_group: source_id}))


def forget_source(group):
    """
    Forget which song of Innari.it stands for some versions which are not together any more

    :param group: Their group
    """
    sources = get_sources()
    if sources.pop(group, None) is not None:
        Registry().get('settings').setValue('songs/innari sources', json.dumps(sources))


def get_source_id(song):
    """
    Get the number of the song of Innari.it which was chosen for all the versions, or None

    :param song: One of the versions
    """
    return get_sources().get(song.version_group)


def get_linked_versions(manager, song):
    """
    Get the versions which come from Innari.it, the default one first

    :param manager: The manager of the songs database
    :param song: One of the versions
    :return: Tuples with the number of the song there and the version. Every number is there only once.
    """
    linked = {}
    for version in get_versions(manager, song):
        number = get_linked_song_id(version.comments)
        if number is not None:
            linked.setdefault(number, version)
    return list(linked.items())


def get_innari_source(manager, song):
    """
    Get the song which is shown on Innari.it while a song is live. A version which is not there is shown with the one
    which is.

    :param manager: The manager of the songs database
    :param song: The song which is live
    :return: A tuple with the number of the song there and the version, or None
    """
    linked = get_linked_versions(manager, song)
    if len(linked) > 1:
        # The user has chosen one, or it is its own one, or else the first one
        for wanted in (get_sources().get(song.version_group), get_linked_song_id(song.comments)):
            for number, version in linked:
                if number == wanted:
                    return number, version
    return linked[0] if linked else None


def set_default_version(manager, song):
    """
    Use a version whenever the user does not choose another one

    :param manager: The manager of the songs database
    :param song: The version
    :return: Was it saved?
    """
    versions = get_versions(manager, song)
    for version in versions:
        version.is_default_version = version.id == song.id
    if not manager.save_objects(versions):
        return False
    number = get_linked_song_id(song.comments)
    if number is not None and len(get_linked_versions(manager, song)) > 1:
        set_source_id(song, number)
    return True


def suggest_name(manager, song):
    """
    Get a name which no other version has

    :param manager: The manager of the songs database
    :param song: One of the versions
    """
    names = {get_version_label(one).lower() for one in get_versions(manager, song)}
    number = len(names) + 1
    while (name := translate('SongsPlugin.Versions', 'Version {number}').format(number=number)).lower() in names:
        number += 1
    return name


def is_name_used(manager, song, name, is_new=False):
    """
    Find out whether another version already has a name

    :param manager: The manager of the songs database
    :param song: One of the versions
    :param name: The name
    :param is_new: The name is for a new version, and not for this one
    """
    return any((one.version_name or '').strip().lower() == name.strip().lower()
               for one in get_versions(manager, song) if is_new or one.id != song.id)


def create_version(manager, song, name):
    """
    Copy a song into a new version of it

    :param manager: The manager of the songs database
    :param song: The song
    :param name: The name of the new version
    :return: The new version, or None if it could not be saved
    """
    if not song.version_group:
        song.version_group = uuid.uuid4().hex
        if not manager.save_object(song):
            return None
    version = Song(**{field: getattr(song, field) for field in COPIED_FIELDS})
    version.version_group = song.version_group
    version.version_name = name.strip()
    version.is_favourite = song.is_favourite
    for author_song in song.authors_songs:
        version.add_author(author_song.author, author_song.author_type)
    for entry in song.songbook_entries:
        version.add_songbook_entry(entry.songbook, entry.entry)
    version.topics = list(song.topics)
    if not manager.save_object(version):
        return None
    if song.media_files:
        # Every song has its own folder, or deleting one version would delete the sound of the others
        folder = AppLocation.get_section_data_path('songs') / 'audio' / str(version.id)
        create_paths(folder)
        for media_file in song.media_files:
            if not media_file.file_path.is_file():
                continue
            path = folder / media_file.file_path.name
            copyfile(media_file.file_path, path)
            version.media_files.append(MediaFile(file_path=path, file_hash=media_file.file_hash, type=media_file.type,
                                                 weight=media_file.weight))
        manager.save_object(version)
    version.init_on_load(True)
    return version


def join_versions(manager, songs):
    """
    Make versions of one song out of songs which are already there. Names which are missing or used twice get a new one.

    :param manager: The manager of the songs database
    :param songs: The songs, the first one is the original one
    :return: Was everything saved?
    """
    group = next((song.version_group for song in songs if song.version_group), None) or uuid.uuid4().hex
    members = {}
    for song in songs:
        members.update((one.id, one) for one in get_versions(manager, song))
    default = next((one for one in members.values() if one.is_default_version), songs[0])
    names, number = set(), 1
    for index, song in enumerate(members.values()):
        name = (song.version_name or '').strip()
        while index and not name or name.lower() in names:
            number += 1
            name = translate('SongsPlugin.Versions', 'Version {number}').format(number=number)
        names.add(name.lower())
        song.version_group, song.version_name = group, name or None
        song.is_default_version = song is default
    return manager.save_objects(list(members.values()))


def separate_version(manager, song):
    """
    Make a song of its own out of a version

    :param manager: The manager of the songs database
    :param song: The version. It keeps its name, so it can still be told apart from the others.
    :return: Was it saved?
    """
    song.version_group = None
    song.is_default_version = False
    return manager.save_object(song)


def link_imported_version(manager, song):
    """
    Put a song which has just been imported together with its other versions. They have the same titles and the same
    authors, and at least one of them has the name of a version. A name which is already there is not a new version.

    :param manager: The manager of the songs database
    :param song: The imported song
    """
    def get_authors(one):
        """Get the names of the authors to compare them"""
        return sorted(author.display_name for author in one.authors)

    others = [other for other in manager.get_all_objects(Song, Song.search_title == song.search_title)
              if other.id != song.id and not other.temporary and get_authors(other) == get_authors(song)]
    others = [other for other in others if other.version_group or other.version_name or song.version_name]
    if not others:
        return
    # Those which already have versions first
    other = sorted(others, key=lambda one: (not one.version_group, one.id))[0]
    if not is_name_used(manager, other, song.version_name or '', True):
        song.version_group = other.version_group = other.version_group or uuid.uuid4().hex
        manager.save_objects([other, song])


def find_version(manager, songs, data):
    """
    Find the version of a song which is in a service

    :param manager: The manager of the songs database
    :param songs: The songs with the right title and the right authors
    :param data: What the service knows about the song
    :return: The song, or None if this version is not in the database
    """
    if not songs:
        return None
    name = data.get('version_name') or ''
    for song in songs:
        if (song.version_name or '') == name:
            return song
    group = data.get('version_group')
    for song in songs:
        # It has got another name in the meantime
        if group and song.version_group == group and song.id == data.get('song_id'):
            return song
    return None if name else songs[0]
