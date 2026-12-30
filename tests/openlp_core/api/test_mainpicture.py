"""
Test the pictures of the screen for the web
"""
import threading
from unittest.mock import MagicMock, patch

import pytest
from PySide6 import QtCore, QtGui

from openlp.core.api.mainpicture import SIZE, MainPicture, compose, fit_picture, get_fitting_size
from openlp.core.common.registry import Registry
from openlp.core.ui import HideMode


@pytest.fixture
def live(registry):
    display = MagicMock(is_display=True)
    display.size.return_value = QtCore.QSize(1920, 1080)
    controller = MagicMock(displays=[display])
    controller.get_hide_mode.return_value = None
    Registry().register('live_controller', controller)
    return controller


def make_image(width, height, colour):
    image = QtGui.QImage(width, height, QtGui.QImage.Format.Format_RGB32)
    image.fill(QtGui.QColor(colour))
    return image


def test_size():
    """Pictures keep their shape, and small ones are not made larger"""
    assert get_fitting_size(1920, 1080) == (1280, 720)
    assert get_fitting_size(1024, 768) == (960, 720)
    assert get_fitting_size(640, 360) == (640, 360)
    assert fit_picture(make_image(1920, 1080, 'red')).size() == SIZE


def test_compose(qapp):
    """The words are in front of the video, whose edges are black"""
    # GIVEN: A square video and words which cover the left part
    video = MagicMock()
    video.toImage.return_value = make_image(100, 100, '#00ff00')
    words = QtGui.QImage(1280, 720, QtGui.QImage.Format.Format_ARGB32_Premultiplied)
    words.fill(QtCore.Qt.GlobalColor.transparent)
    painter = QtGui.QPainter(words)
    painter.fillRect(600, 0, 40, 720, QtGui.QColor('#ff0000'))
    painter.end()

    # WHEN: They are put together
    image = compose(video, words, QtCore.QSize(1920, 1080))

    # THEN: Everything is at its place
    assert [image.pixelColor(x, 360).name() for x in (10, 500, 620)] == ['#000000', '#00ff00', '#ff0000']


@pytest.mark.parametrize('hide_mode', [HideMode.Blank, HideMode.Screen])
def test_hidden_is_black(live, hide_mode):
    """Neither the item nor the desktop may be seen while the screen is hidden"""
    live.get_hide_mode.return_value = hide_mode
    with patch('openlp.core.api.mainpicture.get_window_image') as mocked_window:
        image = MainPicture().get_source()[0]()
    assert image.pixelColor(640, 360).name() == '#000000'
    mocked_window.assert_not_called()
    live._capture_maindisplay.assert_not_called()


def test_only_while_somebody_looks(live):
    """The threads are only there while a page is open"""
    picture = MainPicture()
    picture.on_viewers_changed(1)
    assert picture.timer is None, 'the server is not there'
    picture.start(MagicMock())
    picture.on_viewers_changed(1)
    assert picture.timer.isActive() and picture.thread_pool
    picture.on_viewers_changed(0)
    assert not picture.timer.isActive() and picture.thread_pool is None and picture.writer is None


def test_equal_pictures_are_not_sent(live):
    """Nothing is sent when nothing has changed"""
    picture = MainPicture()
    send = MagicMock()
    picture.start(send)
    picture.on_viewers_changed(1)
    picture.timer.stop()
    for colour in ('red', 'red', 'blue'):
        picture.make_picture(lambda: make_image(64, 36, colour), send, picture.writer)
    picture.writing.result()
    assert send.call_count == 2
    assert send.call_args[0][0].startswith(b'\xff\xd8')
    picture.stop()


def test_error_does_not_end_it(live):
    """An error in one picture is only written to the log"""
    picture = MainPicture()
    picture.start(MagicMock())
    picture.on_viewers_changed(1)
    with patch('openlp.core.api.mainpicture.log') as mocked_log:
        picture.make_picture(MagicMock(side_effect=OSError), picture.send, picture.writer)
    mocked_log.exception.assert_called_once()
    picture.stop()


def test_thread_never_ends(live):
    """The thread which uses the graphics card must not end, because the driver could wait for ever"""
    picture = MainPicture()
    picture.start(MagicMock())
    picture.on_viewers_changed(1)
    thread_pool = picture.thread_pool
    picture.on_viewers_changed(0)
    picture.on_viewers_changed(1)
    assert picture.thread_pool is thread_pool
    assert thread_pool.submit(lambda number: number + 1, 2).result(5) == 3
    with pytest.raises(OSError):
        thread_pool.submit(MagicMock(side_effect=OSError)).result(5)
    assert thread_pool.submit(threading.current_thread).result(5).daemon
    picture.on_viewers_changed(0)


def test_same_video_picture(live):
    """The same picture of a video is only made once, also when more pictures are asked for than it has"""
    picture = MainPicture()
    picture.start(MagicMock())
    picture.on_viewers_changed(1)
    live.service_item.is_command.return_value = live.service_item.is_media.return_value = True
    live.get_hide_mode.return_value = None
    frame = live.media_player.video_widget.videoSink.return_value.videoFrame.return_value
    frame.isValid.return_value = True
    frame.startTime.return_value = 40000
    assert picture.get_source()[0] is not None
    assert picture.get_source()[0] is None
    frame.startTime.return_value = 80000
    assert picture.get_source()[0] is not None
    # Nothing is known about the time of a camera
    frame.startTime.return_value = -1
    assert picture.get_source()[0] is not None and picture.get_source()[0] is not None
    # Something else was live in the meantime
    picture.on_changed()
    assert picture.last_video is None
    picture.on_viewers_changed(0)


def test_window_is_watched_without_waiting(live):
    """The pictures of a window go on by themselves, and end when something else is shown"""
    picture = MainPicture()
    sent = threading.Event()
    picture.start(lambda data: sent.set())
    picture.on_viewers_changed(1)
    picture.timer.stop()
    live.service_item.name = 'presentations'
    live.service_item.is_media.return_value = False
    live.zoom.crop.side_effect = lambda image: image
    with patch.object(MainPicture, 'get_window', return_value=5), \
            patch('openlp.core.api.mainpicture.get_window_image', return_value=make_image(64, 36, 'red')):
        picture.take_picture()
        assert sent.wait(5) and picture.watched
        job = picture.job
        # The user interface asks again and again if it is still the same window
        picture.take_picture()
        assert picture.job is job and not job.done()
        live.get_hide_mode.return_value = HideMode.Blank
        picture.on_changed()
        job.result(5)
    assert picture.watched is None
    picture.stop()
