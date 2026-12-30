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
The :mod:`~openlp.core.lib.videostill` module makes a picture of a video, to show it where the video itself cannot be
played: in the pictures of the themes and in the previews.
"""
import hashlib
import logging

from PySide6 import QtCore, QtGui
from PySide6.QtMultimedia import QMediaPlayer, QVideoSink

from openlp.core.common.applocation import AppLocation
from openlp.core.common.path import create_paths

log = logging.getLogger(__name__)

# Videos often start with a fade from black
START_POSITION = 1000
MIN_BRIGHTNESS = 24
MAX_FRAMES = 60
TIMEOUT = 6000
STILL_WIDTH = 1280
_makers = {}


def _get_still_path(video_path):
    """
    Get where the picture of a video is stored. It is another one when the video changes.
    """
    status = video_path.stat()
    key = f'{video_path}|{status.st_size}|{status.st_mtime_ns}'
    name = hashlib.sha256(key.encode('utf-8', 'surrogatepass')).hexdigest()[:24]
    return AppLocation.get_directory(AppLocation.CacheDir) / 'videostills' / f'{name}.jpg'


def _get_brightness(image):
    """
    Get how bright a picture is, from 0 to 255
    """
    small = image.scaled(16, 9).convertToFormat(QtGui.QImage.Format.Format_Grayscale8)
    pixels = [small.pixelColor(x, y).lightness() for x in range(16) for y in range(9)]
    return sum(pixels) / len(pixels)


class VideoStillMaker(QtCore.QObject):
    """
    Plays the start of a video without showing it, until there is something to see
    """
    finished = QtCore.Signal(bool)

    def __init__(self, video_path, still_path):
        """
        :param video_path: The video
        :param still_path: The picture to write
        """
        super().__init__()
        self.still_path = still_path
        self.best_image = None
        self.best_brightness = -1
        self.frame_count = 0
        self.is_finished = False
        self.sink = QVideoSink(self)
        self.sink.videoFrameChanged.connect(self.on_frame, QtCore.Qt.ConnectionType.QueuedConnection)
        self.player = QMediaPlayer(self)
        self.player.setVideoSink(self.sink)
        self.player.mediaStatusChanged.connect(self.on_status_changed, QtCore.Qt.ConnectionType.QueuedConnection)
        self.timer = QtCore.QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.finish)
        self.timer.start(TIMEOUT)
        self.player.setSource(QtCore.QUrl.fromLocalFile(str(video_path)))

    @QtCore.Slot(QMediaPlayer.MediaStatus)
    def on_status_changed(self, status):
        """
        Start when the video is there
        """
        if self.is_finished:
            return
        if status == QMediaPlayer.MediaStatus.LoadedMedia:
            if self.player.isSeekable() and self.player.duration() > 2 * START_POSITION:
                self.player.setPosition(START_POSITION)
            self.player.play()
        elif status in (QMediaPlayer.MediaStatus.EndOfMedia, QMediaPlayer.MediaStatus.InvalidMedia):
            self.finish()

    @QtCore.Slot('QVideoFrame')
    def on_frame(self, frame):
        """
        Keep the brightest picture
        """
        if self.is_finished or not frame.isValid():
            return
        image = frame.toImage()
        if image.isNull():
            return
        self.frame_count += 1
        brightness = _get_brightness(image)
        if brightness > self.best_brightness:
            self.best_image, self.best_brightness = image, brightness
        if brightness >= MIN_BRIGHTNESS or self.frame_count >= MAX_FRAMES:
            self.finish()

    @QtCore.Slot()
    def finish(self):
        """
        Write the picture
        """
        if self.is_finished:
            return
        self.is_finished = True
        self.timer.stop()
        self.player.stop()
        is_saved = False
        if self.best_image is not None:
            if self.best_image.width() > STILL_WIDTH:
                self.best_image = self.best_image.scaledToWidth(
                    STILL_WIDTH, QtCore.Qt.TransformationMode.SmoothTransformation)
            create_paths(self.still_path.parent)
            is_saved = self.best_image.save(str(self.still_path), 'jpg', 88)
        if not is_saved:
            log.warning('There is no picture of the video')
        self.finished.emit(is_saved)


def get_video_still(video_path):
    """
    Get the picture of a video, if it has been made already

    :param video_path: The video
    :return: The path of the picture, or None
    """
    try:
        path = _get_still_path(video_path)
    except (AttributeError, OSError):
        return None
    return path if path.is_file() else None


def request_video_still(video_path, callback=None):
    """
    Make the picture of a video in the background

    :param video_path: The video
    :param callback: Called when the picture is there. It is not called when there is none.
    """
    try:
        still_path = _get_still_path(video_path)
    except (AttributeError, OSError):
        return
    maker, callbacks = _makers.get(still_path, (None, []))
    if callback:
        callbacks.append(callback)
    if maker:
        return
    maker = VideoStillMaker(video_path, still_path)
    _makers[still_path] = (maker, callbacks)

    def on_finished(is_saved):
        _makers.pop(still_path, None)
        maker.deleteLater()
        if is_saved:
            for function in callbacks:
                function()
    maker.finished.connect(on_finished, QtCore.Qt.ConnectionType.QueuedConnection)


def make_video_still(video_path):
    """
    Make the picture of a video, and wait for it

    :param video_path: The video
    :return: The path of the picture, or None
    """
    if get_video_still(video_path) is None:
        try:
            still_path = _get_still_path(video_path)
        except (AttributeError, OSError):
            return None
        request_video_still(video_path)
        loop = QtCore.QEventLoop()
        if still_path in _makers:
            _makers[still_path][0].finished.connect(loop.quit, QtCore.Qt.ConnectionType.QueuedConnection)
            loop.exec(QtCore.QEventLoop.ProcessEventsFlag.ExcludeUserInputEvents)
    return get_video_still(video_path)
