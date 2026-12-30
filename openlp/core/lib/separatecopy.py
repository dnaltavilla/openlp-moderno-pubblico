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
An OpenLP which is installed beside another one and shares nothing with it: it has its own name, data, settings and
network ports. The installer makes it, with a file beside the program (see get_separate_name).

At its first start it can copy the data of the other OpenLP, which is only read.
"""
import errno
import logging
import os
import plistlib
import shutil
import sqlite3
import subprocess
import tempfile
from pathlib import Path

from platformdirs import PlatformDirs
from PySide6 import QtCore, QtWidgets

from openlp.core.common.applocation import AppLocation, get_separate_name
from openlp.core.common.i18n import LanguageManager, translate
from openlp.core.common.json import OpenLPJSONDecoder
from openlp.core.common.platform import is_macosx, is_win
from openlp.core.common.settings import migrate_plist_value

if is_win():
    import winreg

log = logging.getLogger(__name__)

SETTINGS_PATH = 'Software\\OpenLP\\'
# On macOS the settings are kept with the domain, see run_openlp
DOMAIN = 'openlp.org'
PORTS = ('api/port', 'api/websocket port', 'core/screen share port', 'guests/port')
# Far enough from the ports of the other OpenLP, which are four in a row
PORT_DISTANCE = 10
# What says where the other OpenLP keeps its files must not be used by this one
NOT_COPIED = ('advanced/data path', 'advanced/is portable', 'core/backup folder', 'core/restore backup', *PORTS)
DATABASE_SUFFIXES = ('.sqlite', '.bible', '.db')
# How many of the files which were not copied are shown
MAX_NAMES = 5
SKIPPED_SUFFIXES = ('.lock', '.tmp', '-journal', '-wal', '-shm')


def set_up_temp_folder(name):
    """
    Use a temporary folder which the other OpenLP does not empty
    """
    folder = Path(tempfile.gettempdir()) / name
    folder.mkdir(parents=True, exist_ok=True)
    tempfile.tempdir = str(folder)


def set_ports(settings):
    """
    Choose the ports, unless the user has already done it
    """
    for key in PORTS:
        if not settings.contains(key):
            settings.setValue(key, settings.value(key) + PORT_DISTANCE)


def _open_settings(name):
    """
    Open the settings of an OpenLP

    :param name: Its name
    """
    settings = QtCore.QSettings(QtCore.QSettings.Format.NativeFormat, QtCore.QSettings.Scope.UserScope,
                                DOMAIN if is_macosx() else 'OpenLP', name)
    # The ones of the whole system are not of OpenLP
    settings.setFallbacksEnabled(False)
    return settings


def get_other_settings():
    """
    Get the settings of the other OpenLP

    :return: The settings, or None if it has never been used
    """
    settings = _open_settings('OpenLP')
    return settings if str(settings.value('core/has run wizard')).lower() == 'true' else None


def get_other_data_path(settings):
    """
    Get the data folder of the other OpenLP

    :param settings: Its settings
    :return: The path, or None if it is not there
    """
    value = settings.value('advanced/data path')
    if value:
        try:
            path = Path(OpenLPJSONDecoder().decode(value) if str(value).startswith('{') else value)
        except (TypeError, ValueError):
            log.exception('The data folder of the other OpenLP is not known')
            return None
    elif is_macosx():
        path = Path(PlatformDirs('openlp').user_data_dir, 'Data')
    else:
        path = Path(os.environ['APPDATA'], 'openlp', 'data')
    return path if path.is_dir() else None


def list_files(folder):
    """
    List the files to copy, with their sizes
    """
    return [(path, path.stat().st_size) for path in sorted(folder.rglob('*'))
            if path.is_file() and not path.name.endswith(SKIPPED_SUFFIXES)]


def _copy_database(path, new_path):
    """
    Copy a database. The other OpenLP can be using it, so this is done by SQLite.
    """
    source = sqlite3.connect(f'{path.resolve().as_uri()}?mode=ro', uri=True, timeout=5)
    try:
        target = sqlite3.connect(new_path)
        try:
            source.backup(target)
        finally:
            target.close()
    finally:
        source.close()


def copy_data(files, folder, new_folder, progress=None):
    """
    Copy the data. A file which cannot be read is left out, as the ones which are only online can be, but without a
    database nothing is copied.

    :param files: The files with their sizes
    :param folder: The data folder of the other OpenLP
    :param new_folder: The data folder of this one
    :param progress: Called with the size of what has been copied. It returns whether to go on.
    :return: The files which were left out, or None when the user stopped it
    """
    temp_folder = new_folder.with_name(new_folder.name + '-copy')
    shutil.rmtree(temp_folder, ignore_errors=True)
    done = 0
    left_out = []
    try:
        for path, size in files:
            if progress and not progress(done):
                return None
            new_path = temp_folder / path.relative_to(folder)
            new_path.parent.mkdir(parents=True, exist_ok=True)
            if path.suffix in DATABASE_SUFFIXES:
                _copy_database(path, new_path)
                change_paths(new_path, folder, new_folder)
            else:
                try:
                    shutil.copy2(path, new_path)
                except OSError as error:
                    if error.errno == errno.ENOSPC:
                        raise
                    log.warning('%s was not copied: %s', path, error)
                    new_path.unlink(missing_ok=True)
                    left_out.append(path)
            done += size
        temp_folder.mkdir(parents=True, exist_ok=True)
        if new_folder.exists():
            # It was made just now, for the first start. What is in it is not lost.
            for path in new_folder.iterdir():
                if not (temp_folder / path.name).exists():
                    shutil.move(path, temp_folder / path.name)
            shutil.rmtree(new_folder)
        temp_folder.rename(new_folder)
        return left_out
    finally:
        shutil.rmtree(temp_folder, ignore_errors=True)


def change_paths(database_path, folder, new_folder):
    """
    Some pictures and videos are remembered with their whole path. When it is in the data folder, it has to be the one
    of the copy.
    """
    old, new = str(folder) + os.sep, str(new_folder) + os.sep
    database = sqlite3.connect(database_path)
    try:
        with database:
            tables = [row[0] for row in database.execute("SELECT name FROM sqlite_master WHERE type = 'table'")]
            if 'item' not in tables:
                return
            columns = [row[1] for row in database.execute('PRAGMA table_info("item")')]
            for column in {'name', 'file_path'}.intersection(columns):
                database.execute(f'UPDATE item SET "{column}" = ? || substr("{column}", ?) '
                                 f'WHERE substr("{column}", 1, ?) = ?', (new, len(old) + 1, len(old), old))
    finally:
        database.close()


def copy_settings(name):
    """
    Copy the settings of the other OpenLP as they are saved, whatever version has written them

    :param name: The name of this OpenLP
    """
    def copy_key(path, new_path, section=''):
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, path) as key, \
                winreg.CreateKey(winreg.HKEY_CURRENT_USER, new_path) as new_key:
            folder_count, value_count, _ = winreg.QueryInfoKey(key)
            for index in range(value_count):
                value_name, value, kind = winreg.EnumValue(key, index)
                if section + value_name not in NOT_COPIED:
                    winreg.SetValueEx(new_key, value_name, 0, kind, value)
            for folder in [winreg.EnumKey(key, index) for index in range(folder_count)]:
                copy_key(f'{path}\\{folder}', f'{new_path}\\{folder}', f'{section}{folder}/')
    if is_macosx():
        copy_mac_settings(name)
    else:
        copy_key(SETTINGS_PATH + 'OpenLP', SETTINGS_PATH + name)


def copy_mac_settings(name):
    """
    Copy the settings as the system keeps them. This is done by its own tool, as it does not always write them at once
    in their files.

    :param name: The name of this OpenLP
    """
    def get_values(domain):
        result = subprocess.run(['/usr/bin/defaults', 'export', domain, '-'], capture_output=True, check=True)
        return plistlib.loads(result.stdout) if result.stdout else {}
    domain, new_domain = (Path(_open_settings(other).fileName()).stem for other in ('OpenLP', name))
    # The system has dots where the settings have slashes
    values = {key: migrate_plist_value(value) for key, value in get_values(domain).items()
              if key.replace('.', '/') not in NOT_COPIED}
    subprocess.run(['/usr/bin/defaults', 'import', new_domain, '-'], check=True, capture_output=True,
                   input=plistlib.dumps({**get_values(new_domain), **values}))


def offer_copy(settings):
    """
    At the first start, ask whether to begin with the data of the other OpenLP

    :param settings: The settings of this OpenLP
    :return: Whether the data was copied
    """
    if not (is_win() or is_macosx()) or settings.value('core/has run wizard'):
        return False
    other_settings = get_other_settings()
    folder = get_other_data_path(other_settings) if other_settings else None
    if not folder:
        return False
    # The language is chosen later, but the user has already chosen the one of the other OpenLP
    language = str(other_settings.value('core/language') or '')
    if not language or language.startswith('['):
        language = QtCore.QLocale.system().name()[:2]
    translators = [translator for translator in LanguageManager.get_translators(language) if not translator.isEmpty()]
    for translator in translators:
        QtWidgets.QApplication.installTranslator(translator)
    try:
        return _ask_and_copy(settings, folder)
    finally:
        for translator in translators:
            QtWidgets.QApplication.removeTranslator(translator)


def _ask_and_copy(settings, folder):
    """
    Ask, and copy the data and the settings
    """
    name = get_separate_name()
    answer = QtWidgets.QMessageBox.question(None, name, translate(
        'OpenLP.SeparateCopy', 'This copy of OpenLP is independent of the one already on this computer.\n\nCopy its '
        'songs, Bibles, images, themes and settings to begin with? The original data is not changed.'))
    if answer != QtWidgets.QMessageBox.StandardButton.Yes:
        return False
    dialog = QtWidgets.QProgressDialog(translate('OpenLP.SeparateCopy', 'Copying the data...'), '', 0, 1000)
    # Who presses Return twice at the question does not want to stop it
    cancel_button = QtWidgets.QPushButton(translate('OpenLP.SeparateCopy', 'Cancel'), dialog)
    cancel_button.setAutoDefault(False)
    dialog.setCancelButton(cancel_button)
    dialog.setWindowTitle(name)
    dialog.setWindowModality(QtCore.Qt.WindowModality.ApplicationModal)
    dialog.setMinimumDuration(0)
    dialog.setAutoClose(False)
    dialog.setAutoReset(False)
    dialog.setMinimumWidth(420)
    try:
        files = list_files(folder)
        total = sum(size for _, size in files) or 1
        new_folder = Path(AppLocation.get_directory(AppLocation.DataDir))
        new_folder.parent.mkdir(parents=True, exist_ok=True)
        if shutil.disk_usage(new_folder.parent).free < total * 1.1:
            raise OSError(translate('OpenLP.SeparateCopy', 'There is not enough space on the disk.'))

        def progress(done):
            dialog.setValue(int(done * 1000 / total))
            QtWidgets.QApplication.processEvents()
            return not dialog.wasCanceled()

        left_out = copy_data(files, folder, new_folder, progress)
        if left_out is None:
            return False
        copy_settings(name)
        settings.sync()
        dialog.close()
        if left_out:
            names = '\n'.join(str(path.relative_to(folder)) for path in left_out[:MAX_NAMES])
            QtWidgets.QMessageBox.information(None, name, translate(
                'OpenLP.SeparateCopy', 'The data has been copied, except the files which could not be read '
                '({count}):\n\n{names}').format(count=len(left_out), names=names))
        return True
    except (OSError, sqlite3.Error, subprocess.CalledProcessError) as error:
        log.exception('The data of the other OpenLP could not be copied')
        QtWidgets.QMessageBox.critical(None, name, translate(
            'OpenLP.SeparateCopy', 'The data could not be copied:\n{error}\n\nOpenLP starts without it.').format(
                error=error))
        return False
    finally:
        dialog.close()
