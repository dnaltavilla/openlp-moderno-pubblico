# flake8: noqa
"""builtforms.py <repo> <program> [songs.sqlite, a copy of it is used]: the windows for the duplicate songs and for a service from a picture open in the program as it is installed, with a logo in the settings (Windows). Use it with hidden.py."""
import ctypes, json, os, subprocess, sys, tempfile, time
from ctypes import wintypes
from pathlib import Path
repo = Path(sys.argv[1]); sys.path.insert(0, str(repo))
import requests
from PySide6 import QtCore, QtGui
from openlp.core.common.settings import Settings
exe = Path(sys.argv[2]); version = next(exe.parent.rglob('.version')).read_text().strip(); port = 4388; fails = []; u = ctypes.windll.user32
def check(name, ok, info=''): print('PASS' if ok else 'FAIL', name, '' if ok else info, flush=True); ok or fails.append(name)
def windows():
    found = {}
    @ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)
    def look(h, _):
        pid = wintypes.DWORD(); u.GetWindowThreadProcessId(h, ctypes.byref(pid)); b = ctypes.create_unicode_buffer(300); u.InternalGetWindowText(h, b, 300)
        if pid.value == p.pid and u.IsWindowVisible(h): found[h] = b.value
        return True
    u.EnumWindows(look, 0); return found
root = Path(tempfile.mkdtemp(prefix='openlp_forms_')); (root / 'Data').mkdir(); (root / 'app').mkdir()
if len(sys.argv) > 3: (root / 'Data' / 'songs').mkdir(); __import__('shutil').copy(sys.argv[3], root / 'Data' / 'songs' / 'songs.sqlite')
picture = QtGui.QImage(300, 100, QtGui.QImage.Format.Format_RGB32); picture.fill(QtGui.QColor('red')); picture.save(str(root / 'logo.png'))
QtCore.QCoreApplication.setApplicationName('OpenLPPortable'); Settings.setDefaultFormat(Settings.IniFormat); Settings.set_filename(root / 'Data' / 'OpenLP.ini'); s = Settings()
for k, v in {'core/has run wizard': True, 'core/update check': False, 'api/update check': False, 'core/show splash': False, 'core/tour version': 99, 'core/language': 'it', 'api/authentication enabled': True, 'songs/status': 1, 'core/application version': version.split('+')[0], 'core/display on monitor': True, 'advanced/enable exit confirmation': False, 'api/password': 'prova-e2e', 'api/port': port, 'api/websocket port': port + 1, 'api/ip address': '127.0.0.1', 'settings/version': 4, 'shortcuts/importPictureItem': [QtGui.QKeySequence('F7')], 'shortcuts/toolsFindDuplicates': [QtGui.QKeySequence('F3')],
             'core/projector logo': json.dumps({'enabled': True, 'path': str(root / 'logo.png'), 'left': 70, 'top': 80, 'width': 20, 'opacity': 100})}.items(): s.setValue(k, v)
s.sync(); del s
p = subprocess.Popen([str(exe), '-p', '-P', str(root), '-l', 'info'], env={**os.environ, 'APPDATA': str(root / 'app')}); __import__('atexit').register(lambda: p.poll() is None and p.kill()); begin = time.time(); ready = False
while time.time() - begin < 40 and p.poll() is None and not ready:
    try: ready = requests.get(f'http://127.0.0.1:{port}/api/v2/core/system', timeout=3).ok
    except requests.RequestException: time.sleep(.3)
if not ready: print(windows())
check('starts', ready, p.poll()); time.sleep(4); U = f'http://127.0.0.1:{port}/api/v2/'
def wait(title, seconds=15):
    end = time.time() + seconds
    while time.time() < end:
        for h, text in windows().items():
            if title.lower() in text.lower(): return h
        time.sleep(.2)
u.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
def press(h, key): u.SetForegroundWindow(h); u.PostMessageW(h, 0x6, 1, 0); u.PostMessageW(h, 0x7, 0, 0); time.sleep(.5); u.PostMessageW(h, 0x100, key, 1); u.PostMessageW(h, 0x101, key, 0xC0000001)
def get_longest_freeze(h, seconds=15):
    """A window which does not answer for some seconds is shown as "not responding" by Windows"""
    end, longest = time.time() + seconds, 0
    while time.time() < end:
        begin = time.time(); u.SendMessageTimeoutW(wintypes.HWND(h), 0, 0, 0, 0, 30000, ctypes.byref(ctypes.c_size_t())); longest = max(longest, time.time() - begin); time.sleep(.05)
    return longest
H = {'Authorization': requests.post(U + 'core/login', json={'username': 'openlp', 'password': 'prova-e2e'}, timeout=20).json()['token']}
# With a real library nothing new may be there twice, or the window shows that and not all the merged songs
for title in ('Canto', 'Canto doppio')[:1 if len(sys.argv) > 3 else 2]: song = requests.post(U + 'songs/', json={'title': title, 'authors': [], 'verse_order': '', 'copyright': '', 'verses': [{'type': 'v', 'number': '1', 'text': 'Uno splendido mattino\nnasce sopra la collina\nTre campane suonano\nQuattro voci cantano'}]}, headers=H, timeout=20).json()['id']
print(requests.post(U + 'plugins/songs/live', json={'id': song}, headers=H, timeout=20).status_code); time.sleep(3); main = wait('OpenLP'); print(windows())
for key, title in ((0x76, 'Scaletta da una foto'), (0x72, 'Gestione duplicati')):
    press(main, key); h = wait(title); check(title, h, windows()); frozen = get_longest_freeze(h) if h else 0; print(f'   longest freeze {frozen:.1f} s'); check('   it always answers', frozen < 1.5, frozen)
    if h: u.PostMessageW(h, 0x10, 0, 0); time.sleep(1.5); check('   closes', title not in windows().values(), windows())
state = requests.get(U + 'controller/live-item', headers=H, timeout=20); check('still works', state.ok, state.status_code)
log = '\n'.join(f.read_text('utf-8', 'replace') for f in root.rglob('*.log')); bad = [l for l in log.split('\n') if 'Traceback' in l or 'CRITICAL' in l or '[ERROR' in l]; check('no error in the log', not bad, bad[:5])
u.PostMessageW(main, 0x10, 0, 0)
try: p.wait(25)
except subprocess.TimeoutExpired: pass
check('closes', p.poll() is not None); print('RESULT', 'FAILED' if fails else 'ALL PASSED', fails)
