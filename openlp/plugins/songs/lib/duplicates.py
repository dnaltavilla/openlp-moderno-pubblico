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
The :mod:`~openlp.plugins.songs.lib.duplicates` module finds the songs which are there more than once, with the same
words or with a few different ones.

Comparing every song with every other one takes minutes with some thousands of songs. So the songs are first looked up
by the groups of three words which they have in common, and only those which share enough of them are compared.
"""
import difflib
import hashlib
import json
import re
import sqlite3
import unicodedata
from collections import Counter
from contextlib import closing
from datetime import datetime
from html import escape
from itertools import combinations
from pathlib import Path

from openlp.core.common.i18n import translate
from openlp.core.common.registry import Registry
from openlp.core.display.render import remove_chords
from openlp.core.lib.backup import get_backup_folder
from openlp.plugins.songs.lib import VerseType, delete_song
from openlp.plugins.songs.lib.db import Song
from openlp.plugins.songs.lib.innari import get_linked_song_id
from openlp.plugins.songs.lib.openlyricsxml import SongXML
from openlp.plugins.songs.lib.songcompare import songs_probably_equal
from openlp.plugins.songs.lib.versions import get_versions, join_versions, separate_version, set_default_version, \
    set_source_id

# So many words are looked up together
GROUP_SIZE = 3
# Words which are in more songs than this say nothing, like "alleluia alleluia alleluia"
MOST_SONGS = 60
# How much of the shorter song has to be in the longer one
SURE, POSSIBLE, WITH_SAME_TITLE = 0.5, 0.3, 0.2
# A short refrain which is a part of a long song is not the same song
LEAST_LENGTH = 0.3
WORDS = re.compile(r"[^\W_]+")
SAME_TEXT, SAME_WORDS, OTHER_WORDS = 'text', 'words', 'other'
SEPARATE_KEY = 'songs/separate songs'
MASTER_KEY, INNARI_MASTER_KEY = 'songs/master book', 'songs/innari master book'
# Stands for all the songs which do not come from Innari.it. Most of them are in no song book. No book has such a name.
NOT_INNARI = '*'


def get_words(text):
    """
    Get the words of a text, without what is often written in different ways

    :param text: The text
    """
    text = unicodedata.normalize('NFKD', (text or '').lower())
    return WORDS.findall(''.join(char for char in text if not unicodedata.combining(char)))


def _get_groups(words):
    """
    Get the groups of words of a song
    """
    if len(words) < GROUP_SIZE:
        return {tuple(words)} if words else set()
    return set(zip(*(words[start:] for start in range(GROUP_SIZE))))


def _get_mark(song):
    """
    Get something which is the same as long as the words of a song are the same
    """
    return hashlib.sha256(' '.join(get_words(song.search_lyrics)).encode()).hexdigest()[:12]


def _get_pair(first, second):
    """
    Get what stands for two songs which the user wants to keep apart
    """
    return '-'.join(sorted((_get_mark(first), _get_mark(second))))


def get_separate_songs(settings):
    """
    Get the pairs of songs which are not the same one, as the user has said
    """
    saved = settings.value(SEPARATE_KEY)
    if isinstance(saved, str):
        try:
            saved = json.loads(saved)
        except ValueError:
            saved = []
    return set(saved) if isinstance(saved, list) else set()


def keep_apart(settings, pairs):
    """
    Do not show these songs together again, until the words of one of them change

    :param settings: The settings
    :param pairs: Tuples of two songs
    """
    marks = get_separate_songs(settings) | {_get_pair(first, second) for first, second in pairs}
    settings.setValue(SEPARATE_KEY, json.dumps(sorted(marks)))


def find_separate_songs(songs, settings):
    """
    Find the songs which the user keeps apart

    :param songs: All the songs
    :param settings: The settings
    :return: A list of groups of songs
    """
    by_mark = {}
    for song in songs:
        if not song.temporary:
            by_mark.setdefault(_get_mark(song), []).append(song)
    groups = {}
    for pair in get_separate_songs(settings):
        marks = pair.split('-')
        if all(mark in by_mark for mark in marks):
            joined = set().union(*(groups.get(mark, {mark}) for mark in marks))
            groups.update((mark, joined) for mark in joined)
    found = {frozenset(marks) for marks in groups.values()}
    result = [sorted((song for mark in marks for song in by_mark[mark]), key=lambda song: song.id) for marks in found]
    return sorted((group for group in result if len(group) > 1), key=lambda group: get_words(group[0].title))


def stop_keeping_apart(settings, songs):
    """
    Show these songs together again

    :param settings: The settings
    :param songs: The songs
    """
    pairs = {_get_pair(first, second) for first, second in combinations(songs, 2)}
    settings.setValue(SEPARATE_KEY, json.dumps(sorted(get_separate_songs(settings) - pairs)))


def is_same_song(first, second):
    """
    Find out whether two songs are probably the same one

    :param first: A tuple with the title, the words and the groups of words of a song
    :param second: The other one
    """
    (title, words, groups), (other_title, other_words, other_groups) = first, second
    if words == other_words:
        return True
    shared = len(groups & other_groups) / max(1, min(len(groups), len(other_groups)))
    if title and title == other_title and shared >= WITH_SAME_TITLE:
        return True
    if min(len(groups), len(other_groups)) < LEAST_LENGTH * max(len(groups), len(other_groups)):
        return False
    return shared >= SURE or shared >= POSSIBLE and \
        songs_probably_equal(((0, ' '.join(words)), (1, ' '.join(other_words)))) is not None


def find_duplicates(songs, separate=(), on_progress=None):
    """
    Find the songs which are there more than once

    :param songs: All the songs
    :param separate: The pairs which the user wants to keep apart, see get_separate_songs
    :param on_progress: Is told how much is done, from 0 to 1. When it returns False the search ends.
    :return: A list of groups of songs, or None if it was stopped
    """
    songs = [song for song in songs if not song.temporary]
    facts, index = [], {}
    for number, song in enumerate(songs):
        words = get_words(song.search_lyrics)
        groups = _get_groups(words)
        facts.append((' '.join(get_words(song.title)), words, groups))
        for group in groups:
            index.setdefault(group, []).append(number)
        if on_progress and not number % 100 and on_progress(0.4 * number / len(songs)) is False:
            return None
    parents = list(range(len(songs)))

    def get_first(number):
        """Get the first song of the group of a song"""
        while parents[number] != number:
            number = parents[number]
        return number

    # The versions of a song belong together also when they have other words, as in another language
    versions = {}
    for number, song in enumerate(songs):
        if song.version_group:
            parents[number] = versions.setdefault(song.version_group, number)
    # All the songs without other words have the same text
    texts = {}
    found = set()
    for number, (_, words, groups) in enumerate(facts):
        if on_progress and not number % 100 and on_progress(0.4 + 0.6 * number / len(songs)) is False:
            return None
        if not words:
            continue
        same = texts.setdefault(' '.join(words), number)
        counts = Counter(other for group in groups if len(index[group]) <= MOST_SONGS
                         for other in index[group] if other < number)
        candidates = {other for other, count in counts.items() if count >= WITH_SAME_TITLE * min(
            len(groups), len(facts[other][2]))}
        if same != number:
            candidates.add(same)
        for other in candidates:
            if songs[number].version_group and songs[number].version_group == songs[other].version_group:
                continue
            if is_same_song(facts[number], facts[other]) and \
                    not (separate and _get_pair(songs[number], songs[other]) in separate):
                first, second = sorted((get_first(number), get_first(other)))
                parents[second] = first
                found.add(number)
    wanted = {get_first(number) for number in found}
    result = {}
    for number, song in enumerate(songs):
        if get_first(number) in wanted:
            result.setdefault(get_first(number), []).append(song)
    return sorted(result.values(), key=lambda group: ' '.join(get_words(group[0].title)))


def get_song_lines(song, with_chords=True):
    """
    Get the text of a song as it is, for the comparison

    :param song: The song
    :param with_chords: Also the chords, as they are written between the words
    :return: A list of lines. The name of a verse is a tuple with one text.
    """
    lines = []
    for attributes, text in SongXML().get_verses(song.lyrics):
        tag = VerseType.translated_name(attributes.get('type', 'v')[:1])
        lines.append((f'{tag} {attributes.get("label", "")}'.strip(),))
        text = text.replace('[---]', '\n').replace('[--}{--]', '\n')
        lines.extend(' '.join(line.split()) for line in (text if with_chords else remove_chords(text)).split('\n')
                     if line.strip())
    return lines


def is_same_text(first, second):
    """
    Is there no difference at all in what is shown? The spaces do not matter.
    """
    def get_text(song):
        """Get what is compared"""
        return get_song_lines(song), ' '.join((song.verse_order or '').lower().split())
    return get_text(first) == get_text(second)


def have_same_lyrics(songs):
    """
    Do all the songs have the same text, apart from their chords?

    :param songs: The songs
    """
    lines = get_song_lines(songs[0], with_chords=False)
    return all(get_song_lines(song, with_chords=False) == lines for song in songs[1:])


def compare(first, second):
    """
    Get the texts of two songs with the differences. The chords are left out, they would hide the words.

    :param first: A song
    :param second: Another one
    :return: Two texts as HTML
    """
    def get_parts(song):
        """Get the words and what is between them"""
        parts = []
        for line in get_song_lines(song, with_chords=False):
            parts.extend([line] if isinstance(line, tuple) else re.findall(r'\S+', line))
            parts.append('\n')
        return parts

    def to_html(parts, start, end, is_other):
        """Get a part of a text"""
        html = ''
        for part in parts[start:end]:
            if isinstance(part, tuple):
                text = f'<b>{escape(part[0])}</b>'
            elif part == '\n':
                html += '<br>'
                continue
            else:
                text = escape(part)
            html += f'<span style="background-color:#ffd54f;color:#000000">{text}</span> ' if is_other else f'{text} '
        return html

    def get_key(part):
        """Get what is compared of a word"""
        return part if isinstance(part, str) else f'\0{part[0]}'

    texts = get_parts(first), get_parts(second)
    matcher = difflib.SequenceMatcher(None, *([get_key(part) for part in text] for text in texts), autojunk=False)
    results = ['', '']
    for kind, *ranges in matcher.get_opcodes():
        for side in (0, 1):
            results[side] += to_html(texts[side], *ranges[side * 2:side * 2 + 2], kind != 'equal')
    return results


def get_innari_songs(songs):
    """
    Get the songs which come from Innari.it

    :param songs: The songs
    :return: The number on Innari.it for the id of each song which has one
    """
    numbers = {song.id: get_linked_song_id(song.comments) for song in songs}
    return {song_id: number for song_id, number in numbers.items() if number is not None}


def get_book_names(song):
    """
    Get the names of the song books where a song is
    """
    return {entry.songbook.name.strip() for entry in song.songbook_entries if entry.songbook}


def get_default_song(songs):
    """
    Get the default version if there is one, or else the oldest song
    """
    return next((song for song in songs if song.is_default_version), None) or min(songs, key=lambda song: song.id)


def choose_songs(songs, master='', innari_master=''):
    """
    Choose the default version and the song which is shown on Innari.it, as far as the masters tell it

    :param songs: The songs of a group
    :param master: The name of the song book whose songs are the default versions, NOT_INNARI, or nothing
    :param innari_master: The name of the song book which counts when more than one of the songs is on Innari.it
    :return: The song or None, and the number on Innari.it or None. A single number does not need to be chosen.
    """
    numbers = get_innari_songs(songs)
    has_conflict = len(set(numbers.values())) > 1
    source = None
    if has_conflict and innari_master:
        wanted = {numbers[song.id] for song in songs if song.id in numbers and innari_master in get_book_names(song)}
        source = wanted.pop() if len(wanted) == 1 else None
    if master == NOT_INNARI:
        candidates = [song for song in songs if song.id not in numbers]
    else:
        candidates = [song for song in songs if master and master in get_book_names(song)]
    default = None
    if len(candidates) == 1 or candidates and (any(song.is_default_version for song in candidates) or
                                               get_kind(candidates) == SAME_TEXT):
        default = get_default_song(candidates)
    elif not candidates and not has_conflict:
        default = get_default_song(songs)
    elif not candidates and source is not None:
        default = get_default_song([song for song in songs if numbers.get(song.id) == source])
    if has_conflict and source is None and default is not None:
        source = numbers.get(default.id)
    return default, source


def propose_songs(songs, master='', innari_master=''):
    """
    Choose the default version and the song which is shown on Innari.it like choose_songs, but always propose something

    :param songs: The songs of a group
    :param master: See choose_songs
    :param innari_master: See choose_songs
    :return: The song and the number on Innari.it, which is None when none of them is there
    """
    default, source = choose_songs(songs, master, innari_master)
    if default is None:
        preferred = [song for song in songs if master and master in get_book_names(song)]
        default = get_default_song(preferred or songs)
    if source is None:
        numbers = get_innari_songs(songs)
        source = numbers.get(default.id, next(iter(numbers.values()), None))
    return default, source


def save_copy(manager, settings):
    """
    Copy the database of the songs before many of them are changed

    :param manager: The manager of the songs database
    :param settings: The settings
    :return: The path of the copy
    """
    folder = get_backup_folder(settings)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f'songs-{datetime.now():%Y-%m-%d-%H%M%S}.sqlite'
    source_path = Path(manager.session.get_bind().url.database)
    with closing(sqlite3.connect(source_path)) as source, closing(sqlite3.connect(path)) as target:
        source.backup(target)
    return path


def merge_songs(manager, default, versions, deleted, source_id=None):
    """
    Make versions of one song, and delete the ones which are not needed

    :param manager: The manager of the songs database
    :param default: The version which is used when the user does not choose another one
    :param versions: The other versions
    :param deleted: The songs to delete
    :param source_id: The number of the song on Innari.it which is shown there while one of the versions is live
    :return: The songs which were changed, or None if they could not be saved
    """
    kept = [default, *versions]
    links = get_innari_songs(kept)
    lost = get_innari_songs(deleted)
    if not links and lost:
        # The song still has to be found on Innari.it, so the address goes on with the one which stays
        song = next(one for one in deleted if one.id in lost)
        address = next(address for address in re.findall(r'https?://\S+', song.comments)
                       if get_linked_song_id(address) is not None)
        default.comments = f'{default.comments}\n{address}' if default.comments else address
        if not manager.save_object(default):
            return None
    # A version which is not chosen any more leaves its old group first
    kept_ids, deleted_ids = {song.id for song in kept}, {song.id for song in deleted}
    for song in kept:
        for other in get_versions(manager, song):
            if other.id not in kept_ids and other.id not in deleted_ids and not separate_version(manager, other):
                return None
    if versions:
        if not join_versions(manager, kept) or not set_default_version(manager, default):
            return None
        if source_id is not None and source_id in links.values():
            set_source_id(default, source_id)
    for song in deleted:
        delete_song(song.id)
    return [manager.get_object(Song, song.id) for song in kept]


def get_kind(songs):
    """
    Find out how different the songs of a group are

    :param songs: The songs
    :return: SAME_TEXT, SAME_WORDS or OTHER_WORDS
    """
    if all(is_same_text(songs[0], song) for song in songs[1:]):
        return SAME_TEXT
    words = get_words(songs[0].search_lyrics)
    return SAME_WORDS if all(get_words(song.search_lyrics) == words for song in songs[1:]) else OTHER_WORDS


def describe_difference(songs):
    """
    Tell in a few words how different the songs of a group are

    :param songs: The songs
    """
    kind = get_kind(songs)
    if kind == SAME_TEXT:
        return translate('SongsPlugin.DuplicatesForm', 'Identical lyrics')
    if have_same_lyrics(songs):
        lines = get_song_lines(songs[0])
        if any(get_song_lines(song) != lines for song in songs[1:]):
            return translate('SongsPlugin.DuplicatesForm', 'Identical lyrics, different chords')
        return translate('SongsPlugin.DuplicatesForm', 'Identical lyrics, different verse order')
    if kind == SAME_WORDS:
        return translate('SongsPlugin.DuplicatesForm', 'Same words, different punctuation or layout')
    return translate('SongsPlugin.DuplicatesForm', 'Different lyrics')


def find_in_database(manager, on_progress=None):
    """
    Find the songs which are there more than once in the database

    :param manager: The manager of the songs database
    :param on_progress: See find_duplicates
    """
    return find_duplicates(manager.get_all_objects(Song, order_by_ref=Song.id),
                           get_separate_songs(Registry().get('settings')), on_progress)
