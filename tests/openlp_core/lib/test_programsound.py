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
Test the volume of other programs
"""
import ctypes
from unittest.mock import MagicMock, patch

import pytest

from openlp.core.common.platform import is_win
from openlp.core.lib import programsound
from openlp.core.lib.programsound import ProgramSound


def test_without_program():
    """Test that nothing happens when the window or its sound is not found"""
    with patch.object(programsound, 'get_process_of_window', return_value=None), \
            patch.object(programsound, '_get_sessions') as mocked_sessions:
        sound = ProgramSound('UxPlay')
        assert sound.apply(0.5, True) is None
        sound.restore()
    mocked_sessions.assert_not_called()


def test_error():
    """Test that an error of Windows is not repeated every second"""
    with patch.object(programsound, 'get_process_of_window', return_value=5), \
            patch.object(programsound, 'get_process_family', return_value={5}), \
            patch.object(programsound, '_get_sessions', side_effect=OSError) as mocked_sessions:
        sound = ProgramSound('UxPlay')
        assert sound.apply(0.5, True) is None
        assert sound.apply(0.5, True) is None
    mocked_sessions.assert_called_once()


def test_restore():
    """Test that the program is never left muted"""
    with patch.object(programsound, 'get_process_of_window', return_value=5):
        sound = ProgramSound('UxPlay')
    sound.apply = MagicMock()
    sound.old_volume = 0.7
    sound.restore()
    sound.restore()
    sound.apply.assert_called_once_with(0.7, False)


@pytest.mark.skipif(not is_win(), reason='Only Windows can do it')
def test_sessions_of_windows():
    """Test that the list of Windows can be read, also when nobody plays anything"""
    # Qt has done this in the application
    ctypes.windll.ole32.CoInitialize(None)
    assert list(programsound._get_sessions(set())) == []
    assert 0 in programsound.get_process_family(0)
    assert programsound.get_process_of_window('There is no window with this title') is None
