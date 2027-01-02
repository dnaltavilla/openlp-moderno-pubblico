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
Package to test the openlp.core.lib.separatecopy package.
"""
import pickle
import plistlib
import sqlite3
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from openlp.core.common import Singleton, applocation
from openlp.core.common.enum import PluginStatus
from openlp.core.common.i18n import UiStrings
from openlp.core.common.platform import is_win
from openlp.core.lib import separatecopy
from openlp.core.lib.separatecopy import PORTS, copy_data, copy_mac_settings, copy_settings, get_other_data_path, \
    list_files, offer_copy, set_ports
from openlp.core.server import Server


@pytest.fixture
def separate(tmp_path):
    """An OpenLP which was installed beside another one"""
    (tmp_path / 'separate.txt').write_text('OpenLP Separato\n', encoding='utf-8')
    with patch.object(applocation, 'separate_name', None), patch.object(applocation, 'PROGRAM_PATH', tmp_path), \
            patch.object(applocation, 'is_macosx', return_value=False), \
            patch.object(applocation.sys, 'frozen', True, create=True):
        yield tmp_path


@pytest.fixture
def other_data(tmp_path):
    """The data of the other OpenLP"""
    folder = tmp_path / 'other' / 'data'
    (folder / 'songs').mkdir(parents=True)
    (folder / 'images').mkdir()
    (folder / 'songs' / 'songs.sqlite-journal').write_text('')
    (folder / 'images' / 'a.jpg').write_bytes(b'picture')
    with sqlite3.connect(folder / 'songs' / 'songs.sqlite') as database:
        database.execute('CREATE TABLE songs (title TEXT)')
        database.execute("INSERT INTO songs VALUES ('One')")
    database.close()
    with sqlite3.connect(folder / 'images' / 'images.sqlite') as database:
        database.execute('CREATE TABLE item (name TEXT, file_path TEXT)')
        database.execute('INSERT INTO item VALUES (?, ?)', (str(folder / 'images' / 'a.jpg'), 'C:\\Pictures\\b.jpg'))
    database.close()
    return folder


def test_usual_name():
    """The usual OpenLP has no other name, and the usual identity"""
    with patch.object(applocation, 'separate_name', None):
        assert applocation.get_separate_name() == ''
        assert Server().id == 'OpenLPDual'


def test_separate_identity(separate):
    """An OpenLP beside another one has its own name, and is not taken for a second instance"""
    assert applocation.get_separate_name() == 'OpenLP Separato'
    assert Server().id != 'OpenLPDual'
    with patch.dict(Singleton._instances):
        Singleton._instances.pop(UiStrings, None)
        assert UiStrings().OpenLP == 'OpenLP Separato'


@pytest.mark.skipif(not is_win(), reason='It is only for Windows')
def test_separate_folder(separate):
    """The data and the log are not in the folder of the other one"""
    with patch.dict('os.environ', {'APPDATA': str(separate)}):
        for kind in (applocation.AppLocation.DataDir, applocation.AppLocation.CacheDir):
            assert separate / 'OpenLP Separato' in [*applocation.AppLocation.get_directory(kind).parents,
                                                    applocation.AppLocation.get_directory(kind)]


def test_separate_on_mac(tmp_path):
    """In an application for macOS the name is with the resources, and the data has a folder of its own"""
    (tmp_path / 'Resources').mkdir()
    (tmp_path / 'Resources' / 'separate.txt').write_text('OpenLP Separato\n', encoding='utf-8')
    with patch.object(applocation, 'separate_name', None), patch.object(applocation, 'is_macosx', return_value=True), \
            patch.object(applocation, 'is_win', return_value=False), \
            patch.object(applocation, 'FROZEN_APP_PATH', tmp_path / 'Frameworks'), \
            patch.object(applocation, 'PlatformDirs') as mocked_dirs, \
            patch.object(applocation.sys, 'frozen', True, create=True):
        mocked_dirs.side_effect = lambda name, multipath: MagicMock(user_data_dir=str(tmp_path / name))
        assert applocation.get_separate_name() == 'OpenLP Separato'
        assert applocation._get_os_dir_path(applocation.AppLocation.DataDir) == tmp_path / 'OpenLP Separato' / 'Data'


def test_other_data_on_mac(tmp_path):
    """The data of the other OpenLP is where it keeps it on macOS, unless the user has moved it"""
    (tmp_path / 'openlp' / 'Data').mkdir(parents=True)
    settings = MagicMock()
    settings.value.return_value = None
    with patch.object(separatecopy, 'is_macosx', return_value=True), \
            patch.object(separatecopy, 'PlatformDirs', side_effect=lambda name: MagicMock(
                user_data_dir=str(tmp_path / name))):
        assert get_other_data_path(settings) == tmp_path / 'openlp' / 'Data'


def test_copy_mac_settings():
    """The settings are copied as the system keeps them, without the folders and the ports of the other OpenLP"""
    other = {'core.has run wizard': True, 'advanced.data path': '/data', 'api.port': 4316, 'api.password': 'secret',
             'core.old': b'@Variant\x00\x0ePyQt_PyObjectx',
             'songs.status': b'@Variant(\x0ePyQt_PyObject' +
             pickle.dumps(PluginStatus.Active, 4).decode('latin-1').encode()}
    exports = {'org.openlp.OpenLP': other, 'org.openlp.OpenLP Separato': {'core.new': 1}}
    imported = {}

    def run(command, input=None, **_):
        assert command[0] == '/usr/bin/defaults'
        if command[1] == 'import':
            imported[command[2]] = plistlib.loads(input)
        return MagicMock(stdout=plistlib.dumps(exports[command[2]]))

    with patch.object(separatecopy, '_open_settings', side_effect=lambda name: MagicMock(
            fileName=lambda: str(Path.home() / 'Library' / 'Preferences' / f'org.openlp.{name}.plist'))), \
            patch.object(separatecopy.subprocess, 'run', side_effect=run):
        copy_mac_settings('OpenLP Separato')

    # Only the ones of the copy are written
    assert imported == {'org.openlp.OpenLP Separato': {
        'core.new': 1, 'core.has run wizard': True, 'api.password': 'secret',
        'core.old': b'@Variant\x00\tPyObjectx', 'songs.status': 1}}


def test_set_ports(settings):
    """The ports are not the ones of the other OpenLP, and what the user has chosen stays"""
    usual = {key: settings.value(key) for key in PORTS}
    settings.setValue('api/port', 5000)

    set_ports(settings)

    assert settings.value('api/port') == 5000
    assert not {settings.value(key) for key in PORTS} & set(usual.values())
    assert len({settings.value(key) for key in PORTS}) == len(PORTS)


def test_copy_data(other_data, tmp_path):
    """Everything is copied, the paths are the ones of the copy, and the original stays as it is"""
    before = {path: path.read_bytes() for path in other_data.rglob('*') if path.is_file()}
    new_folder = tmp_path / 'OpenLP Separato' / 'data'

    assert copy_data(list_files(other_data), other_data, new_folder) == []

    assert before == {path: path.read_bytes() for path in other_data.rglob('*') if path.is_file()}
    assert (new_folder / 'images' / 'a.jpg').read_bytes() == b'picture'
    assert not (new_folder / 'songs' / 'songs.sqlite-journal').exists()
    database = sqlite3.connect(new_folder / 'images' / 'images.sqlite')
    assert database.execute('SELECT name, file_path FROM item').fetchall() == \
        [(str(new_folder / 'images' / 'a.jpg'), 'C:\\Pictures\\b.jpg')]
    database.close()
    assert not new_folder.with_name('data-copy').exists()


def test_copy_data_in_use(other_data, tmp_path):
    """A database which the other OpenLP is using is copied too"""
    database = sqlite3.connect(other_data / 'songs' / 'songs.sqlite')
    database.execute('PRAGMA journal_mode=WAL')
    database.execute("INSERT INTO songs VALUES ('Two')")
    database.commit()

    copy_data(list_files(other_data), other_data, tmp_path / 'new')

    database.close()
    copy = sqlite3.connect(tmp_path / 'new' / 'songs' / 'songs.sqlite')
    assert copy.execute('SELECT title FROM songs').fetchall() == [('One',), ('Two',)]
    copy.close()


def test_copy_data_stopped(other_data, tmp_path):
    """Nothing remains when the user stops it"""
    new_folder = tmp_path / 'new' / 'data'
    progress = MagicMock(side_effect=[True, True, False])
    assert copy_data(list_files(other_data), other_data, new_folder, progress) is None
    assert not list((tmp_path / 'new').iterdir())


def test_copy_data_only_online(other_data, tmp_path):
    """A file which cannot be downloaded is left out, and the rest is copied"""
    new_folder = tmp_path / 'new' / 'data'
    with patch('openlp.core.lib.separatecopy.shutil.copy2', side_effect=OSError(22, 'The cloud operation failed')):
        assert copy_data(list_files(other_data), other_data, new_folder) == [other_data / 'images' / 'a.jpg']
    assert (new_folder / 'songs' / 'songs.sqlite').is_file()
    assert not (new_folder / 'images' / 'a.jpg').exists()


@pytest.mark.parametrize('name, error', [('shutil.copy2', OSError(28, 'No space')),
                                         ('_copy_database', sqlite3.OperationalError)])
def test_copy_data_fails(name, error, other_data, tmp_path):
    """Nothing remains when the disk is full or a database cannot be copied"""
    with patch('openlp.core.lib.separatecopy.' + name, side_effect=error), \
            pytest.raises((OSError, sqlite3.Error)):
        copy_data(list_files(other_data), other_data, tmp_path / 'new' / 'data')
    assert not list((tmp_path / 'new').iterdir())


@pytest.mark.skipif(not is_win(), reason='It is only for Windows')
def test_copy_settings():
    """The settings are copied as they are, without the folders and the ports of the other OpenLP"""
    import winreg
    path = 'Software\\OpenLP\\'
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, path + 'OpenLP test\\advanced') as key:
        winreg.SetValueEx(key, 'data path', 0, winreg.REG_SZ, 'C:\\Data')
        winreg.SetValueEx(key, 'bytes', 0, winreg.REG_BINARY, b'@Variant')
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, path + 'OpenLP test\\api') as key:
        winreg.SetValueEx(key, 'port', 0, winreg.REG_SZ, '4316')
        winreg.SetValueEx(key, 'twelve hour', 0, winreg.REG_SZ, 'false')
    try:
        with patch('openlp.core.lib.separatecopy.SETTINGS_PATH', path + 'OpenLP test copy\\'), \
                patch('openlp.core.lib.separatecopy.winreg.OpenKey',
                      side_effect=lambda root, name, _open=winreg.OpenKey: _open(
                          root, name.replace('OpenLP test copy\\OpenLP', 'OpenLP test'))):
            copy_settings('new')
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, path + 'OpenLP test copy\\new\\advanced') as key:
            assert winreg.QueryInfoKey(key)[1] == 1
            assert winreg.QueryValueEx(key, 'bytes') == (b'@Variant', winreg.REG_BINARY)
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, path + 'OpenLP test copy\\new\\api') as key:
            assert winreg.QueryInfoKey(key)[1] == 1
            assert winreg.QueryValueEx(key, 'twelve hour')[0] == 'false'
    finally:
        for name in ('OpenLP test\\advanced', 'OpenLP test\\api', 'OpenLP test', 'OpenLP test copy\\new\\advanced',
                     'OpenLP test copy\\new\\api', 'OpenLP test copy\\new', 'OpenLP test copy'):
            winreg.DeleteKey(winreg.HKEY_CURRENT_USER, path + name)


def test_offer_copy_only_once(settings):
    """It is only asked at the first start"""
    settings.setValue('core/has run wizard', True)
    with patch('openlp.core.lib.separatecopy.get_other_settings') as mocked_get_other_settings:
        assert offer_copy(settings) is False
    mocked_get_other_settings.assert_not_called()
