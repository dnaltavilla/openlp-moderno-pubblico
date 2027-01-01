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
Package to test the openlp.core.widgets.toasts package.
"""
import pytest
from PySide6 import QtCore, QtWidgets

from openlp.core.widgets.toasts import MARGIN, SHOW_TIME, Toasts


@pytest.fixture()
def toasts(settings):
    """The messages of a window"""
    window = QtWidgets.QMainWindow()
    window.resize(900, 600)
    window.show()
    yield Toasts(window)
    window.close()


def test_toast_goes_away(toasts):
    """A message is in the lower right corner, and goes away by itself"""
    toasts.show('The sharing has ended.')
    toast = toasts.toasts['The sharing has ended.']
    assert toast.isVisible() and toast.timer.isActive() and toast.timer.interval() == SHOW_TIME
    assert toast.geometry().right() == 900 - MARGIN - 1
    toasts.window.resize(700, 500)
    QtWidgets.QApplication.processEvents()
    assert toast.geometry().right() == 700 - MARGIN - 1
    toast.timer.timeout.emit()
    assert not toasts.toasts and not toast.isVisible()


def test_toasts_are_not_repeated(toasts):
    """The same message is only there once, and other ones are above it"""
    toasts.show('One')
    toasts.show('One')
    toasts.show('Two')
    assert list(toasts.toasts) == ['One', 'Two']
    one, two = toasts.toasts.values()
    assert two.geometry().top() > one.geometry().bottom()
    two.close_button.click()
    assert list(toasts.toasts) == ['One']
    assert one.geometry().bottom() <= 600 - MARGIN


def test_toast_waits_for_the_reader(toasts):
    """While the mouse is over it, it stays. A name from another device is only text."""
    toasts.show('<b>Tablet</b>')
    toast = toasts.toasts['<b>Tablet</b>']
    assert toast.label.textFormat() == QtCore.Qt.TextFormat.PlainText
    QtWidgets.QApplication.sendEvent(toast, QtCore.QEvent(QtCore.QEvent.Type.Leave))
    assert toast.timer.isActive()
