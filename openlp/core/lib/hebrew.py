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
Hebrew which is written with our letters, like "Al kol hanissim": find out if a text is written in this way, and write
it with Hebrew letters, which is what the services can translate.

Everybody writes these words a bit differently, so they are compared by their sound with the words of the Hebrew Bible
and of the prayer book. The list is made by scripts/make_hebrew_words.py.
"""
import gzip
import math
import re
import unicodedata
from functools import cached_property, lru_cache

from openlp.core.common.applocation import AppLocation

# The language in which such a text is, for OpenLP
CODE = 'he-latn'
LETTERS = re.compile('[\u05d0-\u05ea]')
MARKS = re.compile('[\u0591-\u05c7]')
WORD = re.compile(r"[^\W\d_]+(?:['’‘`ʼʻ][^\W\d_]+)*['’‘`ʼʻ]?")
# How the letters sound. The ones with a dot in the middle come first.
_SOUNDS = {'בּ': 'b', 'כּ': 'k', 'ךּ': 'k', 'פּ': 'p', 'ףּ': 'p', 'ב': 'v', 'ג': 'g', 'ד': 'd', 'ה': 'h', 'ו': 'v',
           'ז': 'z', 'ח': 'x', 'ט': 't',
           'י': 'y', 'כ': 'x', 'ך': 'x', 'ל': 'l', 'מ': 'm', 'ם': 'm', 'נ': 'n', 'ן': 'n', 'ס': 's', 'פ': 'f', 'ף': 'f',
           'צ': 'c', 'ץ': 'c', 'ק': 'k', 'ר': 'r', 'ש': 'S', 'ת': 't', 'א': '', 'ע': ''}
_VOWELS = {'\u05b0': '', '\u05b1': 'e', '\u05b2': 'a', '\u05b3': 'o', '\u05b4': 'i', '\u05b5': 'e', '\u05b6': 'e',
           '\u05b7': 'a', '\u05b8': 'a', '\u05b9': 'o', '\u05ba': 'o', '\u05bb': 'u', '\u05c7': 'o'}
# How they are written with our letters, in English, German, French and Italian. The longest ones come first.
_LATIN = [('tzsch', 'c'), ('sch', 'S'), ('sci', 'Si'), ('sce', 'Se'), ('ssh', 'S'), ('tts', 'c'), ('ttz', 'c'),
          ('sh', 'S'), ('kh', 'x'), ('ch', 'x'), ('tz', 'c'), ('ts', 'c'), ('ph', 'f'), ('th', 't'), ('ck', 'k'),
          ('ou', 'u'), ('oo', 'u'), ('ee', 'i'), ('ei', 'e'), ('ey', 'e'), ('gh', 'g'), ('dh', 'd'), ('bh', 'v'),
          ('q', 'k'), ('c', 'k'), ('w', 'v'), ('j', 'y'), ('š', 'S'), ('ş', 'S'), ('ś', 's'), ('ḥ', 'x'), ('ẖ', 'x'),
          ('ḫ', 'x'), ('ṣ', 'c'), ('ẓ', 'c'), ('ç', 'c'), ('ṭ', 't'), ('ḇ', 'v'), ('ḵ', 'x'), ('p̄', 'f')]
# Small words which are written together with the next one in Hebrew
PREFIXES = {'ve': 'ו', 'va': 'ו', 'vi': 'ו', 'u': 'ו', 'ha': 'ה', 'he': 'ה', 'ba': 'ב', 'be': 'ב', 'bi': 'ב', 'la': 'ל',
            'le': 'ל', 'li': 'ל', 'Se': 'ש', 'mi': 'מ', 'me': 'מ', 'ka': 'כ', 'ke': 'כ', 'ki': 'כ', 'veha': 'וה',
            'uva': 'וב',
            'uve': 'וב', 'vela': 'ול', 'ule': 'ול', 'veSe': 'וש', 'Seha': 'שה', 'Seba': 'שב', 'miSe': 'מש',
            'keSe': 'כש', 'umi': 'ומ', 'ume': 'ומ', 'meha': 'מה', 'kSe': 'כש', 'bSe': 'בש', 'Sebe': 'שב', 'Sela': 'של'}
# Hebrew words which are also frequent words of other languages
SHARED_WORDS = set(
    'ma al el mi lo la li le me ha he ki im am et be ba ve va u o ein eli ani nu ata bo bi se em '
    'ken din gam pe ze zu hu hi yom uma na sur'.split())
# Hebrew words which are sung in every language
KNOWN_EVERYWHERE = set(
    'alleluia alleluja halleluja hallelujah halleluia aleluya aleluia amen osanna hosanna hosana '
    'israel israele sion zion gerusalemme jerusalem maranatha messia'.split())
# Words which show that a song is Hebrew. Without them a few other words could look like it by chance.
SURE_WORDS = set(
    'adonai adonay hashem elohim elohei elohay eloheinu elohenu elohecha baruch baruh barukh kol '
    'chol lecha shalom shalu shaalu shma shema yisrael melech meleh malkeinu malkenu olam haolam '
    'kadosh hakadosh kodesh hakodesh ruach yeshua yeshu mashiach hamashiach avinu shabbat shabat '
    'torah hallelu halelu hanissim hanisim nissim chasdo hasdo hodu yerushalayim yerushalaim '
    'tzion eretz haaretz shaddai asher echad ehad hineh hinei hine shir shiru zemer mizmor simcha '
    'simchat venismecha nagila havah hevenu heveinu alechem aleichem aleinu alenu hayom otcha '
    'bachayim chayim lechayim ohev ahavat roeh david shemo sheli shelo shelanu anachnu levavcha '
    'bimromav yaaseh gadol gibor rachamim kavod kvod shem hashamayim shamayim'.split())
# Words which are not used today, or which can be read in two ways: what is given to the services instead
EASIER = (('הפורקן', 'הגאולה'), ('פורקן', 'גאולה'), ('הפרקן', 'הגאולה'), ('שבת אחים', 'שאחים יושבים'),
          ('עורו', 'התעוררו'), ('כמכה', 'כמוך'))
# How the services write the name of God, which is not spoken
_GOD = re.compile(r"\b(?:Jehovah|Yahweh|Yahveh|YHWH|YHVH|Jahweh|Geova|Jahvè|Jahve|Yahvé|Jehová|Jéhovah|Jeová|Jehova|"
                  r"Iehova|Hashem|HaShem|G-d)\b")
_LORDS = {'en': 'Lord', 'it': 'Signore', 'es': 'Señor', 'fr': 'Seigneur', 'pt': 'Senhor', 'de': 'Herr', 'nl': 'Heer',
          'ro': 'Doamne'}
# What it costs to take one sound for another one
_NEAR = {frozenset(pair): cost for pair, cost in (
    ('iy', .1), ('xh', .35), ('xk', .6), ('vb', .7), ('sS', 1.0), ('oa', .5), ('ou', .5), ('ei', .4), ('ea', .55),
    ('pf', .8), ('cz', .4), ('cs', .7), ('zs', .7), ('td', .9), ('gk', 1.2), ('uv', .5), ('mn', 1.2), ('kc', 1.0),
    ('ai', 1.0), ('ey', .4), ('ui', .8), ('eo', 1.0), ('au', 1.0), ('tc', 1.2))}
_FREE = {'e': .22, 'h': .35, 'y': .35, 'i': .6, 'a': .9, 'o': .9, 'u': .9}
# The beginning of a word is heard better
_FREE_FIRST = {'e': .9, 'h': .5, 'y': 1.2, 'i': 1.2, 'a': 1.4, 'o': 1.4, 'u': 1.4}


def get_sound(word):
    """
    How a Hebrew word with its vowels is spoken today

    :param word: The word
    """
    word = unicodedata.normalize('NFD', word)
    groups = re.findall('([\u05d0-\u05ea])([\u05b0-\u05c7]*)', word)
    result = ''
    for index, (letter, marks) in enumerate(groups):
        is_last = index == len(groups) - 1
        has_dot = '\u05bc' in marks
        vowels = [mark for mark in marks if mark in _VOWELS]
        vowel = ''.join(_VOWELS[mark] for mark in vowels)
        following = groups[index + 1] if not is_last else ('', '')
        if letter == 'ו' and '\u05b9' in marks and result[-1:] not in tuple('aeiou'):
            result += 'o'
        elif letter == 'ו' and has_dot and not vowels and result[-1:] not in tuple('aeiou'):
            result += 'u'
        elif letter == 'י' and not vowels and not has_dot and index:
            # After a or o it is heard, like in "Adonai"
            if result[-1:] in ('a', 'o', 'u') and following[0] != 'ו':
                result += 'y'
        elif letter == 'ה' and is_last and not vowels:
            result += 'h' if has_dot else ''
        elif is_last and letter in 'חעה' and vowel == 'a' and result[-1:] in tuple('eiou'):
            result += 'a' + {'ח': 'x', 'ע': '', 'ה': 'h'}[letter]
        elif letter == 'ש':
            result += ('s' if '\u05c2' in marks else 'S') + vowel
        else:
            result += _SOUNDS.get(letter + '\u05bc' if has_dot else letter, _SOUNDS[letter]) + vowel
    return re.sub(r'(.)\1+', r'\1', result.replace('iy', 'i') if result.endswith('iy') else result)


def read_latin(word):
    """
    How a word with our letters is spoken, written like in get_sound

    :param word: The word
    """
    word = re.sub("['’‘`ʼʻ]", '', word.lower())
    word = unicodedata.normalize('NFC', word)
    result = ''
    while word:
        for text, sound in _LATIN:
            if word.startswith(text):
                result += sound
                word = word[len(text):]
                break
        else:
            letter = unicodedata.normalize('NFD', word[0])[0]
            result += {'x': 'x', 'c': 'k'}.get(letter, letter) if letter.isascii() and letter.isalpha() else ''
            word = word[1:]
    return re.sub(r'(.)\1+', r'\1', result)


def get_keys(sound):
    """
    The consonants of a word, without what is often written in another way
    """
    keys = set()
    for guttural in 'k', '':
        key = sound.replace('x', guttural)
        key = re.sub('[aeiouyh]', '', key).translate(str.maketrans('bSpczw', 'vsfssv'))
        keys.add(re.sub(r'(.)\1+', r'\1', key))
    return keys


@lru_cache(maxsize=20000)
def get_distance(first, second):
    """
    How different two words sound
    """
    row = [0.0]
    for index, letter in enumerate(second):
        row.append(row[-1] + (_FREE if index else _FREE_FIRST).get(letter, 2))
    for place, one in enumerate(first):
        previous, row = row, [row[0] + (_FREE if place else _FREE_FIRST).get(one, 2)]
        for index, other in enumerate(second):
            change = 0 if one == other else _NEAR.get(frozenset((one, other)), 2 if one not in 'aeiou' else 1.2)
            left_out = previous[index + 1] + (_FREE if place else _FREE_FIRST).get(one, 2)
            added = row[index] + (_FREE if index else _FREE_FIRST).get(other, 2)
            row.append(min(previous[index] + change, left_out, added))
    return row[-1]


class Words:
    """
    The Hebrew words which are known
    """
    def __init__(self, lines):
        """
        :param lines: For every word the Hebrew letters, how often it is there and its sounds, and then for every pair
        of
            words which often follow each other their numbers and how often
        """
        self.words, self.pair_lines, self.sounds, self.total = [], [], set(), 0
        # The words which follow each other in the songs which people have written down
        self.song_pairs = set()
        for line in lines:
            parts = line.split()
            if not parts or parts[0] == '#':
                continue
            if parts[0].isdigit():
                self.pair_lines.append(parts)
                continue
            self.words.append((parts[0], int(parts[1]), parts[2:]))
            self.total += int(parts[1])
            self.sounds.update(get_plain_sound(sound) for sound in parts[2:])

    @cached_property
    def pairs(self):
        """
        How often two words follow each other
        """
        pairs = {(self.words[int(first)][0], self.words[int(second)][0]): int(count)
                 for first, second, count in self.pair_lines}
        for pair in self.song_pairs:
            pairs[pair] = pairs.get(pair, 0) + 40
        return pairs

    @cached_property
    def keys(self):
        """
        The words by their consonants. It takes a moment, and is not needed to find out if something is Hebrew.
        """
        keys = {}
        for word, count, sounds in self.words:
            for sound in sounds:
                for key in get_keys(sound):
                    keys.setdefault(key, []).append((word, count, sound))
        return keys

    def has(self, sound):
        """
        Is there a word which sounds like this, also with a small word before it?
        """
        return any(sound.startswith(start) and len(sound) - len(start) > 2 and get_plain_sound(sound[len(start):]) in
                   self.sounds for start in ('', 've', 'va', 'u', 'ha', 'be', 'ba', 'le', 'la', 'Se', 'mi', 'me'))

    def find(self, sound, limit=8):
        """
        Find the words which sound like this

        :param sound: The sound, from read_latin
        :param limit: How many
        :return: A list with how bad it is, and the word in Hebrew
        """
        best = {}
        for start, prefix in [('', ''), *PREFIXES.items()]:
            if not sound.startswith(start) or len(sound) - len(start) < 2:
                continue
            rest = sound[len(start):]
            for key in get_keys(rest):
                for word, count, other in self.keys.get(key, ()):
                    # Very different ones do not have to be compared exactly
                    distance = get_distance(rest, other)
                    cost = distance * 3.2 - math.log(count / self.total) * .55 + (3.2 if start else 0)
                    if distance <= max(.75, len(rest) * .3) and cost < best.get(prefix + word, (99,))[0]:
                        best[prefix + word] = (cost, distance)
        return sorted((cost, word, distance) for word, (cost, distance) in best.items())[:limit]


@lru_cache(maxsize=1)
def get_words():
    """
    Load the words. It takes a moment, so it is only done when it is needed.
    """
    path = AppLocation.get_directory(AppLocation.AppDir) / 'core' / 'lib' / 'json' / 'hebrew.txt.gz'
    with gzip.open(path, 'rt', encoding='utf-8') as file:
        words = Words(file)
    words.song_pairs = _get_song_pairs(words)
    return words


def _get_song_pairs(words):
    """
    The words which follow each other in the archive of songs, written like the words which are known

    :param words: The words
    """
    from openlp.core.lib import hebrewsongs
    known = {}
    # The most frequent spelling is the first one
    for word, _, _ in sorted(words.words, key=lambda entry: -entry[1]):
        known.setdefault(re.sub('[וי]', '', word), word)
        known[word] = word
    pairs = set()
    for song in hebrewsongs.get_songs():
        for line in song.lines:
            written = [known.get(word) or known.get(re.sub('[וי]', '', word)) or word for word in line[1].split()]
            pairs.update(zip(written, written[1:]))
    return pairs


def get_plain_sound(sound):
    """
    The sound of a word without the differences which do not matter, to find it at once
    """
    return re.sub(r'(.)\1+', r'\1', re.sub('e|h$', '', sound.replace('x', 'h').replace('y', 'i')))


VERSE_NUMBERS = re.compile(r'\d+\s*[:,]\s*\d+')


def get_share(line, other_words=()):
    """
    How much of a line is Hebrew with our letters? It has to be fast, as it is asked for every song.

    :param line: The line
    :param other_words: The frequent words of other languages
    :return: From 0 to 1
    """
    if VERSE_NUMBERS.search(line):
        # "(Ger 31:8-9)" only looks like it
        return 0
    written = [word.lower() for word in WORD.findall(line)]
    # In every other language there are many of these. It is not needed to know any Hebrew to find that out.
    if not written or sum(word in other_words and word not in SHARED_WORDS for word in written) > len(written) * .1:
        return 0
    # Short words are the same in many languages
    sounds = {word: read_latin(word) for word in set(written)}
    sounds = {word: sound for word, sound in sounds.items() if len(sound) > 2 and word not in KNOWN_EVERYWHERE}
    total = sum(min(len(sound), 8) for sound in sounds.values())
    found = sum(min(len(sound), 8) for sound in sounds.values() if get_words().has(sound))
    return found / total if total else 0


def count_sure_words(lines):
    """
    How many words there are which are only Hebrew
    """
    return sum(re.sub("['’‘`ʼʻ]", '', word.lower()) in SURE_WORDS for word in WORD.findall(' '.join(lines)))


def find_hebrew(lines, other_words=()):
    """
    Find the lines which are Hebrew with our letters, also in a song which has other languages too

    :param lines: The lines
    :param other_words: The frequent words of other languages
    :return: For every line True or False
    """
    if count_sure_words(lines) < 2:
        return [False] * len(lines)
    shares = [get_share(line, other_words) for line in lines]
    result = [share > .65 for share in shares]
    if sum(result) < 2:
        return [False] * len(lines)
    # A line with some words which are not known goes with the lines beside it
    return [is_found or share > .4 and any(result[max(0, index - 1):index + 2])
            for index, (is_found, share) in enumerate(zip(result, shares))]


# How bad it is when a word is not found
UNKNOWN = 14


def convert_line(line, words=None):
    """
    Write a line with Hebrew letters

    :param line: The line with our letters
    :param words: The words which are known
    :return: The line, and how many of its words are known, from 0 to 1
    """
    return get_readings(line, 1, words)[0]


def get_readings(line, count, words=None, hints=None):
    """
    Write a line with Hebrew letters in the ways which are most likely

    :param line: The line with our letters. Words which are already in Hebrew stay as they are.
    :param count: How many ways
    :param words: The words which are known
    :param hints: What a word most likely is in Hebrew, and how much better it is, by its place in the line
    :return: A list with the line, and how many of its words are known, from 0 to 1
    """
    words = words or get_words()
    tokens = [(match.group(), match.start(), match.end()) for match in WORD.finditer(line)]
    sounds = [read_latin(token[0]) for token in tokens]
    # The best way so far, by the last word: how bad it is, the words, and how many were known
    ways = [{} for _ in range(len(tokens) + 1)]
    ways[0][''] = (0, [], 0)
    for index in range(len(tokens)):
        if not ways[index]:
            continue
        is_hebrew = bool(LETTERS.search(tokens[index][0]))
        choices = [(cost, word, 1, 1) for cost, word, _ in ([] if is_hebrew else words.find(sounds[index]))]
        hint, bonus = (hints or {}).get(tokens[index][1], (None, 0))
        if hint and not is_hebrew:
            # The words beside it can still show that it is another one
            best = min([choice[0] for choice in choices], default=UNKNOWN)
            choices = [choice for choice in choices if choice[1] != hint] + [(best - bonus, hint, 1, 1)]
        # "ha nissim" and "hallelu yah" can also be one word
        if index + 1 < len(tokens) and not is_hebrew and not LETTERS.search(tokens[index + 1][0]) and \
                line[tokens[index][2]:tokens[index + 1][1]].strip() in ('', '-', '־'):
            penalty = 1.5 if sounds[index] in PREFIXES else 6
            both = sounds[index] + sounds[index + 1]
            choices += [(cost + penalty, word, 2, 2) for cost, word, distance in words.find(both, 4) if distance < 1]
        pieces = re.split("['’‘`ʼʻ-]", tokens[index][0])
        if not is_hebrew and len(pieces) > 1 and all(len(piece) > 1 for piece in pieces):
            # "Baruch'Hu"
            parts = [words.find(read_latin(piece), 1) for piece in pieces]
            if all(parts):
                choices.append((sum(part[0][0] for part in parts) + 1.5, ' '.join(part[0][1] for part in parts), 1, 1))
        choices.append((0, tokens[index][0], 1, 1) if is_hebrew else (UNKNOWN, tokens[index][0], 1, 0))
        for cost, word, length, known in choices:
            for last, (old_cost, path, old_known) in ways[index].items():
                bonus = 1.2 * math.log(1 + words.pairs.get((last, word), 0))
                new = (old_cost + cost - bonus, path + [(word, index, length)], old_known + known)
                if word not in ways[index + length] or new[0] < ways[index + length][word][0]:
                    ways[index + length][word] = new
        for place in range(index + 1, min(index + 3, len(ways))):
            ways[place] = dict(sorted(ways[place].items(), key=lambda way: way[1][0])[:12])
    if not tokens:
        return [(line, 0)]
    results = []
    for _, path, known in sorted(ways[-1].values(), key=lambda way: way[0])[:count]:
        result, position = '', 0
        for word, index, length in path:
            result += line[position:tokens[index][1]].replace('-', ' ') + word
            position = tokens[index + length - 1][2]
        results.append((result + line[position:], known / len(tokens)))
    return results


def prepare(text, source):
    """
    Write a text so that a service understands it

    :param text: The text
    :param source: Its language, CODE or "he"
    :return: The text with Hebrew letters
    """
    if source == CODE:
        text = convert_line(text)[0]
    text = MARKS.sub('', text.replace('\u05be', ' '))
    for word, easier in EASIER:
        text = re.sub(rf'(?<![\u05d0-\u05ea]){word}(?![\u05d0-\u05ea])', easier, text)
    return text


def write_lord(text, language):
    """
    Write "Lord" where a service has written the name of God

    :param text: The translation
    :param language: Its language
    """
    return _GOD.sub(_LORDS[language], text) if language in _LORDS else text


def is_hebrew_script(text):
    """
    Is a text written with Hebrew letters?
    """
    return len(LETTERS.findall(text)) * 2 > sum(character.isalpha() for character in text)
