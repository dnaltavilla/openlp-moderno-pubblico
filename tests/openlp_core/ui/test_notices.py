"""
Test the notices which tell the user of the computer why something from a remote did not work
"""
from unittest.mock import MagicMock, patch

import pytest
from PySide6 import QtCore, QtTest, QtWidgets

from openlp.core.api.devices import get_name, trust_device
from openlp.core.common.registry import Registry
from openlp.core.ui import notices


@pytest.fixture()
def manager(settings, registry):
    """The notices of a main window"""
    window = QtWidgets.QWidget()
    window.show_plugin = MagicMock()
    window.tools_screen_share_item = MagicMock()
    Registry().register('main_window', window)
    plugin = MagicMock(name_strings={'singular': 'Alert'})
    Registry().register('plugin_manager', MagicMock(**{'get_plugin_by_name.return_value': plugin}))
    Registry().register('settings_form', MagicMock())
    yield notices.Notices(window)
    window.deleteLater()


@pytest.mark.parametrize('code', ['plugin-off', 'no-office', 'office-failed', 'default-password', 'no-language',
                                  'translation-failed', 'not-live', 'screen-share'])
def test_every_code_has_a_text(manager, code):
    """Every notice says something, and a button always does something"""
    text, button, action = manager.get_notice(code, {'plugin': 'alerts', 'error': 'x', 'reason': 'x'})
    assert text and bool(button) == bool(action)


def test_same_notice_is_shown_once(manager):
    """The same notice is not there twice, but it comes again after it was closed"""
    with patch.object(notices, 'show_beside') as mocked_show:
        manager.on_requested('plugin-off', {'plugin': 'alerts'})
        manager.on_requested('plugin-off', {'plugin': 'alerts'})
        assert mocked_show.call_count == 1
        mocked_show.call_args[0][0].done(0)
        manager.on_requested('plugin-off', {'plugin': 'alerts'})
        assert mocked_show.call_count == 2


def test_password_is_told_once(manager):
    """Whoever opens the page can cause this one, so it does not come again and again"""
    with patch.object(notices, 'show_beside') as mocked_show:
        for _ in range(3):
            manager.on_requested('default-password', {})
            mocked_show.call_args[0][0].done(0)
    assert mocked_show.call_count == 1


def test_without_window(registry):
    """Without a main window nothing happens"""
    notices.tell('not-live')


@pytest.mark.parametrize('screens, is_active, is_live, is_hidden, expected', [
    (1, False, True, False, True), (2, False, True, False, False), (1, True, True, False, False),
    (1, False, False, False, False), (1, False, True, True, False)])
def test_is_in_the_way(registry, screens, is_active, is_live, is_hidden, expected):
    """A window must not cover what the audience sees on the only screen"""
    controller = MagicMock(service_item=MagicMock() if is_live else None)
    controller.get_hide_mode.return_value = 1 if is_hidden else None
    controller.is_office_show.return_value = True
    Registry().register('live_controller', controller)
    with patch.object(notices, 'ScreenList', return_value=[None] * screens), \
            patch.object(notices.QtWidgets.QApplication, 'activeWindow',
                         return_value=MagicMock() if is_active else None):
        assert notices.is_in_the_way() is expected


def test_new_devices(manager, settings):
    """One window after the other asks for the names, and an unknown device can be sent away"""
    ids = [trust_device(name).partition('.')[0] for name in ('A', 'B', 'C', 'D')]
    with patch.object(notices, 'show_beside') as mocked_show:
        for device_id in ids:
            manager.on_requested('new-device', {'device': device_id, 'name': 'x'})
        assert mocked_show.call_count == 1
        form = mocked_show.call_args[0][0]
        assert form.name_edit.text() == 'A'
        form.name_edit.setText('Anna')
        form.accept()
        assert get_name(ids[0]) == 'Anna' and mocked_show.call_count == 2
        mocked_show.call_args[0][0].remove_button.click()
        assert get_name(ids[1]) is None and mocked_show.call_count == 3
        mocked_show.call_args[0][0].ask_check_box.setChecked(False)
        mocked_show.call_args[0][0].reject()
        assert get_name(ids[2]) == 'C' and mocked_show.call_count == 3
        assert settings.value('api/ask device name') is False and not manager.new_devices


def _click(window, button):
    """
    Click like the mouse: what is blocked by another window does not get it
    """
    place = button.mapTo(window, button.rect().center())
    QtTest.QTest.mouseClick(window.windowHandle(), QtCore.Qt.MouseButton.LeftButton, pos=place)


def _make_box(parent):
    """
    Make a window with a question
    """
    box = QtWidgets.QDialog(parent)
    box.button = QtWidgets.QPushButton('Allow', box)
    box.button.clicked.connect(box.accept)
    box.answers = []
    box.finished.connect(box.answers.append)
    box.resize(200, 100)
    return box


@pytest.mark.parametrize('is_question_first', (True, False))
def test_question_with_a_modal_window(registry, is_question_first):
    """
    Test that a question can be answered while the settings are open, whichever of them comes first
    """
    main_window = QtWidgets.QWidget()
    main_window.show()
    settings_window = QtWidgets.QDialog(main_window)
    settings_window.setModal(True)
    box = _make_box(main_window)
    answers = box.answers
    with patch('openlp.core.ui.notices.is_in_the_way', return_value=False):
        for show in ((lambda: notices.show_beside(box), settings_window.show) if is_question_first else
                     (settings_window.show, lambda: notices.show_beside(box))):
            show()
            QtTest.QTest.qWait(50)

    assert box.isVisible() and QtWidgets.QApplication.activeModalWidget() is box
    _click(box, box.button)
    QtTest.QTest.qWait(50)

    assert answers == [1]
    assert QtWidgets.QApplication.activeModalWidget() is settings_window
    settings_window.close()


def test_question_stays_when_the_modal_window_goes(registry):
    """
    Test that a question does not stop anything any more when the other window has gone
    """
    main_window = QtWidgets.QWidget()
    main_window.show()
    settings_window = QtWidgets.QDialog(main_window)
    settings_window.setModal(True)
    settings_window.show()
    box = _make_box(main_window)
    with patch('openlp.core.ui.notices.is_in_the_way', return_value=False):
        notices.show_beside(box)
        QtTest.QTest.qWait(50)

        settings_window.close()
        QtTest.QTest.qWait(50)

    assert box.isVisible() and not box.isModal() and not box.answers
    assert QtWidgets.QApplication.activeModalWidget() is None
    box.close()


def test_question_which_opens_a_window(registry):
    """
    Test that a question stays behind a window which it has opened itself
    """
    main_window = QtWidgets.QWidget()
    main_window.show()
    box = _make_box(main_window)
    with patch('openlp.core.ui.notices.is_in_the_way', return_value=False):
        notices.show_beside(box)
    child = QtWidgets.QDialog(box)
    child.setModal(True)

    child.show()
    QtTest.QTest.qWait(50)

    assert QtWidgets.QApplication.activeModalWidget() is child
    child.close()
    box.close()


def test_missing_permission(manager):
    """What macOS has not allowed is told with the place where it is allowed, and every other reason as it is"""
    text, button, action = manager.get_notice('office-failed', {'reason': 'Not authorised to send events. (-1743)'})
    assert 'Automation' in text and button
    with patch.object(notices.QtGui.QDesktopServices, 'openUrl') as mocked_open:
        action()
    assert mocked_open.call_args.args[0].toString().endswith('Privacy_Automation')
    assert 'no window' in manager.get_notice('office-failed', {'reason': 'no window'})[0]
