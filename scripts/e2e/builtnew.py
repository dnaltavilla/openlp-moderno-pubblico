# flake8: noqa
"""builtnew.py <repo> <program>: the lines per slide, the projector output, the hidden songbooks and the tour in the program as it is installed (Windows). Use it with hidden.py."""
import ctypes, json, os, subprocess, sys, tempfile, time
from ctypes import wintypes
from pathlib import Path
repo = Path(sys.argv[1]); sys.path.insert(0, str(repo))
import requests
from websockets.sync.client import connect
from PySide6 import QtCore
from openlp.core.common.settings import Settings
from openlp.core.version import get_version
exe = [sys.argv[2]] if len(sys.argv) > 2 else [sys._base_executable, '-m', 'openlp']; built = list(Path(exe[0]).parent.rglob('.version')) if len(sys.argv) > 2 else []; version = built[0].read_text().strip().split('+')[0] if built else get_version()['version']; port = 4394; fails = []
def check(name, ok, info=''): print('PASS' if ok else 'FAIL', name, '' if ok else info, flush=True); ok or fails.append(name)
u = ctypes.windll.user32
root = Path(tempfile.mkdtemp(prefix='openlp_closing_')); (root / 'Data').mkdir(); (root / 'app').mkdir(); Settings.setDefaultFormat(Settings.IniFormat); Settings.set_filename(root / 'Data' / 'OpenLP.ini'); QtCore.QCoreApplication.setApplicationName('OpenLPPortable'); s = Settings()
for k, v in {'core/has run wizard': True, 'core/update check': False, 'api/update check': False, 'core/show splash': False, 'core/tour version': 5, 'core/language': 'it', 'api/authentication enabled': True, 'songs/status': 1, 'core/application version': version, 'core/display on monitor': False, 'advanced/enable exit confirmation': False, 'api/password': 'prova-e2e', 'api/port': port, 'api/websocket port': port + 1, 'api/ip address': '127.0.0.1', 'settings/version': 4}.items(): s.setValue(k, v)
s.sync(); del s; p = subprocess.Popen([*exe, '-p', '-P', str(root), '-l', 'info'], cwd=str(repo), env={**os.environ, 'APPDATA': str(root / 'app'), '__PYVENV_LAUNCHER__': sys.executable}); __import__('atexit').register(lambda p=p: p.poll() is None and p.kill()); begin = time.time(); ready = False
while time.time() - begin < 40 and p.poll() is None and not ready:
    try: ready = requests.get(f'http://127.0.0.1:{port}/api/v2/core/system', timeout=3).ok
    except requests.RequestException: time.sleep(.3)
check('starts', ready, p.poll()); time.sleep(4); U = f'http://127.0.0.1:{port}/api/v2/'
def call(method, path, **k): a = requests.request(method, U + path, timeout=20, headers=H, **k); return a.status_code, a.json() if a.content and a.ok else a.text
H = {}; H = {'Authorization': call('POST', 'core/login', json={'username': 'openlp', 'password': 'prova-e2e'})[1]['token']}
titles = []
@ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)
def found(h, _):
    pid = wintypes.DWORD(); u.GetWindowThreadProcessId(h, ctypes.byref(pid)); b = ctypes.create_unicode_buffer(300); u.GetWindowTextW(h, b, 300)
    if pid.value == p.pid and u.IsWindowVisible(h) and b.value: titles.append(b.value)
    return True
u.EnumWindows(found, 0); check('the tour opens', any('novit' in t.lower() for t in titles), titles)
song = call('POST', 'songs/', json={'title': 'Canto', 'authors': [], 'verse_order': '', 'copyright': '', 'verses': [{'type': 'v', 'number': '1', 'text': 'Uno\nDue\nTre\nQuattro'}]})[1]['id']
print(call('POST', 'plugins/songs/live', json={'id': song})); time.sleep(2); check('two lines', call('POST', 'controller/lines-per-slide', json={'lines': 2})[0] in (200, 204)); time.sleep(2)
slides = call('GET', 'controller/live-items')[1]['slides']; check('the progress', [s.get('progress') for s in slides] == [50, 100], slides)
check('the projector is off', call('POST', 'controller/projector-output', json={'on': False})[0] == 204 and call('GET', 'controller/state')[1]['projector_output'] is False)
import sqlite3
base = next(root.rglob('songs.sqlite')); find = lambda: requests.get(U + 'plugins/songs/find', params={'text': 'Canto'}, headers=H, timeout=20)
with sqlite3.connect(base) as d:
    book = d.execute("INSERT INTO song_books (name, publisher) VALUES ('Prova', '')").lastrowid; d.execute('INSERT INTO songs_songbooks (songbook_id, song_id, entry) VALUES (?, ?, ?)', (book, song, '1'))
a = find(); print(a.status_code, a.text[:120]); check('found', 'Canto' in a.text)
with sqlite3.connect(base) as d: d.execute("INSERT INTO metadata (key, value) VALUES ('hidden_books', ?)", (json.dumps([book]),))
a = find(); check('hidden', a.ok and '"Canto' not in a.text, a.text[:200])
apk = requests.get(f'http://127.0.0.1:{port}/openlp-singers.apk', timeout=20); print('apk', apk.status_code, len(apk.content))
code, asked = call('POST', 'core/access'); time.sleep(2); titles.clear(); u.EnumWindows(found, 0); check('a device asks: the window is there', code == 200 and any('Richiesta di accesso' in t for t in titles), (code, titles))
check('it has to wait', call('POST', 'core/access/answer', json={'request': asked['request']})[1] == {'state': 'waiting'}); call('DELETE', 'core/access', json={'request': asked['request']}); time.sleep(2); titles.clear(); u.EnumWindows(found, 0); check('cancelled: it goes away', not any('Richiesta di accesso' in t for t in titles), titles)
p.kill(); print('RESULT', 'FAILED ' + str(fails) if fails else 'ALL PASSED'); sys.exit(bool(fails))
