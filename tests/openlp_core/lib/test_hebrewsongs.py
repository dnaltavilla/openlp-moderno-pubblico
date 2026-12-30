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
Test the archive of Hebrew songs
"""
import pytest

from openlp.core.lib import hebrew, hebrewsongs
from openlp.core.lib.translation import split_like


def translate(*lines, language='it'):
    """The translation of some lines"""
    return hebrewsongs.translate_lines(list(lines), language, split_like)[0]


def test_archive_is_complete():
    """Every line has all of its texts, every kind is known and no title is there twice"""
    songs = hebrewsongs.get_songs()
    assert len(songs) > 90 and len({song.title for song in songs}) == len(songs)
    for song in hebrewsongs._get_all():
        assert not song.kind or song.kind in hebrewsongs.KINDS
        assert song.verses
        for line in song.lines:
            assert len(line) == 4 and all(line), line
            assert hebrew.is_hebrew_script(line[1]) and not hebrew.LETTERS.search(line[0] + line[2] + line[3]), line
            assert not any(character in ''.join(line) for character in '<>&'), line


def test_every_line_is_found():
    """Every line is translated with its own text, or with the one of another line which sounds the same"""
    for song in hebrewsongs.get_songs():
        for line in song.lines:
            for text in line[:2]:
                assert translate(text)[0], text
    assert translate('Vehi sheamda laavoteinu velanu') == ['È questa che ha sostenuto i nostri padri e noi']


@pytest.mark.parametrize('lines, expected', [
    (['Hine ma tov u-ma nayim', 'shevet ahim gam yahad'],
     ['Ecco, com’è bello e com’è dolce', 'che i fratelli stiano insieme']),
    (["Vehi she'amda lavoteinu", 'velanu'], ['È questa che ha sostenuto i nostri padri', 'e noi']),
    (["Nisa me'al hashamayim"], ['innalzato al di sopra dei cieli']),
    (['Barukh atah HaShem', 'Elokeinu melekh haolam'],
     ['Benedetto sei tu, Signore', 'nostro Dio, Re dell’universo']),
    (['הִנֵּה מַה טּוֹב וּמַה נָּעִים'], ['Ecco, com’è bello e com’è dolce']),
    (['Shalom aleichem, shalom aleichem'], ['Pace a voi, pace a voi']),
    (['12', 'Amen'], [None, 'Amen']), (['pizza e mandolino'], [None])])
def test_translate(lines, expected):
    """The lines are found also when they are written or divided in another way"""
    assert translate(*lines) == expected


def test_part_of_a_line():
    """Of a line which is not known the words which are known are written in Hebrew"""
    texts, lines = hebrewsongs.translate_lines(['xyzzy oseh shalom bimromav'], 'it', split_like)
    assert texts == [None] and lines == ['xyzzy עושה שלום במרומיו']
    # One or two words are left to the dictionary, which also looks at the ones beside them
    assert hebrewsongs.translate_lines(['xyzzy melech haolam'], 'it', split_like) == ([None], ['xyzzy melech haolam'])


def test_readings():
    """A sound can be different words, and what is already in Hebrew stays"""
    readings = hebrew.get_readings('shalom lo', 3)
    assert len(readings) == 3 and len({text for text, _ in readings}) == 3
    assert hebrew.convert_line('שלום haolam')[0].startswith('שלום ')


def test_song_of_moses():
    """
    The song of Exodus 15 is found, also when it is written in another way
    """
    assert translate("Ashira la'Adonai", "Ki gao ga'a", "Sus ve'rukhvo ram-ah -bayam", 'Elohei avi',
                     'Aromem otkha') == [
        'Canterò al Signore,', 'perché ha trionfato gloriosamente', 'cavallo e cavaliere ha gettato nel mare',
        'Dio di mio padre', 'Ti esalterò']


def test_line_beside_an_unknown_one():
    """
    A line is translated alone when the ones beside it are not known
    """
    assert translate("Ashira la'Adonai", "Ki gao ga'a blablabla") == ['Canterò al Signore', None]
