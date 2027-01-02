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
The :mod:`~openlp.core.widgets.optionspanel` module contains options which are only shown when they are needed
"""
from PySide6 import QtWidgets


class OptionsPanel(QtWidgets.QFrame):
    """
    Options which belong to a button. They are a part of the same panel, so they move and go away together with it. The
    first click on the button shows them, and the next one hides them.
    """
    def __init__(self, button, parent=None):
        """
        :param button: The button
        :param parent: The parent widget
        """
        super().__init__(parent)
        self.setObjectName('options_panel')
        self.layout_ = QtWidgets.QVBoxLayout(self)
        self.layout_.setContentsMargins(10, 8, 10, 10)
        self.layout_.setSpacing(6)
        self.hide()
        button.setCheckable(True)
        button.toggled.connect(self.setVisible)

    def add_row(self, text, widget):
        """
        Add an option

        :param text: What is above it, or None
        :param widget: The widget
        :return: The label with the text, or None
        """
        label = None
        if text:
            label = QtWidgets.QLabel(text, self)
            label.setBuddy(widget)
            self.layout_.addWidget(label)
        self.layout_.addWidget(widget)
        return label
