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
Package to test the openlp.core.common.freezes package.
"""
import subprocess
import sys

from openlp.core.common.freezes import keep_previous

SCRIPT = """
import sys, time
from pathlib import Path
from PySide6 import QtCore
from openlp.core.common import freezes
freezes.FREEZE_TIME, freezes.BEAT_TIME = 1, 0.2
app = QtCore.QCoreApplication([])
recorder = freezes.FreezeRecorder(Path(sys.argv[1]))
recorder.start('1.2')


def hold_everything():
    time.sleep(2)


QtCore.QTimer.singleShot(500, hold_everything)
QtCore.QTimer.singleShot(3500, app.quit)
app.exec()
recorder.stop()
"""


def test_freeze_is_written(tmp_path):
    """Test that it is written where OpenLP stood still, and only then"""
    # GIVEN: A program which does not answer for two seconds
    path = tmp_path / 'freezes.log'

    # WHEN: It runs
    subprocess.run([sys.executable, '-c', SCRIPT, str(path)], check=True, timeout=60)

    # THEN: The function which has held everything is there once
    text = path.read_text(encoding='utf-8')
    assert 'OpenLP 1.2 started' in text
    assert text.count('in hold_everything') == 1
    assert text.count('It went on after') == 1
    assert text.rstrip().endswith('--- closed')


def test_keep_previous(tmp_path):
    """Test that the file of the last time is kept, and that an empty one does not take its place"""
    # GIVEN: A file
    path = tmp_path / 'openlp.log'
    path.write_text('first')

    # WHEN: OpenLP starts twice, and the second time there was nothing in it
    keep_previous(path)
    path.write_text('')
    keep_previous(path)

    # THEN: The first one is still there
    assert (tmp_path / 'openlp.previous.log').read_text() == 'first'
