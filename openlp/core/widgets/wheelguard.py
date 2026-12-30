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
The :mod:`~openlp.core.widgets.wheelguard` module lets the wheel of the mouse only move the page. Without it, whoever
moves a long page changes a value by accident when the mouse passes over it.
"""
from PySide6 import QtCore, QtWidgets

GUARDED = (QtWidgets.QComboBox, QtWidgets.QAbstractSpinBox, QtWidgets.QAbstractSlider, QtWidgets.QTabBar)


class WheelGuard(QtCore.QObject):
    """
    Gives the wheel to what is around a widget. The list of a combo box is another window, so it still moves.
    """
    def protect(self, parent):
        """
        Protect every widget which has a value

        :param QtWidgets.QWidget parent: What contains them
        """
        for widget in parent.findChildren(QtWidgets.QWidget):
            if isinstance(widget, GUARDED) and not isinstance(widget, QtWidgets.QScrollBar):
                widget.installEventFilter(self)
                if widget.focusPolicy() == QtCore.Qt.FocusPolicy.WheelFocus:
                    widget.setFocusPolicy(QtCore.Qt.FocusPolicy.StrongFocus)

    def eventFilter(self, watched, event):
        """
        Leave the wheel to the page
        """
        if event.type() == QtCore.QEvent.Type.Wheel:
            # Qt gives an ignored event to the parent
            event.ignore()
            return True
        return False
