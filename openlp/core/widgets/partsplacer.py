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
The :mod:`~openlp.core.widgets.partsplacer` module has a picture on which the parts of a text can be moved and resized.
"""
from PySide6 import QtCore, QtGui, QtWidgets

from openlp.core.lib.textoutput import LEAST_HEIGHT, LEAST_WIDTH, check_place

# How near the mouse has to be, in pixels
HANDLE = 9
# How near an edge has to be to another one in order to jump there, in percent
NEAR = 1.4
KEYS = {QtCore.Qt.Key.Key_Left: (-1, 0), QtCore.Qt.Key.Key_Right: (1, 0), QtCore.Qt.Key.Key_Up: (0, -1),
        QtCore.Qt.Key.Key_Down: (0, 1)}


class PartsPlacer(QtWidgets.QWidget):
    """
    Shows a picture with a frame for every part. The places are the left, the top, the width and the height in percent
    of the picture.
    """
    places_changed = QtCore.Signal()

    def __init__(self, parent=None):
        """
        Constructor
        """
        super().__init__(parent)
        self.picture = QtGui.QPixmap()
        self.setSizePolicy(QtWidgets.QSizePolicy.Policy.Preferred, QtWidgets.QSizePolicy.Policy.Preferred)
        self.places = []
        self.is_active = False
        self.selected = 0
        # What the mouse does now: the horizontal and the vertical side which it pulls, or (0, 0) for the whole part
        self.grip = None
        self.start = None
        self.guides = []

    def set_places(self, places, is_active):
        """
        Show other places

        :param places: The places
        :param is_active: Can the user move them?
        """
        self.places = [list(place) for place in places]
        self.is_active = is_active
        self.selected = min(self.selected, max(0, len(places) - 1))
        self.setMouseTracking(is_active)
        self.setFocusPolicy(QtCore.Qt.FocusPolicy.StrongFocus if is_active else QtCore.Qt.FocusPolicy.NoFocus)
        if not is_active:
            self.unsetCursor()
            self.grip = None
        self.update()

    def set_picture(self, picture):
        """
        Show another picture

        :param QtGui.QPixmap picture: The picture
        """
        has_other_size = picture.deviceIndependentSize() != self.picture.deviceIndependentSize()
        self.picture = picture
        if has_other_size:
            self.updateGeometry()
        self.update()

    def sizeHint(self):
        """
        As large as the picture
        """
        return self.picture.deviceIndependentSize().toSize()

    def minimumSizeHint(self):
        """
        In a small window the picture is smaller, but always whole
        """
        return self.sizeHint() * 0.55

    def get_picture_rect(self):
        """
        Where the picture is in the widget
        """
        size = self.picture.deviceIndependentSize()
        area = QtCore.QSizeF(self.contentsRect().size())
        if size.width() > area.width() or size.height() > area.height():
            size.scale(area, QtCore.Qt.AspectRatioMode.KeepAspectRatio)
        rect = QtCore.QRectF(QtCore.QPointF(0, 0), size)
        rect.moveCenter(QtCore.QRectF(self.contentsRect()).center())
        return rect

    def get_rect(self, place):
        """
        Where a place is in the widget
        """
        picture = self.get_picture_rect()
        left, top, width, height = place
        return QtCore.QRectF(picture.left() + picture.width() * left / 100,
                             picture.top() + picture.height() * top / 100,
                             picture.width() * width / 100, picture.height() * height / 100)

    def find(self, position):
        """
        What is at a position? The selected part is the first one, as it is on top of the other ones.

        :param position: The position in the widget
        :return: The number of the part and the grip, or None
        """
        order = [self.selected, *(index for index in range(len(self.places)) if index != self.selected)]
        for index in order:
            rect = self.get_rect(self.places[index])
            if not rect.adjusted(-HANDLE, -HANDLE, HANDLE, HANDLE).contains(position):
                continue
            # In a small part there still has to be something in the middle which moves it
            near_x, near_y = min(HANDLE, rect.width() / 4), min(HANDLE, rect.height() / 4)
            grip = (-1 if position.x() < rect.left() + near_x else 1 if position.x() > rect.right() - near_x else 0,
                    -1 if position.y() < rect.top() + near_y else 1 if position.y() > rect.bottom() - near_y else 0)
            return index, grip
        return None

    def change(self, grip, place, x, y, is_snapping=False):
        """
        Move the selected part, or some of its sides

        :param grip: The sides, or (0, 0) for the whole part
        :param place: Where it was at the beginning
        :param x: How much to the right, in percent
        :param y: How much to the bottom, in percent
        :param is_snapping: Jump to the edges of other parts and to the middle of the picture
        """
        others = [other for index, other in enumerate(self.places) if index != self.selected]
        result = list(place)
        self.guides = []
        for axis, (side, distance, least) in enumerate(zip(grip, (x, y), (LEAST_WIDTH, LEAST_HEIGHT))):
            low, high = place[axis], place[axis] + place[axis + 2]
            targets = [0, 50, 100, *(edge for other in others for edge in (other[axis], other[axis] + other[axis + 2]))]
            is_moved = grip == (0, 0)
            if is_moved:
                edges = [low, high, (low + high) / 2]
            else:
                edges = [] if not side else [low if side < 0 else high]
            if is_snapping and edges:
                gap, target = min(((target - edge - distance, target) for edge in edges for target in targets),
                                  key=lambda item: abs(item[0]))
                if abs(gap) <= NEAR:
                    distance += gap
                    self.guides.append((axis, target))
            if is_moved:
                low = min(max(0, low + distance), 100 - place[axis + 2])
                high = low + place[axis + 2]
            elif side < 0:
                low = min(max(0, low + distance), high - least)
            elif side > 0:
                high = max(min(100, high + distance), low + least)
            result[axis], result[axis + 2] = low, high - low
        result = check_place(result)
        if result != self.places[self.selected]:
            self.places[self.selected] = result
            self.places_changed.emit()
        self.update()

    def mousePressEvent(self, event):
        """
        Take a part
        """
        found = self.find(event.position()) if self.is_active and \
            event.button() == QtCore.Qt.MouseButton.LeftButton else None
        if not found:
            super().mousePressEvent(event)
            return
        self.selected, self.grip = found
        self.start = event.position(), list(self.places[self.selected])
        self.update()

    def mouseMoveEvent(self, event):
        """
        Move the part, or show what would be moved
        """
        if not self.is_active:
            super().mouseMoveEvent(event)
            return
        if self.grip is None:
            found = self.find(event.position())
            shapes = QtCore.Qt.CursorShape
            self.setCursor(shapes.ArrowCursor if not found else {
                (0, 0): shapes.SizeAllCursor, (1, 0): shapes.SizeHorCursor, (-1, 0): shapes.SizeHorCursor,
                (0, 1): shapes.SizeVerCursor, (0, -1): shapes.SizeVerCursor, (1, 1): shapes.SizeFDiagCursor,
                (-1, -1): shapes.SizeFDiagCursor}.get(found[1], shapes.SizeBDiagCursor))
            return
        picture = self.get_picture_rect()
        moved = event.position() - self.start[0]
        if picture.width() and picture.height():
            self.change(self.grip, self.start[1], moved.x() / picture.width() * 100, moved.y() / picture.height() * 100,
                        not event.modifiers() & QtCore.Qt.KeyboardModifier.AltModifier)

    def mouseReleaseEvent(self, event):
        """
        Leave the part there
        """
        if self.grip is None:
            super().mouseReleaseEvent(event)
            return
        self.grip = None
        self.guides = []
        self.update()

    def keyPressEvent(self, event):
        """
        The arrows move the selected part, together with Shift they change its size. The numbers select a part.
        """
        number = event.key() - QtCore.Qt.Key.Key_1
        if self.is_active and event.key() in KEYS:
            is_size = bool(event.modifiers() & QtCore.Qt.KeyboardModifier.ShiftModifier)
            x, y = KEYS[event.key()]
            self.change((abs(x), abs(y)) if is_size else (0, 0), self.places[self.selected], x, y)
        elif self.is_active and 0 <= number < len(self.places):
            self.selected = number
            self.update()
        else:
            super().keyPressEvent(event)

    def paintEvent(self, event):
        """
        Draw the frames over the picture
        """
        painter = QtGui.QPainter(self)
        painter.setRenderHints(QtGui.QPainter.RenderHint.Antialiasing |
                               QtGui.QPainter.RenderHint.SmoothPixmapTransform)
        picture = self.get_picture_rect()
        painter.drawPixmap(picture, self.picture, QtCore.QRectF(self.picture.rect()))
        if not self.is_active:
            painter.end()
            return
        painter.setPen(QtGui.QPen(QtGui.QColor('#ff4081'), 1, QtCore.Qt.PenStyle.DashLine))
        for axis, target in self.guides:
            if axis:
                y = picture.top() + picture.height() * target / 100
                painter.drawLine(QtCore.QPointF(picture.left(), y), QtCore.QPointF(picture.right(), y))
            else:
                x = picture.left() + picture.width() * target / 100
                painter.drawLine(QtCore.QPointF(x, picture.top()), QtCore.QPointF(x, picture.bottom()))
        # The selected one is drawn at the end, over the other ones
        for index in sorted(range(len(self.places)), key=lambda index: index == self.selected):
            is_selected = index == self.selected
            rect = self.get_rect(self.places[index]).adjusted(1, 1, -1, -1)
            color = QtGui.QColor('#ffd54f' if is_selected else '#ffffff')
            # Two lines, so that it can be seen over every color
            painter.setBrush(QtCore.Qt.BrushStyle.NoBrush)
            painter.setPen(QtGui.QPen(QtGui.QColor(0, 0, 0, 160), 4))
            painter.drawRect(rect)
            painter.setPen(QtGui.QPen(color, 2, QtCore.Qt.PenStyle.SolidLine if is_selected else
                                      QtCore.Qt.PenStyle.DashLine))
            painter.drawRect(rect)
            if len(self.places) > 1:
                badge = QtCore.QRectF(rect.left(), rect.top(), 20, 18)
                painter.fillRect(badge, color)
                painter.setPen(QtGui.QColor('#000000'))
                painter.drawText(badge, QtCore.Qt.AlignmentFlag.AlignCenter, str(index + 1))
            if is_selected:
                painter.setPen(QtGui.QPen(QtGui.QColor('#000000'), 1))
                painter.setBrush(color)
                for corner in (rect.topRight(), rect.bottomLeft(), rect.bottomRight()):
                    painter.drawRect(QtCore.QRectF(corner.x() - 4, corner.y() - 4, 8, 8))
        painter.end()
