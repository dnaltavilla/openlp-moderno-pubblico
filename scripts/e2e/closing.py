# flake8: noqa
"""closing.py <repo> [program]: close OpenLP while phones are connected, which never go away by themselves (Windows). It has to end soon and without an error"""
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
for turn in range(2):
    root = Path(tempfile.mkdtemp(prefix='openlp_closing_')); (root / 'Data').mkdir(); (root / 'app').mkdir(); Settings.setDefaultFormat(Settings.IniFormat); Settings.set_filename(root / 'Data' / 'OpenLP.ini'); QtCore.QCoreApplication.setApplicationName('OpenLPPortable'); s = Settings()
    for k, v in {'core/has run wizard': True, 'core/update check': False, 'api/update check': False, 'core/show splash': False, 'core/tour version': 99, 'core/application version': version, 'core/display on monitor': False, 'advanced/enable exit confirmation': False, 'api/password': 'prova-e2e', 'api/port': port, 'api/websocket port': port + 1, 'api/ip address': '127.0.0.1', 'settings/version': 4}.items(): s.setValue(k, v)
    s.sync(); del s; p = subprocess.Popen([*exe, '-p', '-P', str(root), '-l', 'info'], cwd=str(repo), env={**os.environ, 'APPDATA': str(root / 'app'), '__PYVENV_LAUNCHER__': sys.executable}); __import__('atexit').register(lambda p=p: p.poll() is None and p.kill()); begin = time.time(); ready = False
    while time.time() - begin < 40 and p.poll() is None and not ready:
        try: ready = requests.get(f'http://127.0.0.1:{port}/api/v2/core/system', timeout=3).ok
        except requests.RequestException: time.sleep(.3)
    check('starts', ready, p.poll()); time.sleep(1.5); wins = []
    # They answer nothing and never leave, like the first version of the pages
    phones = [connect(f'ws://127.0.0.1:{port + 1}{path}', close_timeout=.2) for path in ('/', '/', '/messages', '/main')]
    try: page = connect(f'ws://127.0.0.1:{port + 1}/presence', close_timeout=.2); page.send('{}'); page.recv(3)
    except Exception as error: page = None; print('  no presence', type(error).__name__)
    @ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)
    def found(h, _):
        pid = wintypes.DWORD(); u.GetWindowThreadProcessId(h, ctypes.byref(pid)); b = ctypes.create_unicode_buffer(300); u.GetWindowTextW(h, b, 300)
        if pid.value == p.pid and u.IsWindowVisible(h) and 'OpenLP' in b.value: wins.append(h)
        return True
    # On a busy computer the window comes long after the server
    end = time.time() + 40
    while not wins and time.time() < end and p.poll() is None: u.EnumWindows(found, 0); time.sleep(.3)
    time.sleep(1.5); check('has a window', len(wins) > 0); begin = time.time(); [u.PostMessageW(h, 0x10, 0, 0) for h in wins[:1]]
    if page:
        try: text = page.recv(3)
        except Exception as error: text = type(error).__name__
        check('the page hears it at once', text == 'closed' and time.time() - begin < 1, (text, time.time() - begin))
    try: code = p.wait(25)
    except subprocess.TimeoutExpired: code = 'still running'; p.kill()
    print(f'  closed after {time.time() - begin:.1f} s'); check('ends without an error', code == 0, code if isinstance(code, str) else hex(code & 0xffffffff)); check('and soon', time.time() - begin < 5); saved = (root / 'Data' / 'OpenLP.ini').read_text(encoding='utf-8'); check('the settings are saved', 'main%20window%20geometry' in saved and 'main%20window%20state' in saved, saved[-600:])
print('RESULT', 'FAILED ' + str(fails) if fails else 'ALL PASSED'); sys.exit(bool(fails))
