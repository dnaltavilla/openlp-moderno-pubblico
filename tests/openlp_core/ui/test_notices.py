"""
Test the notices which tell the user of the computer why something from a remote did not work
"""
from unittest.mock import MagicMock, patch

import pytest
from PySide6 import QtWidgets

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


@pytest.mark.parametrize('code', ['plugin-off', 'no-office', 'default-password', 'no-language', 'translation-failed',
                                  'not-live', 'screen-share'])
def test_every_code_has_a_text(manager, code):
    """Every notice says something, and a button always does something"""
    text, button, action = manager.get_notice(code, {'plugin': 'alerts', 'error': 'x'})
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
