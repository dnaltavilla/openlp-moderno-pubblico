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
Test the window of the translation for the guests
"""
from PySide6 import QtCore, QtGui, QtWidgets

from openlp.core.ui.guestform import GuestForm


def test_fit_height_on_a_small_screen(qapp):
    """The window is as high as what is in it, also when that is more than two thirds of the screen"""
    dialog = QtWidgets.QDialog()
    layout = QtWidgets.QVBoxLayout(dialog)
    # Higher than two thirds of every screen
    height = QtGui.QGuiApplication.primaryScreen().size().height()
    content = QtWidgets.QWidget()
    content.setFixedSize(300, height)
    layout.addWidget(content)
    dialog.resize(400, 100)
    GuestForm.fit_height(dialog)
    assert dialog.height() >= height
    assert dialog.width() == 400
    # And it gets lower again when something is hidden
    content.setFixedSize(300, 50)
    QtCore.QCoreApplication.processEvents()
    GuestForm.fit_height(dialog)
    assert dialog.height() < 150
