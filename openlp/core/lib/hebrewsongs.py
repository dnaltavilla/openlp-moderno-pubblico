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
The archive of traditional Hebrew songs and prayers, with a translation for every line. It is used before every service,
and shows how the words which sound the same are written.

The songs are in json/hebrew_songs.txt, where it is explained how they are written.
"""
import re
from dataclasses import dataclass, field
from functools import lru_cache

from openlp.core.common.applocation import AppLocation
from openlp.core.lib import hebrew

# The languages of the archive
LANGUAGES = ('it', 'en')
KINDS = ('psalm', 'prayer', 'shabbat', 'feast', 'blessing', 'song', 'folk')
# How the name of God is written
_NAMES = re.compile(r"(?<![\u05d0-\u05ea])([ובלמכהש]?)(?:יהוה|אדוני|אדני|השם|יי|ה['׳])(?![\u05d0-\u05ea])")


@dataclass
class HebrewSong:
    """
    A song of the archive. Every verse is a list of lines: with our letters, in Hebrew, and then for every language.
    """
    title: str
    source: str
    kind: str
    verses: list = field(default_factory=list)

    @property
    def lines(self):
        """
        All the lines
        """
        return [line for verse in self.verses for line in verse]


def read_songs(lines):
    """
    Read the archive

    :param lines: The lines of the file
    """
    songs, is_new_verse = [], True
    for line in lines:
        line = line.strip()
        if line.startswith('#'):
            continue
        if line.startswith('='):
            songs.append(HebrewSong(*(part.strip() for part in line[1:].split('|'))))
            is_new_verse = True
        elif not line:
            is_new_verse = True
        else:
            if is_new_verse:
                songs[-1].verses.append([])
                is_new_verse = False
            songs[-1].verses[-1].append(tuple(part.strip() for part in line.split('|')))
    return songs


@lru_cache(maxsize=1)
def _get_all():
    """
    Everything which is in the file
    """
    path = AppLocation.get_directory(AppLocation.AppDir) / 'core' / 'lib' / 'json' / 'hebrew_songs.txt'
    with path.open(encoding='utf-8') as file:
        return read_songs(file)


def get_songs():
    """
    The songs. The last lines of the file are only there to translate.
    """
    return [song for song in _get_all() if song.kind]


def read_word(word):
    """
    How a word with our letters sounds. Out of respect the names of God are often written in another way.
    """
    sound = hebrew.read_latin(word)
    return {'haSem': 'adonay', 'adonai': 'adonay'}.get(sound, sound).replace('elok', 'eloh')


def _get_plain(text):
    """
    Hebrew without what can be written or left out
    """
    text = _NAMES.sub(r'\1@', hebrew.MARKS.sub('', text.replace('\u05be', ' ')))
    return re.sub('[^\u05d0-\u05ea@]|[וי]', '', text)


@lru_cache(maxsize=1)
def _get_index():
    """
    The lines by their consonants, and by their Hebrew letters
    """
    sounds, letters, length = {}, {}, 0
    for song in _get_all():
        for line in song.lines:
            words = hebrew.WORD.findall(line[0])
            sound = ''.join(read_word(word) for word in words)
            length = max(length, len(words))
            for key in hebrew.get_keys(sound):
                sounds.setdefault(key, []).append((sound, line))
            letters.setdefault(_get_plain(line[1]), line)
    return sounds, letters, length + 2


def _find_phrase(words):
    """
    Find a line of the archive

    :param words: The words, all of them
    """
    sounds, letters, _ = _get_index()
    if hebrew.LETTERS.search(words[0]):
        return letters.get(_get_plain(' '.join(words)))
    sound = ''.join(read_word(word) for word in words)
    choices = [(hebrew.get_distance(sound, other), line) for key in hebrew.get_keys(sound)
               for other, line in sounds.get(key, ())]
    distance, line = min(choices, key=lambda choice: choice[0], default=(99, None))
    return line if distance <= max(.75, len(sound) * .15) else None


def find_letters(text):
    """
    Find a line of the archive which is written in Hebrew
    """
    return _get_index()[1].get(_get_plain(text))


def find_phrases(lines):
    """
    Find the lines of the archive in a slide, also when they are divided in another way

    :param lines: The lines of the slide
    :return: The words with their place, as (line, start, end), and a list of (first word, last word + 1, what was found
        or None) for all of them
    """
    tokens = [(number, match.start(), match.end()) for number, line in enumerate(lines)
              for match in hebrew.WORD.finditer(line)]
    words = [lines[number][start:end] for number, start, end in tokens]
    longest = _get_index()[2]
    # The best way so far: how many words are not found, how many pieces there are, and the pieces
    ways = [(0, 0, [])] + [None] * len(words)
    for start, way in enumerate(ways[:-1]):
        way = ways[start]
        for end in range(start + 1, min(len(words), start + longest) + 1):
            phrase = _find_phrase(words[start:end])
            if phrase or end == start + 1:
                new = (way[0] + (not phrase), way[1] + 1, way[2] + [(start, end, phrase)])
                if ways[end] is None or new[:2] < ways[end][:2]:
                    ways[end] = new
    return tokens, ways[-1][2]


def translate_lines(lines, language, split):
    """
    Translate the lines of a slide which are in the archive

    :param lines: The lines
    :param language: One of LANGUAGES
    :param split: The function which divides a text like some lines
    :return: Two lists: the translation of every line, or None, and the lines with everything that is known written in
        Hebrew
    """
    lines = [hebrew.MARKS.sub('', line.replace('\u05be', ' ')) for line in lines]
    if not any(hebrew.WORD.search(line) for line in lines):
        return [None] * len(lines), list(lines)
    tokens, phrases = find_phrases(lines)
    column = LANGUAGES.index(language) + 2
    texts, written = [[] for _ in lines], [[] for _ in lines]
    is_known = [bool(hebrew.WORD.search(line)) for line in lines]
    for start, end, phrase in phrases:
        numbers = list(dict.fromkeys(token[0] for token in tokens[start:end]))
        places = [[token for token in tokens[start:end] if token[0] == number] for number in numbers]
        if not phrase:
            is_known[numbers[0]] = False
            continue
        parts = [lines[number][place[0][1]:place[-1][2]] for number, place in zip(numbers, places)]
        for number, text in zip(numbers, split(parts, phrase[column], language)):
            texts[number].append(text)
        # One or two words are left to the dictionary, which also looks at the ones beside them
        for number, place, text in zip(numbers, places, split(parts, phrase[1], 'he') if end > start + 2 else ()):
            written[number].append((place[0][1], place[-1][2], text))
    # A sentence which goes on in a line with other words is translated together with it
    is_changed = True
    while is_changed:
        is_changed = False
        for start, end, phrase in phrases:
            numbers = {token[0] for token in tokens[start:end]}
            if phrase and len({is_known[number] for number in numbers}) > 1:
                is_changed = True
                for number in numbers:
                    is_known[number] = False
    hebrew_lines = []
    for line, pieces in zip(lines, written):
        for start, end, text in reversed(pieces):
            line = line[:start] + text + line[end:]
        hebrew_lines.append(line)
    result = [_join(parts) if known else None for parts, known in zip(texts, is_known)]
    for number, known in enumerate(is_known):
        if not known and len(lines) > 1 and hebrew.WORD.search(lines[number]):
            # A line can also be known without the ones beside it
            (result[number],), (alone,) = translate_lines([lines[number]], language, split)
            if result[number] is not None:
                hebrew_lines[number] = alone
    return result, hebrew_lines


def _join(parts):
    """
    Write the parts of a line one after the other
    """
    result = ''
    for part in filter(None, parts):
        if result:
            is_continued = not result[-1].isalnum() or part.split()[0].lower() in ('e', 'and')
            result += ' ' if is_continued else ', '
            if part.split()[0].rstrip(',') not in _get_names():
                part = part[:1].lower() + part[1:]
        result += part
    return result


@lru_cache(maxsize=1)
def _get_names():
    """
    The words which always have a capital letter
    """
    texts = [text for song in _get_all() for line in song.lines for text in line[2:]]
    inside = {word for text in texts for word in re.findall(r"(?<=[^.?!»”] )[^\W\d_][^\s,.:;?!]*", text)}
    return {word for word in inside if word[:1].isupper() and word.lower() not in inside} | {'I'}
