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
Finds the songs whose words were heard
"""
import math
import re
from collections import Counter
from dataclasses import replace

from openlp.core.common.i18n import translate
from openlp.core.ui.listeningform import Candidate, CandidateFinder
from openlp.plugins.songs.lib.db import Song
from openlp.plugins.songs.lib.openlyricsxml import SongXML
from openlp.plugins.songs.lib import VerseType
from openlp.plugins.songs.lib.verseindex import VerseIndex, get_pieces, get_words
from openlp.plugins.songs.lib.versions import VersionGroups

# How many of the last words are compared. More would mix two songs.
MAX_WORDS = 30
MIN_WORDS = 3
MIN_SCORE = 0.35
MAX_RESULTS = 3
# When words are sung: how similar a verse has to be, and how many times more than the other songs, to be certain
SUNG_SCORE = 0.2
SUNG_RATIO = 1.5
# The same for the song which is already being sung, and for what is only listed
SAME_SCORE = 0.15
SAME_RATIO = 1.1
# The same for a song which was the best one twice
TWICE_RATIO = 1.2
# Fewer words are in too many songs
MIN_SUNG_WORDS = 5


class LyricsIndex(object):
    """
    Finds texts which share words, and above all pairs of words, with what was heard. The rare ones count more, so
    "Lord" and "the" say little about which song it is.
    """
    def __init__(self, texts):
        """
        :param texts: A dictionary with the id and the words of each song
        """
        self.terms = {song_id: self.get_terms(get_words(text)) for song_id, text in texts.items()}
        self.counts = Counter(term for terms in self.terms.values() for term in terms)

    @staticmethod
    def get_terms(words):
        """
        Get the words and the pairs of words
        """
        return set(words) | set(zip(words, words[1:]))

    def get_weight(self, term):
        """
        Get how much a term says about the song
        """
        weight = math.log(1 + len(self.terms) / (1 + self.counts[term]))
        return 2 * weight if isinstance(term, tuple) else weight

    def find(self, text):
        """
        Find the songs

        :param text: What was heard
        :return: A list of tuples with the id and the score, from 0 to 1, the best one first
        """
        words = get_words(text)[-MAX_WORDS:]
        if len(words) < MIN_WORDS:
            return []
        terms = self.get_terms(words)
        total = sum(map(self.get_weight, terms))
        scores = [(song_id, sum(self.get_weight(term) for term in terms & song_terms) / total)
                  for song_id, song_terms in self.terms.items()]
        return sorted([score for score in scores if score[1] >= MIN_SCORE], key=lambda score: -score[1])[:MAX_RESULTS]


class SongFinder(CandidateFinder):
    """
    Finds songs
    """
    can_sing = True

    def __init__(self, media_item):
        """
        :param media_item: The library of the songs
        """
        self.media_item = media_item
        self.title = translate('SongsPlugin.SongFinder', 'Song Listening')
        self.unavailable_message = translate('SongsPlugin.SongFinder', 'There are no songs. Add one first.')
        self.index = None
        # The verses of the songs, and the song which is being sung
        self.verse_index = None
        self.sung_id = None
        # The best one of the last time
        self.last_id = None

    def prepare(self):
        """
        Read the songs, as they can have changed since the last time
        """
        songs = self.media_item.plugin.manager.get_all_objects(Song)
        # The versions of a song are found together, or none of them would be certain
        groups = VersionGroups(self.media_item.plugin.manager)
        texts = {}
        verses = []
        self.sung_id = self.last_id = None
        for song in songs:
            if not song.temporary and song.id not in groups.hidden_songs:
                texts.setdefault(groups.get_default_id(song), []).append(
                    f'{song.title}\n{song.alternate_title or ""}\n{song.search_lyrics}')
                verses += [(groups.get_default_id(song), *verse) for verse in self.get_verses(song)]
        self.verse_index = VerseIndex(verses)
        self.index = LyricsIndex({song_id: '\n'.join(parts) for song_id, parts in texts.items()})
        return bool(self.index.terms)

    @staticmethod
    def get_verses(song):
        """
        Get the tag, like "V1", and the text of each verse
        """
        return [(f'{VerseType.translated_tag(attributes["type"])}{attributes["label"]}'.upper(),
                 re.sub(r'\{[^{}]*\}|\[[^\[\]]*\]', ' ', text))
                for attributes, text in SongXML().get_verses(song.lyrics or '')]

    def find_sung(self, text):
        """
        Find the verse which is being sung. Every time the text is what was heard in the last seconds.
        """
        if len(get_words(text)) < MIN_SUNG_WORDS:
            return []
        results = self.verse_index.find(text)
        if not results:
            return []
        same = next((result for result in results if result[0] == self.sung_id), None)
        if same and same[2] > 0.9 * results[0][2]:
            # The same words are in two songs, and the last time it was this one
            results.remove(same)
            results.insert(0, same)
        candidates = []
        for position, (song_id, tag, score, ratio) in enumerate(results[:MAX_RESULTS]):
            needed_ratio = TWICE_RATIO if song_id == self.last_id else SUNG_RATIO
            is_certain = not position and (score >= SUNG_SCORE and ratio >= needed_ratio or
                                           song_id == self.sung_id and score >= SAME_SCORE and ratio >= SAME_RATIO)
            if is_certain:
                self.sung_id = song_id
            elif score < SUNG_SCORE or ratio < SAME_RATIO:
                continue
            candidates.append(self.create_verse_candidate(song_id, tag, text, 0.9 if is_certain else 0.5))
            if is_certain:
                # The others would only disturb
                break
        self.last_id = results[0][0]
        return [candidate for candidate in candidates if candidate]

    def create_verse_candidate(self, song_id, tag, heard, confidence):
        """
        Create the candidate of a verse, or None if the song was deleted

        :param song_id: The id of the song
        :param tag: The tag of the verse
        :param heard: The words which were heard
        :param confidence: How certain it is
        """
        song = self.media_item.plugin.manager.get_object(Song, song_id)
        if not song:
            return None
        # The tag can be the one of another version of the song
        text = ' '.join(dict(self.get_verses(song)).get(tag, song.search_lyrics or '').replace('[---]', ' ').split())
        return Candidate((song_id, tag), song.title, f'{tag} \u2013 {text[:120]}', (song_id, tag, heard), confidence)

    def create_item(self, candidate, has_context=False):
        """
        Create the service item of a song, and find the slide which is being sung
        """
        if not isinstance(candidate.item_id, tuple):
            return super().create_item(candidate, has_context)
        song_id, tag, heard = candidate.item_id
        service_item, _ = super().create_item(replace(candidate, item_id=song_id), has_context)
        if not service_item:
            return None, 0
        rows = [row for row, slide in enumerate(service_item.slides) if str(slide.get('verse', '')).upper() == tag]
        # A long verse has more than one slide, and the last words tell which one it is
        heard = get_pieces(' '.join(heard.split()[-MIN_SUNG_WORDS:]))
        return service_item, max(rows, default=0, key=lambda row: len(
            heard.keys() & get_pieces(service_item.slides[row].get('text', '')).keys()))

    def get_context_key(self, candidate):
        """
        The verses of a song are parts of the same thing
        """
        return candidate.key[0] if isinstance(candidate.key, tuple) else None

    def replaces(self, new, old):
        """
        A verse takes the place of the last one of the same song
        """
        return self.get_song_id(new) == self.get_song_id(old)

    @staticmethod
    def get_song_id(candidate):
        """
        Get the song of a candidate
        """
        return candidate.key[0] if isinstance(candidate.key, tuple) else candidate.key

    def create_candidate(self, song_id, confidence=1.0):
        """
        Create the candidate of a song, or None if it was deleted
        """
        song = self.media_item.plugin.manager.get_object(Song, song_id)
        if not song:
            return None
        authors = ', '.join(author.display_name for author in song.authors)
        detail = ' \u2013 '.join(part for part in (authors, song.search_lyrics.strip()[:120]) if part)
        return Candidate(song_id, song.title, detail, song_id, confidence)

    def find(self, text, previous_text):
        """
        Find songs in the last two sentences, or in the last one when a new song has begun
        """
        results = max(self.index.find(text), self.index.find(f'{previous_text} {text}'),
                      key=lambda scores: scores[0][1] if scores else 0)
        candidates = []
        for position, (song_id, score) in enumerate(results):
            # Two songs with nearly the same words cannot be told apart
            is_unique = not position and (len(results) < 2 or score - results[1][1] > 0.1)
            confidence = min(1.0, score * 1.4) if is_unique else min(0.55, score)
            candidates.append(self.create_candidate(song_id, confidence))
        return [candidate for candidate in candidates if candidate]

    def search(self, text):
        """
        Find a song by its title or its words
        """
        songs = [song for song in self.media_item.search_entire(text) if not song.temporary]
        songs.sort(key=lambda song: text.lower() not in song.title.lower())
        rows = VersionGroups(self.media_item.plugin.manager).collapse(songs)
        return [self.create_candidate(song.id) for song, _ in rows[:10]]
