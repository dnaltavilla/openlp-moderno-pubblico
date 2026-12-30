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
Test the dictionary of Hebrew with our letters
"""
import pytest

from openlp.core.lib import hebrew, hebrewwords, translation


@pytest.mark.parametrize('line, expected', [
    ('Kan belibi HaMashiach', 'Qui nel mio cuore il Messia'),
    ('Shochen beheichalo', 'Che dimora nel suo tempio'),
    ('Akriv pri sfatai lefaneicha', 'Offrirò il frutto delle mie labbra davanti a te'),
    ('shem Adonai', 'Il nome del Signore'),
    ('avinu', 'Nostro padre'),
    ('atah gadol', 'Tu sei grande'),
    ('kol haam', "Tutto il popolo"),
    ('Shalom Jerusalem', 'Pace Gerusalemme'),
])
def test_translate_line(line, expected):
    """
    Test that a line is translated word by word, with the small words and the owners
    """
    assert hebrewwords.translate_line(line, 'it') == (expected, 1)


def test_translate_line_english():
    """
    Test a line in English, where the adjective comes first
    """
    assert hebrewwords.translate_line('shem gadol', 'en')[0] == 'Great name'
    assert hebrewwords.translate_line('beyadecha', 'en')[0] == 'In your hand'


@pytest.mark.parametrize('ways', [
    ('kol berech', 'chol berekh', "kol b'erech"), ('lefanecha', 'lefaneicha', 'lefanekha', "l'fanecha"),
    ('Mashiach', 'Mashiah', 'Mashiakh', 'maschiach'), ('beyadecha', "b'yadcha", 'beyadekha')])
def test_different_spelling(ways):
    """
    Test that a word is found in all the ways in which people write it
    """
    assert len({hebrewwords.translate_line(way, 'it') for way in ways}) == 1
    assert hebrewwords.get_known(ways[0]) == 1


def test_word_of_the_bible():
    """
    Test that a word which only sounds a bit like one of the dictionary is not taken for it
    """
    assert hebrewwords.get_known('orach') == 0
    assert hebrewwords.get_known('') == 0


def test_get_readings():
    """
    Test that the words are written with the letters of the dictionary: "kan" is "here", and not "yes"
    """
    assert hebrewwords.get_readings('Kan belibi HaMashiach') == ['כאן בלבי המשיח']
    assert hebrewwords.get_readings('Rainu ma koreh!') == ['ראינו מה קורה!']


def test_get_score():
    """
    Test that a wrong translation is noticed, and that other words for the same thing are not wrong
    """
    line = 'Kol berech tichra lefanecha'
    assert hebrewwords.get_score(line, 'Sì, grazie', 'it') == 0
    assert hebrewwords.get_score(line, 'Ogni ginocchio si inchinerà davanti a te', 'it') == 1
    assert hebrewwords.get_score(line, 'ogni ginocchio ' * 40, 'it') == 0
    assert hebrewwords.get_score('Bla ble blu bli', 'Niente', 'it') is None


def test_file():
    """
    Test that everything in the dictionary can be found again
    """
    path = hebrewwords.AppLocation.get_directory(hebrewwords.AppLocation.AppDir)
    lines = (path / 'core' / 'lib' / 'json' / 'hebrew_words.txt').read_text(encoding='utf-8').split('\n')
    forms = hebrewwords.read_words(lines)
    assert len(forms) > 2000
    for form in forms:
        assert form.sound and len(form.texts) == 2, form
        assert hebrew.LETTERS.search(form.hebrew) and not hebrew.MARKS.search(form.hebrew), form


class Service:
    """
    A service which translates everything with the same words
    """
    def __init__(self, answer):
        self.answer, self.calls = answer, []

    def translate(self, texts, source, target):
        self.calls.append((list(texts), source, target))
        return [self.answer for _ in texts]


def test_translate_slides_wrong_service():
    """
    Test that the dictionary is used when the service has not understood a line
    """
    service = Service('Sì, grazie')
    result = translation.translate_slides(service, [['Kooli mishtachaveh lefanecha']], hebrew.CODE, 'it')
    assert result == [['Tutto me stesso si prostra davanti a te']]
    assert service.calls[0] == (['כולי משתחווה לפניך'], 'he', 'it')


def test_translate_slides_good_service():
    """
    Test that a good translation of the service is kept
    """
    service = Service('Mi inchino davanti a te con tutto me stesso')
    result = translation.translate_slides(service, [['Kooli mishtachaveh lefanecha']], hebrew.CODE, 'it')
    assert result == [['Mi inchino davanti a te con tutto me stesso']]


def test_translate_slides_other_language():
    """
    Test that an English line between Hebrew ones is not taken for Hebrew
    """
    service = Service('Quando arriva il Messia')
    result = translation.translate_slides(service, [['When Messiah comes']], hebrew.CODE, 'it')
    assert result == [['Quando arriva il Messia']]
    assert service.calls == [(['When Messiah comes'], 'en', 'it')]


def test_get_versions():
    """
    Test that the user can also choose what the dictionary says
    """
    versions = translation.get_versions([Service('Sì, grazie')], ['Kooli mishtachaveh lefanecha'], hebrew.CODE, 'it')
    assert ['Tutto me stesso si prostra davanti a te'] in versions
