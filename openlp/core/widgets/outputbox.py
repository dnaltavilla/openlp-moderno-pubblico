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
Choose where the sound of the live item comes out of this computer, and try it
"""
import math
import struct
import time

from PySide6 import QtCore, QtMultimedia, QtWidgets

from openlp.core.common.i18n import translate
from openlp.core.common.registry import Registry
from openlp.core.ui.icons import UiIcons

# The same one as in the settings of the media, so there is only one place for the live sound
SETTING = 'media/live audio out'
RATE = 48000
TEST_TIME = 0.7
TEST_VOLUME = 0.25
# To read the outputs makes Windows tell that they have changed. For this time, in seconds, that is only an echo.
ECHO_TIME = 3


def make_test_sound(sample_format, rate, channels):
    """
    Make a short tone, which begins and ends softly

    :param sample_format: How the output wants the samples
    :param rate: The samples for a second
    :param channels: How many channels
    :return: The bytes
    """
    kinds = {QtMultimedia.QAudioFormat.SampleFormat.Int16: ('h', 32767),
             QtMultimedia.QAudioFormat.SampleFormat.Int32: ('i', 2147483647),
             QtMultimedia.QAudioFormat.SampleFormat.Float: ('f', 1.0)}
    code, top = kinds[sample_format]
    count = int(rate * TEST_TIME)
    data = bytearray()
    for index in range(count):
        envelope = min(1.0, index / (rate * .05), (count - index) / (rate * .05))
        value = math.sin(2 * math.pi * 660 * index / rate) * envelope * TEST_VOLUME * top
        data += struct.pack(f'<{channels}{code}', *[value if code == 'f' else int(value)] * channels)
    return bytes(data)


class OutputBox(QtWidgets.QWidget):
    """
    A list with the outputs of this computer, and a button to try the chosen one
    """
    # The name of the chosen output, or nothing for the one of the system
    changed = QtCore.Signal(str)

    def __init__(self, parent=None):
        """
        Create the list
        """
        super().__init__(parent)
        self.sink = None
        self.buffer = None
        self.names = []
        self.default_name = ''
        self.load_time = 0
        layout = QtWidgets.QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.label = QtWidgets.QLabel(translate('OpenLP.OutputBox', 'The sound comes out of:'), self)
        self.combo_box = QtWidgets.QComboBox(self)
        self.combo_box.setSizeAdjustPolicy(QtWidgets.QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.combo_box.setMinimumContentsLength(12)
        self.combo_box.setToolTip(translate('OpenLP.OutputBox', 'The same as the live output in the settings of the '
                                            'media. The other media use it after OpenLP is started again.'))
        self.label.setBuddy(self.combo_box)
        self.test_button = QtWidgets.QPushButton(UiIcons().sound, translate('OpenLP.OutputBox', 'Try It'), self)
        self.test_button.setToolTip(translate('OpenLP.OutputBox', 'Play a short sound on this output'))
        layout.addWidget(self.label)
        layout.addWidget(self.combo_box, 1)
        layout.addWidget(self.test_button)
        self.devices = QtMultimedia.QMediaDevices(self)
        self.devices.audioOutputsChanged.connect(self.on_outputs_changed)
        self.combo_box.activated.connect(self.on_activated)
        self.test_button.clicked.connect(self.play_test)
        self.load()

    def on_outputs_changed(self):
        """
        An output has been connected or removed. To answer to the echo as well would never end, and stop OpenLP.
        """
        if time.monotonic() - self.load_time > ECHO_TIME:
            self.load()

    def load(self):
        """
        Fill the list
        """
        chosen = Registry().get('settings').value(SETTING)
        self.default_name = default = QtMultimedia.QMediaDevices.defaultAudioOutput().description()
        self.names = names = [output.description() for output in QtMultimedia.QMediaDevices.audioOutputs()]
        self.load_time = time.monotonic()
        self.combo_box.clear()
        self.combo_box.addItem(translate('OpenLP.OutputBox', 'Default of the system ({name})').format(
            name=default or '-'), '')
        for name in names:
            self.combo_box.addItem(name, name)
        if chosen and chosen not in names:
            # It is not forgotten, as it could only be switched off
            self.combo_box.addItem(translate('OpenLP.OutputBox', '{name} (not connected)').format(name=chosen), chosen)
        self.combo_box.setCurrentIndex(max(self.combo_box.findData(chosen), 0))

    def get_name(self):
        """
        The name of the output from which the sound really comes: the one of the system replaces a missing one
        """
        chosen = self.combo_box.currentData()
        return chosen if chosen in self.names else self.default_name

    def on_activated(self, _):
        """
        The user has chosen another output
        """
        name = self.combo_box.currentData()
        Registry().get('settings').setValue(SETTING, name)
        self.changed.emit(name)

    def play_test(self):
        """
        Play a short sound on the chosen output
        """
        name = self.get_name()
        output = next((output for output in QtMultimedia.QMediaDevices.audioOutputs()
                       if output.description() == name), None)
        if output is None:
            return
        audio_format = output.preferredFormat()
        if audio_format.sampleFormat() not in (QtMultimedia.QAudioFormat.SampleFormat.Int16,
                                               QtMultimedia.QAudioFormat.SampleFormat.Int32,
                                               QtMultimedia.QAudioFormat.SampleFormat.Float):
            audio_format.setSampleFormat(QtMultimedia.QAudioFormat.SampleFormat.Int16)
        self.stop_test()
        self.buffer = QtCore.QBuffer(self)
        self.buffer.setData(make_test_sound(audio_format.sampleFormat(), audio_format.sampleRate() or RATE,
                                            audio_format.channelCount() or 2))
        self.buffer.open(QtCore.QIODevice.OpenModeFlag.ReadOnly)
        self.sink = QtMultimedia.QAudioSink(output, audio_format, self)
        self.sink.start(self.buffer)

    def stop_test(self):
        """
        Stop the short sound
        """
        if self.sink:
            self.sink.stop()
            self.sink.deleteLater()
            self.buffer.deleteLater()
        self.sink = self.buffer = None
