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
Test the window which receives screens
"""
import re
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from openlp.core.api import pairing
from openlp.core.common.registry import Registry
from PySide6 import QtCore, QtGui, QtMultimedia

from openlp.core.common.settings import Settings
from openlp.core.ui import screenshareform
from openlp.core.ui.screenshareform import RECEIVER_PAGE, ScreenShareForm


@pytest.fixture()
def form(settings: Settings):
    """The window, which is already receiving"""
    with patch.object(screenshareform, 'SharedScreenWindow') as mocked_window, \
            patch.object(screenshareform.screenshare, 'ShareServer') as mocked_server, \
            patch.object(screenshareform, 'get_sources', return_value=[]), \
            patch.object(screenshareform, 'ScreenList', return_value=[1, 2]), \
            patch('openlp.core.display.screens.ScreenList', return_value=[1, 2]):
        mocked_server.return_value.port = 4318
        mocked_server.return_value.code = '123456'
        mocked_server.return_value.fingerprint = 'AB:' * 31 + 'CD'
        window = mocked_window.return_value
        window.is_shown = window.is_heard = False
        window.set_shown.side_effect = lambda is_shown: window.configure_mock(is_shown=is_shown, is_heard=is_shown)
        window.set_live.side_effect = \
            lambda is_shown: window.configure_mock(is_shown=is_shown, is_heard=True)
        live = MagicMock(service_item=None)
        live.get_hide_mode.return_value = None
        Registry().register('main_window', MagicMock())

        def add_service_item(item):
            """The live panel starts the new item, and stops the old one"""
            old, live.service_item = live.service_item, item
            Registry().execute('screenshare_start', [item, True, None, 0])
            if old:
                Registry().execute('screenshare_stop', [old, True])

        live.add_service_item.side_effect = add_service_item
        Registry().register('live_controller', live)
        form = ScreenShareForm()
        form.receive_button.click()
        yield form
        form.stop()


def connect(form):
    """Accept somebody"""
    form.on_requested('t', 'Anna', '192.168.1.9')
    form.accept_button.click()
    form.on_offered('t', 1, 'v=0')
    form.on_state_changed('connected')


def test_accept_and_show(form: ScreenShareForm):
    """Test that nothing is shown before the user wants it"""
    form.on_requested('t', 'Anna', '192.168.1.9')
    form.on_offered('t', 1, 'v=0')
    form.receiver.take_offer.assert_not_called()
    assert not form.show_button.isEnabled()
    form.accept_button.click()
    form.server.decide.assert_called_once_with('t', True)
    form.on_offered('t', 1, 'v=0')
    form.window.take_offer.assert_called_once_with('v=0')
    form.on_answered('answer')
    form.server.set_answer.assert_called_once_with('t', 1, 'answer')
    form.on_state_changed('connected')
    form.window.set_shown.assert_not_called()
    form.show_button.click()
    assert form.window.is_shown


def test_only_one(form: ScreenShareForm):
    """Test that a second computer has to wait, and cannot replace the first one"""
    connect(form)
    form.on_requested('u', 'Marco', '192.168.1.10')
    assert not form.accept_button.isEnabled()
    form.on_offered('u', 1, 'v=0 other')
    form.window.take_offer.assert_called_once_with('v=0')
    form.disconnect_button.click()
    form.server.disconnect_sharer.assert_called_once_with('t', '')
    assert form.accept_button.isEnabled()


def test_reject(form: ScreenShareForm):
    """Test rejecting a request"""
    form.on_requested('t', 'Anna', '192.168.1.9')
    form.reject_button.click()
    form.server.decide.assert_called_once_with('t', False)
    assert form.request_list.count() == 0
    assert form.sharer is None


@pytest.mark.parametrize('event', ['blank', 'stop'])
def test_live_wins(form: ScreenShareForm, event: str):
    """Test that it disappears when the output is hidden or something else is sent to live, and stays connected"""
    connect(form)
    form.show_button.click()
    item = Registry().get('live_controller').service_item
    assert item.title == 'Screen: Anna'
    Registry().execute(f'screenshare_{event}', [item, True, 1])
    assert not form.window.is_shown and form.is_connected


def test_stopped_by_the_other_computer(form: ScreenShareForm):
    """Test that the screen is not left with an old picture"""
    connect(form)
    form.show_button.click()
    form.on_sharer_stopped('t')
    assert form.window is None and not form.receiver.is_shown
    Registry().get('live_controller').set_hide_mode.assert_called_once_with(screenshareform.HideMode.Blank)
    assert 'Anna' in form.status_label.text()


def test_interrupted(form: ScreenShareForm):
    """Test that who is known can connect again"""
    connect(form)
    form.on_state_changed('failed')
    assert not form.show_button.isEnabled()
    form.on_offered('t', 2, 'v=0 again')
    form.on_state_changed('connected')
    assert form.show_button.isEnabled()


def test_close(form: ScreenShareForm):
    """Test that nobody can ask any more when the window is closed, and that who is live stays"""
    connect(form)
    form.show_button.click()
    server = form.server
    form.reject()
    server.stop.assert_not_called()
    assert server.is_open is False and form.window.is_shown
    form.stop()
    server.stop.assert_called_once()
    assert form.server is None and not form.receiver.is_shown


def test_close_without_anybody(form: ScreenShareForm):
    """Test that closing the window stops the server when nobody is connected"""
    server = form.server
    form.reject()
    server.stop.assert_called_once()


def test_one_screen(form: ScreenShareForm, settings: Settings):
    """Test that OpenLP itself is not covered, but that it is live and the user is told why"""
    connect(form)
    settings.setValue('core/display on monitor', False)
    with patch('openlp.core.display.screens.ScreenList', return_value=[1]):
        form.show_button.click()
    assert not form.window.is_shown and form.live_item
    # But the sound is heard: it does not need a screen
    form.window.set_live.assert_called_once_with(False)
    assert form.window.is_heard
    assert 'only one screen' in form.status_label.text()


def test_ticket(form: ScreenShareForm):
    """Test that a device which has logged in goes live by itself, but only once"""
    form.server.create_ticket.return_value = 'abc'
    assert form.create_ticket() == {'ticket': 'abc', 'port': 4318, 'fingerprint': 'ab' * 31 + 'cd', 'stream': 1}
    form.on_trusted('t', '192.168.1.7')
    form.on_offered('t', 1, 'v=0')
    assert form.live_item is None
    form.on_state_changed('connected')
    assert form.window.is_shown
    form.show_button.click()
    form.on_state_changed('disconnected')
    form.on_state_changed('connected')
    assert form.live_item is None


def test_port_in_use(settings: Settings):
    """Test the message when it cannot start"""
    with patch.object(screenshareform.screenshare, 'ShareServer') as mocked_server:
        mocked_server.return_value.start.side_effect = OSError('in use')
        form = ScreenShareForm()
        form.receive_button.click()
    assert 'in use' in form.status_label.text()
    assert not form.receive_button.isChecked()


def test_name_is_plain_text(form: ScreenShareForm):
    """Test that the name cannot contain formatting"""
    form.on_requested('t', '<img src=x>', '192.168.1.9')
    assert form.request_list.item(0).text() == '<img src=x> (192.168.1.9)'
    assert form.status_label.textFormat() == screenshareform.QtCore.Qt.TextFormat.PlainText


@pytest.fixture()
def codes():
    """No codes and no devices from other tests"""
    pairing.close_codes()
    pairing._seen.clear()
    yield
    pairing.close_codes()
    pairing._seen.clear()


def test_tablet_page(form: ScreenShareForm, codes):
    """Test that a device gets in with the code, and that the window shows another one as soon as it is used"""
    # GIVEN: The window, which first asks what to show
    with patch.object(screenshareform.screenshare, 'get_addresses', return_value=['192.168.1.2', '10.0.0.2']), \
            patch.object(screenshareform, 'make_qr_code', wraps=screenshareform.make_qr_code) as mocked_code:
        form.showEvent(QtGui.QShowEvent())
        assert form.pages.currentWidget() is form.choice_page and form.back_button.isHidden()
        form.choice_buttons['screen'].click()
        assert form.pages.currentWidget() is form.device_page and form.office_box.isHidden()
        assert form.address_combo_box.currentText() == 'http://192.168.1.2:4316/presenter'
        assert mocked_code.call_args[0][0] == f'http://192.168.1.2:4316/presenter#pair={form.codes[0]}'
        assert form.code_label.text().replace(' ', '') == form.codes[1]
        assert 'Waiting' in form.devices_label.text()

        # WHEN: Somebody uses one of them, and the page is open there
        old = form.codes
        assert pairing.use_code(old[1])
        pairing.device_seen('Android - Chrome')
        form.update_devices()

        # THEN: There is a new one, and the other one of before still works for who has just scanned it
        assert set(old).isdisjoint(form.codes) and pairing.is_code_open(old[0])
        assert 'Android - Chrome' in form.devices_label.text()
        form.back_button.click()
        assert form.pages.currentWidget() is form.choice_page
    with patch.object(screenshareform.screenshare, 'get_addresses', return_value=[]):
        form.showEvent(QtGui.QShowEvent())
        assert 'not in a network' in form.login_label.text() and form.qr_label.pixmap().isNull()


def test_help_when_nobody_comes(form: ScreenShareForm, codes):
    """Test that the window tells what could be wrong"""
    form.show_kind('file')
    form.wait_time -= screenshareform.HELP_TIME + 1
    form.update_devices()
    assert 'No device yet' in form.devices_label.text()
    form.create_ticket()
    assert form.ask_timer.isActive() and 'wants to share' in form.status_label.text()
    form.on_nobody_came()
    assert 'Auto Blocker' in form.status_label.text()
    form.on_trusted('t', '192.168.1.7')
    assert not form.ask_timer.isActive()


def test_preview_has_all_the_pictures(form: ScreenShareForm):
    """Test that the previews of a video get every picture, and not one from time to time"""
    # GIVEN: A window which has the pictures of a video, and two places which show it
    first, second = MagicMock(), MagicMock()
    first.isVisible.return_value, second.isVisible.return_value = True, True
    window = MagicMock(viewers=[first, second])
    frames = [QtMultimedia.QVideoFrame(QtMultimedia.QVideoFrameFormat(
        QtCore.QSize(16, 16), QtMultimedia.QVideoFrameFormat.PixelFormat.Format_BGRA8888)) for _ in range(5)]

    # WHEN: They arrive, and one of the two places is hidden after some of them
    for frame in frames[:3]:
        screenshareform.OutputWindow.show_frame(window, frame)
    second.isVisible.return_value = False
    for frame in frames[3:]:
        screenshareform.OutputWindow.show_frame(window, frame)

    # THEN: Nothing is left out where somebody can see it
    assert first.videoSink.return_value.setVideoFrame.call_count == 5
    assert second.videoSink.return_value.setVideoFrame.call_count == 3


def test_viewers_without_live_panel(form: ScreenShareForm):
    """Test that the previews can be let go while OpenLP closes"""
    Registry().remove('live_controller')
    form.update_viewers(False)


def test_nothing_covers_something_else(form: ScreenShareForm):
    """Test that the window goes away when something else is live, also when nobody has told it"""
    # GIVEN: A screen which is live
    connect(form)
    form.show_button.click()
    assert form.window.is_shown

    # WHEN: There is something else, and an error has kept the live panel from telling it
    Registry().get('live_controller').service_item = MagicMock(unique_identifier='other')
    form.update_preview()

    # THEN: The audience does not see it any more
    assert not form.window.is_shown and form.live_item is None and form.is_connected


def test_no_desktop(form: ScreenShareForm):
    """Test that the audience sees black when the live item has nothing to show any more"""
    hide = MagicMock()
    Registry().register_function('live_display_hide', hide)
    connect(form)
    form.show_button.click()
    item = Registry().get('live_controller').service_item
    form.on_sharer_stopped('t')
    hide.reset_mock()
    Registry().execute('screenshare_unblank', [item, True])
    hide.assert_called_once_with(screenshareform.HideMode.Blank)


def test_state(form: ScreenShareForm):
    """Test that it is always clear whether the audience sees it"""
    form.update_state()
    assert form.state_label.isHidden() and form.show_button.isHidden()
    connect(form)
    assert 'only you' in form.state_label.text()
    form.show_button.click()
    assert 'LIVE' in form.state_label.text() and not form.show_button.isHidden()


def test_sources():
    """Test that the screens are in the list, but not the one of the audience"""
    screens = [MagicMock(spec=QtGui.QScreen) for _ in range(2)]
    for screen in screens:
        screen.size.return_value = QtCore.QSize(1920, 1080)
        screen.devicePixelRatio.return_value = 1.0
    window = MagicMock(**{'description.return_value': 'Browser'})
    with patch.object(screenshareform.QtGui.QGuiApplication, 'screens', return_value=screens), \
            patch.object(screenshareform.QtMultimedia, 'QWindowCapture') as mocked_capture, \
            patch.object(screenshareform, 'ScreenList') as mocked_screens:
        mocked_capture.capturableWindows.return_value = [window]
        mocked_screens.return_value.current.raw_screen = screens[1]
        with_audience, without = (screenshareform.get_sources(value) for value in (True, False))
    assert with_audience == [('Screen 1 (1920 × 1080)', screens[0]), ('Browser', window)]
    assert [source for _, source in without] == [*screens, window]


def test_sound(form: ScreenShareForm):
    """Test that the volume is only there for what has a sound, and that a new device is not muted"""
    # GIVEN: A device without sound
    connect(form)
    form.on_level_changed(-1)
    assert form.sound_row.isHidden()

    # WHEN: There is sound, and the user changes it
    form.on_level_changed(0.2)
    form.volume_slider.setValue(40)
    form.mute_button.click()

    # THEN: The window should know it, until another device comes
    assert not form.sound_row.isHidden()
    form.window.set_sound.assert_called_with(0.4, True)
    form.disconnect_button.click()
    assert form.sound_row.isHidden() and not form.sound_timer.isActive()
    connect(form)
    form.window.set_sound.assert_called_with(0.4, False)


@patch.object(screenshareform, 'ProgramSound')
def test_sound_of_a_window(mocked_sound: MagicMock, settings: Settings):
    """Test that another program is only heard while its window is live, and is left as it was"""
    # GIVEN: A window which is captured
    levels = []
    mocked_sound.return_value.apply.return_value = 0.5
    with patch.object(screenshareform, 'ScreenList') as mocked_screens, \
            patch.object(screenshareform.QtMultimedia, 'QWindowCapture'), \
            patch.object(screenshareform.QtMultimedia, 'QMediaCaptureSession'):
        mocked_screens.return_value.current.display_geometry = QtCore.QRect(0, 0, 100, 100)
        window = screenshareform.CapturedWindow()
        window.level_changed.connect(levels.append)
        window.start(MagicMock(**{'description.return_value': 'UxPlay'}))
        apply = mocked_sound.return_value.apply
        apply.assert_called_with(1.0, True)

        # WHEN: It is shown, muted and stopped
        window.set_shown(True)
        apply.assert_called_with(1.0, False)
        window.set_sound(0.5, True)
        apply.assert_called_with(0.5, True)
        window.stop()

    # THEN: The program should be as it was
    mocked_sound.assert_called_once_with('UxPlay')
    mocked_sound.return_value.restore.assert_called_once_with()
    assert levels == [0.5, 0.5, 0.5]


def test_app_version():
    """Test that the page, the app and its number for Android agree on the version of the app"""
    root = Path(__file__).parents[3]
    java = root / 'android' / 'app' / 'src' / 'main' / 'java' / 'org' / 'openlp' / 'presenter' / 'MainActivity.java'
    texts = ((root / 'android' / 'app' / 'build.gradle', r'versionCode = (\d+)'), (java, r' VERSION = (\d+);'),
             (root / 'openlp' / 'core' / 'api' / 'pages' / 'app-update.js', r'APP_VERSION = (\d+);'))
    assert len({re.search(pattern, path.read_text(encoding='utf-8')).group(1) for path, pattern in texts}) == 1


def test_sound_help(form: ScreenShareForm):
    """Test that the window tells where the sound is heard, or why it is not"""
    connect(form)
    form.receiver.set_output.assert_called_with(form.output_box.combo_box.currentData())
    for level, word in ((-1, 'sends no sound'), (0.2, 'Go Live')):
        form.on_level_changed(level)
        assert word in form.sound_help_label.text() and not form.sound_help_label.isHidden()
    form.show_button.click()
    form.on_level_changed(0)
    assert 'silence' in form.sound_help_label.text()
    form.on_level_changed(0.2)
    assert 'heard from' in form.sound_help_label.text()
    form.on_output_changed('HDMI')
    form.receiver.set_output.assert_called_with('HDMI')
    form.mute_button.click()
    form.on_level_changed(0.2)
    assert 'off here' in form.sound_help_label.text()
    form.disconnect_button.click()
    assert form.sound_help_label.isHidden() and form.output_box.isHidden()


def test_video_settings():
    """Every sender asks for 1080p with 60 pictures, and the window tells it that there is much more than 2 Mbit/s"""
    root = Path(__file__).parents[3]
    page = (root / 'openlp' / 'core' / 'api' / 'pages' / 'screen-share.html').read_text(encoding='utf-8')
    java = (root / 'android' / 'app' / 'src' / 'main' / 'java' / 'org' / 'openlp' / 'presenter' /
            'ScreenSender.java').read_text(encoding='utf-8')
    assert 'frameRate: { ideal: 60, max: 60 }' in page and 'maxBitrate = 30000000' in page
    assert 'FRAME_RATE = 60;' in java and 'MAX_BITRATE = 30_000_000;' in java
    assert 'x-google-start-bitrate=12000' in RECEIVER_PAGE and 'preferCodecs(mine);' in RECEIVER_PAGE


@pytest.mark.parametrize('is_windows', [True, False])
def test_cast(is_windows, settings):
    """The way for the button of PowerPoint only exists on Windows, and opens its settings"""
    with patch('openlp.core.ui.screenshareform.is_win', return_value=is_windows):
        choices = ScreenShareForm.get_choices()
    assert ('cast' in choices) is is_windows
    assert not is_windows or 'ms-settings:project' in choices['cast'][3][0]


def test_buffer(form: ScreenShareForm, settings: Settings):
    """
    Test that the buffer can be chosen while something is shown, and is still there the next time
    """
    # GIVEN: Somebody who is sharing
    connect(form)
    form.receiver.set_buffer.assert_called_with(500)

    # WHEN: The operator chooses a longer one
    form.buffer_combo_box.setCurrentIndex(form.buffer_combo_box.findData(2000))

    # THEN: It is used at once and kept
    form.receiver.set_buffer.assert_called_with(2000)
    assert settings.value('core/screen share buffer') == 2000


def test_network_numbers(form: ScreenShareForm):
    """
    Test that the operator sees how well the network works, and what to do when it does not
    """
    # GIVEN: Somebody who is sharing
    connect(form)
    numbers = {'width': 1920, 'height': 1080, 'pictures': 60, 'speed': 28.34, 'lost': 0.04, 'delay': 510,
               'is_frozen': False}

    # WHEN: The numbers arrive
    form.on_numbers_changed(numbers)
    good = form.network_label.text()
    form.on_numbers_changed({**numbers, 'lost': 7})
    bad = form.network_label.text()

    # THEN: They are shown, and there is only advice when it is needed
    assert not form.network_row.isHidden()
    assert '1920 × 1080' in good and '60' in good and '28' in good and '<b>' not in good
    assert 'cable' in bad
    form.on_numbers_changed({})
    assert form.network_row.isHidden()


def test_copy_link(form: ScreenShareForm, codes):
    """Test that the copied link has a code of its own, which works longer than the one on the screen"""
    # GIVEN: The page for a device
    with patch.object(screenshareform.screenshare, 'get_addresses', return_value=['192.168.1.2']):
        form.showEvent(QtGui.QShowEvent())

    # WHEN: The link is copied
    with patch.object(screenshareform.QtWidgets.QApplication, 'clipboard') as mocked_clipboard, \
            patch.object(pairing.time, 'monotonic', return_value=pairing.time.monotonic()) as mocked_time:
        form.link_button.click()
        address, code = mocked_clipboard.return_value.setText.call_args.args[0].split('#pair=')
        mocked_time.return_value += pairing.CODE_TIME + 60

        # THEN: It lets in one device
        assert address == 'http://192.168.1.2:4316/presenter'
        assert code not in form.codes and not pairing.is_code_open(form.codes[0])
        assert pairing.use_code(code) and not pairing.use_code(code)
    assert 'Link copied' in form.status_label.text()


def test_only_sound(form: ScreenShareForm):
    """Test that a sound alone is heard at once, and does not touch what is live"""
    # GIVEN: A device which has logged in and only sends its sound
    form.server.get_kind.return_value = 'audio'
    form.on_trusted('t', 'Tablet')
    form.on_offered('t', 1, 'v=0')

    # WHEN: It is connected
    form.on_state_changed('connected')

    # THEN: It is heard, and there is nothing in the live panel
    Registry().get('live_controller').add_service_item.assert_not_called()
    assert form.window.is_heard and not form.window.is_shown
    assert form.live_item is None and 'SOUND LIVE' in form.state_label.text() and form.preview_video.isHidden()
    form.show_button.click()
    assert not form.window.is_heard and form.is_connected
    form.show_button.click()
    assert form.window.is_heard
    form.disconnect_button.click()
    assert not form.receiver.is_heard and not form.is_only_sound


def test_video(form: ScreenShareForm):
    """Test that a video has its own window, goes live once, and goes on after the connection was away"""
    # GIVEN: A device which has logged in
    form.on_trusted('t', 'Tablet')
    streams = [MagicMock(is_closed=False), MagicMock(is_closed=False)]
    with patch.object(screenshareform, 'VideoWindow') as mocked_window:
        window = mocked_window.return_value
        window.is_heard = False
        window.set_live.side_effect = lambda is_shown: window.configure_mock(is_heard=True)

        # WHEN: It sends a video, and begins again after a while
        form.on_streamed('other', streams[0])
        mocked_window.assert_not_called()
        form.on_streamed('t', streams[0])
        form.on_state_changed('connected')
        form.on_streamed('t', streams[1])
        form.on_state_changed('connected')

    # THEN: There is one window, which is live
    mocked_window.assert_called_once_with()
    assert [call.args[0] for call in window.play.call_args_list] == streams
    assert form.window is window and form.live_item is not None
    Registry().get('live_controller').add_service_item.assert_called_once()
    form.server.get_numbers.return_value = {'lost': 0}
    form.on_numbers_changed({'width': 1920, 'height': 1080, 'pictures': 60, 'speed': 20, 'lost': 0, 'delay': 510,
                             'is_frozen': False, 'is_video': True})
    assert '0 frames lost' in form.network_label.text()
    form.close_connection()
    window.disconnect_sharer.assert_called_once_with()


@pytest.mark.parametrize('delay, rate, action', [
    (0.55, 1.0, 1.0), (0.2, 1.0, 'wait'), (2.5, 1.0, 1.04), (1.0, 1.04, 1.04), (0.8, 1.04, 1.0)])
def test_video_delay(settings: Settings, delay: float, rate: float, action):
    """Test that the delay gets what the user wants without losing pictures: by waiting or by playing faster"""
    # GIVEN: A video which is played
    with patch.object(screenshareform, 'ScreenList') as mocked_screens:
        mocked_screens.return_value.current.display_geometry = QtCore.QRect(0, 0, 64, 36)
        window = screenshareform.VideoWindow()
    window.player = MagicMock()
    window.player.playbackRate.return_value = rate
    window.has_started = True
    window.set_buffer(500)
    window.delay = delay

    # WHEN: The delay is checked
    window.adjust()

    # THEN: It waits, or it chooses the speed
    if action == 'wait':
        window.player.pause.assert_called_once_with()
        assert window.pause_timer.isActive()
    else:
        window.player.setPlaybackRate.assert_called_once_with(action)
    window.pause_timer.stop()
    window.player = None
    window.close()


def test_get_level():
    """Test how loud some sound is"""
    audio_format = screenshareform.QtMultimedia.QAudioFormat()
    audio_format.setSampleRate(48000)
    audio_format.setChannelCount(1)
    audio_format.setSampleFormat(screenshareform.QtMultimedia.QAudioFormat.SampleFormat.Int16)
    samples = screenshareform.QtMultimedia.QAudioBuffer(b'\x00\x00\x00\xc0\x00\x20', audio_format)
    assert screenshareform.get_level(samples) == 0.5
    assert screenshareform.get_level(None) == -1


def test_video_window_keeps_first_picture(form: ScreenShareForm):
    """Test that the player does not throw away the begin of a video, or there is no picture for a long time"""
    # GIVEN: A window for videos
    with patch.object(screenshareform, 'ScreenList') as mocked_screens:
        mocked_screens.return_value.current.display_geometry = QtCore.QRect(0, 0, 64, 36)
        window = screenshareform.VideoWindow()

    # WHEN: A video is played
    with patch.object(screenshareform.QtMultimedia.QMediaPlayer, 'setPlaybackOptions') as mocked_set, \
            patch.object(screenshareform.QtMultimedia.QMediaPlayer, 'setSource'), \
            patch.object(screenshareform.QtMultimedia.QMediaPlayer, 'play'):
        window.play(MagicMock(url='http://127.0.0.1/x.mkv'))
    options = mocked_set.call_args[0][0]

    # THEN: It does not look at it for long, and it is not in the mode which loses what it has looked at
    assert options.probeSize() == screenshareform.PROBE_SIZE
    assert options.playbackIntent() == options.PlaybackIntent.Playback
    window.close_stream()


def test_pause(form: ScreenShareForm):
    """Test that the last picture can be kept, from here and from the other device, and that it ends with the sharing"""
    live = Registry().get('live_controller')
    # GIVEN: Nobody is connected
    assert form.set_paused(True) is False
    assert not form.pause_button.isChecked() and not form.is_paused
    connect(form)
    form.show_button.click()
    assert not form.pause_button.isHidden()

    # WHEN: It is paused here
    form.pause_button.click()

    # THEN: Everybody knows it, and it stays live
    form.receiver.set_frozen.assert_called_once_with(True)
    form.server.set_paused.assert_called_once_with('t', True)
    live.set_frozen.assert_called_once_with(True)
    assert form.pause_button.isChecked() and 'PAUSED' in form.state_label.text() and form.live_item is not None

    # WHEN: The other device goes on, and somebody else tries to pause it
    form.on_paused('t', False)
    form.on_paused('other', True)

    # THEN: It should go on
    form.receiver.set_frozen.assert_called_with(False)
    assert not form.is_paused and 'PAUSED' not in form.state_label.text()

    # WHEN: The sharing ends while it is paused
    form.on_paused('t', True)
    form.on_sharer_stopped('t')

    # THEN: The next one should not be paused
    live.set_frozen.assert_called_with(False)
    form.receiver.set_frozen.assert_called_with(False)
    assert not form.is_paused


def test_silent_device(form: ScreenShareForm):
    """Test that the last picture of a device which does not answer is hidden, and shown again when it is back"""
    live = Registry().get('live_controller')
    live.get_hide_mode.return_value = None
    connect(form)
    form.show_button.click()
    form.receiver.set_live.reset_mock()

    # WHEN: The device answers, and then it does not
    with patch.object(form, 'on_live_blank') as mocked_blank, patch.object(form, 'on_live_unblank') as mocked_unblank:
        form.server.is_silent.return_value = False
        form.on_watch()
        mocked_blank.assert_not_called()
        form.server.is_silent.return_value = True
        form.on_watch()
        form.on_watch()

        # THEN: It is hidden once, and the operator reads why
        mocked_blank.assert_called_once()
        assert 'does not answer' in form.status_label.text()

        # WHEN: It is back
        form.server.is_silent.return_value = False
        form.on_watch()

        # THEN: It is shown again
        mocked_unblank.assert_called_once()
        assert 'is connected' in form.status_label.text()

        # WHEN: It is paused, so that the last picture is wanted
        form.is_paused = True
        form.server.is_silent.return_value = True
        form.on_watch()

        # THEN: Nothing changes
        mocked_blank.assert_called_once()


def test_video_pause(settings: Settings):
    """Test that no new picture and no sound comes out of a video which is paused, while it is still played"""
    # GIVEN: A video with a picture
    with patch.object(screenshareform, 'ScreenList') as mocked_screens:
        mocked_screens.return_value.current.display_geometry = QtCore.QRect(0, 0, 64, 36)
        window = screenshareform.VideoWindow()
        window.stream = MagicMock(start_time=1, is_closed=False)
        window.player = player = MagicMock()
        window.set_live(True)
    old, new = [QtMultimedia.QVideoFrame(QtGui.QImage(8, 8, QtGui.QImage.Format.Format_RGB32)) for _ in range(2)]
    window.on_frame(old)

    # WHEN: It is paused, and other pictures come
    window.set_frozen(True)
    window.on_frame(new)
    window.on_hidden_frame(new)

    # THEN: The old one stays, and the player goes on without being heard
    assert window.frame is old
    assert window.audio_output.isMuted()
    player.setVideoOutput.assert_called_once_with(window.hidden_sink)
    player.pause.assert_not_called()
    assert window.pictures == 2

    # WHEN: It goes on
    window.set_frozen(False)
    window.on_frame(new)

    # THEN: What comes now should be seen and heard
    player.setVideoOutput.assert_called_with(window.video_widget)
    assert window.frame is new and not window.audio_output.isMuted()
    window.player = window.stream = None
    window.close()


@pytest.mark.parametrize('address, is_ended', [('10.0.0.5', True), ('10.0.0.9', False)])
def test_suspended_device(form, address: str, is_ended: bool):
    """What a suspended device shares ends at once. What another one shares goes on."""
    # GIVEN: A tablet which shares, and the codes on the screen
    connect(form)
    form.device_addresses['abc'] = '10.0.0.5'
    form.server.get_address.return_value = address
    code = pairing.create_code(is_short=True)
    with patch.object(form, 'close_connection') as mocked_close:
        # WHEN: The access is taken away
        Registry().execute('device_suspended', 'abc')
    # THEN: It can not come back with what it still has
    assert mocked_close.called is is_ended
    form.server.forget_tickets.assert_called_once_with()
    assert pairing.use_code(code) is False
