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
The short animations of the tour. They are drawn, so that they are sharp on every screen, have the colours of OpenLP and
need no words. On the left there is what the user does, on the right what the audience sees.
"""
from PySide6 import QtCore, QtGui, QtWidgets

from openlp.core.ui.style import get_colors

SIZE = QtCore.QSizeF(420, 170)
INTERVAL = 40
SCREEN = QtCore.QRectF(270, 30, 136, 82)
LIST = QtCore.QRectF(14, 14, 200, 142)
GREEN = '#16A34A'
ORANGE = '#E08A00'
# The words of the audience, as widths of the lines of every verse
VERSES = ((84, 100, 70, 92), (100, 76, 94, 62), (70, 96, 88, 104))


def ease(time, start, duration=0.6):
    """
    Get how far a movement is, from 0 to 1. It starts and ends slowly.

    :param time: The time of the animation in seconds
    :param start: When the movement starts
    :param duration: How long it takes
    """
    part = min(1.0, max(0.0, (time - start) / duration))
    return part * part * (3 - 2 * part)


class TourScene(QtWidgets.QWidget):
    """
    Plays one of the animations again and again
    """
    def __init__(self, parent=None):
        """
        Create it, without an animation
        """
        super().__init__(parent)
        self.name = ''
        self.time = 0.0
        self.painter = None
        self.colors = get_colors()
        self.setFixedHeight(int(SIZE.height()))
        self.timer = QtCore.QTimer(self)
        self.timer.setInterval(INTERVAL)
        self.timer.timeout.connect(self.on_tick)

    def play(self, name):
        """
        Play an animation from the beginning

        :param name: The name of the animation, or nothing to hide the widget
        """
        self.name = name
        self.time = 0.0
        self.colors = get_colors()
        self.setVisible(bool(name))
        self._update_timer()
        self.update()

    def _update_timer(self):
        """
        Nothing is drawn while nobody can see it
        """
        if self.name and self.isVisible():
            self.timer.start()
        else:
            self.timer.stop()

    def showEvent(self, event):
        """
        Go on
        """
        super().showEvent(event)
        self._update_timer()

    def hideEvent(self, event):
        """
        Stop
        """
        super().hideEvent(event)
        self.timer.stop()

    def on_tick(self):
        """
        Show the next picture
        """
        self.time += INTERVAL / 1000
        if self.time >= SCENES[self.name][1]:
            self.time = 0.0
        self.update()

    def paintEvent(self, event):
        """
        Draw the picture of this moment
        """
        if self.name not in SCENES:
            return
        self.painter = QtGui.QPainter(self)
        self.painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        self.box(QtCore.QRectF(0.5, 0.5, self.width() - 1, self.height() - 1), 'alternate', 'border', 8)
        scale = min(self.width() / SIZE.width(), self.height() / SIZE.height())
        self.painter.translate((self.width() - SIZE.width() * scale) / 2, (self.height() - SIZE.height() * scale) / 2)
        self.painter.scale(scale, scale)
        SCENES[self.name][0](self, self.time)
        self.painter.end()
        self.painter = None

    def color(self, name):
        """
        Get a colour of the theme, or any other one
        """
        return QtGui.QColor(self.colors.get(name, name))

    def box(self, rect, color, border=None, radius=4):
        """
        Draw a rectangle with round corners
        """
        self.painter.setPen(QtGui.QPen(self.color(border), 1) if border else QtCore.Qt.PenStyle.NoPen)
        self.painter.setBrush(self.color(color))
        self.painter.drawRoundedRect(rect, radius, radius)

    def words(self, x, y, width, color='muted', height=5):
        """
        Draw a line of words, which is only a bar
        """
        if width > 0:
            self.box(QtCore.QRectF(x, y, width, height), color, radius=height / 2)

    def rows(self, count, selected=-1.0, icon=None, area=LIST, faded=()):
        """
        Draw a list

        :param count: How many rows it has
        :param selected: The row which is selected. It can be between two of them.
        :param icon: The colour of the square in front of every row
        :param area: Where the list is
        :param faded: Rows which are leaving, as a dictionary with how much of them is still there
        """
        self.box(area, 'base', 'border')
        height = area.height() / 5
        if selected >= 0:
            self.box(QtCore.QRectF(area.left() + 3, area.top() + 3 + selected * height, area.width() - 6, height - 6),
                     'accent')
        for row in range(count):
            y = area.top() + row * height + height / 2
            self.painter.setOpacity(dict(faded).get(row, 1.0))
            color = 'accent_text' if abs(selected - row) < 0.5 else 'muted'
            if icon:
                self.box(QtCore.QRectF(area.left() + 10, y - 6, 12, 12), icon, radius=3)
            self.words(area.left() + (30 if icon else 12), y - 3, (area.width() - 50) * (0.6 + 0.2 * (row * 2 % 3)),
                       color)
        self.painter.setOpacity(1.0)

    def screen(self, lines, opacity=1.0, color='#FFFFFF', extra=(), is_on=True):
        """
        Draw what the audience sees

        :param lines: The widths of the lines
        :param opacity: How much of them can be seen
        :param color: The colour of the words
        :param extra: The widths of the lines of the translation
        :param is_on: Does the projector show OpenLP?
        """
        self.box(SCREEN.adjusted(-4, -4, 4, 4), 'strong_border', radius=6)
        self.box(SCREEN, '#0B1220' if is_on else 'border', radius=3)
        self.box(QtCore.QRectF(SCREEN.center().x() - 2, SCREEN.bottom() + 4, 4, 14), 'strong_border', radius=0)
        self.box(QtCore.QRectF(SCREEN.center().x() - 22, SCREEN.bottom() + 17, 44, 4), 'strong_border')
        if not is_on:
            return
        self.painter.setOpacity(opacity)
        step = 14 if len(lines) > 2 or extra else 18
        top = SCREEN.center().y() - (len(lines) + len(extra)) * step / 2 + 4
        y = top
        for index, width in enumerate(lines):
            self.words(SCREEN.center().x() - width / 2, y, width, color, 6)
            y += step
            if index < len(extra):
                self.words(SCREEN.center().x() - extra[index] / 2, y, extra[index], '#FACC15', 5)
                y += step
        self.painter.setOpacity(1.0)

    def cursor(self, points, clicks=()):
        """
        Draw the mouse, and a circle where it clicks

        :param points: The way of the mouse: the moment, x and y
        :param clicks: The moments of the clicks
        """
        x, y = points[0][1:]
        for start, new_x, new_y in points[1:]:
            part = ease(self.time, start)
            x, y = x + (new_x - x) * part, y + (new_y - y) * part
        for click in clicks:
            age = (self.time - click) / 0.45
            if 0 <= age <= 1:
                color = self.color('accent')
                color.setAlphaF(1 - age)
                self.painter.setPen(QtGui.QPen(color, 3))
                self.painter.setBrush(QtCore.Qt.BrushStyle.NoBrush)
                self.painter.drawEllipse(QtCore.QPointF(x, y), 5 + 14 * age, 5 + 14 * age)
        arrow = QtGui.QPolygonF([QtCore.QPointF(x + dx, y + dy) for dx, dy in (
            (0, 0), (0, 17), (4, 13), (7, 20), (10, 19), (7, 12), (13, 12))])
        self.painter.setPen(QtGui.QPen(QtGui.QColor('#FFFFFF'), 1.2))
        self.painter.setBrush(QtGui.QColor('#111827'))
        self.painter.drawPolygon(arrow)

    def key(self, x, y, text, is_pressed):
        """
        Draw a key of the keyboard
        """
        rect = QtCore.QRectF(x, y + (2 if is_pressed else 0), 30, 24)
        self.box(rect, 'accent' if is_pressed else 'button', 'strong_border', 5)
        self.painter.setPen(self.color('accent_text' if is_pressed else 'text'))
        self.painter.drawText(rect, QtCore.Qt.AlignmentFlag.AlignCenter, text)

    def switch(self, x, y, on):
        """
        Draw a switch

        :param on: How far it is switched on, from 0 to 1
        """
        self.box(QtCore.QRectF(x, y, 40, 20), GREEN if on > 0.5 else 'strong_border', radius=10)
        self.box(QtCore.QRectF(x + 2 + 20 * on, y + 2, 16, 16), '#FFFFFF', radius=8)

    def draw_live(self, time):
        """
        A double click opens a song, and a button sends it live
        """
        is_open, is_live = time > 1.5, time > 3.0
        self.rows(4, 1 if is_open else -1, 'accent_hover')
        button = QtCore.QRectF(222, 120, 34, 26)
        self.box(button, 'live' if is_live else 'button', 'border')
        self.painter.setPen(QtCore.Qt.PenStyle.NoPen)
        self.painter.setBrush(self.color('text' if is_open else 'disabled'))
        self.painter.drawPolygon(QtGui.QPolygonF([QtCore.QPointF(234, 127), QtCore.QPointF(234, 139),
                                                  QtCore.QPointF(245, 133)]))
        self.screen(VERSES[0], ease(time, 3.0, 0.5) if is_live else 0)
        self.cursor(((0, 180, 140), (0.4, 90, 54), (2.0, 240, 134)), (1.1, 1.4, 2.9))

    def draw_next(self, time):
        """
        The arrow key goes to the next verse
        """
        row = ease(time, 1.0, 0.25) + ease(time, 2.6, 0.25)
        self.rows(3, row)
        number = int(time > 1.0) + int(time > 2.6)
        self.screen(VERSES[number], ease(time, (0, 1.0, 2.6)[number] - 0.01, 0.4) if number else 1)
        self.key(225, 122, '\u2193', 0.9 < time < 1.3 or 2.5 < time < 2.9)

    def draw_edit(self, time):
        """
        The verse is written again right in the list, and the screen changes with it
        """
        self.rows(4, 1)
        height = LIST.height() / 5
        width = 60 + 80 * ease(time, 1.6, 1.4)
        if 1.2 < time < 3.4:
            rect = QtCore.QRectF(LIST.left() + 3, LIST.top() + 3 + height, LIST.width() - 6, height - 6)
            self.box(rect, 'base', 'accent')
            self.words(rect.left() + 9, rect.center().y() - 3, width, 'text')
            if int(time * 3) % 2:
                self.box(QtCore.QRectF(rect.left() + 12 + width, rect.top() + 4, 2, rect.height() - 8), 'text')
        lines = VERSES[0] if time < 3.4 else (84, 100, 112, 92)
        self.screen(lines, 1 if time < 3.4 else 0.3 + 0.7 * ease(time, 3.4, 0.5))
        self.key(225, 122, 'F2', 0.8 < time < 1.2)

    def draw_order(self, time):
        """
        A verse is dragged to another place
        """
        part = ease(time, 1.4, 1.0)
        self.rows(4, 0, area=QtCore.QRectF(14, 60, 200, 96))
        places = {'V1': 0, 'C1': 1 + part, 'V2': 2 - part}
        for name in ('V1', 'V2', 'C1'):
            rect = QtCore.QRectF(14 + places[name] * 66, 20 - (6 if name == 'C1' and 0 < part < 1 else 0), 58, 26)
            self.box(rect, 'accent' if name == 'C1' else 'button', 'border', 13)
            self.painter.setPen(self.color('accent_text' if name == 'C1' else 'text'))
            self.painter.drawText(rect, QtCore.Qt.AlignmentFlag.AlignCenter, name)
        self.screen(VERSES[0])
        self.cursor(((0, 180, 120), (0.4, 108, 34), (1.4, 174, 34)), (1.1,))

    def draw_lines(self, time):
        """
        Two lines at a time, and how much of the verse has been seen
        """
        is_second = time > 2.2
        self.rows(2, 1 if is_second else 0)
        self.box(QtCore.QRectF(10, 74, 210, 84), 'alternate', radius=0)
        self.screen(VERSES[0][2:] if is_second else VERSES[0][:2], ease(time, 2.2 if is_second else 0, 0.4))
        progress = 0.5 + 0.5 * ease(time, 2.2, 0.5)
        self.words(14, 100, 160, 'border', 8)
        self.words(14, 100, 160 * progress, 'accent', 5)
        self.painter.setPen(self.color('text'))
        self.painter.drawText(QtCore.QRectF(178, 92, 44, 24), QtCore.Qt.AlignmentFlag.AlignCenter,
                              f'{round(100 * progress)}%')
        self.key(225, 134, '\u2193', 2.1 < time < 2.5)

    def draw_output(self, time):
        """
        The projector is switched off, while the livestream goes on
        """
        on = 1 - ease(time, 1.4, 0.3) + ease(time, 3.6, 0.3)
        self.box(QtCore.QRectF(14, 30, 136, 82), '#0B1220', 'strong_border')
        for row, width in enumerate(VERSES[0]):
            self.words(82 - width / 2, 48 + row * 14, width, '#FFFFFF', 6)
        self.box(QtCore.QRectF(20, 36, 8, 8), '#DC2626', radius=4)
        self.screen(VERSES[0], is_on=on > 0.5)
        self.switch(190, 60, on)
        self.cursor(((0, 230, 130), (0.6, 212, 72)), (1.3, 3.5))

    def draw_translate(self, time):
        """
        A click adds the translation
        """
        is_on = time > 1.6
        self.rows(3, 0, area=QtCore.QRectF(14, 50, 200, 106))
        self.box(QtCore.QRectF(14, 14, 34, 26), 'accent' if is_on else 'button', 'border')
        self.painter.setPen(self.color('accent_text' if is_on else 'text'))
        self.painter.drawText(QtCore.QRectF(14, 14, 34, 26), QtCore.Qt.AlignmentFlag.AlignCenter, 'A\u2192\u05d0')
        self.screen(VERSES[0][:2], extra=(90, 72) if is_on else ())
        self.cursor(((0, 150, 130), (0.6, 32, 28)), (1.5,))

    def draw_books(self, time):
        """
        A song book is hidden, and its songs leave the list
        """
        is_hidden = time > 1.6
        for row, color in enumerate(('accent_hover', ORANGE)):
            rect = QtCore.QRectF(14, 24 + row * 60, 150, 44)
            self.painter.setOpacity(0.4 if row and is_hidden else 1)
            self.box(rect, 'base', 'border')
            self.box(QtCore.QRectF(24, rect.top() + 10, 18, 24), color, radius=3)
            self.words(52, rect.top() + 19, 54)
            self.painter.setOpacity(1)
        self.switch(116, 96, 1 - ease(time, 1.4, 0.3))
        area = QtCore.QRectF(230, 14, 176, 142)
        left = 1 - ease(time, 1.7, 0.6)
        self.box(area, 'base', 'border')
        y = area.top() + 12
        for color, width in (('accent_hover', 110), (ORANGE, 90), ('accent_hover', 80), (ORANGE, 120)):
            shown = left if color == ORANGE else 1
            self.painter.setOpacity(shown)
            self.box(QtCore.QRectF(240, y, 12, 12), color, radius=3)
            self.words(260, y + 4, width)
            self.painter.setOpacity(1)
            y += 32 * shown
        self.cursor(((0, 190, 150), (0.6, 136, 106)), (1.4,))

    def draw_import(self, time):
        """
        A page becomes the verses of a song
        """
        self.box(QtCore.QRectF(24, 14, 110, 142), '#FFFFFF', 'strong_border')
        for row in range(9):
            self.words(34, 28 + row * 13 + (row // 3) * 6, 60 + row * 17 % 30, '#6B7280')
        beam = (time % 2.4) / 1.8
        if time < 2.2 and beam <= 1:
            self.box(QtCore.QRectF(20, 16 + 134 * beam, 118, 4), 'accent')
        self.painter.setPen(QtGui.QPen(self.color('accent'), 4))
        self.painter.drawLine(QtCore.QPointF(156, 85), QtCore.QPointF(190, 85))
        self.painter.drawPolyline([QtCore.QPointF(180, 76), QtCore.QPointF(190, 85), QtCore.QPointF(180, 94)])
        for row, name in enumerate(('V1', 'C1', 'V2')):
            self.painter.setOpacity(ease(time, 1.8 + row * 0.4, 0.4))
            rect = QtCore.QRectF(212, 14 + row * 49, 194, 43)
            self.box(rect, 'base', 'border')
            self.box(QtCore.QRectF(218, rect.top() + 11, 30, 20), 'accent', radius=10)
            self.painter.setPen(self.color('accent_text'))
            self.painter.drawText(QtCore.QRectF(218, rect.top() + 11, 30, 20), QtCore.Qt.AlignmentFlag.AlignCenter,
                                  name)
            self.words(258, rect.top() + 11, 110)
            self.words(258, rect.top() + 25, 84)
            self.painter.setOpacity(1)

    def draw_phone(self, time):
        """
        One tap on the phone goes live
        """
        self.box(QtCore.QRectF(70, 8, 88, 154), '#111827', 'strong_border', 12)
        self.rows(5, 2 if time > 1.5 else -1, area=QtCore.QRectF(76, 20, 76, 128))
        self.screen(VERSES[1], ease(time, 1.6, 0.4))
        for wave in range(3):
            if 1.5 < time and int(time * 4) % 4 > wave:
                self.painter.setPen(QtGui.QPen(self.color('accent'), 3))
                self.painter.setBrush(QtCore.Qt.BrushStyle.NoBrush)
                radius = 10 + wave * 9
                self.painter.drawArc(QtCore.QRectF(178 - radius, 85 - radius, 2 * radius, 2 * radius), -40 * 16,
                                     80 * 16)
        self.cursor(((0, 190, 150), (0.5, 112, 84)), (1.4,))


# What draws the animation, and how many seconds it takes
SCENES = {
    'live': (TourScene.draw_live, 5.5), 'next': (TourScene.draw_next, 4.5), 'edit': (TourScene.draw_edit, 5.5),
    'order': (TourScene.draw_order, 4.0), 'lines': (TourScene.draw_lines, 4.6),
    'output': (TourScene.draw_output, 5.2), 'translate': (TourScene.draw_translate, 4.0),
    'books': (TourScene.draw_books, 4.4), 'import': (TourScene.draw_import, 5.0), 'phone': (TourScene.draw_phone, 4.2)
}
