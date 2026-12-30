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
Test finding a verse in words which were understood badly
"""
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from openlp.plugins.songs.lib import songfinder
from openlp.plugins.songs.lib.openlyricsxml import SongXML
from openlp.plugins.songs.lib.songfinder import SongFinder
from openlp.plugins.songs.lib.verseindex import VerseIndex

VERSES = [
    (1, 'V1', 'La barca lascia il porto quando il vento della sera soffia leggero verso le isole lontane'),
    (1, 'V2', 'Il marinaio guarda le stelle e ritrova la strada sopra le onde scure del grande mare'),
    (2, 'V1', 'Il contadino semina il campo e aspetta con pazienza la pioggia di primavera sulle colline'),
    (3, 'V1', 'Nel bosco cantano gli uccelli e la volpe corre veloce tra gli alberi pieni di foglie'),
    (4, 'V1', 'La barca lascia il porto quando il vento della sera soffia leggero verso le isole vicine')]


def test_find_badly_understood_words():
    """Test that wrong words do not matter when their pieces are right"""
    results = VerseIndex(VERSES).find('il mari naio guardale stelle ritrova la strata sopra leonde scure')
    assert results[0][:2] == (1, 'V2') and results[0][3] > songfinder.SUNG_RATIO


def test_next_verse():
    """Test that the last words tell the verse, when the next one has already begun"""
    text = 'soffia leggero verso le isole lontane il marinaio guarda le stelle e ritrova la strada'
    assert VerseIndex(VERSES).find(text)[0][:2] == (1, 'V2')


def test_same_words_are_no_rival():
    """Test that a song with the same words does not make it uncertain"""
    results = VerseIndex(VERSES).find('la barca lascia il porto quando il vento della sera')
    assert {result[0] for result in results[:2]} == {1, 4} and results[0][3] > songfinder.SUNG_RATIO


def test_nothing():
    """Test texts without anything"""
    assert VerseIndex([]).find('la barca lascia il porto') == []
    assert VerseIndex(VERSES).find('') == [] and VerseIndex([(1, 'V1', 'Oh')]).find('oh') == []


@pytest.fixture()
def finder(registry):
    """The finder, with the songs"""
    songs = {}
    for song_id in (1, 2, 3):
        xml = SongXML()
        for _, tag, text in [verse for verse in VERSES if verse[0] == song_id]:
            xml.add_verse_to_lyrics(tag[0].lower(), tag[1:], text)
        songs[song_id] = SimpleNamespace(id=song_id, title=f'Song {song_id}', search_lyrics='', authors=[],
                                         lyrics=str(xml.extract_xml(), 'utf-8'))
    media_item = MagicMock()
    media_item.plugin.manager.get_object.side_effect = lambda _, song_id: songs.get(song_id)
    finder = SongFinder(media_item)
    finder.verse_index = VerseIndex([(song.id, *verse) for song in songs.values() for verse in finder.get_verses(song)])
    return finder


def test_sung_verses(finder: SongFinder):
    """Test that the verses of a song follow each other and take the place of the last one"""
    first = finder.find_sung('la barca lascia il porto quando il vento della sera')
    second = finder.find_sung('il marinaio guarda le stelle e ritrova la strada')
    assert [candidate.key for candidate in first] == [(1, 'V1')] and [c.key for c in second] == [(1, 'V2')]
    assert second[0].confidence > 0.6 and 'marinaio' in second[0].detail
    assert finder.replaces(second[0], first[0])
    assert finder.get_context_key(first[0]) == finder.get_context_key(second[0]) == 1


def test_speech_is_not_sung(finder: SongFinder):
    """Test that somebody who speaks does not find a song"""
    for text in ('buongiorno a tutti oggi parliamo della riunione di sabato', 'grazie', ''):
        assert not [candidate for candidate in finder.find_sung(text) if candidate.confidence > 0.6]


def test_slide_of_the_verse(finder: SongFinder):
    """Test that a verse with two slides opens at the one which is sung"""
    item = finder.media_item.build_service_item.return_value
    item.slides = [{'verse': 'V1', 'text': VERSES[0][2]}, {'verse': 'V2', 'text': 'Il marinaio guarda le stelle'},
                   {'verse': 'V2', 'text': 'e ritrova la strada sopra le onde scure'}]
    candidate = finder.find_sung('le stelle e ritrova la strada sopra le onde scure')[0]
    assert finder.create_item(candidate) == (item, 2)
    finder.media_item.create_item_from_id.assert_called_with(1)
