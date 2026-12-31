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
Backups of the data folder: one a day, when OpenLP is closed and something has changed.

A backup is a zip file next to the data folder. Everything which cannot be downloaded or made again is in it, with a
copy of the settings without the passwords.
"""
import hashlib
import json
import logging
import os
import shutil
import sqlite3
import tempfile
import time
import zipfile
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from PySide6 import QtCore

from openlp.core.common.applocation import AppLocation

log = logging.getLogger(__name__)

INFO_NAME = 'openlp-backup.json'
SETTINGS_NAME = 'OpenLP.conf'
DATA_PREFIX = 'data/'
# In the folder of a restore: it is being prepared, or the files are being replaced
PREPARING_NAME = 'preparing'
JOURNAL_NAME = 'restore.json'
DATABASE_SUFFIXES = ('.sqlite', '.bible', '.db')
# These can be downloaded or made again
SKIPPED_FOLDERS = ('thumbnails', 'remotes', 'speech', 'translationmodels', 'presenter',
                   'presenter-temporary', 'office', 'office-profile', 'office-import', '__pycache__')
# Compressing these again takes time and saves nothing
COMPRESSED_SUFFIXES = ('.jpg', '.jpeg', '.png', '.webp', '.gif', '.mp3', '.mp4', '.m4a', '.mkv', '.webm', '.zip',
                       '.otz', '.osz', '.pdf', '.pptx', '.odp', '.ogg', '.flac')
# Settings which belong to this installation, and are not restored
SKIPPED_SETTINGS = ('advanced/data path', 'advanced/is portable', 'core/application version', 'core/restore backup',
                    'core/restore backup settings', 'settings/version')


class BackupError(Exception):
    """
    The backup could not be made or restored
    """


class RestoreInterruptedError(BackupError):
    """
    The restore ended before it changed something
    """


@dataclass
class Backup:
    """
    A backup in the folder
    """
    path: Path
    created: datetime
    size: int
    kind: str
    signature: str


def get_backup_folder(settings):
    """
    The folder with the backups: the one the user has chosen, or one next to the data folder
    """
    folder = settings.value('core/backup folder')
    if folder:
        return Path(folder)
    data_path = Path(AppLocation.get_data_path())
    return data_path.with_name(data_path.name + '-backups')


def _get_files(data_path, backup_folder):
    """
    List the files to save

    :param data_path: The data folder
    :param backup_folder: The folder of the backups, which could be in the data folder
    """
    files = []
    for folder, folder_names, file_names in os.walk(data_path):
        folder_names[:] = sorted(name for name in folder_names
                                 if name not in SKIPPED_FOLDERS and Path(folder, name) != backup_folder)
        for name in sorted(file_names):
            if not name.endswith(('.lock', '.tmp', '-journal', '-wal', '-shm')):
                files.append(Path(folder, name))
    return files


def get_signature(files, data_path):
    """
    Make a text which changes whenever one of the files changes

    :param files: The files
    :param data_path: The data folder
    """
    digest = hashlib.sha256()
    for file_path in files:
        try:
            stat = file_path.stat()
        except OSError:
            continue
        digest.update(f'{file_path.relative_to(data_path).as_posix()}|{stat.st_size}|{stat.st_mtime_ns}\n'.encode())
    return digest.hexdigest()


def list_backups(folder):
    """
    List the backups in a folder, the newest first

    :param folder: The folder
    """
    backups = []
    for path in Path(folder).glob('OpenLP-*.zip'):
        try:
            with zipfile.ZipFile(path) as archive:
                info = json.loads(archive.read(INFO_NAME))
            backups.append(Backup(path, datetime.fromisoformat(info['created']), path.stat().st_size, info['kind'],
                                  info['signature']))
        except (OSError, zipfile.BadZipFile, KeyError, ValueError, TypeError):
            log.warning('Not a backup: %s', path)
    return sorted(backups, key=lambda backup: backup.created, reverse=True)


def _replace_file(path, target_path):
    """
    Move a file over another one. On Windows a virus scanner can keep a new file busy for a moment.
    """
    for attempt in range(10):
        try:
            os.replace(path, target_path)
            return
        except PermissionError:
            if attempt == 9:
                raise
            time.sleep(0.2)


def _write_database(archive, file_path, name, temp_folder):
    """
    Save a database. It can be in use, so it is copied by SQLite itself.
    """
    copy_path = Path(temp_folder, 'copy.sqlite')
    copy_path.unlink(missing_ok=True)
    source = sqlite3.connect(f'{file_path.resolve().as_uri()}?mode=ro', uri=True, timeout=5)
    try:
        target = sqlite3.connect(copy_path)
        try:
            source.backup(target)
        finally:
            target.close()
    finally:
        source.close()
    archive.write(copy_path, name)


def create_backup(settings, kind='manual', now=None):
    """
    Make a backup

    :param settings: The settings
    :param kind: 'auto', 'manual' or 'restore' for the one which is made before restoring another one
    :param now: The date and time of the backup
    :return: The path of the backup
    """
    now = now or datetime.now()
    data_path, folder = Path(AppLocation.get_data_path()), get_backup_folder(settings)
    files = _get_files(data_path, folder)
    signature = get_signature(files, data_path)
    path = folder / f'OpenLP-{now:%Y-%m-%d-%H%M%S}-{kind}.zip'
    number = 2
    while path.exists():
        path = folder / f'OpenLP-{now:%Y-%m-%d-%H%M%S}-{kind}-{number}.zip'
        number += 1
    # It gets its name only once it is complete
    part_path = path.with_suffix('.part')
    start = time.perf_counter()
    try:
        folder.mkdir(parents=True, exist_ok=True)
        for old_part_path in folder.glob('OpenLP-*.part'):
            old_part_path.unlink(missing_ok=True)
        with tempfile.TemporaryDirectory(prefix='openlp_backup_') as temp_folder, \
                zipfile.ZipFile(part_path, 'w', zipfile.ZIP_DEFLATED, compresslevel=1,
                                strict_timestamps=False) as archive:
            for file_path in files:
                name = DATA_PREFIX + file_path.relative_to(data_path).as_posix()
                if file_path.suffix.lower() in DATABASE_SUFFIXES and file_path.stat().st_size:
                    try:
                        _write_database(archive, file_path, name, temp_folder)
                        continue
                    except sqlite3.DatabaseError:
                        log.warning('Not a readable database, it is saved as it is: %s', file_path)
                is_compressed = file_path.suffix.lower() in COMPRESSED_SUFFIXES
                archive.write(file_path, name, zipfile.ZIP_STORED if is_compressed else zipfile.ZIP_DEFLATED)
            settings_path = Path(temp_folder, SETTINGS_NAME)
            _export_settings(settings, settings_path)
            archive.write(settings_path, SETTINGS_NAME)
            archive.writestr(INFO_NAME, json.dumps({'created': now.isoformat(timespec='seconds'), 'kind': kind,
                                                    'signature': signature}))
        _replace_file(part_path, path)
    except (OSError, sqlite3.Error, zipfile.BadZipFile) as error:
        part_path.unlink(missing_ok=True)
        raise BackupError(str(error)) from error
    log.info('Backup of %d files in %.1f s: %s', len(files), time.perf_counter() - start, path)
    return path


def _export_settings(settings, path):
    """
    Save the settings, without the passwords
    """
    exported = QtCore.QSettings(str(path), QtCore.QSettings.Format.IniFormat)
    for key in settings.allKeys():
        if not _is_secret(key):
            exported.setValue(key, QtCore.QSettings.value(settings, key))
    exported.setValue('settings/version', settings.value('settings/version'))
    exported.sync()


def _is_secret(key):
    """
    Is it the name of a setting which must not be copied?
    """
    return any(word in key.lower() for word in ('password', 'api key', 'token', 'secret'))


def auto_backup(settings, now=None):
    """
    Make the backup of the day, if it is time and something has changed, and remove the oldest ones

    :param settings: The settings
    :param now: The date and time
    :return: The path of the backup, or None if there was no need for one
    """
    if not settings.value('core/auto backup'):
        return None
    now = now or datetime.now()
    data_path, folder = Path(AppLocation.get_data_path()), get_backup_folder(settings)
    backups = list_backups(folder)
    if any(backup.kind == 'auto' and backup.created.date() == now.date() for backup in backups):
        return None
    if backups and backups[0].signature == get_signature(_get_files(data_path, folder), data_path):
        return None
    path = create_backup(settings, 'auto', now)
    # Only the automatic ones are removed, the user decides about the others
    for backup in [backup for backup in list_backups(folder) if backup.kind == 'auto'][
            max(1, settings.value('core/auto backup count')):]:
        try:
            backup.path.unlink()
        except OSError:
            log.exception('Could not remove an old backup')
    return path


def _replace_data(new_folder, data_path, old_folder):
    """
    Put the files of a folder in the data folder. It goes on where it was if it was interrupted: what is in its place
    is no longer in the folder.

    :param new_folder: The folder with the new files
    :param data_path: The data folder
    :param old_folder: Where the files which are replaced are kept in the meantime
    """
    for new_path in sorted(new_path for new_path in new_folder.rglob('*') if new_path.is_file()):
        target_path = data_path / new_path.relative_to(new_folder)
        target_path.parent.mkdir(parents=True, exist_ok=True)
        # A database can have more files, which do not belong to the new one
        for suffix in ('', '-journal', '-wal', '-shm'):
            old_path = target_path.with_name(target_path.name + suffix)
            if old_path.exists():
                kept_path = old_folder / old_path.relative_to(data_path)
                kept_path.parent.mkdir(parents=True, exist_ok=True)
                _replace_file(old_path, kept_path)
        _replace_file(new_path, target_path)


def _put_back(names, new_folder, data_path, old_folder):
    """
    Undo what _replace_data has done until now. The new files go back where they were, so that the restore can still
    be ended if this is interrupted too.

    :param names: The names of all the new files, relative to their folder
    """
    for name in names:
        new_path, target_path = new_folder / name, data_path / name
        if not new_path.exists() and target_path.exists():
            _replace_file(target_path, new_path)
    for kept_path in [path for path in old_folder.rglob('*') if path.is_file()]:
        _replace_file(kept_path, data_path / kept_path.relative_to(old_folder))


def _write_safely(path, text):
    """
    Write a small file which is there completely or not at all, also when the computer is switched off
    """
    part_path = path.with_name(path.name + '.part')
    with part_path.open('w', encoding='utf-8') as part_file:
        part_file.write(text)
        part_file.flush()
        os.fsync(part_file.fileno())
    _replace_file(part_path, path)


def _get_restore_folder():
    """
    The folder for the files of a restore. It is in the same place as the data folder, so that they only have to be
    renamed.
    """
    data_path = Path(AppLocation.get_data_path())
    return data_path.with_name(data_path.name + '-restore')


def _end_preparation(folder):
    """
    Remove what a restore has prepared
    """
    (folder / PREPARING_NAME).unlink(missing_ok=True)
    shutil.rmtree(folder, ignore_errors=True)


def restore_backup(settings, path, with_settings=False):
    """
    Put the files of a backup back in the data folder. The databases must not be open. The files which are not in the
    backup stay as they are, and the current data is saved in another backup first.

    All the files are replaced or none. If OpenLP or the computer stops in the middle, restore_pending_backup does the
    rest at the next start.

    :param settings: The settings
    :param path: The backup
    :param with_settings: Restore the settings too
    """
    folder = _get_restore_folder()
    try:
        with zipfile.ZipFile(path) as archive:
            json.loads(archive.read(INFO_NAME))
            names = [name for name in archive.namelist() if name.startswith(DATA_PREFIX) and not name.endswith('/')]
            shutil.rmtree(folder, ignore_errors=True)
            folder.mkdir(parents=True, exist_ok=True)
            (folder / PREPARING_NAME).touch()
            create_backup(settings, 'restore')
            # This also checks that no file is damaged, before anything is changed
            archive.extractall(folder, [*names, SETTINGS_NAME])
        for name in names:
            # They have to be on the disk before the old ones are moved
            with (folder / name).open('rb+') as new_file:
                os.fsync(new_file.fileno())
        # From here on the restore is ended at the next start if it is interrupted
        _write_safely(folder / JOURNAL_NAME, json.dumps(
            {'path': str(path), 'with_settings': bool(with_settings),
             'names': [name[len(DATA_PREFIX):] for name in names]}))
        _finish_restore(settings, folder)
    except (OSError, KeyError, ValueError, zipfile.BadZipFile) as error:
        raise BackupError(str(error)) from error
    finally:
        # The old files are still in the folder if they could not be put back
        if not (folder / JOURNAL_NAME).exists():
            _end_preparation(folder)


def _finish_restore(settings, folder):
    """
    Put the prepared files in their place, or everything as it was if there is a problem with one

    :param settings: The settings
    :param folder: The folder of the restore
    :return: The path of the backup
    """
    journal = json.loads((folder / JOURNAL_NAME).read_text(encoding='utf-8'))
    paths = folder / DATA_PREFIX, Path(AppLocation.get_data_path()), folder / 'old'
    try:
        _replace_data(*paths)
    except OSError:
        _put_back(journal['names'], *paths)
        (folder / JOURNAL_NAME).unlink()
        raise
    if journal['with_settings']:
        _import_settings(settings, folder / SETTINGS_NAME)
    (folder / JOURNAL_NAME).unlink()
    return Path(journal['path'])


def _import_settings(settings, path):
    """
    Put the settings of a backup back
    """
    saved = QtCore.QSettings(str(path), QtCore.QSettings.Format.IniFormat)
    if int(saved.value('settings/version', -1)) != settings.value('settings/version'):
        log.warning('The settings of the backup are the ones of another version, they are not restored')
        return
    for key in saved.allKeys():
        if key not in SKIPPED_SETTINGS and not _is_secret(key):
            QtCore.QSettings.setValue(settings, key, saved.value(key))
    settings.sync()


def restore_pending_backup(settings):
    """
    Restore the backup which the user has chosen the last time, or end a restore which was interrupted. This has to be
    called before the databases are opened.

    :param settings: The settings
    :return: None if there was nothing to do, otherwise the path of the backup
    """
    folder = _get_restore_folder()
    if (folder / JOURNAL_NAME).exists():
        log.warning('The last restore was interrupted, it goes on')
        try:
            return _finish_restore(settings, folder)
        except (OSError, KeyError, ValueError) as error:
            raise BackupError(str(error)) from error
        finally:
            if not (folder / JOURNAL_NAME).exists():
                _end_preparation(folder)
    was_interrupted = (folder / PREPARING_NAME).exists()
    if was_interrupted:
        _end_preparation(folder)
    pending = settings.value('core/restore backup')
    if not pending:
        if was_interrupted:
            raise RestoreInterruptedError('The restore was interrupted before anything was changed')
        return None
    with_settings = settings.value('core/restore backup settings')
    # Whatever happens, it is not tried again at every start
    settings.setValue('core/restore backup', '')
    settings.sync()
    restore_backup(settings, Path(pending), with_settings)
    return Path(pending)
