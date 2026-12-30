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
Test the panels of the main window
"""
from unittest.mock import MagicMock

import pytest
from PySide6 import QtCore, QtWidgets

from openlp.core.common.settings import Settings
from openlp.core.widgets.docks import MINIMUM_WIDTH, OpenLPDockWidget


@pytest.fixture()
def dock(settings: Settings):
    window = QtWidgets.QMainWindow()
    panel = OpenLPDockWidget(window, 'test_dock')
    panel.setWindowTitle('A title which is much longer than the panel is wide, so that it has to be cut off')
    panel.setWidget(QtWidgets.QWidget())
    window.addDockWidget(QtCore.Qt.DockWidgetArea.LeftDockWidgetArea, panel)
    yield panel
    window.close()


def test_title_is_not_too_wide(dock: OpenLPDockWidget):
    """Test that a long title does not keep the panel from getting narrow"""
    assert dock.minimumWidth() == MINIMUM_WIDTH
    assert dock.titleBarWidget().minimumSizeHint().width() < MINIMUM_WIDTH
    assert dock.titleBarWidget().title_label.text() == dock.windowTitle()


def test_buttons(dock: OpenLPDockWidget):
    """Test that the panel can be detached, put back and closed"""
    title = dock.titleBarWidget()
    closed = MagicMock()
    dock.closed.connect(closed)
    title.float_button.click()
    assert dock.isFloating()
    detached_text = title.float_button.toolTip()
    title.float_button.click()
    assert not dock.isFloating()
    assert title.float_button.toolTip() != detached_text
    closed.assert_not_called()
    title.close_button.click()
    closed.assert_called_once()
    assert dock.isHidden()


def test_locked(dock: OpenLPDockWidget):
    """Test that there are no buttons when the panels are locked"""
    title = dock.titleBarWidget()
    dock.setFeatures(QtWidgets.QDockWidget.DockWidgetFeature.NoDockWidgetFeatures)
    assert title.float_button.isHidden() and title.close_button.isHidden()
    dock.setFeatures(QtWidgets.QDockWidget.DockWidgetFeature.DockWidgetClosable)
    assert title.float_button.isHidden() and not title.close_button.isHidden()
