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
Test the pictures of the presentation of another program
"""
from unittest.mock import MagicMock, patch

import pytest
from PySide6 import QtCore, QtGui

from openlp.core.common.settings import Settings
from openlp.core.ui import HideMode, showpicture
from openlp.core.ui.showpicture import ShowPicture


class Controller(QtCore.QObject):
    """A live controller with a presentation of PowerPoint"""
    def __init__(self):
        super().__init__()
        self.service_item = MagicMock(unique_identifier='id')
        self.hide_mode = None
        self.zoom = MagicMock(area=None)

    def is_office_show(self, item):
        """It is one"""
        return True

    def get_hide_mode(self):
        """What is hidden"""
        return self.hide_mode


@pytest.fixture()
def taker(settings: Settings):
    """The object, with its controller"""
    controller = Controller()
    taker = ShowPicture(controller)
    yield taker
    taker.timer.stop()


def get_picture(color, size=(1920, 1080)):
    """A picture with one colour"""
    image = QtGui.QImage(*size, QtGui.QImage.Format.Format_RGB32)
    image.fill(QtGui.QColor(color))
    return image


def test_only_changes_are_told(taker: ShowPicture):
    """Test that a picture is only told when it is another one, and that it is not too large"""
    slot = MagicMock()
    taker.changed.connect(slot)
    with patch.object(showpicture, 'get_window_image', side_effect=[get_picture('red'), get_picture('red'),
                                                                    get_picture('blue'), None]):
        for _ in range(4):
            taker.make_picture(1, 'id')
    assert slot.call_count == 2
    image = QtGui.QImage()
    image.loadFromData(QtCore.QByteArray.fromBase64(slot.call_args[0][0].encode()))
    assert (image.width(), image.height(), slot.call_args[0][1]) == (1280, 720, 'id')


@pytest.mark.parametrize('mode, is_needed', [(None, True), (HideMode.Blank, False), (HideMode.Screen, False),
                                             (HideMode.Theme, False)])
def test_stops_when_hidden(taker: ShowPicture, mode: HideMode, is_needed: bool):
    """Test that nothing is taken while the audience does not see the presentation"""
    taker.controller.hide_mode = mode
    taker.update()
    assert taker.timer.isActive() is is_needed


def test_no_presentation(taker: ShowPicture):
    """Test that it ends when nothing is live any more"""
    taker.update()
    taker.controller.service_item = None
    taker.take_picture()
    assert not taker.timer.isActive()


def test_broken_window(taker: ShowPicture):
    """Test that an error does not end the thread"""
    with patch.object(showpicture, 'get_window_image', side_effect=OSError):
        taker.make_picture(1, 'id')
    assert taker.last_pixels is None
