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
Package to test the openlp.core.lib.settings package.
"""
import pickle
import plistlib
import pytest
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from unittest.mock import call, patch

from PySide6 import QtCore

from openlp.core.common import settings as modsettings
from openlp.core.common.platform import is_macosx
from openlp.core.common.settings import Settings, media_players_conv, upgrade_dark_theme_to_ui_theme, \
    check_for_variant_migration
from openlp.core.common.enum import PluginStatus
from openlp.core.ui.style import UiThemes

from tests.utils.constants import RESOURCE_PATH


def test_media_players_conv():
    """Test the media players conversion function"""
    # GIVEN: A list of media players
    media_players = 'phonon,webkit,vlc'

    # WHEN: The media converter function is called
    result = media_players_conv(media_players)

    # THEN: The list should have been converted correctly
    assert result == 'system,webkit,vlc'


def test_default_value(settings):
    """Test reading a setting that doesn't exist yet"""
    # GIVEN: A setting that doesn't exist yet

    # WHEN reading a setting for the first time
    default_value = Settings().value('core/has run wizard')

    # THEN the default value is returned
    assert default_value is False, 'The default value should be False'


def test_save_new_value(settings):
    """Test saving a new setting"""
    # GIVEN: A setting that hasn't been saved yet
    # WHEN a new value is saved into config
    Settings().setValue('core/has run wizard', True)

    # THEN the new value is returned when re-read
    assert Settings().value('core/has run wizard') is True, 'The saved value should have been returned'


def test_set_up_default_values():
    """Test that the default values are updated"""
    # GIVEN: A Settings object with defaults
    # WHEN: set_up_default_values() is called
    Settings.set_up_default_values()

    # THEN: The default values should have been added to the dictionary
    assert 'advanced/default service name' in Settings.__default_settings__


def test_get_default_value():
    """Test that the default value for a setting is returned"""
    # GIVEN: A Settings class with a default value
    Settings.__default_settings__['test/moo'] = 'baa'

    # WHEN: get_default_value() is called
    result = Settings().get_default_value('test/moo')

    # THEN: The correct default value should be returned
    assert result == 'baa'


def test_get_default_value_with_group():
    """Test that the default value for a setting is returned"""
    # GIVEN: A Settings class with a default value
    Settings.__default_settings__['test/moo'] = 'baa'

    # WHEN: get_default_value() is called
    settings = Settings()
    settings.beginGroup('test')
    result = settings.get_default_value('moo')

    # THEN: The correct default value should be returned
    assert result == 'baa'


def test_settings_override():
    """Test the Settings creation and its override usage"""
    # GIVEN: an override for the settings
    screen_settings = {
        'test/extend': 'very wide',
    }
    Settings().extend_default_settings(screen_settings)

    # WHEN reading a setting for the first time
    extend = Settings().value('test/extend')

    # THEN the default value is returned
    assert extend == 'very wide', 'The default value of "very wide" should be returned'


def test_save_existing_setting():
    """Test that saving an existing setting returns the new value"""
    # GIVEN: An existing setting
    Settings().extend_default_settings({'test/existing value': None})
    Settings().setValue('test/existing value', 'old value')

    # WHEN a new value is saved into config
    Settings().setValue('test/existing value', 'new value')

    # THEN the new value is returned when re-read
    assert Settings().value('test/existing value') == 'new value', 'The saved value should be returned'


def test_settings_override_with_group():
    """Test the Settings creation and its override usage - with groups"""
    # GIVEN: an override for the settings
    screen_settings = {
        'test/extend': 'very wide',
    }
    Settings.extend_default_settings(screen_settings)

    # WHEN reading a setting for the first time
    settings = Settings()
    extend = settings.value('test/extend')

    # THEN the default value is returned
    assert 'very wide' == extend, 'The default value defined should be returned'

    # WHEN a new value is saved into config
    Settings().setValue('test/extend', 'very short')

    # THEN the new value is returned when re-read
    assert 'very short' == Settings().value('test/extend'), 'The saved value should be returned'


def test_settings_nonexisting():
    """Test the Settings on query for non-existing value"""
    # GIVEN: A new Settings setup
    with pytest.raises(KeyError) as cm:
        # WHEN reading a setting that doesn't exist
        Settings().value('core/does not exists')

    # THEN: An exception with the non-existing key should be thrown
    assert str(cm.value) != KeyError("'core/does not exists'", 'We should get an exception')


