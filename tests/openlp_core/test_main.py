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
Test OpenLP's ``__main__`` module
"""
from unittest.mock import MagicMock, patch

import pytest

from openlp.__main__ import end_before_windows_are_deleted, start, set_up_fault_handling, tear_down_fault_handling


@patch('openlp.__main__.error_log_file')
def test_tear_down_fault_handling(mocked_error_log_file: MagicMock):
    """Test that the teardown function closes the file"""
    # GIVEN: A mocked error log file
    # WHEN: tear_down_fault_handling() is called
    tear_down_fault_handling()

    # THEN: The log file should have been closed
    mocked_error_log_file.close.assert_called_once()


@patch('openlp.__main__.AppLocation.get_directory')
@patch('openlp.__main__.create_paths')
@patch('openlp.__main__.atexit.register')
@patch('openlp.__main__.faulthandler.enable')
def test_set_up_fault_handling(mocked_enable: MagicMock, mocked_register: MagicMock, mocked_create_paths: MagicMock,
                               mocked_get_directory: MagicMock):
    """Test that the set_up_fault_handling() function does the correct things"""
    # GIVEN: A whole bunch o' mocks
    # WHEN: set_up_fault_handling() is called
    set_up_fault_handling()

    # THEN: The correct calls should have been made
    mocked_create_paths.assert_called_once()
    mocked_register.assert_called_once_with(tear_down_fault_handling)
    mocked_enable.assert_called_once()


@patch('openlp.__main__.create_paths')
@patch('openlp.__main__.atexit.register')
@patch('openlp.__main__.atexit.unregister')
def test_set_up_fault_handling_exception(mocked_unregister: MagicMock, mocked_register: MagicMock,
                                         mocked_create_paths: MagicMock):
    """Test that the set_up_fault_handling() function tears itself down correctly if there is an issue"""
    # GIVEN: A whole bunch o' mocks
    mocked_register.side_effect = OSError('Test')
    # WHEN: set_up_fault_handling() is called
    set_up_fault_handling()

    # THEN: The correct calls should have been made
    mocked_create_paths.assert_called_once()
    mocked_unregister.assert_called_once_with(tear_down_fault_handling)


@patch('openlp.__main__.multiprocessing.freeze_support')
@patch('openlp.__main__.set_up_fault_handling')
@patch('openlp.__main__.is_win')
@patch('openlp.__main__.main')
def test_start(mocked_main: MagicMock, mocked_is_win: MagicMock, mocked_fault_handling: MagicMock,
               mocked_freeze_support: MagicMock):
    """Test that the start method calls the correct functions"""
    # GIVEN: A bunch of mocks
    mocked_is_win.return_value = True

    # WHEN: start() is called
    start()

    # THEN: The right methods are called
    mocked_fault_handling.assert_called_once()
    mocked_freeze_support.assert_called_once()
    mocked_main.assert_called_once()


@pytest.mark.parametrize('is_windows', [True, False])
@patch('openlp.__main__.multiprocessing.freeze_support')
@patch('openlp.__main__.set_up_fault_handling')
@patch('openlp.__main__.end_before_windows_are_deleted')
@patch('openlp.__main__.is_win')
@patch('openlp.__main__.main')
def test_start_ends(mocked_main: MagicMock, mocked_is_win: MagicMock, mocked_end: MagicMock, _, __, is_windows: bool):
    """Test that only Windows ends the process early, and that the exit code stays"""
    # GIVEN: OpenLP which is closed
    mocked_main.side_effect = SystemExit(3)
    mocked_is_win.return_value = is_windows

    # WHEN: It ends
    with pytest.raises(SystemExit) as error:
        start()

    # THEN: The code is the same
    assert error.value.code == 3
    assert [call.args for call in mocked_end.call_args_list] == ([(3,)] if is_windows else [])


@patch('openlp.__main__.weakref.finalize._exitfunc')
@patch('openlp.__main__.end_process')
@patch('openlp.__main__.atexit.register')
def test_end_before_windows_are_deleted(mocked_register: MagicMock, mocked_end: MagicMock, mocked_finalize: MagicMock,
                                        registry):
    """Test that the settings are written before the process ends"""
    # GIVEN: Settings which are not written yet
    settings = MagicMock()
    settings.sync.side_effect = mocked_end.assert_not_called
    registry.register('settings', settings)

    # WHEN: Python has finished
    end_before_windows_are_deleted(0)
    mocked_end.assert_not_called()
    mocked_register.call_args.args[0]()

    # THEN: They are written, and then it ends
    settings.sync.assert_called_once_with()
    mocked_finalize.assert_called_once_with()
    mocked_end.assert_called_once_with(0)


@patch('openlp.__main__.atexit.register')
def test_end_with_web_browser(mocked_register: MagicMock, registry):
    """Test that the browser has the time to write the logins"""
    # GIVEN: The browser was used
    registry.register('web_browser_form', MagicMock())

    # WHEN: OpenLP ends
    end_before_windows_are_deleted(0)

    # THEN: It ends in the ordinary way
    mocked_register.assert_not_called()
