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
The :mod:`~openlp.core.widgets.fitting` module has controls for a panel which the user can make very narrow. They use
more lines instead of being cut off.
"""
from PySide6 import QtCore, QtGui, QtWidgets


class FittingButton(QtWidgets.QPushButton):
    """
    A button which can be narrower than its text. Then the end of it is left out, and all of it is in the tool tip.
    """
    def __init__(self, *args):
        """
        It has the same parameters as every button
        """
        super().__init__(*args)
        self.setSizePolicy(QtWidgets.QSizePolicy.Policy.Preferred, QtWidgets.QSizePolicy.Policy.Fixed)

    def minimumSizeHint(self):
        """
        There is always room for the icon
        """
        return QtCore.QSize(self.iconSize().width() + 24, super().minimumSizeHint().height())

    def _get_room(self):
        """
        Get how wide the text can be
        """
        return self.width() - (self.sizeHint().width() - self._get_text_width(self.text()))

    def _get_text_width(self, text):
        """
        Get how wide a text is, with its mnemonic
        """
        return self.fontMetrics().size(QtCore.Qt.TextFlag.TextShowMnemonic, text).width()

    def resizeEvent(self, event):
        """
        Only a text which does not fit is told in another way
        """
        super().resizeEvent(event)
        is_cut = self._get_text_width(self.text()) > self._get_room()
        self.setToolTip(self.text().replace('&', '') if is_cut else '')

    def paintEvent(self, event):
        """
        Leave out the end of the text
        """
        option = QtWidgets.QStyleOptionButton()
        self.initStyleOption(option)
        if self._get_text_width(self.text()) > self._get_room():
            option.text = self.fontMetrics().elidedText(self.text(), QtCore.Qt.TextElideMode.ElideRight,
                                                        max(0, self._get_room()),
                                                        QtCore.Qt.TextFlag.TextShowMnemonic)
        QtWidgets.QStylePainter(self).drawControl(QtWidgets.QStyle.ControlElement.CE_PushButton, option)


class WrappingCheckBox(QtWidgets.QCheckBox):
    """
    A check box whose text can have more than one line
    """
    def __init__(self, text, parent=None):
        """
        :param text: The text
        :param parent: The parent widget
        """
        super().__init__(text, parent)
        policy = QtWidgets.QSizePolicy(QtWidgets.QSizePolicy.Policy.Preferred, QtWidgets.QSizePolicy.Policy.Minimum)
        policy.setHeightForWidth(True)
        self.setSizePolicy(policy)

    def _get_flags(self):
        """
        Get how the text is drawn
        """
        return (QtCore.Qt.TextFlag.TextWordWrap | QtCore.Qt.TextFlag.TextShowMnemonic |
                QtCore.Qt.AlignmentFlag.AlignTop | QtCore.Qt.AlignmentFlag.AlignLeading)

    def _get_text_left(self):
        """
        Get how much room the box needs
        """
        return super().sizeHint().width() - self.fontMetrics().size(QtCore.Qt.TextFlag.TextShowMnemonic,
                                                                    self.text()).width()

    def _get_text_height(self, width):
        """
        Get how high the text is
        """
        room = QtCore.QRect(0, 0, max(20, width - self._get_text_left()), 10000)
        return self.fontMetrics().boundingRect(room, int(self._get_flags()), self.text()).height()

    def hasHeightForWidth(self):
        """
        It is higher when it is narrow
        """
        return True

    def heightForWidth(self, width):
        """
        Get how high it has to be
        """
        line = super().sizeHint().height()
        return max(line, self._get_text_height(width) + line - self.fontMetrics().height())

    def minimumSizeHint(self):
        """
        The text decides nothing
        """
        return QtCore.QSize(self._get_text_left() + 60, super().sizeHint().height())

    def hitButton(self, position):
        """
        All the lines can be clicked
        """
        return self.rect().contains(position)

    def paintEvent(self, event):
        """
        Draw the box next to the first line
        """
        option = QtWidgets.QStyleOptionButton()
        self.initStyleOption(option)
        text = option.text
        line = super().sizeHint().height()
        painter = QtWidgets.QStylePainter(self)
        option.text = ''
        option.rect = QtCore.QRect(0, 0, self.width(), line)
        painter.drawControl(QtWidgets.QStyle.ControlElement.CE_CheckBox, option)
        left = self._get_text_left()
        rect = self.rect().adjusted(left, (line - self.fontMetrics().height()) // 2, 0, 0)
        rect = QtWidgets.QStyle.visualRect(self.layoutDirection(), self.rect(), rect)
        painter.drawItemText(rect, int(self._get_flags()), self.palette(), self.isEnabled(), text,
                             QtGui.QPalette.ColorRole.WindowText)


class FittingLayout(QtWidgets.QLayout):
    """
    Puts the widgets in one row. The ones for which there is no room are in the next row, and every row is filled.
    """
    def __init__(self, parent=None):
        """
        :param parent: The parent widget, or None
        """
        super().__init__(parent)
        self._items = []
        self.setContentsMargins(0, 0, 0, 0)
        self.setSpacing(6)

    def addItem(self, item):
        """
        Needed by Qt
        """
        self._items.append(item)

    def count(self):
        """
        Needed by Qt
        """
        return len(self._items)

    def itemAt(self, index):
        """
        Needed by Qt
        """
        return self._items[index] if 0 <= index < len(self._items) else None

    def takeAt(self, index):
        """
        Needed by Qt
        """
        return self._items.pop(index) if 0 <= index < len(self._items) else None

    def expandingDirections(self):
        """
        It never takes more height than it needs
        """
        return QtCore.Qt.Orientation.Horizontal

    def hasHeightForWidth(self):
        """
        It is higher when it is narrow
        """
        return True

    def heightForWidth(self, width):
        """
        Get how high the rows are together
        """
        return self._arrange(QtCore.QRect(0, 0, width, 0), False)

    def sizeHint(self):
        """
        One row is the best
        """
        items = [item for item in self._items if not item.isEmpty()]
        width = sum(item.sizeHint().width() for item in items) + self.spacing() * max(0, len(items) - 1)
        return QtCore.QSize(width, max((item.sizeHint().height() for item in items), default=0))

    def minimumSize(self):
        """
        The narrowest it can be
        """
        sizes = [item.minimumSize() for item in self._items if not item.isEmpty()]
        return QtCore.QSize(max((size.width() for size in sizes), default=0),
                            max((size.height() for size in sizes), default=0))

    def setGeometry(self, rect):
        """
        Put the widgets where they belong
        """
        super().setGeometry(rect)
        self._arrange(rect, True)

    def _arrange(self, rect, is_real):
        """
        Make the rows

        :param rect: The room
        :param is_real: Move the widgets, instead of only measuring
        :return: The height of all the rows
        """
        rows = []
        for item in self._items:
            if item.isEmpty():
                continue
            width = item.sizeHint().width()
            if rows and sum(other.sizeHint().width() + self.spacing() for other in rows[-1]) + width <= rect.width():
                rows[-1].append(item)
            else:
                rows.append([item])
        y = rect.y()
        for row in rows:
            height = max(item.sizeHint().height() for item in row)
            spare = rect.width() - sum(item.sizeHint().width() for item in row) - self.spacing() * (len(row) - 1)
            x = rect.x()
            for index, item in enumerate(row):
                # What is left after the division belongs to the last one
                width = item.sizeHint().width() + spare // len(row) if index < len(row) - 1 else \
                    rect.x() + rect.width() - x
                if is_real:
                    place = QtCore.QRect(x, y, width, height)
                    widget = self.parentWidget()
                    direction = widget.layoutDirection() if widget else QtCore.Qt.LayoutDirection.LeftToRight
                    item.setGeometry(QtWidgets.QStyle.visualRect(direction, rect, place))
                x += width + self.spacing()
            y += height + self.spacing()
        return max(0, y - self.spacing() - rect.y())
