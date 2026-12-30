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
The :mod:`~openlp.plugins.songs.lib.textcleanup` module takes out of a text everything which is not sung: chords, notes
for the musicians, the legend of the voices, HTML and copyright lines. It knows the way songs are written on Innari.it,
ChordPro files, and text with the chords above the words.
"""
import html
import re
from dataclasses import dataclass, field

# The headings of Innari.it, like {v1}, with the names which are recognised by the textstructure module
DIRECTIVES = {'s': 'verse', 'v': 'verse', 'c': 'chorus', 'r': 'chorus', 'pc': 'pre-chorus', 'p': 'bridge',
              'b': 'bridge', 'i': 'intro', 'f': 'ending'}
CHORDPRO_SECTIONS = {
    'soc': 'chorus', 'start_of_chorus': 'chorus', 'chorus': 'chorus', 'sov': 'verse', 'start_of_verse': 'verse',
    'sob': 'bridge', 'start_of_bridge': 'bridge'}
CHORDPRO_ENDS = ('eoc', 'end_of_chorus', 'eov', 'end_of_verse', 'eob', 'end_of_bridge')
CHORDPRO_AUTHORS = ('st', 'su', 'subtitle', 'artist', 'author', 'composer', 'lyricist')

NOTE = r'(?:SOL|DO|RE|MI|FA|LA|SI|Sol|Do|Re|Mi|Fa|La|Si|[A-H])'
CHORD = (rf'\(?{NOTE}[#b♯♭]*(?:maj|min|dim|aug|sus|add|alt|m|M|\+|-|°|ø|Δ|\d|[#b](?=\d)|\([^()]*\))*'
         rf'(?:/(?:{NOTE}[#b♯♭]*m?|\d+))?\)?\*?')
CHORD_WORD = re.compile(CHORD)
CHORD_ANY_CASE = re.compile(CHORD, re.IGNORECASE)
CHORD_PARTS = re.compile(rf'(?P<start>\(?)(?P<note>{NOTE})(?P<rest>[^/]*)(?:/(?P<bass>{NOTE})(?P<bass_rest>.*))?',
                         re.IGNORECASE)
# These can be words too: "La", "Si", "Do", "Mi", "A"
BARE_NOTE = re.compile(r'Sol|Do|Re|Mi|Fa|La|Si|[A-H]')
NEUTRAL_WORD = re.compile(r'[|/%\-–.:]+|\(?[xX]?\d+[xX]?\)?|N\.?C\.?')
BRACES = re.compile(r'\{([^{}]*)\}')
BRACKETS = re.compile(r'\[([^\[\]\n]*)\]')
HEADING_DIRECTIVE = re.compile(r'^\{(pc|[svcrpbif])\s*(\d{0,2})\}\s*(.*)$', re.IGNORECASE)
CHORDPRO_DIRECTIVE = re.compile(r'^\{\s*([a-z_]+)\s*(?::\s*(.*?))?\s*\}$', re.IGNORECASE)
LABELLED_CHORDS = re.compile(r'^(?P<label>[^:]{1,20}:)\s*(?P<chords>\S.*)$')
TABLATURE = re.compile(r'^[eEBbGgDdAa]?\s*[|:]?(?=.*--)[-\dhpbx/\\~|() ]{8,}$')

VOICE = (r'(?:solist[aie]|solo|masch(?:ile|ili|i)?|femm(?:inile|inili|ine|ina)?|fratelli|sorelle|uomini|donne|unisono|'
         r'tutti|tutte|voc[ei]|soprani?|contralt[oi]|tenor[ei]|bass[oi]|assemblea|coristi|men|women|all|unison|'
         r'voices?)')
VOICE_WORD = re.compile(VOICE, re.IGNORECASE)
# Only these can not be the words of a song when they are alone
CLEAR_VOICE = re.compile(r'\b(?:solist[aie]|masch|femm|unisono|unison|contralti|coristi)\b', re.IGNORECASE)
MARKED_VOICE = re.compile(rf'^(?:\(\s*{VOICE}(?:\s*[+,e&-]\s*{VOICE}|\s+{VOICE})*\s*\)\s*:?|{VOICE}\s*:)$',
                          re.IGNORECASE)
AUTHORS = re.compile(r'^(?:testo e musica|testi e musiche|parole e musica|testo|musica|words (?:and|&) music(?: by)?|'
                     r'lyrics|autor[ei]|authors?|artist[ai]?)\s*(?:di\s*)?:\s*(?P<names>\S.*)$', re.IGNORECASE)
OTHER_DATA = re.compile(
    r'^(?:©|\(c\)\s*\d{4}|copyright\b|ccli\b|tutti i diritti\b|all rights reserved|https?://|www\.|'
    r'(?:tonalit[aà]|tono|key|original key|capo|capotasto|bpm|tempo|time|accordatura|tuning)\s*[:=])', re.IGNORECASE)

LETTERS = {'do': 'C', 're': 'D', 'mi': 'E', 'fa': 'F', 'sol': 'G', 'la': 'A', 'si': 'B'}
LATIN_NAMES = {letter: name.capitalize() for name, letter in LETTERS.items()}


@dataclass
class CleanText:
    """
    The words of a song, and what was found about it
    """
    text: str = ''
    title: str = ''
    authors: list = field(default_factory=list)


def convert_chord(chord, notation='english'):
    """
    Write a chord in the notation of the user

    :param chord: The chord, with Italian or English notes
    :param notation: "english", "german" or "neo-latin"
    """
    match = CHORD_PARTS.fullmatch(chord.strip().replace('♯', '#').replace('♭', 'b'))
    if not match:
        return chord.strip()

    def convert_note(note, rest):
        letter = LETTERS.get(note.lower(), note.upper())
        if letter == 'H':
            letter = 'B'
        if notation == 'neo-latin':
            return LATIN_NAMES[letter] + rest
        if notation == 'german' and letter == 'B':
            return 'B' + rest[1:] if rest.startswith('b') else 'H' + rest
        return letter + rest

    rest = re.sub(r'^([#b]*)-', r'\1m', match.group('rest'))
    text = match.group('start') + convert_note(match.group('note'), rest)
    if match.group('bass'):
        text += '/' + convert_note(match.group('bass'), match.group('bass_rest'))
    return text


def _are_chords(text):
    """
    Is there nothing but chords between two braces or brackets? They can be in lower case there.
    """
    words = text.split()
    return bool(words) and all(CHORD_ANY_CASE.fullmatch(word) or NEUTRAL_WORD.fullmatch(word) for word in words) and \
        any(CHORD_ANY_CASE.fullmatch(word) for word in words)


def is_chord_line(line):
    """
    Check if a line has chords and no words. "La la la" and "Si, mi fa" are words.

    :param line: The line, with all its spaces
    """
    words = [word for word in line.split() if not NEUTRAL_WORD.fullmatch(word)]
    chords = [word for word in words if CHORD_WORD.fullmatch(word)]
    if not chords or len(chords) < len(words) * 0.7:
        return False
    is_certain = any(not BARE_NOTE.fullmatch(chord) for chord in chords)
    if len(chords) < len(words):
        return is_certain and len(words) >= 4
    has_wide_spaces = bool(re.search(r'\S\s{2,}\S', line)) or line.startswith('  ')
    return is_certain or has_wide_spaces or len(set(chords)) > 1


def _is_second_chord_line(lines, index):
    """
    Check if a line like "La La" or "Re", which could also be words, is between a line with chords and the words. These
    are other chords for the same words, as there would be chords above the next words too.

    :param lines: All the lines
    :param index: The number of the line, which comes after a line with chords
    """
    words = lines[index].split()
    if not words or not all(CHORD_WORD.fullmatch(word) for word in words) or not is_chord_line(lines[index - 1]):
        return False
    following = lines[index + 1] if index + 1 < len(lines) else ''
    return bool(following.strip()) and not is_chord_line(following)


def _merge_chords(chord_line, words, notation):
    """
    Put the chords of a line into the words which are below them
    """
    for match in reversed(list(re.finditer(r'\S+', chord_line))):
        if CHORD_WORD.fullmatch(match.group()):
            words = words.ljust(match.start())
            words = f'{words[:match.start()]}[{convert_chord(match.group(), notation)}]{words[match.start():]}'
    return words.rstrip()


def _is_about_voices(line):
    """
    Check if a line only tells who sings, like "Solista masch. - Fratelli - 3 voci" or "(Donne)"
    """
    if MARKED_VOICE.match(line.strip()):
        return True
    words = re.findall(r'[^\W\d_]+', line)
    return bool(words) and all(VOICE_WORD.fullmatch(word) for word in words) and \
        (bool(CLEAR_VOICE.search(line)) or (len(words) > 2 and bool(re.search(r'\w\s*[-+/]\s*\w', line))))


def _remove_html(text):
    """
    Take the marks of web pages out
    """
    if re.search(r'&(?:lt|gt|amp|nbsp|quot|#\d+|[a-z]grave|[a-z]acute);', text, re.IGNORECASE):
        text = html.unescape(text)
    if re.search(r'</?[a-z][^<>]*>', text, re.IGNORECASE):
        text = re.sub(r'<(?:script|style)\b.*?</(?:script|style)>', '', text, flags=re.IGNORECASE | re.DOTALL)
        text = re.sub(r'<br\s*/?>|</(?:p|div|li|tr|h\d)>', '\n', text, flags=re.IGNORECASE)
        text = re.sub(r'</?[a-z][^<>]*>', '', text, flags=re.IGNORECASE)
    return text


def _clean_words(line, keep_chords, notation):
    """
    Take the chords and the other marks out of a line of words
    """
    def replace_brace(match):
        content = match.group(1).strip()
        # The formatting tags of OpenLP, like {st}, are always closed
        name = content.lstrip('/')
        if name and f'{{/{name}}}' in line and f'{{{name}}}' in line:
            return match.group()
        if keep_chords and _are_chords(content):
            return ''.join(f'[{convert_chord(word, notation)}]' for word in content.split()
                           if CHORD_ANY_CASE.fullmatch(word))
        return ''

    def replace_bracket(match):
        content = match.group(1).strip()
        if not _are_chords(content):
            return match.group()
        return f'[{convert_chord(content, notation)}]' if keep_chords else ''

    # Those which are in brackets first, as the ones in braces become brackets
    if not keep_chords:
        # A chord which has taken the place of the space between two words
        line = re.sub(r'(?<=[a-zà-ÿ,;])\{[^{}]+\}(?=[A-ZÀ-Þ])', ' ', line)
    line = BRACKETS.sub(replace_bracket, line)
    line = BRACES.sub(replace_brace, line)
    # Syllables which are held for some notes: "mie-e-ei"
    for vowels in ('aà', 'eèé', 'iì', 'oò', 'uù'):
        line = re.sub(rf'([{vowels}])(?:-+ *[{vowels}]+)+', r'\1', line, flags=re.IGNORECASE)
    # Syllables with a chord between them: "Alle- lu- ja"
    line = re.sub(r'(?<=[a-zà-ÿ])- +(?=[a-zà-ÿ])', '', line)
    return re.sub(r'\s+([,.;:!?])(?=\s|$)', r'\1', line)


def remove_brackets(text):
    """
    Take the brackets around repeated words away, as OpenLP would show the words as a chord. Chords keep them.

    :param text: The text of a verse
    """
    def replace(match):
        return match.group() if _are_chords(match.group(1)) else match.group(1)

    text = BRACKETS.sub(replace, text)
    if '[' in text or ']' in text:
        # What is left of a repetition with more than one line
        parts = re.split(r'(\[[^\[\]\n]*\])', text)
        text = ''.join(part if index % 2 else re.sub(r'[\[\]]', '', part) for index, part in enumerate(parts))
    return text


def clean_text(text, is_heading=lambda line: False, keep_chords=False, notation='english'):
    """
    Take everything which is not sung out of a text

    :param text: The text
    :param is_heading: Tells if a line is the heading of a verse
    :param keep_chords: Write the chords in the way OpenLP does, like [C], instead of removing them
    :param notation: The notation of these chords
    :return: A CleanText
    """
    result = CleanText()
    text = _remove_html(text.replace('\r\n', '\n').replace('\r', '\n')).replace('\u00a0', ' ').replace('\t', '    ')
    # The notes for the musicians on Innari.it, which can have more than one line
    text = re.sub(r'^[ ]*\{n\b[^{}:]*\}[ ]*\n|\{n\b[^{}:]*\}', '', text, flags=re.IGNORECASE | re.MULTILINE)
    # The headings which other programs write, like the ones of OpenLP itself: ---[Verse:1]---
    text = re.sub(r'^\s*-{2,}\s*\[([^\[\]:]+):\s*(\w*)\]\s*-{2,}\s*$', r'\1 \2:', text, flags=re.MULTILINE)
    is_chordpro = bool(re.search(r'^\s*\{\s*(?:title|t|subtitle|st|soc|start_of_\w+|key|artist)\s*[:}]', text,
                                 re.IGNORECASE | re.MULTILINE))
    lines, chord_line, is_tablature, is_after_section = [], None, False, False

    def add_heading(name, number='', words=''):
        lines.extend(['', f'{name} {number}'.strip() + ':', *([words] if words else [])])

    raw_lines = text.split('\n')
    for index, raw_line in enumerate(raw_lines):
        line = raw_line.strip()
        directive = HEADING_DIRECTIVE.match(line)
        chordpro = CHORDPRO_DIRECTIVE.match(line)
        if directive and f'{{/{directive.group(1)}}}' not in text:
            words = _clean_words(directive.group(3), keep_chords, notation).strip()
            add_heading(DIRECTIVES[directive.group(1).lower()], directive.group(2), words)
            chord_line, is_after_section = None, False
            continue
        if re.match(r'^\{t\b\s*[^:{}]+\}$', line, re.IGNORECASE):
            # A title inside of the song on Innari.it, which can also be the name of a part
            name = line[2:-1].strip()
            if is_heading(name):
                lines.extend(['', name])
            continue
        if chordpro and not _are_chords(line[1:-1]):
            name, value = chordpro.group(1).lower(), (chordpro.group(2) or '').strip()
            if name in ('sot', 'start_of_tab'):
                is_tablature = True
            elif name in ('eot', 'end_of_tab'):
                is_tablature = False
            elif name in ('t', 'title'):
                result.title = result.title or value
            elif name in CHORDPRO_AUTHORS:
                result.authors.append(value)
            elif name in CHORDPRO_SECTIONS:
                if value and is_heading(value):
                    lines.extend(['', value])
                else:
                    add_heading(CHORDPRO_SECTIONS[name])
                is_after_section = False
            elif name in CHORDPRO_ENDS:
                is_after_section = True
            elif name in ('c', 'comment', 'ci', 'cb') and is_heading(value):
                lines.extend(['', value])
                is_after_section = False
            continue
        if is_tablature or TABLATURE.match(line) or (is_chordpro and line.startswith('#')):
            continue
        if not is_heading(line):
            authors = AUTHORS.match(line)
            if authors:
                result.authors.extend(re.split(r'\s*[,;/&]\s*|\s+e\s+', authors.group('names').strip()))
                continue
            if OTHER_DATA.match(line) or _is_about_voices(line):
                continue
        if re.match(r'^\[[^\[\]]+\]$', line) and is_heading(line):
            lines.append(line)
            chord_line, is_after_section = None, False
            continue
        if is_chord_line(raw_line) or chord_line and _is_second_chord_line(raw_lines, index):
            # Of two lines above the same words the one with more chords is right
            chord_line = max(chord_line or '', raw_line, key=lambda chords: len(chords.split()))
            continue
        labelled = LABELLED_CHORDS.match(line)
        if labelled and is_heading(labelled.group('label')) and is_chord_line(labelled.group('chords')):
            line = raw_line = labelled.group('label')
        if keep_chords and chord_line and line and not is_heading(line):
            raw_line = _merge_chords(chord_line, raw_line, notation)
        if line:
            chord_line = None
        cleaned = _clean_words(raw_line, keep_chords, notation).strip()
        if is_after_section and cleaned:
            if not is_heading(cleaned):
                add_heading('verse')
            is_after_section = False
        # A line which only had notes or chords is not an empty line between two verses
        if cleaned or not line:
            lines.append(cleaned)
    result.text = '\n'.join(lines)
    result.authors = [author for author in dict.fromkeys(result.authors) if author]
    return result
