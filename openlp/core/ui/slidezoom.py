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
The :mod:`~openlp.core.ui.slidezoom` module makes a part of the live slide bigger, for the audience and for
everybody who sees the same picture.

Slides which are pictures are made bigger by the page of the display. PowerPoint can not be told to do it, so its
picture is shown bigger in a window above it. That window never gets a click: PowerPoint still gets all of them.
"""
import logging

from PySide6 import QtCore, QtGui, QtWidgets

from openlp.core.api.mainpicture import MainPicture
from openlp.core.display.screens import ScreenList
from openlp.core.lib.windowpicture import get_window_image

log = logging.getLogger(__name__)

MAX_ZOOM = 5
# Less than this is the normal size
MIN_ZOOM = 1.02


def get_area(factor, x, y, slide_size=None, screen_size=None):
    """
    Find the part of the screen which is shown bigger

    :param factor: How much bigger
    :param x: The middle of the part, from 0 at the left to 1
    :param y: The middle of the part, from 0 at the top to 1
    :param QtCore.QSize slide_size: The size of the slide, when the middle is a place of the slide and not of the screen
    :param QtCore.QSize screen_size: The size of the screen
    :return: A QRectF with places from 0 to 1, or None for the normal size
    """
    factor = min(factor, MAX_ZOOM)
    if factor < MIN_ZOOM:
        return None
    width = height = 1
    if slide_size and screen_size and not slide_size.isEmpty() and not screen_size.isEmpty():
        # A slide with another shape has black borders at two sides
        fitted = QtCore.QSizeF(slide_size).scaled(QtCore.QSizeF(screen_size), QtCore.Qt.AspectRatioMode.KeepAspectRatio)
        width = fitted.width() / screen_size.width()
        height = fitted.height() / screen_size.height()
    size = 1 / factor
    return QtCore.QRectF(_get_edge(x, width, size), _get_edge(y, height, size), size, size)


def _get_edge(middle, length, size):
    """
    Find where the part begins, in one direction. As much as possible of it is on the slide, and not on its borders.

    :param middle: The middle of the part on the slide, from 0 to 1
    :param length: How much of the screen the slide has
    :param size: How much of the screen the part has
    """
    if size >= length:
        return (1 - size) / 2
    start = (1 - length) / 2
    return min(max(start + middle * length - size / 2, start), start + length - size)


class ZoomWindow(QtWidgets.QWidget):
    """
    Shows a part of a picture on the whole screen of the audience
    """
    def __init__(self):
        flags = QtCore.Qt.WindowType
        super().__init__(None, flags.Tool | flags.FramelessWindowHint | flags.WindowStaysOnTopHint |
                         flags.WindowDoesNotAcceptFocus | flags.WindowTransparentForInput)
        self.setAttribute(QtCore.Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setAttribute(QtCore.Qt.WidgetAttribute.WA_OpaquePaintEvent)
        self.setCursor(QtCore.Qt.CursorShape.BlankCursor)
        self.image = QtGui.QImage()
        self.area = QtCore.QRectF(0, 0, 1, 1)

    def paintEvent(self, event):
        """
        Draw the part
        """
        painter = QtGui.QPainter(self)
        painter.setRenderHint(QtGui.QPainter.RenderHint.SmoothPixmapTransform)
        width, height = self.image.width(), self.image.height()
        painter.drawImage(QtCore.QRectF(self.rect()), self.image, QtCore.QRectF(
            self.area.x() * width, self.area.y() * height, self.area.width() * width, self.area.height() * height))


class SlideZoom(QtCore.QObject):
    """
    Knows which part of the live slide is shown bigger
    """
    def __init__(self, controller):
        """
        :param controller: The live controller
        """
        super().__init__(controller)
        self.controller = controller
        # It is always replaced as a whole, as other threads read it too
        self.area = None
        self.window = None

    def is_possible(self):
        """
        Can the live item be shown bigger?
        """
        item = self.controller.service_item
        if not item or self.controller.get_hide_mode() is not None:
            return False
        return item.is_image() or (self.controller.is_office_show(item) and bool(MainPicture.get_window(item)))

    def set(self, factor, x, y, is_on_slide=True):
        """
        Show a part of the slide bigger, or all of it again

        :param factor: How much bigger, 1 for the normal size
        :param x: The middle of the part, from 0 to 1
        :param y: The middle of the part, from 0 to 1
        :param is_on_slide: The middle is a place of the slide, and not of the screen
        :return: False if this is not possible with the live item
        """
        if not self.is_possible():
            return False
        item = self.controller.service_item
        screen = ScreenList().current.display_geometry
        slide_size = None
        if is_on_slide:
            picture = item.get_rendered_frame(self.controller.selected_row or 0)
            slide_size = QtGui.QImageReader(str(picture)).size()
        area = get_area(factor, x, y, slide_size, screen.size())
        if area is None:
            self.clear()
            return True
        self.area = area
        if item.is_image():
            self._tell_displays()
        else:
            if not self.window:
                self.window = ZoomWindow()
            if not self.window.isVisible():
                image = get_window_image(MainPicture.get_window(item))
                if image is None or image.isNull():
                    self.clear()
                    return False
                self.window.image = image
                self.window.setGeometry(screen)
            self.window.area = area
            self.window.show()
            self.window.raise_()
            self.window.update()
            self.controller.show_picture_taker.update()
        self.controller.screen_capture = None
        self.controller.output_has_changed()
        return True

    def clear(self):
        """
        The normal size again, also because something else is live
        """
        if self.area is None:
            return
        self.area = None
        if self.window:
            self.window.hide()
            self.window.image = QtGui.QImage()
        self._tell_displays()
        self.controller.screen_capture = None
        self.controller.show_picture_taker.update()
        self.controller.output_has_changed()

    def set_picture(self, image):
        """
        PowerPoint shows something else on the same slide, for example a video

        :param QtGui.QImage image: The whole picture
        """
        if self.area is not None and self.window and self.window.isVisible():
            self.window.image = image
            self.window.update()

    def crop(self, image):
        """
        Get the part of a picture of the screen which the audience sees. This can be done in every thread.

        :param QtGui.QImage image: The whole picture
        """
        area = self.area
        if area is None or image is None or image.isNull():
            return image
        width, height = image.width(), image.height()
        return image.copy(round(area.x() * width), round(area.y() * height), max(1, round(area.width() * width)),
                          max(1, round(area.height() * height)))

    def _tell_displays(self):
        """
        The page of the display makes pictures bigger by itself
        """
        area = [self.area.x(), self.area.y(), 1 / self.area.width()] if self.area is not None else None
        for display in [*self.controller.displays, self.controller.preview_display]:
            display.set_zoom(area)
