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
This module contains tests for the verseedit module of the Songs plugin.
"""
import pytest

from openlp.core.common.settings import Settings
from openlp.plugins.songs.lib import VerseType
from openlp.plugins.songs.lib.openlyricsxml import SongXML
from openlp.plugins.songs.lib.verseedit import VerseConflictError, find_verse, get_verse_definition, replace_verse_text


def make_lyrics(*verses):
    """Build the lyrics XML from (type, label, text[, lang]) tuples"""
    song_xml = SongXML()
    for verse in verses:
        song_xml.add_verse_to_lyrics(*verse)
    return str(song_xml.extract_xml(), 'utf-8')


def get_texts(lyrics):
    return [text for _, text in SongXML().get_verses(lyrics)]


@pytest.mark.parametrize('verse_type, label, expected', [
    ('v', '1', 'V1'), ('c', '2', 'C2'), ('Verse', '1', 'V1'), ('Pre-Chorus', '1', 'P1'), ('x', '1', 'O1')])
def test_get_verse_definition(verse_type, label, expected):
    """Test that the definition is the same one that is used on the slides"""
    assert get_verse_definition(verse_type, label) == expected


def test_find_verse(settings: Settings):
    """Test that the verse is found by its definition"""
    lyrics = make_lyrics(('v', '1', 'First'), ('c', '1', 'Chorus'), ('v', '2', 'Second'))
    assert find_verse(lyrics, 'V2') == (2, 'Second')


@pytest.mark.parametrize('verse_definition', ['V9', '1', ''])
def test_find_verse_unknown(settings: Settings, verse_definition: str):
    """Test that a slide which is not a verse, like the title slide, does not match anything"""
    assert find_verse(make_lyrics(('v', '1', 'First')), verse_definition) is None


def test_find_verse_same_definition(settings: Settings):
    """Test that the text of the slide is used when verses share a definition"""
    lyrics = make_lyrics(('v', '1', 'Amazing grace\nHow sweet'), ('v', '1', '{st}Stupenda{/st} grazia\nQual dolce'))
    assert find_verse(lyrics, 'V1', 'STUPENDA GRAZIA')[0] == 1


def test_find_verse_translated_tags_collide(settings: Settings, monkeypatch):
    """Test that bridge and pre-chorus are told apart when their translated tags are the same, as in Italian"""
    # GIVEN: Translated tags where bridge ("Ponte") and pre-chorus ("Pre-Coro") are both "p"
    monkeypatch.setattr(VerseType, 'translated_tags', ['s', 'c', 'p', 'p', 'i', 'f', 'a'])
    lyrics = make_lyrics(('b', '1', 'Testo del ponte'), ('p', '1', 'Testo del pre-coro'))

    # WHEN / THEN: The text decides
    assert find_verse(lyrics, 'P1', 'Testo del pre-coro') == (1, 'Testo del pre-coro')
    assert find_verse(lyrics, 'P1', 'Testo del ponte') == (0, 'Testo del ponte')


def test_replace_verse_text():
    """Test that just one verse is changed, and that the attributes and the special characters survive"""
    lyrics = make_lyrics(('v', '1', 'First', 'it'), ('c', '1', 'Chorus & <more>'))
    result = replace_verse_text(lyrics, 0, 'First', 'Perché è così\n[---]\n{st}Tu{/st} & <io>')
    assert get_texts(result) == ['Perché è così\n[---]\n{st}Tu{/st} & <io>', 'Chorus & <more>']
    assert SongXML().get_verses(result)[0][0]['lang'] == 'it'


@pytest.mark.parametrize('position, old_text', [(0, 'Something else'), (5, 'First')])
def test_replace_verse_text_conflict(position: int, old_text: str):
    """Test that a verse which is not the one that was opened is never overwritten"""
    with pytest.raises(VerseConflictError):
        replace_verse_text(make_lyrics(('v', '1', 'First')), position, old_text, 'New')


def test_replace_verse_text_invalid_characters():
    """Test that characters which are not allowed in XML are refused"""
    with pytest.raises(ValueError):
        replace_verse_text(make_lyrics(('v', '1', 'First')), 0, 'First', 'Bad \x00 text')
