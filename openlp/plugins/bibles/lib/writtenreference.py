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
The :mod:`~openlp.plugins.bibles.lib.writtenreference` module finds Bible references in a written line, as in the plan
of a service: "1 Cor 13, 4-7", "Lettura: Gv 3:16", "Salmo 23".
"""
import difflib
import re
from unicodedata import combining, normalize

from openlp.plugins.bibles.lib.spokenreference import BOOKS, NUMBERED_BOOKS, SpokenReference

# How the books are abbreviated, apart from the first letters of their names
ABBREVIATIONS = {
    'ge': 1, 'gn': 1, 'es': 2, 'lv': 3, 'le': 3, 'nm': 4, 'nu': 4, 'dt': 5, 'de': 5, 'gs': 6, 'gse': 6, 'gdc': 7,
    'gdg': 7, 'ru': 8, 'rt': 8, 'ed': 15, 'esd': 15, 'ne': 16, 'et': 17, 'est': 17, 'gb': 18, 'sl': 19, 'sal': 19,
    'ps': 19, 'pr': 20, 'pv': 20, 'qo': 21, 'ec': 21, 'ct': 22, 'ca': 22, 'cant': 22, 'is': 23, 'gr': 24, 'ger': 24,
    'lam': 25, 'ez': 26, 'dn': 27, 'da': 27, 'os': 28, 'gl': 29, 'gle': 29, 'am': 30, 'abd': 31, 'gna': 32, 'gio': 43,
    'mic': 33, 'na': 34, 'ab': 35, 'aba': 35, 'so': 36, 'ag': 37, 'zc': 38, 'za': 38, 'ml': 39, 'mt': 40, 'mc': 41,
    'mr': 41, 'mk': 41, 'lc': 42, 'lu': 42, 'lk': 42, 'gv': 43, 'jn': 43, 'at': 44, 'rm': 45, 'ro': 45, 'ga': 48,
    'gal': 48, 'ef': 49, 'fp': 50, 'fl': 50, 'fil': 50, 'flp': 50, 'cl': 51, 'tt': 56, 'ti': 56, 'fm': 57, 'flm': 57,
    'filem': 57, 'eb': 58, 'gc': 59, 'gm': 59, 'giac': 59, 'gd': 65, 'gda': 65, 'ap': 66, 'apoc': 66, 'ri': 66,
    'riv': 66, 'rivelazione': 66, 'rev': 66}
NUMBERED_ABBREVIATIONS = {
    's': 9, 'sa': 9, 'sm': 9, 'r': 11, 'cr': 13, 'cron': 13, 'cor': 46, 'co': 46, 'ts': 52, 'te': 52, 'tess': 52,
    'tm': 54, 'ti': 54, 'tim': 54, 'p': 60, 'pt': 60, 'pi': 60, 'pe': 60, 'pie': 60, 'g': 62, 'gv': 62, 'gio': 62,
    'jn': 62}
# These can also be other words, so they need a verse: "so 3" is nothing, "So 3:17" is a reference
NEED_VERSE = set('le de ne et da so ab na ca ti ri am amo at es is'.split())
ROMAN = {'i': 1, 'ii': 2, 'iii': 3, 'l': 1, 'll': 2, 'lll': 3}
# The reader of pictures often takes one of these for the other
DIGITS = str.maketrans('OoIl|', '00111')
# Another chapter begins where a colon follows: "9:8, 13:1"
VERSES = r'\d{1,3}(?!\d|\s*:\s*\d)(?:\s*(?:[-\u2013\u2014,.]|e|a)\s*\d{1,3}(?!\d|\s*:\s*\d))*'
PASSAGE = rf'(?P<chapter>\d{{1,3}})(?:\s*(?:[:.,]|;(?!\s)|vv?\.?|vers[a-z]*\.?)+\s*(?P<verses>{VERSES}))?(?!\d)'
REFERENCE = re.compile(
    r'(?:(?<!\d)(?P<number>[1-3]|(?<![^\W\d_])(?:I{1,3}|l{1,3})(?![^\W\d_]))\s?[\u00b0\u00aa^a]?(?P<dot>\.?)\s*)?'
    rf'(?<![^\W\d_])(?P<name>[^\W\d_]+(?: dei [^\W\d_]+)?)\s?\.?\s*{PASSAGE}', re.IGNORECASE)
# The same book goes on: "Pr 9:8; 13:1; 22:10" and "Sal 23; 24"
NEXT_PASSAGE = re.compile(rf'\s*(?:;|,(?=\s*\d+\s*:))\s*{PASSAGE}(?!\s*[^\W\d_])', re.IGNORECASE)
# How certain it is that "1. Gv 3:16" is a letter of John and not the first thing of the plan
UNCERTAIN = 0.8
LEAST_LETTERS = 3
LEAST_RATIO = 0.8


def _simplify(text):
    """
    Get a name without accents, in small letters
    """
    return ''.join(char for char in normalize('NFKD', text.lower()) if not combining(char))


def _get_names():
    """
    Get the names of all the books
    """
    names, numbered = {}, {}
    for number, words in BOOKS.items():
        names.update((word.replace('_', ' dei ') if word == 'cantico_cantici' else word.replace('_', ' '), number)
                     for word in words.split())
    for numbers, words in NUMBERED_BOOKS.items():
        numbered.update((word, numbers[0]) for word in words.split())
    return names, numbered


NAMES, NUMBERED_NAMES = _get_names()
# The books which have a second and a third part
PARTS = {numbers[0]: len(numbers) for numbers in NUMBERED_BOOKS}


def _find_book(name, number):
    """
    Find a book

    :param name: Its name or its abbreviation
    :param number: The number before the name, or 0
    :return: The id of the book and how certain it is, or None
    """
    name = _simplify(name)
    names, short = (NUMBERED_NAMES, NUMBERED_ABBREVIATIONS) if number else (NAMES, ABBREVIATIONS)
    book, confidence = names.get(name) or short.get(name), 1.0
    if not book and len(name) >= LEAST_LETTERS:
        found = {names[one] for one in names if one.startswith(name)}
        book = found.pop() if len(found) == 1 else None
        if not book and len(name) > LEAST_LETTERS:
            similar = difflib.get_close_matches(name, names, 1, LEAST_RATIO)
            book, confidence = (names[similar[0]], 0.7) if similar else (None, 0)
    if not book or number > PARTS.get(book, 1) and number:
        return None
    return book + max(number - 1, 0), confidence


def _create_references(match, passage):
    """
    Create the references of one passage. There are two when the number before it can also be the one of a list.

    :param match: The match with the book
    :param passage: The match with the chapter and the verses
    :return: A list of SpokenReference, the most probable one first
    """
    number = (match['number'] or '').lower()
    number = int(number) if number.isdigit() else ROMAN.get(number, 0)
    name = _simplify(match['name'])
    if not passage['verses'] and (len(name) < 2 or name in NEED_VERSE and not number):
        return []
    # "3 Romani 8" is the third thing of the plan
    books = [_find_book(name, number)] + ([_find_book(name, 0)] if number else [])
    if books[0] and match['dot']:
        books = [(book[0], min(book[1], UNCERTAIN - 0.01 * index)) for index, book in enumerate(books) if book]
    else:
        books = [book for book in books if book][:1]
    verses, is_range = (), False
    if passage['verses']:
        verses = tuple(int(verse) for verse in re.findall(r'\d+', passage['verses']))
        is_range = len(verses) == 2 and re.search(r'[-\u2013\u2014a]', passage['verses']) is not None and \
            verses[0] < verses[1]
    return [SpokenReference(book, int(passage['chapter']), verses, is_range, confidence)
            for book, confidence in books]


def _find_passages(text):
    """
    Find the passages of a line

    :param text: The line
    :return: Tuples with how each one is written when it stands alone, and its references
    """
    position = 0
    while match := REFERENCE.search(text, position):
        references = _create_references(match, match)
        position = match.end()
        if not references:
            # The next word can be a book, but not the end of this one
            position = match.end('name')
            continue
        yield match.group().strip(), references
        book = text[match.start():match.start('chapter')]
        while passage := NEXT_PASSAGE.match(text, position):
            position = passage.end()
            yield book + passage.group().strip(' ;,'), _create_references(match, passage)


def find_written_references(text):
    """
    Find the references in a line

    :param text: The line
    :return: A list of SpokenReference
    """
    return [reference for _, references in _find_passages(text) for reference in references]


def split_references(text):
    """
    Get a line for each of the passages of a line, as every one of them is a thing of its own in the service

    :param text: The line
    :return: A list of lines, only with the line itself when there are not several passages
    """
    parts = [part for part, _ in _find_passages(text)]
    return parts if len(parts) > 1 else [text]
