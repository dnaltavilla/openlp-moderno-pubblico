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
The :mod:`~openlp.plugins.songs.lib.titlefinder` module finds the songs which are written in the plan of a service, by
their titles, their first words or their numbers. What was read from a picture can have some wrong letters.
"""
import difflib
import re

from openlp.plugins.songs.lib.db import Song
from openlp.plugins.songs.lib.duplicates import get_words
from openlp.plugins.songs.lib.songfinder import LyricsIndex, SongFinder
from openlp.plugins.songs.lib.versions import VersionGroups

# Below this it is something else
# Below this the title is another one: single letters are always similar
LEAST_SCORE = 0.72
# With the same number in the song book the title can be less similar
LEAST_WITH_NUMBER = 0.6
# So much of the line has to be in the words of the song
LEAST_LYRICS = 0.6
MOST_RESULTS = 6
# What is written before the title
LABELS = set('canto canti cantico cantici inno inni brano song hymn n no num numero nr pag pagina ore h'.split())

# The key of the song stands at the end: "Mai solo - Sol", "Mai solo (Re-)", "Mai solo / F#m"
KEY = re.compile(r'\s*(?:[-\u2013\u2014/|:,]\s*|[(\[]\s*)(?:do|re|mi|fa|sol|la|si|[A-H])\s?'
                 r'(?:#|b|\u266f|\u266d|diesis|bemolle)?'
                 r'\s?(?:m|min|maj|-|\+|7|minore|maggiore)?\s*[)\]]?\s*$', re.IGNORECASE)
# The number in a song book is often a part of the title: "Mai solo (45 inn.)"
BOOK_NUMBER = re.compile(r'\W+\d{1,4}\W+[^\W\d_]{1,5}\W*$')


def get_title_words(text):
    """
    Get the words of a line which can be a title, without the numbers and the labels before it

    :param text: The line
    """
    text = KEY.sub('', text) or text
    words = get_words(BOOK_NUMBER.sub('', text)) or get_words(text)
    while len(words) > 1 and (words[0].isdigit() or words[0] in LABELS):
        words.pop(0)
    # The number after it, as in "Mai solo (123)"
    while len(words) > 1 and words[-1].isdigit():
        words.pop()
    return words


def compare_titles(line, title):
    """
    Get how similar a line is to a title, from 0 to 1

    :param line: The words of the line
    :param title: The words of the title
    """
    text, title_text = ' '.join(line), ' '.join(title)
    if not text or not title_text:
        return 0
    if text == title_text:
        return 1
    matcher = difflib.SequenceMatcher(None, text, title_text, autojunk=False)
    score = matcher.ratio() * 0.97 if matcher.real_quick_ratio() >= LEAST_WITH_NUMBER and \
        matcher.quick_ratio() >= LEAST_WITH_NUMBER else 0
    shorter, longer = sorted((line, title), key=len)
    if len(shorter) > 1 and f' {" ".join(shorter)} ' in f' {" ".join(longer)} ':
        # The author stands after the title, or only the beginning of the title was written
        score = max(score, 0.6 + 0.3 * len(' '.join(shorter)) / len(' '.join(longer)))
    return score


class TitleFinder(SongFinder):
    """
    Finds songs in a written line
    """
    def __init__(self, media_item):
        """
        :param media_item: The library of the songs
        """
        super().__init__(media_item)
        self.titles = []

    def prepare(self):
        """
        Read the songs
        """
        manager = self.media_item.plugin.manager
        groups = VersionGroups(manager)
        self.titles, texts = [], {}
        for song in manager.get_all_objects(Song):
            if song.temporary or song.id in groups.hidden_songs:
                continue
            song_id = groups.get_default_id(song)
            numbers = {str(entry.entry).strip().lower() for entry in song.songbook_entries}
            for title in (song.title, song.alternate_title):
                if title:
                    self.titles.append((song_id, get_title_words(title), numbers))
            texts.setdefault(song_id, []).append(song.search_lyrics or '')
        self.index = LyricsIndex({song_id: '\n'.join(parts) for song_id, parts in texts.items()})
        return bool(self.titles)

    def find_written(self, text):
        """
        Find the songs of a line

        :param text: What is written there
        :return: A list of Candidate, the best one first
        """
        words, numbers = get_title_words(text), set(re.findall(r'\d+', text))
        scores = {}
        for song_id, title, entries in self.titles:
            score = compare_titles(words, title)
            if numbers & entries:
                # The same number and a similar title are nearly certain
                if score >= LEAST_WITH_NUMBER:
                    score = min(1, score + 0.15)
                elif words and words[0].isdigit():
                    score = LEAST_SCORE
            if score >= LEAST_SCORE:
                scores[song_id] = max(score, scores.get(song_id, 0))
        for song_id, score in self.index.find(' '.join(words)):
            # The first words of a song are often used as its title
            if score >= LEAST_LYRICS:
                scores[song_id] = max(score * 0.8, LEAST_SCORE, scores.get(song_id, 0))
        best = sorted(scores.items(), key=lambda item: -item[1])[:MOST_RESULTS]
        candidates = [self.create_candidate(song_id, score) for song_id, score in best if score >= LEAST_SCORE]
        return [candidate for candidate in candidates if candidate]
