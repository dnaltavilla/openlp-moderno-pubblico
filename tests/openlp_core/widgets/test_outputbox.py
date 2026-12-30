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
Test the choice of the output for the sound. Nothing is played here.
"""
import struct
from unittest.mock import MagicMock, patch

import pytest
from PySide6 import QtMultimedia

from openlp.core.widgets import outputbox
from openlp.core.widgets.outputbox import SETTING, OutputBox, make_test_sound


@pytest.fixture()
def outputs():
    """Two outputs, and the first one is the one of the system"""
    devices = [MagicMock(**{'description.return_value': name}) for name in ('Speakers', 'HDMI')]
    with patch.object(outputbox.QtMultimedia.QMediaDevices, 'audioOutputs', return_value=devices) as mocked_outputs, \
            patch.object(outputbox.QtMultimedia.QMediaDevices, 'defaultAudioOutput', return_value=devices[0]):
        yield mocked_outputs


def test_choose(outputs, settings):
    """The list tells which one the system uses, and the choice is kept"""
    box = OutputBox()
    assert 'Speakers' in box.combo_box.itemText(0) and box.get_name() == 'Speakers'
    names = []
    box.changed.connect(names.append)
    box.combo_box.setCurrentIndex(box.combo_box.findData('HDMI'))
    box.combo_box.activated.emit(2)
    assert names == ['HDMI'] and settings.value(SETTING) == 'HDMI' and box.get_name() == 'HDMI'


def test_missing(outputs, settings):
    """An output which is not connected is not forgotten, but the sound comes from the one of the system"""
    settings.setValue(SETTING, 'Projector')
    box = OutputBox()
    assert 'Projector' in box.combo_box.currentText() and box.combo_box.currentData() == 'Projector'
    assert box.get_name() == 'Speakers'


@pytest.mark.parametrize('kind, code', [('Int16', 'h'), ('Int32', 'i'), ('Float', 'f')])
def test_sound(kind, code):
    """The sound fits to the output, and begins and ends without a click"""
    data = make_test_sound(QtMultimedia.QAudioFormat.SampleFormat[kind], 8000, 2)
    values = [value[0] for value in struct.iter_unpack(f'<{code}', data)]
    top = {'h': 32767, 'i': 2147483647, 'f': 1}[code]
    assert len(values) == int(8000 * outputbox.TEST_TIME) * 2
    assert values[0] == 0 and abs(values[-1]) < top * .02
    assert top * .2 < max(values) <= top * .26


def test_reading_does_not_repeat_itself(settings, registry):
    """Test that the outputs are not read again and again, as reading them tells that they have changed"""
    # GIVEN: A computer where every reading is answered with a change
    with patch('openlp.core.widgets.outputbox.QtMultimedia.QMediaDevices') as MockedDevices:
        MockedDevices.return_value = MagicMock()
        MockedDevices.audioOutputs.return_value = []
        MockedDevices.defaultAudioOutput.return_value.description.return_value = 'Speakers'
        box = OutputBox()
        # WHEN: The answers arrive, and the name is asked for
        for _ in range(5):
            box.on_outputs_changed()
            box.get_name()
        # THEN: They have been read once, and again only for a later change
        assert MockedDevices.audioOutputs.call_count == 1
        box.load_time -= 60
        box.on_outputs_changed()
        assert MockedDevices.audioOutputs.call_count == 2
