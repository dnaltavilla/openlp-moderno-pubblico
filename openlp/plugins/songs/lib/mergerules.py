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
The :mod:`~openlp.plugins.songs.lib.mergerules` module decides what becomes of songs which are versions of one song:
which text is used, which title the library shows, and which song is sent to Innari.it. The rules of the user decide,
and a choice for a single song counts more than the rules.

What was changed belongs to the songs, so it is saved in their database: the own titles of the songs, which they get
back when they are divided again, and which choices the user has made by hand.
"""
import json
from collections import namedtuple
from itertools import combinations

from openlp.plugins.songs.lib import clean_song
from openlp.plugins.songs.lib.duplicates import get_book_names, get_default_song, get_innari_songs, keep_apart, \
    merge_songs
from openlp.plugins.songs.lib.hiddenbooks import read_value, write_value
from openlp.plugins.songs.lib.versions import forget_source, get_source_id, get_versions, is_automatic_name, \
    set_default_version, set_source_id

RULES_KEY, STATE_KEY = 'songs/merge rules', 'merged_songs'
# Where the text or the title comes from
OPENLP, INNARI = 'openlp', 'innari'
# What can be chosen for a song
TEXT, TITLE, SOURCE = 'text', 'title', 'source'

# What becomes of the songs: the default version, its title, and the number of the song which is sent to Innari.it. It
# is None if there is none or if the user has to choose it, which is what is_open tells.
Choice = namedtuple('Choice', 'default title source is_open')


class MergeRules:
    """
    What the user wants for all the songs
    """
    def __init__(self, text=OPENLP, titles=None, sources=None):
        """
        :param text: Whose text is used, OPENLP or INNARI
        :param titles: Whose title is used for the songs of each collection
        :param sources: The collection whose song is sent to Innari.it, for the collections which are merged
        """
        self.text = text
        self.titles = titles or {}
        self.sources = sources or {}

    @staticmethod
    def get_key(books):
        """
        Get what stands for some collections

        :param books: Their names
        """
        return ' + '.join(sorted(books, key=str.lower))

    @classmethod
    def load(cls, settings):
        """
        Get the rules which are saved. Those of the older versions are still used.

        :param settings: The settings
        """
        def read(key):
            """Read a setting. Some of them have been read as JSON already."""
            value = settings.value(key)
            try:
                return json.loads(value) if isinstance(value, str) and value else value
            except ValueError:
                return None

        saved = read(RULES_KEY)
        if isinstance(saved, dict):
            titles, sources = (saved.get(name) if isinstance(saved.get(name), dict) else {}
                               for name in ('titles', 'sources'))
            return cls(INNARI if saved.get('text') == INNARI else OPENLP, titles, sources)
        try:
            books = read('songs/preferred books') or []
            return cls(titles={str(name): INNARI for name, has_innari_title in books if has_innari_title})
        except (TypeError, ValueError):
            return cls()

    def save(self, settings):
        """
        Save the rules

        :param settings: The settings
        """
        settings.setValue(RULES_KEY, json.dumps({'text': self.text, 'titles': self.titles, 'sources': self.sources},
                                                ensure_ascii=False))


class MergedSongs:
    """
    Knows the own titles of the songs whose title was changed, and what the user has chosen by hand
    """
    def __init__(self, manager):
        """
        :param manager: The manager of the songs database
        """
        self.manager = manager
        saved = read_value(manager.session, STATE_KEY)
        saved = saved if isinstance(saved, dict) else {}
        # The title, the other title, and the title which the song was given
        self.titles = saved.get('titles', {})
        # The names of the choices for each group
        self.chosen = saved.get('chosen', {})

    def save(self):
        """
        Write it with the songs
        """
        write_value(self.manager.session, STATE_KEY,
                    {'titles': self.titles, 'chosen': self.chosen} if self.titles or self.chosen else None)
        self.manager.session.commit()

    def get_own_title(self, song):
        """
        Get the title and the other title which a song had before it was merged

        :param song: The song
        """
        saved = self.titles.get(str(song.id))
        # When the user has written another one since then, that one is its own
        return (saved[0], saved[1]) if saved and saved[2] == song.title else (song.title, song.alternate_title)

    def set_title(self, song, title):
        """
        Show another title for a song, or its own one again

        :param song: The song
        :param title: The title, or None for its own one
        :return: Was it saved?
        """
        own, other = self.get_own_title(song)
        title = (title or '').strip() or own
        # The song is still found by its own title
        wanted = (own, other) if title == own else (title, other if (other or '').strip() else own)
        key = str(song.id)
        # It is written first, so the own title is never lost
        if title != own:
            self.titles[key] = [own, other, title]
            self.save()
        if (song.title, song.alternate_title) != wanted:
            song.title, song.alternate_title = wanted
            clean_song(self.manager, song)
            if not self.manager.save_object(song):
                return False
        if title == own and self.titles.pop(key, None):
            self.save()
        return True

    def get_chosen(self, song):
        """
        Get the names of what the user has chosen by hand for a song

        :param song: One of the versions
        """
        return set(self.chosen.get(song.version_group, ())) if song.version_group else set()

    def set_chosen(self, group, names):
        """
        Remember what the user has chosen by hand

        :param group: The group of the versions
        :param names: The names of the choices
        """
        names = sorted(names)
        if names != self.chosen.get(group, []):
            self.chosen[group] = names
            if not names:
                del self.chosen[group]
            self.save()


def has_innari_title(versions, books, rules, state):
    """
    Find out whether merged songs are shown with a title of Innari.it, so that the song book belongs to it

    :param versions: What is known about the versions, the default one first. See versions.Version.
    :param books: The names of the song books where the song is on Innari.it
    :param rules: The MergeRules
    :param state: The MergedSongs
    """
    default = versions[0]
    if default.title not in {version.title for version in versions if version.number is not None}:
        return False
    saved = state.titles.get(str(default.id))
    if default.number is not None or (saved and saved[2] == default.title and saved[0] != default.title):
        return True
    # Both titles are the same, so only the rules tell which one is meant
    return any(rules.titles.get(book.strip()) == INNARI for book in books)


def get_source_books(songs):
    """
    Get the collections of Innari.it in which there is one of these songs

    :param songs: The songs
    """
    numbers = get_innari_songs(songs)
    return set().union(*(get_book_names(song) for song in songs if song.id in numbers))


def has_many_sources(songs):
    """
    Find out whether more than one song could be sent to Innari.it
    """
    return len(set(get_innari_songs(songs).values())) > 1


def get_choice(songs, state, sources=None):
    """
    Get what becomes of songs which are already merged, as it is now

    :param songs: The versions
    :param state: What MergedSongs knows
    :param sources: See get_sources. For many songs they do not have to be read again each time.
    """
    default = get_default_song(songs)
    numbers = list(dict.fromkeys(get_innari_songs(songs).values()))
    source = get_source_id(default) if sources is None else sources.get(default.version_group)
    if source not in numbers:
        source = numbers[0] if len(numbers) == 1 else None
    return Choice(default, default.title, source, len(numbers) > 1 and source is None)


def propose(songs, rules, state, current=None, chosen=None):
    """
    Find out what the rules want

    :param songs: The songs
    :param rules: The MergeRules
    :param state: What MergedSongs knows
    :param current: The Choice as it is now, if the songs are already merged
    :param chosen: What the user has chosen by hand, by its name
    """
    chosen = chosen or {}
    numbers = get_innari_songs(songs)
    linked, own = [song for song in songs if song.id in numbers], [song for song in songs if song.id not in numbers]
    source = chosen.get(SOURCE)
    found = set(numbers.values())
    if source not in found:
        source = found.copy().pop() if len(found) == 1 else None
        if len(found) > 1:
            book = rules.sources.get(rules.get_key(get_source_books(songs)))
            wanted = {numbers[song.id] for song in linked if book and book in get_book_names(song)}
            source = wanted.pop() if len(wanted) == 1 else current.source if current else None
    sent = next((song for song in linked if numbers[song.id] == source), None)
    default = chosen.get(TEXT)
    if default is None or not any(default is song for song in songs):
        if own and (rules.text == OPENLP or not linked):
            default = get_default_song(own)
        else:
            default = sent or get_default_song(linked)
    title = chosen.get(TITLE)
    if not title:
        # As long as it is not known which one is sent, the title does not depend on what is the default version now
        sent = sent or min(linked, key=lambda song: song.id, default=None)
        titles = [rules.titles.get(book, OPENLP) for book in sorted(get_book_names(sent))] if sent else []
        has_innari_title = INNARI in titles or not own
        named = sent if has_innari_title else default if any(default is song for song in own) else get_default_song(own)
        title = state.get_own_title(named)[0]
    return Choice(default, title, source, len(found) > 1 and source is None)


def apply_choice(manager, songs, choice, state, chosen=()):
    """
    Make versions of one song out of some songs, or change what was chosen for them

    :param manager: The manager of the songs database
    :param songs: The songs
    :param choice: The Choice
    :param state: The MergedSongs
    :param chosen: The names of what the user has chosen by hand
    :return: Was everything saved?
    """
    default = choice.default
    own_title = state.get_own_title(default)[0]
    others = [song for song in songs if song is not default]
    group = default.version_group
    if not group or any(song.version_group != group for song in others):
        # Their old groups are not there any more
        for song in songs:
            if song.version_group:
                state.set_chosen(song.version_group, ())
        if merge_songs(manager, default, others, [], choice.source) is None:
            return False
    elif not default.is_default_version and not set_default_version(manager, default):
        return False
    # A song which is not the default one any more gets its own title back
    for song in others:
        if not state.set_title(song, None):
            return False
    if not state.set_title(default, choice.title or own_title):
        return False
    if choice.is_open:
        # Another default version does not choose it for the user
        forget_source(default.version_group)
    elif choice.source is not None and has_many_sources(songs) and get_source_id(default) != choice.source:
        set_source_id(default, choice.source)
    state.set_chosen(default.version_group, chosen)
    return True


def divide(manager, songs, state, settings, divided=None, keep_names=False):
    """
    Make songs of their own out of versions again. They get their own titles back, and are not proposed again.

    :param manager: The manager of the songs database
    :param songs: All the versions
    :param state: The MergedSongs
    :param settings: The settings
    :param divided: The songs which leave the others, or None for all of them
    :param keep_names: Keep the names of the versions, also those which the user has not written
    :return: Was everything saved?
    """
    leaving = list(songs) if divided is None else list(divided)
    staying = [song for song in songs if not any(song is other for other in leaving)]
    if len(staying) == 1:
        leaving, staying = list(songs), []
    group = songs[0].version_group
    for song in leaving:
        if not state.set_title(song, None):
            return False
    for song in leaving:
        song.version_group, song.is_default_version = None, False
        if not keep_names and is_automatic_name(song.version_name):
            song.version_name = None
    if not manager.save_objects(leaving):
        return False
    if not staying:
        state.set_chosen(group, ())
        forget_source(group)
    elif get_source_id(staying[0]) not in get_innari_songs(staying).values():
        forget_source(group)
    keep_apart(settings, [pair for pair in combinations(songs, 2) if not all(
        any(song is other for other in staying) for song in pair)])
    return True


def separate_song(manager, song, settings):
    """
    Make a song of its own out of one version

    :param manager: The manager of the songs database
    :param song: The version
    :param settings: The settings
    :return: Was it saved?
    """
    return divide(manager, get_versions(manager, song), MergedSongs(manager), settings, [song], True)
