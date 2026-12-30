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
Test the fonts which come with OpenLP
"""
from unittest.mock import patch

from PySide6 import QtGui

from openlp.core.lib import fonts


def test_load_fonts(qapp):
    """Every font of OpenLP can be used, with its styles and its license"""
    assert fonts.load_fonts() == []
    for name in ('Montserrat', *fonts.SIMILAR.values()):
        assert {'Regular', 'Bold', 'Italic', 'Bold Italic'} <= set(QtGui.QFontDatabase.styles(name)), name
        assert (fonts.get_fonts_path() / f'{name.replace(" ", "")}-OFL.txt').is_file()


def test_display_has_the_same_fonts():
    """The page of the display reads every file which it names"""
    text = (fonts.get_fonts_path().parent / 'fonts.css').read_text(encoding='utf-8')
    names = [part.split('"')[0] for part in text.split('url("fonts/')[1:]]
    assert len(names) == 12
    assert all((fonts.get_fonts_path() / name).is_file() for name in names)


def test_get_available_font(qapp):
    """A font which is sold is used when it is there, and otherwise one which looks alike"""
    with patch.object(QtGui.QFontDatabase, 'hasFamily', return_value=False):
        assert fonts.get_available_font('Didot') == 'Bodoni Moda'
        assert fonts.get_available_font('Avenir') == 'Nunito Sans'
        assert fonts.get_available_font('Unknown') == 'Unknown'
    with patch.object(QtGui.QFontDatabase, 'hasFamily', return_value=True):
        assert fonts.get_available_font('Didot') == 'Didot'