def test_extend_default_settings():
    """Test that the extend_default_settings method extends the default settings"""
    # GIVEN: A patched __default_settings__ dictionary
    with patch.dict(Settings.__default_settings__,
                    {'test/setting 1': 1, 'test/setting 2': 2, 'test/setting 3': 3}, True):

        # WHEN: Calling extend_default_settings
        Settings.extend_default_settings({'test/setting 3': 4, 'test/extended 1': 1, 'test/extended 2': 2})

        # THEN: The _default_settings__ dictionary_ should have the new keys
        assert Settings.__default_settings__ == {'test/setting 1': 1, 'test/setting 2': 2, 'test/setting 3': 4,
                                                 'test/extended 1': 1, 'test/extended 2': 2}


@patch('openlp.core.common.settings.QtCore.QSettings.contains')
@patch('openlp.core.common.settings.QtCore.QSettings.value')
@patch('openlp.core.common.settings.QtCore.QSettings.setValue')
@patch('openlp.core.common.settings.QtCore.QSettings.remove')
def test_upgrade_single_setting(mocked_remove, mocked_setValue, mocked_value, mocked_contains):
    """Test that the upgrade mechanism for settings works correctly for single value upgrades"""
    # GIVEN: A settings object with an upgrade step to take (99, so that we don't interfere with real ones)
    local_settings = Settings()
    local_settings.__setting_upgrade_99__ = [
        ('single/value', 'single/new value', [(str, '')])
    ]
    modsettings.__version__ = 99
    mocked_value.side_effect = [98, 10]
    mocked_contains.return_value = True

    # WHEN: upgrade_settings() is called
    local_settings.upgrade_settings()

    # THEN: The correct calls should have been made with the correct values
    assert mocked_value.call_count == 2, 'Settings().value() should have been called twice'
    assert mocked_value.call_args_list == [call('settings/version', 0), call('single/value')]
    assert mocked_setValue.call_count == 2, 'Settings().setValue() should have been called twice'
    assert mocked_setValue.call_args_list == [call('single/new value', '10'), call('settings/version', 99)]
    mocked_contains.assert_called_once_with('single/value')
    mocked_remove.assert_called_once_with('single/value')


@patch('openlp.core.common.settings.QtCore.QSettings.contains')
@patch('openlp.core.common.settings.QtCore.QSettings.value')
@patch('openlp.core.common.settings.QtCore.QSettings.setValue')
@patch('openlp.core.common.settings.QtCore.QSettings.remove')
def test_upgrade_setting_value(mocked_remove, mocked_setValue, mocked_value, mocked_contains):
    """Test that the upgrade mechanism for settings correctly uses the new value when it's not a function"""
    # GIVEN: A settings object with an upgrade step to take (99, so that we don't interfere with real ones)
    local_settings = Settings()
    local_settings.__setting_upgrade_99__ = [
        ('values/old value', 'values/new value', [(True, 1)])
    ]
    modsettings.__version__ = 99
    mocked_value.side_effect = [98, 1]
    mocked_contains.return_value = True

    # WHEN: upgrade_settings() is called
    local_settings.upgrade_settings()

    # THEN: The correct calls should have been made with the correct values
    assert mocked_value.call_count == 2, 'Settings().value() should have been called twice'
    assert mocked_value.call_args_list == [call('settings/version', 0), call('values/old value')]
    assert mocked_setValue.call_count == 2, 'Settings().setValue() should have been called twice'
    assert mocked_setValue.call_args_list == [call('values/new value', True), call('settings/version', 99)]
    mocked_contains.assert_called_once_with('values/old value')
    mocked_remove.assert_called_once_with('values/old value')


