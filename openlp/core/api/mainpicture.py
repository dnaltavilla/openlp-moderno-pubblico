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
The :mod:`~openlp.core.api.mainpicture` module makes the pictures for the page which shows what the audience sees. It
only does something while somebody looks at the page, and most of the work is done in another thread, so that the screen
of the audience and the user interface do not have to wait for it.
"""
import logging
import threading
from concurrent.futures import Future, ThreadPoolExecutor, wait
from queue import SimpleQueue

from PySide6 import QtCore, QtGui

from openlp.core.common.mixins import RegistryProperties
from openlp.core.common.platform import is_win
from openlp.core.common.registry import Registry
from openlp.core.lib.windowpicture import get_window_image
from openlp.core.ui import HideMode

log = logging.getLogger(__name__)

SIZE = QtCore.QSize(1280, 720)
QUALITY = 78
# The time between two pictures in milliseconds: while something moves, when a widget has to be drawn in the thread of
# the user interface, and when nothing moves
FAST, MEDIUM, SLOW = 33, 100, 250
# A picture of a window needs longer than that, so the next one begins as soon as the last one is there. When nothing
# moves the thread sleeps longer, but another program can change its window at any time.
WINDOW, WINDOW_IDLE = 8, 80
# After so many equal pictures nothing moves any more
MOST_EQUAL = 15
# How long the words can still move after a change, in milliseconds
CHANGE_TIME = 1500


class LastingThread:
    """
    A thread which does one job after the other and never ends.

    To get the picture of a video Qt gives the thread its own access to the graphics card. When such a thread ends while
    the window of the video is closed, the driver waits for ever, and with it the whole program. Without a job the
    thread sleeps, and it does not keep the program from ending.
    """
    def __init__(self, name):
        """
        :param name: The name of the thread
        """
        self.jobs = SimpleQueue()
        threading.Thread(target=self._run, name=name, daemon=True).start()

    def submit(self, function, *args):
        """
        Do something in the thread

        :return: A Future with the result
        """
        future = Future()
        self.jobs.put((future, function, args))
        return future

    def _run(self):
        """
        Do the jobs
        """
        while True:
            future, function, args = self.jobs.get()
            try:
                future.set_result(function(*args))
            except BaseException as error:
                future.set_exception(error)
            # A picture needs much memory, so do not keep it until the next job
            del future, function, args


def fit_picture(image):
    """
    Make a picture small enough for the network
    """
    if image.width() > SIZE.width() or image.height() > SIZE.height():
        return image.scaled(SIZE, QtCore.Qt.AspectRatioMode.KeepAspectRatio,
                            QtCore.Qt.TransformationMode.SmoothTransformation)
    return image


def get_fitting_size(width, height):
    """
    Get the size of a picture which is not larger than what is sent
    """
    size = QtCore.QSize(max(1, width), max(1, height))
    if size.width() > SIZE.width() or size.height() > SIZE.height():
        size.scale(SIZE, QtCore.Qt.AspectRatioMode.KeepAspectRatio)
    return max(1, size.width()), max(1, size.height())


def compose(video, words, size):
    """
    Put the words in front of a video, as on the screen

    :param QtMultimedia.QVideoFrame | None video: The picture of the video
    :param QtGui.QImage | None words: What is in front of it, which can be transparent
    :param QtCore.QSize size: The size of the screen
    :return: A QImage
    """
    image = QtGui.QImage(*get_fitting_size(size.width(), size.height()), QtGui.QImage.Format.Format_RGB32)
    image.fill(QtCore.Qt.GlobalColor.black)
    painter = QtGui.QPainter(image)
    painter.setRenderHint(QtGui.QPainter.RenderHint.SmoothPixmapTransform)
    if video is not None:
        picture = video.toImage()
        if not picture.isNull():
            size = picture.size().scaled(image.size(), QtCore.Qt.AspectRatioMode.KeepAspectRatio)
            place = QtCore.QRect(QtCore.QPoint(), size)
            place.moveCenter(image.rect().center())
            painter.drawImage(place, picture)
    if words is not None:
        painter.drawImage(image.rect(), words)
    painter.end()
    return image


class MainPicture(QtCore.QObject, RegistryProperties):
    """
    Takes the pictures while somebody wants to see them
    """
    # How many pages show it. This comes from the thread of the server.
    viewers_changed = QtCore.Signal(int)

    def __init__(self):
        """
        Constructor. Everything else is only made when it is needed.
        """
        super().__init__()
        self.send = None
        self.timer = None
        # One thread takes the picture while the other one still makes the file of the last one
        self.thread_pool = None
        self.lasting_thread = None
        self.writer = None
        self.job = None
        self.writing = None
        self.is_connected = False
        # The window of which a thread takes one picture after the other, without waiting for the user interface
        self.watched = None
        self.wake_event = threading.Event()
        self.viewers_changed.connect(self.on_viewers_changed)

    def start(self, send):
        """
        The server is there

        :param send: The function which gives a JPEG file to the pages
        """
        self.send = send

    def stop(self):
        """
        The server ends
        """
        self.on_viewers_changed(0)
        self.send = None

    @QtCore.Slot(int)
    def on_viewers_changed(self, count):
        """
        Only work while somebody looks
        """
        if not count:
            self.watched = None
            self.wake_event.set()
            if self.timer:
                self.timer.stop()
                for display in self.live_controller.displays:
                    if display.is_display:
                        display.set_unseen(False)
            if self.thread_pool:
                self.writer.shutdown(wait=False)
                self.thread_pool = self.writer = self.job = self.writing = None
            return
        if not self.send:
            return
        if not self.timer:
            self.timer = QtCore.QTimer(self, timerType=QtCore.Qt.TimerType.PreciseTimer)
            self.timer.timeout.connect(self.take_picture)
        if not self.is_connected:
            self.is_connected = True
            self.live_controller.slidecontroller_changed.connect(self.on_changed)
        if not self.thread_pool:
            self.lasting_thread = self.lasting_thread or LastingThread('main_picture')
            self.thread_pool = self.lasting_thread
            self.writer = ThreadPoolExecutor(1, 'main_picture_file')
        self.last_pixels = None
        self.last_video = None
        self.equal_count = 0
        self.words = None
        self.words_time = QtCore.QElapsedTimer()
        self.change_time = QtCore.QElapsedTimer()
        self.on_changed()

    @QtCore.Slot()
    def on_changed(self):
        """
        Something else is live, or it is hidden
        """
        if self.thread_pool:
            self.equal_count = 0
            self.words = None
            self.last_video = None
            self.change_time.start()
            self.wake()
            # What was visible until now can be private, so this does not wait
            self.take_picture()
            self.timer.start(FAST)

    def wake(self):
        """
        Something is going to change, so look at the window at once. This can be called from every thread.
        """
        self.equal_count = 0
        self.wake_event.set()

    @QtCore.Slot()
    def take_picture(self):
        """
        Begin with the next picture, unless the last one is not ready yet
        """
        if not self.thread_pool or self.job and not self.job.done() and not self.watched:
            return
        try:
            source, interval = self.get_source()
        except Exception:
            log.exception('Unable to find out what the audience sees')
            self.timer.start(SLOW)
            return
        window = getattr(source, 'window', None)
        if self.watched:
            if window != self.watched:
                # The next picture comes from somewhere else, as soon as the thread is ready
                self.watched = None
                self.wake_event.set()
                self.timer.start(WINDOW)
            return
        if window:
            self.watched = window
            self.job = self.thread_pool.submit(self.watch_window, source, self.send, self.writer)
            self.timer.start(MEDIUM)
            return
        if source:
            self.job = self.thread_pool.submit(self.make_picture, source, self.send, self.writer)
        else:
            self.equal_count += 1
        interval = max(interval, SLOW) if self.equal_count > MOST_EQUAL else interval
        if self.timer.interval() != interval:
            self.timer.start(interval)

    def watch_window(self, source, send, writer):
        """
        Take pictures of a window until something else is shown. This runs in another thread, so that the presenter sees
        what the audience sees also while the user interface waits for the other program.

        :param source: The function which gets the picture
        :param send: The function which sends it
        :param writer: The thread which makes the file
        """
        while self.watched == source.window:
            self.wake_event.clear()
            self.make_picture(source, send, writer)
            self.wake_event.wait((WINDOW if self.equal_count <= MOST_EQUAL else WINDOW_IDLE) / 1000)

    def make_picture(self, source, send, writer):
        """
        Make the JPEG file and send it, if it is different from the last one. This runs in another thread.

        :param source: The function which gets the picture
        :param send: The function which sends it
        :param writer: The thread which makes the file
        """
        try:
            image = source()
            if image is None or image.isNull():
                self.equal_count += 1
                return
            image = fit_picture(image)
            # A video tells by itself when it has a new picture
            pixels = self.last_video or hash(bytes(image.constBits()))
            if pixels == self.last_pixels:
                self.equal_count += 1
                return
            self.last_pixels = pixels
            self.equal_count = 0
            if self.writing:
                # Not faster than the files can be made
                wait([self.writing])
            self.writing = writer.submit(self.write_picture, image, send)
        except Exception as error:
            # When the last page is closed the other thread can already be gone
            if not isinstance(error, RuntimeError) or self.thread_pool:
                log.exception('Unable to make a picture of the screen')

    @staticmethod
    def write_picture(image, send):
        """
        Make the JPEG file and send it. This runs in a thread of its own.
        """
        try:
            data = QtCore.QByteArray()
            buffer = QtCore.QBuffer(data)
            buffer.open(QtCore.QIODevice.OpenModeFlag.WriteOnly)
            image.save(buffer, 'JPG', QUALITY)
            send(data.data())
        except Exception:
            log.exception('Unable to send a picture of the screen')

    def get_source(self):
        """
        Find out where the picture comes from. It is never a picture of the screen, on which there could be messages or
        other windows: only the windows of the presentation are used, also when something is in front of them.

        :return: A function for the other thread, or None if it is still the same picture, and the time until the next
            picture
        """
        live = self.live_controller
        item = live.service_item
        display = next((display for display in live.displays if display.is_display), None)
        if live.get_hide_mode() in (HideMode.Blank, HideMode.Screen) or not display:
            # The desktop is private
            size = display.size() if display else SIZE
            return lambda: compose(None, None, size), SLOW
        # With only one monitor there may be no screen for the audience
        display.set_unseen(True, live.get_hide_mode())
        is_other_program = bool(item) and item.is_command() and not item.is_media()
        if is_other_program:
            window = self.get_window(item)
            if window:
                def get_picture():
                    image = get_window_image(window)
                    return live.zoom.crop(image) if image is not None and item.name == 'presentations' else image

                get_picture.window = (item.unique_identifier, window)
                return get_picture, WINDOW
            picture = live._capture_maindisplay()
            image = picture.toImage() if picture else None
            return lambda: image, MEDIUM
        video = None
        if item and (item.is_media() or item.requires_media()) and live.media_player:
            frame = live.media_player.video_widget.videoSink().videoFrame()
            video = frame if frame.isValid() else None
        words = None if video and item.is_media() else self.get_words(display)
        size = display.size()
        if video and video.startTime() > 0:
            # Most videos have less pictures than are asked for, and a paused one has always the same
            picture = (video.startTime(), id(words))
            if picture == self.last_video:
                return None, FAST
            self.last_video = picture
        return lambda: compose(video, words, size), FAST if video else MEDIUM

    @staticmethod
    def get_window(item):
        """
        Get the window in which another program or a device is shown. Windows can take its picture in every thread.

        :param item: What is live
        :return: The handle, or None if the picture has to be made in another way
        """
        if not is_win():
            return None
        if item.name == 'presentations':
            return next(filter(None, Registry().execute('presentations_window')), None)
        form = Registry().get('screen_share_form') if item.name == 'screenshare' else None
        window = form.window if form else None
        return int(window.winId()) if window and window.isVisible() else None

    def get_words(self, display):
        """
        Draw the page with the words. This has to be done in the thread of the user interface, so it is only done again
        when something can have changed.
        """
        is_moving = self.change_time.elapsed() < CHANGE_TIME
        if self.words is None or self.words_time.elapsed() > (MEDIUM - 10 if is_moving else 1000):
            pixmap = QtGui.QPixmap(display.size() * display.devicePixelRatio())
            pixmap.setDevicePixelRatio(display.devicePixelRatio())
            pixmap.fill(QtCore.Qt.GlobalColor.transparent)
            display.render(pixmap, QtCore.QPoint(), QtGui.QRegion(), display.RenderFlag.DrawChildren)
            self.words = pixmap.toImage()
            self.words.setDevicePixelRatio(1)
            self.words_time.start()
        return self.words


# There is only one screen for the audience
main_picture = MainPicture()
