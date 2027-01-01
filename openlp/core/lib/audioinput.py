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
The :mod:`~openlp.core.lib.audioinput` module reads an audio device in another process. A device which is pulled out can
stop the process which uses it, and no thread could prevent that. This way OpenLP always goes on.

The other process is OpenLP itself with the option ``--audio-input``. It only loads what it needs, so this module must
not import anything else of OpenLP.
"""
import base64
import os
import secrets
import subprocess
import sys
import threading
import time
from multiprocessing.connection import Client, Listener

OPTION = '--audio-input'
KEY_NAME = 'OPENLP_AUDIO_KEY'
# How often the other process tells that it is alive, also when nothing is heard, in seconds
BEAT_TIME = 0.1
# How long it can be silent, and how long it may need to start
SILENT_TIME = 3
START_TIME = 30
SOUND, FAILED = b's', b'f'


def run_reader(arguments):
    """
    Read a device and send what it hears. This is the other process.

    :param arguments: The address, the device, the samples per second and the channels
    :return: The exit code
    """
    from PySide6 import QtCore, QtMultimedia

    address, device_id, sample_rate, channels = arguments
    connection = Client(address, authkey=bytes.fromhex(os.environ.pop(KEY_NAME)))

    def wait_for_end():
        # Nothing is ever sent, so this only ends together with OpenLP. The device may keep everything else waiting.
        try:
            connection.recv_bytes()
        except (EOFError, OSError):
            pass
        os._exit(0)

    threading.Thread(target=wait_for_end, daemon=True).start()
    app = QtCore.QCoreApplication([])
    device_id = base64.urlsafe_b64decode(device_id)
    device = next((device for device in QtMultimedia.QMediaDevices.audioInputs() if device.id().data() == device_id),
                  None)
    if device is None:
        connection.send_bytes(FAILED)
        return 1
    audio_format = QtMultimedia.QAudioFormat()
    audio_format.setSampleRate(int(sample_rate))
    audio_format.setChannelCount(int(channels))
    audio_format.setSampleFormat(QtMultimedia.QAudioFormat.SampleFormat.Int16)
    source = QtMultimedia.QAudioSource(device, audio_format)
    sound = source.start()

    def fail():
        connection.send_bytes(FAILED)
        os._exit(1)

    def read():
        if sound is None or source.error() != QtMultimedia.QtAudio.Error.NoError:
            fail()
        connection.send_bytes(SOUND + sound.readAll().data())

    def on_devices_changed():
        # Some devices are only silent after they were pulled out
        if device_id not in [other.id().data() for other in QtMultimedia.QMediaDevices.audioInputs()]:
            fail()

    devices = QtMultimedia.QMediaDevices()
    devices.audioInputsChanged.connect(on_devices_changed)
    timer = QtCore.QTimer()
    timer.setInterval(int(BEAT_TIME * 1000))
    timer.timeout.connect(read)
    timer.start()
    return app.exec()


def get_command():
    """
    Get the command which starts OpenLP once more

    :return: A list
    """
    return [sys.executable] if getattr(sys, 'frozen', False) else [sys.executable, '-m', 'openlp']


class AudioReader(object):
    """
    Starts the other process and passes on what it sends. Everything happens in an own thread, so nobody waits.
    """
    def __init__(self, device_id, sample_rate, channels, on_sound, on_failed):
        """
        :param bytes device_id: The device
        :param sample_rate: The samples per second
        :param channels: How many channels
        :param on_sound: Called with the bytes which were heard
        :param on_failed: Called when the device does not work any more
        """
        self.arguments = [base64.urlsafe_b64encode(device_id).decode(), str(sample_rate), str(channels)]
        self.on_sound = on_sound
        self.on_failed = on_failed
        self.is_closed = False
        self.thread = threading.Thread(target=self._run, name='audio_input', daemon=True)

    def start(self):
        """
        Start to read
        """
        self.thread.start()

    def close(self):
        """
        Release the device. This does not wait for it.
        """
        self.is_closed = True

    def _run(self):
        """
        Start the other process, and end it when it is not needed or does not answer
        """
        process = None
        try:
            key = secrets.token_bytes(32)
            with Listener(authkey=key) as listener:
                process = self._start_process(listener.address, key)
                connection = self._accept(listener, process)
            if connection:
                with connection:
                    self._receive(connection)
        except (EOFError, OSError, ValueError, subprocess.SubprocessError):
            # It has ended by itself
            pass
        finally:
            if process:
                process.kill()
                process.wait()
        if not self.is_closed:
            self.is_closed = True
            self.on_failed()

    def _start_process(self, address, key):
        """
        Start the other process

        :param address: Where it finds this one
        :param key: What it needs to be let in
        """
        command = [*get_command(), OPTION, address, *self.arguments]
        return subprocess.Popen(command, env={**os.environ, KEY_NAME: key.hex()}, stdin=subprocess.DEVNULL,
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))

    def _accept(self, listener, process):
        """
        Wait for the other process

        :return: The connection, or None if it does not come
        """
        connections = []

        def accept():
            try:
                connections.append(listener.accept())
            except Exception:
                # Nobody came, or somebody else
                connections.append(None)

        threading.Thread(target=accept, name='audio_input_accept', daemon=True).start()
        end = time.monotonic() + START_TIME
        while not connections and not self.is_closed and process.poll() is None and time.monotonic() < end:
            time.sleep(0.02)
        if not connections:
            # It may have come right before it ended, and nobody must wait for it for ever
            self._release(listener)
        return connections[0] if connections else None

    @staticmethod
    def _release(listener):
        """
        Let the thread which waits for the other process go on
        """
        try:
            Client(listener.address).close()
        except (EOFError, OSError):
            pass

    def _receive(self, connection):
        """
        Pass on what arrives, until the end
        """
        last_time = time.monotonic()
        while not self.is_closed and time.monotonic() - last_time < SILENT_TIME:
            if connection.poll(BEAT_TIME):
                message = connection.recv_bytes()
                last_time = time.monotonic()
                if message[:1] == FAILED:
                    return
                if len(message) > 1 and not self.is_closed:
                    self.on_sound(message[1:])