@patch('openlp.core.common.settings.QtCore.QSettings.contains')
@patch('openlp.core.common.settings.QtCore.QSettings.value')
@patch('openlp.core.common.settings.QtCore.QSettings.setValue')
@patch('openlp.core.common.settings.QtCore.QSettings.remove')
def test_upgrade_multiple_one_invalid(mocked_remove, mocked_setValue, mocked_value, mocked_contains):
    """Test that the upgrade mechanism for settings works correctly for multiple values where one is invalid"""
    # GIVEN: A settings object with an upgrade step to take
    local_settings = Settings()
    local_settings.__setting_upgrade_99__ = [
        (['multiple/value 1', 'multiple/value 2'], 'single/new value', [])
    ]
    modsettings.__version__ = 99
    mocked_value.side_effect = [98, 10]
    mocked_contains.side_effect = [True, False]

    # WHEN: upgrade_settings() is called
    local_settings.upgrade_settings()

    # THEN: The correct calls should have been made with the correct values
    mocked_value.assert_called_once_with('settings/version', 0)
    mocked_setValue.assert_called_once_with('settings/version', 99)
    assert mocked_contains.call_args_list == [call('multiple/value 1'), call('multiple/value 2')]


def test_from_future(settings):
    """Test the Settings.from_future() method"""
    # GIVEN: A Settings object
    settings.setValue('settings/version', 100)

    # WHEN: from_future() is called
    result = settings.from_future()

    # THEN: The result should be true
    assert result is True, 'The settings should be detected as a newer version'


def test_version_mismatched():
    """Test the Settings.version_mismatched() method"""
    # GIVEN: A Settings object
    local_settings = Settings()

    # WHEN: version_mismatched() is run
    result = local_settings.version_mismatched()

    # THEN: The result should be True
    assert result is True, 'The settings should be upgradeable'


def test_convert_value_setting_none_str():
    """Test the Settings._convert_value() method when a setting is None and the default value is a string"""
    # GIVEN: A settings object
    # WHEN: _convert_value() is run
    result = Settings()._convert_value(None, 'string')

    # THEN: The result should be an empty string
    assert result == '', 'The result should be an empty string'


def test_convert_value_setting_none_list():
    """Test the Settings._convert_value() method when a setting is None and the default value is a list"""
    # GIVEN: A settings object
    # WHEN: _convert_value() is run
    result = Settings()._convert_value(None, [None])

    # THEN: The result should be an empty list
    assert result == [], 'The result should be an empty list'


def test_convert_value_setting_utf8_json():
    """Test the Settings._convert_value() method when a setting is utf8-encoded JSON"""
    # GIVEN: A settings object
    # WHEN: _convert_value() is run
    result = Settings()._convert_value('{"key": "value"}'.encode('utf8'), None)

    # THEN: The result should be a Path object
    assert isinstance(result, dict), 'The result should be a dictionary'


def test_convert_value_setting_json_Path():
    """Test the Settings._convert_value() method when a setting is JSON and represents a Path object"""
    # GIVEN: A settings object
    # WHEN: _convert_value() is run
    result = Settings()._convert_value(
        '{"parts": ["openlp", "core"], "json_meta": {"class": "Path", "version": 1}}', None)

    # THEN: The result should be a Path object
    assert isinstance(result, Path), 'The result should be a Path object'


def test_convert_value_setting_bool_str():
    """Test the Settings._convert_value() method when a setting is supposed to be a boolean"""
    # GIVEN: A settings object
    # WHEN: _convert_value() is run
    result = Settings()._convert_value('false', True)

    # THEN: The result should be False
    assert result is False, 'The result should be False'


def test_upgrade_dark_theme_to_ui_theme_true():
    """Test that the upgrade_dark_theme_to_ui_theme function returns UiTheme.QDarkStyle for True"""
    # GIVEN: The upgrade_dark_theme_to_ui_theme function
    # WHEN: upgrade_dark_theme_to_ui_theme is called with True
    result = upgrade_dark_theme_to_ui_theme(True)

    # THEN: UiTheme.QDarkStyle should be returned
    assert result == UiThemes.QDarkStyle


def test_upgrade_dark_theme_to_ui_theme_false():
    """Test that the upgrade_dark_theme_to_ui_theme function returns UiTheme.Automatic for False"""
    # GIVEN: The upgrade_dark_theme_to_ui_theme function
    # WHEN: upgrade_dark_theme_to_ui_theme is called with False
    result = upgrade_dark_theme_to_ui_theme(False)

    # THEN: UiTheme.QDarkStyle should be returned
    assert result == UiThemes.Automatic


