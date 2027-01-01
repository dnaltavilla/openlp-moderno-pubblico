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
The :mod:`~openlp.plugins.bibles.lib.versetextindex` module finds verses by their words, in several Bibles at the same
time. What was heard or typed does not have to be exact: some words can be missing, wrong or from another translation.
"""
import difflib
import logging
import math
import re
import sqlite3
import threading
from dataclasses import dataclass
from functools import lru_cache
from unicodedata import combining, normalize

log = logging.getLogger(__name__)

# The marks which are written in the text of some Bibles
MARKS = re.compile(r'<[^>]*>|\{/?\w+\}')
# How many of the last words are compared
MAX_WORDS = 45
# How many rare words are used to find the verses, and how many verses are compared word by word
MAX_RARE_WORDS = 12
MAX_VERSES = 150
# In so many verses a word says nothing
COMMON = 0.08
# So many words in the right order are needed, and so much they have to say
LEAST_WORDS = 4
LEAST_WEIGHT = 15


@lru_cache(maxsize=4096)
def _fold_character(character):
    """
    Get a letter without its accent, or a space for what is not a letter or a number
    """
    result = ''.join(part for part in normalize('NFKD', character) if not combining(part))
    return result if result.isalnum() else '' if combining(character) else ' '


def fold(text):
    """
    Make texts comparable: small letters without accents, points, apostrophes and other punctuation

    :param text: The text
    :return: The words with one space between them
    """
    return ' '.join(''.join(map(_fold_character, MARKS.sub(' ', text or '').lower())).split())


@dataclass(frozen=True)
class FoundVerse(object):
    """
    A verse which was found by its words
    """
    book_id: int
    chapter: int
    verse: int
    # How much of it was there, or how much of what was said is in it, from 0 to 1
    score: float
    # How much the words say which are in both, and where the last one of them is in what was said
    weight: float
    end: int

    @property
    def rank(self):
        """How sure it is that this verse is meant. A few words are easily the same."""
        return self.score * self.weight / (self.weight + 10)

    @property
    def reference(self):
        """The book, the chapter and the verse"""
        return self.book_id, self.chapter, self.verse


class VerseTextIndex(object):
    """
    The words of all the verses of some Bibles. It is made in another thread, and until it is ready nothing is found.
    """
    def __init__(self, paths):
        """
        :param paths: The files of the Bibles
        """
        self.paths = tuple(map(str, paths))
        self.is_ready = False
        self.is_closed = False
        self.lock = threading.Lock()
        self.count = 0
        self.database = None

    def start(self):
        """
        Read the Bibles
        """
        threading.Thread(target=self.load, name='bible_text_index', daemon=True).start()

    def load(self):
        """
        Read the Bibles and remember in which verses every word is
        """
        database = sqlite3.connect(':memory:', check_same_thread=False)
        try:
            database.execute('CREATE TABLE verse (id INTEGER PRIMARY KEY, book, chapter, verse, text)')
            database.execute("CREATE VIRTUAL TABLE word USING fts5(text, content='', detail=none)")
            for path in self.paths:
                self._load_bible(database, path)
            database.execute("CREATE VIRTUAL TABLE term USING fts5vocab(word, 'row')")
            self.count = database.execute('SELECT count(*) FROM verse').fetchone()[0]
        except sqlite3.Error:
            # Without it the references are still understood
            log.exception('The words of the Bibles can not be searched')
            return
        self.database = database
        self.is_ready = True

    def _load_bible(self, database, path):
        """
        Read a Bible. The same text in two Bibles is only needed once.
        """
        try:
            bible = sqlite3.connect(path)
            try:
                rows = bible.execute('SELECT book.book_reference_id, verse.chapter, verse.verse, verse.text FROM verse '
                                     'JOIN book ON book.id = verse.book_id').fetchall()
            finally:
                bible.close()
        except sqlite3.Error:
            log.exception('A Bible can not be read')
            return
        first = database.execute('SELECT coalesce(max(id), 0) + 1 FROM verse').fetchone()[0]
        for start in range(0, len(rows), 500):
            if self.is_closed:
                return
            part = [(first + index, *row[:3], fold(row[3]))
                    for index, row in enumerate(rows[start:start + 500], start)]
            database.executemany('INSERT INTO verse VALUES (?, ?, ?, ?, ?)', part)
            database.executemany('INSERT INTO word(rowid, text) VALUES (?, ?)', [(row[0], row[4]) for row in part])

    def close(self):
        """
        It is not needed any more
        """
        self.is_closed = True
        self.is_ready = False

    def _get_weights(self, words):
        """
        Get how much each word says, which is nothing when it is in most of the verses

        :param words: The words
        :return: The weights. The words which are in no verse are not there.
        """
        words = list(set(words))
        marks = ','.join('?' * len(words))
        counts = self.database.execute(f'SELECT term, doc FROM term WHERE term IN ({marks})', words)
        return {word: math.log(1 + self.count / count) for word, count in counts}

    def find(self, text, least_score=0.5):
        """
        Find the verses which have these words in the same order

        :param text: What was said or typed
        :param least_score: How similar a verse has to be
        :return: A list of FoundVerse, the best one first. Each verse is there once, whatever Bibles it is in.
        """
        words = fold(text).split()[-MAX_WORDS:]
        if not self.is_ready or len(words) < LEAST_WORDS:
            return []
        with self.lock:
            weights = self._get_weights(words)
            rare = sorted((word for word, weight in weights.items() if weight > math.log(1 + 1 / COMMON)),
                          key=lambda word: -weights[word])[:MAX_RARE_WORDS]
            points = {}
            for word in rare:
                for number, in self.database.execute('SELECT rowid FROM word WHERE word MATCH ?', (f'"{word}"',)):
                    points[number] = points.get(number, 0) + weights[word]
            best = sorted(points, key=lambda number: -points[number])[:MAX_VERSES]
            marks = ','.join('?' * len(best))
            verses = self.database.execute(
                f'SELECT book, chapter, verse, text FROM verse WHERE id IN ({marks})', best).fetchall()
            verse_words = [verse[3].split() for verse in verses]
            weights.update(self._get_weights([word for one in verse_words for word in one][:900]))
        found = {}
        for verse, its_words in zip(verses, verse_words):
            one = self._compare(words, its_words, weights, verse[:3])
            if one and one.score >= least_score and \
                    (one.reference not in found or one.rank > found[one.reference].rank):
                found[one.reference] = one
        return sorted(found.values(), key=lambda one: -one.rank)

    def _compare(self, words, verse_words, weights, reference):
        """
        Compare what was said with a verse

        :param words: What was said
        :param verse_words: The verse
        :param weights: How much the words say
        :param reference: The book, the chapter and the verse
        """
        unknown = math.log(1 + self.count)
        matcher = difflib.SequenceMatcher(None, words, verse_words, autojunk=False)
        # A single common word can be anywhere
        blocks = [block for block in matcher.get_matching_blocks() if block.size > 1 or
                  block.size and weights.get(words[block.a], 0) > math.log(1 + 1 / COMMON)]
        same = [word for block in blocks for word in words[block.a:block.a + block.size]]
        weight = sum(weights.get(word, 0) for word in same)
        if len(same) < LEAST_WORDS or weight < LEAST_WEIGHT:
            return None
        # Only a part of the verse was said, or more verses in one sentence
        said = sum(weights.get(word, unknown) for word in words)
        whole = sum(weights.get(word, unknown) for word in verse_words)
        last = blocks[-1]
        return FoundVerse(*reference, weight / min(said, whole), weight, last.a + last.size)
