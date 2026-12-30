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
Test the styles and the choices with pictures
"""
from unittest.mock import MagicMock

from PySide6 import QtCore, QtGui, QtWidgets

from openlp.core.lib.textoutput import get_style
from openlp.core.widgets.stylegallery import StyleGallery, make_picture


def test_pictures_differ(qapp):
    """Every example looks like its style"""
    pictures = [make_picture(get_style(style), ['uno', 'due'], [], QtCore.QSize(160, 90)).toImage() for style in (
        {}, {'valign': 'top'}, {'color': '#ff0000'})]
    assert all(not picture.isNull() for picture in pictures)
    assert pictures[0] != pictures[1] and pictures[0] != pictures[2] and pictures[1] != pictures[2]


def test_gallery_uses_the_width(qapp):
    """All the styles can be reached in a small window too"""
    # GIVEN: Five styles and one of the user
    gallery = StyleGallery(('Examples', 'Mine', 'None yet'), ['uno'])
    chosen = MagicMock()
    gallery.style_chosen.connect(chosen)
    gallery.set_styles({str(number): {} for number in range(5)}, {'mine': {}})

    # WHEN: The window is wide, and then small
    columns = []
    for width in (1200, 400):
        gallery.resizeEvent(QtGui.QResizeEvent(gallery.size(), gallery.size()))
        gallery.resize(width, 600)
        gallery.resizeEvent(QtGui.QResizeEvent(gallery.size(), gallery.size()))
        columns.append(gallery.columns)

    # THEN: The pictures go below each other
    assert columns[0] > columns[1] == 2
    assert gallery.grids[0].getItemPosition(gallery.grids[0].indexOf(gallery.buttons['4']))[:2] == (2, 0)
    assert all(isinstance(button, QtWidgets.QAbstractButton) for button in gallery.buttons.values())

    # AND: A click tells which one
    gallery.buttons['mine'].click()
    chosen.assert_called_once_with('mine')


def test_gallery_uses_the_font(qapp):
    """The styles of OpenLP are shown with the font of the user, and the ones of the user keep their own"""
    gallery = StyleGallery(('Examples', 'Mine', 'None yet'), ['uno'])
    gallery.set_styles({'example': {}}, {'mine': {'font': 'Verdana'}})
    gallery.set_font('Georgia', 'Bold')
    assert (gallery.styles['example']['font'], gallery.styles['example']['font_style']) == ('Georgia', 'Bold')
    assert (gallery.styles['mine']['font'], gallery.styles['mine']['font_style']) == ('Verdana', '')
