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
Shows in the list of the slides which ones belong to the same verse, and how much of it has been shown
"""
from PySide6 import QtCore, QtGui, QtWidgets

from openlp.core.ui.style import get_colors

# The part, the number of parts and the percentage of a slide
PROGRESS_ROLE = QtCore.Qt.ItemDataRole.UserRole + 20
# What the livestream shows of a slide, as text
STEP_ROLE = QtCore.Qt.ItemDataRole.UserRole + 21
BAR_HEIGHT = 3
BAR_WIDTH = 72
MARGIN = 6
# The line which holds the parts of a verse together, and how far their words are from it
RAIL_WIDTH = 3
INDENT = 14


def get_progress_text(part, parts):
    """
    Tell how much of the verse has been shown with this slide

    :param part: The number of the part, from 1
    :param parts: How many parts the verse has
    """
    return f'{part}/{parts}'


def goes_on(progress):
    """
    Does the same verse go on with the next slide?

    :param progress: The data of the slide, or None
    """
    return bool(progress) and progress[0] < progress[1]


def _with_alpha(color, alpha):
    """
    Get a softer color
    """
    color = QtGui.QColor(color)
    color.setAlpha(alpha)
    return color


def is_live(widget):
    """
    Is this list in the panel of what the audience sees?

    :param widget: The list, or None
    """
    while widget is not None and widget.objectName() != 'live_panel':
        widget = widget.parentWidget()
    return widget is not None


def draw_rail_joint(painter, palette, y):
    """
    Go on with the line of a verse between two cells

    :param painter: The painter of the list
    :param palette: The colors of the list
    :param y: Where the grid is
    """
    color = _with_alpha(palette.color(QtGui.QPalette.ColorRole.Highlight), 110)
    painter.fillRect(QtCore.QRect(MARGIN, y, RAIL_WIDTH, 1), color)


class ProgressDelegate(QtWidgets.QStyledItemDelegate):
    """
    Draws the slides. The parts of a verse are next to one line and have nothing between them, and below each of them is
    how much of the verse has been shown until then.
    """
    @staticmethod
    def _get_font(option):
        """
        The text next to the bar is a little smaller
        """
        font = QtGui.QFont(option.font)
        if font.pointSizeF() > 0:
            font.setPointSizeF(max(7.0, font.pointSizeF() * 0.85))
        return font

    def _get_height(self, option):
        """
        The room which the bar needs
        """
        return QtGui.QFontMetrics(self._get_font(option)).height() + MARGIN

    def sizeHint(self, option, index):
        """
        Leave some room for the bar and for the line
        """
        if not index.data(PROGRESS_ROLE):
            return super().sizeHint(option, index)
        narrow = QtWidgets.QStyleOptionViewItem(option)
        narrow.rect = option.rect.adjusted(INDENT, 0, 0, 0)
        size = super().sizeHint(narrow, index)
        return QtCore.QSize(size.width() + INDENT, size.height() + self._get_height(option))

    def paint(self, painter, option, index):
        """
        Draw the slide, then what tells its place in the verse
        """
        progress = index.data(PROGRESS_ROLE)
        if not progress:
            super().paint(painter, option, index)
            self._draw_step(painter, option, index)
            return
        # The whole verse has the same background
        plain = QtWidgets.QStyleOptionViewItem(option)
        plain.features &= ~QtWidgets.QStyleOptionViewItem.ViewItemFeature.Alternate
        full = QtWidgets.QStyleOptionViewItem(plain)
        self.initStyleOption(full, index)
        painter.fillRect(option.rect, option.palette.color(QtGui.QPalette.ColorRole.Base))
        style = full.widget.style() if full.widget else QtWidgets.QApplication.style()
        style.drawPrimitive(QtWidgets.QStyle.PrimitiveElement.PE_PanelItemViewItem, full, painter, full.widget)
        height = self._get_height(option)
        above = QtWidgets.QStyleOptionViewItem(plain)
        above.rect = option.rect.adjusted(INDENT, 0, 0, -height)
        super().paint(painter, above, index)
        is_selected = bool(option.state & QtWidgets.QStyle.StateFlag.State_Selected)
        role = QtGui.QPalette.ColorRole.HighlightedText if is_selected else QtGui.QPalette.ColorRole.Text
        color = option.palette.color(role)
        if is_selected and is_live(option.widget):
            # The style sheet has its own colors for what the audience sees
            color = QtGui.QColor(get_colors()['live_text'])
        accent = color if is_selected else option.palette.color(QtGui.QPalette.ColorRole.Highlight)
        painter.save()
        painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        painter.setPen(QtCore.Qt.PenStyle.NoPen)
        self._draw_rail(painter, option.rect, progress, _with_alpha(accent, 110))
        left = option.rect.left() + INDENT + 4
        middle = option.rect.bottom() - height / 2 - 1
        width = min(BAR_WIDTH, option.rect.width() // 3)
        bar = QtCore.QRectF(left, middle - BAR_HEIGHT / 2, width, BAR_HEIGHT)
        painter.setBrush(_with_alpha(color, 35))
        painter.drawRoundedRect(bar, BAR_HEIGHT / 2, BAR_HEIGHT / 2)
        bar.setWidth(max(BAR_HEIGHT, width * progress[2] / 100))
        painter.setBrush(_with_alpha(accent, 150))
        painter.drawRoundedRect(bar, BAR_HEIGHT / 2, BAR_HEIGHT / 2)
        painter.setFont(self._get_font(option))
        painter.setPen(_with_alpha(color, 170))
        area = QtCore.QRectF(left + width + 8, option.rect.bottom() - height, option.rect.width(), height - 2)
        painter.drawText(area, QtCore.Qt.AlignmentFlag.AlignLeft | QtCore.Qt.AlignmentFlag.AlignVCenter,
                         get_progress_text(*progress[:2]))
        painter.restore()
        self._draw_step(painter, option, index)

    def _draw_step(self, painter, option, index):
        """
        Tell in the corner which lines of the slide are in the livestream
        """
        text = index.data(STEP_ROLE)
        if not text:
            return
        font = self._get_font(option)
        metrics = QtGui.QFontMetrics(font)
        rect = QtCore.QRectF(0, 0, metrics.horizontalAdvance(text) + 12, metrics.height() + 2)
        rect.moveBottomRight(QtCore.QPointF(option.rect.right() - 4, option.rect.bottom() - 3))
        is_selected = bool(option.state & QtWidgets.QStyle.StateFlag.State_Selected)
        role = QtGui.QPalette.ColorRole.HighlightedText if is_selected else QtGui.QPalette.ColorRole.Text
        color = option.palette.color(role)
        if is_selected and is_live(option.widget):
            color = QtGui.QColor(get_colors()['live_text'])
        painter.save()
        painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        painter.setPen(_with_alpha(color, 120))
        painter.setBrush(_with_alpha(color, 25))
        painter.drawRoundedRect(rect, 5, 5)
        painter.setPen(color)
        painter.setFont(font)
        painter.drawText(rect, QtCore.Qt.AlignmentFlag.AlignCenter, text)
        painter.restore()

    @staticmethod
    def _draw_rail(painter, rect, progress, color):
        """
        Draw the piece of the line which belongs to this part. It has its ends at the first and at the last one.
        """
        top = rect.top() + (MARGIN if progress[0] == 1 else 0)
        bottom = rect.bottom() + (1 if goes_on(progress) else 1 - MARGIN)
        painter.fillRect(QtCore.QRectF(rect.left() + MARGIN, top, RAIL_WIDTH, bottom - top), color)


class VerseHeader(QtWidgets.QHeaderView):
    """
    The names of the verses next to the slides. The parts of a verse have the name of it only once.
    """
    def __init__(self, parent):
        """
        :param parent: The list of the slides
        """
        super().__init__(QtCore.Qt.Orientation.Vertical, parent)
        # As in the header which the list has by itself
        self.setSectionsClickable(True)
        self.setHighlightSections(True)

    def paintSection(self, painter, rect, section):
        """
        Take away the line below a part when the verse goes on
        """
        painter.save()
        super().paintSection(painter, rect, section)
        painter.restore()
        if goes_on(self.model().index(section, 0).data(PROGRESS_ROLE)):
            line = QtCore.QRect(rect.left(), rect.bottom(), rect.width() - 1, 1)
            painter.fillRect(line, self.palette().color(QtGui.QPalette.ColorRole.AlternateBase))
