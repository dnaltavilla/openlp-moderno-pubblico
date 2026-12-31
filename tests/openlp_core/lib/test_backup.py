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
Test the backups of the data folder
"""
import sqlite3
import zipfile
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from PySide6 import QtWidgets

from openlp.core.app import restore_backup_on_start
from openlp.core.common.settings import Settings
from openlp.core.lib import backup
from openlp.core.ui.backupform import BackupForm
from openlp.core.ui.mainwindow import MainWindow

NOW = datetime(2026, 1, 25, 12, 0)


def _write_song(data_path: Path, title: str):
    connection = sqlite3.connect(data_path / 'songs' / 'songs.sqlite')
    connection.execute('CREATE TABLE IF NOT EXISTS songs (title TEXT)')
    connection.execute('DELETE FROM songs')
    connection.execute('INSERT INTO songs VALUES (?)', (title,))
    connection.commit()
    connection.close()


def _read_song(data_path: Path):
    connection = sqlite3.connect(data_path / 'songs' / 'songs.sqlite')
    try:
        return connection.execute('SELECT title FROM songs').fetchone()[0]
    finally:
        connection.close()


@pytest.fixture()
def data_path(tmp_path: Path, settings: Settings):
    path = tmp_path / 'data'
    for folder in ('songs', 'remotes', 'images/thumbnails', 'themes/Blu'):
        (path / folder).mkdir(parents=True)
    _write_song(path, 'Così')
    for name in ('remotes/remote.zip', 'images/thumbnails/1.png', 'images/foto.jpg', 'themes/Blu/Blu.json'):
        (path / name).write_text(name)
    with patch('openlp.core.lib.backup.AppLocation.get_data_path', return_value=path):
        yield path


def test_create(data_path: Path, settings: Settings):
    """The data is saved while the database is in use, without passwords and without what can be downloaded"""
    settings.setValue('songs/songselect password', 'segreto')
    settings.setValue('songs/songselect username', 'utente')
    connection = sqlite3.connect(data_path / 'songs' / 'songs.sqlite')
    connection.execute('SELECT * FROM songs').fetchall()
    path = backup.create_backup(settings, now=NOW)
    connection.close()
    assert path.parent == data_path.with_name('data-backups')
    with zipfile.ZipFile(path) as archive:
        assert set(archive.namelist()) == {'data/songs/songs.sqlite', 'data/images/foto.jpg',
                                           'data/themes/Blu/Blu.json', 'OpenLP.conf', 'openlp-backup.json'}
        text = archive.read('OpenLP.conf').decode()
    assert 'utente' in text and 'segreto' not in text
    assert [(entry.path, entry.created, entry.kind) for entry in backup.list_backups(path.parent)] == \
        [(path, NOW, 'manual')]


def test_auto(data_path: Path, settings: Settings):
    """There is one a day, when something has changed, and the oldest ones are removed"""
    settings.setValue('core/auto backup count', 2)
    manual_path = backup.create_backup(settings, now=NOW - timedelta(days=9))
    assert backup.auto_backup(settings, NOW) is None, 'nothing has changed'
    paths = []
    for day in range(3):
        _write_song(data_path, f'Canto {day}' * (day + 1))
        (data_path / 'images' / f'{day}.jpg').write_text('x')
        paths.append(backup.auto_backup(settings, NOW + timedelta(days=day)))
        (data_path / 'images' / f'{day}b.jpg').write_text('x')
        assert backup.auto_backup(settings, NOW + timedelta(days=day, hours=1)) is None, 'once a day'
    assert [path.exists() for path in paths] == [False, True, True]
    assert manual_path.exists()
    settings.setValue('core/auto backup', False)
    assert backup.auto_backup(settings, NOW + timedelta(days=9)) is None


def test_restore(data_path: Path, settings: Settings):
    """The data and the settings come back, once, and the data which was there is saved too"""
    settings.setValue('songs/uppercase songs', True)
    path = backup.create_backup(settings, now=NOW)
    _write_song(data_path, 'Altro')
    (data_path / 'images' / 'nuova.jpg').write_text('x')
    settings.setValue('songs/uppercase songs', False)
    settings.setValue('core/restore backup', str(path))
    settings.setValue('core/restore backup settings', True)
    with patch('openlp.core.app.QtWidgets.QMessageBox') as box:
        restore_backup_on_start(settings)
        restore_backup_on_start(settings)
    box.information.assert_called_once()
    assert _read_song(data_path) == 'Così'
    assert settings.value('songs/uppercase songs') is True
    assert (data_path / 'images' / 'nuova.jpg').exists()
    newest = backup.list_backups(path.parent)[0]
    assert newest.kind == 'restore'
    backup.restore_backup(settings, newest.path)
    assert _read_song(data_path) == 'Altro'
    assert not data_path.with_name('data-restore').exists()


def test_restore_damaged(data_path: Path, settings: Settings):
    """Nothing changes when the backup is damaged"""
    path = backup.create_backup(settings, now=NOW)
    _write_song(data_path, 'Altro')
    content = bytearray(path.read_bytes())
    with zipfile.ZipFile(path) as archive:
        content[archive.getinfo('data/themes/Blu/Blu.json').header_offset + 60] ^= 0xff
    path.write_bytes(content)
    with pytest.raises(backup.BackupError):
        backup.restore_backup(settings, path)
    assert _read_song(data_path) == 'Altro'
    settings.setValue('core/restore backup', str(path))
    with patch('openlp.core.app.QtWidgets.QMessageBox') as box:
        restore_backup_on_start(settings)
    box.critical.assert_called_once()
    assert settings.value('core/restore backup') == ''


def test_restore_busy_file(data_path: Path, settings: Settings):
    """Everything stays as it was when one of the files cannot be replaced"""
    path = backup.create_backup(settings, now=NOW)
    _write_song(data_path, 'Altro')
    (data_path / 'images' / 'foto.jpg').write_text('altra')
    replace = backup._replace_file

    def replace_file(source: Path, target: Path):
        if target == data_path / 'themes' / 'Blu' / 'Blu.json' and 'old' not in source.parts:
            raise PermissionError('busy')
        replace(source, target)

    with patch('openlp.core.lib.backup._replace_file', side_effect=replace_file), pytest.raises(backup.BackupError):
        backup.restore_backup(settings, path)
    assert _read_song(data_path) == 'Altro'
    assert (data_path / 'images' / 'foto.jpg').read_text() == 'altra'
    assert (data_path / 'themes' / 'Blu' / 'Blu.json').read_text() == 'themes/Blu/Blu.json'


def test_no_space(data_path: Path, settings: Settings):
    """A backup which could not be finished leaves nothing behind"""
    with patch('openlp.core.lib.backup.os.replace', side_effect=OSError('full')), \
            pytest.raises(backup.BackupError):
        backup.create_backup(settings, now=NOW)
    assert list(data_path.with_name('data-backups').iterdir()) == []


def test_close_does_not_fail(settings: Settings):
    """OpenLP closes even if the backup fails, and makes none when another one is about to be restored"""
    window = MagicMock(settings=settings)
    with patch('openlp.core.ui.mainwindow.auto_backup', side_effect=OSError) as mocked_backup:
        MainWindow.make_auto_backup(window)
        window.log_exception.assert_called_once()
        settings.setValue('core/restore backup', 'x.zip')
        MainWindow.make_auto_backup(window)
    mocked_backup.assert_called_once()


@pytest.mark.parametrize('has_closed', [True, False])
def test_form(has_closed: bool, data_path: Path, settings: Settings, registry):
    """A backup is made and chosen in the window. It is forgotten if the user does not close OpenLP."""
    main_window = MagicMock()
    main_window.close.return_value = has_closed
    registry.register('main_window', main_window)
    form = BackupForm()
    form.load()
    assert form.restore_button.isEnabled() is False
    form.create_button.click()
    form.backup_list.topLevelItem(0).setSelected(True)
    with patch('openlp.core.ui.backupform.QtWidgets.QMessageBox.question',
               return_value=QtWidgets.QMessageBox.StandardButton.Yes):
        form.restore_button.click()
    path = str(backup.list_backups(data_path.with_name('data-backups'))[0].path)
    assert settings.value('core/restore backup') == (path if has_closed else '')


class PowerCut(BaseException):
    """Nothing can catch it, as when the computer is switched off"""


@pytest.mark.parametrize('moves', range(6))
def test_restore_interrupted(moves: int, data_path: Path, settings: Settings):
    """A restore which ended suddenly goes on at the next start, and never leaves a mixture of old and new files"""
    settings.setValue('songs/uppercase songs', True)
    path = backup.create_backup(settings, now=NOW)
    _write_song(data_path, 'Altro')
    (data_path / 'images' / 'foto.jpg').write_text('altra')
    (data_path / 'themes' / 'Blu' / 'Blu.json').unlink()
    settings.setValue('songs/uppercase songs', False)
    settings.setValue('core/restore backup', str(path))
    settings.setValue('core/restore backup settings', True)
    replace, count = backup._replace_file, []

    def replace_file(source: Path, target: Path):
        if data_path in (*source.parents, *target.parents):
            if len(count) == moves:
                raise PowerCut
            count.append(target)
        replace(source, target)

    with patch('openlp.core.lib.backup._replace_file', side_effect=replace_file):
        if moves < 5:
            with pytest.raises(PowerCut):
                backup.restore_pending_backup(settings)
        else:
            backup.restore_pending_backup(settings)
    with patch('openlp.core.app.QtWidgets.QMessageBox') as box:
        restore_backup_on_start(settings)
    assert box.information.call_count == (moves < 5)
    box.critical.assert_not_called()
    assert _read_song(data_path) == 'Così'
    assert (data_path / 'images' / 'foto.jpg').read_text() == 'images/foto.jpg'
    assert (data_path / 'themes' / 'Blu' / 'Blu.json').exists()
    assert settings.value('songs/uppercase songs') is True
    assert not data_path.with_name('data-restore').exists()


def test_restore_interrupted_before(data_path: Path, settings: Settings):
    """The user is told, once, that a restore ended before it changed something"""
    path = backup.create_backup(settings, now=NOW)
    _write_song(data_path, 'Altro')
    settings.setValue('core/restore backup', str(path))
    with patch('openlp.core.lib.backup.zipfile.ZipFile.extractall', side_effect=PowerCut), \
            patch('openlp.core.lib.backup.shutil.rmtree'), pytest.raises(PowerCut):
        # The computer has no time to tidy up either
        with patch('openlp.core.lib.backup._end_preparation'):
            backup.restore_pending_backup(settings)
    with patch('openlp.core.app.QtWidgets.QMessageBox') as box:
        restore_backup_on_start(settings)
        restore_backup_on_start(settings)
    box.critical.assert_called_once()
    box.information.assert_not_called()
    assert _read_song(data_path) == 'Altro'
    assert not data_path.with_name('data-restore').exists()


def test_restore_can_not_go_back(data_path: Path, settings: Settings):
    """The old files are not deleted when they could not be put back either, and the next start ends the restore"""
    path = backup.create_backup(settings, now=NOW)
    _write_song(data_path, 'Altro')
    replace, count = backup._replace_file, []

    def replace_file(source: Path, target: Path):
        if data_path in (*source.parents, *target.parents):
            count.append(target)
            if len(count) > 5:
                raise PermissionError('busy')
        replace(source, target)

    with patch('openlp.core.lib.backup._replace_file', side_effect=replace_file), pytest.raises(backup.BackupError):
        backup.restore_backup(settings, path)
    assert any(data_path.with_name('data-restore').rglob('*'))
    assert backup.restore_pending_backup(settings) == path
    assert _read_song(data_path) == 'Così'
