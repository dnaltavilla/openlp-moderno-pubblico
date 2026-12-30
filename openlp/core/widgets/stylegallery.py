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
The :mod:`~openlp.core.widgets.stylegallery` module shows the styles of the livestream, and the choices of an option, as
pictures.
"""
import functools
import json

from PySide6 import QtCore, QtGui, QtWidgets

from openlp.core.lib.textoutput import draw, get_step_rows, get_style

CARD_SIZE = QtCore.QSize(160, 90)
CHOICE_SIZE = QtCore.QSize(104, 58)
# In a small picture the text would be too small to see how it looks
CARD_ZOOM, CHOICE_ZOOM = 1.6, 1.9
# The lights of the example: where they are, how large and how strong, as parts of the picture
LAMPS = ((.12, .2, .035, .3), (.21, .12, .025, .22), (.31, .24, .03, .26), (.44, .1, .02, .2), (.57, .17, .034, .24),
         (.68, .09, .022, .22), (.79, .22, .036, .3), (.9, .13, .026, .24), (.04, .4, .02, .16), (.96, .42, .022, .16))


def paint_scene(painter, rect):
    """
    Paint something neutral where the picture of the camera will be: a hall out of focus, with soft lights. It is
    neither bright nor dark, so that it is easy to see how every kind of letters looks.

    :param QtGui.QPainter painter: Where
    :param QtCore.QRectF rect: The size of the picture
    """
    painter.save()
    painter.setClipRect(rect)
    painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
    painter.setPen(QtCore.Qt.PenStyle.NoPen)
    wall = QtGui.QLinearGradient(rect.topLeft(), rect.bottomLeft())
    for place, color in ((0, '#59626e'), (.62, '#8b8f96'), (.64, '#6f6c6b'), (1, '#4a4747')):
        wall.setColorAt(place, QtGui.QColor(color))
    painter.fillRect(rect, wall)

    def glow(x, y, size, color, strength, edge=1.0):
        """A light which is out of focus. The numbers are parts of the width and of the height."""
        center = QtCore.QPointF(rect.left() + rect.width() * x, rect.top() + rect.height() * y)
        radius = rect.width() * size
        light = QtGui.QRadialGradient(center, radius)
        color = QtGui.QColor(color)
        for place, part in ((0, 1), (1 - edge, 1), (1, 0)):
            color.setAlphaF(strength * part)
            light.setColorAt(place, color)
        painter.setBrush(light)
        painter.drawEllipse(center, radius, radius)

    # The light on the wall, then the lamps, some of them nearer than others
    glow(.5, .42, .55, '#d9d2c5', .5)
    glow(.08, .3, .3, '#7f93ad', .35)
    glow(.92, .3, .3, '#7f93ad', .35)
    for x, y, size, strength in LAMPS:
        glow(x, y, size, '#ffe9c7', strength, .25)
    painter.restore()


@functools.lru_cache(maxsize=400)
def _make_picture(style_text, lines, translation, width, height, ratio, zoom):
    """
    Make the picture of a style, see make_picture
    """
    style = get_style(json.loads(style_text))
    # The whole picture gets larger, but not its margins
    for name in ('size', 'outline', 'shadow', 'band_padding', 'band_radius'):
        style[name] = round(style[name] * zoom)
    size = QtCore.QSize(round(width * ratio), round(height * ratio))
    image = QtGui.QImage(size, QtGui.QImage.Format.Format_RGB32)
    painter = QtGui.QPainter(image)
    paint_scene(painter, QtCore.QRectF(image.rect()))
    painter.drawImage(0, 0, draw(get_step_rows(list(lines), list(translation), style), [], style, size))
    painter.end()
    pixmap = QtGui.QPixmap.fromImage(image)
    pixmap.setDevicePixelRatio(ratio)
    return pixmap


def make_picture(style, lines, translation, size, ratio=1.0, zoom=1.0):
    """
    Make a small picture which shows how a style looks over a camera

    :param style: The style
    :param lines: The lines of the text
    :param translation: Their translation
    :param QtCore.QSize size: The size of the picture
    :param ratio: How many real pixels a pixel has
    :param zoom: How much larger the text is
    """
    return _make_picture(json.dumps(style, sort_keys=True), tuple(lines), tuple(translation), size.width(),
                         size.height(), ratio, zoom)


class PictureButton(QtWidgets.QToolButton):
    """
    A picture with its name below
    """
    def __init__(self, text, size, parent=None):
        """
        Constructor

        :param text: The name
        :param QtCore.QSize size: The size of the picture
        """
        super().__init__(parent)
        self.setCheckable(True)
        self.setToolButtonStyle(QtCore.Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
        self.setIconSize(size)
        self.setAutoRaise(True)
        self.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)
        self.setAccessibleName(text)
        self.setToolTip(text)
        self.name = text
        width = size.width() + 16
        self.setFixedSize(width, size.height() + self.fontMetrics().height() + 20)
        self.setText(self.fontMetrics().elidedText(text.replace('&', '&&'), QtCore.Qt.TextElideMode.ElideRight,
                                                   width - 10))
        self.setStyleSheet(
            'QToolButton { border: 3px solid transparent; border-radius: 8px; padding: 2px; }'
            'QToolButton:hover { border-color: palette(mid); } QToolButton:focus { border-color: palette(dark); }'
            'QToolButton:checked { border-color: palette(highlight); font-weight: bold; }')


class PictureChoice(QtWidgets.QWidget):
    """
    The choices of an option as pictures. It is used like a combo box.
    """
    currentIndexChanged = QtCore.Signal(int)

    def __init__(self, parent=None):
        """
        Constructor
        """
        super().__init__(parent)
        layout = QtWidgets.QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)
        layout.addStretch()
        self.group = QtWidgets.QButtonGroup(self)
        self.group.idToggled.connect(lambda index, is_checked: is_checked and self.currentIndexChanged.emit(index))
        self.values = []

    def addItem(self, text, value):
        """
        Add a choice
        """
        button = PictureButton(text, CHOICE_SIZE, self)
        self.layout().insertWidget(len(self.values), button)
        self.group.addButton(button, len(self.values))
        self.values.append(value)
        if len(self.values) == 1:
            button.setChecked(True)

    def findData(self, value):
        """
        Get the number of a value, or -1
        """
        return self.values.index(value) if value in self.values else -1

    def currentData(self):
        """
        Get the value which is chosen
        """
        return self.values[self.group.checkedId()]

    def setCurrentIndex(self, index):
        """
        Choose a value
        """
        self.group.button(index).setChecked(True)

    def show_pictures(self, make):
        """
        Draw the pictures again

        :param make: Gets a value and gives its picture
        """
        for index, value in enumerate(self.values):
            self.group.button(index).setIcon(QtGui.QIcon(make(value)))


class StyleGallery(QtWidgets.QWidget):
    """
    All the styles as pictures: the ones of OpenLP, and the ones which the user has saved
    """
    style_chosen = QtCore.Signal(str)

    def __init__(self, titles, sample, parent=None):
        """
        Constructor

        :param titles: The titles of the two groups, and what is in the second one as long as it is empty
        :param sample: The lines of the example, and their translation
        """
        super().__init__(parent)
        self.sample = sample
        self.styles = {}
        self.buttons = {}
        # The names in every grid
        self.groups = [[], []]
        self.has_pictures = False
        self.current = ''
        self.layout = QtWidgets.QVBoxLayout(self)
        # As many beside each other as there is room for
        self.columns = 4
        self.grids = []
        for title in titles[:2]:
            label = QtWidgets.QLabel(f'<b>{title}</b>', self)
            self.layout.addWidget(label)
            grid = QtWidgets.QGridLayout()
            grid.setSpacing(4)
            grid.setAlignment(QtCore.Qt.AlignmentFlag.AlignLeft)
            self.layout.addLayout(grid)
            self.grids.append(grid)
        self.empty_label = QtWidgets.QLabel(titles[2], self)
        self.empty_label.setWordWrap(True)
        self.layout.addWidget(self.empty_label)
        self.layout.addStretch()

    def set_styles(self, *groups):
        """
        Show other styles

        :param groups: Two dictionaries with the styles by their name
        """
        for button in self.buttons.values():
            button.hide()
            button.deleteLater()
        self.buttons.clear()
        self.styles.clear()
        for grid, styles in zip(self.grids, groups):
            for name, style in styles.items():
                button = PictureButton(name, CARD_SIZE, self)
                button.clicked.connect(functools.partial(self.on_clicked, name))
                self.buttons[name] = button
                self.styles[name] = get_style(style)
        self.groups = [list(styles) for styles in groups]
        self.arrange()
        self.empty_label.setVisible(not groups[1])
        self.has_pictures = False
        if self.isVisible():
            self.show_pictures()
        self.set_current(self.current)

    def set_font(self, font, font_style):
        """
        Show the styles of OpenLP with the font which the user has chosen. The ones of the user have their own.

        :param font: The name of the font
        :param font_style: One of its styles, or an empty text
        """
        names = [name for name in self.groups[0]
                 if (self.styles[name]['font'], self.styles[name]['font_style']) != (font, font_style)]
        for name in names:
            self.styles[name] = {**self.styles[name], 'font': font, 'font_style': font_style}
        if names and self.isVisible():
            self.show_pictures()
        elif names:
            self.has_pictures = False

    def arrange(self):
        """
        Put every picture in its place
        """
        for grid, names in zip(self.grids, self.groups):
            for index, name in enumerate(names):
                grid.addWidget(self.buttons[name], index // self.columns, index % self.columns)

    def minimumSizeHint(self):
        """
        In a small window there are fewer beside each other
        """
        return QtCore.QSize(2 * (CARD_SIZE.width() + 24), super().minimumSizeHint().height())

    def resizeEvent(self, event):
        """
        Use the whole width
        """
        super().resizeEvent(event)
        margins = self.layout.contentsMargins()
        columns = max(2, (self.width() - margins.left() - margins.right() + 4) // (CARD_SIZE.width() + 20))
        if columns != self.columns:
            self.columns = columns
            self.arrange()

    def show_pictures(self):
        """
        Draw the pictures. This only happens when somebody looks at them.
        """
        self.has_pictures = True
        for name, button in self.buttons.items():
            button.setIcon(QtGui.QIcon(make_picture(self.styles[name], *self.sample, CARD_SIZE,
                                                    self.devicePixelRatioF(), CARD_ZOOM)))

    def showEvent(self, event):
        """
        Now the pictures are needed
        """
        super().showEvent(event)
        if not self.has_pictures:
            self.show_pictures()

    def on_clicked(self, name):
        """
        The user wants this style
        """
        self.set_current(name)
        self.style_chosen.emit(name)

    def set_current(self, name):
        """
        Mark the style which is used

        :param name: Its name, or an empty text if it is none of them
        """
        self.current = name if name in self.buttons else ''
        for other, button in self.buttons.items():
            button.setChecked(other == self.current)
