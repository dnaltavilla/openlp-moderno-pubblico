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
Test the light which tells whether the audience sees what is live
"""
from unittest.mock import MagicMock, patch

import pytest
from PySide6 import QtCore

from openlp.core.ui import HideMode
from openlp.core.ui.slidecontroller import SlideController
from openlp.core.widgets.livedot import OFF_COLOR, ON_COLOR, LiveDot


@pytest.fixture()
def controller(settings):
    """A live controller with a dot, and with an item"""
    slide_controller = SlideController(None)
    slide_controller.is_live = True
    slide_controller._current_hide_mode = None
    slide_controller.is_show_lost = False
    slide_controller.service_item = MagicMock()
    slide_controller.live_dot = LiveDot()
    return slide_controller


def test_on(controller):
    """An item which is shown makes the dot green, and it stays so"""
    controller.update_live_dot()
    assert controller.live_dot.is_on is True
    assert controller.live_dot.grab().toImage().pixelColor(9, 9) == ON_COLOR
    assert not controller.live_dot.findChildren(QtCore.QTimer)


@pytest.mark.parametrize('hide_mode, word', [(HideMode.Blank, 'black'), (HideMode.Screen, 'desktop'),
                                             (HideMode.Theme, 'background')])
def test_hidden(controller, hide_mode, word):
    """Nothing is green while the audience sees something else"""
    controller.update_live_dot()
    controller._current_hide_mode = hide_mode
    controller.update_live_dot()
    assert controller.live_dot.is_on is False
    assert word in controller.live_dot.toolTip()
    assert controller.live_dot.grab().toImage().pixelColor(9, 9) not in (ON_COLOR, OFF_COLOR)


def test_nothing_live(controller):
    """Without an item there is nothing to show"""
    controller.service_item = None
    controller.update_live_dot()
    assert controller.live_dot.is_on is False


def test_show_closed(controller):
    """The show was closed in PowerPoint, and then it is started again"""
    _prepare(controller)
    controller.on_show_running(False)
    assert controller.live_dot.is_on is False
    controller.on_show_running(True)
    assert controller.live_dot.is_on is True


def test_preview(settings):
    """The preview has no dot"""
    slide_controller = SlideController(None)
    slide_controller.live_dot = None
    slide_controller.update_live_dot()


def _prepare(controller):
    """What belongs to the window of the controller"""
    controller._set_hide_mode_state = lambda mode: setattr(controller, '_current_hide_mode', mode)
    controller.on_stop_loop = controller.update_preview = controller.tell_plugin = MagicMock()


@pytest.mark.parametrize('screens, expected', [(1, HideMode.Screen), (2, HideMode.Blank)])
def test_interrupt(controller, screens, expected):
    """An interrupted presentation is not green, and choosing a slide does not bring it back"""
    # GIVEN: A presentation
    _prepare(controller)
    controller.service_item.is_command.return_value = True
    controller.service_item.is_media.return_value = False
    controller.set_hide_mode = MagicMock()
    with patch('openlp.core.ui.slidecontroller.ScreenList') as mocked_screens:
        mocked_screens.return_value.__len__.return_value = screens

        # WHEN: It is interrupted, and then a slide is chosen
        assert controller.set_interrupted(True) is True
        controller.on_slide_unblank()

        # THEN: The audience does not see the desktop when there is a projector
        assert (controller.is_interrupted, controller._current_hide_mode) == (True, expected)
        assert controller.live_dot.is_on is False
        controller.set_hide_mode.assert_not_called()
        controller.tell_plugin.assert_any_call(controller.service_item, 'interrupt')

        # AND: It can go on
        assert controller.set_interrupted(False) is True
        controller.set_hide_mode.assert_called_once_with(None)


def test_interrupt_nothing(controller):
    """Without an item there is nothing to interrupt"""
    controller.service_item = None
    assert controller.set_interrupted(True) is False and controller.set_interrupted(False) is False
