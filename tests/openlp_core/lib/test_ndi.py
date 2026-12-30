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
Test sending and receiving with NDI, without the library
"""
import array
import ctypes
import threading
import time
from unittest.mock import MagicMock, patch

import pytest
from PySide6 import QtGui

from openlp.core.lib import ndi


@pytest.fixture()
def library():
    """The library, but fake"""
    module = MagicMock()
    module.functions.NDIlib_send_create.side_effect = [11, 12, 13]
    with patch.dict(ndi._library, {'is_loaded': True, 'module': module, 'functions': module.functions, 'error': ''}):
        yield module


def test_missing_library():
    """Test that the reason is known when the library is not there"""
    with patch.dict(ndi._library, {'is_loaded': False, 'error': ''}), patch.dict('sys.modules', {'cyndilib': None}):
        assert ndi.load_library() is False
        assert 'cyndilib' in ndi.get_error()
        assert ndi.find_sources() == []


@pytest.mark.parametrize('name', ['DNA (OBS)', 'Città (Regia && 1/2?)', 'a%20b'])
def test_url(name: str):
    """Test that every name can be saved and read again"""
    url = ndi.create_url(name)
    assert '&&' not in url
    assert ndi.get_source_name(url) == name


def test_other_url():
    """Test the other addresses"""
    assert ndi.get_source_name('udp://127.0.0.1:5004') == ''


def test_to_int16():
    """Test that the channels are alternated, and one channel is used for both sides"""
    left = array.array('f', [0.0, 1.0, 2.0])
    right = array.array('f', [0.5, -1.0, 0.0])
    assert array.array('h', ndi.to_int16([left, right])).tolist() == [0, 16383, 32767, -32767, 32767, 0]
    assert array.array('h', ndi.to_int16([right])).tolist() == [16383, 16383, -32767, -32767, 0, 0]


def test_sender(library: MagicMock):
    """Test that the source is opened once, and again when the size changes"""
    # GIVEN: A picture, and what the library gets
    functions, sent = library.functions, []

    def receive(instance, pointer):
        frame = pointer._obj
        sent.append((instance, frame.width, frame.height, frame.stride, frame.rate_n,
                     ctypes.string_at(frame.data, 4)))
    functions.NDIlib_send_send_video_v2.side_effect = receive
    sender = ndi.NdiSender('Città', 25)
    assert sender.get_connections() == 0
    image = QtGui.QImage(64, 32, QtGui.QImage.Format.Format_ARGB32)
    image.fill(QtGui.QColor(1, 2, 3, 4))

    # WHEN: It is sent two times, and then with another size
    sender.send(image)
    sender.send(image)
    assert functions.NDIlib_send_create.call_count == 1
    settings = functions.NDIlib_send_create.call_args[0][0]._obj
    assert settings.name.decode() == 'Città' and not settings.clock_video
    sender.send(image.scaled(128, 64))

    # THEN: The first source is closed, and the bytes are the blue, green, red and alpha ones
    assert sent == [(11, 64, 32, 256, 25, bytes([3, 2, 1, 4]))] * 2 + [(12, 128, 64, 512, 25, bytes([3, 2, 1, 4]))]
    functions.NDIlib_send_destroy.assert_called_once_with(11)
    sender.close()
    sender.close()
    assert [call[0][0] for call in functions.NDIlib_send_destroy.call_args_list] == [11, 12]


def test_source_not_created(library: MagicMock):
    """Test that nothing is sent without a source"""
    library.functions.NDIlib_send_create.side_effect = [None]
    with pytest.raises(RuntimeError):
        ndi.NdiSender('Regia').send(QtGui.QImage(64, 32, QtGui.QImage.Format.Format_ARGB32))
    library.functions.NDIlib_send_send_video_v2.assert_not_called()


def test_library_does_not_come_back(library: MagicMock):
    """Test that OpenLP goes on, and can be closed, when the library is stuck while it closes a source"""
    # GIVEN: A source which is never closed
    is_released = threading.Event()
    library.functions.NDIlib_send_destroy.side_effect = lambda _: is_released.wait(20)
    sender = ndi.NdiSender('Regia')
    sender.open((64, 32))
    with patch.object(ndi, 'CLOSE_TIME', 0.05), patch.object(ndi, '_stuck', []), \
            patch.object(ndi, 'logging'), patch.object(ndi.os, '_exit') as mocked_exit, \
            patch.object(ndi.sys, 'platform', 'linux'):
        # WHEN: It is closed, and OpenLP too
        start = time.monotonic()
        sender.close()
        assert time.monotonic() - start < 5 and sender.instance is None
        ndi.end_stuck_process(3)

        # THEN: The process does not wait for the library
        mocked_exit.assert_called_once_with(3)
        is_released.set()
        ndi._stuck[0].join()
        mocked_exit.reset_mock()
        ndi.end_stuck_process(3)
        mocked_exit.assert_not_called()


def test_receive_missing_source(library: MagicMock):
    """Test that the user is told when the source does not appear, and that it can be stopped"""
    library.finder.Finder.return_value.get_source_names.return_value = ['Other']
    worker = ndi.ReceiveWorker('Camera', MagicMock(), MagicMock())
    states = []
    worker.connected.connect(lambda is_connected: (states.append(is_connected), worker.stop()))
    with patch.object(ndi, 'TIMEOUT', 0):
        worker.start()
    assert states == [False]
    library.receiver.Receiver.assert_not_called()
    library.finder.Finder.return_value.close.assert_called_once()


def test_receive_error(library: MagicMock):
    """Test that an error of the library is told"""
    library.finder.Finder.side_effect = RuntimeError('no network')
    worker = ndi.ReceiveWorker('Camera', MagicMock(), MagicMock())
    errors = []
    worker.failed.connect(errors.append)
    worker.start()
    assert errors == ['no network']
