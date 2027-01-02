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
Package to test the openlp.core.lib.audioinput package.
"""
import sys
import time
from unittest.mock import MagicMock, patch

import pytest

from openlp.core.lib import audioinput, speech

# What the other process does, without a device
SCRIPT = """
import os, sys, time
from multiprocessing.connection import Client
connection = Client(sys.argv[2], authkey=bytes.fromhex(os.environ['OPENLP_AUDIO_KEY']))
for message in {messages}:
    connection.send_bytes(message)
time.sleep({seconds})
"""


@pytest.fixture
def start():
    """
    Start a reader with another process which only pretends to read a device
    """
    readers = []

    def start(messages=(b's123',), seconds=60):
        sounds, failures = [], []
        script = SCRIPT.format(messages=list(messages), seconds=seconds)
        reader = audioinput.AudioReader(b'device', 16000, 1, sounds.append, lambda: failures.append(time.monotonic()))
        with patch.object(audioinput, 'get_command', return_value=[sys.executable, '-c', script]):
            reader.start()
            wait_until(lambda: sounds or failures)
        readers.append(reader)
        return reader, sounds, failures

    with patch.object(audioinput, 'SILENT_TIME', 0.6):
        yield start
        for reader in readers:
            reader.close()
            reader.thread.join(10)
            assert not reader.thread.is_alive()


def wait_until(function, seconds=15):
    """Wait for something"""
    end = time.monotonic() + seconds
    while not function() and time.monotonic() < end:
        time.sleep(0.01)
    return function()


def test_device_which_does_not_answer(start):
    """Test that it is told when the other process is stuck, as with a device which was pulled out, and that it ends"""
    reader, sounds, failures = start()
    assert sounds == [b'123']
    assert wait_until(lambda: failures, 5)
    reader.thread.join(5)
    assert not reader.thread.is_alive()


@pytest.mark.parametrize('messages, seconds', [((b'f',), 60), ((), 0)])
def test_device_which_fails(start, messages, seconds):
    """Test that it is told when the device does not work, or when the other process ends by itself"""
    _, sounds, failures = start(messages, seconds)
    assert wait_until(lambda: failures, 10)
    assert sounds == []


def test_close_does_not_wait(start):
    """Test that the device is released without waiting, and that this is not an error"""
    reader, _, failures = start()
    begin = time.monotonic()
    reader.close()
    assert time.monotonic() - begin < 0.1
    reader.thread.join(5)
    assert not reader.thread.is_alive()
    assert failures == []


def test_program_which_does_not_start():
    """Test that it is told when the other process can not be started"""
    failures = []
    reader = audioinput.AudioReader(b'device', 16000, 1, MagicMock(), lambda: failures.append(1))
    with patch.object(audioinput, 'get_command', return_value=['this does not exist']):
        reader.start()
        reader.thread.join(5)
    assert failures == [1]


def test_microphone_ignores_an_old_reader(qapp):
    """Test that what was heard before a pause does not arrive after it"""
    device = MagicMock()
    device.isFormatSupported.return_value = True
    with patch.object(speech, 'AudioReader') as reader:
        microphone = speech.Microphone(device)
        sounds, failures = [], []
        microphone.sound.connect(sounds.append)
        microphone.failed.connect(failures.append)
        microphone.start()
        microphone.start()
        microphone.on_heard(1, b'\x01\x00')
        microphone.on_lost(1)
        microphone.on_heard(2, b'\x02\x00')
        assert sounds == [b'\x02\x00'] and failures == []
        microphone.on_lost(2)
        assert len(failures) == 1 and microphone.input is None
        assert reader.return_value.close.call_count == 2


def test_microphone_with_chosen_channels(qapp):
    """Test that all the channels of a mixer are read, and only the chosen one is heard"""
    device = MagicMock()
    device.preferredFormat.return_value.channelCount.return_value = 2
    device.preferredFormat.return_value.sampleRate.return_value = 48000
    device.maximumChannelCount.return_value = 32
    with patch.object(speech, 'AudioReader') as reader, patch.object(speech, 'is_macosx', return_value=True):
        microphone = speech.Microphone(device, channels=[4])
        sounds = []
        microphone.sound.connect(sounds.append)
        microphone.start()
        assert reader.call_args.args[1:3] == (48000, 32)
        frame = b''.join(bytes([channel, 0]) for channel in range(32))
        # A frame which comes in two parts does not exchange the channels
        microphone.on_heard(1, frame + frame[:7])
        microphone.on_heard(1, frame[7:] + frame)
    assert sounds == [b'\x04\x00', b'\x04\x00' * 2]
