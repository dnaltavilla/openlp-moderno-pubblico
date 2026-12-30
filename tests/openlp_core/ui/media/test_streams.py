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
Test the live streams
"""
from unittest.mock import MagicMock, patch

import pytest
from PySide6 import QtTest
from PySide6.QtMultimedia import QCamera, QMediaPlayer

from openlp.core.common.registry import Registry
from openlp.core.ui.media import MediaType
from openlp.core.ui.media.mediaplayer import MediaPlayer
from openlp.core.ui.media.streams import DelayBuffer, find_device, get_audio_delay, get_devices, prepare_network_url

PLAYER = 'openlp.core.ui.media.mediaplayer'


@pytest.mark.parametrize('mrl, expected', [
    ('qt6video=Cam;qt6audio=Mic (A; B)', ('Cam', 'Mic (A; B)')), ('qt6video=;qt6audio=Mic', ('', 'Mic')),
    ('qt6video=Cam;qt6audio=', ('Cam', '')), ('', ('', '')), (None, ('', '')), ('v4l2:///dev/video0', ('', ''))])
def test_get_devices(mrl: str, expected: tuple):
    """Test reading the names of the devices"""
    assert get_devices(mrl) == expected


@pytest.mark.parametrize('options, expected', [('', 0), ('audiodelay=120', 120), ('audiodelay=99999', 5000),
                                               ('audiodelay=x', 0), (None, 0)])
def test_get_audio_delay(options: str, expected: int):
    """Test reading the delay"""
    assert get_audio_delay(options) == expected


@pytest.mark.parametrize('mrl, expected', [
    ('udp://127.0.0.1:5004', 'udp://127.0.0.1:5004?timeout=3000000'),
    (' udp://@:1234?timeout=1 ', 'udp://@:1234?timeout=1'), ('rtsp://a/b?c=d', 'rtsp://a/b?c=d')])
def test_prepare_network_url(mrl: str, expected: str):
    """Test that only UDP streams get a timeout"""
    assert prepare_network_url(mrl).toString() == expected


def test_delay_buffer():
    """Test that the audio comes out later, whole, and never too late"""
    # GIVEN: 100 ms of delay at 1000 samples of 4 bytes per second
    buffer = DelayBuffer(4000, 4, 100)
    # THEN: First there is silence, then the audio in the same order
    buffer.push(b'abcdefgh')
    assert buffer.pull(402) == bytes(400)
    assert buffer.pull(7) == b'abcd'
    assert buffer.pull(100) == b'efgh'
    assert buffer.pull(100) == b''
    # WHEN: The output is much slower than the input, THEN only the wanted delay is left
    buffer.push(bytes(4000) + b'last')
    assert len(buffer.data) == 400
    assert buffer.data.endswith(b'last')


@pytest.fixture()
def player(registry: Registry):
    """A player with everything of Qt mocked"""
    registry.register('main_window', MagicMock())
    registry.register('media_controller', MagicMock())
    player = MediaPlayer()
    player.controller = MagicMock()
    player.audio_output = MagicMock()
    player.media_player = MagicMock()
    player.media_capture_session = MagicMock()
    player.video_widget = MagicMock()
    player.reconnect_timer = MagicMock(**{'isActive.return_value': False})
    return player


def get_messages():
    """What the operator was told"""
    return [call.args[0] for call in Registry().get('main_window').show_status_message.call_args_list]


def make_device(name):
    """A camera or a microphone"""
    return MagicMock(**{'description.return_value': name})


def test_find_device():
    """Test finding a device by its name"""
    device = make_device('Cam')
    assert find_device([make_device('Other'), device], 'Cam') is device
    assert find_device([device], '') is None


@patch(f'{PLAYER}.QAudioInput')
@patch(f'{PLAYER}.QCamera')
@patch(f'{PLAYER}.QMediaDevices')
def test_device_stream(mocked_devices: MagicMock, mocked_camera: MagicMock, mocked_audio: MagicMock,
                       player: MediaPlayer):
    """Test the life of a device stream: missing, connected, removed, closed"""
    # GIVEN: A stream whose microphone is not there
    mocked_camera.Error = QCamera.Error
    mocked_devices.videoInputs.return_value = [make_device('Cam')]
    mocked_devices.audioInputs.return_value = []
    player.controller.media_play_item.media_type = MediaType.DeviceStream
    player.controller.media_play_item.external_stream = ('qt6video=Cam;qt6audio=Mic', '')

    # WHEN: It is played, THEN the camera works and the operator knows about the microphone
    assert player.load_stream() is True
    # The controller starts it when it is told that it is ready
    player.controller.is_live = True
    QtTest.QTest.qWait(1)
    Registry().get('media_controller').live_media_loaded.emit.assert_called_once()
    player.play()
    mocked_camera.return_value.start.assert_called_once()
    assert 'Mic' in get_messages()[-1]

    # WHEN: Something else changes, THEN nothing is restarted
    mocked_devices.videoInputs.return_value = [make_device('Cam'), make_device('Other')]
    player.devices_changed_event()
    assert mocked_camera.call_count == 1

    # WHEN: The microphone is connected, THEN it is used
    mocked_devices.audioInputs.return_value = [make_device('Mic')]
    player.devices_changed_event()
    mocked_audio.return_value.setMuted.assert_called_with(False)
    assert 'All the devices' in get_messages()[-1]

    # WHEN: The camera is removed, THEN the operator knows
    mocked_devices.videoInputs.return_value = []
    player.devices_changed_event()
    assert 'Cam' in get_messages()[-1]

    # WHEN: The stream is closed, THEN nobody is listening any more, and changes do not start it again
    player.reset()
    mocked_audio.return_value.setMuted.assert_called_with(True)
    player.media_capture_session.setAudioInput.assert_called_with(None)
    mocked_devices.videoInputs.return_value = [make_device('Cam')]
    count = mocked_camera.call_count
    player.devices_changed_event()
    assert mocked_camera.call_count == count


def test_network_stream_reconnects(player: MediaPlayer):
    """Test that an interrupted stream is opened again until it is closed"""
    player.controller.media_play_item.media_type = MediaType.NetworkStream
    player.controller.media_play_item.external_stream = ('udp://127.0.0.1:5004', '')
    player.load_stream()
    player.play()
    # FFmpeg repeats the same error many times
    player.player_error_event(QMediaPlayer.Error.ResourceError, 'Demuxing failed')
    player.reconnect_timer.isActive.return_value = True
    player.player_error_event(QMediaPlayer.Error.ResourceError, 'Demuxing failed')
    player.reconnect_timer.start.assert_called_once()
    player.reconnect_stream()
    assert player.media_player.play.call_count == 2
    with patch.object(Registry(), 'get', return_value=MagicMock()):
        player.media_status_changed_event(QMediaPlayer.MediaStatus.LoadedMedia)
    assert player.is_reconnecting is False
    player.reset()
    player.reconnect_stream()
    assert player.media_player.play.call_count == 2


def test_errors_of_files_do_not_reconnect(player: MediaPlayer):
    """Test that a broken file is not opened again and again"""
    player.controller.media_play_item.media_type = MediaType.Video
    player.is_stream_wanted = True
    player.player_error_event(QMediaPlayer.Error.FormatError, '')
    player.reconnect_timer.start.assert_not_called()
