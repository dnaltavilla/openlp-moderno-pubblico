# flake8: noqa
"""startup.py <repo> <program> [what] ...: start the built application as a user does, with nothing switched off (Windows).
The other checks switch off the splash screen, the news and the check for updates: here they are on, with throw-away data.
"my data" uses a copy of the data and the settings of the user of this computer. PICTURES=<folder> keeps a picture of each main window.
OpenLP must be closed, and only one of these can run at a time."""
import atexit, ctypes, json, os, re, shutil, sqlite3, subprocess, sys, tempfile, time, zipfile
from ctypes import wintypes
from datetime import date, timedelta
from pathlib import Path
repo, exe = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve(); sys.path.insert(0, str(repo))
import requests
from PySide6 import QtCore, QtGui
from openlp.core.common.enum import PluginStatus
version = next(exe.parent.rglob('.version')).read_text().strip().split('+')[0]; yesterday = (date.today() - timedelta(1)).strftime('%Y-%m-%d'); today = date.today().strftime('%Y-%m-%d')
fails = []; u = ctypes.windll.user32; http = requests.Session(); http.trust_env = False; U = 'http://127.0.0.1:4392'; ALL = ('songs', 'bibles', 'images', 'media', 'custom', 'presentations')
def check(name, ok, info=''): print('PASS' if ok else 'FAIL', name, '' if ok else info, flush=True); ok or fails.append(name)
def windows(pid):
    found = []
    @ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)
    def one(h, _):
        p = wintypes.DWORD(); u.GetWindowThreadProcessId(h, ctypes.byref(p)); b = ctypes.create_unicode_buffer(300); u.GetWindowTextW(h, b, 300)
        if p.value == pid and u.IsWindowVisible(h) and b.value: found.append((h, b.value))
        return True
    u.EnumWindows(one, 0); return found
def ini(root): return QtCore.QSettings(str(root / 'Data' / 'OpenLP.ini'), QtCore.QSettings.Format.IniFormat)
def data_folder(value):
    # The folder which the user has chosen, or the usual one. A copy of another one would prove nothing.
    if isinstance(value, str) and value: value = json.loads(value)
    return Path(*value['parts']) if value else Path(os.environ['APPDATA']) / 'openlp' / 'data'
def songs_in(folder):
    c = sqlite3.connect((folder / 'songs' / 'songs.sqlite').resolve().as_uri() + '?mode=ro', uri=True); n = c.execute('select count(*) from songs').fetchone()[0]; c.close(); return n
def is_main(title): return title == 'OpenLP' or title.startswith('OpenLP - ')
def picture(h, name):
    if not os.environ.get('PICTURES'): return
    import win32gui, win32ui
    x0, y0, x1, y1 = win32gui.GetWindowRect(h); source = win32ui.CreateDCFromHandle(win32gui.GetWindowDC(h)); memory = source.CreateCompatibleDC(); bitmap = win32ui.CreateBitmap(); bitmap.CreateCompatibleBitmap(source, x1 - x0, y1 - y0); memory.SelectObject(bitmap)
    u.PrintWindow(h, memory.GetSafeHdc(), 2); QtGui.QImage(bitmap.GetBitmapBits(True), x1 - x0, y1 - y0, QtGui.QImage.Format.Format_RGB32).save(str(Path(os.environ['PICTURES']) / f'{name}.png'))
def close(p):
    for _ in range(12):
        # What is in front goes first, the main window last
        for h, title in windows(p.pid): u.PostMessageW(h, 0x10, 0, 0)
        try: p.wait(2); break
        except subprocess.TimeoutExpired: pass
def run(root, *more):
    # A connection to the program which was closed before can not be used again
    http.close(); process = subprocess.Popen([str(exe), '-p', '-P', str(root), '-l', 'info', *map(str, more)], cwd=str(root))
    # If this script fails, the next check still finds no other OpenLP
    atexit.register(lambda: process.poll() is None and process.kill()); return process
ORDINARY = {'core/has run wizard': True, 'core/application version': version, 'core/last version test': yesterday, 'api/last version test': yesterday, 'core/tour version': 4, 'settings/version': 4, **{f'{p}/status': PluginStatus.Active for p in ALL}}
NAMES = {'ordinary day': ORDINARY, 'never checked': {**ORDINARY, 'core/last version test': '', 'api/last version test': ''}, 'after 4.0a9': {**ORDINARY, 'core/application version': '4.0a9'}, 'after 3.1.2': {**ORDINARY, 'core/application version': '3.1.2', 'core/tour version': 0},
         'service file': ORDINARY, 'started twice': ORDINARY, 'my data': None, 'first start': {}}
