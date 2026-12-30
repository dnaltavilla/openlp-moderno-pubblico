# flake8: noqa
"""starttime.py <repo> [times] [program or 'source']: how long it takes until something is on the screen, and until the main window answers (Windows)"""
import ctypes, os, subprocess, sys, tempfile, time
from ctypes import wintypes
from pathlib import Path
repo = Path(sys.argv[1]).resolve(); sys.path.insert(0, str(repo))
from PySide6 import QtCore
from openlp.core.common.settings import Settings
from openlp.core.common.enum import PluginStatus
QtCore.QCoreApplication.setApplicationName('OpenLPPortable'); Settings.setDefaultFormat(Settings.IniFormat); u = ctypes.windll.user32
exe = sys.argv[3] if len(sys.argv) > 3 else str(repo / 'dist' / 'OpenLP' / 'OpenLP.exe')
def windows(pid):
    wins = []
    @ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)
    def found(h, _):
        owner = wintypes.DWORD(); u.GetWindowThreadProcessId(h, ctypes.byref(owner)); b = ctypes.create_unicode_buffer(300)
        if owner.value == pid and u.IsWindowVisible(h): u.GetWindowTextW(h, b, 300); r = wintypes.RECT(); u.GetWindowRect(h, ctypes.byref(r)); wins.append((h, b.value, r.right - r.left))
        return True
    u.EnumWindows(found, 0); return wins
for turn in range(int(sys.argv[2]) if len(sys.argv) > 2 else 3):
    root = Path(tempfile.mkdtemp(prefix='openlp_exe_')); (root / 'Data').mkdir(); Settings.set_filename(root / 'Data' / 'OpenLP.ini'); s = Settings()
    for k, v in {'core/has run wizard': True, 'core/update check': False, 'api/update check': False, 'core/application version': __import__('openlp.core.version', fromlist=['x']).get_version()['version'], 'core/display on monitor': False, 'advanced/enable exit confirmation': False, 'api/password': 'prova-e2e', 'api/port': 4392, 'api/websocket port': 4393,
                 'api/ip address': '127.0.0.1', 'core/language': 'it', 'settings/version': 4, **{f'{n}/status': PluginStatus.Active for n in 'songs images bibles media custom presentations'.split()}}.items(): s.setValue(k, v)
    s.sync(); del s; begin = time.perf_counter(); first = ready = None
    p = subprocess.Popen([*([exe] if exe.endswith('.exe') else [sys._base_executable, '-m', 'openlp']), '-p', '-P', str(root), '-l', 'info'], cwd=str(repo), env={**os.environ, '__PYVENV_LAUNCHER__': sys.executable})
    while ready is None and time.perf_counter() - begin < 50 and p.poll() is None:
        wins = [w for w in windows(p.pid) if w[2] > 100]
        if wins and first is None: first = time.perf_counter() - begin
        main = [w for w in wins if 'OpenLP' in w[1] and w[2] > 400 and 'rror' not in w[1]]; result = ctypes.c_size_t()
        if main and u.GetWindowLongW(main[0][0], -16) & 0x40000 and u.SendMessageTimeoutW(main[0][0], 0, 0, 0, 2, 30, ctypes.byref(result)): ready = time.perf_counter() - begin
        time.sleep(.03)
    print(f'START {turn + 1}: something to see {first and round(first, 1)} s, ready {ready and round(ready, 1)} s', flush=True); time.sleep(1.5)
    if ready: u.PostMessageW(main[0][0], 0x10, 0, 0)
    try: p.wait(15)
    except subprocess.TimeoutExpired: print('still running'); p.kill()
    for f in root.rglob('openlp.log'):
        if turn == 0 and '-v' in sys.argv: print(f.read_text(encoding='utf-8', errors='replace')[:9000])
