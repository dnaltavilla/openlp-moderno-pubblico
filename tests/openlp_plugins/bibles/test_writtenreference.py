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
"""
Test the references of a written line
"""
import pytest

from openlp.plugins.bibles.lib.writtenreference import find_written_references, split_references


@pytest.mark.parametrize('text, expected', [
    ('Gv 3:16', (43, 3, (16,), False)), ('1 Cor 13, 4-7', (46, 13, (4, 7), True)),
    ('Lettura: 2\u00aa Timoteo 3.16', (55, 3, (16,), False)), ('Salmo 23', (19, 23, (), False)),
    ('II Re 5 vv. 1-14', (12, 5, (1, 14), True)), ('Is. 53:4,5,6', (23, 53, (4, 5, 6), False)),
    ('Giovani 1:1', (43, 1, (1,), False)), ('3 Romani 8:28', (45, 8, (28,), False)),
    ('1Giovanni 4:8', (62, 4, (8,), False)), ('Ebrei 11:1 e 6', (58, 11, (1, 6), False)),
    ('Ge 21:1-13', (1, 21, (1, 13), True)), ('2Pi 3:3', (61, 3, (3,), False)), ('1 P 2:9', (60, 2, (9,), False)),
    ('Matthew 5:3 \u2013 12', (40, 5, (3, 12), True))])
def test_found(text, expected):
    """The books are found by their names, their abbreviations and with a wrong letter"""
    assert [reference.key for reference in find_written_references(text)] == [expected]


@pytest.mark.parametrize('text', ['Mai pi\u00f9 solo', '30 dicembre 2026', 'Inno 314', 'Ore 10:30 culto', 'n. 45', '',
                                  'La 5', 'so 3', 'Ti amo 3',
                                  '21:38'])
def test_nothing(text):
    """Titles, dates and numbers are no references"""
    assert find_written_references(text) == []


def test_two():
    """There can be more than one"""
    assert [reference.book_id for reference in find_written_references('Sal 100 e Rm 12:1-2')] == [19, 45]


@pytest.mark.parametrize('text, expected', [
    ('Pr 9:8; 13:1; 22:10; 29:8;', ['Pr 9:8', 'Pr 13:1', 'Pr 22:10', 'Pr 29:8']), ('Sal 23; 24', ['Sal 23', 'Sal 24']),
    ('Gv 3:16, 17, 4:2', ['Gv 3:16, 17', 'Gv 4:2']), ('Gv 3:16', ['Gv 3:16']), ('Mai solo', ['Mai solo']),
    ('Rm 8:1; 1 Cor 13:4', ['Rm 8:1', '1 Cor 13:4'])])
def test_split_references(text, expected):
    """Every passage is a thing of its own, also when its book is only written once"""
    assert split_references(text) == expected


def test_number_of_a_list():
    """"1. Gv 3:16" can be a letter of John or the first thing of the plan"""
    found = find_written_references('1. Gv 3:16')
    assert [reference.book_id for reference in found] == [62, 43]
    assert found[0].confidence < 0.85
