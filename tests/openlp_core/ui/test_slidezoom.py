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
Package to test the openlp.core.ui.slidezoom package.
"""
from unittest.mock import MagicMock, patch

import pytest
from PySide6 import QtCore, QtGui

from openlp.core.ui import HideMode, slidezoom
from openlp.core.ui.slidezoom import SlideZoom, get_area


class Controller(QtCore.QObject):
    """A live controller with a picture"""
    def __init__(self, path):
        super().__init__()
        self.service_item = MagicMock(**{'is_image.return_value': True, 'get_rendered_frame.return_value': path})
        self.selected_row = 0
        self.hide_mode = None
        self.screen_capture = 'old'
        self.displays = [MagicMock()]
        self.preview_display = MagicMock()
        self.show_picture_taker = MagicMock()
        self.output_has_changed = MagicMock()

    def is_office_show(self, item):
        """Is it PowerPoint?"""
        return not item.is_image()

    def get_hide_mode(self):
        """What is hidden"""
        return self.hide_mode


@pytest.fixture()
def zoom(qapp, tmp_path):
    """The object with its controller, and a slide of 4:3 on a screen of 16:9"""
    image = QtGui.QImage(400, 300, QtGui.QImage.Format.Format_RGB32)
    image.fill(QtGui.QColor('red'))
    image.save(str(tmp_path / 'slide.png'))
    controller = Controller(tmp_path / 'slide.png')
    with patch('openlp.core.ui.slidezoom.ScreenList') as mocked_screens:
        mocked_screens.return_value.current.display_geometry = QtCore.QRect(0, 0, 1600, 900)
        zoom = SlideZoom(controller)
        yield zoom
        if zoom.window:
            zoom.window.close()


@pytest.mark.parametrize('factor, x, y, left, top', [
    (2, 0.5, 0.5, 0.25, 0.25), (2, 0, 0, 0, 0), (2, 1, 1, 0.5, 0.5), (4, 0.5, 0.1, 0.375, 0), (50, 0.5, 0.5, 0.4, 0.4)])
def test_area(factor, x, y, left, top):
    """The part never goes over an edge of the screen"""
    area = get_area(factor, x, y)
    assert (area.x(), area.y()) == pytest.approx((left, top))
    assert area.width() == area.height() == pytest.approx(1 / min(factor, 5))


def test_area_of_another_shape():
    """A place of a slide with borders at its sides is another place of the screen"""
    area = get_area(4, 0, 0.5, QtCore.QSize(400, 300), QtCore.QSize(1600, 900))
    assert (area.left(), area.center().y()) == pytest.approx((0.125, 0.5))
    # The part is wider than the slide: the borders are the same at both sides
    area = get_area(1.25, 0, 0, QtCore.QSize(400, 300), QtCore.QSize(1600, 900))
    assert (area.left(), area.top()) == pytest.approx((0.1, 0))
    assert get_area(1, 0.5, 0.5) is None


def test_picture(zoom: SlideZoom):
    """The page of the display makes a picture bigger, and the next slide is normal again"""
    controller = zoom.controller
    assert zoom.set(2, 0.5, 0.5) is True
    for display in (*controller.displays, controller.preview_display):
        display.set_zoom.assert_called_once_with([0.25, 0.25, 2])
    assert controller.screen_capture is None
    zoom.clear()
    controller.preview_display.set_zoom.assert_called_with(None)
    controller.preview_display.set_zoom.reset_mock()
    zoom.clear()
    controller.preview_display.set_zoom.assert_not_called()


def test_not_possible(zoom: SlideZoom):
    """What is hidden or has only words stays as it is"""
    zoom.controller.hide_mode = HideMode.Blank
    assert zoom.set(2, 0.5, 0.5) is False
    zoom.controller.hide_mode = None
    zoom.controller.service_item.is_image.return_value = False
    with patch.object(slidezoom.MainPicture, 'get_window', return_value=None):
        assert zoom.set(2, 0.5, 0.5) is False
    zoom.controller.service_item = None
    assert zoom.set(2, 0.5, 0.5) is False
    assert zoom.area is None


def test_powerpoint(zoom: SlideZoom):
    """Its picture is shown bigger in a window which does not take the clicks, and which goes away again"""
    zoom.controller.service_item.is_image.return_value = False
    image = QtGui.QImage(1600, 900, QtGui.QImage.Format.Format_RGB32)
    image.fill(QtGui.QColor('blue'))
    painter = QtGui.QPainter(image)
    painter.fillRect(0, 0, 800, 450, QtGui.QColor('lime'))
    painter.end()
    with patch.object(slidezoom.MainPicture, 'get_window', return_value=42), \
            patch('openlp.core.ui.slidezoom.get_window_image', return_value=image):
        assert zoom.set(2, 0, 0, is_on_slide=False) is True
    assert zoom.window.isVisible()
    assert zoom.window.windowFlags() & QtCore.Qt.WindowType.WindowTransparentForInput
    shown = zoom.window.grab().toImage()
    assert {shown.pixelColor(x, y).name() for x in (5, 1590) for y in (5, 890)} == {'#00ff00'}
    cropped = zoom.crop(image)
    assert (cropped.width(), cropped.height(), cropped.pixelColor(799, 449).name()) == (800, 450, '#00ff00')
    zoom.clear()
    assert not zoom.window.isVisible()
    assert zoom.crop(image) is image
