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
The :mod:`~openlp.core.ui.media.streams` module contains the parts of live streams (cameras, microphones and network
streams such as the ones of OBS Studio) which do not depend on the player.
"""
import logging
import re
import threading

from PySide6 import QtCore, QtMultimedia

from openlp.core.lib import ndi
from openlp.core.threading import run_thread

log = logging.getLogger(__name__)

MAX_AUDIO_DELAY = 5000
# How much more than wanted the audio can be late before some of it is skipped, in milliseconds
MAX_EXTRA_DELAY = 250
# How long a network stream can be silent before it is considered interrupted, in microseconds
NETWORK_TIMEOUT = 3000000


def get_devices(mrl):
    """
    Get the names of the devices of a stream

    :param mrl: The address of the device stream, e.g. "qt6video=Camera;qt6audio=Microphone"
    :return: A tuple with the names of the video and of the audio device, which can be empty
    """
    match = re.match(r'qt6video=(?P<video>.*);qt6audio=(?P<audio>.*)$', mrl or '')
    return (match.group('video'), match.group('audio')) if match else ('', '')


def get_audio_delay(options):
    """
    Get the delay of the audio from the options of a stream, in milliseconds
    """
    match = re.search(r'audiodelay=(\d{1,5})', options or '')
    return min(int(match.group(1)), MAX_AUDIO_DELAY) if match else 0


def find_device(devices, name):
    """
    Find a device by its name

    :param devices: A list of QCameraDevice or QAudioDevice
    :param name: The name of the device
    :return: The device or None
    """
    return next((device for device in devices if name and device.description() == name), None)


def prepare_network_url(mrl):
    """
    Get the address of a network stream. UDP has no connections, so without a timeout nobody would ever know that the
    sender is gone.
    """
    url = QtCore.QUrl(mrl.strip())
    if url.scheme().lower() == 'udp':
        query = QtCore.QUrlQuery(url)
        if not query.hasQueryItem('timeout'):
            query.addQueryItem('timeout', str(NETWORK_TIMEOUT))
            url.setQuery(query)
    return url


class DelayBuffer(object):
    """
    Keeps the audio back for a fixed time
    """
    def __init__(self, bytes_per_second, frame_size, delay):
        """
        :param bytes_per_second: The size of one second of audio
        :param frame_size: The size of one sample of all the channels, which is never split
        :param delay: The delay in milliseconds
        """
        self.frame_size = frame_size
        self.delay_size = self._get_size(bytes_per_second, delay)
        self.max_size = self.delay_size + self._get_size(bytes_per_second, MAX_EXTRA_DELAY)
        self.data = bytearray(self.delay_size)

    def _get_size(self, bytes_per_second, duration):
        """
        Get the size of a duration, as whole samples
        """
        return bytes_per_second * duration // 1000 // self.frame_size * self.frame_size

    def push(self, data):
        """
        Add new audio. When too much is waiting, because the clocks of the devices are different, the oldest is dropped.
        """
        self.data += data
        if len(self.data) > self.max_size:
            del self.data[:(len(self.data) - self.delay_size) // self.frame_size * self.frame_size]

    def pull(self, size):
        """
        Get at most this much audio to play now
        """
        size = min(size, len(self.data)) // self.frame_size * self.frame_size
        data = bytes(self.data[:size])
        del self.data[:size]
        return data


class NdiPlayer(QtCore.QObject):
    """
    Plays an NDI source
    """
    # The same as :attr:`ReceiveWorker.connected`
    connected = QtCore.Signal(bool)
    failed = QtCore.Signal(str)
    count = 0

    def __init__(self, source_name, video_sink, output_device, parent=None):
        """
        :param source_name: The name of the source
        :param video_sink: Where to show the video
        :param output_device: The QAudioDevice to play with
        """
        super().__init__(parent)
        self.source_name = source_name
        self.video_sink = video_sink
        audio_format = QtMultimedia.QAudioFormat()
        audio_format.setSampleRate(ndi.SAMPLE_RATE)
        audio_format.setChannelCount(ndi.CHANNELS)
        audio_format.setSampleFormat(QtMultimedia.QAudioFormat.SampleFormat.Int16)
        self.lock = threading.Lock()
        # A little audio has to wait, or it would stutter when the network is irregular
        self.buffer = DelayBuffer(audio_format.sampleRate() * audio_format.bytesPerFrame(),
                                  audio_format.bytesPerFrame(), 60)
        self.sink = QtMultimedia.QAudioSink(output_device, audio_format, self)
        self.output = None
        self.worker = None
        self.timer = QtCore.QTimer(self)
        self.timer.setTimerType(QtCore.Qt.TimerType.PreciseTimer)
        self.timer.setInterval(10)
        self.timer.timeout.connect(self.move_audio)

    def start(self):
        """
        Start to receive
        """
        if self.worker:
            return
        self.output = self.sink.start()
        self.timer.start()
        self.worker = ndi.ReceiveWorker(self.source_name, self.video_sink, self)
        NdiPlayer.count += 1
        run_thread(self.worker, f'ndi_receiver_{NdiPlayer.count}', queued_connections=[
            (self.worker.connected, self.connected), (self.worker.failed, self.failed)])

    def stop(self):
        """
        Stop receiving
        """
        self.timer.stop()
        if self.worker:
            self.worker.stop()
            # Do not leave the last picture on the screen
            self.video_sink.setVideoFrame(QtMultimedia.QVideoFrame())
        self.worker = None
        self.sink.stop()
        self.output = None

    def push(self, data):
        """
        Add audio, from the thread which receives it
        """
        with self.lock:
            self.buffer.push(data)

    def move_audio(self):
        """
        Pass on the audio
        """
        if self.output is not None:
            with self.lock:
                data = self.buffer.pull(self.sink.bytesFree())
            if data:
                self.output.write(data)

    def set_volume(self, volume):
        """
        Set the volume, from 0 to 1
        """
        self.sink.setVolume(volume)


class DelayedAudio(QtCore.QObject):
    """
    Plays an audio input with a delay, to synchronise it with a video which arrives later
    """
    def __init__(self, input_device, output_device, delay, parent=None):
        """
        :param input_device: The QAudioDevice to listen to
        :param output_device: The QAudioDevice to play with
        :param delay: The delay in milliseconds
        """
        super().__init__(parent)
        audio_format = self.find_format(input_device, output_device)
        self.is_supported = audio_format is not None
        if not self.is_supported:
            return
        self.buffer = DelayBuffer(audio_format.sampleRate() * audio_format.bytesPerFrame(),
                                  audio_format.bytesPerFrame(), delay)
        self.source = QtMultimedia.QAudioSource(input_device, audio_format, self)
        self.sink = QtMultimedia.QAudioSink(output_device, audio_format, self)
        self.input = None
        self.output = None
        self.timer = QtCore.QTimer(self)
        self.timer.setTimerType(QtCore.Qt.TimerType.PreciseTimer)
        self.timer.setInterval(10)
        self.timer.timeout.connect(self.move_audio)

    @staticmethod
    def find_format(input_device, output_device):
        """
        Find a format which both devices support, or None
        """
        audio_format = QtMultimedia.QAudioFormat()
        audio_format.setSampleRate(48000)
        audio_format.setChannelCount(2)
        audio_format.setSampleFormat(QtMultimedia.QAudioFormat.SampleFormat.Int16)
        for candidate in (audio_format, input_device.preferredFormat(), output_device.preferredFormat()):
            if input_device.isFormatSupported(candidate) and output_device.isFormatSupported(candidate):
                return candidate
        return None

    def start(self):
        """
        Start to play
        """
        self.buffer.data = bytearray(self.buffer.delay_size)
        self.input = self.source.start()
        self.output = self.sink.start()
        self.timer.start()

    def stop(self):
        """
        Stop listening and playing
        """
        self.timer.stop()
        self.source.stop()
        self.sink.stop()
        self.input = self.output = None

    def move_audio(self):
        """
        Pass on the audio
        """
        if self.input is None or self.output is None:
            return
        self.buffer.push(self.input.readAll().data())
        data = self.buffer.pull(self.sink.bytesFree())
        if data:
            self.output.write(data)

    def set_volume(self, volume):
        """
        Set the volume, from 0 to 1
        """
        self.sink.setVolume(volume)
