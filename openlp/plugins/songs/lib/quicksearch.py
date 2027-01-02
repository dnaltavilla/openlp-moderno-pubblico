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
The search of the web remote. It is made for a small keyboard in a hurry: a few letters are enough, the accents and the
order of the words do not matter, and what fits best comes first.
"""
import difflib
import re
import unicodedata
from functools import lru_cache

from sqlalchemy.sql import or_

from openlp.plugins.songs.lib import clean_string
from openlp.plugins.songs.lib.db import Author, AuthorSong, Song, SongBook, SongBookEntry
from openlp.plugins.songs.lib.openlyricsxml import SongXML
from openlp.plugins.songs.lib.versions import VersionGroups, get_book_texts, get_version_label

ADDRESS = re.compile(r'https?://\S+')
TAG = re.compile(r'{/?\w+}|\[[^\]]*\]|<[^>]*>')
# From this on two words are the same one with a typing error
SIMILAR = 0.75
MAX_LINE = 90
# The texts of the songs, and how they are compared
_folded = {}


def fold(text):
    """
    Make texts comparable: small letters without accents, apostrophes and punctuation

    :param text: The text
    """
    text = unicodedata.normalize('NFKD', clean_string(text or ''))
    return ''.join(char for char in text if not unicodedata.combining(char)).strip()


def _fold_song(song_id, *texts):
    """
    Get the comparable texts of a song. They are kept, as they are needed again for every letter which is typed.

    :param song_id: The id of the song
    :param texts: Its texts as they are in the database
    """
    old_texts, folded = _folded.get(song_id, (None, None))
    if old_texts != texts:
        folded = [fold(text) for text in texts]
        _folded[song_id] = texts, folded
    return folded


def has_number(text, words):
    """
    Check if a text has these words. A number has to be there as a whole: "443" is not a part of "1443".

    :param text: The text
    :param words: What is searched, in lower case
    """
    start = r'(?<!\d)' if words[:1].isdigit() else ''
    end = r'(?!\d)' if words[-1:].isdigit() else ''
    return re.search(start + re.escape(words) + end, text) is not None


def is_really_found(song, words):
    """
    Check a song which the database has found. It also finds parts of numbers, and the address of the web page from
    which the song comes, whose digits have nothing to do with the number of the song.

    :param song: The song
    :param words: What is searched, in lower case
    """
    if any(has_number((text or '').lower(), words) for text in (song.search_title, song.search_lyrics)):
        return True
    if has_number(ADDRESS.sub(' ', song.comments or '').lower(), words):
        return True
    return any(has_number(f'{first} {second}'.lower(), words) for entry in song.songbook_entries
               for first, second in ((entry.songbook.name, entry.entry), (entry.entry, entry.songbook.name)))


def _get_rank(words, title, other_title, numbers, names, lyrics):
    """
    Find out how well a song fits. The smallest number is the best one.

    :param words: What is searched
    :param title: The title and the name of the version
    :param other_title: The alternate title
    :param numbers: The numbers in the song books
    :param names: The authors and the song books
    :param lyrics: The words of the song
    :return: The rank, or None if it does not fit
    """
    text = ' '.join(words)
    everything = ' '.join([title, other_title, names, *numbers, lyrics])
    # The beginning of a number is enough, as the user could still be typing it
    if not all(re.search(rf'(?<!\d){word}', everything) for word in words if word.isdigit()):
        return None
    for rank, one in enumerate((title, other_title)):
        if one == text:
            return rank
    if text in numbers:
        return 2
    for rank, one in enumerate((title, other_title), 3):
        if one.startswith(text):
            return rank
    for rank, one in enumerate((title, other_title), 5):
        if f' {text}' in f' {one}':
            return rank
    if all(word in f'{title} {other_title}' for word in words):
        return 7
    if f' {text}' in f' {lyrics}':
        return 8
    if all(word in everything for word in words):
        return 9 if any(word in names for word in words) else 10
    return None


def _get_line(song, words, has_to_match):
    """
    Get the line of a song which tells why it was found, or the first one

    :param song: The song
    :param words: What was searched
    :param has_to_match: Look for the best line. Otherwise the first one is enough.
    """
    lines = [line for _, text in SongXML().get_verses(song.lyrics) for line in TAG.sub('', text).split('\n')
             if line.strip()]
    if not lines:
        return ''
    line = lines[0]
    if has_to_match:
        text = ' '.join(words)
        line = max(lines, key=lambda one: (text in fold(one), sum(word in fold(one) for word in words)))
    line = line.strip()
    return line if len(line) <= MAX_LINE else line[:MAX_LINE].rstrip() + '\u2026'


def find_songs(manager, text, max_results):
    """
    Find songs. Without a text these are the favourites and then all the others.

    :param manager: The manager of the songs database
    :param text: What is searched
    :param max_results: How many songs at most
    :return: A list of dictionaries, the best one first. The versions of a song are in the same one.
    """
    words = fold(text).split()
    query = manager.session.query(
        Song.id, Song.title, Song.alternate_title, Song.version_name, Song.search_lyrics, Song.is_favourite
    ).filter(or_(Song.temporary.is_(False), Song.temporary.is_(None)))
    entries, names = {}, {}
    if words:
        for song_id, name in manager.session.query(AuthorSong.song_id, Author.display_name).join(
                Author, Author.id == AuthorSong.author_id):
            names.setdefault(song_id, []).append(name)
        for song_id, name, number in manager.session.query(
                SongBookEntry.song_id, SongBook.name, SongBookEntry.entry).join(SongBook):
            names.setdefault(song_id, []).append(name)
            entries.setdefault(song_id, []).append(number)
    found, titles = [], []
    groups = VersionGroups(manager)
    for song_id, title, other_title, version, lyrics, is_favourite in query.all():
        if song_id in groups.hidden_songs:
            continue
        title, other_title, lyrics, name = _fold_song(
            song_id, f'{title} {version or ""}', other_title, lyrics, ' '.join(names.get(song_id, [])))
        rank = 0 if not words else _get_rank(
            words, title, other_title, [fold(number) for number in entries.get(song_id, [])], name, lyrics)
        titles.append((song_id, f'{title} {other_title}', is_favourite))
        if rank is not None:
            found.append((rank, not is_favourite, title, song_id))
    # A number which nearly fits is the one of another song
    if not found and not any(word.isdigit() for word in words):
        found = _find_similar(titles, words)
        if not found:
            ids = find_similar_ids({song_id: ('', _folded[song_id][1][2]) for song_id, _, _ in titles}, text)
            found = [(21, not is_favourite, title, song_id)
                     for song_id, title, is_favourite in titles if song_id in ids]
    results, used = [], set()
    for rank, _, _, song_id in sorted(found):
        if len(results) == max_results:
            break
        if song_id in used:
            continue
        song = manager.get_object(Song, song_id)
        versions = groups.get(song)
        used.update(version.id for version in versions)
        # The line is the one of the version which was found, but the default one is used
        default = manager.get_object(Song, versions[0].id) if versions else song
        results.append({'id': default.id, 'title': default.title if versions else song.full_title,
                        'versions': [{'id': version.id, 'name': get_version_label(version)} for version in versions],
                        'is_favourite': bool(song.is_favourite),
                        'authors': [author.display_name for author in song.authors],
                        'numbers': get_book_texts(song, groups.repeated),
                        'line': _get_line(song, words, rank >= 8)})
    return results


@lru_cache(maxsize=4)
def _get_vocabulary(texts):
    """
    Get all the words of the songs. They are the same ones for every letter which the user types.

    :param texts: A tuple with the texts of the songs
    """
    vocabulary = set()
    for text in texts:
        vocabulary.update(text.split())
    return vocabulary


@lru_cache(maxsize=12)
def _get_beginnings(texts, size):
    """
    Get the beginnings of the words of the songs, with which a word with a typing error is compared

    :param texts: A tuple with the texts of the songs
    :param size: The length of the word
    :return: A dictionary with the words for each beginning
    """
    # Only the beginning is compared, and a letter can be missing or too much
    beginnings = {}
    for one in _get_vocabulary(texts):
        if len(one) >= size - 2:
            for length in range(size - 1, size + 2):
                beginnings.setdefault(one[:length], set()).add(one)
    return beginnings


@lru_cache(maxsize=256)
def _get_words_like(texts, word):
    """
    Get the words of the songs which could be meant with a word

    :param texts: A tuple with the texts of the songs
    :param word: What is searched
    """
    vocabulary = _get_vocabulary(texts)
    # A number which nearly fits is the one of another song
    if word.isdigit():
        return {word} & vocabulary
    similar = {one for one in vocabulary if one.startswith(word)}
    if not similar and len(word) > 3:
        beginnings = _get_beginnings(texts, len(word))
        close = difflib.get_close_matches(word, beginnings, n=8, cutoff=SIMILAR)
        similar = set().union(*(beginnings[one] for one in close))
    return similar


def _get_similar_words(words, texts):
    """
    Get the words of the songs which could be meant. The last letters can be missing, as the user could still be typing.

    :param words: What is searched
    :param texts: The texts of the songs
    :return: For every word a set with the words of the songs, or None if there is nothing like it
    """
    texts, result = tuple(texts), []
    for word in words:
        similar = _get_words_like(texts, word)
        if not similar:
            return None
        result.append(similar)
    return result


def _has_near_words(text, wanted):
    """
    Check if a text has all the words near to each other, in any order

    :param text: The text
    :param wanted: The words which are possible for each one, from _get_similar_words
    """
    words = text.split()
    everything = set().union(*wanted)
    places = [index for index, word in enumerate(words) if word in everything]
    size = 2 * len(wanted) + 2
    for start in places:
        part = words[start:start + size]
        if all(any(word in similar for word in part) for similar in wanted):
            return True
    return False


def find_similar_ids(texts, text):
    """
    Find the songs which have nearly these words: in another order, with other accents or with typing errors. It is for
    what is not found as it was written.

    :param texts: A dictionary with the titles and the words of every song, folded, by its id
    :param text: What is searched
    :return: The ids
    """
    words = fold(text).split()
    result = []
    if not any(len(word) > 2 and not word.isdigit() for word in words):
        return result
    for part in (0, 1):
        wanted = _get_similar_words(words, [song_texts[part] for song_texts in texts.values()])
        if wanted:
            result.extend(song_id for song_id, song_texts in texts.items()
                          if _has_near_words(song_texts[part], wanted))
    return list(dict.fromkeys(result))


def _get_library_texts(manager, has_titles, has_lyrics, *filter_clauses):
    """
    Get the titles and the words of the songs, folded, by their ids. The parameters are the ones of find_similar_songs.
    """
    query = manager.session.query(Song.id, Song.title, Song.alternate_title, Song.search_lyrics).filter(
        or_(Song.temporary.is_(False), Song.temporary.is_(None)), *filter_clauses)
    texts = {}
    for song_id, title, other_title, lyrics in query.all():
        title, other_title, lyrics = _fold_song(('library', song_id), title, other_title, lyrics)
        # The mark between the titles keeps a search from finding the end of one and the beginning of the other
        texts[song_id] = (f'{title} @ {other_title}' if has_titles else '', lyrics if has_lyrics else '')
    return texts


def _get_songs(manager, ids):
    """
    Get songs in the order of their ids. One by one it takes much longer.
    """
    songs = {song.id: song for song in manager.session.query(Song).filter(Song.id.in_(ids))} if ids else {}
    return [songs[song_id] for song_id in ids if song_id in songs]


def find_folded_songs(manager, text, has_titles=True, has_lyrics=True, *filter_clauses):
    """
    Find the songs which have a text when the accents do not matter: who writes "gesu e il" also means "Gesù è il". The
    database distinguishes them. The parameters are the ones of find_similar_songs.
    """
    words = fold(text)
    if not words:
        return []
    texts = _get_library_texts(manager, has_titles, has_lyrics, *filter_clauses)
    return _get_songs(manager, [song_id for song_id, song_texts in texts.items()
                                if any(has_number(one, words) for one in song_texts)])


def find_songs_of_book(manager, text, *filter_clauses):
    """
    Find the songs by the name of a song book and the number in it, when the accents do not matter

    :param manager: The manager of the songs database
    :param text: What is searched: the name, the number, or both in any order
    :param filter_clauses: What the songs also have to be
    """
    words = fold(text)
    if not words:
        return []
    query = manager.session.query(SongBookEntry.song_id, SongBook.name, SongBookEntry.entry).join(SongBook).join(
        Song, Song.id == SongBookEntry.song_id).filter(
            or_(Song.temporary.is_(False), Song.temporary.is_(None)), *filter_clauses)
    return _get_songs(manager, list(dict.fromkeys(
        song_id for song_id, name, number in query.all()
        if any(has_number(fold(one), words) for one in (f'{name} {number}', f'{number} {name}')))))


def find_similar_songs(manager, text, has_titles=True, has_lyrics=True, *filter_clauses):
    """
    Find the songs for the library when nothing has exactly the text, see find_similar_ids

    :param manager: The manager of the songs database
    :param text: What is searched
    :param has_titles: Search in the titles
    :param has_lyrics: Search in the words of the songs
    :param filter_clauses: What the songs also have to be
    """
    texts = _get_library_texts(manager, has_titles, has_lyrics, *filter_clauses)
    return _get_songs(manager, find_similar_ids(texts, text))


def _find_similar(titles, words):
    """
    Find titles which nearly have these words

    :param titles: Tuples with the id, the title, and if it is a favourite
    :param words: What is searched
    """
    found = []
    for song_id, title, is_favourite in titles:
        scores = [max((difflib.SequenceMatcher(None, word, part[:len(word) + 1]).ratio() for part in title.split()),
                      default=0) for word in words]
        if scores and min(scores) >= SIMILAR:
            found.append((20 - sum(scores) / len(scores), not is_favourite, title, song_id))
    return found
