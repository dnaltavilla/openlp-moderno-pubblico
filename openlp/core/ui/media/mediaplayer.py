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
The :mod:`~openlp.core.ui.media.mediaplayer` module for media playing.
"""
import logging
import os
from pathlib import Path

import PySide6
from PySide6 import QtCore, QtWidgets
from PySide6.QtMultimedia import QAudioInput, QAudioOutput, QCamera, QMediaDevices, QMediaCaptureSession, QMediaPlayer
from PySide6.QtMultimediaWidgets import QVideoWidget
from PySide6.QtCore import QUrl

from openlp.core.common.i18n import translate
from openlp.core.common.mixins import LogMixin
from openlp.core.common.platform import is_win
from openlp.core.common.registry import Registry
from openlp.core.display.window import DisplayWindow
from openlp.core.lib import ndi
from openlp.core.ui.slidecontroller import SlideController
from openlp.core.ui.media.mediabase import MediaBase
from openlp.core.ui.media import MediaType
from openlp.core.ui.media.streams import DelayedAudio, NdiPlayer, find_device, get_audio_delay, get_devices, \
    prepare_network_url

log = logging.getLogger(__name__)

# How long to wait before an interrupted stream is opened again, in milliseconds
RECONNECT_DELAY = 2000

# A workaround for https://bugreports.qt.io/browse/PYSIDE-2935
if is_win():
    os.add_dll_directory(str(Path(PySide6.__file__).resolve().parent))


class MediaPlayer(MediaBase, LogMixin):
    """
    A specialised version of the MediaPlayer class, which provides an media player for media when the main media class
    is also in use.
    """

    def __init__(self, parent=None):
        """
        Constructor
        """
        super(MediaPlayer, self).__init__(parent, "qt6")
        self.parent = parent
        self.device_video_input = None
        self.device_audio_input = None
        self.delayed_audio = None
        self.ndi_player = None
        self.missing_devices = []
        # Whether the user wants the current stream to play, even if it is interrupted
        self.is_stream_wanted = False
        self.is_reconnecting = False
        self.reconnect_timer = QtCore.QTimer()

    def setup(self, controller: SlideController, display: DisplayWindow) -> None:
        """
        Set up an media and audio player and bind it to a controller and display

        :param controller: The controller where the media is
        :param display: The display where the media is.
        :return:
        """
        if controller.is_live:
            controller.media_widget = QtWidgets.QWidget(controller)
            controller.media_widget.setWindowFlags(
                QtCore.Qt.WindowType.FramelessWindowHint
                | QtCore.Qt.WindowType.Tool
                | QtCore.Qt.WindowType.WindowStaysOnTopHint)
            controller.media_widget.setAttribute(QtCore.Qt.WidgetAttribute.WA_X11NetWmWindowTypeDialog)
        else:
            controller.media_widget = QtWidgets.QWidget(display)
        self.media_player = QMediaPlayer(None)
        self.audio_output = QAudioOutput()
        if controller.is_live:
            audio_out_set = self.settings.value('media/live audio out')
        else:
            audio_out_set = self.settings.value('media/preview audio out')
        if audio_out_set:
            for au_dev in QMediaDevices().audioOutputs():
                if audio_out_set == au_dev.description():
                    self.audio_output.setDevice(au_dev)
                    break
        self.media_player.setAudioOutput(self.audio_output)
        self.video_widget = QVideoWidget()
        layout = QtWidgets.QVBoxLayout(controller.media_widget)
        layout.addWidget(self.video_widget)
        layout.setContentsMargins(0, 0, 0, 0)
        self.controller = controller
        self.display = display
        self.media_player.positionChanged.connect(self.position_changed_event)
        self.media_player.mediaStatusChanged.connect(self.media_status_changed_event)
        # device stream objects. setVideoOutput is called when loading stream, video_widget can't be used by both
        # QMediaCaptureSession and QMediaPlayer
        self.media_capture_session = QMediaCaptureSession()
        self.media_capture_session.setAudioOutput(self.audio_output)
        self.media_devices = QMediaDevices()
        self.media_devices.videoInputsChanged.connect(self.devices_changed_event)
        self.media_devices.audioInputsChanged.connect(self.devices_changed_event)
        self.media_player.errorOccurred.connect(self.player_error_event)
        self.reconnect_timer.setSingleShot(True)
        self.reconnect_timer.setInterval(RECONNECT_DELAY)
        self.reconnect_timer.timeout.connect(self.reconnect_stream)
        self.set_visible(False)  # Hide player till needed

    def media_status_changed_event(self, event):
        """
        Handle the end of Media event and update UI
        """
        if self.controller.media_play_item.media_type == MediaType.Dual:
            return
        if event == QMediaPlayer.MediaStatus.EndOfMedia:
            if self.controller.is_live:
                Registry().get("media_controller").live_media_status_changed.emit()
            else:
                Registry().get("media_controller").preview_media_status_changed.emit()
        if event == QMediaPlayer.MediaStatus.LoadedMedia:
            if self.is_reconnecting:
                self.is_reconnecting = False
                self._show_stream_message(translate('OpenLP.MediaPlayer', 'The stream is connected again.'))
            if self.controller.is_live:
                Registry().get("media_controller").live_media_loaded.emit()
            else:
                Registry().get("media_controller").preview_media_loaded.emit()

    def position_changed_event(self, position) -> None:
        """
        Media callback for position changed event.  Saves position and calls UI updates.
        :param event: The media position has changed
        :return: None
        """
        if self.controller.media_play_item.media_type == MediaType.Dual:
            return
        self.controller.media_play_item.timer = position
        if self.controller.is_live:
            Registry().get("media_controller").live_media_tick.emit()
        else:
            Registry().get("media_controller").preview_media_tick.emit()

    def toggle_loop(self, loop_required: bool) -> None:
        """
        Switch the loop toggle setting

        :param loop_required: Do I need to loop
        """
        if loop_required:
            self.media_player.setLoops(QMediaPlayer.Loops.Infinite)
        else:
            self.media_player.setLoops(QMediaPlayer.Loops.Once)

    def load(self) -> bool:
        """
        Load a media file into the player

        :return:  Success or Failure
        """
        self.log_debug("load external media stream in Media Player")
        if self.controller.media_play_item.media_file:
            self.media_capture_session.setVideoOutput(None)
            self.media_player.setAudioOutput(self.audio_output)
            self.media_player.setVideoOutput(self.video_widget)
            source = QUrl.fromLocalFile(str(self.controller.media_play_item.media_file))
            if self.media_player.source() == source:
                # Otherwise it would not be reported as loaded, for instance for two songs with the same background
                self.media_player.setSource(QUrl())
            self.media_player.setSource(source)
            return True
        return False

    def load_stream(self) -> bool:
        """
        Load a media stream into the player
        :return:  Success or Failure
        """
        self.log_debug("load stream  in Media Player")

        if self.controller.media_play_item.external_stream:
            mrl = self.controller.media_play_item.external_stream[0]
            if self.controller.media_play_item.media_type == MediaType.DeviceStream:
                self.media_player.setVideoOutput(None)
                self.media_capture_session.setVideoOutput(self.video_widget)
                self._connect_devices()
                # Later, because the controller decides after this whether to start
                QtCore.QTimer.singleShot(0, self._stream_loaded)
                return True
            elif self.controller.media_play_item.media_type == MediaType.NetworkStream:
                self.media_capture_session.setVideoOutput(None)
                self._release_devices()
                source_name = ndi.get_source_name(mrl)
                if source_name:
                    self.media_player.setVideoOutput(None)
                    self.ndi_player = NdiPlayer(source_name, self.video_widget.videoSink(), self.audio_output.device())
                    self.ndi_player.set_volume(self.audio_output.volume())
                    self.ndi_player.connected.connect(self.ndi_connected_event)
                    self.ndi_player.failed.connect(self.ndi_failed_event)
                    QtCore.QTimer.singleShot(0, self._stream_loaded)
                    return True
                self.media_player.setAudioOutput(self.audio_output)
                self.media_player.setVideoOutput(self.video_widget)
                self.media_player.setSource(prepare_network_url(mrl))
                return True
        return False

    def _stream_loaded(self) -> None:
        """
        QMediaPlayer tells when it is ready, but it does not play devices and NDI sources
        """
        if self.controller.is_live:
            Registry().get("media_controller").live_media_loaded.emit()
        else:
            Registry().get("media_controller").preview_media_loaded.emit()

    def _connect_devices(self) -> None:
        """
        Connect the camera and the microphone of the current stream. What is missing is reported, and connected as soon
        as it is plugged in.
        """
        self._release_devices()
        mrl, options = self.controller.media_play_item.external_stream
        video_name, audio_name = get_devices(mrl)
        video_device = find_device(QMediaDevices.videoInputs(), video_name)
        if video_device:
            self.device_video_input = QCamera(video_device)
            self.device_video_input.errorOccurred.connect(self.camera_error_event)
            self.media_capture_session.setCamera(self.device_video_input)
        audio_device = find_device(QMediaDevices.audioInputs(), audio_name)
        if audio_device:
            delay = get_audio_delay(options)
            if delay:
                self.delayed_audio = DelayedAudio(audio_device, self.audio_output.device(), delay)
                if self.delayed_audio.is_supported:
                    self.delayed_audio.set_volume(self.audio_output.volume())
                else:
                    self.log_warning('The devices have no audio format in common, so the audio cannot be delayed')
                    self.delayed_audio = None
            if not self.delayed_audio:
                self.device_audio_input = QAudioInput()
                self.device_audio_input.setDevice(audio_device)
                self.device_audio_input.setMuted(True)
                self.media_capture_session.setAudioInput(self.device_audio_input)
        self.missing_devices = [name for name, device in ((video_name, video_device), (audio_name, audio_device))
                                if name and not device]
        if self.missing_devices:
            self._show_stream_message(translate('OpenLP.MediaPlayer', 'Not found: {names}. It will be used as soon as '
                                                'it is connected.').format(names=', '.join(self.missing_devices)))

    def _release_devices(self) -> None:
        """
        Let go of the camera and of the microphone, so that nothing is recorded any more
        """
        if self.device_video_input:
            self.device_video_input.stop()
            self.media_capture_session.setCamera(None)
        if self.device_audio_input:
            self.device_audio_input.setMuted(True)
            self.media_capture_session.setAudioInput(None)
        if self.delayed_audio:
            self.delayed_audio.stop()
        if self.ndi_player:
            self.ndi_player.stop()
        self.device_video_input = None
        self.device_audio_input = None
        self.delayed_audio = None
        self.ndi_player = None
        self.missing_devices = []

    def _show_stream_message(self, message: str) -> None:
        """
        Tell the operator about a live stream. This must never be a message box, as the output may be live.
        """
        self.log_warning(message)
        main_window = Registry().get('main_window')
        if main_window:
            main_window.show_status_message(message)

    def _is_streaming(self, media_type: MediaType) -> bool:
        """
        Check if a stream of this type should be playing now
        """
        return self.is_stream_wanted and self.controller.media_play_item.media_type == media_type

    def devices_changed_event(self) -> None:
        """
        A device was connected or removed
        """
        if not self._is_streaming(MediaType.DeviceStream):
            return
        video_name, audio_name = get_devices(self.controller.media_play_item.external_stream[0])
        found = [name for name, devices in ((video_name, QMediaDevices.videoInputs()),
                                            (audio_name, QMediaDevices.audioInputs())) if find_device(devices, name)]
        wanted = [name for name in (video_name, audio_name) if name]
        if [name for name in wanted if name not in found] != self.missing_devices:
            self._connect_devices()
            self.play()
            if not self.missing_devices:
                self._show_stream_message(translate('OpenLP.MediaPlayer',
                                                    'All the devices of the stream are connected.'))

    def camera_error_event(self, error, message: str) -> None:
        """
        The camera stopped working, or another program is using it
        """
        if error != QCamera.Error.NoError:
            self._show_stream_message(translate('OpenLP.MediaPlayer', 'The camera does not work: {message}. Check that '
                                                'no other program is using it.').format(message=message))

    def ndi_connected_event(self, is_connected: bool) -> None:
        """
        The NDI source arrived, or it is gone. It comes back by itself.
        """
        if not self._is_streaming(MediaType.NetworkStream):
            return
        if is_connected:
            if self.is_reconnecting:
                self._show_stream_message(translate('OpenLP.MediaPlayer', 'The stream is connected again.'))
            self.is_reconnecting = False
        else:
            self.is_reconnecting = True
            self._show_stream_message(translate('OpenLP.MediaPlayer', 'The NDI source is not available, waiting for '
                                                'it...'))

    def ndi_failed_event(self, message: str) -> None:
        """
        NDI does not work at all
        """
        self._show_stream_message(translate('OpenLP.MediaPlayer', 'NDI cannot be used: {message}').format(
            message=message))

    def player_error_event(self, error, message: str) -> None:
        """
        Try again when a network stream is interrupted or not there yet
        """
        if error == QMediaPlayer.Error.NoError or not self._is_streaming(MediaType.NetworkStream):
            return
        if not self.reconnect_timer.isActive():
            self._show_stream_message(translate('OpenLP.MediaPlayer', 'The stream is interrupted, connecting again...'))
            self.is_reconnecting = True
            self.reconnect_timer.start()

    def reconnect_stream(self) -> None:
        """
        Open the network stream again
        """
        if self._is_streaming(MediaType.NetworkStream):
            # The same address is only opened again after another one
            self.media_player.setSource(QUrl())
            self.media_player.setSource(prepare_network_url(self.controller.media_play_item.external_stream[0]))
            self.media_player.play()

    def volume(self, vol: int) -> None:
        """
        Set the volume

        :param vol: The volume to be sets
        """
        super().volume(vol)
        if self.delayed_audio:
            self.delayed_audio.set_volume(vol / 100)
        if self.ndi_player:
            self.ndi_player.set_volume(vol / 100)

    def reset(self) -> None:
        """
        Reset the player, including the devices it may be using
        """
        self.is_stream_wanted = False
        self.is_reconnecting = False
        self.reconnect_timer.stop()
        self._release_devices()
        super().reset()

    def play(self) -> None:
        """
        Play the current loaded audio item
        :return:
        """
        self.is_stream_wanted = True
        if self.controller.media_play_item.media_type == MediaType.DeviceStream:
            if self.device_video_input:
                self.device_video_input.start()
            if self.device_audio_input:
                self.device_audio_input.setMuted(False)
            if self.delayed_audio:
                self.delayed_audio.start()
        elif self.ndi_player:
            self.ndi_player.start()
        else:
            self.media_player.play()
        # TODO handle variable start times for first play

    def pause(self) -> None:
        """
        Pause the current item

        :param controller: The controller which is managing the display
        :return:
        """
        self.is_stream_wanted = False
        self.reconnect_timer.stop()
        if self.controller.media_play_item.media_type == MediaType.DeviceStream:
            if self.device_video_input:
                self.device_video_input.stop()
            if self.device_audio_input:
                self.device_audio_input.setMuted(True)
            if self.delayed_audio:
                self.delayed_audio.stop()
        elif self.ndi_player:
            self.ndi_player.stop()
        else:
            self.media_player.pause()

    def stop(self) -> None:
        """
        Stop the current item

        :param controller: The controller where the media is
        :return:
        """
        self.is_stream_wanted = False
        self.reconnect_timer.stop()
        if self.controller.media_play_item.media_type == MediaType.DeviceStream:
            if self.device_video_input:
                self.device_video_input.stop()
            if self.device_audio_input:
                self.device_audio_input.setMuted(True)
            if self.delayed_audio:
                self.delayed_audio.stop()
        elif self.ndi_player:
            self.ndi_player.stop()
        else:
            self.media_player.stop()

    def duration(self) -> int:
        """
        Obtain the duration of the playing
        """
        return self.media_player.duration()
