# flake8: noqa
"""separate.py <separate setup> <another built OpenLP.exe> <empty folder> <folder for the pictures>: install the OpenLP which stays beside
another one, start it while the other one is running, copy the data of the user into it, close and uninstall it (Windows).
The OpenLP of the user must be closed. Its data and settings are only read, and compared at the end. What this makes is deleted."""
import ctypes, os, shutil, sqlite3, subprocess, sys, tempfile, time, winreg
from ctypes import wintypes
from pathlib import Path
setup, other, folder, pictures = (Path(a).resolve() for a in sys.argv[1:5]); sys.path.insert(0, str(Path.cwd())); app = folder / 'app'
import requests
from PySide6 import QtCore, QtGui
from openlp.core.common.enum import PluginStatus
from openlp.core.common.json import OpenLPJSONDecoder
NAME = 'OpenLP Separato'; ROAMING = Path(os.environ['APPDATA']); MINE = ROAMING / NAME; UNINSTALL = r'Software\Microsoft\Windows\CurrentVersion\Uninstall\{5E2A9C14-7D3B-4F86-A1C9-3B8E60D7F452}_is1'
fails = []; u = ctypes.windll.user32; http = requests.Session(); http.trust_env = False
def check(name, ok, info=''): print('PASS' if ok else 'FAIL', name, '' if ok else str(info)[:600], flush=True); ok or fails.append(name)
def tree(path):
    found = {}
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, path) as key:
            keys, values, _ = winreg.QueryInfoKey(key); found.update({path + '|' + winreg.EnumValue(key, n)[0]: winreg.EnumValue(key, n)[1] for n in range(values)}); names = [winreg.EnumKey(key, n) for n in range(keys)]
    except OSError: return {}
    for n in names: found.update(tree(path + '\\' + n))
    return found
def delete(path):
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, path) as key: names = [winreg.EnumKey(key, n) for n in range(winreg.QueryInfoKey(key)[0])]
    for n in names: delete(path + '\\' + n)
    winreg.DeleteKey(winreg.HKEY_CURRENT_USER, path)
def windows(pid):
    found = []
    @ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)
    def one(h, _):
        p = wintypes.DWORD(); u.GetWindowThreadProcessId(h, ctypes.byref(p)); b = ctypes.create_unicode_buffer(300); u.GetWindowTextW(h, b, 300)
        if p.value == pid and u.IsWindowVisible(h) and b.value: found.append((h, b.value))
        return True
    u.EnumWindows(one, 0); return found
def picture(h, name):
    import win32gui, win32ui
    x0, y0, x1, y1 = win32gui.GetWindowRect(h); source = win32ui.CreateDCFromHandle(win32gui.GetWindowDC(h)); memory = source.CreateCompatibleDC(); bitmap = win32ui.CreateBitmap(); bitmap.CreateCompatibleBitmap(source, x1 - x0, y1 - y0); memory.SelectObject(bitmap)
    u.PrintWindow(h, memory.GetSafeHdc(), 2); QtGui.QImage(bitmap.GetBitmapBits(True), x1 - x0, y1 - y0, QtGui.QImage.Format.Format_RGB32).copy().save(str(pictures / f'{name}.png'))
def is_main(h, title):
    r = wintypes.RECT(); u.GetWindowRect(h, ctypes.byref(r)); return title.startswith(('OpenLP - ', NAME + ' - ')) or title in ('OpenLP', NAME) and r.right - r.left > 900
def files(root): return {str(p): (p.stat().st_size, p.stat().st_mtime_ns) for p in root.rglob('*') if p.is_file() and p.name != 'error.log'}
def close(p):
    for _ in range(20):
        for h, title in windows(p.pid): u.PostMessageW(h, 0x10, 0, 0) if is_main(h, title) else u.PostMessageW(h, 0x100, 0x0D, 0)
        try: return p.wait(3)
        except subprocess.TimeoutExpired: pass
    print('     still open:', windows(p.pid)); p.kill(); p.wait(); return 'killed'
def answers(port):
    try: return http.get(f'http://127.0.0.1:{port}/', timeout=3).ok
    except requests.RequestException: return False
def start(first):
    p = subprocess.Popen([str(app / 'OpenLP.exe')], cwd=str(app), env=clean); begin = time.time(); seen = {}; main = None
    while p.poll() is None and time.time() - begin < 170 and not main:
        for h, title in windows(p.pid):
            if h not in seen: seen[h] = title; print(f'     {time.time() - begin:4.0f} s  {title}', flush=True); time.sleep(.6)
            # As after every change of the version. Escape is No.
            if title == 'Backup': u.PostMessageW(h, 0x100, 0x1B, 0)
            elif is_main(h, title): main = h
            elif title == NAME and not first.get('asked') and first.get('ask'): picture(h, 'separate_question'); first['asked'] = True; asked = time.time(); u.PostMessageW(h, 0x100, 0x0D, 0); u.PostMessageW(h, 0x101, 0x0D, 0)
            elif title == NAME and first.get('asked') and not first.get('told') and time.time() - asked > 3 and (MINE / 'data' / 'songs').is_dir(): picture(h, f'separate_told_{h}'); u.PostMessageW(h, 0x100, 0x0D, 0); first['told'] = True
        time.sleep(.2)
    return p, main, list(seen.values())
