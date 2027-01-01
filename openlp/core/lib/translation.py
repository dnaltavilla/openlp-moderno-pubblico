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
Translate the words of a slide: how the lines are put together and taken apart again, and the services which translate.

The translation of a slide always has as many lines as the slide, so that it follows them when the slide is split.
"""
import base64
import ctypes
import gc
import hashlib
import html
import importlib.util
import json
import logging
import os
import re
import shutil
import sqlite3
import struct
import tempfile
import threading
import time
import zipfile
from collections import OrderedDict
from contextlib import closing
from functools import lru_cache
from pathlib import Path

import requests
from PySide6 import QtCore

from openlp.core.common.applocation import AppLocation
from openlp.core.common.httputils import download_file, get_proxy_settings
from openlp.core.common.i18n import translate
from openlp.core.common.path import create_paths
from openlp.core.common.platform import is_win
from openlp.core.display.render import TRANSLATION, arrange_translation, remove_html_and_strip, remove_tags    # noqa
from openlp.core.lib import hebrew, hebrewsongs, hebrewwords
from openlp.core.threading import ThreadWorker

log = logging.getLogger(__name__)

MODEL_URL = 'https://huggingface.co/quickmt/quickmt-{pair}/resolve/{revision}/{name}'
MYMEMORY_URL = 'https://api.mymemory.translated.net/get'
DEEPL_URLS = {True: 'https://api-free.deepl.com/v2/translate', False: 'https://api.deepl.com/v2/translate'}
# The limit of a request to MyMemory, in bytes
MYMEMORY_LIMIT = 480
# Songs are short, so more threads would only slow down the rest of OpenLP
THREADS = 2
# The version of the files of ctranslate2 which can be made smaller, and the types of their large numbers
PACKAGE_VERSION = 6
WEIGHT_TYPES = {0: '<f4', 4: '<f2'}
_compress_lock = threading.Lock()
PREVIEW_LINE = re.compile(r'\{preview\}.*?\{/preview\}', re.DOTALL)
# How often something is sung, like "(x4)", "2x" or "bis". It is not translated.
_TIMES = r'(?:[x×]\s?\d{1,2}|\d{1,2}\s?[x×])'
_REPEAT_WORDS = r'(?:\d{1,2}\s?(?:volte|volta|times|veces|fois|vezes|mal|ori|keer)|' \
    r'(?:bis|ter|rep(?:eat)?|rit|solo|coro|tutti)\.?)'
MARK = rf'(?:[(\[]\s*(?:{_TIMES}|{_REPEAT_WORDS})\s*[)\]]|(?<!\w){_TIMES}(?!\w)|\|{{1,2}}:|:?\|{{1,2}}|//+)'
MARKS_BEFORE = re.compile(rf'^(?:\s*{MARK}\s*)+', re.IGNORECASE)
MARKS_AFTER = re.compile(rf'(?:\s*(?:{MARK}|(?<=\s)bis\b\.?|…|\.\.\.+))+\s*$', re.IGNORECASE)
MARKS_INSIDE = re.compile(rf'\s*{MARK}', re.IGNORECASE)
WORD = re.compile(r"[^\W\d_]+['’](?:er|n|nly|r)\b|[^\W\d_]+['’]?|['’][^\W\d_]+")
# Languages which are written without spaces
NO_SPACES = ('ja', 'th', 'zh', 'zt')
# The languages have their usual codes, except for these
LOCALE_NAMES = {'zh': 'zh_Hans', 'zt': 'zh_Hant'}
# Without the country, which does not matter here
LANGUAGE_NAMES = {'en': 'English', 'es': 'Español', 'pt': 'Português'}
DEEPL_CODES = {'en': 'EN-GB', 'pt': 'PT-PT', 'zh': 'ZH-HANS', 'zt': 'ZH-HANT'}
MYMEMORY_CODES = {'zh': 'zh-CN', 'zt': 'zh-TW'}
# Words which start a part of a sentence, so that a line can start with them
CONJUNCTIONS = set('and but that who for because y e ed et und și şi dhe en ma che perché per porque que mais mas pero '
                   'weil dass denn care pentru sepse omdat dat qui car'.split())
# Words which keep their capital letter in the middle of a sentence
CAPITALISED = set('dio signore signor gesù cristo spirito padre santo santa re tu te god lord jesus christ spirit '
                  'father holy king you i dios señor jesús cristo espíritu dieu seigneur jésus deus senhor gott herr '
                  'dumnezeu domnul isus hristos'.split())
# A line which starts with one of these goes on with the sentence of the line before
PREPOSITIONS = set('di a da in con su per tra fra del dello della dei degli delle al allo alla ai agli alle dal dalla '
                   'dai nel nello nella nei nelle sul sulla of to on for from with at by into de du des au aux pour '
                   'dans avec sur en para por do no na zu mit im am von für auf din cu pe pentru la'.split())
SENTENCE_ENDS = ('.', '!', '?', '…', '。', '！', '？')
QUOTES = '"\'”’»)'
# Translations which were made in another way are not used any more
STORE_VERSION = 9
# Hebrew with its letters, and with ours
HEBREW = ('he', hebrew.CODE)
# What is also sung in English between Hebrew lines
ENGLISH_BESIDE_HEBREW = 'when there here was comes holy lord god king people waits praise sing glory beloved'
# Short words which are frequent in a language, to find out in which one a text is
COMMON_WORDS = {
    'it': 'il lo la gli le di che è e un una per con non sei mio mia tuo tua noi nel del della sono io tu ti mi più '
          'alla al dei ci si suo sua quando come',
    'en': 'the of and to in is you my your i we are for with his he me that all be on our will this it from not have',
    'es': 'el la los las de que es y un una por con no eres mi tu nos en del soy yo te me más su al cuando como para '
          'está hay señor',
    'fr': 'le la les de que est et un une pour avec ne pas tu mon ma ton ta nous dans du je te me plus son sa des au '
          'es qui sur',
    'pt': 'o a os as de que é e um uma por com não és meu minha teu tua nós no na do da eu te me mais seu sua ao dos '
          'para senhor',
    'de': 'der die das und ist ich du mein dein wir in den dem ein eine für mit nicht bist zu von mich dich uns sein '
          'auf er es',
    'ro': 'și şi al a ale de că este un o pentru cu nu ești eşti meu mea tău ta noi în din eu te mă mai lui la sunt '
          'când pe',
    'nl': 'de het een en is ik jij mijn jouw wij in van voor met niet bent u mij ons zijn op dat er te'}


class TranslationError(Exception):
    """
    The text could not be translated. The message is shown to the user.
    """


class PackageMissing(TranslationError):
    """
    The package of a language has not been downloaded
    """


def _load_catalogue():
    """
    Load the list of the packages
    """
    path = AppLocation.get_directory(AppLocation.AppDir) / 'core' / 'lib' / 'json' / 'translation.json'
    return json.loads(path.read_text(encoding='utf-8'))


def get_catalogue():
    """
    The packages which can be downloaded: for every pair of languages, like "it-en", its files with size and checksum
    """
    if not hasattr(get_catalogue, 'data'):
        get_catalogue.data = _load_catalogue()
    return get_catalogue.data


def get_languages():
    """
    The codes of the languages which can be translated without a connection
    """
    pairs = set(get_catalogue()['quickmt']) | set(get_catalogue()['argos'])
    return sorted({'en'} | {pair.split('-')[1] for pair in pairs} & {pair.split('-')[0] for pair in pairs})


def get_language_name(code):
    """
    The name of a language, in that language

    :param code: The code, like "it"
    """
    if code == hebrew.CODE:
        return translate('OpenLP.Translation', 'Hebrew with our letters (Al kol hanissim)')
    if code in LANGUAGE_NAMES:
        return LANGUAGE_NAMES[code]
    name = QtCore.QLocale(LOCALE_NAMES.get(code, code)).nativeLanguageName()
    return name[:1].upper() + name[1:] if name else code


def detect_language(lines, default):
    """
    Find out the language of a text by counting frequent words

    :param lines: The lines
    :param default: The language to use when it is not clear
    """
    if hebrew.is_hebrew_script(' '.join(lines)):
        return 'he'
    words = re.findall(r"[^\W\d_]+", ' '.join(lines).lower())
    scores = {code: sum(word in common for word in words)
              for code, common in ((code, set(text.split())) for code, text in COMMON_WORDS.items())}
    best = max(scores, key=scores.get)
    if scores[best] < 2 or scores[best] < scores.get(default, 0) * 1.3:
        return default
    return best


@lru_cache(maxsize=1)
def _get_common_words():
    """
    The frequent words of all the languages
    """
    return frozenset(word for text in COMMON_WORDS.values() for word in text.split())


def _is_short_hebrew(lines):
    """
    Is a text Hebrew with our letters, although it is too short for find_hebrew? "Hineh ma tov" is a song of two lines.

    :param lines: The lines
    """
    text = ' '.join(lines)
    words = {hebrew.read_latin(word) for word in WORD.findall(text) if word.lower() not in hebrew.KNOWN_EVERYWHERE}
    if len(words) < 2 or hebrew.get_share(text, _get_common_words()) <= .65:
        return False
    count = len(hebrew.WORD.findall(text))
    in_archive = sum(end - start for start, end, phrase in hebrewsongs.find_phrases(lines)[1]
                     if phrase and end > start + 1)
    known, sure = hebrewwords.get_known(text), hebrew.count_sure_words(lines)
    return in_archive * 2 >= count or known >= .5 and known * count + sure * 2 >= 4


def _find_known_hebrew(slides):
    """
    Find the slides where all the words sound like Hebrew and the dictionary has many of them. They are Hebrew also when
    there are no words which only Hebrew has.

    :param slides: The lines of every slide
    :return: For every line True or False
    """
    result, are_sure = [], []
    for lines in slides:
        words = {word.lower() for word in WORD.findall(' '.join(lines)) if word.lower() not in hebrew.KNOWN_EVERYWHERE}
        # It is asked for every song, so the dictionary is only used when the rest is right
        shares = [hebrew.get_share(line, _get_common_words()) for line in lines] if len(words) >= 2 else [0]
        is_hebrew = min(shares) > .4 and sum(shares) > .7 * len(shares)
        known = hebrewwords.get_known(' '.join(lines)) if is_hebrew else 0
        result.append((is_hebrew and known >= .3, len(lines)))
        are_sure.append(known >= .5 and known * len(words) >= 4)
    # One slide alone could be a coincidence
    is_enough = any(are_sure) and sum(is_hebrew for is_hebrew, _ in result) * 2 >= len(slides)
    return [is_hebrew and is_enough for is_hebrew, count in result for _ in range(count)]


def detect_languages(slides, default):
    """
    Find out the language of every slide of a song. It is the same one for all of them, but a song can also have verses
    in Hebrew with our letters.

    :param slides: The lines of every slide
    :param default: The language to use when it is not clear
    :return: A code for every slide
    """
    lines = [line for slide in slides for line in slide]
    marks = hebrew.find_hebrew(lines, _get_common_words())
    if not any(marks) and _is_short_hebrew(lines):
        marks = [True] * len(lines)
    marks = [is_hebrew or is_known for is_hebrew, is_known in zip(marks, _find_known_hebrew(slides))]
    others = [line for line, is_hebrew in zip(lines, marks) if not is_hebrew]
    language = detect_language(others, default) if others or not lines else default
    marks = iter(marks)
    return [hebrew.CODE if slide and sum(next(marks) for _ in slide) * 2 >= len(slide) else language
            for slide in slides]


def get_plain_lines(raw_text):
    """
    Get the words of a slide, a text for every line. The ones with nothing to translate are empty.

    :param raw_text: The text of the slide with its formatting tags
    """
    lines = PREVIEW_LINE.sub('', raw_text).split('\n')
    return ['' if line.strip() == '[---]' else remove_html_and_strip(remove_tags(line, can_remove_chords=True))
            for line in lines]


def get_words(raw_text):
    """
    Get the lines of a slide which have words
    """
    return [line for line in get_plain_lines(raw_text) if any(character.isalpha() for character in line)]


def get_key(lines):
    """
    The key of a text in the saved translations. It only depends on the words, so that a verse is translated once,
    wherever it is used.

    :param lines: The lines, from get_words
    """
    return hashlib.sha256('\n'.join(lines).encode()).hexdigest()


def add_translation(raw_text, translation):
    """
    Put the translation of every line after it

    :param raw_text: The text of the slide with its formatting tags
    :param translation: A translation for each one of the lines from get_words. It can have several lines too.
    """
    result, translation = [], list(translation)
    raw_lines, plain_lines = raw_text.split('\n'), get_plain_lines(raw_text)
    plain_lines += [''] * (len(raw_lines) - len(plain_lines))
    for raw_line, plain_line in zip(raw_lines, plain_lines):
        if translation and any(character.isalpha() for character in plain_line):
            text = translation.pop(0)
            if text:
                # The slash is there because the other line breaks are where a slide can be divided
                text = html.escape(text, quote=False).replace('\n', '<br/>')
                raw_line += f'<span class=translation>{text}</span>'
        result.append(raw_line)
    return '\n'.join(result)


def split_translation(page):
    """
    Separate the text of a page from its translation

    :param page: The text with the translation after every line
    :return: The text and the lines of the translation
    """
    return TRANSLATION.sub('', page), [
        html.unescape(text.replace('<br/>', '\n')) for text in TRANSLATION.findall(page)]


def split_marks(line):
    """
    Separate a line from what says how often it is sung and from the dots at its end, as nobody can translate these

    :param line: The line
    :return: What comes before the words, the words, what is between them as a list of the part of the line where it is
        (from 0 to 1) and its text, and what comes after the words
    """
    before, after = MARKS_BEFORE.search(line), None
    before = before.group() if before else ''
    line = line[len(before):]
    after = MARKS_AFTER.search(line)
    after = after.group() if after else ''
    line = line[:len(line) - len(after)]
    inside = [(match.start() / len(line), match.group()) for match in MARKS_INSIDE.finditer(line)]
    return before, MARKS_INSIDE.sub('', line), inside, after


def join_marks(text, before, inside, after):
    """
    Put back what split_marks has taken away

    :param text: The translation of the words
    """
    if not text:
        return ''
    for position, mark in reversed(inside):
        ends = [match.start() for match in re.finditer(r'\s|$', text)]
        end = min(ends, key=lambda value: abs(value - position * len(text)))
        text = text[:end] + mark + text[end:]
    return f'{before}{text}{after}'


def _write_like_word(word, text):
    """
    Give a word the capital letters of another one
    """
    if len(word) > 1 and word.isupper():
        return text.upper()
    return text[:1].upper() + text[1:] if word[:1].isupper() else text


def _get_word_data():
    """
    Load what is known about the words of songs
    """
    if not hasattr(_get_word_data, 'data'):
        path = AppLocation.get_directory(AppLocation.AppDir) / 'core' / 'lib' / 'json' / 'poetic.json'
        _get_word_data.data = json.loads(path.read_text(encoding='utf-8'))
    return _get_word_data.data


def get_fixed_translation(text, source, target):
    """
    Translate a line like "Santo, santo" or "Alleluia". Services need a sentence, and add words to these.

    :param text: The line
    :param source: Its language
    :param target: The language of the translation
    :return: The translation, or None if there are other words too
    """
    words = {group[source]: group[target] for group in _get_word_data()['fixed'] if source in group and target in group}
    if not all(match.group().lower() in words for match in WORD.finditer(text)):
        return None
    return WORD.sub(lambda match: _write_like_word(match.group(), words[match.group().lower()]), text)


def get_modern_text(text, language):
    """
    Write the words of a poem as they are written today: "Sol Cristo" is "Solo Cristo", and a service takes it for the
    sun or for a name

    :param text: The text
    :param language: Its language
    """
    data = _get_word_data().get(language)
    if not data:
        return text
    previous_word = ''

    def replace(match):
        """Get the word of today"""
        nonlocal previous_word
        written = match.group()
        word = written.lower().replace('’', "'")
        last_word, previous_word = previous_word, word
        for words, result in data['after'].get(word, []):
            if not words or last_word in words.split():
                return _write_like_word(written, result)
        for form in (word, word.strip("'")):
            if form in data['words']:
                return _write_like_word(written, data['words'][form])
        if word in data['keep']:
            return written
        for ending, result in data['endings']:
            if word.endswith(ending) and len(word) > len(ending):
                changed = written[:-len(ending)] + (result.upper() if len(word) > 1 and written.isupper() else result)
                return changed
        return written

    return WORD.sub(replace, text)


def replace_words(text, entries):
    """
    Use the words which the user wants

    :param text: The text
    :param entries: A list with what is replaced, as whole words, and what is written instead
    """
    for old, new in entries:
        text = re.sub(rf'(?<!\w){re.escape(old)}(?!\w)', lambda match: _write_like_word(match.group(), new), text,
                      flags=re.IGNORECASE)
    return text


def get_units(lines):
    """
    Group the lines into sentences. Songs have few full stops, so this is usually the whole slide: a line can not be
    understood on its own.

    :param lines: The lines
    :return: A list of lists of lines
    """
    units = []
    for line in lines:
        if units and not getattr(units[-1][-1], 'is_end', units[-1][-1].rstrip(QUOTES).endswith(SENTENCE_ENDS)):
            units[-1].append(line)
        else:
            units.append([line])
    return units


def join_lines(lines):
    """
    Make one sentence out of lines. Every line of a song starts with a capital letter and most have no comma at the end,
    which services take for unfinished sentences.

    :param lines: The lines of a unit
    """
    text = lines[0]
    if len(lines) > 1 and all(line.isupper() for line in lines):
        # Capital letters are not understood as well
        lines = [line.lower() for line in lines]
        text = lines[0].capitalize()
    for previous, line in zip(lines, lines[1:]):
        first_word = re.match(r"[^\W\d_]*", line).group().lower()
        if first_word and first_word not in CAPITALISED:
            line = line[:1].lower() + line[1:]
        last_word = re.search(r"[^\W\d_]*\W*$", previous).group().lower()
        has_mark = not previous[-1:].isalnum()
        is_continued = first_word in CONJUNCTIONS or first_word in PREPOSITIONS
        text += ' ' if has_mark or len(last_word) <= 2 or is_continued else ', '
        text += line
    return text


def split_like(lines, text, language=''):
    """
    Split a translation into as many lines as the original has, in similar places

    :param lines: The original lines
    :param text: The translation
    :param language: The language of the translation
    """
    text = text.strip()
    separator = '' if language in NO_SPACES and ' ' not in text else ' '
    words = text.split() if separator else list(text)
    if len(lines) == 1 or len(words) <= 1:
        return [text] + [''] * (len(lines) - 1)
    # The end of every word
    ends, position = [0], 0
    for word in words:
        position += len(word) + len(separator)
        ends.append(position)
    total = sum(len(line) for line in lines)
    targets, done = [], 0
    for line in lines[:-1]:
        done += len(line)
        targets.append(position * done / total)

    def get_cost(index, target):
        """How bad it is to end a line after some words"""
        word = words[index - 1]
        cost = abs(ends[index] - target)
        if word[-1] in ',.;:!?…，。、':
            cost -= 14
        elif separator and len(word) <= 3:
            # Do not end a line with an article or a preposition
            cost += 6
        if words[index].lower() in CONJUNCTIONS:
            cost -= 9
        return cost

    count = min(len(targets), len(words) - 1)
    # The best way to end the lines so far, by the number of words which are used
    best = {0: (0, [])}
    for number in range(count):
        following = {}
        for index in range(number + 1, len(words) - (count - number) + 1):
            cost = get_cost(index, targets[number])
            choices = [(old_cost + cost, old_ends + [index]) for end, (old_cost, old_ends) in best.items()
                       if end < index]
            if choices:
                following[index] = min(choices)
        best = following
    line_ends = [0, *min(best.values())[1], len(words)]
    result = [separator.join(words[start:end]) for start, end in zip(line_ends, line_ends[1:])]
    return result + [''] * (len(lines) - len(result))


def _write_like(line, text):
    """
    Write a line of a translation with the capital letter and the mark at the end which the original line has

    :param line: The original line
    :param text: The translation
    """
    if line[:1].isupper():
        text = text[:1].upper() + text[1:]
    if line[-1:].isalnum() and text.endswith((',', '.', '。', '，')) and not text.endswith('..'):
        text = text[:-1]
    return text


def get_slides(item):
    """
    Get the lines with words of every different slide of an item

    :param item: The service item
    """
    slides = {}
    for slide in item.slides:
        words = get_words(slide['text'])
        if words and 'songs_first_slide_type' not in (slide.get('metadata') or {}):
            slides[get_key(words)] = words
    return list(slides.values())


def can_translate(item, names=('songs', 'custom')):
    """
    Can this item be translated? Bibles are not, since there are much better translations of them.

    :param item: The service item, or None
    :param names: The plugins whose items can be translated
    """
    return bool(item) and item.is_text() and item.name in names and bool(get_slides(item))


def translate_song(service, slides, sources, target, glossary=(), corrected=None):
    """
    Translate slides which can be in different languages. The ones which are already in the wanted language get empty
    lines, so that nothing is shown twice.

    :param service: The service
    :param slides: A list with the lines of every slide
    :param sources: The language of every slide
    :param target: The language of the translation
    :param glossary: The words of the user, like in translate_slides
    :param corrected: The lines which the user has translated, like in translate_slides
    :return: The same list with the lines translated
    """
    result = [[''] * len(lines) for lines in slides]
    for source in dict.fromkeys(sources):
        if source != target:
            places = [index for index, one in enumerate(sources) if one == source]
            translated = translate_slides(service, [slides[index] for index in places], source, target, glossary,
                                          corrected)
            for index, lines in zip(places, translated):
                result[index] = lines
    return result


def translate_slides(service, slides, source, target, glossary=(), corrected=None):
    """
    Translate slides

    :param service: The service
    :param slides: A list with the lines of every slide
    :param source: The language of the text
    :param target: The language of the translation
    :param glossary: The words of the user: lists with the language of the translation where they are written, or an
        empty text for the ones of the songs, what is replaced and the new text
    :param corrected: A dictionary with the lines which the user has translated, from TranslationStore
    :return: The same list with the lines translated
    """
    corrected = corrected or {}
    song_words = [entry[1:] for entry in glossary if not entry[0]]
    translation_words = [entry[1:] for entry in glossary if entry[0] == target]
    marks = [[split_marks(line) for line in lines] for lines in slides]
    known = [[get_fixed_translation(words, source, target) if _has_words(words) else '' for _, words, _, _ in lines]
             for lines in marks]
    changed = [[get_modern_text(replace_words(words, song_words), source) for _, words, _, _ in lines]
               for lines in marks]
    if source in HEBREW:
        _translate_from_archive(service, changed, known, target)
    translated = _translate_words(service, [
        [_Line(words, after) for (_, _, _, after), words, text in zip(lines, new_lines, texts) if text is None]
        for lines, new_lines, texts in zip(marks, changed, known)], source, target)
    result = []
    for raw_lines, lines, texts, new_texts in zip(slides, marks, known, translated):
        new_texts = iter(new_texts)
        new_lines = [
            join_marks(replace_words(next(new_texts) if text is None else text, translation_words), before, inside,
                       after)
            for (before, _, inside, after), text in zip(lines, texts)]
        # What the user has written for a line is also used in the other slides which have it
        result.append([corrected.get(get_plain_line(raw_line), line) for raw_line, line in zip(raw_lines, new_lines)])
    return result


def _translate_from_archive(service, slides, known, target):
    """
    Translate the lines which are in the archive of Hebrew songs, and write the ones which are there in part in Hebrew

    :param service: The service, for the languages which the archive does not have
    :param slides: The words of every line of every slide, which are changed
    :param known: The translations or None, like the slides, which are changed
    :param target: The language of the translation
    """
    language = target if target in hebrewsongs.LANGUAGES else 'en'
    places = []
    for number, (lines, texts) in enumerate(zip(slides, known)):
        written = list(lines)
        translated, lines[:] = hebrewsongs.translate_lines(lines, language, split_like)
        for index, text in enumerate(translated):
            if texts[index] is None and text is not None:
                texts[index] = _write_like(written[index], text)
                places.append((number, index))
    if language != target and places:
        # From a good English sentence they are better than from Hebrew
        texts = service.translate([known[number][index] for number, index in places], language, target)
        for (number, index), text in zip(places, texts):
            known[number][index] = text


def needs_service(lines, source, target):
    """
    Is a service needed to translate a slide, or is everything known?

    :param lines: The lines
    :param source: The language of the slide
    :param target: The language of the translation
    """
    if source == target:
        return False
    if source not in HEBREW or target not in hebrewsongs.LANGUAGES:
        return True
    words = [text for text in (split_marks(line)[1] for line in lines) if _has_words(text)]
    return None in hebrewsongs.translate_lines(words, target, split_like)[0]


def get_plain_line(line):
    """
    A line without capital letters and marks, to find it again
    """
    return ' '.join(WORD.findall(line.casefold().replace('’', "'")))


def get_versions(services, lines, source, target, count=6):
    """
    Translate a slide in different ways, so that the user can choose

    :param services: The services
    :param lines: The lines of the slide
    :param source: Its language
    :param target: The language of the translation
    :param count: How many versions at most
    :return: A list with the lines of every version
    """
    if source == target:
        return []
    versions, error, is_latin = [], None, False
    text = join_lines(lines)
    texts = [text]
    if source in HEBREW:
        if not needs_service(lines, source, target):
            versions.append(translate_slides(None, [lines], source, target)[0])
        if source == hebrew.CODE:
            # The same sound can be different words
            text = join_lines(hebrewsongs.translate_lines(lines, 'en', split_like)[1])
            texts = hebrewwords.get_readings(text, 2) + [reading for reading, _ in hebrew.get_readings(text, 2)]
        is_latin = source == hebrew.CODE
        texts, source = list(dict.fromkeys(hebrew.prepare(one, 'he') for one in texts)), 'he'
    else:
        texts = list(dict.fromkeys([get_modern_text(text, source), text]))
    for service in services:
        try:
            results = service.get_versions(texts, source, target) if hasattr(service, 'get_versions') else \
                service.translate(texts, source, target)
        except TranslationError as service_error:
            error = service_error
            continue
        for result in results:
            result = hebrew.write_lord(' '.join(result.split()), target) if source == 'he' else result
            versions.append([_write_like(line, part) for line, part in zip(lines, split_like(lines, result, target))])
    if error and not versions:
        raise error
    if is_latin and target in hebrewwords.LANGUAGES:
        known = int(not needs_service(lines, hebrew.CODE, target))
        # The ones with the meaning of the most words come first, and then what the dictionary says word by word
        versions[known:] = sorted(versions[known:], reverse=True, key=lambda version: hebrewwords.get_score(
            text, ' '.join(version), target) or 0)
        if hebrewwords.get_known(text) >= .5:
            versions.insert(min(len(versions), known + 2), [
                _write_like(line, hebrewwords.translate_line(line, target)[0]) for line in lines])
    different = {get_plain_line(' '.join(version)): version for version in reversed(versions)}
    return [version for version in reversed(different.values()) if any(version)][:count]


def _has_words(text):
    """
    Is there something to translate?
    """
    return any(character.isalpha() for character in text)


class _Line(str):
    """
    The words of a line, which knows if the sentence ends with it
    """
    def __new__(cls, text, after):
        line = super().__new__(cls, text)
        line.is_end = text.rstrip(QUOTES).endswith(SENTENCE_ENDS) or '…' in after or '...' in after
        return line


def _translate_words(service, slides, source, target):
    """
    Translate slides without marks

    :param slides: A list with the lines of every slide
    :return: The same list with the lines translated
    """
    units = [get_units(lines) for lines in slides]
    flat_units = [unit for slide_units in units for unit in slide_units]
    texts = [join_lines(unit) if len(unit) > 1 or not unit[0].isupper() or len(unit[0]) <= 3
             else unit[0].lower().capitalize() for unit in flat_units]
    if source == hebrew.CODE:
        return _translate_latin_hebrew(service, slides, units, target)
    is_hebrew = source in HEBREW
    if is_hebrew:
        texts, source = [hebrew.prepare(text, source) for text in texts], 'he'
    translated = service.translate(texts, source, target) if texts else []
    if is_hebrew:
        translated = [hebrew.write_lord(text, target) for text in translated]
    result, position = [], 0
    for slide_units in units:
        lines = []
        for unit in slide_units:
            text = ' '.join(translated[position].split())
            position += 1
            if ' '.join(unit).isupper():
                text = text.upper()
            lines.extend(_write_like(line, part) for line, part in zip(unit, split_like(unit, text, target)))
        result.append(lines)
    return result


def _translate_latin_hebrew(service, slides, units, target):
    """
    Translate Hebrew with our letters. The dictionary writes the words which it knows with Hebrew letters, finds out if
    their meaning is in the translation, and translates word by word if the service has not understood them.

    :param slides: A list with the lines of every slide
    :param units: For every slide, its lines divided in sentences
    :return: The slides with the lines translated
    """
    language = target if target in hebrewwords.LANGUAGES else 'en'
    flat_units = [unit for slide_units in units for unit in slide_units]
    # Lines in another language, in the middle of the Hebrew ones
    others = [detect_other_language(unit) for unit in flat_units]
    results = [None] * len(flat_units)
    for other in sorted(set(filter(None, others))):
        places = [index for index, code in enumerate(others) if code == other]
        lines = [flat_units[index] for index in places]
        try:
            new = lines if other == language else _translate_words(service, lines, other, language)
        except TranslationError:
            # Nothing is known about this language, for example its package is missing
            new = lines
        for index, translated in zip(places, new):
            results[index] = list(translated)
    places = [index for index, result in enumerate(results) if result is None]
    texts = [join_lines(flat_units[index]) for index in places]
    prepared = [hebrew.prepare(hebrewwords.get_readings(text)[0], 'he') for text in texts]
    translated = _translate_and_clean(service, prepared, language)
    scores = [hebrewwords.get_score(text, new, language) for text, new in zip(texts, translated)]
    # The same sound can be different words. All of them are translated at once, which is much faster.
    places_again = [number for number, score in enumerate(scores)
                    if score is not None and score < hebrewwords.ENOUGH]
    readings = {number: hebrew.prepare(texts[number], hebrew.CODE) for number in places_again}
    places_again = [number for number in places_again if readings[number] != prepared[number]]
    try:
        others = _translate_and_clean(service, [readings[number] for number in places_again], language)
    except TranslationError:
        # It would only be better. An online service can have reached its limit in the meantime.
        others = []
    for number, other in zip(places_again, others):
        score = hebrewwords.get_score(texts[number], other, language)
        if score > scores[number]:
            translated[number], scores[number] = other, score
    for index, text, first, score in zip(places, texts, translated, scores):
        unit = flat_units[index]
        if hebrewwords.is_word_by_word_better(text, score):
            results[index] = [_write_like(line, hebrewwords.translate_line(line, language)[0]) for line in unit]
            continue
        if ' '.join(unit).isupper():
            first = first.upper()
        results[index] = [_write_like(line, part) for line, part in zip(unit, split_like(unit, first, language))]
    if language != target:
        # From a good English sentence they are better than from Hebrew
        results = [[' '.join(part.split()) for part in service.translate(lines, language, target)] for lines in results]
    flat = iter(results)
    return [[line for _ in slide_units for line in next(flat)] for slide_units in units]


def detect_other_language(lines):
    """
    Find out if some lines of a Hebrew slide are in another language

    :param lines: The lines
    :return: The code of the language, or None if they are Hebrew
    """
    words = [word for word in WORD.findall(join_lines(lines).lower()) if word not in hebrew.SHARED_WORDS]
    scores = {code: sum(word in common.split() for word in words)
              for code, common in (COMMON_WORDS | {'en': COMMON_WORDS['en'] + ' ' + ENGLISH_BESIDE_HEBREW}).items()}
    best = max(scores, key=scores.get)
    if scores[best] * 2 > len(words):
        return best
    if hebrew.count_sure_words(lines) or hebrewwords.get_known(join_lines(lines)) >= .5:
        return None
    return best if scores[best] else None


def _translate_and_clean(service, texts, language):
    """
    Translate texts with Hebrew letters

    :param service: The service
    :param texts: The texts
    :param language: The language of the translation
    """
    if not texts:
        return []
    # The packages have learned from subtitles, where "# ... #" is something which is sung
    return [' '.join(hebrew.write_lord(text, language).replace('#', ' ').split())
            for text in service.translate(texts, 'he', language)]


def protect(text):
    """
    Encrypt a key with the account of Windows, so that nobody else can read it in the settings

    :param text: The text
    :return: The encrypted text, or an empty one if this is not possible here
    """
    return _use_data_protection('CryptProtectData', text.encode(), base64.b64encode).decode() if text else ''


def unprotect(text):
    """
    Get the text back from protect
    """
    try:
        return _use_data_protection('CryptUnprotectData', base64.b64decode(text), bytes).decode() if text else ''
    except ValueError:
        return ''


def _use_data_protection(name, data, convert):
    """
    Call the data protection of Windows
    """
    if not is_win():
        return b''

    class Blob(ctypes.Structure):
        """The structure of Windows for some bytes"""
        _fields_ = [('size', ctypes.c_uint32), ('data', ctypes.POINTER(ctypes.c_char))]

    source, result = Blob(len(data), ctypes.create_string_buffer(data, len(data))), Blob()
    if not getattr(ctypes.windll.crypt32, name)(ctypes.byref(source), None, None, None, None, 0, ctypes.byref(result)):
        return b''
    try:
        return convert(ctypes.string_at(result.data, result.size))
    finally:
        ctypes.windll.kernel32.LocalFree(result.data)


def get_packages_path():
    """
    The folder of the packages
    """
    return Path(AppLocation.get_data_path()) / 'translationmodels'


def get_route(source, target):
    """
    The packages which are needed. Everything goes through English.

    :param source: The language of the text
    :param target: The language of the translation
    """
    source = 'he' if source == hebrew.CODE else source
    if source == target:
        return []
    return [pair for pair in (f'{source}-en', f'en-{target}') if pair != 'en-en']


def get_package_route(source, target):
    """
    The packages to offer for a language. Songs in other languages can also be translated into the usual one, and most
    of them are in English.

    :param source: The usual language of the songs
    :param target: The language of the translation
    """
    return get_route(source if source != target else 'en' if target != 'en' else 'es', target)


def is_installed(pair):
    """
    Check if a package has been downloaded

    :param pair: The languages, like "it-en"
    """
    return (get_packages_path() / pair / 'model.bin').is_file()


def get_download_size(pairs):
    """
    How much has to be downloaded for some packages, in bytes. It is 0 if they are all there.
    """
    size = 0
    for pair in pairs:
        if not is_installed(pair):
            catalogue = get_catalogue()
            if pair in catalogue['quickmt']:
                size += sum(file_size for file_size, _ in catalogue['quickmt'][pair]['files'].values())
            elif pair in catalogue['argos']:
                size += catalogue['argos'][pair]['size']
    return size


def remove_package(pair):
    """
    Delete a package
    """
    shutil.rmtree(get_packages_path() / pair, ignore_errors=True)


def is_local_available():
    """
    Check if the engine is installed, without loading it as it needs memory
    """
    return all(importlib.util.find_spec(name) is not None for name in ('ctranslate2', 'sentencepiece'))


class LocalService:
    """
    Translates on this computer. The packages are only in memory while they are used.
    """
    name = 'local'

    def translate(self, texts, source, target):
        """
        Translate some texts

        :param texts: The texts
        :param source: The language of the texts
        :param target: The language of the translation
        """
        route = get_route(source, target)
        for pair in route:
            if not is_installed(pair):
                raise PackageMissing(translate('OpenLP.Translation', 'The language package "{pair}" is not installed.'
                                               ).format(pair=pair))
        for pair in route:
            texts = self._translate_pair(texts, pair)
            if pair == 'he-en':
                texts = [hebrew.write_lord(text, 'en') for text in texts]
        return texts

    def get_versions(self, texts, source, target):
        """
        Translate some texts in different ways, the best ones first

        :param texts: The texts, which are ways to write the same one
        :param source: The language of the texts
        :param target: The language of the translation
        """
        # This also checks the packages
        results = self.translate(texts, source, target)
        for number, pair in enumerate(get_route(source, target)):
            texts = self._translate_pair(texts, pair, 3 if number == 0 else 2)
            if pair == 'he-en':
                texts = [hebrew.write_lord(text, 'en') for text in texts]
            texts = list(dict.fromkeys(texts))
        return results + texts

    @staticmethod
    def _translate_pair(texts, pair, count=1):
        """
        Translate with one package

        :param texts: The texts
        :param pair: The package
        :param count: How many translations to make of every text. They come one after the other.
        """
        # With this library of Intel the engine needs 650 MB more, and is not faster. It is read when it is loaded.
        os.environ.setdefault('CT2_USE_MKL', '0')
        import ctranslate2
        import sentencepiece
        folder = get_packages_path() / pair
        # The names are given as data and not as paths, because the libraries do not support accents in them on Windows
        processors = [sentencepiece.SentencePieceProcessor(model_proto=next(
            folder / name for name in names if (folder / name).is_file()).read_bytes())
            for names in (('src.spm.model', 'joint.spm.model'), ('tgt.spm.model', 'joint.spm.model'))]
        compress_package(folder)
        translator = ctranslate2.Translator(_get_native_path(folder), compute_type='int8', inter_threads=1,
                                            intra_threads=THREADS)
        try:
            # The models know sentences, and leave out something when there is more than one
            sentences = [[sentence for sentence in re.split(r'(?<=[.!?…])\s+', text) if sentence] for text in texts]
            tokens = [processors[0].encode(sentence, out_type=str) for group in sentences for sentence in group]
            if not tokens:
                return texts
            results = translator.translate_batch(
                tokens, beam_size=4, num_hypotheses=count, max_batch_size=8, repetition_penalty=1.1,
                max_decoding_length=max(len(words) for words in tokens) * 3 + 10)
            # Some models have words with their marks left, when they are not in the vocabulary of the text
            translated = [[processors[1].decode(tokens).replace('\u2581', ' ').strip()
                           for tokens in result.hypotheses] for result in results]
        finally:
            translator.unload_model()
            del translator
            gc.collect()
        result, position = [], 0
        for group in sentences:
            parts = translated[position:position + len(group)]
            result.extend(' '.join(part[min(number, len(part) - 1)] for part in parts) for number in range(count))
            position += len(group)
        return result


def compress_package(folder):
    """
    Save the weights of a package in the form in which they are used, one byte for every number.

    Otherwise the engine does this every time it loads the package, which needs almost a gigabyte of memory for a moment
    and a second of the processor. The translations stay the same, and the file gets much smaller.

    :param folder: The folder of the package
    :return: True if it was done now
    """
    path = Path(folder) / 'model.bin'
    new_path = path.with_name('model.bin.small')
    with _compress_lock:
        try:
            with path.open('rb') as source:
                if not _has_large_weights(source):
                    return False
                source.seek(0)
                with new_path.open('wb') as target:
                    _write_small_weights(source, target)
            os.replace(new_path, path)
            return True
        except Exception:
            # There is no room, or another program has the file. It also works as it is.
            log.exception('Unable to compress the package {name}'.format(name=path.parent.name))
            new_path.unlink(missing_ok=True)
            return False


def _read_number(source, kind):
    """
    Read a number from the file of a package
    """
    return struct.unpack('<' + kind, source.read(struct.calcsize(kind)))[0]


def _read_variables(source):
    """
    Go through the file of a package, see ModelSpec of ctranslate2. After every step the file is at the data.

    :param source: The file, after its first part
    :return: The raw name, the sizes, the type and the number of bytes of every variable
    """
    for _ in range(_read_number(source, 'I')):
        name = source.read(_read_number(source, 'H'))
        sizes = [_read_number(source, 'I') for _ in range(_read_number(source, 'B'))]
        kind, length = _read_number(source, 'B'), _read_number(source, 'I')
        position = source.tell()
        yield name, sizes, kind, length
        source.seek(position + length)


def _is_large_weight(name, sizes, kind):
    """
    Check if it is a table with more than one byte for every number
    """
    return name.endswith(b'/weight\0') and len(sizes) == 2 and kind in WEIGHT_TYPES


def _read_head(source):
    """
    Read the part before the variables

    :return: Its bytes
    """
    if _read_number(source, 'I') != PACKAGE_VERSION:
        raise ValueError('Unknown version of the file')
    source.seek(_read_number(source, 'H') + 4, os.SEEK_CUR)
    length = source.tell()
    source.seek(0)
    return source.read(length)


def _has_large_weights(source):
    """
    Check if the file of a package can be made smaller
    """
    if _read_number(source, 'I') != PACKAGE_VERSION:
        return False
    source.seek(0)
    _read_head(source)
    return any(_is_large_weight(name, sizes, kind) for name, sizes, kind, _ in _read_variables(source))


def _write_small_weights(source, target):
    """
    Write the file of a package with small weights
    """
    import numpy
    target.write(_read_head(source))
    count_position = target.tell()
    target.write(bytes(4))
    count = 0

    def write(name, sizes, kind, data):
        target.write(struct.pack('<H', len(name)) + name + struct.pack('<B', len(sizes)) +
                     struct.pack(f'<{len(sizes)}I', *sizes) + struct.pack('<BI', kind, len(data)) + data)

    for name, sizes, kind, length in _read_variables(source):
        data = source.read(length)
        count += 1
        if _is_large_weight(name, sizes, kind):
            values = numpy.frombuffer(data, WEIGHT_TYPES[kind]).reshape(sizes).astype(numpy.float32)
            # The same calculation as in ctranslate2
            largest = numpy.abs(values).max(axis=1)
            largest[largest == 0] = 127
            scale = numpy.float32(127) / largest
            data = numpy.rint(values * scale[:, None]).astype(numpy.int8).tobytes()
            write(name[:-1] + b'_scale\0', [sizes[0]], 0, scale.astype('<f4').tobytes())
            count += 1
            kind = 1
        write(name, sizes, kind, data)
    # What has more than one name
    target.write(source.read())
    target.seek(count_position)
    target.write(struct.pack('<I', count))


def _get_native_path(path):
    """
    Get a path without accents, which every library can open
    """
    text = str(path)
    if is_win() and not text.isascii():
        buffer = ctypes.create_unicode_buffer(1024)
        if ctypes.windll.kernel32.GetShortPathNameW(text, buffer, len(buffer)):
            text = buffer.value
    return text


class MyMemoryService:
    """
    Translates on the internet without an account, up to 5000 characters a day
    """
    name = 'mymemory'

    def translate(self, texts, source, target):
        """
        Translate some texts, see LocalService.translate
        """
        return [' '.join(self._translate_text(part, source, target) for part in self._split(text)) for text in texts]

    @staticmethod
    def _split(text):
        """
        Split a text which is too long for a request
        """
        parts = ['']
        for word in text.split():
            if len(f'{parts[-1]} {word}'.encode()) > MYMEMORY_LIMIT:
                parts.append('')
            parts[-1] = f'{parts[-1]} {word}'.strip()
        return parts

    @staticmethod
    def _translate_text(text, source, target):
        """
        Translate a part. The service also returns sentences which anybody can add to it, and some of them are obscene.
        So only the automatic translation is used, whatever the service thinks is best.
        """
        languages = '|'.join(MYMEMORY_CODES.get(code, code) for code in (source, target))
        for attempt in range(3):
            data = _request('get', MYMEMORY_URL, params={'q': text, 'langpair': languages, 'mt': 1})
            if data.get('quotaFinished') or str(data.get('responseStatus')) == '429':
                raise TranslationError(translate('OpenLP.Translation', 'The free online service has reached its limit '
                                                 'for today. Download the language package to go on.'))
            for match in data.get('matches') or []:
                if match.get('created-by') == 'MT!' and match.get('segment', text).strip() == text:
                    return html.unescape(match['translation'])
            time.sleep(0.3 * (attempt + 1))
        raise TranslationError(translate('OpenLP.Translation', 'The free online service has no translation for this '
                                         'text: {text}').format(text=text))


class DeepLService:
    """
    Translates on the internet with the key of the user
    """
    name = 'deepl'

    def __init__(self, key):
        """
        :param key: The key of the account
        """
        self.key = key

    def translate(self, texts, source, target):
        """
        Translate some texts, see LocalService.translate
        """
        if not self.key:
            raise TranslationError(translate('OpenLP.Translation', 'Enter the key of DeepL in the settings first.'))
        result = []
        for start in range(0, len(texts), 50):
            data = _request('post', DEEPL_URLS[self.key.endswith(':fx')],
                            headers={'Authorization': f'DeepL-Auth-Key {self.key}'},
                            json={'text': texts[start:start + 50], 'source_lang': source.upper().replace('ZT', 'ZH'),
                                  'target_lang': DEEPL_CODES.get(target, target.upper())})
            result.extend(entry['text'] for entry in data.get('translations', []))
        if len(result) != len(texts):
            raise TranslationError(translate('OpenLP.Translation', 'The answer of the service is not complete.'))
        return result


def _request(method, url, **arguments):
    """
    Ask a service on the internet
    """
    try:
        response = requests.request(method, url, timeout=15, proxies=get_proxy_settings(), **arguments)
        if response.status_code == 403:
            raise TranslationError(translate('OpenLP.Translation', 'The service has refused the request. Check the '
                                             'key.'))
        if response.status_code in (429, 456):
            raise TranslationError(translate('OpenLP.Translation', 'The online service has reached its limit.'))
        response.raise_for_status()
        return response.json()
    except (requests.RequestException, ValueError) as error:
        # The key could be in the text of the error, so only its type is saved
        log.error('Translation service: %s', type(error).__name__)
        raise TranslationError(translate('OpenLP.Translation', 'The online service does not answer. Check the '
                                         'connection.')) from None


class TranslationStore:
    """
    The translations which have been made. The ones which the user has corrected are never replaced by a service.
    """
    def __init__(self, path=None):
        """
        :param path: The database
        """
        self.path = Path(path or Path(AppLocation.get_data_path()) / 'translations' / 'translations.sqlite')
        self.cache = OrderedDict()
        # The languages which the user has chosen, by the key of the slide. They are read when they are needed.
        self.sources = None

    def _connect(self):
        """
        Open the database
        """
        if not self.path.exists():
            create_paths(self.path.parent)
        connection = sqlite3.connect(self.path, timeout=10)
        connection.execute('CREATE TABLE IF NOT EXISTS translations (key TEXT NOT NULL, language TEXT NOT NULL, '
                           'source TEXT NOT NULL, lines TEXT NOT NULL, service TEXT NOT NULL, '
                           'PRIMARY KEY (key, language))')
        version = connection.execute('PRAGMA user_version').fetchone()[0]
        if version < STORE_VERSION:
            # The corrections of the user are always kept
            with connection:
                if version < 3:
                    # They were made line by line
                    connection.execute("DELETE FROM translations WHERE service != 'manual'")
                # Hebrew was taken for another language, or the archive did not have it yet
                rows = connection.execute("SELECT key, source FROM translations WHERE service != 'manual'").fetchall()
                connection.executemany("DELETE FROM translations WHERE key = ? AND service != 'manual'", [
                    (key,) for key, source in rows
                    if hebrew.count_sure_words([source]) or hebrew.is_hebrew_script(source) or
                    any(hebrew.get_share(line, _get_common_words()) > .65 for line in source.split('\n'))])
            connection.execute('CREATE TABLE IF NOT EXISTS sources (key TEXT NOT NULL PRIMARY KEY, '
                               'language TEXT NOT NULL)')
            connection.execute(f'PRAGMA user_version = {STORE_VERSION}')
        return connection

    def get(self, lines, language):
        """
        Get the translation of a slide

        :param lines: The lines of the slide
        :param language: The language of the translation
        :return: The lines of the translation, or None
        """
        key = (get_key(lines), language)
        if key in self.cache:
            self.cache.move_to_end(key)
            return self.cache[key]
        if not self.path.exists():
            return None
        with closing(self._connect()) as connection:
            row = connection.execute('SELECT lines FROM translations WHERE key = ? AND language = ?', key).fetchone()
        if not row:
            return None
        self._remember(key, json.loads(row[0]))
        return self.cache[key]

    def _remember(self, key, lines):
        """
        Keep the last ones in memory
        """
        self.cache[key] = lines
        while len(self.cache) > 500:
            self.cache.popitem(last=False)

    def save(self, entries, language, service):
        """
        Save translations

        :param entries: A list with a tuple for every slide: its lines and their translation
        :param language: The language of the translation
        :param service: The name of the service, or "manual" if it comes from the user
        """
        with closing(self._connect()) as connection, connection:
            for lines, translation in entries:
                key = get_key(lines)
                connection.execute(
                    'INSERT INTO translations VALUES (?, ?, ?, ?, ?) ON CONFLICT (key, language) DO UPDATE SET '
                    'lines = excluded.lines, service = excluded.service '
                    "WHERE translations.service != 'manual' OR excluded.service = 'manual'",
                    (key, language, '\n'.join(lines), json.dumps(translation, ensure_ascii=False), service))
                self.cache.pop((key, language), None)

    def get_source(self, lines):
        """
        Get the language which the user has chosen for a slide

        :param lines: The lines of the slide
        :return: The code of the language, or None if it has to be found out
        """
        if self.sources is None:
            self.sources = {}
            if self.path.exists():
                with closing(self._connect()) as connection:
                    self.sources = dict(connection.execute('SELECT key, language FROM sources'))
        return self.sources.get(get_key(lines)) if self.sources else None

    def set_source(self, slides, language):
        """
        Save in which language a text is. Its automatic translations have to be made again.

        :param slides: The lines of every slide
        :param language: The code of the language, or None to find it out
        """
        keys = [(get_key(lines),) for lines in slides]
        with closing(self._connect()) as connection, connection:
            connection.executemany('DELETE FROM sources WHERE key = ?', keys)
            if language:
                connection.executemany('INSERT OR REPLACE INTO sources VALUES (?, ?)',
                                       [(*key, language) for key in keys])
            connection.executemany("DELETE FROM translations WHERE key = ? AND service != 'manual'", keys)
        self.cache.clear()
        self.sources = None

    def get_corrected_lines(self, language):
        """
        Get the lines which the user has translated, for the other slides where they are. Short ones can mean something
        else in another place.

        :param language: The language of the translation
        :return: A dictionary, by the text from get_plain_line
        """
        if not self.path.exists():
            return {}
        with closing(self._connect()) as connection:
            rows = connection.execute("SELECT source, lines FROM translations WHERE service = 'manual' AND "
                                      'language = ? ORDER BY rowid', (language,)).fetchall()
        result = {}
        for source, lines in rows:
            lines = json.loads(lines)
            if '\n' in lines[-1]:
                # There are more lines than in the text, so they do not have to be beside what they translate
                continue
            for line, text in zip(source.split('\n'), lines):
                plain_line = get_plain_line(line)
                if text and plain_line.count(' ') >= 2:
                    result[plain_line] = text
        return result

    def forget_word(self, language, text):
        """
        Remove the translations with a word, to have them made again. The corrections of the user stay.

        :param language: The language of the translation where the word is, or an empty text if it is in the songs
        :param text: The word
        """
        if not self.path.exists():
            return
        with closing(self._connect()) as connection, connection:
            for key, row_language, source, lines in connection.execute(
                    "SELECT key, language, source, lines FROM translations WHERE service != 'manual'").fetchall():
                where = source if not language else '\n'.join(json.loads(lines)) if language == row_language else ''
                if re.search(rf'(?<!\w){re.escape(text)}(?!\w)', where, re.IGNORECASE):
                    connection.execute('DELETE FROM translations WHERE key = ? AND language = ?', (key, row_language))
                    self.cache.pop((key, row_language), None)

    def forget(self, slides, language):
        """
        Remove translations to have them made again. The corrections of the user stay.

        :param slides: The lines of every slide
        :param language: The language of the translation
        """
        with closing(self._connect()) as connection, connection:
            for lines in slides:
                key = (get_key(lines), language)
                connection.execute("DELETE FROM translations WHERE key = ? AND language = ? AND service != 'manual'",
                                   key)
                self.cache.pop(key, None)


class PackageDownloadWorker(ThreadWorker):
    """
    Downloads packages
    """
    progress = QtCore.Signal(int)
    finished = QtCore.Signal(bool)

    def __init__(self, pairs):
        """
        :param pairs: The packages, like ["it-en"]
        """
        super().__init__()
        self.pairs = [pair for pair in pairs if not is_installed(pair)]
        self.total = max(1, get_download_size(self.pairs))
        self.done = 0
        self.is_cancelled = False
        self.last_percent = -1

    def start(self):
        """
        Download the packages one after the other
        """
        is_ready = False
        try:
            create_paths(get_packages_path())
            for pair in self.pairs:
                self._download_package(pair)
            is_ready = not self.is_cancelled
        except Exception:
            if not self.is_cancelled:
                log.exception('Unable to get a language package')
        self.finished.emit(is_ready)
        self.quit.emit()

    def _download_package(self, pair):
        """
        Download, check and put in its place. It is there only when it is complete.
        """
        catalogue = get_catalogue()
        with tempfile.TemporaryDirectory(dir=get_packages_path(), prefix='download_') as temporary_folder:
            folder = Path(temporary_folder)
            if pair in catalogue['quickmt']:
                package = catalogue['quickmt'][pair]
                new_folder = folder / pair
                new_folder.mkdir()
                for name, (size, checksum) in package['files'].items():
                    self._download_file(MODEL_URL.format(pair=pair, revision=package['revision'], name=name),
                                        new_folder / name, size, checksum)
            else:
                package = catalogue['argos'][pair]
                self._download_file(package['url'], folder / 'package.zip', package['size'])
                new_folder = self._extract_argos(folder / 'package.zip', folder / pair)
            if self.is_cancelled:
                raise TranslationError('Cancelled')
            remove_package(pair)
            shutil.move(new_folder, get_packages_path() / pair)

    def _download_file(self, url, path, size, checksum=None):
        """
        Download a file and check it
        """
        self.file_size = 0
        # The checksums of the big files are SHA-256, the others are the ones of git
        download_file(self, url, path, sha256=checksum if checksum and len(checksum) == 64 else None)
        if self.is_cancelled:
            raise TranslationError('Cancelled')
        if not path.exists() or path.stat().st_size != size:
            raise TranslationError(f'Unexpected size of {path.name}')
        if checksum and len(checksum) == 40:
            content = path.read_bytes()
            digest = hashlib.sha1(f'blob {len(content)}\0'.encode() + content, usedforsecurity=False).hexdigest()
            if digest != checksum:
                raise TranslationError(f'Unexpected content of {path.name}')
        self.done += size

    @staticmethod
    def _extract_argos(archive_path, new_folder):
        """
        Take what is needed from a package of Argos Translate
        """
        new_folder.mkdir()
        with zipfile.ZipFile(archive_path) as archive:
            for member in archive.infolist():
                parts = Path(member.filename).parts
                if len(parts) == 2 and parts[1] == 'sentencepiece.model':
                    name = 'joint.spm.model'
                elif len(parts) == 3 and parts[1] == 'model' and not member.is_dir():
                    name = parts[2]
                else:
                    continue
                with archive.open(member) as source, (new_folder / name).open('wb') as target:
                    shutil.copyfileobj(source, target)
        if not (new_folder / 'joint.spm.model').is_file():
            raise TranslationError('This kind of package is not supported')
        return new_folder

    def update_progress(self, count, block_size):
        """
        Called while downloading
        """
        percent = min(100, (self.done + count * block_size) * 100 // self.total)
        if percent != self.last_percent:
            self.last_percent = percent
            self.progress.emit(percent)

    def stop(self):
        """
        Cancel the download
        """
        self.is_cancelled = True
