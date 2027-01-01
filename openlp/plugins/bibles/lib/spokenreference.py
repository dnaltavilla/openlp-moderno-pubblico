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
The :mod:`~openlp.plugins.bibles.lib.spokenreference` module finds Bible references in recognised speech, in Italian and
in English. The words of the other languages are in :mod:`~openlp.plugins.bibles.lib.spokenwords`.

The words are first turned into a short code (numbers, and one letter for "chapter", "verse", "to" ...) so that all the
ways to say a reference are described by a few patterns. To teach it another way to say a book, add it to ``BOOKS``.
"""
import difflib
import re
from dataclasses import dataclass
from functools import lru_cache
from unicodedata import normalize

from openlp.plugins.bibles.lib.spokenwords import WORDS, get_numbers

# The id of the book in the resources of OpenLP, and how it is called. The names of the books which have a number are
# without it.
BOOKS = {
    1: 'genesi genesis', 2: 'esodo exodus', 3: 'levitico leviticus', 4: 'numeri numbers',
    5: 'deuteronomio deuteronomy', 6: 'giosue joshua', 7: 'giudici judges', 8: 'rut ruth', 15: 'esdra ezra',
    16: 'neemia nehemiah', 17: 'ester esther', 18: 'giobbe job', 19: 'salmo salmi psalm psalms',
    20: 'proverbi proverbs', 21: 'ecclesiaste qoelet qohelet ecclesiastes',
    22: 'cantico_cantici cantico song_songs song_solomon', 23: 'isaia isaiah', 24: 'geremia jeremiah',
    25: 'lamentazioni lamentations', 26: 'ezechiele ezekiel', 27: 'daniele daniel', 28: 'osea hosea', 29: 'gioele joel',
    30: 'amos', 31: 'abdia obadiah', 32: 'giona jonah', 33: 'michea micah', 34: 'naum nahum', 35: 'abacuc habakkuk',
    36: 'sofonia zephaniah', 37: 'aggeo haggai', 38: 'zaccaria zechariah zachariah', 39: 'malachia malachi',
    40: 'matteo matthew', 41: 'marco mark', 42: 'luca luke', 43: 'giovanni john', 44: 'atti_apostoli atti acts',
    45: 'romani romans', 48: 'galati galatians', 49: 'efesini ephesians', 50: 'filippesi philippians',
    51: 'colossesi colossians', 56: 'tito titus', 57: 'filemone philemon', 58: 'ebrei hebrews', 59: 'giacomo james',
    65: 'giuda jude', 66: 'apocalisse revelation revelations', 67: 'giuditta judith', 68: 'sapienza wisdom',
    69: 'tobia tobit', 70: 'siracide sirach', 71: 'baruc baruch'}
# Several books with the same name, in order
NUMBERED_BOOKS = {
    (9, 10): 'samuele samuel', (11, 12): 're kings', (13, 14): 'cronache cronaca cronica chronicles',
    (46, 47): 'corinzi corinthians', (52, 53): 'tessalonicesi thessalonians', (54, 55): 'timoteo timothy',
    (60, 61): 'pietro peter', (62, 63, 64): 'giovanni john', (72, 73): 'maccabei maccabees'}
# How the small models of Vosk write the names which they do not know. As these can be other words, they need a chapter
# and they are always uncertain.
SOUNDS_LIKE = {
    'rat': 8, 'malattia': 39, 'sonia': 36, 'fonia': 36, 'ebrea': 15, 'cieli': 26, 'axe': 44, 'ax': 44,
    'dude': 65, 'malika': 39, 'newham': 34, 'mike_a': 33, 'have_a_cook': 35, 'feel_him_and': 57, 'is_he_keel': 26,
    'for_libyans': 50, 'collisions': 51, 'sposi': 28, 'non': 34, 'hai_un': 37, 'ai_un': 37, 'a_gesu': 37, 'ad_da': 31,
    'ad_di': 31, 'a_via': 31, 'dia': 31, 'via': 31, 'sacra_via': 38}
# The recogniser does not have these names, and it can not learn new words. It has other words which sound the same.
# They are only offered to it the second time, when nothing but references is possible.
STAND_INS = {'a geo': 'aggeo', 'ab dia': 'abdia', 'abd dia': 'abdia', 'nahum': 'naum', 'so fonia': 'sofonia',
             'sofo nia': 'sofonia', 'ruth': 'rut', 'ose a': 'osea'}
# A short part of them which is left when the word before ends with the same sound. It could be another word, too, so it
# needs a chapter.
STAND_IN_PARTS = {'geo': 'aggeo', 'ose': 'osea'}
# The books which can not be understood the first time
STAND_IN_BOOKS = (31, 34, 36, 37)
# These are said so often that they only are a name when the chapter and the verse come after it
ONLY_WITH_VERSE = ('non', 'hai_un', 'ai_un', 'a_gesu')
# These are also common words, so they are only books after a number
NEED_NUMBER = ('re', 'kings')
SINGLE_CHAPTER_BOOKS = (31, 57, 63, 64, 65)
PSALMS = 19
NUMBERS_BOOK = 4
# These names are nothing else than a book, so with a number they are a reference: "Deuteronomio sei". The names of
# persons and of peoples, and common words, could be anything: "Marco tre", "atti due".
ONLY_BOOKS = {1, 2, 3, 5, 21, 23, 24, 25, 26, 28, 31, 34, 35, 36, 37, 39, 48, 49, 50, 51, 57, 66, 70}
# What is said before a reference. When there is nothing else in the sentence, it is one.
LEAD_INS = set('leggiamo leggere leggo leggete lettura andiamo andate apriamo aprite prendiamo prendete vediamo vedete '
               'troviamo trovate torniamo passiamo testo passo brano bibbia oggi adesso ora poi fratelli sorelle '
               'read reading turn open go let us bible now then'.split())

ORDINALS = {'prima': 1, 'primo': 1, 'first': 1, 'seconda': 2, 'secondo': 2, 'second': 2, 'terza': 3, 'terzo': 3,
            'third': 3}
# These words never change the meaning. "Letter" and "book" stand between the number and the name.
FILLERS = set('il lo la i gli le l del dello della dei degli delle dell di d nel nello nella nei in ai agli alla alle '
              'the of at lettera libro epistola letter epistle book paolo paul san santo saint apostolo '
              'profeta prophet vangelo gospel according'.split())
CODES = {'C': 'capitolo capitoli chapter chapters', 'V': 'versetto versetti verso versi verse verses versus',
         'T': 'a al all ai fino to through thru until', 'F': 'da dal dall dalla dai from', 'A': 'e ed and'}
CODES = {word: code for code, words in CODES.items() for word in words.split()}

AFTER_BOOK = re.compile(r' (?P<c>(?:[TF] )*C )?(?:F )?(?P<chapter>\d+)(?= )'
                        r'(?: (?P<v>(?:[TFA] )*V )?(?:F )?(?P<verse>\d+)(?= )'
                        r'(?: (?P<link>T|A) (?:T )?(?:V )?(?P<end>\d+)(?= ))?)?')
VERSE_AFTER_BOOK = re.compile(r' (?:[TFA] )*V (?:F )?(?P<verse>\d+)(?= )'
                              r'(?: (?P<link>T|A) (?:T )?(?:V )?(?P<end>\d+)(?= ))?')
BEFORE_BOOK = re.compile(r'(?: V (?:F )?(?P<verse>\d+)(?: (?P<link>T|A) (?P<end>\d+))?)?(?: [TF])* '
                         r'C (?P<chapter>\d+) (?:[TF] )?$')


@dataclass(frozen=True)
class SpokenReference(object):
    """
    A reference which was heard. The verses are empty for a whole chapter.
    """
    book_id: int
    chapter: int
    verses: tuple = ()
    is_range: bool = False
    confidence: float = 1.0

    @property
    def key(self):
        """What makes it different from the others"""
        return self.book_id, self.chapter, self.verses, self.is_range

    def is_more_precise(self, other):
        """
        Check if this is the other one with the verses added
        """
        return (self.book_id, self.chapter) == (other.book_id, other.chapter) and bool(self.verses) and \
            self.key != other.key and (not other.verses or self.verses[0] == other.verses[0] and not other.is_range)


def _get_numbers():
    """
    Get the numbers as they are written in one word
    """
    units = 'zero uno due tre quattro cinque sei sette otto nove dieci undici dodici tredici quattordici quindici ' \
            'sedici diciassette diciotto diciannove'.split()
    numbers = {word: number for number, word in enumerate(units)}
    for index, ten in enumerate('venti trenta quaranta cinquanta sessanta settanta ottanta novanta'.split()):
        value = (index + 2) * 10
        numbers[ten] = value
        for unit in range(1, 10):
            numbers[(ten[:-1] if unit in (1, 8) else ten) + units[unit]] = value + unit
    for word, number in list(numbers.items()):
        if number:
            numbers['cento' + word] = 100 + number
            if word[0] in 'uo':
                numbers['cent' + word] = 100 + number
    numbers['cento'] = 100
    english = 'one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen ' \
              'seventeen eighteen nineteen'.split()
    numbers.update({word: number + 1 for number, word in enumerate(english)})
    numbers.update({ten: (index + 2) * 10 for index, ten in
                    enumerate('twenty thirty forty fifty sixty seventy eighty ninety'.split())})
    return numbers


NUMBERS = _get_numbers()


def _get_chapter_ordinals():
    """
    Get the words which say which chapter it is
    """
    words = 'primo secondo terzo quarto quinto sesto settimo ottavo nono decimo'.split()
    ordinals = {word: number for number, word in enumerate(words, 1)}
    for word, number in NUMBERS.items():
        if 10 < number <= 150 and word[-1] in 'aeio' and not word.endswith('ty'):
            stem = word if word.endswith(('tre', 'sei')) else word[:-1]
            ordinals[f'{stem}esimo'] = number
    words = 'first second third fourth fifth sixth seventh eighth ninth tenth eleventh twelfth thirteenth fourteenth ' \
            'fifteenth sixteenth seventeenth eighteenth nineteenth twentieth'.split()
    return ordinals | {word: number for number, word in enumerate(words, 1)}


# What the recogniser writes for a number now and then. It only counts right after "chapter" or "verse".
MISHEARD_NUMBERS = {'quadro': 4}
# What it writes for "verse". It only counts between the numbers of the chapter and of the verse.
MISHEARD_VERSE = ('perfetto', 'attraverso', 'settore', 'sito')
# "The third chapter"
CHAPTER_ORDINALS = _get_chapter_ordinals()
# A name which was written in another way has to be so similar to the one of a book
LEAST_SIMILAR = 0.72
# A sentence which is not longer is heard again when there is a number in it
MAX_SHORT_SENTENCE = 6
# How certain a name is which was written in another way, and how certain it is when a chapter and a verse come after it
SOUND = 0.55
SOUND_WITH_VERSE = 0.68
# How certain a reference has to be when one of two texts is chosen
SURE = 0.75
ORDINALS_IT = ('primo', 'prima', 'secondo', 'seconda', 'terzo', 'terza')
ENGLISH_TENS = ('twenty', 'thirty', 'forty', 'fifty', 'sixty', 'seventy', 'eighty', 'ninety')
ENGLISH_UNITS = ('one', 'two', 'three', 'four', 'five', 'six', 'seven', 'eight', 'nine')
ENGLISH_NUMBERS = {*ENGLISH_TENS, *ENGLISH_UNITS, 'ten', 'eleven', 'twelve', 'thirteen', 'fourteen', 'fifteen',
                   'sixteen', 'seventeen', 'eighteen', 'nineteen'}


def get_words(text):
    """
    Get the words without accents and punctuation
    """
    text = ''.join(char for char in normalize('NFKD', text.lower()) if ord(char) < 0x300 or ord(char) > 0x36f)
    text = re.sub(r"(\d)\s*:\s*(\d)", r'\1 \2', text)
    return re.findall(r'\d+|[^\W\d_]+', text)


def _move_ordinals(words):
    """
    Write "the third chapter" as "chapter three"
    """
    result = list(words)
    for index in range(len(words) - 1):
        following = words[index + 2] if index + 2 < len(words) else ''
        if words[index] in CHAPTER_ORDINALS and CODES.get(words[index + 1]) in ('C', 'V') and \
                not following.isdigit() and following not in NUMBERS:
            result[index:index + 2] = words[index + 1], str(CHAPTER_ORDINALS[words[index]])
    return result


def _join_numbers(words):
    """
    Replace the words of numbers by digits
    """
    words = _move_ordinals(words)
    result = []
    index = 0
    while index < len(words):
        word = words[index]
        following = words[index + 1] if index + 1 < len(words) else ''
        value = NUMBERS.get(word)
        if value is None and index and CODES.get(words[index - 1]) in ('C', 'V'):
            value = MISHEARD_NUMBERS.get(word)
        if index and CODES.get(words[index - 1]) in ('C', 'V'):
            # "Verse two" and "verse four" sound like this
            value = {'to': 2, 'too': 2, 'for': 4}.get(word, value)
        if value is None:
            result.append(word)
        elif following == 'hundred':
            index += 1
            value *= 100
            if index + 2 < len(words) and words[index + 1] == 'and' and words[index + 2] in NUMBERS:
                index += 1
            if index + 1 < len(words) and NUMBERS.get(words[index + 1], 100) < 100:
                index += 1
                value += NUMBERS[words[index]]
                if words[index] in ENGLISH_TENS and index + 1 < len(words) and words[index + 1] in ENGLISH_UNITS:
                    index += 1
                    value += NUMBERS[words[index]]
            result.append(str(value))
        else:
            if word in ENGLISH_TENS and following in ENGLISH_UNITS or \
                    word == 'cento' and 0 < NUMBERS.get(following, 0) < 100:
                index += 1
                value += NUMBERS[following]
            result.append(str(value))
        index += 1
    return result


class Vocabulary(object):
    """
    The words of references in some languages
    """
    def __init__(self, language=None):
        """
        :param language: One of the languages in WORDS, or None for Italian and English
        """
        words = WORDS.get(language)
        books, numbered_books = (words['books'], words['numbered']) if words else (BOOKS, NUMBERED_BOOKS)
        self.book_names = {name: book_id for book_id, names in books.items() for name in names.split()}
        self.numbered_names = {name: ids for ids, names in numbered_books.items() for name in names.split()}
        self.long_names = [name for name in [*self.book_names, *self.numbered_names]
                           if len(name) > 5 and '_' not in name]
        # Shorter names are similar to too many words
        self.guessed_names = [name for name in [*self.book_names, *self.numbered_names]
                              if len(name) > 3 and '_' not in name]
        if words:
            self.sounds_like = {}
            self.need_number = words['need_number']
            self.ordinals = {name: number for number, names in words['ordinals'].items() for name in names.split()}
            self.fillers = set(words['fillers'].split())
            self.codes = {word: code for code, names in words['codes'].items() for word in names.split()}
            self.gospel = words.get('gospel', ('', ()))
            self.numbers = get_numbers(language) | words.get('phrases', {})
            self.longest_number = max(map(len, self.numbers))
            self.join_numbers = self._join_phrases
        else:
            self.sounds_like = SOUNDS_LIKE
            self.need_number = NEED_NUMBER
            self.ordinals = ORDINALS
            self.fillers = FILLERS
            self.codes = CODES
            self.gospel = ('giovanni', ('primo', 'secondo', 'terzo'))
            self.join_numbers = _join_numbers

    def _join_phrases(self, words):
        """
        Replace the words of numbers by digits. The longest number is taken: "treinta y uno" is 31.
        """
        result = []
        index = 0
        while index < len(words):
            for length in range(min(self.longest_number, len(words) - index), 0, -1):
                number = self.numbers.get(tuple(words[index:index + length]))
                if number:
                    result.append(str(number))
                    index += length
                    break
            else:
                result.append(words[index])
                index += 1
        return result

    def find_book(self, words, index):
        """
        Find the name of a book

        :param words: All the words
        :param index: Where the name should start
        :return: The name, how many words it has, and how sure it is
        """
        word = words[index]
        pair = f'{word}_{words[index + 1]}' if index + 1 < len(words) else ''
        if pair in self.book_names:
            return pair, 2, 1.0
        if word in self.book_names or word in self.numbered_names:
            return word, 1, 1.0
        # A name which is not in the dictionary of the recogniser arrives misspelled. Something else has to show that it
        # is a reference.
        following = words[index + 1] if index + 1 < len(words) else ''
        if len(word) > 5 and (following.isdigit() or self.codes.get(following) == 'C'):
            match = difflib.get_close_matches(word, self.long_names, 1, 0.8)
            if match:
                return match[0], 1, 0.7
        for length in (1, 2, 3, 4):
            name = '_'.join(words[index:index + length])
            following = self.codes.get(''.join(words[index + length:index + length + 1]))
            if name in self.sounds_like and (following == 'C' or following == 'V' and
                                             self.sounds_like[name] in SINGLE_CHAPTER_BOOKS):
                return name, length, SOUND
        return self.guess_book(words, index)

    def guess_book(self, words, index):
        """
        Find the name of a book which is most similar to the one or two words right before "chapter". Nobody can list
        all the ways in which a name is misunderstood.

        :param words: All the words
        :param index: Where the name should start
        :return: The same as :meth:`find_book`
        """
        for length in (1, 2):
            following = words[index + length:index + length + 1]
            part = words[index:index + length]
            if not following or self.codes.get(following[0]) != 'C' or any(
                    word.isdigit() or word in self.codes or word in self.ordinals or word in LEAD_INS or
                    word in COMMON_WORDS for word in part):
                continue
            match = difflib.get_close_matches(''.join(part), self.guessed_names, 1, LEAST_SIMILAR)
            if match:
                return match[0], length, SOUND
        return None, 0, 0


# What is often said around a reference. When only references can be recognised, these words would become names of
# books.
COMMON_WORDS = (
    'leggiamo leggere leggo legge lettura andiamo apriamo aprite prendiamo prendete vediamo vedete troviamo trovate '
    'continuiamo passiamo torniamo iniziamo dice scritto scrive parola signore dio gesu bibbia testo passo brano oggi '
    'adesso ora poi quando come questo questa quello che non per con noi voi tutti insieme nostro sempre dove siamo '
    'abbiamo parla parlando fratelli sorelle chiesa popolo quindi allora ancora anche perche ci si un una').split()


@lru_cache(maxsize=None)
def get_reference_phrases():
    """
    Get everything which can be a part of a reference in Italian. The recogniser listens a second time to a sentence and
    only knows these phrases, as it loses short or rare names among all the words of the language: "Primo Re capitolo
    tre" becomes "primo capitolo tre".
    """
    # The first name is the Italian one
    phrases = [names.split()[0].replace('_', ' ') for names in BOOKS.values()]
    phrases += [f'{phrase} capitolo' for phrase in phrases]
    phrases += [*STAND_INS, *(f'{words} capitolo' for words in STAND_INS), 'la bibbia', 'la bibbia in']
    phrases += ['salmi', 'qoelet', 'cantico', 'atti', 'atti degli apostoli', 'cantico dei cantici']
    phrases += [*'il lo la i gli le del della dei degli delle di nel nella in ai agli alla alle al dal dai da a e fino '
                'lettera libro paolo san santo apostolo profeta vangelo secondo capitoli versi versetti'.split(),
                *COMMON_WORDS, *ORDINALS_IT]
    # The recogniser knows some numbers only with their accent, and some only in two words
    numbers = [re.sub('(?<=.)tre$', 'tr\u00e9', re.sub('^cento(?=.)', 'cento ', name))
               for name, value in NUMBERS.items()
               if value <= 176 and name not in ENGLISH_NUMBERS and not re.match('cent[^o]', name)]
    phrases += [f'{name} capitolo' for name, value in CHAPTER_ORDINALS.items() if name[-1] == 'o' and value <= 50]
    # A short number is lost less often as a part of a phrase
    phrases += [f'{word}{number}' for word in ('', 'capitolo ', 'versetto ') for number in numbers]
    for names in NUMBERED_BOOKS.values():
        name = names.split()[0]
        phrases.append(name)
        for masculine, feminine in (('primo', 'prima'), ('secondo', 'seconda'), ('terzo', 'terza')):
            phrases += [f'{masculine} {name}', f'{feminine} {name}']
            phrases += [f'{masculine} libro {of} {name}' for of in ('dei', 'delle', 'di')]
            phrases += [f'{feminine} {of} {name}' for of in ('di', 'ai', 'a')]
            phrases += [f'{feminine} lettera {of} {name}' for of in ('di', 'ai', 'a')]
    return tuple(dict.fromkeys(phrases))


def may_have_reference(text):
    """
    Check if it is worth listening to an Italian sentence again

    :param text: What was understood the first time
    """
    words = _join_numbers(get_words(text))
    return any(CODES.get(word) in ('C', 'V') for word in words) or sum(word.isdigit() for word in words) > 1 or \
        any(word.isdigit() for word in words) and len(words) <= MAX_SHORT_SENTENCE or \
        words[-1:] and words[-1] in MISHEARD_NUMBERS or \
        any(word.isdigit() for word in words) and any(word in ORDINALS or get_vocabulary().find_book(words, index)[0]
                                                      for index, word in enumerate(words))


def choose_text(text, second_text):
    """
    Choose what to believe when an Italian sentence was heard twice

    :param text: What was understood with all the words of the language
    :param second_text: What was understood with only the words of references
    :return: The second one if it has a reference which the first one has lost
    """
    second_text = _replace_stand_ins(second_text)
    first_text, text = text, _correct_names(text, second_text)
    words = _join_numbers(get_words(text))
    numbers = {int(word) for word in words if word.isdigit()} | {MISHEARD_NUMBERS.get(word) for word in words}
    # In a long sentence the numbers can belong to anything: "il primo riguarda la cena di sabato alle otto"
    sure = SURE if len(words) <= MAX_SHORT_SENTENCE else 0.81
    certain = [reference for reference in find_references(text, 'it') if reference.confidence >= sure]
    has_verse = any(CODES.get(word) == 'V' or word in MISHEARD_VERSE for word in words)
    # The first time the rest of the sentence was understood too: "Giovanni ha cinque anni". So nothing was lost.
    names = get_vocabulary().book_names
    known = {names[word] for word in words if names.get(word, 0) not in {0, *ONLY_BOOKS}}
    if 'numero' in words:
        # "Song number seven" is not the book of Numbers
        known.add(NUMBERS_BOOK)
    second = [reference for reference in find_references(second_text, 'it')
              # The numbers are recognised well the first time too, so they show that nothing was made up
              if reference.confidence >= sure and (reference.verses or reference.book_id not in known) and
              ({reference.chapter, *reference.verses} - ({1} if reference.book_id in SINGLE_CHAPTER_BOOKS else set()) <=
               numbers or
               # Only the number of the verse was lost: "versi toto"
               has_verse and any(reference.is_more_precise(old) for old in certain))]
    if len(second) > len(certain) or any(new.is_more_precise(old) for new in second for old in certain):
        return second_text
    if [(new.chapter, new.verses) for new in second] == [(old.chapter, old.verses) for old in certain] and any(
            new.book_id in STAND_IN_BOOKS and new.book_id != old.book_id for new, old in zip(second, certain)):
        # The first time it can only be another book: "Gioele" instead of "Aggeo"
        return second_text
    if text != first_text and find_references(text, 'it') == find_references(second_text, 'it'):
        return second_text
    return text


def _replace_stand_ins(text):
    """
    Write the names of the books which the recogniser does not have

    :param text: What was understood with only the words of references
    """
    text = re.sub(rf"\b(?:{'|'.join(STAND_INS)})\b", lambda match: STAND_INS[match.group()], text)
    return re.sub(rf"\b(?:{'|'.join(STAND_IN_PARTS)})\b(?= (?:a |al |ai )?capitolo\b)",
                  lambda match: STAND_IN_PARTS[match.group()], text)


def _correct_names(text, second_text):
    """
    Write the name of a book as it was understood the second time, if the first time it was only something similar. The
    numbers of the first time are better.

    :param text: What was understood with all the words of the language
    :param second_text: What was understood with only the words of references
    """
    vocabulary = get_vocabulary()
    names = {vocabulary.book_names[word]: word for word in get_words(second_text) if word in vocabulary.book_names}
    words = text.split()
    for index, word in enumerate(words):
        book_id = vocabulary.sounds_like.get(word)
        if book_id in names and word not in ONLY_WITH_VERSE:
            words[index] = names[book_id]
    return ' '.join(words)


@lru_cache(maxsize=None)
def get_vocabulary(language=None):
    """
    Get the words of a language

    :param language: The code of the language. Italian and English are together, as many names are used in both.
    """
    return Vocabulary(language)


def _get_verses(match):
    """
    Get the verses from a match of one of the patterns

    :return: The verses, and whether they are the first and the last one of a range
    """
    verse, end = match.group('verse'), match.group('end')
    if not verse:
        return (), False
    verse, end = int(verse), int(end or 0)
    if end <= verse:
        return (verse,), False
    return (verse, end), match.group('link') == 'T' or end == verse + 1


def find_references(text, language=None):
    """
    Find all the references in a text

    :param text: What was said
    :param language: The code of the language
    :return: A list of SpokenReference in the order they were said. The ones which share a name, and are only told
        apart by a number which was not heard, are all returned with a low confidence.
    """
    vocabulary = get_vocabulary(language if language in WORDS else None)
    all_words = vocabulary.join_numbers(get_words(text))
    # "Vangelo secondo Giovanni" is not the second book of John
    all_words = [word for index, word in enumerate(all_words)
                 if not (word in ('secondo', 'according', 'segundo') and index and
                         all_words[index - 1] in ('vangelo', 'gospel', 'evangelho'))]
    words = [word for word in all_words if word not in vocabulary.fillers]
    codes = [vocabulary.codes.get(word, word) for word in words]
    codes = ['V' if word in MISHEARD_VERSE and codes[index - 2:index - 1] == ['C'] and words[index - 1].isdigit() and
             ''.join(words[index + 1:index + 2]).isdigit() else word for index, word in enumerate(codes)]
    references = []
    # Where the words which were not used yet start
    start = 0
    index = 0
    while index < len(words):
        name, length, certainty = vocabulary.find_book(words, index)
        if not name:
            index += 1
            continue
        first = index
        number = 0
        previous_is_digit = False
        if name in vocabulary.numbered_names and index:
            previous = words[index - 1]
            previous_is_digit = previous.isdigit()
            number = vocabulary.ordinals.get(previous, 0)
            if previous.isdigit() and name not in vocabulary.book_names:
                number = int(previous)
            # "Secondo Giovanni" is the gospel, the letters are feminine in Italian
            if name == vocabulary.gospel[0] and previous in vocabulary.gospel[1]:
                number = 0
            if number:
                first -= 1
        if number:
            ids = vocabulary.numbered_names[name]
            ids = ids[number - 1:number]
        elif name in vocabulary.book_names:
            ids = (vocabulary.book_names[name],)
        elif name in vocabulary.sounds_like:
            ids = (vocabulary.sounds_like[name],)
        else:
            ids = () if name in vocabulary.need_number else vocabulary.numbered_names[name]
        index += length
        if not number and name in vocabulary.numbered_names and name not in vocabulary.book_names and \
                codes[index + 1:index + 2] == ['C'] and words[index] in vocabulary.ordinals:
            # "The book of Kings, the first one, chapter three"
            number = vocabulary.ordinals[words[index]]
            ids = vocabulary.numbered_names[name][number - 1:number]
            index += 1
        if not ids:
            continue
        # The spaces around make sure that only whole numbers match
        following = ' ' + ' '.join(codes[index:index + 12]) + ' '
        previous = ' ' + ' '.join(codes[max(start, first - 8):first]) + ' '
        before = BEFORE_BOOK.search(previous)
        after = AFTER_BOOK.match(following)
        if before and not (after and after.group('c')):
            chapter = int(before.group('chapter'))
            verse_match = VERSE_AFTER_BOOK.match(following) or before
            verses, is_range = _get_verses(verse_match)
            certainty *= 0.95
            end = verse_match.end() if verse_match is not before else 0
        elif after:
            chapter = int(after.group('chapter'))
            verses, is_range = _get_verses(after)
            end = after.end()
            is_explicit = after.group('c') or after.group('v')
            if ids == (PSALMS,) and not is_explicit and chapter == 1 and verses and verses[0] > 6:
                # "Psalm one nineteen"
                chapter, verses, is_range = 100 + verses[0], (), False
            if verses:
                certainty *= 0.95 if is_explicit else 0.85
            elif after.group('c') or ids == (PSALMS,):
                certainty *= 0.85
            else:
                rest = {*words[:first], *words[index + len(following[:end].split()):]}
                is_alone = rest <= LEAD_INS
                if is_alone or number and name not in vocabulary.need_number and not previous_is_digit:
                    # "Seconda Cronache ventidue"
                    certainty *= 0.8
                elif ids[0] in ONLY_BOOKS:
                    certainty *= 0.75
                else:
                    # "Marco tre" can be anything
                    certainty *= 0.5
        elif ids[0] in SINGLE_CHAPTER_BOOKS and VERSE_AFTER_BOOK.match(following):
            after = VERSE_AFTER_BOOK.match(following)
            chapter, end = 1, after.end()
            verses, is_range = _get_verses(after)
            certainty *= 0.9
        else:
            continue
        if name in ONLY_WITH_VERSE and not verses:
            continue
        if verses and after and after.groupdict().get('c') and after.group('v') and certainty < SOUND:
            certainty = SOUND_WITH_VERSE * 0.95
        if ids[0] in SINGLE_CHAPTER_BOOKS and not verses and after and not after.groupdict().get('c') and chapter > 1:
            chapter, verses = 1, (chapter,)
        # What was used cannot be part of the next reference
        index += len(following[:end].split())
        start = index
        for book_id in ids:
            references.append(SpokenReference(book_id, chapter, verses, is_range,
                                              round(certainty * (0.55 if len(ids) > 1 else 1), 2)))
    return references
