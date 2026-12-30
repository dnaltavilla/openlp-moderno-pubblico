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
Test what the rows of a picture stand for
"""
import pytest

from openlp.core.ui.servicepictureform import split_row


@pytest.mark.parametrize('row, expected', [
    ('Inoltrato da Marta', []), ('Mercoled\u00ec 15.04', []), ('30 dicembre 2026', []), ('21:38', []), ('6. 21:38', []),
    ('5.', []), ('Domenica', []), ('314', ['314']), ('2Pi 3:3 17:43', ['2Pi 3:3']),
    ('Giovanni 3:16', ['Giovanni 3:16']),
    ('Mai solo 10:30', ['Mai solo']), ('Domenica gloriosa', ['Domenica gloriosa']),
    ('Sal 23; 24', ['Sal 23', 'Sal 24'])])
def test_split_row(row, expected):
    """Dates, times and what a messenger adds are left out"""
    assert split_row(row) == expected