def test_settings_pyqt5_pyside6_migration_ini():
    """Test that an ini file created by PyQt5 can be read by PySide6"""
    # WHEN: The system is using ini configuration
    # GIVEN: an ini file created by PyQt5 loaded by PySide6 (which is used now)
    with tempfile.TemporaryDirectory() as tmpdirname:
        tmp_ini_file_path = tmpdirname + '/OpenLP-3-1-3.ini'
        shutil.copyfile(str(RESOURCE_PATH / 'settings' / 'OpenLP-3-1-3.ini'), tmp_ini_file_path)

        settings = Settings(tmp_ini_file_path, QtCore.QSettings.IniFormat)
        settings = check_for_variant_migration(settings)

        # THEN: The migration of Variant based entries should be converted correctly (mostly enums)
        value = settings.value('custom/status')
        assert value == PluginStatus.Active


def _get_plist():
    """The settings of OpenLP 3.1.3 on a Mac, and what PySide6 saved for the same value"""
    values = plistlib.loads((RESOURCE_PATH / 'settings' / 'org.openlp.OpenLP-3-1-3.plist').read_bytes())
    content = pickle.dumps(PluginStatus.Active, 4).decode('latin-1').encode('utf-8')
    values['songs.status'] = b'@Variant(\x00\x00\x00\x7f\x00\x00\x00\x18PySide::PyObjectWrapper\x00\x00\x00\x00=' + \
        content + b')'
    return values


def test_enum_is_saved_as_number(tmp_path):
    """An object of Python could not be read by another version of Qt for Python"""
    settings = Settings(str(tmp_path / 'OpenLP.ini'), QtCore.QSettings.Format.IniFormat)
    settings.setValue('songs/status', PluginStatus.Active)
    settings.setValue('bibles/status', PluginStatus.Disabled)
    settings.sync()
    text = (tmp_path / 'OpenLP.ini').read_text()
    assert '@Variant' not in text and 'status=1' in text and 'status=-1' in text
    assert settings.value('songs/status') == PluginStatus.Active


def test_repair_mac_settings(tmp_path):
    """The plugins are on again, whichever version saved it, and the other settings stay as they are"""
    settings = Settings(str(tmp_path / 'OpenLP.ini'), QtCore.QSettings.Format.IniFormat)
    settings.setValue('core/language', 'it')
    values = _get_plist()
    values['advanced.other'] = b'@Variant(\x00\x00\x00\x7f\x80\x04cos\nsystem\n.)'
    with patch.object(modsettings, 'get_plist_values', return_value=values):
        modsettings.repair_mac_settings(settings)
    for plugin in ('songs', 'bibles', 'presentations', 'images', 'media', 'custom'):
        assert settings.value(f'{plugin}/status') == PluginStatus.Active, plugin
    assert settings.value('core/language') == 'it' and not settings.contains('advanced/other')


def test_repair_mac_settings_without_answer(tmp_path):
    """OpenLP starts although the settings can not be checked"""
    settings = Settings(str(tmp_path / 'OpenLP.ini'), QtCore.QSettings.Format.IniFormat)
    with patch.object(modsettings, 'get_plist_values', side_effect=subprocess.TimeoutExpired('defaults', 20)):
        modsettings.repair_mac_settings(settings)


def test_get_plist_values(tmp_path):
    """The system is asked for the settings of the applications, as the file can be an older one"""
    values = {'songs.status': 1}
    with patch.object(modsettings.subprocess, 'run') as mocked_run:
        mocked_run.return_value.stdout = plistlib.dumps(values)
        name = str(Path.home() / 'Library' / 'Preferences' / 'org.openlp.OpenLP Separato.plist')
        assert modsettings.get_plist_values(name) == values
    assert mocked_run.call_args.args[0][1:] == ['export', 'org.openlp.OpenLP Separato', '-']
    (tmp_path / 'a.plist').write_bytes(plistlib.dumps(values))
    assert modsettings.get_plist_values(str(tmp_path / 'a.plist')) == values
    assert modsettings.get_plist_values(str(tmp_path / 'b.plist')) == {}


