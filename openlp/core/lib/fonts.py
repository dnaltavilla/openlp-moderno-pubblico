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
The :mod:`~openlp.core.lib.fonts` module adds the fonts which come with OpenLP to the ones of the computer. They are
used by the outputs for the livestream, which are drawn by Qt, and by the display, whose page reads "fonts.css".
"""
import logging

from PySide6 import QtGui

from openlp.core.common.applocation import AppLocation

log = logging.getLogger(__name__)

# These fonts are sold by others, and only some computers have them, for example every Mac. OpenLP can not give them to
# anybody, so where they are missing a free font which looks alike is used instead.
SIMILAR = {'Didot': 'Bodoni Moda', 'Avenir': 'Nunito Sans', 'Avenir Next': 'Nunito Sans'}


def get_fonts_path():
    """
    The folder with the fonts. The display can only read what is in its own folder.
    """
    return AppLocation.get_directory(AppLocation.AppDir) / 'core' / 'display' / 'html' / 'fonts'


def load_fonts():
    """
    Add the fonts of OpenLP to the ones of the computer, for as long as OpenLP runs

    :return: The names of the files which could not be read
    """
    failed = []
    for path in sorted(get_fonts_path().glob('*.ttf')):
        if QtGui.QFontDatabase.addApplicationFont(str(path)) < 0:
            log.error(f'The font {path} can not be read')
            failed.append(path.name)
    for name, similar in SIMILAR.items():
        if not QtGui.QFontDatabase.hasFamily(name):
            QtGui.QFont.insertSubstitution(name, similar)
    return failed


def get_available_font(name):
    """
    Get the font which is really used for a name

    :param name: The name of a font
    :return: The same name, or the one of a similar font when this computer does not have it
    """
    if name in SIMILAR and not QtGui.QFontDatabase.hasFamily(name):
        return SIMILAR[name]
    return name
