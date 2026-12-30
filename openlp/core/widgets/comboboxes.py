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
The :mod:`~openlp.core.widgets.comboboxes` module contains customized versions of the QComboBox widget
"""
from typing import Callable

from PySide6 import QtCore, QtWidgets

from openlp.core.common.i18n import translate
from openlp.core.lib.fonts import SIMILAR


class LazyComboBox(QtWidgets.QComboBox):
    """
    Custom QComboBox that can lazily load items when user clicks the combo box.
    """

    def __init__(self, parent, loader: Callable[[], bool]):
        """
        Initialize

        :param parent: The parent of this widget.
        :param loader: The function called when the user clicks the combo box. This
            function should return True if load was successful, or False if not.
        """

        super().__init__(parent)

        self.loader = loader
        self.loaded = False

    def showPopup(self):
        """Called right before the popup is shown"""

        if not self.loaded:
            self.loaded = self.loader()

        super().showPopup()


def create_combo_box(parent: QtWidgets.QWidget, name: str, editable: bool = True):
    """
    Utility method to generate a standard combo box for this dialog.

    :param parent: The parent widget for this combo box.
    :param name: The object name
    """
    combo_box = QtWidgets.QComboBox(parent)
    combo_box.setSizeAdjustPolicy(QtWidgets.QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
    combo_box.setSizePolicy(QtWidgets.QSizePolicy.Policy.Expanding, QtWidgets.QSizePolicy.Policy.Fixed)
    combo_box.setEditable(editable)
    combo_box.setInsertPolicy(QtWidgets.QComboBox.InsertPolicy.NoInsert)
    combo_box.setObjectName(name)
    return combo_box


class FontComboBox(QtWidgets.QFontComboBox):
    """
    All the fonts of this computer, and the well known ones for which OpenLP has one which looks alike
    """
    def __init__(self, parent=None):
        """
        Constructor
        """
        super().__init__(parent)
        self._add_similar_fonts()

    def _add_similar_fonts(self):
        """
        Add the names which Qt does not know, in their alphabetical place
        """
        with QtCore.QSignalBlocker(self):
            index = self.currentIndex()
            for name in SIMILAR:
                if self.findText(name, QtCore.Qt.MatchFlag.MatchFixedString) >= 0:
                    continue
                place = next((row for row in range(self.count()) if self.itemText(row).lower() > name.lower()),
                             self.count())
                self.insertItem(place, name)
                self.setItemData(place, translate('OpenLP.FontComboBox', '{name} is not installed. {similar} is used, '
                                                  'which looks alike.').format(name=name, similar=SIMILAR[name]),
                                 QtCore.Qt.ItemDataRole.ToolTipRole)
                index += place <= index
            self.setCurrentIndex(index)

    def setCurrentFont(self, font):
        """
        Show a font. Qt fills the list again whenever this is called.

        :param QtGui.QFont font: The font
        """
        old_family = self.currentFont().family()
        with QtCore.QSignalBlocker(self):
            super().setCurrentFont(font)
            self._add_similar_fonts()
            index = self.findText(font.family(), QtCore.Qt.MatchFlag.MatchFixedString)
            if index >= 0:
                self.setCurrentIndex(index)
        if self.currentFont().family() != old_family:
            self.currentFontChanged.emit(self.currentFont())
