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
Test the recognition of the structure of plain text
"""
import pytest

from openlp.plugins.songs.lib.textstructure import Section, format_sections, parse_sections, parse_text


def get_sections(song):
    """The sections in a short form"""
    return [(f'{section.type}{section.number}', section.text) for section in song.sections]


@pytest.mark.parametrize('first, second', [
    ('1)', '2)'), ('1.', '2.'), ('1 -', '2 -'), ('Verso 1', 'Verso 2'),
    ('Strofa 1', 'Strofa 2'), ('STROFA 1:', 'strofa 2:'),
    ('[Verse 1]', '[Verse 2]'), ('(Strofa 1)', '(Strofa 2)'), ('Strofa', 'Strofa'), ('1', '2'), ('I.', 'II.'),
    ('l)', '2)'), ('Verse 1.', 'Verse 2.'), ('**Strofa 1**', '**Strofa 2**'), ('Strofa I', 'Strofa II')])
@pytest.mark.parametrize('separator', ['\n', ' '])
def test_headings(first, second, separator):
    """Test all the ways to write a heading, on its own line or before the text"""
    if separator == ' ' and first in ('Strofa', 'Verso 1', 'Strofa 1', 'Strofa I'):
        pytest.skip('A name without a separator is not a heading')
    song = parse_text(f'{first}{separator}Santo Dio\nsei con noi\n\n{second}{separator}Grande Re')
    assert get_sections(song) == [('v1', 'Santo Dio\nsei con noi'), ('v2', 'Grande Re')]
    assert song.verse_order == ''
    assert song.warnings == []


@pytest.mark.parametrize('heading, tag', [
    ('Coro:', 'c1'), ('CORO', 'c1'), ('Rit.', 'c1'), ('Ritornello 2:', 'c2'), ('Chorus', 'c1'), ('Ponte', 'b1'),
    ('Bridge 1:', 'b1'), ('Pre-Coro', 'p1'), ('Pre-chorus:', 'p1'), ('Intro', 'i1'), ('Finale:', 'e1')])
def test_named_sections(heading, tag):
    """Test the sections which are not verses"""
    assert get_sections(parse_text(f'1) Uno\n\n{heading}\nDue')) == [('v1', 'Uno'), (tag, 'Due')]


@pytest.mark.parametrize('line', [
    'Coro degli angeli', 'Verso il cielo', '10.000 ragioni', '12:30 di notte',
    'Finale di partita', 'Coroner', '7 volte cadrà il giusto', 'Ponte tra cielo e terra', 'I. Santo',
    'Verso 1 Signore'])
def test_lyrics_are_not_headings(line):
    """Test that lyrics which look like a heading are left alone"""
    song = parse_text(f'1) Prima riga\n{line}\nultima riga')
    assert get_sections(song) == [('v1', f'Prima riga\n{line}\nultima riga')]


def test_title_and_chorus_repeats():
    """Test a whole hymn: title, inline headings, and a chorus which is only mentioned the second time"""
    song = parse_text('Grande è il Signor\n\n1) Uno\nuno bis\n\nCoro: Alleluia\namen\n\n2) Due\n\nCoro\n\n'
                      '3) Tre\n\nRit.')
    assert song.title == 'Grande è il Signor'
    assert get_sections(song) == [('v1', 'Uno\nuno bis'), ('c1', 'Alleluia\namen'), ('v2', 'Due'), ('v3', 'Tre')]
    assert song.verse_order == 'v1 c1 v2 c1 v3 c1'
    assert song.warnings == []


def test_same_chorus_twice():
    """Test that a chorus which is written twice is stored once"""
    song = parse_text('1) Uno\n\nCoro:\nAmen\n\n2) Due\n\nCoro:\nAMEN')
    assert [name for name, _ in get_sections(song)] == ['v1', 'c1', 'v2']
    assert song.verse_order == 'v1 c1 v2 c1'


def test_no_headings():
    """Test that each paragraph is a verse"""
    song = parse_text('Uno\ndue\r\n\r\n\r\nTre\nquattro')
    assert get_sections(song) == [('v1', 'Uno\ndue'), ('v2', 'Tre\nquattro')]
    assert song.title == ''


def test_problems_are_reported():
    """Test that nothing is lost and that the doubtful parts are pointed out"""
    song = parse_text('Prima\nsenza titolo\n\n1) Uno\n\nseguito\n\n1) Altro uno\n\n4) Quattro\n\nPonte')
    assert get_sections(song) == [('v2', 'Prima\nsenza titolo'), ('v1', 'Uno\n\nseguito'), ('v3', 'Altro uno'),
                                  ('v4', 'Quattro')]
    assert song.warnings == [('no-heading', ''), ('paragraphs', 'v1'), ('duplicate', 'v1'), ('empty', 'b1')]


@pytest.mark.parametrize('text', ['', '\n \n', '\x00\x07'])
def test_empty(text):
    """Test that no text has no sections"""
    assert parse_text(text).sections == []


def test_extra_names():
    """Test that more names can be recognised"""
    song = parse_text('Canone 1\nUno\n\nAntifona:\nDue', {'Canone': 'v', 'Antifona': 'c'})
    assert get_sections(song) == [('v1', 'Uno'), ('c1', 'Due')]


def test_format_and_parse_again():
    """Test that the text for the preview gives the same sections back, whatever the lyrics are"""
    sections = [Section('v', 1, '1) non un titolo\n\nCoro:'), Section('c', 2, '[Am]Accordo\n[---]\naltro')]
    assert parse_sections(format_sections(sections)) == sections


@pytest.mark.parametrize('text', ['Testo\n[Verse 1]\nUno', '[Verse 1]\nUno\n[Verse 1]\nDue'])
def test_parse_sections_errors(text):
    """Test that text which would be lost is refused"""
    with pytest.raises(ValueError):
        parse_sections(text)
