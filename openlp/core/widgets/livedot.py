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
"""
The light which tells whether the audience sees what is live
"""
from PySide6 import QtCore, QtGui, QtWidgets

ON_COLOR = QtGui.QColor('#16C253')
OFF_COLOR = QtGui.QColor('#8A93A0')


class LiveDot(QtWidgets.QWidget):
    """
    A dot which is green while something is presented. Otherwise it is off: only an empty ring, so the colour is not the
    only difference.
    """
    def __init__(self, parent=None):
        """
        Create the dot. It is off.
        """
        super().__init__(parent)
        self.setObjectName('live_dot')
        self.setFixedSize(18, 18)
        self.is_on = False

    def set_state(self, is_on, text):
        """
        Show whether something is presented

        :param is_on: Does the audience see it?
        :param text: What the user is told about it
        """
        self.setToolTip(text)
        self.setAccessibleName(text)
        if is_on != self.is_on:
            self.is_on = is_on
            self.update()

    def paintEvent(self, event):
        """
        Draw the dot
        """
        painter = QtGui.QPainter(self)
        painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        area = QtCore.QRectF(self.rect()).adjusted(3, 3, -3, -3)
        if self.is_on:
            painter.setPen(QtCore.Qt.PenStyle.NoPen)
            painter.setBrush(ON_COLOR)
        else:
            painter.setPen(QtGui.QPen(OFF_COLOR, 2))
        painter.drawEllipse(area)
        painter.end()