if tree(UNINSTALL) or MINE.exists() or tree(f'Software\\OpenLP\\{NAME}'): sys.exit(f'{NAME} is already here')
if answers(4316) or answers(4326): sys.exit('OpenLP is running')
clean = {k: v for k, v in os.environ.items() if not k.startswith(('QT_', 'PYTHON'))}
value = tree(r'Software\OpenLP\OpenLP').get(r'Software\OpenLP\OpenLP\advanced|data path'); data = Path(OpenLPJSONDecoder().decode(value)) if value else ROAMING / 'openlp' / 'data'
before = (files(data), files(ROAMING / 'openlp'), tree(r'Software\OpenLP\OpenLP'), tree(r'Software\Classes\OpenLP.Service'), tree(r'Software\Classes\.osz'))
folder.mkdir(parents=True, exist_ok=True); shell = __import__('win32com.client').client.Dispatch('WScript.Shell'); menu = Path(shell.SpecialFolders('Programs')) / f'{NAME}.lnk'; root = Path(tempfile.mkdtemp(prefix='openlp_other_')); (root / 'Data').mkdir(); a = b = None
try:
    check('installs', subprocess.run([str(setup), '/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART', '/LANG=it', f'/DIR={app}'], timeout=600).returncode == 0)
    check('its icon', menu.exists() and 'separate.ico' in shell.CreateShortcut(str(menu)).IconLocation and (app / 'separate.ico').is_file()); check('its name in the list of the programs', tree(UNINSTALL).get(UNINSTALL + '|DisplayName') == NAME)
    # The other one, with its usual ports
    version = next(other.parent.rglob('.version')).read_text().strip().split('+')[0]; s = QtCore.QSettings(str(root / 'Data' / 'OpenLP.ini'), QtCore.QSettings.Format.IniFormat)
    for k, v in {'core/has run wizard': True, 'core/application version': version, 'core/update check': True, 'core/tour version': 99, 'settings/version': 4, 'core/language': 'it', 'core/display on monitor': False, 'advanced/enable exit confirmation': False, 'songs/status': PluginStatus.Active}.items(): s.setValue(k, v)
    s.sync(); del s; a = subprocess.Popen([str(other), '-p', '-P', str(root)], env=clean)
    end = time.time() + 60
    while time.time() < end and not answers(4316): time.sleep(.5)
    check('the other one runs', answers(4316))
    first = {'ask': True}; b, main, seen = start(first); check('it asks for the data', first.get('asked'), seen); check('it starts while the other one runs', bool(main), seen); time.sleep(9)
    if main: picture(main, 'separate_main')
    print('     ', windows(b.pid)); check('no error window', not [t for h, t in windows(b.pid) if 'rror' in t], windows(b.pid))
    check('both remotes answer', answers(4316) and answers(4326), (answers(4316), answers(4326))); check('two different windows', any(is_main(h, t) for h, t in windows(a.pid)), windows(a.pid))
    count = lambda p: sqlite3.connect(f'{p.as_uri()}?mode=ro', uri=True).execute('SELECT count(*) FROM songs').fetchone()[0]
    check('the songs are there', count(MINE / 'data' / 'songs' / 'songs.sqlite') == count(data / 'songs' / 'songs.sqlite') > 0); print('     songs:', count(data / 'songs' / 'songs.sqlite'))
    new = tree(f'Software\\OpenLP\\{NAME}'); g = lambda k: new.get(f'Software\\OpenLP\\{NAME}\\' + k); check('its settings', str(g('api|port')) == '4326' and g('advanced|data path') is None and g('core|ndi outputs') == before[2].get(r'Software\OpenLP\OpenLP\core|ndi outputs'), (g('api|port'), g('advanced|data path')))
    check('it closes', close(b) == 0, b.poll()); check('the other one still runs', a.poll() is None and answers(4316)); 
    b, main, seen = start({}); check('the second time it asks nothing', bool(main) and not [t for t in seen if not t.startswith(NAME) and t != 'Finestra di visualizzazione'], seen); time.sleep(5); check('it closes again', close(b) == 0, b.poll()); check('the other one closes', close(a) == 0, a.poll())
    logs = '\n'.join(f.read_text(encoding='utf-8', errors='replace') for r in (MINE, root) for f in r.rglob('*.log')); bad = [l for l in logs.splitlines() if ' ERROR ' in l or ' CRITICAL ' in l or 'Traceback' in l or 'Error:' in l]; check('no error in the log', not bad, bad)
finally:
    for p in (a, b):
        if p and p.poll() is None: p.kill(); p.wait()
    if (app / 'unins000.exe').exists(): subprocess.run([str(app / 'unins000.exe'), '/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART'], timeout=200)
    for _ in range(60):
        if not app.exists(): break
        time.sleep(1)
    check('uninstalls', not app.exists() and not menu.exists() and not tree(UNINSTALL)); check('its data stays', (MINE / 'data').is_dir())
    after = (files(data), files(ROAMING / 'openlp'), tree(r'Software\OpenLP\OpenLP'), tree(r'Software\Classes\OpenLP.Service'), tree(r'Software\Classes\.osz'))
    for what, x, y in zip(('data', 'folder', 'settings', 'services', 'file type'), before, after): check(f'the {what} of the user as before', x == y, sorted(k for k in {*x, *y} if x.get(k) != y.get(k))[:6])
    # Only what this has made
    shutil.rmtree(MINE, ignore_errors=True); shutil.rmtree(root, ignore_errors=True); shutil.rmtree(Path(tempfile.gettempdir()) / NAME, ignore_errors=True); tree(f'Software\\OpenLP\\{NAME}') and delete(f'Software\\OpenLP\\{NAME}')
print('RESULT', 'FAILED ' + str(fails) if fails else 'ALL PASSED'); sys.exit(bool(fails))
