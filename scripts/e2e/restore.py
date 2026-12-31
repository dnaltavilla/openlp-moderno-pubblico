"""
Restore a backup with the built program, as on a new computer, also when the restore was interrupted (Windows).

    python restore.py <repo> <OpenLP.exe> [backup.zip]

Without a backup a small one is made. A backup of the user is only read. The data is thrown away at the end.
"""
import atexit
import ctypes
import json
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
import zipfile
from ctypes import wintypes
from pathlib import Path

import requests
from PySide6 import QtCore, QtGui

PORT = 4394
URL = f'http://127.0.0.1:{PORT}'
WORK = Path(tempfile.mkdtemp(prefix='openlp_restore_'))
user32 = ctypes.windll.user32
http = requests.Session()
http.trust_env = False
failed = []


def check(name, is_ok, info=''):
    print('PASS' if is_ok else 'FAIL', name, '' if is_ok else info, flush=True)
    if not is_ok:
        failed.append(name)


def make_backup(path):
    """A song and a theme, whose small picture is not in the backup as in those of OpenLP"""
    database = WORK / 'songs.sqlite'
    connection = sqlite3.connect(database)
    connection.execute('CREATE TABLE marker (x)')
    connection.commit()
    connection.close()
    picture = WORK / 'Prova.png'
    image = QtGui.QImage(320, 180, QtGui.QImage.Format.Format_RGB32)
    image.fill(QtGui.QColor('blue'))
    image.save(str(picture))
    with zipfile.ZipFile(path, 'w') as archive:
        archive.writestr('openlp-backup.json', json.dumps({'created': '2026-01-01T10:00:00', 'kind': 'manual',
                                                           'signature': ''}))
        archive.writestr('OpenLP.conf', '[settings]\nversion=4\n')
        archive.write(database, 'data/marker/marker.sqlite')
        archive.write(picture, 'data/themes/Prova.png')
        archive.writestr('data/themes/Prova/Prova.json', json.dumps({'theme_name': 'Prova'}))


def close_messages(pid, titles):
    @ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)
    def look(window, _):
        owner = wintypes.DWORD()
        user32.GetWindowThreadProcessId(window, ctypes.byref(owner))
        title = ctypes.create_unicode_buffer(200)
        user32.GetWindowTextW(window, title, 200)
        if owner.value == pid and user32.IsWindowVisible(window) and title.value:
            titles.append(title.value)
            if title.value == 'Backup':
                user32.PostMessageW(window, 0x100, 0x1B, 0)
        return True
    user32.EnumWindows(look, 0)


def start(program, name, backup=None):
    """Start OpenLP and wait until it answers"""
    root = WORK / name
    (root / 'Data').mkdir(parents=True, exist_ok=True)
    settings = QtCore.QSettings(str(root / 'Data' / 'OpenLP.ini'), QtCore.QSettings.Format.IniFormat)
    values = {'core/has run wizard': True, 'core/show splash': False, 'core/tour version': 99, 'core/language': 'it',
              'core/application version': VERSION, 'core/display on monitor': False, 'core/update check': False,
              'advanced/enable exit confirmation': False, 'songs/status': 1, 'api/port': PORT,
              'api/websocket port': PORT + 1, 'api/ip address': '127.0.0.1', 'api/password': 'prova-e2e',
              'settings/version': 4}
    if backup:
        values['core/restore backup'] = str(backup)
    for key, value in values.items():
        settings.setValue(key, value)
    settings.sync()
    process = subprocess.Popen([program, '-p', '-P', str(root), '-l', 'info'])
    atexit.register(lambda: process.poll() is None and process.kill())
    titles, begin, is_ready = [], time.time(), False
    while time.time() - begin < 60 and not is_ready and process.poll() is None:
        close_messages(process.pid, titles)
        try:
            is_ready = http.get(f'{URL}/api/v2/core/system', timeout=2).ok
        except requests.RequestException:
            time.sleep(.3)
    check(f'{name}: it starts and tells about the backup', is_ready and 'Backup' in titles, set(titles))
    return process, root


def look_at(process, root, name, names):
    """Everything of the backup is there, and the phones get the themes with their pictures"""
    data = next(path for path in root.rglob('themes') if path.parent.name != 'data-restore').parent
    missing = [one for one in names if not (data / one[5:]).exists()]
    check(f'{name}: all the {len(names)} files are there', not missing, missing[:5])
    left = [str(path) for path in root.rglob('*-restore')]
    check(f'{name}: nothing is left behind', not left, left)
    response = http.get(f'{URL}/api/v2/controller/themes', timeout=20)
    themes = response.json() if response.ok else []
    wanted = {Path(one).stem for one in names if one.startswith('data/themes/') and one.endswith('.json')}
    check(f'{name}: the themes for the phones', wanted <= {theme['name'] for theme in themes},
          (response.status_code, wanted))
    with_preview = {theme for theme in wanted if f'data/themes/{theme}.png' in names}
    without = [theme['name'] for theme in themes if theme['name'] in with_preview and not theme['thumbnail']]
    check(f'{name}: with their pictures ({len(with_preview)})', not without, without)


def main():
    global VERSION
    sys.path.insert(0, sys.argv[1])
    program = str(Path(sys.argv[2]).resolve())
    VERSION = next(Path(program).parent.rglob('.version')).read_text().strip().split('+')[0]
    QtGui.QGuiApplication(['restore', '-platform', 'offscreen'])
    backup = WORK / 'backup.zip'
    if len(sys.argv) > 3:
        shutil.copy(sys.argv[3], backup)
    else:
        make_backup(backup)
    with zipfile.ZipFile(backup) as archive:
        names = [name for name in archive.namelist() if name.startswith('data/') and not name.endswith('/')]
    process, root = start(program, 'new computer', backup)
    look_at(process, root, 'new computer', names)
    for path in ('login', 'pair'):
        try:
            status = http.post(f'{URL}/api/v2/core/{path}', data=b'{"username":"' + b'a' * 30_000_000 + b'"}',
                               headers={'Content-Type': 'application/json'}, timeout=20).status_code
        except requests.ConnectionError:
            status = 'closed'
        check(f'30 MB without a login are refused ({path})', status in (413, 'closed'), status)
    check('it still answers', http.get(f'{URL}/api/v2/core/system', timeout=5).ok)
    process.kill()
    process.wait()
    # What a power cut leaves: half of the files are in their place, the others are still in the folder of the restore
    data = next(path for path in root.rglob('themes')).parent
    root = WORK / 'interrupted'
    new_data = root / data.relative_to(WORK / 'new computer')
    folder = new_data.with_name(new_data.name + '-restore')
    with zipfile.ZipFile(backup) as archive:
        archive.extractall(folder)
    new_data.mkdir(parents=True, exist_ok=True)
    ordered = sorted(names)
    for name in ordered[:len(ordered) // 2]:
        target = new_data / name[5:]
        target.parent.mkdir(parents=True, exist_ok=True)
        (folder / name).replace(target)
    (folder / 'preparing').touch()
    (folder / 'restore.json').write_text(json.dumps({'path': str(backup), 'with_settings': False,
                                                     'names': [name[5:] for name in names]}), encoding='utf-8')
    process, root = start(program, 'interrupted')
    look_at(process, root, 'interrupted', names)
    process.kill()
    process.wait()
    time.sleep(1)
    shutil.rmtree(WORK, ignore_errors=True)
    print('RESULT', 'FAILED: ' + ', '.join(failed) if failed else 'ALL PASSED')


if __name__ == '__main__':
    main()