wanted = sys.argv[3:] or [name for name in NAMES if name != 'my data']
for name in wanted:
    values = NAMES[name]; root = Path(tempfile.mkdtemp(prefix='openlp_start_')); (root / 'Data').mkdir(); more = []
    service = root / 'Culto di domenica è.osz'
    with zipfile.ZipFile(service, 'w') as z: z.writestr('service_data.osj', json.dumps([{'openlp_core': {'lite-service': False, 'service-theme': '', 'openlp-servicefile-version': 3}}]))
    if values is None:
        mine = QtCore.QSettings(QtCore.QSettings.Format.NativeFormat, QtCore.QSettings.Scope.UserScope, 'OpenLP', 'OpenLP')
        values = {k: mine.value(k) for k in mine.allKeys() if k not in ('advanced/data path', 'advanced/is portable')}; assert values, 'There are no settings'
        values.update({'core/last version test': yesterday, 'api/last version test': yesterday}); source = data_folder(mine.value('advanced/data path')); shutil.copytree(source, root / 'Data', dirs_exist_ok=True, ignore=shutil.ignore_patterns('speech', 'translationmodels')); wanted_songs = songs_in(source); print(f'the data of {source.name}: {wanted_songs} songs', flush=True)
        before = {str(k): v for k, v in values.items()}
    s = ini(root)
    for k, v in {**values, 'core/language': 'it', 'api/port': 4392, 'api/websocket port': 4393, 'api/password': 'prova-e2e', 'api/ip address': '127.0.0.1', 'core/display on monitor': False, 'advanced/enable exit confirmation': False}.items(): s.setValue(k, v)
    s.sync(); del s; first = name == 'first start'
    if name == 'service file': more = [service]
    p = run(root, *more); seen, begin, answered, shown = [], time.time(), set(), None
    # Everything which starts by itself, like the checks for updates, needs some seconds after the main window
    while p.poll() is None and time.time() - begin < (14 if first else 40) and (shown is None or time.time() - shown < 8):
        for h, title in windows(p.pid):
            if title not in seen: seen.append(title); print(f'     {time.time() - begin:4.0f} s  {title}', flush=True)
            if shown is None and is_main(title): shown = time.time()
            # "Do you want a backup?", or a projector which is not connected now: Escape is No, or closes what is only read
            if h not in answered and (title == 'Backup' or 'configurazione degli schermi' in title): answered.add(h); u.PostMessageW(h, 0x100, 0x1B, 0)
        time.sleep(.3)
    if values is not None and name == 'my data': check('my data: all the songs are there', songs_in(root / 'Data') == wanted_songs)
    check(f'{name}: it runs', p.poll() is None, p.poll()); check(f'{name}: something is shown', bool(seen))
    if not first and p.poll() is None:
        H = {'Authorization': http.post(U + '/api/v2/core/login', json={'username': 'openlp', 'password': 'prova-e2e'}).json().get('token')}
        plugins = {x['key'] for x in http.get(U + '/api/v2/core/plugins', headers=H).json()}; check(f'{name}: the library is full', {'songs', 'bibles', 'images', 'media', 'custom'} <= plugins, plugins)
        check(f'{name}: the search', http.get(U + '/api/v2/plugins/songs/find?text=', headers=H).ok); check(f'{name}: the themes', name != 'my data' or bool(http.get(U + '/api/v2/controller/themes', headers=H).json()))
        main = [(h, t) for h, t in windows(p.pid) if is_main(t)]; check(f'{name}: main window', len(main) == 1, windows(p.pid)); [picture(h, name) for h, t in main[:1]]
        if name == 'service file': check('the service is open', any(service.name in t for t in seen), seen)
    if name == 'started twice':
        # With a file the running one opens it, without one the user is told
        q = run(root, service); code = None
        try: code = q.wait(15)
        except subprocess.TimeoutExpired: check('the second one with a file ends', False, windows(q.pid)); close(q)
        time.sleep(2); check('the second one gives the file to the first', code == 0 and any(service.name in t for h, t in windows(p.pid)), (code, windows(p.pid)))
        q = run(root); end = time.time() + 15
        while time.time() < end and not windows(q.pid): time.sleep(.2)
        time.sleep(1); told = windows(q.pid); check('the second one without a file tells it', len(told) == 1, told); close(q); check('and ends', q.poll() == 0, q.poll()); check('the first one still runs', p.poll() is None and len([w for w in windows(p.pid) if w[1] not in ('Display Window', 'Finestra di visualizzazione')]) <= 2, windows(p.pid))
    if not first:
        close(p); check(f'{name}: it closes', p.poll() == 0, p.poll())
        check(f'{name}: no downgrade', not [t for t in seen if re.search('owngrade|precedente', t)], seen); check(f'{name}: the check for updates is done', str(ini(root).value('core/last version test')) == today, ini(root).value('core/last version test'))
    if p.poll() is None: p.kill(); p.wait()
    logs = '\n'.join(f.read_text(encoding='utf-8', errors='replace') for f in root.rglob('*.log'))
    check(f'{name}: no error window', not [t for t in seen if re.search('rror', t)], seen); check(f'{name}: no error in the log', not re.search(r'Traceback|CRITICAL|\bERROR\b', logs), [line for line in logs.splitlines() if re.search('CRITICAL|ERROR|Error:', line)][:8])
    shutil.rmtree(root, ignore_errors=True)
print('RESULT', 'FAILED ' + str(fails) if fails else 'ALL PASSED'); sys.exit(bool(fails))
