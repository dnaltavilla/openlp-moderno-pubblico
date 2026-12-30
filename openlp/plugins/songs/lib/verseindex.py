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
Finds the verse of a song in words which were understood badly, because they were sung
"""
import math
import re
from collections import Counter, defaultdict
from unicodedata import normalize

# Pieces of words with so many letters are compared. When a word was understood badly, some of its pieces are right.
PIECE_SIZE = 4
# A verse with fewer different pieces says too little
MIN_PIECES = 8
# The part of the heard words, at their end, which tells which verse it is
END = 0.5
# How much of a verse has to be in another one until nobody can tell them apart
SAME = 0.5
# Verses which are compared at the end
MAX_VERSES = 40


def get_words(text):
    """
    Get the words of a text without accents
    """
    text = ''.join(char for char in normalize('NFKD', text.lower()) if ord(char) < 0x300 or ord(char) > 0x36f)
    return re.findall(r'[^\W_]+', text)


def get_pieces(text):
    """
    Get the pieces of the words, and how often there is each of them
    """
    text = f' {" ".join(get_words(text))} '
    return Counter(text[index:index + PIECE_SIZE] for index in range(len(text) - PIECE_SIZE + 1))


class VerseIndex(object):
    """
    Finds verses which share pieces of words with what was heard. The rare ones count more.
    """
    def __init__(self, verses):
        """
        :param verses: A list of tuples with the id of the song, the tag of the verse, like "v1", and its text
        """
        self.verses = []
        self.pieces = []
        places = defaultdict(list)
        for song_id, tag, text in verses:
            pieces = get_pieces(text)
            if len(pieces) >= MIN_PIECES:
                for piece, count in pieces.items():
                    places[piece].append((len(self.verses), 1 + math.log(count)))
                self.verses.append((song_id, tag))
                self.pieces.append(pieces)
        self.places = dict(places)
        self.weights = {piece: math.log(1 + len(self.verses) / len(numbers)) for piece, numbers in places.items()}
        lengths = [0] * len(self.verses)
        for piece, numbers in places.items():
            for number, count in numbers:
                lengths[number] += (self.weights[piece] * count) ** 2
        self.lengths = [math.sqrt(length) for length in lengths]

    def get_scores(self, text):
        """
        Get how similar each verse is to a text, from 0 to 1
        """
        scores = defaultdict(float)
        length = 0
        for piece, count in get_pieces(text).items():
            # What is in no verse was understood badly, or is not a song
            weight = self.weights.get(piece, math.log(1 + len(self.verses))) * (1 + math.log(count))
            length += weight ** 2
            for number, verse_count in self.places.get(piece, ()):
                scores[number] += weight * self.weights[piece] * verse_count
        length = math.sqrt(length)
        return {number: score / length / self.lengths[number] for number, score in scores.items()}

    def is_same(self, first, second):
        """
        Check if two verses have nearly the same words
        """
        first, second = self.pieces[first], self.pieces[second]
        return len(first.keys() & second.keys()) > SAME * min(len(first), len(second))

    def find(self, text):
        """
        Find the songs

        :param text: What was heard
        :return: A list of tuples with the id of the song, the tag of the verse, the score, and how many times better it
            is than another song with other words. The best one comes first, and each song is there once.
        """
        scores = self.get_scores(text)
        best = sorted(scores, key=lambda number: -scores[number])[:MAX_VERSES]
        if not best:
            return []
        words = text.split()
        end_scores = self.get_scores(' '.join(words[-math.ceil(len(words) * END):]))
        results = []
        for number in best:
            song_id = self.verses[number][0]
            if any(song_id == result[0] for result in results):
                continue
            # Somebody can already sing the next verse
            verse = max((other for other in best if self.verses[other][0] == song_id and
                         scores[other] > scores[number] / 2), key=lambda other: end_scores.get(other, 0))
            rival = next((scores[other] for other in best if self.verses[other][0] != song_id and
                          not self.is_same(number, other)), 0)
            results.append((song_id, self.verses[verse][1], scores[number], scores[number] / max(rival, 0.01)))
        return results
