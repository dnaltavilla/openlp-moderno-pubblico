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
Test the removal of chords, notes and other things which are not sung
"""
import pytest

from openlp.plugins.songs.lib.textcleanup import convert_chord, is_chord_line, remove_brackets
from openlp.plugins.songs.lib.textstructure import parse_text

# Written for this test, with the marks of the source of a song on Innari.it
INNARI = '''&lt;font color="#00ffff"&gt;Solista masch.&lt;/font&gt;-Fratelli- UNISONO - 3 voci

{i}
{RE}{}Suona la ce{SOL}tra
{n chitarre acustiche soft}
Suona il {RE LA SI}tamburo {LA}
{v1}
<font color="blue">Canto al{RE}Signore
la gioia mi{RE LA SIm}-i-ia&lt;/font&gt;
{n chitarra solista, soft shake
e batteria soft}
{v2}
Torna la l{SOL/RE}uce
{pc1}
Ecco verr{LA#}à
{c1}
{REm}[Gloria a {}te
nei cie{DO}-e-eli] (x2)
{c}
Gloria a te...
{t Strumentale}
{b1}
Spera{FA7+}
{f}
Amen
{pt+2}'''


def get_sections(text, **arguments):
    song = parse_text(text, **arguments)
    return {f'{section.type}{section.number}': section.text for section in song.sections}


def test_innari():
    """The notes for the musicians, the legend of the voices, the colours and the chords are left out"""
    song = parse_text(INNARI)
    assert get_sections(INNARI) == {
        'i1': 'Suona la cetra\nSuona il tamburo', 'v1': 'Canto al Signore\nla gioia mia', 'v2': 'Torna la luce',
        'p1': 'Ecco verrà', 'c1': 'Gloria a te\nnei cieli (x2)', 'b1': 'Spera', 'e1': 'Amen'}
    assert song.verse_order == 'i1 v1 v2 p1 c1 c1 b1 e1'
    assert song.title == ''


def test_innari_with_chords():
    """The chords can be kept, in the notation of the user"""
    sections = get_sections(INNARI, keep_chords=True, notation='neo-latin')
    assert sections['v2'] == 'Torna la l[Sol/Re]uce'
    assert sections['c1'].startswith('[Rem]Gloria a te')
    assert get_sections(INNARI, keep_chords=True)['p1'] == 'Ecco verr[A#]à'


@pytest.mark.parametrize('line, expected', [
    ('SOL   RE  MI-   DO7+', True), ('G D/F# Em7 Cadd9', True), ('Sol Re La', True), ('| SOL | RE | x2', True),
    ('Do#m7  Lab  Sib4', True), ('La   Mi', True), ('SOL', True), ('SOL (RE) LA7sus4', True),
    ('La la la la', False), ('Si, mi fa bene', False), ('Mi amerai', False), ('A te', False), ('Do', False),
    ('E a Dio', False), ('', False), ('Re dei re', False), ('La La La', False), ('Dimmi', False), ('Add', False)])
def test_chord_line(line: str, expected: bool):
    """Chords are told from words which look like them"""
    assert is_chord_line(line) is expected


@pytest.mark.parametrize('chord, notation, expected', [
    ('SOL', 'english', 'G'), ('MI-7', 'english', 'Em7'), ('SIb', 'german', 'B'), ('SI', 'german', 'H'),
    ('H', 'english', 'B'), ('F#m/C#', 'neo-latin', 'Fa#m/Do#'), ('re/la', 'english', 'D/A'), ('??', 'english', '??')])
def test_convert_chord(chord: str, notation: str, expected: str):
    """Chords are written in the notation of the user"""
    assert convert_chord(chord, notation) == expected


def test_chords_above_the_words():
    """The lines with chords are left out, or their chords go into the words below them"""
    text = 'INTRO: SOL RE\n\nStrofa 1\nSOL      RE\nTu sei la luce\n\nCoro\nLa la la'
    assert get_sections(text) == {'v1': 'Tu sei la luce', 'c1': 'La la la'}
    assert get_sections(text, keep_chords=True)['v1'] == '[G]Tu sei la[D] luce'
    assert parse_text(text).warnings == []


def test_chordpro():
    """The files of ChordPro have their own marks"""
    song = parse_text('{title: Luce}\n{artist: Anna}\n{key: G}\n{c: lento}\n[G]Tu sei [D/F#]luce\n{soc}\nGlo[C]ria\n'
                      '{eoc}\n# nota\nVieni [Am7]qui\n{sot}\ne|--3--|\n{eot}')
    assert (song.title, song.authors) == ('Luce', ['Anna'])
    assert [(section.type, section.text) for section in song.sections] == \
        [('v', 'Tu sei luce'), ('c', 'Gloria'), ('v', 'Vieni qui')]


def test_other_data():
    """What is written around a song is not part of its words"""
    song = parse_text('Luce\nTesto e musica: Anna Rossi e Bruno Neri\nTonalità: SOL\n\n1) Uno\nTutti:\nDue\n(Donne)\n'
                      'Tre\n\n© 2020 Edizioni\nCCLI 123')
    assert (song.title, song.authors) == ('Luce', ['Anna Rossi', 'Bruno Neri'])
    assert [section.text for section in song.sections] == ['Uno\nDue\nTre']


@pytest.mark.parametrize('heading, expected', [
    ('c', 'c1'), ('S', 'v1'), ('V2:', 'v2'), ('r', 'c1'), ('b', 'b1'), ('PC', 'p1'), ('pre', 'p1'), ('f', 'e1'),
    ('fin', 'e1'), ('CORO', 'c1'), ('Coro finale:', 'c1'), ('Pre-Chorus', 'p1'), ('[C1]', 'c1'),
    ('---[Chorus:2]---', 'c2'), ('Interludio', 'o1')])
def test_short_headings(heading: str, expected: str):
    """The headings of the converter which was used before"""
    assert list(get_sections(f'{heading}\nParole del canto')) == [expected]


def test_heading_before_the_words():
    """A heading in capital letters, or with a number, does not need any mark"""
    assert get_sections('1) Uno\nCORO Alleluia\nBridge 2 Osanna') == {'v1': 'Uno', 'c1': 'Alleluia', 'b2': 'Osanna'}
    assert get_sections('Coro degli angeli\nche canta') == {'v1': 'Coro degli angeli\nche canta'}


@pytest.mark.parametrize('recall', ['Coro', 'Coro...', 'CORO: Alleluia, tu…', 'Rit. alleluia tu ..'])
def test_recalled_chorus(recall: str):
    """A chorus of which only the first words are written is the one which is already there"""
    song = parse_text(f'1) Uno\n\nCoro\nAlleluia, tu sei re\n\n2) Due\n\n{recall}')
    assert song.verse_order == 'v1 c1 v2 c1'
    assert len(song.sections) == 3 and song.warnings == []


def test_formatting_tags_stay():
    """The formatting tags of OpenLP are not chords"""
    assert get_sections('1) {st}Uno{/st} e {b}due{/b}') == {'v1': '{st}Uno{/st} e {b}due{/b}'}


def test_syllables():
    """Syllables which are held or apart because of the chords are put together, but not other words"""
    assert get_sections('1) Alle- e- lu- u- ja, avrò- o\nuno - due, ben-essere') == \
        {'v1': 'Alleluja, avrò\nuno - due, ben-essere'}


def test_remove_brackets():
    """Words in brackets would be shown as chords"""
    assert remove_brackets('[Uno\ndue] [G]tre [quattro]') == 'Uno\ndue [G]tre quattro'


def test_two_lines_of_chords():
    """Other chords for the same words can look like words, but nobody sings them"""
    text = 'Strofa 1\nLa2 Re Mi La (Lab)\nLa La\nA te mi rivolgo\nFa#m Mi La4/La\nRe\ncanto per Te'
    assert get_sections(text) == {'v1': 'A te mi rivolgo\ncanto per Te'}
    # These are sung: there are chords above the next words too
    text = 'Coro\nSOL RE\nLa La La\nDO SOL\ncanto per Te'
    assert get_sections(text) == {'c1': 'La La La\ncanto per Te'}
