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
The :mod:`~openlp.plugins.songs.lib.textstructure` module recognises the verses, choruses and other sections of plain
text, whether it was pasted, read from an image or typed on a remote. It has no user interface.

New section names can be recognised by adding them to :data:`SECTION_NAMES`, or for one call only with the
``extra_names`` parameter.
"""
import re
from dataclasses import dataclass, field

from openlp.plugins.songs.lib import VerseType
from openlp.plugins.songs.lib.textcleanup import clean_text, remove_brackets

# The section names which are recognised, without accents and in lower case, and the verse tag they stand for
SECTION_NAMES = {
    'verso': 'v', 'strofa': 'v', 'verse': 'v', 'stanza': 'v', 'str': 'v', 'estrofa': 'v', 'strophe': 'v',
    'couplet': 'v',
    'coro': 'c', 'ritornello': 'c', 'rit': 'c', 'refrain': 'c', 'chorus': 'c', 'cor': 'c', 'ref': 'c',
    'coro finale': 'c', 'ritornello finale': 'c', 'final chorus': 'c', 'last chorus': 'c', 'estribillo': 'c',
    'ponte': 'b', 'bridge': 'b', 'special': 'b', 'puente': 'b',
    'pre-coro': 'p', 'pre coro': 'p', 'precoro': 'p', 'pre-ritornello': 'p', 'pre ritornello': 'p',
    'pre-chorus': 'p', 'pre chorus': 'p', 'prechorus': 'p', 'pre-cor': 'p',
    'introduzione': 'i', 'intro': 'i',
    'finale': 'e', 'ending': 'e', 'outro': 'e', 'coda': 'e', 'fin': 'e', 'tag': 'e',
    'altro': 'o', 'other': 'o', 'strumentale': 'o', 'instrumental': 'o', 'interludio': 'o', 'interlude': 'o',
}
# Letters which are headings when nothing else is in the line, like "C" or "V2:"
SHORT_NAMES = {'v': 'v', 's': 'v', 'c': 'c', 'r': 'c', 'b': 'b', 'p': 'b', 'pc': 'p', 'pre': 'p', 'i': 'i', 'f': 'e',
               'e': 'e'}
SHORT_HEADING = re.compile(r'^[\[({]?(?P<name>pc|pre|[vscrbpif])\s?(?P<number>\d{0,2})[\])}]?\s*:?$', re.IGNORECASE)
# "CORO Alleluia" or "Coro 2 Alleluia", without anything between the heading and the words
OPEN_HEADING = re.compile(r'^(?P<name>[^\W\d_]+(?:[- ][^\W\d_]+)?)(?P<number>\s\d{1,2})?\s+(?P<text>\S.*)$')
# A verse which is only recalled: "Coro: Alleluia..."
ABBREVIATED = re.compile(r'^(?P<text>[^\n]*?)\s*(?:\.{2,}|…)\s*$')
ROMAN_NUMBERS = {'i': 1, 'ii': 2, 'iii': 3, 'iv': 4, 'v': 5, 'vi': 6, 'vii': 7, 'viii': 8, 'ix': 9, 'x': 10}
MAX_VERSE_NUMBER = 60
# "1) text", "1. text", "1 - text", and "l) text" or "|) text", which is how OCR often reads "1) text"
NUMBER_HEADING = re.compile(r'^(?P<number>\d{1,2}|[lI|])\s*(?P<mark>[).:°]|[-–](?=\s|$))(?!\d)\s*(?P<text>.*)$')
ROMAN_HEADING = re.compile(r'^(?P<number>[IVX]{1,4})\s*[).](?=\s|$)\s*(?P<text>.*)$')
LONE_NUMBER = re.compile(r'^(?P<number>\d{1,2})$')
UNMARKED_NUMBER = re.compile(r'^(?P<number>\d{1,2})\s+(?P<text>[^\W\d_].*)$')
STRICT_HEADING = re.compile(r'^\[(?P<name>[^\[\]\d]+?)\s*(?P<number>\d*)\]$')


@dataclass
class Section:
    """
    One section of a song
    """
    type: str
    number: int
    text: str


@dataclass
class ParsedSong:
    """
    The result of recognising the structure of a text. The warnings are codes with the name of the section they are
    about, so that each user interface can describe them in its own way.
    """
    title: str = ''
    authors: list = field(default_factory=list)
    sections: list = field(default_factory=list)
    order: list = field(default_factory=list)
    warnings: list = field(default_factory=list)

    @property
    def verse_order(self):
        """The verse order, in the format used by the songs. It is empty when it adds nothing to the song."""
        natural_order = [f'{section.type}{section.number}' for section in self.sections]
        return '' if self.order == natural_order else ' '.join(self.order)


def _normalise(name):
    """
    Make a section name comparable
    """
    return re.sub(r'\s+', ' ', name.strip().lower()).rstrip('.')


def _get_names(extra_names=None):
    """
    Get all the known section names, including the ones in the language of the user interface
    """
    names = {_normalise(name): VerseType.tags[index] for index, name in enumerate(VerseType.translated_names)}
    names.update(SECTION_NAMES)
    names.update({_normalise(name): tag for name, tag in (extra_names or {}).items() if _normalise(name)})
    return names


def _get_named_heading_expression(names):
    """
    Build the expression for the headings with a name. A name followed by lyrics needs a separator, otherwise the first
    line of a verse such as "Coro degli angeli" would become a heading.
    """
    alternatives = '|'.join(re.escape(name) for name in sorted(names, key=len, reverse=True))
    return re.compile(rf'^[\[(<*]*\s*(?P<name>{alternatives})\.?\s*(?P<number>\d{{1,2}}|[ivx]{{1,4}}(?![a-z]))?\s*'
                      rf'(?:[\])>*]+\s*[:.\-–]?\s*(?P<bracket_text>.*)|(?:[:)]|\.|[-–](?=\s))\s*(?P<text>.*)|)$',
                      re.IGNORECASE)


def _find_heading(line, names, expression, starts_paragraph, expected_number):
    """
    Check if a line is, or starts with, a heading

    :return: A tuple with the verse tag, the number (or None) and the rest of the line, or None
    """
    match = expression.match(line)
    if match:
        number = (match.group('number') or '').lower()
        number = ROMAN_NUMBERS.get(number) or (int(number) if number.isdigit() else None)
        return names[_normalise(match.group('name'))], number, match.group('bracket_text') or match.group('text') or ''
    match = SHORT_HEADING.match(line)
    if match:
        return SHORT_NAMES[match.group('name').lower()], int(match.group('number') or 0) or None, ''
    match = OPEN_HEADING.match(line)
    if match:
        name = match.group('name')
        words = name.split() if _normalise(name) not in names else [name]
        rest = ' '.join([*words[1:], match.group('text')])
        is_marked = words[0].isupper() and not rest.isupper()
        # "Verso 1 Signore" can also be lyrics
        is_numbered = match.group('number') and len(words) == 1 and _normalise(name) != 'verso'
        if _normalise(words[0]) in names and (is_marked or is_numbered):
            return names[_normalise(words[0])], int(match.group('number') or 0) or None, rest
    match = NUMBER_HEADING.match(line)
    if match:
        if match.group('number').isdigit():
            number = int(match.group('number'))
        else:
            # A letter is only a misread number where a "1" is expected
            number = 1 if expected_number == 1 and match.group('mark') == ')' else 0
        if 0 < number <= MAX_VERSE_NUMBER:
            return 'v', number, match.group('text')
    match = ROMAN_HEADING.match(line)
    if match and ROMAN_NUMBERS.get(match.group('number').lower()) == expected_number:
        return 'v', expected_number, match.group('text')
    # A number without any mark can also be part of the lyrics, so it has to be the next one of a new paragraph
    match = LONE_NUMBER.match(line) or UNMARKED_NUMBER.match(line)
    if match and starts_paragraph and int(match.group('number')) == expected_number:
        return 'v', expected_number, match.groupdict().get('text') or ''
    return None


def _clean_lines(text):
    """
    Split the text in lines, without control characters and repeated spaces
    """
    text = text.replace('\r\n', '\n').replace('\r', '\n').replace('\u2028', '\n').replace('\u2029', '\n\n')
    text = re.sub(r'[\x00-\x08\x0b\x0c\x0e-\x1f\x7f\u200b\ufeff]', '', text)
    return [re.sub(r'[ \t\u00a0]+', ' ', line).strip() for line in text.split('\n')]


def _split_blocks(lines, names):
    """
    Split the lines at the headings

    :return: A list of (heading, lines), where the heading is None or a tuple of a verse tag and a number
    """
    expression = _get_named_heading_expression(names)
    blocks = [(None, [])]
    expected_number = 1
    starts_paragraph = True
    for line in lines:
        heading = _find_heading(line, names, expression, starts_paragraph, expected_number) if line else None
        starts_paragraph = not line
        if heading is None:
            blocks[-1][1].append(line)
            continue
        tag, number, rest = heading
        if tag == 'v':
            expected_number = (number or expected_number) + 1
        blocks.append(((tag, number), [rest] if rest else []))
    return blocks


def _get_paragraphs(lines):
    """
    Join the lines of each paragraph
    """
    text = re.sub(r'\n{2,}', '\n\n', '\n'.join(lines).strip('\n'))
    return [paragraph for paragraph in text.split('\n\n') if paragraph]


def _find_recalled(content, tag, texts):
    """
    Find the verse of which only the first words are written

    :param content: The text, like "Alleluia..."
    :param tag: The verse tag of its heading
    :param texts: The texts which are already there, by tag and number
    """
    match = ABBREVIATED.match(content)
    if not match:
        return None

    def simplify(text):
        return re.sub(r'[\W_]+', ' ', text).strip().lower()

    start = simplify(match.group('text'))
    same_type = [key for key in texts if key[0] == tag]
    return next((key for key in same_type if start and simplify(texts[key]).startswith(start)),
                same_type[0] if len(same_type) == 1 and tag == 'c' and not start else None)


def parse_text(text, extra_names=None, keep_chords=False, notation='english'):
    """
    Recognise the structure of a text.

    Without any heading every paragraph is a verse. With headings, everything up to the next heading is part of the same
    section, and what precedes the first heading is the title when it is a single line. A heading without text repeats
    a section which is already there ("Rit.").

    :param text: The text
    :param extra_names: More section names, as a dictionary of names and verse tags
    :param keep_chords: Keep the chords, which are left out otherwise
    :param notation: The notation of the chords
    :return: A ParsedSong
    """
    names = _get_names(extra_names)
    expression = _get_named_heading_expression(names)
    cleaned = clean_text(text, lambda line: _find_heading(line, names, expression, False, 0) is not None,
                         keep_chords, notation)
    song = ParsedSong(title=cleaned.title, authors=cleaned.authors)
    blocks = _split_blocks(_clean_lines(cleaned.text), names)
    leading_paragraphs = _get_paragraphs(blocks[0][1])
    has_headings = len(blocks) > 1
    if not song.title and leading_paragraphs and '\n' not in leading_paragraphs[0] and \
            (has_headings or len(leading_paragraphs) > 1):
        song.title = leading_paragraphs.pop(0)
    numbers = {}
    texts = {}
    pending = [(('v', None), remove_brackets(paragraph), False) for paragraph in leading_paragraphs]
    if has_headings and pending:
        song.warnings.append(('no-heading', ''))
    for heading, lines in blocks[1:]:
        paragraphs = _get_paragraphs(lines)
        pending.append((heading, remove_brackets('\n\n'.join(paragraphs)), len(paragraphs) > 1))
    used = {(tag, number) for (tag, number), content, _ in pending if number and content}
    for (tag, number), content, has_paragraphs in pending:
        if not re.search(r'\w', content):
            # Only a heading: the section is sung again
            repeated = number or (1 if numbers.get(tag) else None)
            if (tag, repeated) in texts:
                song.order.append(f'{tag}{repeated}')
            elif tag != 'i':
                # An introduction without words is normal
                song.warnings.append(('empty', f'{tag}{number or 1}'))
            continue
        recalled = _find_recalled(content, tag, texts)
        if recalled:
            song.order.append(f'{recalled[0]}{recalled[1]}')
            continue
        same = next((key for key, value in texts.items() if key[0] == tag and value.lower() == content.lower()), None)
        if same and (number is None or number == same[1]):
            song.order.append(f'{same[0]}{same[1]}')
            continue
        if number is None or (tag, number) in texts:
            if number is not None:
                song.warnings.append(('duplicate', f'{tag}{number}'))
            number = 1
            while (tag, number) in texts or (tag, number) in used:
                number += 1
        numbers.setdefault(tag, []).append(number)
        texts[(tag, number)] = content
        song.sections.append(Section(tag, number, content))
        song.order.append(f'{tag}{number}')
        if has_paragraphs:
            song.warnings.append(('paragraphs', f'{tag}{number}'))
    verse_numbers = numbers.get('v', [])
    if verse_numbers and sorted(verse_numbers) != list(range(1, len(verse_numbers) + 1)):
        song.warnings.append(('numbering', ''))
    return song


def format_sections(sections):
    """
    Write the sections as a text that can be edited and read again with :func:`parse_sections`.
    """
    return '\n\n'.join(f'[{VerseType.translated_name(section.type)} {section.number}]\n{section.text}'
                       for section in sections)


def parse_sections(text, extra_names=None):
    """
    Read the text written by :func:`format_sections`. Only the headings in square brackets count, therefore nothing in
    the lyrics can be mistaken for a heading.

    :raises ValueError: There is some text before the first heading, or the same heading twice
    """
    names = _get_names(extra_names)
    sections = []
    for line in text.replace('\r\n', '\n').split('\n'):
        match = STRICT_HEADING.match(line.strip())
        tag = names.get(_normalise(match.group('name'))) if match else None
        if tag:
            number = int(match.group('number') or 1)
            if any((section.type, section.number) == (tag, number) for section in sections):
                raise ValueError(line.strip())
            sections.append(Section(tag, number, ''))
        elif sections:
            sections[-1].text += line.rstrip() + '\n'
        elif line.strip():
            raise ValueError(line.strip())
    for section in sections:
        section.text = section.text.strip('\n')
    return [section for section in sections if section.text.strip()]
