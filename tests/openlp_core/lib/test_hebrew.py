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
Test the Hebrew which is written with our letters
"""
import sqlite3
from pathlib import Path
from unittest.mock import patch

import pytest

from openlp.core.lib import hebrew, translation


SONG = ['Al kol hanissim', 've-al hapurkan', 've-al hagvurot', 've-al hateshuot']


def get_words(text):
    """The words without the points"""
    return hebrew.MARKS.sub('', text).split()


class FakeService:
    """It only knows Hebrew letters"""
    name = 'fake'

    def __init__(self):
        self.asked = []

    def translate(self, texts, source, target):
        self.asked.append((texts, source))
        return ['For all the miracles of Jehovah'] * len(texts)


@pytest.mark.parametrize('line, expected', [
    ('Al kol hanissim', 'על כל הנסים'), ('Shema Yisrael', 'שמע ישראל'), ('Hallelu', 'הללו')])
def test_convert_line(line, expected):
    """The words are written with Hebrew letters"""
    assert get_words(hebrew.convert_line(line)[0]) == expected.split()


@pytest.mark.parametrize('lines', [
    ['Signore, tu sei la mia luce', 'e la mia salvezza'], ['Lord, you are my light', 'my salvation and my song'],
    ['Alleluia, alleluia'], ['Kyrie eleison'], ['Amen'], ['Señor, tú eres mi luz'], ['Gloria in excelsis Deo'], []])
def test_other_languages(lines):
    """Other languages are not taken for Hebrew, also when they have a word of it"""
    assert not any(hebrew.find_hebrew(lines, translation._get_common_words()))


def test_detect_languages():
    """A song can have verses in Hebrew and in another language"""
    slides = [SONG, ['Per tutti i miracoli', 'e per la salvezza che ci hai dato'], ['', '']]
    assert translation.detect_languages(slides, 'en')[:2] == [hebrew.CODE, 'it']
    assert translation.detect_languages([['על כל הנסים']], 'it') == ['he']
    assert translation.detect_languages([[]], 'it') == ['it']


def test_translate_song():
    """Only the slides in another language are translated, and the service gets Hebrew letters"""
    service = FakeService()
    # The dictionary would see that this is not what the line says
    with patch('openlp.core.lib.translation.hebrewwords.get_score', return_value=None):
        result = translation.translate_song(service, [['Al kol hagvurot'], ['Per tutti']], [hebrew.CODE, 'it'], 'it')
    assert result == [['For all the miracles of Signore'], ['']]
    (texts, source), = service.asked
    assert source == 'he' and get_words(texts[0]) == ['על', 'כל', 'הגבורות']


def test_get_route():
    """It needs the packages of Hebrew"""
    assert translation.get_route(hebrew.CODE, 'it') == translation.get_route('he', 'it') == ['he-en', 'en-it']
    assert translation.get_route(hebrew.CODE, 'en') == ['he-en']


def test_store_forgets_wrong_hebrew(tmp_path: Path):
    """What was translated from the wrong language is made again, but not the rest and what the user has written"""
    with patch('openlp.core.lib.translation.AppLocation.get_data_path', return_value=tmp_path):
        store = translation.TranslationStore()
        store.save([(['Al kol hanissim'], ['Wrong']), (['Santo Dio'], ['Holy God'])], 'en', 'local')
        store.save([(['Al hanissim'], ['Mine'])], 'en', 'manual')
        connection = sqlite3.connect(store.path)
        connection.execute('PRAGMA user_version = 3')
        connection.close()
        store = translation.TranslationStore()
        assert store.get(['Al kol hanissim'], 'en') is None
        assert store.get(['Santo Dio'], 'en') == ['Holy God']
        assert store.get(['Al hanissim'], 'en') == ['Mine']


def test_bible_reference_is_not_hebrew():
    """
    The place of a verse only looks like Hebrew
    """
    assert hebrew.get_share('(Ger 31:8-9)') == 0