@pytest.mark.skipif(not is_macosx(), reason='This test only works on macOs')
def test_settings_pyqt5_pyside6_migration_plist():
    """Test that an plist file created by PyQt5 can be read by PySide6"""
    # WHEN: The system is mac and therefore using plist format as the native format
    # GIVEN: an plist file created by PyQt5 loaded by PySide6 (which is used now)
    with tempfile.TemporaryDirectory() as tmpdirname:
        tmp_plist_file_path = tmpdirname + '/org.openlp.OpenLP-3-1-3.plist'
        shutil.copyfile(str(RESOURCE_PATH / 'settings' / 'org.openlp.OpenLP-3-1-3.plist'), tmp_plist_file_path)

        settings = Settings(tmp_plist_file_path, QtCore.QSettings.NativeFormat)
        settings = check_for_variant_migration(settings)

        # THEN: The migration of Variant based entries should be converted correctly (mostly enums)
        value = settings.value('custom/status')
        assert value == PluginStatus.Active


def test_settings_pyqt5_pyside6_migration_ini_missing():
    """Test that the ini migration can handle that there is no existing file"""
    # WHEN: The system is using ini configuration but no ini file already exists
    # GIVEN: an settings instance
    tmp_ini_file_path = str(RESOURCE_PATH / 'settings' / 'files-does-not-exists.ini')
    settings = Settings(tmp_ini_file_path, QtCore.QSettings.IniFormat)
    ret_settings = check_for_variant_migration(settings)

    # THEN: The returned settings object should be the same as the original
    assert settings == ret_settings


def test_contains(settings: Settings):
    """Test that only what was saved is there, whatever it is"""
    assert not settings.contains('advanced/data path') and not settings.contains('advanced')
    for value in ('text', '', None, 0, False, [], {'a': 1}):
        settings.setValue('advanced/data path', value)
        assert settings.contains('advanced/data path') is QtCore.QSettings.contains(settings, 'advanced/data path')
    settings.remove('advanced/data path')
    assert not settings.contains('advanced/data path')


def test_contains_from_another_thread(tmp_path: Path):
    """Test that OpenLP does not freeze when the remote looks for a setting while the settings are being saved"""
    code = """if True:
        import os, sys, threading, time
        from PySide6 import QtCore
        from openlp.core.common.settings import Settings
        app = QtCore.QCoreApplication([])
        settings = Settings(sys.argv[1], QtCore.QSettings.Format.IniFormat)
        def read():
            while True:
                settings.contains('a/b')
        threading.Thread(target=read, daemon=True).start()
        end = time.time() + 1.5
        while time.time() < end:
            for number in range(20):
                QtCore.QSettings.setValue(settings, f'a/{number}', {'x': object} if number % 2 else 'text')
            settings.sync()
        os._exit(0)
    """
    assert subprocess.run([sys.executable, '-c', code, str(tmp_path / 'a.ini')], timeout=30).returncode == 0


def test_library_is_on_by_default(settings):
    """The library is there without a saved status, and with one which can not be read. One which is off stays off."""
    for plugin in ('songs', 'bibles', 'presentations', 'images', 'media', 'custom'):
        assert settings.value(f'{plugin}/status') == PluginStatus.Active, plugin
        for unknown in (None, '@Variant(x)', b'\x80\x02c'):
            assert settings._convert_value(unknown, PluginStatus.Active) == PluginStatus.Active
    settings.setValue('songs/status', PluginStatus.Inactive)
    assert settings.value('songs/status') == PluginStatus.Inactive


def test_restore_library(settings):
    """An empty library is filled once, and after that what the user switches off stays off"""
    names = ('songs', 'bibles', 'images', 'media', 'custom')
    for name in names:
        settings.setValue(f'{name}/status', PluginStatus.Inactive)
    settings.restore_library()
    assert all(settings.value(f'{name}/status') == PluginStatus.Active for name in names)
    for name in names:
        settings.setValue(f'{name}/status', PluginStatus.Inactive)
    settings.restore_library()
    assert not any(settings.value(f'{name}/status') == PluginStatus.Active for name in names)


def test_restore_library_keeps_a_choice(settings):
    """A plugin which is off while others are on was switched off on purpose"""
    settings.setValue('images/status', PluginStatus.Inactive)
    settings.restore_library()
    assert settings.value('images/status') == PluginStatus.Inactive
    assert settings.value('songs/status') == PluginStatus.Active
