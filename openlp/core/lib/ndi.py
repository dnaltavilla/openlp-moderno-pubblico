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
The :mod:`~openlp.core.lib.ndi` module sends and receives video over the local network with NDI, through the cyndilib
package. This is the only module which knows about the package, and it is only loaded when NDI is used, as it is big.

Pictures are sent by calling the library itself. The library sometimes never comes back when a source is closed just
after a receiver has left it, e.g. because OBS was closed. The package keeps all of Python waiting during that call, so
OpenLP would freeze in the middle of a service.

NDI is a registered trademark of Vizrt NDI AB, see https://ndi.video
"""
import array
import ctypes
import logging
import os
import sys
import threading
import time
from pathlib import Path

from PySide6 import QtCore, QtGui, QtMultimedia

from openlp.core.threading import ThreadWorker

log = logging.getLogger(__name__)

URL_SCHEME = 'ndi'
SAMPLE_RATE = 48000
CHANNELS = 2
# How long the audio of one step is, in seconds
STEP = 0.01
# When a source does not send any picture for this time it is considered interrupted, in seconds
TIMEOUT = 3

# The number of Windows for a process which goes before the others
HIGH_PRIORITY_CLASS = 0x80
# How long to wait for a source which is closed, in seconds
CLOSE_TIME = 1

_library = {'is_loaded': False, 'error': ''}
# The calls which close a source and have not come back in time
_stuck = []
_finder_lock = threading.Lock()


class _SendCreate(ctypes.Structure):
    """
    NDIlib_send_create_t
    """
    _fields_ = [('name', ctypes.c_char_p), ('groups', ctypes.c_char_p), ('clock_video', ctypes.c_bool),
                ('clock_audio', ctypes.c_bool)]


class _VideoFrame(ctypes.Structure):
    """
    NDIlib_video_frame_v2_t
    """
    _fields_ = [('width', ctypes.c_int), ('height', ctypes.c_int), ('four_cc', ctypes.c_uint32),
                ('rate_n', ctypes.c_int), ('rate_d', ctypes.c_int), ('aspect_ratio', ctypes.c_float),
                ('frame_format', ctypes.c_int), ('timecode', ctypes.c_int64), ('data', ctypes.c_void_p),
                ('stride', ctypes.c_int), ('metadata', ctypes.c_char_p), ('timestamp', ctypes.c_int64)]


BGRA = int.from_bytes(b'BGRA', 'little')
PROGRESSIVE = 1
# NDI makes the timecode by itself
SYNTHESIZE = 2 ** 63 - 1


def _get_functions(folder):
    """
    Get the functions of the library which send pictures. The package has loaded it already.

    :param folder: The folder of the package
    """
    pattern = 'Processing.NDI.Lib.x64.dll' if sys.platform == 'win32' else 'libndi*'
    folders = [folder, Path(getattr(sys, '_MEIPASS', folder))]
    # On Linux the library can be in another folder than its licence, whose name begins in the same way
    path = next((path for folder in folders for path in sorted(folder.rglob(pattern))
                 if path.is_file() and path.suffix != '.txt'), None)
    if path is None:
        raise FileNotFoundError(pattern)
    functions = ctypes.CDLL(str(path))
    for name, result, arguments in (
            ('NDIlib_send_create', ctypes.c_void_p, [ctypes.POINTER(_SendCreate)]),
            ('NDIlib_send_destroy', None, [ctypes.c_void_p]),
            ('NDIlib_send_send_video_v2', None, [ctypes.c_void_p, ctypes.POINTER(_VideoFrame)]),
            ('NDIlib_send_get_no_connections', ctypes.c_int, [ctypes.c_void_p, ctypes.c_uint32])):
        function = getattr(functions, name)
        function.restype, function.argtypes = result, arguments
    return functions


def load_library():
    """
    Load the NDI library

    :return: Whether it can be used. The reason why not is in :func:`get_error`.
    """
    if not _library['is_loaded']:
        try:
            import cyndilib.audio_frame
            import cyndilib.finder
            import cyndilib.receiver
            import cyndilib.video_frame
            import cyndilib.wrapper
            _library.update(module=cyndilib, functions=_get_functions(Path(cyndilib.__file__).parent), is_loaded=True,
                            error='')
        except Exception as error:
            # The library can also be there but refuse to start, e.g. with an old processor
            log.warning('NDI cannot be used: %s', error)
            _library['error'] = str(error)
    return _library['is_loaded']


def get_error():
    """
    Get why NDI cannot be used
    """
    return _library['error']


class NdiSender(object):
    """
    Sends pictures, with transparency, as an NDI source
    """
    def __init__(self, name, rate=30):
        """
        :param name: The name which the other programs see
        :param rate: How many pictures there are in a second when something moves
        """
        self.name = name
        self.rate = rate
        self.instance = None
        self.size = None

    def send(self, image):
        """
        Send a picture

        :param QtGui.QImage image: The picture. When the size changes the source is opened again.
        """
        size = (image.width(), image.height())
        if self.size != size:
            self.close()
            self.open(size)
        image = image.convertToFormat(QtGui.QImage.Format.Format_ARGB32)
        # The picture has to stay in the memory during the call, and this one does not come back earlier
        data = ctypes.addressof(ctypes.c_char.from_buffer(image.bits()))
        frame = _VideoFrame(
            width=image.width(), height=image.height(), four_cc=BGRA, rate_n=self.rate, rate_d=1, aspect_ratio=0,
            frame_format=PROGRESSIVE, timecode=SYNTHESIZE, stride=image.bytesPerLine(), data=data)
        _library['functions'].NDIlib_send_send_video_v2(self.instance, ctypes.byref(frame))

    def open(self, size):
        """
        Create the source

        :param size: The width and the height
        """
        # The speed is given by the display, not by NDI, which would block the user interface
        settings = _SendCreate(name=self.name.encode(), groups=None, clock_video=False, clock_audio=False)
        self.instance = _library['functions'].NDIlib_send_create(ctypes.byref(settings))
        if not self.instance:
            raise RuntimeError(f'NDI cannot create the source "{self.name}"')
        self.size = size

    def get_connections(self):
        """
        Get how many programs are receiving
        """
        return _library['functions'].NDIlib_send_get_no_connections(self.instance, 0) if self.instance else 0

    def close(self):
        """
        Remove the source from the network
        """
        instance, self.instance, self.size = self.instance, None, None
        if not instance:
            return
        thread = threading.Thread(target=_library['functions'].NDIlib_send_destroy, args=(instance,), daemon=True,
                                  name='NDI close')
        thread.start()
        thread.join(CLOSE_TIME)
        if thread.is_alive():
            log.warning('NDI does not close the source "%s", so OpenLP goes on without waiting', self.name)
            _stuck.append(thread)


def end_stuck_process(code):
    """
    End the process at once if the library is stuck. A call which never comes back would also keep the process from
    ending, and then OpenLP could not be started again. Otherwise this does nothing.

    :param code: The exit code
    """
    if any(thread.is_alive() for thread in _stuck):
        log.warning('NDI is stuck, so the process is ended at once')
        end_process(code)


def end_process(code):
    """
    End the process at once, without closing anything else than the log

    :param code: The exit code
    """
    logging.shutdown()
    if sys.platform == 'win32':
        # "os._exit" still waits for the libraries
        kernel = ctypes.windll.kernel32
        kernel.GetCurrentProcess.restype = ctypes.c_void_p
        kernel.TerminateProcess.argtypes = [ctypes.c_void_p, ctypes.c_uint]
        # On a busy computer the threads which work in the background would have to wait for their turn, even to end
        kernel.SetPriorityClass.argtypes = [ctypes.c_void_p, ctypes.c_uint]
        kernel.SetPriorityClass(kernel.GetCurrentProcess(), HIGH_PRIORITY_CLASS)
        kernel.TerminateProcess(kernel.GetCurrentProcess(), int(code or 0))
    os._exit(int(code or 0))


def find_sources(seconds=2):
    """
    Look for the NDI sources of the network. This blocks, so it is made for a thread.

    :param seconds: How long to wait, as the sources answer one by one
    :return: The names, sorted
    """
    if not load_library():
        return []
    with _finder_lock:
        finder = _library['module'].finder.Finder()
        finder.open()
        try:
            end = time.monotonic() + seconds
            while time.monotonic() < end:
                time.sleep(0.1)
            return sorted(finder.get_source_names())
        finally:
            finder.close()


class FindSourcesWorker(ThreadWorker):
    """
    Looks for sources without blocking the user interface
    """
    found = QtCore.Signal(list)

    def start(self):
        """
        Look for the sources
        """
        names = []
        try:
            names = find_sources()
        except Exception:
            log.exception('Unable to look for NDI sources')
        self.found.emit(names)
        self.quit.emit()


def create_url(source_name):
    """
    Get the address of a source, to save it like the other network streams
    """
    return f'{URL_SCHEME}://{bytes(QtCore.QUrl.toPercentEncoding(source_name)).decode()}'


def get_source_name(url):
    """
    Get the name of the source from its address, or an empty text when it is another kind of address
    """
    prefix = f'{URL_SCHEME}://'
    return QtCore.QUrl.fromPercentEncoding(url.strip()[len(prefix):].encode()) if \
        url.strip().lower().startswith(prefix) else ''


def to_int16(samples):
    """
    Convert the audio of NDI, which has all the samples of the first channel and then the others

    :param samples: The channels, each one with the samples from -1 to 1
    :return: The bytes with the samples of the channels alternated
    """
    result = array.array('h', bytes(2 * CHANNELS * len(samples[0])))
    for index in range(CHANNELS):
        channel = samples[min(index, len(samples) - 1)]
        result[index::CHANNELS] = array.array(
            'h', [int(max(-1.0, min(1.0, sample)) * 32767) for sample in channel.tolist()])
    return result.tobytes()


class ReceiveWorker(ThreadWorker):
    """
    Receives a source. The pictures go directly to the video sink, and the audio into a buffer.
    """
    # True when the first picture arrives, also after an interruption, and False when it is interrupted
    connected = QtCore.Signal(bool)
    failed = QtCore.Signal(str)

    def __init__(self, source_name, video_sink, audio_buffer):
        """
        :param source_name: The full name of the source
        :param QtMultimedia.QVideoSink video_sink: Where to show it
        :param audio_buffer: Where to put the audio, with a method ``push``
        """
        super().__init__()
        self.source_name = source_name
        self.video_sink = video_sink
        self.audio_buffer = audio_buffer
        self.is_stopped = False

    def start(self):
        """
        Receive until it is stopped
        """
        receiver = finder = None
        try:
            if not load_library():
                raise RuntimeError(get_error())
            finder = _library['module'].finder.Finder()
            finder.open()
            receiver = self.connect_to_source(finder)
            if receiver:
                self.receive(receiver, finder)
        except Exception as error:
            log.exception('Unable to receive %s', self.source_name)
            self.failed.emit(str(error))
        finally:
            if receiver:
                receiver.disconnect()
            if finder:
                finder.close()
        self.quit.emit()

    def connect_to_source(self, finder):
        """
        Wait until the source is there

        :return: The receiver, or None when it was stopped before
        """
        start = time.monotonic()
        is_told = False
        while not self.is_stopped:
            if self.source_name in finder.get_source_names():
                module = _library['module']
                receiver = module.receiver.Receiver(color_format=module.wrapper.RecvColorFormat.BGRX_BGRA,
                                                    bandwidth=module.wrapper.RecvBandwidth.highest)
                receiver.frame_sync.set_video_frame(module.video_frame.VideoFrameSync())
                receiver.frame_sync.set_audio_frame(module.audio_frame.AudioFrameSync())
                receiver.set_source(finder.get_source(self.source_name))
                return receiver
            if not is_told and time.monotonic() - start > TIMEOUT:
                is_told = True
                self.connected.emit(False)
            time.sleep(0.1)
        return None

    def receive(self, receiver, finder):
        """
        Pass on the pictures and the audio. NDI connects again by itself when the source comes back.
        """
        frame_sync = receiver.frame_sync
        last_timestamp = None
        last_time = start = time.monotonic()
        steps = 0
        is_connected = None
        samples = round(SAMPLE_RATE * STEP)
        while not self.is_stopped:
            frame_sync.capture_video()
            frame = frame_sync.video_frame
            timestamp = frame.get_timestamp_posix()
            now = time.monotonic()
            if frame.xres and timestamp != last_timestamp:
                last_timestamp, last_time = timestamp, now
                self.show_frame(frame)
                if not is_connected:
                    is_connected = True
                    self.connected.emit(True)
            elif is_connected is not False and now - last_time > TIMEOUT and not receiver.is_connected():
                is_connected = False
                self.connected.emit(False)
            frame_sync.capture_audio(samples)
            audio = frame_sync.audio_frame
            if is_connected and audio.num_samples and audio.sample_rate == SAMPLE_RATE:
                self.audio_buffer.push(to_int16(audio.get_array()))
            steps += 1
            delay = start + steps * STEP - time.monotonic()
            if delay > 0:
                time.sleep(delay)
            elif delay < -0.5:
                # The computer was suspended or too slow: do not try to recover the lost time
                start, steps = time.monotonic(), 0

    def show_frame(self, frame):
        """
        Show a picture
        """
        width, height = frame.get_resolution()
        # NDI uses the same memory for the next picture, and refuses to do it while somebody is looking at it
        with memoryview(frame) as view:
            shared_image = QtGui.QImage(view, width, height, frame.get_line_stride(), QtGui.QImage.Format.Format_RGB32)
            image = shared_image.copy()
            del shared_image
        if not self.is_stopped:
            self.video_sink.setVideoFrame(QtMultimedia.QVideoFrame(image))

    def stop(self):
        """
        Stop as soon as possible
        """
        self.is_stopped = True
