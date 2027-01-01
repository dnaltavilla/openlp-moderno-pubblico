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
Package to test the openlp.core.ui.slidecontroller package.
"""
from collections import namedtuple
import datetime
from time import perf_counter

from threading import Lock
from unittest.mock import MagicMock, patch, sentinel, call

from PySide6 import QtCore, QtGui, QtWidgets
import pytest
from pytest import mark

from openlp.core.state import State
from openlp.core.common import ThemeLevel
from openlp.core.common import SlideLimits
from openlp.core.common.enum import ServiceItemType
from openlp.core.common.registry import Registry
from openlp.core.common.settings import Settings
from openlp.core.common.utils import wait_for
from openlp.core.lib import ItemCapabilities, ServiceItemAction
from openlp.core.lib.serviceitem import ServiceItem
from openlp.core.ui import HideMode
from openlp.core.ui.slidecontroller import NON_TEXT_MENU, WIDE_MENU, NARROW_MENU, InfoLabel, LiveController, \
    PreviewController, SlideController


def test_initial_slide_controller(registry: Registry, settings: Settings):
    """
    Test the initial slide controller state .
    """
    # GIVEN: A new SlideController instance.
    slide_controller = SlideController(None)

    # WHEN: the default controller is built.
    # THEN: The controller should not be a live controller.
    assert slide_controller.is_live is False, 'The base slide controller should not be a live controller'


def test_is_slide_loaded(settings: Settings):
    """
    Test the slide is loaded method
    """
    # GIVEN: A new SlideController and ServiceItem instance with a transition of half a second.
    slide_controller = SlideController(None)
    service_item = ServiceItem(None)
    service_item.add_capability(ItemCapabilities.ProvidesOwnDisplay)
    service_item.theme = 'song_theme'
    mocked_theme_manager = MagicMock()
    mocked_theme_manager.global_theme = 'global_theme'
    Registry().register('theme_manager', mocked_theme_manager)
    settings.setValue('servicemanager/service theme', 'service_theme')
    settings.setValue('themes/theme level', ThemeLevel.Global)
    slide_controller.song_edit = False
    slide_controller.service_item = service_item
    slide_controller._current_hide_mode = None
    slide_controller.slide_changed_time = datetime.datetime.now()

    start = perf_counter()

    # WHEN: The is_slide_loaded method is repeatedly run
    wait_for(slide_controller.is_slide_loaded)

    stop = perf_counter()

    # THEN: The elapsed time should be approximately half a second
    elapsed_time = round(stop - start, 2)
    assert elapsed_time > 0.4 and elapsed_time < 0.6

    # GIVEN: The presentation screen is hidden
    slide_controller.is_live = True
    slide_controller._current_hide_mode = HideMode.Blank
    slide_controller.slide_changed_time = datetime.datetime.now()
    start = perf_counter()

    # WHEN: The is_slide_loaded method is repeatedly run
    wait_for(slide_controller.is_slide_loaded)

    stop = perf_counter()

    # THEN: The elapsed time should be one second
    assert round(stop - start, 2) == 1


def test_slide_selected(settings: Settings):
    """
    Test the slide selected method
    """
    # GIVEN: A new SlideController instance on slide 4 of 10, and is not a command
    slide_controller = SlideController(None)
    slide_controller.update_preview = MagicMock()
    slide_controller.slide_selected_lock = MagicMock()
    slide_controller.service_item = MagicMock()
    slide_controller.service_item.is_command.return_value = False
    slide_controller.preview_widget = MagicMock()
    slide_controller.preview_widget.slide_count.return_value = 10
    slide_controller.preview_widget.current_slide_number.return_value = 4
    mocked_display = MagicMock()
    slide_controller.displays = [mocked_display]

    # WHEN: The slide_selected method is run
    slide_controller.slide_selected(True)

    # THEN: The display is updated with the slide number
    mocked_display.go_to_slide.assert_called_once_with(4)


def test_text_service_item_blank(settings: Settings):
    """
    Test that loading a text-based service item into the slide controller sets the correct blank menu
    """
    # GIVEN: A new SlideController instance.
    slide_controller = SlideController(None)
    service_item = MagicMock()
    toolbar = MagicMock()
    toolbar.set_widget_visible = MagicMock()
    slide_controller.toolbar = toolbar
    slide_controller.service_item = service_item

    # WHEN: a text based service item is used
    slide_controller.service_item.is_text = MagicMock(return_value=True)
    slide_controller.set_hide_mode_menu(narrow=False)

    # THEN: the call to set the visible items on the toolbar should be correct
    toolbar.set_widget_visible.assert_any_call(NARROW_MENU, False)
    toolbar.set_widget_visible.assert_called_with(WIDE_MENU, True)


def test_non_text_service_item_blank(settings: Settings):
    """
    Test that loading a non-text service item into the slide controller sets the correct blank menu
    """
    # GIVEN: A new SlideController instance.
    slide_controller = SlideController(None)
    service_item = MagicMock()
    toolbar = MagicMock()
    toolbar.set_widget_visible = MagicMock()
    slide_controller.toolbar = toolbar
    slide_controller.service_item = service_item

    # WHEN a non text based service item is used
    slide_controller.service_item.is_text = MagicMock(return_value=False)
    slide_controller.set_hide_mode_menu(narrow=False)

    # THEN: then call set up the toolbar to blank the display screen.
    toolbar.set_widget_visible.assert_any_call(NARROW_MENU, False)
    toolbar.set_widget_visible.assert_called_with(NON_TEXT_MENU, True)


def test_text_service_item_blank_narrow(settings: Settings):
    """
    Test that loading a text-based service item into the slide controller sets the correct blank menu
    """
    # GIVEN: A new SlideController instance.
    slide_controller = SlideController(None)
    service_item = MagicMock()
    toolbar = MagicMock()
    toolbar.set_widget_visible = MagicMock()
    slide_controller.toolbar = toolbar
    slide_controller.service_item = service_item

    # WHEN: a text based service item is used
    slide_controller.service_item.is_text = MagicMock(return_value=True)
    slide_controller.set_hide_mode_menu(narrow=True)

    # THEN: the call to set the visible items on the toolbar should be correct
    toolbar.set_widget_visible.assert_any_call(NARROW_MENU, True)
    toolbar.set_widget_visible.assert_any_call(WIDE_MENU, False)


def test_on_controller_size_changed_wide(settings: Settings):
    """
    Test that on_controller_size_changed
    """
    # GIVEN: A new SlideController instance where the toolbar has a lot of spare space.
    slide_controller = SlideController(None)
    slide_controller.is_live = True
    slide_controller.ignore_toolbar_resize_events = False
    slide_controller.controller = MagicMock(width=MagicMock(return_value=100))
    slide_controller.toolbar = MagicMock(size=MagicMock(return_value=MagicMock(width=MagicMock(return_value=10))))
    slide_controller.hide_menu = MagicMock(isVisible=MagicMock(return_value=False))
    slide_controller.set_hide_mode_menu = MagicMock()

    # WHEN: The on_controller_size_changed function is called
    slide_controller.on_controller_size_changed()

    # THEN: set_hide_mode_menu should have received the correct call
    slide_controller.set_hide_mode_menu.assert_called_with(narrow=False)


def test_on_controller_size_changed_narrow(settings: Settings):
    """
    Test that on_controller_size_changed
    """
    # GIVEN: A new SlideController instance where the toolbar has a lot of spare space.
    slide_controller = SlideController(None)
    slide_controller.is_live = True
    slide_controller.ignore_toolbar_resize_events = False
    slide_controller.controller = MagicMock(width=MagicMock(return_value=100))
    slide_controller.toolbar = MagicMock(size=MagicMock(return_value=MagicMock(width=MagicMock(return_value=110))))
    slide_controller.hide_menu = MagicMock(isVisible=MagicMock(return_value=False))
    slide_controller.set_hide_mode_menu = MagicMock()

    # WHEN: The on_controller_size_changed function is called
    slide_controller.on_controller_size_changed()

    # THEN: set_hide_mode_menu should have received the correct call
    slide_controller.set_hide_mode_menu.assert_called_with(narrow=True)


def test_on_controller_size_changed_can_not_expand(settings: Settings):
    """
    Test that on_controller_size_changed
    """
    # GIVEN: A new SlideController instance where the toolbar has a lot of spare space.
    slide_controller = SlideController(None)
    slide_controller.is_live = True
    slide_controller.ignore_toolbar_resize_events = False
    slide_controller.controller = MagicMock(width=MagicMock(return_value=100))
    slide_controller.toolbar = MagicMock(size=MagicMock(return_value=MagicMock(width=MagicMock(return_value=95))))
    slide_controller.hide_menu = MagicMock(isVisible=MagicMock(return_value=True))
    slide_controller.set_hide_mode_menu = MagicMock()

    # WHEN: The on_controller_size_changed function is called
    slide_controller.on_controller_size_changed()

    # THEN: set_hide_mode_menu should have received the correct call
    slide_controller.set_hide_mode_menu.assert_not_called()


def test_receive_spin_delay(mock_settings: MagicMock):
    """
    Test that the spin box is updated accordingly after a call to receive_spin_delay()
    """
    # GIVEN: A new SlideController instance.
    mock_settings.value.return_value = 1
    mocked_delay_spin_box = MagicMock()
    slide_controller = SlideController(None)
    slide_controller.delay_spin_box = mocked_delay_spin_box

    # WHEN: The receive_spin_delay() method is called
    slide_controller.receive_spin_delay()

    # THEN: The settings value() and delay_spin_box.setValue() methods should have been called correctly
    msv = mock_settings.value
    msv.assert_called_with('core/loop delay')
    mocked_delay_spin_box.setValue.assert_called_with(1)


def test_toggle_display_blank(settings: Settings):
    """
    Check that the toggle_display('blank') method calls set_hide_mode with the correct HideMode
    """
    # GIVEN: A new SlideController instance.
    mocked_set_hide_mode = MagicMock()
    slide_controller = SlideController(None)
    slide_controller.set_hide_mode = mocked_set_hide_mode

    # WHEN: toggle_display() is called with an argument of "blank"
    slide_controller.toggle_display('blank')

    # THEN: set_hide_mode should have been called with an argument of HideMode.Blank
    mocked_set_hide_mode.assert_called_once_with(HideMode.Blank)


def test_toggle_display_hide(settings: Settings):
    """
    Check that the toggle_display('hide') method calls set_hide_mode with the correct HideMode
    """
    # GIVEN: A new SlideController instance.
    mocked_set_hide_mode = MagicMock()
    slide_controller = SlideController(None)
    slide_controller.set_hide_mode = mocked_set_hide_mode

    # WHEN: toggle_display() is called with an argument of "hide"
    slide_controller.toggle_display('hide')

    # THEN: set_hide_mode should have been called with an argument of HideMode.Blank
    mocked_set_hide_mode.assert_called_once_with(HideMode.Blank)


def test_toggle_display_theme(settings: Settings):
    """
    Check that the toggle_display('theme') method calls set_hide_mode with the correct HideMode
    """
    # GIVEN: A new SlideController instance.
    mocked_set_hide_mode = MagicMock()
    slide_controller = SlideController(None)
    slide_controller.set_hide_mode = mocked_set_hide_mode

    # WHEN: toggle_display() is called with an argument of "theme"
    slide_controller.toggle_display('theme')

    # THEN: set_hide_mode should have been called with an argument of HideMode.Theme
    mocked_set_hide_mode.assert_called_once_with(HideMode.Theme)


def test_toggle_display_desktop(settings: Settings):
    """
    Check that the toggle_display('desktop') method calls set_hide_mode with the correct HideMode
    """
    # GIVEN: A new SlideController instance.
    mocked_set_hide_mode = MagicMock()
    slide_controller = SlideController(None)
    slide_controller.set_hide_mode = mocked_set_hide_mode

    # WHEN: toggle_display() is called with an argument of "desktop"
    slide_controller.toggle_display('desktop')

    # THEN: set_hide_mode should have been called with an argument of HideMode.Screen
    mocked_set_hide_mode.assert_called_once_with(HideMode.Screen)


def test_toggle_display_show(settings: Settings):
    """
    Check that the toggle_display('show') method calls set_hide_mode with the correct HideMode
    """
    # GIVEN: A new SlideController instance.
    mocked_set_hide_mode = MagicMock()
    slide_controller = SlideController(None)
    slide_controller.set_hide_mode = mocked_set_hide_mode

    # WHEN: toggle_display() is called with an argument of "show"
    slide_controller.toggle_display('show')

    # THEN: set_hide_mode should have been called with an argument of None
    mocked_set_hide_mode.assert_called_once_with(None)


def test_on_toggle_blank(settings: Settings):
    """
    Check that the on_toggle_blank method calls set_hide_mode with the correct HideMode
    """
    # GIVEN: A new SlideController instance, and get_hide_mode returns none.
    mocked_set_hide_mode = MagicMock()
    slide_controller = SlideController(None)
    slide_controller.set_hide_mode = mocked_set_hide_mode
    slide_controller.get_hide_mode = MagicMock(return_value=None)
    slide_controller._current_hide_mode = None

    # WHEN: on_toggle_blank() is called
    slide_controller.on_toggle_blank()

    # THEN: set_hide_mode should have been called with an argument of HideMode.Blank
    mocked_set_hide_mode.assert_called_once_with(HideMode.Blank)


def test_on_toggle_blank_off(settings: Settings):
    """
    Check that the on_toggle_blank method calls set_hide_mode with the correct HideMode
    """
    # GIVEN: A new SlideController instance, and get_hide_mode returns blank.
    mocked_set_hide_mode = MagicMock()
    slide_controller = SlideController(None)
    slide_controller.set_hide_mode = mocked_set_hide_mode
    slide_controller.get_hide_mode = MagicMock(return_value=HideMode.Blank)
    slide_controller._current_hide_mode = HideMode.Blank

    # WHEN: on_toggle_blank() is called
    slide_controller.on_toggle_blank()

    # THEN: set_hide_mode should have been called with an argument of None
    mocked_set_hide_mode.assert_called_once_with(None)


def test_on_toggle_theme(settings: Settings):
    """
    Check that the on_toggle_theme method calls set_hide_mode with the correct HideMode
    """
    # GIVEN: A new SlideController instance, and get_hide_mode returns none.
    mocked_set_hide_mode = MagicMock()
    slide_controller = SlideController(None)
    slide_controller.set_hide_mode = mocked_set_hide_mode
    slide_controller.get_hide_mode = MagicMock(return_value=None)
    slide_controller._current_hide_mode = None

    # WHEN: on_toggle_theme() is called
    slide_controller.on_toggle_theme()

    # THEN: set_hide_mode should have been called with an argument of HideMode.Theme
    mocked_set_hide_mode.assert_called_once_with(HideMode.Theme)


def test_on_toggle_theme_off(settings: Settings):
    """
    Check that the on_toggle_theme method calls set_hide_mode with the correct HideMode
    """
    # GIVEN: A new SlideController instance, and get_hide_mode returns Theme.
    mocked_set_hide_mode = MagicMock()
    slide_controller = SlideController(None)
    slide_controller.set_hide_mode = mocked_set_hide_mode
    slide_controller.get_hide_mode = MagicMock(return_value=HideMode.Theme)
    slide_controller._current_hide_mode = HideMode.Theme

    # WHEN: on_toggle_theme() is called
    slide_controller.on_toggle_theme()

    # THEN: set_hide_mode should have been called with an argument of None
    mocked_set_hide_mode.assert_called_once_with(None)


def test_on_toggle_desktop(settings: Settings):
    """
    Check that the on_toggle_desktop method calls set_hide_mode with the correct HideMode
    """
    # GIVEN: A new SlideController instance, and get_hide_mode returns none.
    mocked_set_hide_mode = MagicMock()
    slide_controller = SlideController(None)
    slide_controller.set_hide_mode = mocked_set_hide_mode
    slide_controller.get_hide_mode = MagicMock(return_value=None)
    slide_controller._current_hide_mode = None

    # WHEN: on_toggle_desktop() is called
    slide_controller.on_toggle_desktop()

    # THEN: set_hide_mode should have been called with an argument of HideMode.Screen
    mocked_set_hide_mode.assert_called_once_with(HideMode.Screen)


def test_on_toggle_desktop_off(settings: Settings):
    """
    Check that the on_toggle_desktop method calls set_hide_mode with the correct HideMode
    """
    # GIVEN: A new SlideController instance, and get_hide_mode returns Screen.
    mocked_set_hide_mode = MagicMock()
    slide_controller = SlideController(None)
    slide_controller.set_hide_mode = mocked_set_hide_mode
    slide_controller.get_hide_mode = MagicMock(return_value=HideMode.Screen)
    slide_controller._current_hide_mode = HideMode.Screen

    # WHEN: on_toggle_desktop() is called
    slide_controller.on_toggle_desktop()

    # THEN: set_hide_mode should have been called with an argument of None
    mocked_set_hide_mode.assert_called_once_with(None)


def test_on_go_live_live_controller(registry: Registry):
    """
    Test that when the on_go_live() method is called the message is sent to the live controller and focus is
    set correctly.
    """
    # GIVEN: A new SlideController instance and plugin preview then pressing go live should respond
    mocked_display = MagicMock()
    mocked_live_controller = MagicMock()
    mocked_preview_widget = MagicMock()
    mocked_service_item = MagicMock()
    mocked_service_item.from_service = False
    mocked_preview_widget.current_slide_number.return_value = 1
    mocked_preview_widget.slide_count = MagicMock(return_value=2)
    mocked_live_controller.preview_widget = MagicMock()
    Registry().register('live_controller', mocked_live_controller)
    slide_controller = SlideController(None)
    slide_controller.service_item = mocked_service_item
    slide_controller.preview_widget = mocked_preview_widget
    slide_controller.displays = [mocked_display]

    # WHEN: on_go_live() is called
    slide_controller.on_go_live()

    # THEN: the live controller should have the service item and the focus set to live
    mocked_live_controller.add_service_manager_item.assert_called_once_with(mocked_service_item, 1)
    mocked_live_controller.preview_widget.setFocus.assert_called_once_with()


def test_on_go_live_service_manager(registry: Registry):
    """
    Test that when the on_go_live() method is called the message is sent to the live controller and focus is
    set correctly.
    """
    # GIVEN: A new SlideController instance and service manager preview then pressing go live should respond
    mocked_display = MagicMock()
    mocked_service_manager = MagicMock()
    mocked_live_controller = MagicMock()
    mocked_preview_widget = MagicMock()
    mocked_service_item = MagicMock()
    mocked_service_item.from_service = True
    mocked_service_item.unique_identifier = 42
    mocked_preview_widget.current_slide_number.return_value = 1
    mocked_preview_widget.slide_count = MagicMock(return_value=2)
    mocked_live_controller.preview_widget = MagicMock()
    Registry().register('live_controller', mocked_live_controller)
    Registry().register('service_manager', mocked_service_manager)
    slide_controller = SlideController(None)
    slide_controller.service_item = mocked_service_item
    slide_controller.preview_widget = mocked_preview_widget
    slide_controller.displays = [mocked_display]

    # WHEN: on_go_live() is called
    slide_controller.on_go_live()

    # THEN: the service manager should have the service item and the focus set to live
    mocked_service_manager.preview_live.assert_called_once_with(42, 1)
    mocked_live_controller.preview_widget.setFocus.assert_called_once_with()


def test_service_previous(settings: Settings):
    """
    Check that calling the service_previous() method adds the previous key to the queue and processes the queue
    """
    # GIVEN: A new SlideController instance.
    mocked_keypress_queue = MagicMock()
    mocked_process_queue = MagicMock()
    slide_controller = SlideController(None)
    slide_controller.keypress_queue = mocked_keypress_queue
    slide_controller._process_queue = mocked_process_queue

    # WHEN: The service_previous() method is called
    slide_controller.service_previous()

    # THEN: The keypress is added to the queue and the queue is processed
    mocked_keypress_queue.append.assert_called_once_with(ServiceItemAction.Previous)
    mocked_process_queue.assert_called_once_with()


def test_service_next(settings: Settings):
    """
    Check that calling the service_next() method adds the next key to the queue and processes the queue
    """
    # GIVEN: A new SlideController instance and mocked out methods
    mocked_keypress_queue = MagicMock()
    mocked_process_queue = MagicMock()
    slide_controller = SlideController(None)
    slide_controller.keypress_queue = mocked_keypress_queue
    slide_controller._process_queue = mocked_process_queue

    # WHEN: The service_next() method is called
    slide_controller.service_next()

    # THEN: The keypress is added to the queue and the queue is processed
    mocked_keypress_queue.append.assert_called_once_with(ServiceItemAction.Next)
    mocked_process_queue.assert_called_once_with()


def test_update_slide_limits(mock_settings: MagicMock):
    """
    Test that calling the update_slide_limits() method updates the slide limits
    """
    # GIVEN: A mocked out Settings object, a new SlideController and a mocked out main_window
    mock_settings.value.return_value = 10
    mocked_main_window = MagicMock()
    Registry().register('main_window', mocked_main_window)
    slide_controller = SlideController(None)

    # WHEN: update_slide_limits() is called
    slide_controller.update_slide_limits()

    # THEN: The value of slide_limits should be 10
    msv = mock_settings.value
    msv.assert_called_once_with('advanced/slide limits')
    assert 10 == slide_controller.slide_limits, 'Slide limits should have been updated to 10'


def test_enable_tool_bar_live(settings: Settings):
    """
    Check that when enable_tool_bar on a live slide controller is called, enable_live_tool_bar is called
    """
    # GIVEN: Mocked out enable methods and a real slide controller which is set to live
    mocked_enable_live_tool_bar = MagicMock()
    mocked_enable_preview_tool_bar = MagicMock()
    slide_controller = SlideController(None)
    slide_controller.is_live = True
    slide_controller.enable_live_tool_bar = mocked_enable_live_tool_bar
    slide_controller.enable_preview_tool_bar = mocked_enable_preview_tool_bar
    mocked_service_item = MagicMock()

    # WHEN: enable_tool_bar() is called
    slide_controller.enable_tool_bar(mocked_service_item)

    # THEN: The enable_live_tool_bar() method is called, not enable_preview_tool_bar()
    mocked_enable_live_tool_bar.assert_called_once_with(mocked_service_item)
    assert 0 == mocked_enable_preview_tool_bar.call_count, 'The preview method should not have been called'


def test_enable_tool_bar_preview(settings: Settings):
    """
    Check that when enable_tool_bar on a preview slide controller is called, enable_preview_tool_bar is called
    """
    # GIVEN: Mocked out enable methods and a real slide controller which is set to live
    mocked_enable_live_tool_bar = MagicMock()
    mocked_enable_preview_tool_bar = MagicMock()
    slide_controller = SlideController(None)
    slide_controller.is_live = False
    slide_controller.enable_live_tool_bar = mocked_enable_live_tool_bar
    slide_controller.enable_preview_tool_bar = mocked_enable_preview_tool_bar
    mocked_service_item = MagicMock()

    # WHEN: enable_tool_bar() is called
    slide_controller.enable_tool_bar(mocked_service_item)

    # THEN: The enable_preview_tool_bar() method is called, not enable_live_tool_bar()
    mocked_enable_preview_tool_bar.assert_called_once_with(mocked_service_item)
    assert 0 == mocked_enable_live_tool_bar.call_count, 'The live method should not have been called'


def test_refresh_service_item_text(settings: Settings):
    """
    Test that the refresh_service_item() method refreshes a text service item
    """
    # GIVEN: A mock service item and a fresh slide controller
    mocked_service_item = MagicMock()
    mocked_service_item.is_text.return_value = True
    mocked_service_item.is_image.return_value = False
    mocked_process_item = MagicMock()
    mocked_slide_selected = MagicMock()
    slide_controller = SlideController(None)
    slide_controller.service_item = mocked_service_item
    slide_controller._process_item = mocked_process_item
    slide_controller.slide_selected = mocked_slide_selected
    slide_controller.selected_row = 5

    # WHEN: The refresh_service_item method() is called
    slide_controller.refresh_service_item()

    # THEN: The item should be re-processed
    slide_controller._process_item.assert_called_once_with(mocked_service_item, 5, True)
    slide_controller.slide_selected.assert_called_once()


def test_add_service_item_with_song_edit(settings: Settings):
    """
    Test the add_service_item() method when song_edit is True
    """
    # GIVEN: A slide controller and a new item to add
    mocked_item = MagicMock()
    mocked_process_item = MagicMock()
    slide_controller = SlideController(None)
    slide_controller._process_item = mocked_process_item
    slide_controller.song_edit = True
    slide_controller.selected_row = 2

    # WHEN: The item is added to the service
    slide_controller.add_service_item(mocked_item)

    # THEN: The item is processed, the slide number is correct, and the song is not editable (or something)
    assert slide_controller.song_edit is False, 'song_edit should be False'
    mocked_process_item.assert_called_once_with(mocked_item, 2)


def test_add_service_item_without_song_edit(settings: Settings):
    """
    Test the add_service_item() method when song_edit is False
    """
    # GIVEN: A slide controller and a new item to add
    mocked_item = MagicMock()
    mocked_process_item = MagicMock()
    slide_controller = SlideController(None)
    slide_controller._process_item = mocked_process_item
    slide_controller.song_edit = False
    slide_controller.selected_row = 2

    # WHEN: The item is added to the service
    slide_controller.add_service_item(mocked_item)

    # THEN: The item is processed, the slide number is correct, and the song is not editable (or something)
    assert slide_controller.song_edit is False, 'song_edit should be False'
    mocked_process_item.assert_called_once_with(mocked_item, 0)


def test_replace_service_manager_item_different_items(settings: Settings):
    """
    Test that when the service items are not the same, nothing happens
    """
    # GIVEN: A slide controller and a new item to add
    mocked_item = MagicMock()
    mocked_preview_widget = MagicMock()
    mocked_process_item = MagicMock()
    slide_controller = SlideController(None)
    slide_controller.preview_widget = mocked_preview_widget
    slide_controller._process_item = mocked_process_item
    slide_controller.service_item = None

    # WHEN: The service item is replaced
    slide_controller.replace_service_manager_item(mocked_item)

    # THEN: The service item should not be processed
    assert 0 == mocked_process_item.call_count, 'The _process_item() method should not have been called'
    assert 0 == mocked_preview_widget.current_slide_number.call_count, \
        'The preview_widget current_slide_number.() method should not have been called'


def test_replace_service_manager_item_same_item(settings: Settings):
    """
    Test that when the service item is the same, the service item is reprocessed
    """
    # GIVEN: A slide controller and a new item to add
    mocked_item = MagicMock()
    mocked_preview_widget = MagicMock()
    mocked_preview_widget.current_slide_number.return_value = 7
    mocked_process_item = MagicMock()
    slide_controller = SlideController(None)
    slide_controller.preview_widget = mocked_preview_widget
    slide_controller._process_item = mocked_process_item
    slide_controller.service_item = mocked_item

    # WHEN: The service item is replaced
    slide_controller.replace_service_manager_item(mocked_item)

    # THEN: The service item should not be processed
    mocked_preview_widget.current_slide_number.assert_called_with()
    mocked_process_item.assert_called_once_with(mocked_item, 7)


def test_on_slide_selected_index_no_service_item(settings: Settings):
    """
    Test that when there is no service item, the on_slide_selected_index() method returns immediately
    """
    # GIVEN: A mocked service item and a slide controller without a service item
    mocked_item = MagicMock()
    slide_controller = SlideController(None)
    slide_controller.service_item = None

    # WHEN: The method is called
    slide_controller.on_slide_selected_index([10])

    # THEN: It should have exited early
    assert 0 == mocked_item.is_command.call_count, 'The service item should have not been called'


@patch.object(Registry, 'execute')
def test_on_slide_selected_index_service_item_command(mocked_execute: MagicMock, registry: Registry):
    """
    Test that when there is a command service item, the command is executed
    """
    # GIVEN: A mocked service item and a slide controller with a service item
    mocked_item = MagicMock()
    mocked_item.is_command.return_value = True
    mocked_item.name = 'Mocked Item'
    mocked_update_preview = MagicMock()
    mocked_preview_widget = MagicMock(**{'slide_count.return_value': 10})
    mocked_slide_selected = MagicMock()
    slide_controller = SlideController(None)
    slide_controller.service_item = mocked_item
    slide_controller.update_preview = mocked_update_preview
    slide_controller.preview_widget = mocked_preview_widget
    slide_controller.slide_selected = mocked_slide_selected
    slide_controller.is_live = True

    # WHEN: The method is called
    slide_controller.on_slide_selected_index([9])

    # THEN: It should have sent a notification
    mocked_item.is_command.assert_called_once_with()
    mocked_execute.assert_called_once_with('mocked item_slide', [mocked_item, True, 9])
    mocked_update_preview.assert_called_once_with()
    assert 0 == mocked_preview_widget.change_slide.call_count, 'Change slide should not have been called'
    assert 0 == mocked_slide_selected.call_count, 'slide_selected should not have been called'


@patch.object(Registry, 'execute')
def test_on_slide_selected_index_service_item_not_command(mocked_execute: MagicMock, registry: Registry):
    """
    Test that when there is a service item but it's not a command, the preview widget is updated
    """
    # GIVEN: A mocked service item and a slide controller with a service item
    mocked_item = MagicMock()
    mocked_item.is_command.return_value = False
    mocked_item.name = 'Mocked Item'
    mocked_update_preview = MagicMock()
    mocked_preview_widget = MagicMock(**{'slide_count.return_value': 10})
    mocked_slide_selected = MagicMock()
    slide_controller = SlideController(None)
    slide_controller.service_item = mocked_item
    slide_controller.update_preview = mocked_update_preview
    slide_controller.preview_widget = mocked_preview_widget
    slide_controller.slide_selected = mocked_slide_selected

    # WHEN: The method is called
    slide_controller.on_slide_selected_index([7])

    # THEN: It should have sent a notification
    mocked_item.is_command.assert_called_once_with()
    assert 0 == mocked_execute.call_count, 'Execute should not have been called'
    assert 0 == mocked_update_preview.call_count, 'Update preview should not have been called'
    mocked_preview_widget.change_slide.assert_called_once_with(7)
    mocked_slide_selected.assert_called_once_with()


@pytest.mark.parametrize('index', [-1, 10, 400])
def test_on_slide_selected_index_not_there(index: int, registry: Registry):
    """
    Test that nothing happens when a remote asks for a slide which the live item does not have (any more)
    """
    # GIVEN: An item with ten slides
    slide_controller = SlideController(None)
    slide_controller.service_item = MagicMock()
    slide_controller.preview_widget = MagicMock(**{'slide_count.return_value': 10})
    slide_controller.slide_selected = MagicMock()

    # WHEN: Another slide is asked for
    slide_controller.on_slide_selected_index([index])

    # THEN: The slide stays
    slide_controller.preview_widget.change_slide.assert_not_called()
    slide_controller.slide_selected.assert_not_called()


def test_set_background_image(registry: Registry):
    """
    Test that the display and preview background are set
    """
    # GIVEN: A slide controller
    slide_controller = SlideController(None)
    slide_controller.preview_display = MagicMock()
    mock_display = MagicMock()
    slide_controller.displays = [mock_display]

    # WHEN: set_background_image is called
    slide_controller.set_background_image(sentinel.image)

    # THEN: The preview and main display are called with the new colour and image
    slide_controller.preview_display.set_background_image.assert_called_once_with(sentinel.image)
    mock_display.set_background_image.assert_called_once_with(sentinel.image)


@patch('openlp.core.ui.slidecontroller.get_same_row')
def test_theme_updated(mocked_get_same_row: MagicMock, mock_settings: MagicMock):
    """
    Test that the theme_updated function makes the slides again if hot reload is on, and stays on the same verse
    """
    # GIVEN: A slide controller and settings return true
    slide_controller = SlideController(None)
    item = ServiceItem(None)
    item.service_item_type = ServiceItemType.Text
    item._rendered_slides = item._display_slides = ['old']
    slide_controller.service_item = item
    slide_controller._process_item = MagicMock()
    slide_controller.preview_widget = MagicMock()
    slide_controller.preview_widget.current_slide_number.return_value = 14
    mock_settings.value.return_value = True
    mocked_get_same_row.return_value = 9

    # WHEN: theme_updated is called
    slide_controller.on_theme_changed()

    # THEN: process_item is called with a version of the item without the old slides, and the row of the same verse
    new_item, row = slide_controller._process_item.call_args.args
    assert row == 9
    assert new_item == item and new_item._rendered_slides is None
    mocked_get_same_row.assert_called_once_with(item, new_item, 14)


def _get_fit_controller(theme, size):
    """A controller with an item which has a verse that is too long"""
    controller = SlideController(None)
    item = controller.service_item = MagicMock(split_verses=[('V2', 'a'), ('V2', 'b'), ('C1', 'c')], title='Long',
                                               is_creating_slides=False)
    item.get_theme_data.return_value = theme
    for name in ('fit_bar', 'fit_label', 'use_size_button', 'autosize_button', 'fit_timer'):
        setattr(controller, name, MagicMock())
    Registry().register('renderer', MagicMock(**{'get_recommended_size.return_value': size}))
    Registry().register('live_controller', MagicMock(service_item=None))
    Registry().register('theme_manager', MagicMock(**{'get_theme_names.return_value': ['Blue']}))
    return controller


@pytest.mark.parametrize('size, expected', [(28, 'With 28 pt they all do.'), (0, 'better to split them')])
def test_verses_which_do_not_fit(mock_settings: MagicMock, size: int, expected: str):
    """Test that the user is told which verses are too long, and which size is right for them"""
    controller = _get_fit_controller(MagicMock(font_main_size=40, theme_name='Blue', font_main_autosize=False), size)

    controller.check_sizes()

    text = controller.fit_label.setText.call_args.args[0]
    assert 'V2, C1' in text and expected in text
    controller.use_size_button.setVisible.assert_called_once_with(bool(size))
    controller.fit_bar.show.assert_called_once()
    controller.on_use_recommended_size()
    Registry().get('theme_manager').change_theme.assert_called_once_with('Blue', font_main_size=size)


def test_verses_which_do_not_fit_closed(mock_settings: MagicMock):
    """Test that the message does not come back after the user has closed it"""
    controller = _get_fit_controller(MagicMock(), 20)
    controller.on_close_fit_bar()
    controller.update_fit_bar()
    controller.fit_timer.start.assert_not_called()
    controller.service_item.title = 'Another one'
    controller.update_fit_bar()
    controller.fit_timer.start.assert_called_once()


def test_theme_updated_no_reload(mock_settings: MagicMock):
    """
    Test that the theme_updated function does not update the service if hot reload is off
    """
    # GIVEN: A slide controller and settings return false
    slide_controller = SlideController(None)
    slide_controller.service_item = sentinel.service_item
    slide_controller._process_item = MagicMock()
    slide_controller.preview_widget = MagicMock()
    mock_settings.value.return_value = False

    # WHEN: theme_updated is called
    slide_controller.on_theme_changed()

    # THEN: process_item is not called
    assert slide_controller._process_item.call_count == 0


def test_reload_theme(mock_settings: MagicMock):
    """
    Test that the reload_theme function triggers the reload_theme function for the displays
    """
    # GIVEN: A slide controller and mocked displays
    slide_controller = SlideController(None)
    slide_controller.preview_display = MagicMock()
    mock_display = MagicMock()
    slide_controller.displays = [mock_display]

    # WHEN: reload_theme is called
    slide_controller.reload_theme()

    # THEN: reload_theme is called with the preview and main display
    slide_controller.preview_display.reload_theme.assert_called_once_with()
    mock_display.reload_theme.assert_called_once_with()


@patch.object(Registry, 'execute')
def test_process_item(mocked_execute: MagicMock, registry: Registry, state_media: State):
    """
    Test that presentation service-items is closed when followed by a media service-item
    """
    # GIVEN: A mocked presentation service item, a mocked media service item, a mocked Registry.execute
    #        and a slide controller with many mocks.
    mocked_pres_item = MagicMock()
    mocked_pres_item.name = 'mocked_presentation_item'
    mocked_pres_item.is_command.return_value = True
    mocked_pres_item.is_media.return_value = False
    mocked_pres_item.is_image.return_value = False
    mocked_pres_item.from_service = False
    mocked_pres_item.get_frames.return_value = []
    mocked_media_item = MagicMock()
    mocked_media_item.name = 'mocked_media_item'
    mocked_media_item.is_command.return_value = True
    mocked_media_item.is_media.return_value = True
    mocked_media_item.is_image.return_value = False
    mocked_media_item.from_service = False
    mocked_media_item.get_frames.return_value = []
    mocked_main_window = MagicMock()
    Registry().register('main_window', mocked_main_window)
    Registry().register('media_controller', MagicMock())
    Registry().register('application', MagicMock())
    slide_controller = SlideController(None)
    slide_controller.service_item = mocked_pres_item
    slide_controller.is_live = False
    slide_controller.preview_widget = MagicMock()
    slide_controller.preview_display = MagicMock()
    slide_controller.enable_tool_bar = MagicMock()
    slide_controller.on_media_start = MagicMock()
    slide_controller.slide_selected = MagicMock()
    slide_controller.on_stop_loop = MagicMock()
    slide_controller.info_label = MagicMock()
    slide_controller.displays = [MagicMock()]
    slide_controller.split = 0
    slide_controller.type_prefix = 'test'

    # WHEN: _process_item is called
    slide_controller._process_item(mocked_media_item, 0)

    # THEN: Registry.execute should have been called to stop the presentation
    assert 1 == mocked_execute.call_count, 'Execute should have been called once'
    assert 'mocked_presentation_item_stop' == mocked_execute.call_args_list[0][0][0], \
        'The presentation should have been stopped.'


@patch('openlp.core.ui.slidecontroller.get_presentation_id', MagicMock(return_value=None))
@patch.object(Registry, 'execute')
def test_process_item_transition(mocked_execute: MagicMock, registry: Registry, state_media: State):
    """
    Test that the correct actions are taken when a media service-item is closed followed by a image service-item
    """
    # GIVEN: A mocked presentation service item, a mocked media service item, a mocked Registry.execute
    #        and a slide controller with many mocks.
    #        and the setting 'themes/item transitions' = True
    mocked_pres_item = MagicMock()
    mocked_pres_item.name = 'mocked_image_item'
    mocked_pres_item.is_command.return_value = True
    mocked_pres_item.is_media.return_value = True
    mocked_pres_item.is_image.return_value = False
    mocked_pres_item.from_service = False
    mocked_pres_item.get_frames.return_value = []
    mocked_media_item = MagicMock()
    mocked_media_item.name = 'mocked_media_item'
    mocked_media_item.get_transition_delay.return_value = 0
    mocked_media_item.is_text.return_value = False
    mocked_media_item.is_command.return_value = False
    mocked_media_item.is_media.return_value = False
    mocked_media_item.requires_media.return_value = False
    mocked_media_item.is_image.return_value = True
    mocked_media_item.from_service = False
    mocked_media_item.get_frames.return_value = []
    mocked_settings = MagicMock()
    mocked_settings.value.return_value = True
    mocked_main_window = MagicMock()
    Registry().register('main_window', mocked_main_window)
    Registry().register('media_controller', MagicMock())
    Registry().register('application', MagicMock())
    Registry().register('settings', mocked_settings)
    slide_controller = SlideController(None)
    slide_controller.service_item = mocked_pres_item
    slide_controller.is_live = True
    slide_controller._reset_blank = MagicMock()
    slide_controller.preview_widget = MagicMock()
    slide_controller.preview_display = MagicMock()
    slide_controller.enable_tool_bar = MagicMock()
    slide_controller.on_controller_size_changed = MagicMock()
    slide_controller.on_media_start = MagicMock()
    slide_controller.on_media_close = MagicMock()
    slide_controller.slide_selected = MagicMock()
    slide_controller.set_hide_mode = MagicMock()
    slide_controller.new_song_menu = MagicMock()
    slide_controller.on_stop_loop = MagicMock()
    slide_controller.info_label = MagicMock()
    slide_controller.song_menu = MagicMock()
    slide_controller.displays = [MagicMock()]
    slide_controller.toolbar = MagicMock()
    slide_controller._current_hide_mode = None
    slide_controller.split = 0
    slide_controller.type_prefix = 'test'
    slide_controller.screen_capture = 'old_capture'

    # WHEN: _process_item is called
    slide_controller._process_item(mocked_media_item, 0)

    # THEN: Registry.execute should have been called to start the live item
    #       Media should be closed
    #       Controller size change should be called (because it's a live item and the interface might have changed)
    #       The screen capture should have been reset to none
    assert 1 == mocked_execute.call_count, 'Execute should have been called once'
    slide_controller.on_media_close.assert_called_once_with()
    slide_controller.on_controller_size_changed.assert_called_once()
    assert slide_controller.screen_capture is None


@patch.object(Registry, 'execute')
def test_process_item_text(mocked_execute: MagicMock, registry: Registry, state_media: State):
    """
    Test that the correct actions are taken a text item is processed
    """
    # GIVEN: A mocked presentation service item, a mocked media service item, a mocked Registry.execute
    #        and a slide controller with many mocks.
    #        and the setting 'themes/item transitions' = True
    mocked_media_item = MagicMock()
    mocked_media_item.name = 'mocked_media_item'
    mocked_media_item.get_transition_delay.return_value = 0
    mocked_media_item.is_text.return_value = True
    mocked_media_item.is_command.return_value = False
    mocked_media_item.is_media.return_value = False
    mocked_media_item.requires_media.return_value = False
    mocked_media_item.is_image.return_value = False
    mocked_media_item.from_service = False
    mocked_media_item.get_frames.return_value = []
    mocked_media_item.display_slides = [{'verse': 'Verse name'}]
    mocked_settings = MagicMock()
    mocked_settings.value.return_value = True
    mocked_main_window = MagicMock()
    Registry().register('main_window', mocked_main_window)
    Registry().register('media_controller', MagicMock())
    Registry().register('application', MagicMock())
    Registry().register('settings', mocked_settings)
    slide_controller = SlideController(None)
    slide_controller.service_item = None
    slide_controller._current_hide_mode = None
    slide_controller.is_live = True
    slide_controller._reset_blank = MagicMock()
    slide_controller.preview_widget = MagicMock()
    slide_controller.preview_display = MagicMock()
    slide_controller.enable_tool_bar = MagicMock()
    slide_controller.on_controller_size_changed = MagicMock()
    slide_controller.on_media_start = MagicMock()
    slide_controller.on_media_close = MagicMock()
    slide_controller.slide_selected = MagicMock()
    slide_controller.set_hide_mode = MagicMock()
    slide_controller.new_song_menu = MagicMock()
    slide_controller.on_stop_loop = MagicMock()
    slide_controller.info_label = MagicMock()
    slide_controller.song_menu = MagicMock()
    slide_controller.displays = [MagicMock()]
    slide_controller.toolbar = MagicMock()
    slide_controller.split = 0
    slide_controller.type_prefix = 'test'
    slide_controller.screen_capture = 'old_capture'

    # WHEN: _process_item is called
    slide_controller._process_item(mocked_media_item, 0)

    # THEN: Registry.execute should have been called to start the live item
    #       Controller size change should be called (because it's a live item and the interface might have changed)
    #       The screen capture should have been reset to none
    #       The slide should have been added to the slide list with the correct index
    assert 1 == mocked_execute.call_count, 'Execute should have been called once'
    slide_controller.on_controller_size_changed.assert_called_once()
    assert slide_controller.screen_capture is None
    assert slide_controller.slide_list['Verse name'] == 0


@patch.object(Registry, 'execute')
def test_process_item_song_media(mocked_execute: MagicMock, registry: Registry, state_media: State):
    """
    Test that media is started if media is present.
    """
    # GIVEN: A mocked presentation service item, a mocked media service item, a mocked Registry.execute
    #        and a slide controller with many mocks.
    mocked_pres_item = MagicMock()
    mocked_pres_item.name = 'mocked_song_item'
    mocked_pres_item.is_command.return_value = False
    mocked_pres_item.is_media.return_value = True
    mocked_pres_item.is_image.return_value = False
    mocked_pres_item.from_service = False
    mocked_pres_item.get_frames.return_value = []
    mocked_media_item = MagicMock()
    mocked_media_item.name = 'mocked_media_item'
    mocked_media_item.is_command.return_value = True
    mocked_media_item.is_media.return_value = True
    mocked_media_item.is_image.return_value = False
    mocked_media_item.from_service = False
    mocked_media_item.get_frames.return_value = []
    mocked_main_window = MagicMock()
    Registry().register('main_window', mocked_main_window)
    Registry().register('media_controller', MagicMock())
    Registry().register('application', MagicMock())
    slide_controller = SlideController(None)
    slide_controller.service_item = mocked_pres_item
    slide_controller.is_live = False
    slide_controller.preview_widget = MagicMock()
    slide_controller.preview_display = MagicMock()
    slide_controller.enable_tool_bar = MagicMock()
    slide_controller.slide_selected = MagicMock()
    slide_controller.on_stop_loop = MagicMock()
    slide_controller.info_label = MagicMock()
    slide_controller.displays = [MagicMock()]
    slide_controller.split = 0
    slide_controller.type_prefix = 'test'
    slide_controller._current_hide_mode = None

    # WHEN: _process_item is called
    slide_controller._process_item(mocked_media_item, 0)

    # THEN: Registry.execute should have been called to stop the presentation
    assert 1 == slide_controller.media_controller.load_media.call_count, ' load_media should have been called 1 times'
    assert 2 == slide_controller.preview_display.load_verses.call_count, 'Execute should have been called 2 times'


@patch.object(Registry, 'execute')
def test_process_item_song_no_media(mocked_execute: MagicMock, registry: Registry, state_media: State):
    """
    Test that media is started if medis is present.
    """
    # GIVEN: A mocked presentation service item, a mocked media service item, a mocked Registry.execute
    #        and a slide controller with many mocks.
    State().update_pre_conditions("media", False)
    State().flush_preconditions()
    mocked_pres_item = MagicMock()
    mocked_pres_item.name = 'mocked_song_item'
    mocked_pres_item.is_command.return_value = False
    mocked_pres_item.is_media.return_value = True
    mocked_pres_item.is_image.return_value = False
    mocked_pres_item.from_service = False
    mocked_pres_item.get_frames.return_value = []
    mocked_media_item = MagicMock()
    mocked_media_item.name = 'mocked_media_item'
    mocked_media_item.is_command.return_value = True
    mocked_media_item.is_media.return_value = True
    mocked_media_item.is_image.return_value = False
    mocked_media_item.from_service = False
    mocked_media_item.get_frames.return_value = []
    mocked_main_window = MagicMock()
    Registry().register('main_window', mocked_main_window)
    Registry().register('media_controller', MagicMock())
    Registry().register('application', MagicMock())
    slide_controller = SlideController(None)
    slide_controller.service_item = mocked_pres_item
    slide_controller.is_live = False
    slide_controller.preview_widget = MagicMock()
    slide_controller.preview_display = MagicMock()
    slide_controller.enable_tool_bar = MagicMock()
    slide_controller.slide_selected = MagicMock()
    slide_controller.on_stop_loop = MagicMock()
    slide_controller.info_label = MagicMock()
    slide_controller.displays = [MagicMock()]
    slide_controller.split = 0
    slide_controller.type_prefix = 'test'

    # WHEN: _process_item is called
    slide_controller._process_item(mocked_media_item, 0)

    # THEN: Registry.execute should have been called to stop the presentation
    assert 0 == slide_controller.media_controller.load_media.call_count, ' load_media should have been called 0 times'
    assert 2 == slide_controller.preview_display.load_verses.call_count, 'Execute should have been called 2 times'


@patch.object(Registry, 'execute')
def test_process_item_is_reloading_wont_change_display_hide_mode(mocked_execute: MagicMock, registry: Registry,
                                                                 state_media: State):
    """
    Test if the display's hide mode is not changed when using is_reloading parameter
    """
    # GIVEN: A mocked presentation service item, a mocked media service item, a mocked Registry.execute
    #        and a slide controller with many mocks.
    #        and the setting 'themes/item transitions' = True
    mocked_media_item = MagicMock()
    mocked_media_item.name = 'mocked_media_item'
    mocked_media_item.get_transition_delay.return_value = 0
    mocked_media_item.is_text.return_value = True
    mocked_media_item.is_command.return_value = False
    mocked_media_item.is_media.return_value = False
    mocked_media_item.requires_media.return_value = False
    mocked_media_item.is_image.return_value = False
    mocked_media_item.from_service = False
    mocked_media_item.get_frames.return_value = []
    mocked_media_item.display_slides = [{'verse': 'Verse name'}]
    mocked_settings = MagicMock()
    mocked_settings.value.return_value = True
    mocked_main_window = MagicMock()
    Registry().register('main_window', mocked_main_window)
    Registry().register('media_controller', MagicMock())
    Registry().register('application', MagicMock())
    Registry().register('settings', mocked_settings)
    slide_controller = SlideController(None)
    slide_controller.service_item = None
    slide_controller._current_hide_mode = None
    slide_controller.is_live = True
    slide_controller._reset_blank = MagicMock()
    slide_controller.preview_widget = MagicMock()
    slide_controller.preview_display = MagicMock()
    slide_controller.enable_tool_bar = MagicMock()
    slide_controller.on_controller_size_changed = MagicMock()
    slide_controller.on_media_start = MagicMock()
    slide_controller.on_media_close = MagicMock()
    slide_controller.slide_selected = MagicMock()
    slide_controller.set_hide_mode = MagicMock()
    slide_controller.new_song_menu = MagicMock()
    slide_controller.on_stop_loop = MagicMock()
    slide_controller.info_label = MagicMock()
    slide_controller.song_menu = MagicMock()
    slide_controller.displays = [MagicMock()]
    slide_controller.toolbar = MagicMock()
    slide_controller.split = 0
    slide_controller.type_prefix = 'test'
    slide_controller.screen_capture = 'old_capture'

    # WHEN: _process_item is called with is_reloading=True
    slide_controller._process_item(mocked_media_item, 0, is_reloading=True)

    # THEN: set_hide_mode should not be called
    slide_controller.set_hide_mode.assert_not_called()


@patch.object(Registry, 'execute')
def test_process_item_provides_own_theme(mocked_execute: MagicMock, registry: Registry, state_media: State):
    """
    Test that media theme is set when media item is flagged with ProvidesOwnTheme
    """
    # GIVEN: A mocked presentation service item that provides it's own theme, a mocked Registry.execute
    #        and a slide controller with many mocks.
    mocked_pres_item = MagicMock()
    mocked_pres_item.name = 'mocked_presentation_item'
    mocked_pres_item.is_command.return_value = True
    mocked_pres_item.is_media.return_value = False
    mocked_pres_item.requires_media.return_value = False
    mocked_pres_item.is_image.return_value = False
    mocked_pres_item.is_text.return_value = False
    # Needed to perform the capability checks
    mocked_pres_item.is_capable = lambda param: ServiceItem.is_capable(mocked_pres_item, param)
    mocked_pres_item.from_service = False
    mocked_pres_item.capabilities = [ItemCapabilities.ProvidesOwnTheme]
    mocked_pres_item.get_frames.return_value = []
    mocked_settings = MagicMock()
    mocked_settings.value.return_value = True
    mocked_main_window = MagicMock()
    Registry().register('settings', mocked_settings)
    Registry().register('main_window', mocked_main_window)
    Registry().register('media_controller', MagicMock())
    Registry().register('application', MagicMock())
    slide_controller = SlideController(None)
    slide_controller.service_item = mocked_pres_item
    slide_controller.is_live = False
    slide_controller.preview_widget = MagicMock()
    slide_controller.preview_display = MagicMock()
    slide_controller.enable_tool_bar = MagicMock()
    slide_controller.slide_selected = MagicMock()
    slide_controller.on_stop_loop = MagicMock()
    slide_controller.info_label = MagicMock()
    slide_controller._set_theme = MagicMock()
    slide_controller.displays = [MagicMock()]
    slide_controller.split = 0
    slide_controller.type_prefix = 'test'
    slide_controller._current_hide_mode = None

    # WHEN: _process_item is called
    slide_controller._process_item(mocked_pres_item, 0)

    # THEN: _set_theme should be called once
    slide_controller._set_theme.assert_called_once()


def test_live_stolen_focus_shortcuts(settings: Settings):
    """
    Test that all the needed shortcuts are available in scenarios where Live has stolen focus.
    These are found under def __add_actions_to_widget(self, widget): in slidecontroller.py
    """
    # GIVEN: A slide controller, actions needed
    slide_controller = SlideController(None)
    mocked_widget = MagicMock()
    slide_controller.previous_item = MagicMock()
    slide_controller.next_item = MagicMock()
    slide_controller.previous_lines = MagicMock()
    slide_controller.next_lines = MagicMock()
    slide_controller.previous_service = MagicMock()
    slide_controller.next_service = MagicMock()
    slide_controller.show_screen = MagicMock()
    slide_controller.desktop_screen = MagicMock()
    slide_controller.blank_screen = MagicMock()
    slide_controller.theme_screen = MagicMock()

    # WHEN: __add_actions_to_widget is called
    slide_controller._SlideController__add_actions_to_widget(mocked_widget)

    # THEN: The call to addActions should be correct
    mocked_widget.addActions.assert_called_with([
        slide_controller.previous_item, slide_controller.next_item,
        slide_controller.previous_lines, slide_controller.next_lines,
        slide_controller.previous_service, slide_controller.next_service,
        slide_controller.show_screen, slide_controller.desktop_screen,
        slide_controller.theme_screen, slide_controller.blank_screen
    ])


def test_on_preview_double_click_unblank_display(mock_settings: MagicMock):
    # GIVEN: A slide controller, actions needed, settings set to True.
    slide_controller = SlideController(None)
    mocked_settings = MagicMock()
    mocked_settings.return_value = True
    mock_settings.return_value = mocked_settings
    slide_controller.service_item = MagicMock()
    slide_controller.service_item.is_media = MagicMock()
    slide_controller.on_media_close = MagicMock()
    slide_controller.on_go_live = MagicMock()
    slide_controller.on_preview_add_to_service = MagicMock()
    slide_controller.media_reset = MagicMock()
    Registry().set_flag('has doubleclick added item to service', True)

    # WHEN: on_preview_double_click is called
    slide_controller.on_preview_double_click()

    # THEN: The call to addActions should be correct
    assert 1 == slide_controller.on_go_live.call_count, 'on_go_live should have been called once.'
    assert 0 == slide_controller.on_preview_add_to_service.call_count, 'Should have not been called.'


def test_on_preview_double_click_add_to_service(mock_settings: MagicMock):
    # GIVEN: A slide controller, actions needed, settings set to False.
    slide_controller = SlideController(None)
    mock_settings.value.return_value = False
    slide_controller.service_item = MagicMock()
    slide_controller.service_item.is_media = MagicMock()
    slide_controller.on_media_close = MagicMock()
    slide_controller.on_go_live = MagicMock()
    slide_controller.on_preview_add_to_service = MagicMock()
    slide_controller.media_reset = MagicMock()
    Registry().set_flag('has doubleclick added item to service', False)

    # WHEN: on_preview_double_click is called
    slide_controller.on_preview_double_click()

    # THEN: The call to addActions should be correct
    assert 0 == slide_controller.on_go_live.call_count, 'on_go_live Should have not been called.'
    assert 1 == slide_controller.on_preview_add_to_service.call_count, 'Should have been called once.'


def test_update_preview_live(settings: Settings):
    """
    Test that the preview screen is updated with a screen grab for live service items
    """
    # GIVEN: A mocked live service item, a mocked Registry,
    #        and a slide controller with many mocks.
    # Mocked Live Item
    mocked_live_item = MagicMock()
    mocked_live_item.get_rendered_frame.return_value = ''
    mocked_live_item.is_capable = MagicMock()
    mocked_live_item.is_capable.side_effect = [True, True]
    mocked_main_window = MagicMock()
    Registry().register('main_window', mocked_main_window)
    # Mock SlideController
    slide_controller = SlideController(None)
    slide_controller.service_item = mocked_live_item
    slide_controller.is_live = True
    slide_controller._current_hide_mode = None
    slide_controller._capture_main_display_for_live_preview = True
    slide_controller.preview_display = MagicMock()
    slide_controller.log_debug = MagicMock()
    slide_controller.selected_row = MagicMock()
    slide_controller.screens = MagicMock()
    slide_controller.screens.current = {'primary': ''}
    slide_controller.displays = [MagicMock()]
    slide_controller.display.preview.return_value = QtGui.QImage()
    slide_controller.display_maindisplay = MagicMock()
    slide_controller.slide_preview = MagicMock()
    slide_controller.slide_count = 0
    slide_controller.slide_changed_time = datetime.datetime.now()
    slide_controller.is_slide_loaded = MagicMock()

    # WHEN: update_preview is called
    slide_controller.update_preview()

    # THEN: A screen_grab should have been called
    assert 0 == slide_controller.slide_preview.setPixmap.call_count, 'setPixmap should NOT have been called'
    assert 0 == slide_controller.display.preview.call_count, 'display.preview() should NOT have been called'
    assert 1 == slide_controller.display_maindisplay.call_count, 'display_maindisplay() should have been called'


def test_update_preview_live_hidden_blank(settings: Settings):
    """
    Test that the preview screen is updated with a screen grab for live service items when blank hidden mode.
    """
    # GIVEN: A mocked live service item, a mocked Registry,
    #        and a slide controller with many mocks.
    # Mocked Live Item
    mocked_live_item = MagicMock()
    mocked_live_item.get_rendered_frame.return_value = ''
    mocked_live_item.is_capable = MagicMock()
    mocked_live_item.is_capable.side_effect = [True, True]
    mocked_main_window = MagicMock()
    Registry().register('main_window', mocked_main_window)
    # Mock SlideController
    slide_controller = SlideController(None)
    slide_controller.service_item = mocked_live_item
    slide_controller.is_live = True
    slide_controller._current_hide_mode = HideMode.Blank
    slide_controller._capture_main_display_for_live_preview = True
    slide_controller.preview_display = MagicMock()
    slide_controller.log_debug = MagicMock()
    slide_controller.selected_row = MagicMock()
    slide_controller.screens = MagicMock()
    slide_controller.screens.current = {'primary': ''}
    slide_controller.displays = [MagicMock()]
    slide_controller.display.preview.return_value = QtGui.QImage()
    slide_controller.display_maindisplay = MagicMock()
    slide_controller.slide_preview = MagicMock()
    slide_controller.slide_count = 0
    slide_controller.slide_changed_time = datetime.datetime.now()

    # WHEN: Setting 'core/live preview shows blank screen' is inactive and update_preview is called
    settings.setValue('core/live preview shows blank screen', False)
    slide_controller.update_preview()

    # THEN: A screen_grab should NOT have been called
    assert 0 == slide_controller.slide_preview.setPixmap.call_count, 'setPixmap should NOT have been called'
    assert 0 == slide_controller.display.preview.call_count, 'display.preview() should NOT have been called'
    assert 0 == slide_controller.display_maindisplay.call_count, 'display_maindisplay() should NOT have been called'

    # WHEN: Setting 'core/live preview shows blank screen' is active and update_preview is called
    settings.setValue('core/live preview shows blank screen', True)
    slide_controller.update_preview()

    # THEN: A screen_grab should NOT have been called
    assert 0 == slide_controller.slide_preview.setPixmap.call_count, 'setPixmap should NOT have been called'
    assert 0 == slide_controller.display.preview.call_count, 'display.preview() should NOT have been called'
    assert 0 == slide_controller.display_maindisplay.call_count, 'display_maindisplay() should NOT have been called'


def test_update_preview_presentation(settings: Settings):
    """
    Test that the preview screen is updated with the correct preview for presentation service items
    """
    # GIVEN: A mocked presentation service item, a mocked Registry,
    #        and a slide controller with many mocks.
    # Mocked Presentation Item
    mocked_pres_item = MagicMock()
    mocked_pres_item.get_rendered_frame.return_value = ''
    mocked_pres_item.is_capable = MagicMock()
    mocked_pres_item.is_capable.side_effect = [True, True]
    mocked_main_window = MagicMock()
    Registry().register('main_window', mocked_main_window)
    # Mock SlideController
    slide_controller = SlideController(None)
    slide_controller.service_item = mocked_pres_item
    slide_controller.is_live = False
    slide_controller._current_hide_mode = None
    slide_controller.log_debug = MagicMock()
    slide_controller.selected_row = MagicMock()
    slide_controller.screens = MagicMock()
    slide_controller.screens.current = {'primary': ''}
    slide_controller.displays = [MagicMock()]
    slide_controller.display.preview.return_value = QtGui.QImage()
    slide_controller.display_maindisplay = MagicMock()
    slide_controller.slide_preview = MagicMock()
    slide_controller.slide_count = 0
    slide_controller.preview_display = MagicMock()
    slide_controller.preview_display.hide_display = MagicMock()

    # WHEN: Setting 'core/live preview shows blank screen' is inactive and update_preview is called
    settings.setValue('core/live preview shows blank screen', False)
    slide_controller.update_preview()

    # THEN: A screen_grab should NOT have been called
    assert 1 == slide_controller.preview_display.set_single_image.call_count, 'set_single_image should be called'
    assert 0 == slide_controller.display_maindisplay.call_count, 'display_maindisplay() should NOT have been called'


def test_update_preview_media(settings: Settings):
    """
    Test that the preview screen is updated with the correct preview for media service items
    """
    # GIVEN: A mocked media service item, a mocked Registry,
    #        and a slide controller with many mocks.
    # Mocked Media Item
    mocked_media_item = MagicMock()
    mocked_media_item.get_rendered_frame.return_value = ''
    mocked_media_item.is_capable = MagicMock()
    mocked_media_item.is_capable.side_effect = [True, False]
    # Mock Registry
    mocked_main_window = MagicMock()
    Registry().register('main_window', mocked_main_window)
    # Mock SlideController
    slide_controller = SlideController(None)
    slide_controller.service_item = mocked_media_item
    slide_controller.is_live = False
    slide_controller._current_hide_mode = None
    slide_controller.log_debug = MagicMock()
    slide_controller.selected_row = MagicMock()
    slide_controller.screens = MagicMock()
    slide_controller.screens.current = {'primary': ''}
    slide_controller.displays = [MagicMock()]
    slide_controller.display.preview.return_value = QtGui.QImage()
    slide_controller.display_maindisplay = MagicMock()
    slide_controller.slide_preview = MagicMock()
    slide_controller.slide_count = 0
    slide_controller.preview_display = MagicMock()

    # WHEN: update_preview is called
    settings.setValue('core/live preview shows blank screen', False)
    slide_controller.update_preview()

    # THEN: A screen_grab should NOT have been called
    assert 1 == slide_controller.preview_display.set_single_image.call_count, 'set_single_image should be called'
    assert 0 == slide_controller.display_maindisplay.call_count, 'display_maindisplay() should NOT have been called'


def test_update_preview_image(settings: Settings):
    """
    Test that the preview screen is updated with the correct preview for image service items
    """
    # GIVEN: A mocked image service item, a mocked Registry,
    #        and a slide controller with many mocks.
    # Mocked Image Item
    mocked_img_item = MagicMock()
    mocked_img_item.get_rendered_frame.return_value = ''
    mocked_img_item.is_capable = MagicMock()
    mocked_img_item.is_capable.side_effect = [False, True]
    # Mock Registry
    mocked_main_window = MagicMock()
    Registry().register('main_window', mocked_main_window)
    # Mock SlideController
    slide_controller = SlideController(None)
    slide_controller.service_item = mocked_img_item
    slide_controller.is_live = False
    slide_controller._current_hide_mode = None
    slide_controller.log_debug = MagicMock()
    slide_controller.selected_row = MagicMock()
    slide_controller.screens = MagicMock()
    slide_controller.screens.current = {'primary': ''}
    slide_controller.displays = [MagicMock()]
    slide_controller.display_maindisplay = MagicMock()
    slide_controller.slide_preview = MagicMock()
    slide_controller.slide_count = 0
    slide_controller.preview_display = MagicMock()

    # WHEN: update_preview is called
    settings.setValue('core/live preview shows blank screen', False)
    slide_controller.update_preview()

    # THEN: setPixmap and display.preview should have been called
    assert 1 == slide_controller.preview_display.go_to_slide.call_count, 'go_to_slide should be called'
    assert 0 == slide_controller.display_maindisplay.call_count, 'display_maindisplay() should NOT have been called'


@patch('openlp.core.ui.slidecontroller.image_to_byte')
def test_display_maindisplay(mocked_image_to_byte: MagicMock, registry: Registry):
    """
    Test the display_maindisplay method
    Here a string is substituted for what would be a screen capture of the display
    The `image_to_byte` mocked funtion just adds " bytified" to the string
    """
    # GIVEN: A mocked slide controller, with mocked functions
    slide_controller = SlideController(None)
    slide_controller._capture_maindisplay = MagicMock(return_value='placeholder')
    slide_controller.preview_display = MagicMock()
    mocked_image_to_byte.side_effect = lambda x: '{} bytified'.format(x)

    # WHEN: display_maindisplay is called
    slide_controller.display_maindisplay()

    # THEN: Should have grabbed the maindisplay and set to placeholder with a black background
    slide_controller._capture_maindisplay.assert_called_once()
    slide_controller.preview_display.set_single_image_data.assert_called_once_with('#000', 'placeholder bytified')


CaptureMainDisplayMockReturn = namedtuple('CaptureMainDisplayMockReturn', ['slide_controller', 'mocked_primary_screen',
                                                                           'windowed_screenshot_mock',
                                                                           'mocked_screenlist_instance'])


def _init__capture_maindisplay_mocks(geometry: list, mocked_screenlist: MagicMock,
                                     mocked_application: MagicMock, mocked_is_wayland_compositor: MagicMock):
    mocked_is_wayland_compositor.return_value = False
    slide_controller = SlideController(None)
    windowed_screenshot_mock = QtGui.QPixmap(64, 33)
    display_mock = MagicMock(grab_screenshot_safe=MagicMock(return_value=windowed_screenshot_mock), is_display=True)
    slide_controller.displays = [display_mock]
    slide_controller.service_item = ServiceItem(None)
    mocked_geometry = MagicMock(
        x=MagicMock(return_value=geometry[1][0]),
        y=MagicMock(return_value=geometry[1][1]),
        left=MagicMock(return_value=geometry[1][0]),
        top=MagicMock(return_value=geometry[1][1]),
        width=MagicMock(return_value=geometry[1][2]),
        height=MagicMock(return_value=geometry[1][3])
    )
    mocked_display_geometry = MagicMock(
        x=MagicMock(return_value=geometry[0][0]),
        y=MagicMock(return_value=geometry[0][1]),
        left=MagicMock(return_value=geometry[0][0]),
        top=MagicMock(return_value=geometry[0][1]),
        width=MagicMock(return_value=geometry[0][2]),
        height=MagicMock(return_value=geometry[0][3])
    )
    mocked_screenlist_instance = MagicMock()
    mocked_screenlist.return_value = mocked_screenlist_instance
    mocked_screenlist_instance.current = MagicMock(display_geometry=mocked_display_geometry, geometry=mocked_geometry)
    mocked_primary_screen = MagicMock()
    mocked_application.primaryScreen = MagicMock(return_value=mocked_primary_screen)
    slide_controller.preview_display = MagicMock()
    return CaptureMainDisplayMockReturn(mocked_primary_screen=mocked_primary_screen, slide_controller=slide_controller,
                                        windowed_screenshot_mock=windowed_screenshot_mock,
                                        mocked_screenlist_instance=mocked_screenlist_instance)


@patch('openlp.core.ui.slidecontroller.image_to_byte')
@patch('openlp.core.ui.slidecontroller.ScreenList')
@patch('openlp.core.ui.slidecontroller.QtWidgets.QApplication')
@patch('openlp.core.ui.slidecontroller.is_wayland_compositor')
@mark.parametrize('geometry', [[[34, 67, 77, 42], [0, 0, 800, 600]]])
def test__capture_maindisplay(mocked_is_wayland_compositor: MagicMock, mocked_application: MagicMock,
                              mocked_screenlist: MagicMock, mocked_image_to_byte: MagicMock, geometry: list,
                              registry: Registry, settings: Settings):
    """
    Test the _capture_maindisplay method
    """
    # GIVEN: A mocked slide controller, with mocked functions
    mocks = _init__capture_maindisplay_mocks(geometry, mocked_screenlist, mocked_application,
                                             mocked_is_wayland_compositor)

    # WHEN: _capture_maindisplay is called
    mocks.slide_controller._capture_maindisplay()

    # THEN: Screenshot should have been taken with correct winId and dimensions
    mocks.mocked_screenlist_instance.current.try_grab_screen_part.assert_called_once()


@patch('openlp.core.ui.slidecontroller.image_to_byte')
@patch('openlp.core.ui.slidecontroller.ScreenList')
@patch('openlp.core.ui.slidecontroller.QtWidgets.QApplication')
@patch('openlp.core.ui.slidecontroller.is_wayland_compositor')
@mark.parametrize('geometry', [[[34, 67, 77, 42], [0, 0, 800, 600]]])
def test__capture_maindisplay_wayland_fallbacks_to_windowed(mocked_is_wayland_compositor: MagicMock,
                                                            mocked_application: MagicMock,
                                                            mocked_screenlist: MagicMock,
                                                            mocked_image_to_byte: MagicMock, geometry: list,
                                                            registry: Registry, settings: Settings):
    """
    Test the _capture_maindisplay method fallbacks to windowed capture mode if user is running on Wayland compositor
    """
    # GIVEN: A mocked slide controller, with mocked functions
    mocks = _init__capture_maindisplay_mocks(geometry, mocked_screenlist, mocked_application,
                                             mocked_is_wayland_compositor)
    mocked_is_wayland_compositor.return_value = True

    # WHEN: _capture_maindisplay is called
    photo = mocks.slide_controller._capture_maindisplay()

    # THEN: Screenshot should have been taken from DisplayWindow and Screen should not be touched
    assert photo == mocks.windowed_screenshot_mock
    mocks.mocked_primary_screen.grabWindow.assert_not_called()


@patch('openlp.core.ui.slidecontroller.image_to_byte')
@patch('openlp.core.ui.slidecontroller.ScreenList')
@patch('openlp.core.ui.slidecontroller.QtWidgets.QApplication')
@patch('openlp.core.ui.slidecontroller.is_wayland_compositor')
@mark.parametrize('geometry', [[[400, 400, 800, 600], [0, 0, 800, 600]], [[510, 0, 800, 600], [0, 0, 800, 600]],
                               [[0, 320, 800, 600], [0, 0, 800, 600]], [[-200, -100, 800, 600], [0, 0, 800, 600]],
                               [[-120, 0, 800, 600], [0, 0, 800, 600]], [[0, -140, 800, 600], [0, 0, 800, 600]],
                               [[-150, 0, 800, 600], [-152, 0, 800, 600]], [[0, -210, 800, 600], [0, -200, 800, 600]],
                               [[200, 0, 800, 600], [120, 0, 800, 600]], [[0, 230, 800, 600], [0, 110, 800, 600]]])
def test__capture_maindisplay_offscreen_fallbacks_to_windowed(mocked_is_wayland_compositor: MagicMock,
                                                              mocked_application: MagicMock,
                                                              mocked_screenlist: MagicMock,
                                                              mocked_image_to_byte: MagicMock, geometry: list,
                                                              registry: Registry, settings: Settings):
    """
    Test the _capture_maindisplay method fallbacks to windowed capture mode if user have a display
    above/beyond screen boundaries.
    """
    # GIVEN: A mocked slide controller, with mocked functions and offscreen geometry
    mocks = _init__capture_maindisplay_mocks(geometry, mocked_screenlist, mocked_application,
                                             mocked_is_wayland_compositor)
    mocked_is_wayland_compositor.return_value = False

    # WHEN: _capture_maindisplay is called
    photo = mocks.slide_controller._capture_maindisplay()

    # THEN: Screenshot should have been taken from DisplayWindow and Screen should not be touched
    assert photo == mocks.windowed_screenshot_mock
    mocks.mocked_primary_screen.grabWindow.assert_not_called()


@patch('openlp.core.ui.slidecontroller.ScreenList')
@patch('openlp.core.ui.slidecontroller.QtWidgets.QApplication')
@patch('openlp.core.ui.slidecontroller.is_wayland_compositor')
@mark.parametrize('geometry', [[[34, 67, 77, 42], [0, 0, 800, 600]]])
def test__capture_maindisplay_offscreen_command_screenshot(mocked_is_wayland_compositor: MagicMock,
                                                           mocked_application: MagicMock,
                                                           mocked_screenlist: MagicMock, geometry: list,
                                                           registry: Registry, settings: Settings):
    """
    Test the _capture_maindisplay method invoke '{text}_attempt_screenshot' event on command-based service items.
    """
    # GIVEN: A mocked slide controller, with mocked functions and offscreen geometry
    mocks = _init__capture_maindisplay_mocks(geometry, mocked_screenlist, mocked_application,
                                             mocked_is_wayland_compositor)
    mocked_is_wayland_compositor.return_value = True
    mocks.slide_controller.service_item.capabilities = [ItemCapabilities.ProvidesOwnDisplay]
    mocks.slide_controller.service_item.name = 'screenshottable'
    mocks.slide_controller.service_item.service_item_type = ServiceItemType.Command
    mocks.slide_controller.selected_row = 0
    pixmap = QtGui.QPixmap(1, 1)

    def attempt_screenshot(params):
        nonlocal pixmap  # noqa: F824
        return True, pixmap

    registry.register_function('screenshottable_attempt_screenshot', attempt_screenshot)

    # WHEN: _capture_maindisplay is called
    photo = mocks.slide_controller._capture_maindisplay()

    # THEN: Screenshot should have been taken from DisplayWindow and Screen should not be touched
    assert photo == pixmap


@patch('openlp.core.ui.slidecontroller.ScreenList')
@patch('openlp.core.ui.slidecontroller.QtWidgets.QApplication')
@patch('openlp.core.ui.slidecontroller.is_wayland_compositor')
@mark.parametrize('geometry', [[[-800, -600, 800, 600], [0, 0, 800, 600]]])
@mark.parametrize('hide_mode', [HideMode.Screen, HideMode.Blank])
def test__capture_maindisplay_window_fakes_black_screen(mocked_is_wayland_compositor: MagicMock,
                                                        mocked_application: MagicMock,
                                                        mocked_screenlist: MagicMock,
                                                        geometry: list, hide_mode: HideMode,
                                                        registry: Registry, settings: Settings):
    """
    Test the _capture_maindisplay_window method fakes a black screen if display mode is Screen or Blank.
    """
    # GIVEN: A mocked slide controller, with mocked functions and offscreen geometry
    mocks = _init__capture_maindisplay_mocks(geometry, mocked_screenlist, mocked_application,
                                             mocked_is_wayland_compositor)
    screen_size = QtCore.QSize(geometry[1][2], geometry[1][3])
    mocked_display = MagicMock()
    mocked_display.is_display = True
    mocked_display.hide_mode = hide_mode
    mocked_display.size = MagicMock(return_value=screen_size)
    mocks.slide_controller.displays = [mocked_display]

    # WHEN: _capture_maindisplay is called
    pixmap = mocks.slide_controller._capture_maindisplay()

    # THEN: A fake black screen should be returned
    photo_size = pixmap.size()
    image = pixmap.toImage()
    assert photo_size.width() == screen_size.width()
    assert photo_size.height() == screen_size.height()
    assert image.pixelColor(int(geometry[1][2] / 2), int(geometry[1][3] / 2)).isValid()
    assert image.pixelColor(int(geometry[1][2] / 2), int(geometry[1][3] / 2)) == QtGui.QColorConstants.Black


@patch('openlp.core.ui.slidecontroller.image_to_byte')
def test_grab_maindisplay(mocked_image_to_byte: MagicMock, registry: Registry):
    """
    Test the grab_maindisplay method
    """
    # GIVEN: A mocked slide controller, with mocked functions
    registry.register('application', MagicMock())
    slide_controller = SlideController(None)
    slide_controller._capture_maindisplay = MagicMock(return_value='placeholder')
    slide_controller.preview_display = MagicMock()
    slide_controller.fetching_screenshot = False
    slide_controller.screen_capture = None
    slide_controller.service_item = MagicMock(get_transition_delay=MagicMock(return_value=1))
    slide_controller.slide_changed_time = datetime.datetime.now() - datetime.timedelta(seconds=10)
    mocked_image_to_byte.side_effect = lambda x: '{} bytified'.format(x)

    # WHEN: grab_maindisplay is called
    grabbed_stuff = slide_controller.grab_maindisplay()

    # THEN: Should have grabbed the maindisplay and ran image_to_byte on it
    slide_controller._capture_maindisplay.assert_called_once()
    assert grabbed_stuff == 'placeholder bytified'


@patch('openlp.core.ui.slidecontroller.image_to_byte')
def test_grab_maindisplay_cached(mocked_image_to_byte: MagicMock, registry: Registry):
    """
    Test the grab_maindisplay method with pre-cached screenshot
    """
    # GIVEN: A mocked slide controller, with mocked functions
    registry.register('application', MagicMock())
    slide_controller = SlideController(None)
    slide_controller._capture_maindisplay = MagicMock(return_value='placeholder')
    slide_controller.preview_display = MagicMock()
    slide_controller.fetching_screenshot = False
    slide_controller.screen_capture = 'cached screen_capture'
    mocked_image_to_byte.side_effect = lambda x: '{} bytified'.format(x)

    # WHEN: grab_maindisplay is called
    grabbed_stuff = slide_controller.grab_maindisplay()

    # THEN: Should have not grabbed the maindisplay and returned the cached image
    assert slide_controller._capture_maindisplay.call_count == 0
    assert grabbed_stuff == 'cached screen_capture'


def test_paint_event_text_fits():
    """
    Test the paintEvent method when text fits the label
    """
    font = QtGui.QFont()
    metrics = QtGui.QFontMetrics(font)

    with patch('openlp.core.ui.slidecontroller.QtWidgets.QLabel'), \
            patch('openlp.core.ui.slidecontroller.QtGui.QPainter') as mocked_qpainter:

        # GIVEN: An instance of InfoLabel, with mocked text return, width and rect methods
        info_label = InfoLabel()
        test_string = 'Label Text'
        mocked_rect = MagicMock()
        mocked_text = MagicMock()
        mocked_width = MagicMock()
        mocked_text.return_value = test_string
        info_label.rect = mocked_rect
        info_label.text = mocked_text
        info_label.width = mocked_width

        # WHEN: The instance is wider than its text, and the paintEvent method is called
        info_label.width.return_value = metrics.boundingRect(test_string).width() + 20
        info_label.paintEvent(MagicMock())

        # THEN: The text should be drawn left with the complete test_string
        mocked_qpainter().drawText.assert_called_once_with(mocked_rect(),
                                                           QtCore.Qt.AlignmentFlag.AlignLeft |
                                                           QtCore.Qt.AlignmentFlag.AlignVCenter, test_string)


def test_paint_event_text_doesnt_fit():
    """
    Test the paintEvent method when text fits the label
    """
    font = QtGui.QFont()
    metrics = QtGui.QFontMetrics(font)

    with patch('openlp.core.ui.slidecontroller.QtWidgets.QLabel'), \
            patch('openlp.core.ui.slidecontroller.QtGui.QPainter') as mocked_qpainter:

        # GIVEN: An instance of InfoLabel, with mocked text return, width and rect methods
        info_label = InfoLabel()
        test_string = 'Label Text'
        mocked_rect = MagicMock()
        mocked_text = MagicMock()
        mocked_width = MagicMock()
        mocked_text.return_value = test_string
        info_label.rect = mocked_rect
        info_label.text = mocked_text
        info_label.width = mocked_width

        # WHEN: The instance is narrower than its text, and the paintEvent method is called
        label_width = metrics.boundingRect(test_string).width() - 20
        info_label.width.return_value = label_width
        info_label.paintEvent(MagicMock())

        # THEN: The text should be drawn aligned left with an elided test_string
        elided_test_string = metrics.elidedText(test_string, QtCore.Qt.TextElideMode.ElideRight, label_width)
        mocked_qpainter().drawText.assert_called_once_with(mocked_rect(),
                                                           QtCore.Qt.AlignmentFlag.AlignLeft |
                                                           QtCore.Qt.AlignmentFlag.AlignVCenter,
                                                           elided_test_string)


@patch('builtins.super')
def test_set_text(mocked_super: MagicMock):
    """
    Test the reimplemented setText method
    """
    # GIVEN: An instance of InfoLabel and mocked setToolTip method
    info_label = InfoLabel()
    set_tool_tip_mock = MagicMock()
    info_label.setToolTip = set_tool_tip_mock

    # WHEN: Calling the instance method setText
    info_label.setText('Label Text')

    # THEN: The setToolTip and super class setText methods should have been called with the same text
    set_tool_tip_mock.assert_called_once_with('Label Text')
    mocked_super().setText.assert_called_once_with('Label Text')


def test_initial_live_controller(registry: Registry):
    """
    Test the initial live slide controller state .
    """
    # GIVEN: A new SlideController instance.
    live_controller = LiveController(None)

    # WHEN: the default controller is built.
    # THEN: The controller should not be a live controller.
    assert live_controller.is_live is True, 'The slide controller should be a live controller'


def test_initial_preview_controller(registry: Registry):
    """
    Test the initial preview slide controller state.
    """
    # GIVEN: A new SlideController instance.
    preview_controller = PreviewController(None)

    # WHEN: the default controller is built.
    # THEN: The controller should not be a live controller.
    assert preview_controller.is_live is False, 'The slide controller should be a Preview controller'


def test_close_displays(registry: Registry):
    """
    Test that closing the displays calls the correct methods
    """
    # GIVEN: A Live controller and a mocked display
    mocked_display = MagicMock()
    live_controller = LiveController(None)
    live_controller.displays = [mocked_display]

    # WHEN: close_displays() is called
    live_controller.close_displays()

    # THEN: The display is closed
    mocked_display.deregister_display.assert_called_once()
    mocked_display.setParent.assert_called_once_with(None)
    mocked_display.close.assert_called_once()
    assert live_controller.displays == []


def test_replace_service_manager_item_fewer_slides(settings: Settings):
    """
    Test that the last slide is selected when the new version of the item does not have the current slide
    """
    # GIVEN: A slide controller on the 8th slide and a new version of the item with 3 slides
    mocked_item = MagicMock(display_slides=[{}, {}, {}])
    slide_controller = SlideController(None)
    slide_controller.preview_widget = MagicMock(**{'current_slide_number.return_value': 7})
    slide_controller._process_item = MagicMock()
    slide_controller.service_item = mocked_item

    # WHEN: The service item is replaced
    slide_controller.replace_service_manager_item(mocked_item)

    # THEN: The last slide should be selected
    slide_controller._process_item.assert_called_once_with(mocked_item, 2)


def _create_live_controller(registry, in_service, hide_mode=None):
    """Create a live controller which is showing the second slide of a song"""
    item = ServiceItem(None)
    item.name = 'songs'
    item.edit_id = 5
    item.from_plugin = True
    item.is_text = MagicMock(return_value=True)
    item.is_capable = MagicMock(return_value=True)
    item._display_slides = [{'verse': 'V1', 'text': 'One'}, {'verse': 'C1', 'text': 'Two'}]
    songs = MagicMock(spec=['on_quick_edit'])
    registry.register('songs', songs)
    registry.register('main_window', MagicMock())
    registry.register('service_manager', MagicMock(service_items=[{'service_item': item}] if in_service else []))
    controller = SlideController(None)
    controller.is_live = True
    controller._current_hide_mode = hide_mode
    controller.service_item = item
    controller.preview_widget = MagicMock(**{'current_slide_number.return_value': 1})
    # The user types and saves at once
    controller.preview_widget.start_editing = lambda row, text, save: save('New')
    controller.replace_service_manager_item = MagicMock()
    controller.edited_bar = MagicMock()
    registry.register('preview_controller', MagicMock())
    return controller, item, songs


def _create_song_item(song_id):
    """An item as the songs plugin builds it"""
    item = ServiceItem(None)
    item.name = 'songs'
    item.edit_id = song_id
    return item


def test_on_edit_live_verse_in_service(registry: Registry, settings: Settings):
    """Test that the song is updated through the service when it is part of it"""
    controller, item, songs = _create_live_controller(registry, True)
    new_item = _create_song_item(5)
    songs.on_quick_edit.return_value = ('Text', MagicMock(return_value=(None, new_item)))
    controller.on_edit_verse()
    songs.on_quick_edit.assert_called_once_with(5, 'C1', 'Two')
    registry.get('service_manager').replace_service_item.assert_called_once_with(new_item, True)
    registry.get('preview_controller').refresh_edited_item.assert_called_once_with(new_item)
    controller.replace_service_manager_item.assert_not_called()
    assert 'live text updated' in registry.get('main_window').show_status_message.call_args.args[0]


def test_on_edit_live_verse_not_in_service(registry: Registry, settings: Settings):
    """Test that a song which was sent live from the library is updated too"""
    controller, item, songs = _create_live_controller(registry, False, HideMode.Blank)
    songs.on_quick_edit.return_value = ('Text', MagicMock(return_value=(None, _create_song_item(5))))
    controller.on_edit_verse()
    live_item = controller.replace_service_manager_item.call_args.args[0]
    assert live_item == item
    assert live_item.from_plugin is True
    assert live_item.from_service is False
    assert 'still hidden' in registry.get('main_window').show_status_message.call_args.args[0]


def test_on_edit_live_verse_live_item_changed(registry: Registry, settings: Settings):
    """Test that another item which went live during the edit is left alone, and that the user is told"""
    controller, item, songs = _create_live_controller(registry, False)

    def save(text):
        controller.service_item = _create_song_item(6)
        return None, _create_song_item(5)
    songs.on_quick_edit.return_value = ('Text', save)
    controller.on_edit_verse()
    controller.replace_service_manager_item.assert_not_called()
    assert 'Another item is live' in registry.get('main_window').show_status_message.call_args.args[0]


def test_on_edit_live_verse_not_saved(registry: Registry, settings: Settings):
    """Test that nothing is updated when the verse could not be saved"""
    controller, item, songs = _create_live_controller(registry, True)
    songs.on_quick_edit.return_value = ('Text', MagicMock(return_value=('Error', None)))
    controller.on_edit_verse()
    registry.get('service_manager').replace_service_item.assert_not_called()
    registry.get('main_window').show_status_message.assert_not_called()


def test_on_edit_live_verse_not_editable(registry: Registry, settings: Settings):
    """Test that nothing happens for items which are not songs"""
    controller, item, songs = _create_live_controller(registry, True)
    for change in ({'edit_id': None}, {'is_text': lambda: False}, {'is_capable': lambda capability: False}):
        with patch.multiple(item, **change):
            controller.on_edit_verse()
    controller.service_item = None
    controller.on_edit_verse()
    songs.on_quick_edit.assert_not_called()


def test_on_edit_verse_in_preview(registry: Registry, settings: Settings):
    """Test that editing from the preview does not change what is live, but offers to do it"""
    # GIVEN: The same song in the preview and live
    live_controller, item, songs = _create_live_controller(registry, True)
    registry.register('live_controller', live_controller)
    new_item = _create_song_item(5)
    songs.on_quick_edit.return_value = ('Text', MagicMock(return_value=(None, new_item)))
    new_item.title = 'New title'
    preview_controller = SlideController(None)
    preview_controller.service_item = item
    preview_controller.preview_widget = MagicMock(**{'current_slide_number.return_value': 0})
    preview_controller.preview_widget.start_editing = lambda row, text, save: save('New')

    # WHEN: The verse is edited in the preview
    preview_controller.on_edit_verse()

    # THEN: The live text is left alone until the user asks for the new version
    songs.on_quick_edit.assert_called_once_with(5, 'V1', 'One')
    service_manager = registry.get('service_manager')
    service_manager.replace_service_item.assert_called_once_with(new_item, False)
    live_controller.replace_service_manager_item.assert_not_called()
    live_controller.edited_bar.setVisible.assert_called_once_with(True)
    live_controller.on_update_live()
    service_manager.replace_service_item.assert_called_with(new_item, True)
    live_controller.edited_bar.setVisible.assert_called_with(False)
    assert live_controller.edited_item is None


def test_edited_item_not_live(registry: Registry, settings: Settings):
    """Test that nothing is offered when another song is live"""
    controller, item, songs = _create_live_controller(registry, True)
    controller.replace_edited_item(_create_song_item(6), update_live=False)
    controller.edited_bar.setVisible.assert_not_called()


def test_refresh_edited_item(registry: Registry, settings: Settings):
    """Test that the preview only changes when it shows the song which has been edited"""
    controller, item, songs = _create_live_controller(registry, True)
    controller.refresh_edited_item(_create_song_item(6))
    controller.replace_service_manager_item.assert_not_called()
    controller.refresh_edited_item(_create_song_item(5))
    new_item = controller.replace_service_manager_item.call_args.args[0]
    assert new_item == item
    assert new_item.from_plugin is item.from_plugin


@pytest.fixture()
def translated(settings, registry):
    """A live controller with an item which can be translated"""
    manager = MagicMock()
    manager.get_languages.return_value = ['en', 'fr']
    manager.is_translating.return_value = False
    manager.get_problem.return_value = None
    registry.register('translation_manager', manager)
    with patch('openlp.core.ui.slidecontroller.can_translate', side_effect=bool), \
            patch('openlp.core.ui.slidecontroller.get_slides', return_value=[['Uno']]):
        controller = SlideController(None)
        controller.service_item = MagicMock(title='Canto', translation_language=None)
        controller.service_item.has_visible_translation.return_value = False
        controller.translate_item = MagicMock()
        controller.on_show_translation = MagicMock()
        yield controller, manager


def test_change_translation(translated, settings):
    """Test showing and hiding the translation from a remote"""
    controller, manager = translated
    assert controller.change_translation(True) == 'no-language'
    assert controller.change_translation(True, 'xx') == 'no-language'
    assert controller.change_translation(True, 'fr') is None
    controller.translate_item.assert_called_once_with('fr')
    controller.service_item.translation_language = 'fr'
    assert controller.change_translation(True) is None
    controller.on_show_translation.assert_called_once_with(True)
    manager.get_problem.return_value = 'package-missing'
    assert controller.change_translation(True, 'en') == 'package-missing'
    # The computer asks for the package
    controller.translate_item.assert_called_with('en')
    manager.get_problem.return_value = 'same-language'
    assert controller.change_translation(True, 'en') == 'same-language'
    assert controller.translate_item.call_count == 2
    assert controller.change_translation(False) is None
    controller.on_show_translation.assert_called_with(False)
    controller.service_item = None
    assert controller.change_translation(True, 'fr') == 'not-possible'


def test_translation_state(translated, settings):
    """Test what a remote is told about the translation"""
    controller, _ = translated
    state = controller.get_translation_state()
    assert (state['possible'], state['visible'], state['busy'], state['language']) == (True, False, False, '')
    assert [language['code'] for language in state['languages']] == ['en', 'fr']
    controller.service_item.translation_language = 'fr'
    controller.service_item.has_visible_translation.return_value = True
    assert controller.get_translation_state()['visible'] is True
    controller.service_item = None
    assert controller.get_translation_state()['possible'] is False


def test_translation_for_all(translated, settings):
    """For all the songs it can be switched on before there is one, and it says which language it is"""
    controller, _ = translated
    controller.service_item = None
    assert controller.change_translation(True, 'fr', True) is None
    state = controller.get_translation_state()
    assert (state['for_all'], state['on'], state['visible'], state['language']) == (True, True, False, 'fr')
    controller.translate_item.assert_not_called()
    # Only for this song again
    assert controller.change_translation(True, 'fr', False) == 'not-possible'
    assert controller.get_translation_state()['on'] is False


def _create_translated_item(plugin_name='songs'):
    """A song which knows its translation"""
    item = _create_song_item(5)
    item.name = plugin_name
    item.slides = [{'text': 'Uno', 'verse': 'v1', 'title': ''}]
    item.set_translation('fr', {'k': ['Un']})
    return item


@pytest.mark.parametrize('is_on', [True, False])
def test_new_item_follows_the_choice_for_all(translated, settings, is_on):
    """A song which goes live has its translation, or has not, before it is drawn for the first time"""
    controller, manager = translated
    manager.get_translations.return_value = {'k': ['Un']}
    settings.setValue('translation/for all songs', True)
    settings.setValue('translation/is on', is_on)
    settings.setValue('translation/language', 'fr')
    controller.service_item = item = _create_translated_item()
    if is_on:
        item.set_translation(None, {})
    controller._apply_translation_to_all()
    assert item.has_visible_translation() is is_on
    assert item.translation_language == 'fr'


def test_new_item_without_choice(translated, settings):
    """When it is for a song only, the other ones stay as they are"""
    controller, manager = translated
    settings.setValue('translation/is on', False)
    controller.service_item = item = _create_translated_item()
    controller._apply_translation_to_all()
    assert item.has_visible_translation() is True
    manager.get_translations.assert_not_called()


@pytest.fixture()
def switching_controller(registry, state_media):
    """A live controller which shows a window of another program, and what is told to the plugins"""
    Registry().register('main_window', MagicMock())
    Registry().register('media_controller', MagicMock())
    Registry().register('application', MagicMock())
    controller = SlideController(None)
    for name in ('preview_widget', 'preview_display', 'enable_tool_bar', 'slide_selected', 'on_stop_loop',
                 'info_label', 'update_verse_bar', 'update_fit_bar', 'update_translation',
                 '_apply_translation_to_all'):
        setattr(controller, name, MagicMock())
    controller.displays = []
    controller.split = 0
    controller.type_prefix = 'test'
    controller._current_hide_mode = None
    controller.told = []
    for item, events in (('window', ('start', 'stop')), ('show', ('start', 'stop', 'slide'))):
        for event in events:
            Registry().register_function(
                f'{item}_{event}', lambda message, what=(item, event): controller.told.append(what))
    return controller


def _make_command_item(name, file_hash, identifier):
    """Make an item which another program shows"""
    item = MagicMock(sha256_file_hash=file_hash, unique_identifier=identifier, from_service=False)
    item.name = name
    item.is_command.return_value = True
    for kind in ('is_media', 'is_image', 'is_text', 'requires_media'):
        getattr(item, kind).return_value = False
    return item


def test_error_does_not_keep_the_old_item(switching_controller):
    """Test that a window does not stay on the screen when the next item does not start"""
    # GIVEN: A window which is live, and a program which does not answer
    def fail(message):
        """The program is not there"""
        raise AttributeError('<unknown>.Activate')

    Registry().functions_list['show_start'] = [fail]
    switching_controller.service_item = _make_command_item('window', 'a', '1')

    # WHEN: The presentation is sent to live
    switching_controller._process_item(_make_command_item('show', 'b', '2'), 0)

    # THEN: The window should be told to go away
    assert switching_controller.told == [('window', 'stop')]


@pytest.mark.parametrize('identifier, expected', [
    ('1', [('show', 'slide')]), ('2', [('show', 'stop'), ('show', 'start')])])
def test_same_presentation_again(switching_controller, identifier, expected):
    """Test that the same item goes on running, and that the same file is closed before it is opened again"""
    switching_controller.service_item = _make_command_item('show', 'b', '1')
    switching_controller._process_item(_make_command_item('show', 'b', identifier), 2)
    assert switching_controller.told == expected


def test_no_picture_of_the_desktop(settings: Settings):
    """Test that the panel does not show OpenLP itself after a presentation was closed"""
    # GIVEN: A presentation which is not on the screen
    controller = SlideController(None)
    controller.service_item = _make_command_item('show', 'b', '1')
    controller.service_item.get_rendered_frame.return_value = 'slide.png'
    controller.selected_row = 1
    controller.screens = MagicMock()
    controller._capture_maindisplay_desktop = MagicMock()
    Registry().register_function('show_is_shown', lambda *_: False)

    # WHEN: A picture is taken
    controller._capture_maindisplay()

    # THEN: It should be the one of the slide
    controller._capture_maindisplay_desktop.assert_not_called()
    controller.service_item.get_rendered_frame.assert_called_once_with(1)


@pytest.fixture()
def theme_items(registry: Registry, settings: Settings):
    """Two songs in the service, and the first one is live"""
    names = ['Blue', 'Red']
    theme_manager = MagicMock(global_theme='Blue')
    theme_manager.get_theme_names.return_value = names
    theme_manager.get_theme_data.side_effect = lambda name: MagicMock(theme_name=name)
    theme_manager.on_update_global_theme.side_effect = \
        lambda: setattr(theme_manager, 'global_theme', settings.value('themes/global theme'))
    registry.register('theme_manager', theme_manager)
    items = [ServiceItem(), ServiceItem()]
    for item in items:
        item.service_item_type = ServiceItemType.Text
    registry.register('service_manager', MagicMock(service_items=[{'service_item': item} for item in items]))
    controller = MagicMock(spec=LiveController, service_item=items[0], settings=settings,
                           service_manager=registry.get('service_manager'))
    return controller, items


@pytest.mark.parametrize('level', [ThemeLevel.Global, ThemeLevel.Service, ThemeLevel.Song])
def test_change_theme(level: int, theme_items: tuple, settings: Settings):
    """Whatever the theme level is, a remote can change the theme of one song or of everything"""
    controller, items = theme_items
    settings.setValue('themes/theme level', level)

    def get_themes():
        return [item.get_theme_data().theme_name for item in items]

    assert LiveController.change_theme(controller, 'Red') is None and get_themes() == ['Red', 'Blue']
    controller.render_again.assert_called_once()
    assert LiveController.get_theme_state(controller)['is_own']
    assert LiveController.change_theme(controller, None) is None and get_themes() == ['Blue', 'Blue']
    items[1].chosen_theme = 'Blue'
    assert LiveController.change_theme(controller, 'Red', True) is None and get_themes() == ['Red', 'Red']
    assert not items[0].chosen_theme and not items[1].chosen_theme


def test_change_theme_of_a_song_with_its_own(theme_items: tuple, settings: Settings):
    """The live song changes also when it has a theme of its own, but the other ones keep theirs"""
    controller, items = theme_items
    settings.setValue('themes/theme level', ThemeLevel.Song)
    for item in items:
        item.theme = 'Blue'
    LiveController.change_theme(controller, 'Red', True)
    assert [item.get_theme_data().theme_name for item in items] == ['Red', 'Blue']


def test_change_theme_problems(theme_items: tuple):
    """What is not possible changes nothing. A theme which was deleted does not count."""
    controller, items = theme_items
    assert LiveController.change_theme(controller, 'Green') == 'no-theme'
    items[0].chosen_theme = 'Green'
    assert items[0].get_theme_data().theme_name == 'Blue'
    controller.service_item = None
    assert LiveController.change_theme(controller, 'Red') == 'nothing-live'
    assert LiveController.change_theme(controller, 'Red', True) is None


@patch('openlp.core.ui.slidecontroller.ScreenList')
def test_capture_with_one_screen(mocked_screenlist, registry: Registry, settings: Settings, qapp):
    """
    Test that the panel never shows OpenLP inside of OpenLP, when its window is in front of the presentation
    """
    # GIVEN: OpenLP on the only screen, and an item of another program which does not give a picture
    window = QtWidgets.QWidget()
    window.setGeometry(100, 100, 300, 200)
    window.show()
    registry.register('main_window', window)
    controller = SlideController(None)
    screen = mocked_screenlist.return_value.current
    screen.display_geometry = QtCore.QRect(0, 0, 800, 600)
    controller.service_item = MagicMock(**{'is_command.return_value': True, 'is_media.return_value': False,
                                           'get_rendered_frame.return_value': 'slide.png'})
    controller.service_item.name = 'covered'
    controller.selected_row = 2

    # WHEN: The panel wants a picture
    controller._capture_maindisplay()

    # THEN: It is the one of the slide, and the screen is not touched
    controller.service_item.get_rendered_frame.assert_called_once_with(2)
    screen.try_grab_screen_part.assert_not_called()
    window.hide()
    assert controller._is_covered() is False


def _get_pause_controller():
    """A live controller which only knows what is needed to pause a presentation"""
    with patch('openlp.core.ui.slidecontroller.SlideController.__init__', return_value=None):
        controller = SlideController(None)
    for name in ('preview_widget', 'pause_bar', 'pause_label', 'slidecontroller_changed', 'tell_plugin',
                 '_process_item', 'set_hide_mode'):
        setattr(controller, name, MagicMock())
    controller._current_hide_mode = None
    controller.preview_widget.current_slide_number.return_value = 4
    return controller


def _get_item(name, title='Sermon', count=9):
    """An item with some slides"""
    item = MagicMock(title=title, slides=[{'path': 'x', 'title': 'y'}] * count)
    item.name = name
    item.is_command.return_value = name == 'presentations'
    item.is_image.return_value = False
    return item


def test_presentation_is_paused(registry):
    """A verse pauses a presentation, more verses do not change that, and then it goes on"""
    # GIVEN: A presentation at the fifth slide
    controller = _get_pause_controller()
    sermon, verse, song = _get_item('presentations'), _get_item('bibles'), _get_item('songs')

    # WHEN: A verse and a song go live
    assert controller._update_paused(sermon, verse) is False
    controller.preview_widget.current_slide_number.return_value = 1
    assert controller._update_paused(verse, song) is False

    # THEN: The presentation waits at its slide, and goes on there
    assert controller.get_paused_state() == {'title': 'Sermon', 'selected': 4, 'count': 9}
    controller.resume_presentation()
    controller._process_item.assert_called_once_with(sermon, 4)
    controller.set_hide_mode.assert_not_called()
    assert controller._update_paused(song, sermon) is True
    assert controller.get_paused_state() is None
    controller.tell_plugin.assert_not_called()


def test_paused_presentation_is_shown(registry):
    """When the screen is hidden it is shown again, as somebody wants to go on"""
    controller = _get_pause_controller()
    controller._update_paused(_get_item('presentations'), _get_item('bibles'))
    controller._current_hide_mode = HideMode.Blank
    assert controller.resume_presentation() is True
    controller.set_hide_mode.assert_called_once_with(None)


def test_other_presentation_ends_the_paused_one(registry):
    """There is only one presentation at a time, and the program of the old one has to close it"""
    controller = _get_pause_controller()
    sermon = _get_item('presentations')
    controller._update_paused(sermon, _get_item('bibles'))
    controller._update_paused(_get_item('bibles'), _get_item('presentations', 'Lesson'))
    assert controller.get_paused_state() is None
    controller.tell_plugin.assert_called_once_with(sermon, 'stop')
    assert controller.resume_presentation() is False
    assert controller.forget_paused() is False


@pytest.mark.parametrize('row, is_possible', [(0, True), (8, True), (9, False), (-1, False)])
def test_move_paused(registry, row, is_possible):
    """The presenter looks at another slide, which the audience does not see"""
    controller = _get_pause_controller()
    controller._update_paused(_get_item('presentations'), _get_item('bibles'))
    assert controller.move_paused(row) is is_possible
    assert controller.paused_row == (row if is_possible else 4)
    controller._process_item.assert_not_called()


def test_songs_are_not_paused(registry):
    """Only a presentation is paused"""
    controller = _get_pause_controller()
    controller._update_paused(_get_item('songs'), _get_item('bibles'))
    assert controller.get_paused_state() is None


@pytest.fixture()
def office_live(registry: Registry):
    """A live controller with a presentation of another program"""
    controller = SlideController(None)
    controller.is_live = True
    controller.service_item = MagicMock(unique_identifier='id', slides=[{}, {}, {}])
    controller.service_item.name = 'presentations'
    controller.preview_display = MagicMock()
    controller.show_picture_taker = MagicMock()
    controller.show_bar = MagicMock()
    controller.told_time = QtCore.QElapsedTimer()
    controller.output_has_changed = MagicMock()
    controller.is_office_show = MagicMock(return_value=True)
    controller.is_presentation = MagicMock(return_value=True)
    controller.selected_row = 1
    controller.step_status = {'done': 1, 'total': 4}
    return controller


def test_on_show_picture(office_live: SlideController):
    """Test that the panel shows every picture, and that the web pages are not told about each of them"""
    office_live.on_show_picture('first', 'id')
    office_live.on_show_picture('second', 'id')
    assert office_live.screen_capture == 'second'
    assert office_live.preview_display.set_single_image_data.call_args_list == [call('#000', 'first'),
                                                                                call('#000', 'second')]
    office_live.output_has_changed.assert_called_once_with()


def test_late_show_picture(office_live: SlideController):
    """Test that the picture of the last presentation does not appear in what is live now"""
    office_live.on_show_picture('late', 'another')
    office_live.show_picture_taker.is_needed.return_value = False
    office_live.on_show_picture('hidden', 'id')
    office_live.preview_display.set_single_image_data.assert_not_called()


def test_update_show_bar(office_live: SlideController):
    """Test that the bar tells where the presentation is, and is hidden for anything else"""
    is_muted = office_live.get_mute_state()
    office_live.update_show_bar()
    office_live.show_bar.set_state.assert_called_with(2, 3, {'done': 1, 'total': 4}, False, is_muted)
    office_live.is_presentation.return_value = False
    office_live.update_show_bar()
    assert office_live.show_bar.set_state.call_args[0][1] == 0


@pytest.mark.parametrize('is_office', [True, False])
def test_restart_presentation(office_live: SlideController, is_office: bool):
    """Test that a presentation which was ended starts with its first slide"""
    office_live.is_office_show.return_value = is_office
    office_live.tell_plugin = MagicMock()
    office_live.on_slide_selected_index = MagicMock()
    office_live.set_interrupted = MagicMock(return_value=True)
    assert office_live.restart_presentation()
    office_live.set_interrupted.assert_called_once_with(False)
    if is_office:
        office_live.tell_plugin.assert_called_once_with(office_live.service_item, 'first')
        office_live.on_slide_selected_index.assert_not_called()
    else:
        office_live.on_slide_selected_index.assert_called_once_with([0])


def test_mute_state(office_live: SlideController):
    """Test that only a running show of another program on Windows can be muted"""
    office_live.tell_plugin = MagicMock()
    office_live.is_interrupted = False
    with patch('openlp.core.ui.slidecontroller.is_win', return_value=True):
        assert office_live.get_mute_state() is False
        assert office_live.set_show_muted(True) is True and office_live.get_mute_state() is True
        office_live.tell_plugin.assert_called_once_with(office_live.service_item, 'mute', True)
        office_live.is_interrupted = True
        assert office_live.get_mute_state() is None and office_live.set_show_muted(False) is False
    office_live.is_interrupted = False
    with patch('openlp.core.ui.slidecontroller.is_win', return_value=False):
        assert office_live.get_mute_state() is None


def test_show_loading(office_live: SlideController):
    """Test that the user sees that something is being opened, also when this fails"""
    with pytest.raises(OSError), office_live.show_loading('Lezione'):
        assert office_live.loading_title == 'Lezione'
        office_live.show_bar.set_loading.assert_called_once_with('Lezione')
        with office_live.show_loading('Another'):
            assert office_live.loading_title == 'Lezione'
        raise OSError()
    assert office_live.loading_title == ''


def test_close_needs_a_presentation(office_live: SlideController):
    """Test that a song is not closed with the button for presentations"""
    office_live.is_presentation.return_value = False
    office_live.on_clear = MagicMock()
    assert office_live.close_presentation() is False
    office_live.on_clear.assert_not_called()


def test_page_after_the_last_slide(office_live: SlideController):
    """Test that the last slide stays selected on the black page which PowerPoint shows at the end"""
    office_live.preview_widget = MagicMock()
    office_live.update_preview = office_live.update_current_verse = MagicMock()
    office_live.on_slide_change(3)
    office_live.preview_widget.change_slide.assert_called_once_with(2)
    assert office_live.selected_row == 2


def test_fast_keys_are_not_lost(registry: Registry, settings: Settings):
    """
    Test that a key which is pressed while the screen still changes is not taken back at the end of the first change
    """
    # GIVEN: A live controller with ten slides, whose display lets in three more keys while it works
    rows = [0]
    controller = SlideController(None)
    controller.is_live = True
    controller.slide_limits = SlideLimits.End
    controller.slide_selected_lock = Lock()
    controller._current_hide_mode = None
    controller.service_item = MagicMock(**{'is_command.return_value': False, 'is_text.return_value': True})
    controller.preview_widget = MagicMock(**{'slide_count.return_value': 10})
    controller.preview_widget.current_slide_number.side_effect = lambda: rows[-1]
    controller.preview_widget.change_slide.side_effect = rows.append
    controller.update_preview = MagicMock()
    controller.update_current_verse = MagicMock()
    keys = [None] * 3
    display = MagicMock()
    display.go_to_slide.side_effect = lambda row: keys and (keys.pop(), controller.on_slide_selected_next())
    controller.displays = [display]

    # WHEN: The arrow is pressed
    controller.on_slide_selected_next()

    # THEN: All four keys count, and the last slide is the one on the screen
    assert (rows[-1], controller.selected_row) == (4, 4)
    display.go_to_slide.assert_called_with(4)


@pytest.mark.parametrize('keys, wanted', [('nnnn', 4), ('nnnnpp', 2), ('l', 0), ('ll', 1), ('lllb', 1), ('lln', 2)])
def test_keys_with_a_livestream(keys: str, wanted: int, registry: Registry, settings: Settings):
    """
    Test that every key is a slide when the livestream needs two steps for it, and that other keys show its lines
    """
    # GIVEN: A live controller with ten slides, and a livestream which shows them in two parts
    rows, step = [0], [0]

    def move_step(count):
        """Go to the other part, if it is not there yet"""
        if 0 <= step[0] + count <= 1:
            step[0] += count
            return True
        return False

    def change_slide(row):
        """Every slide starts with its first part"""
        rows.append(row)
        step[0] = 0

    registry.register('stream_manager', MagicMock(**{'next_step.side_effect': lambda: move_step(1),
                                                     'previous_step.side_effect': lambda: move_step(-1)}))
    controller = SlideController(None)
    controller.is_live = True
    controller.slide_limits = SlideLimits.End
    controller.service_item = MagicMock(**{'is_command.return_value': False})
    controller.preview_widget = MagicMock(**{'slide_count.return_value': 10})
    controller.preview_widget.current_slide_number.side_effect = lambda: rows[-1]
    controller.preview_widget.change_slide.side_effect = change_slide
    controller.slide_selected = MagicMock()

    # WHEN: The keys are pressed
    for key in keys:
        {'n': controller.on_slide_selected_next, 'p': controller.on_slide_selected_previous,
         'l': controller.on_next_lines, 'b': controller.on_previous_lines}[key]()

    # THEN: The right slide is there
    assert rows[-1] == wanted


@pytest.mark.parametrize('is_closed, hide_mode, is_shown', [(True, HideMode.Blank, True),
                                                            (False, HideMode.Screen, True),
                                                            (False, HideMode.Blank, False)])
def test_song_after_a_presentation(registry: Registry, settings: Settings, state_media: State, is_closed, hide_mode,
                                   is_shown):
    """
    Test that a song is shown after a presentation was closed, or after the desktop was shown instead of it
    """
    # GIVEN: The live panel after a presentation
    for name in ('main_window', 'media_controller'):
        Registry().register(name, MagicMock())
    settings.setValue('core/auto unblank', False)
    controller = SlideController(None)
    controller.is_live = True
    for name in ('preview_widget', 'preview_display', 'toolbar', 'info_label', 'song_menu', 'ignore_toolbar_resize',
                 'enable_tool_bar', 'on_controller_size_changed', 'slide_selected', 'on_stop_loop', 'new_song_menu',
                 'on_media_close', 'update_verse_bar', 'update_fit_bar', 'update_translation', '_set_theme',
                 '_apply_translation_to_all', '_update_paused', '_set_hide_mode_state', 'set_hide_mode',
                 'tell_plugin'):
        setattr(controller, name, MagicMock())
    controller._set_hide_mode_state.side_effect = lambda mode: setattr(controller, '_current_hide_mode', mode)
    controller.slide_list, controller.split, controller.displays = {}, 0, []
    controller.type_prefix = 'live'
    controller._current_hide_mode, controller.is_interrupted = hide_mode, is_closed
    presentation = MagicMock(**{'is_command.return_value': True, 'is_media.return_value': False})
    controller.service_item = None if is_closed else presentation
    song = MagicMock(**{'is_command.return_value': False, 'is_media.return_value': False,
                        'requires_media.return_value': False, 'is_text.return_value': True,
                        'is_capable.return_value': False})
    song.display_slides = []

    # WHEN: A song goes live
    controller._load_item(song, 0, False)

    # THEN: The audience sees it, except when the user wanted a black screen
    controller.set_hide_mode.assert_called_once_with(None if is_shown else hide_mode)


@pytest.mark.parametrize('is_same', [True, False])
def test_long_verses_are_told_once(mock_settings: MagicMock, is_same: bool):
    """Test that the preview does not tell the same as the live panel"""
    controller = _get_fit_controller(MagicMock(font_main_size=40, theme_name='Blue', font_main_autosize=False), 28)
    item = controller.service_item
    item.name = 'songs'
    live_item = MagicMock(split_verses=[('V2', 'a')], title='Long' if is_same else 'Another one',
                          is_creating_slides=False)
    live_item.name = 'songs'
    live_item.get_theme_data.return_value = item.get_theme_data.return_value
    Registry().remove('live_controller')
    Registry().register('live_controller', MagicMock(service_item=live_item))

    controller.check_sizes()

    assert controller.fit_bar.show.called is not is_same
