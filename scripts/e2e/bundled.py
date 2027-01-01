# flake8: noqa
"""bundled.py <repo> <picture> [program or 'source'] [a recorded video of androidvideo.py]: start the built application with throw-away data, use it through the remote and close it (Windows)"""
import ctypes, os, subprocess, sys, tempfile, time
from ctypes import wintypes
from pathlib import Path
repo = Path(sys.argv[1]); sys.path.insert(0, str(repo))
import requests
from PySide6 import QtCore, QtGui, QtWidgets
from openlp.core.common.settings import Settings
from openlp.core.common.enum import PluginStatus
from openlp.core.ui.style import UiThemes
# The version of the program, which can be older than the source
built = [f for f in (Path(sys.argv[3]).parent if len(sys.argv) > 3 and sys.argv[3].endswith('.exe') else repo / 'dist' / 'OpenLP').rglob('.version')] if sys.argv[3:] != ['source'] else []
version = built[0].read_text().strip().split('+')[0] if built else __import__('openlp.core.version', fromlist=['x']).get_version()['version']
root = Path(tempfile.mkdtemp(prefix='openlp_exe_')); (root / 'Data').mkdir()
Settings.setDefaultFormat(Settings.IniFormat); Settings.set_filename(root / 'Data' / 'OpenLP.ini'); QtCore.QCoreApplication.setApplicationName('OpenLPPortable'); s = Settings()
for k, v in {'core/has run wizard': True, 'core/update check': True, 'api/update check': True, 'core/show splash': False, 'core/tour version': 99, 'core/application version': version, 'core/display on monitor': False, 'advanced/enable exit confirmation': False,
             'songs/status': PluginStatus.Active, 'images/status': PluginStatus.Active, 'bibles/status': PluginStatus.Active, 'media/status': PluginStatus.Active, 'presentations/status': PluginStatus.Active, 'custom/status': PluginStatus.Active,
             'api/password': 'prova-e2e', 'api/port': 4392, 'api/websocket port': 4393, 'api/ip address': '127.0.0.1', 'core/language': 'it', 'advanced/ui_theme_name': UiThemes(os.environ.get('UI_THEME', 'automatic')), 'settings/version': 4}.items(): s.setValue(k, v)
s.sync(); del s
fails = []
def check(name, ok, info=''): print('PASS' if ok else 'FAIL', name, '' if ok else info, flush=True); ok or fails.append(name)
exe = sys.argv[3] if len(sys.argv) > 3 else str(repo / 'dist' / 'OpenLP' / 'OpenLP.exe')
begin = time.time(); p = subprocess.Popen([*([exe] if exe.endswith('.exe') else [sys._base_executable, '-m', 'openlp']), '-p', '-P', str(root), '-l', 'info'], cwd=str(repo), env={**os.environ, '__PYVENV_LAUNCHER__': sys.executable}); __import__('atexit').register(lambda: p.poll() is None and p.kill()); U = 'http://127.0.0.1:4392'; http = requests.Session(); http.trust_env = False; http.mount('http://', requests.adapters.HTTPAdapter(max_retries=requests.packages.urllib3.Retry(5, allowed_methods=None, backoff_factor=.1)))
ready = False
while time.time() - begin < 45 and p.poll() is None and not ready:
    try: ready = http.get(U + '/api/v2/core/system', timeout=5).ok
    except requests.RequestException: time.sleep(.5)
check('starts', ready, p.poll()); print(f'seconds to start: {time.time() - begin:.0f}'); u = ctypes.windll.user32; wins = []
@ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)
def found(h, _):
    pid = wintypes.DWORD(); u.GetWindowThreadProcessId(h, ctypes.byref(pid)); b = ctypes.create_unicode_buffer(300); u.GetWindowTextW(h, b, 300)
    if pid.value == p.pid and u.IsWindowVisible(h) and b.value: wins.append((h, b.value))
    return True
if ready:
    H = {'Authorization': http.post(U + '/api/v2/core/login', json={'username': 'openlp', 'password': 'prova-e2e'}).json()['token']}
    first = http.get(U + '/').text; check('the web remote', 'id="slides"' in first and 'Remote 1.5.0' in first, first[:200]); check('the search of it', http.get(U + '/api/v2/plugins/songs/find?text=a', headers=H).status_code == 200)
    names = {x['key'] for x in http.get(U + '/api/v2/core/plugins', headers=H).json()}; check('plugins', {'songs', 'bibles', 'media', 'images', 'custom'} <= names, names)
    check('page', 'id="editor"' in http.get(U + '/song-editor').text)
    check('new pages', all(http.get(U + page).ok and word in http.get(U + page).text for page, word in (('/singers', '<html'), ('/presenter', 'id="slide"'), ('/remote-extras.js', '/presenter'), ('/openlp-texts.js', 'openlpTexts'))))
    app_files = [http.get(f'{U}/openlp-{name}.apk') for name in ('presenter', 'singers')]; check('apps for Android', all(a.ok and a.content[:2] == b'PK' for a in app_files), [a.status_code for a in app_files])
    pdf = root / 'x.pdf'; w = QtGui.QPdfWriter(str(pdf)); w.setPageSize(QtGui.QPageSize(QtGui.QPageSize.PageSizeId.A4)); q = QtGui.QPainter(w); q.fillRect(0, 0, 900, 900, QtGui.QColor('red')); w.newPage(); q.fillRect(0, 0, 900, 900, QtGui.QColor('blue')); q.end()
    with open(pdf, 'rb') as f: d = http.post(U + '/api/v2/presenter/', headers=H, files={'files': ('Prova.pdf', f)})
    check('a PDF from a tablet', d.status_code == 201 and d.json()['count'] == 2 and http.post(U + f"/api/v2/presenter/{d.json()['id']}/live", headers=H).status_code == 204, d.text); time.sleep(1)
    check('it is live', http.get(U + '/api/v2/presenter/', headers=H).json()['live']['count'] == 2); sent = lambda: [x for x in root.rglob('presenter-temporary/*') if x.is_dir()]; check('it is a temporary file', len(sent()) == 1, sent())
    a = http.post(U + '/api/v2/songs/', headers=H, json={**http.post(U + '/api/v2/songs/parse', headers=H, json={'text': 'Grande sei\n\n1) Uno\n\nCoro: Alleluia'}).json(), 'authors': []}); check('song', a.status_code == 201, a.text)
    added = [http.post(U + '/api/v2/plugins/songs/add', headers=H, json={'id': a.json().get('id')}).status_code for _ in range(20)]; check('twenty times into the service', added == [204] * 20 and len(http.get(U + '/api/v2/service/items', headers=H).json()) == 20, added)
    # The photo of a song, in the formats of the phones. PHOTO can name a real one.
    gui = QtWidgets.QApplication.instance() or QtWidgets.QApplication([]); page = QtGui.QImage(900, 500, QtGui.QImage.Format.Format_RGB32); page.fill(QtGui.QColor('white')); q = QtGui.QPainter(page); font = QtGui.QFont('Arial'); font.setPixelSize(40); q.setFont(font)
    for n, line in enumerate(('1. Cantiamo insieme al Signore', 'con tutto il cuore', '', 'Coro:', 'Alleluia, alleluia')): q.drawText(40, 70 + n * 60, line)
    q.end(); page = QtGui.QImage(os.environ['PHOTO']) if os.environ.get('PHOTO') else page
    for kind in ('PNG', 'JPEG', 'WEBP', 'AVIF'):
        if kind == 'AVIF': __import__('PIL.Image', fromlist=['x']).open(root / 'photo.png').convert('RGB').save(root / 'photo.avif')
        else: page.save(str(root / f'photo.{kind.lower()}'), kind)
        r = http.post(U + '/api/v2/songs/photo', headers={**H, 'Content-Type': 'image/*'}, data=(root / f'photo.{kind.lower()}').read_bytes(), timeout=60)
        check(f'the words of a photo, {kind}', r.ok and len(r.json()['text']) > 40, (r.status_code, r.text[:200]))
    check('what is not there', http.post(U + '/api/v2/plugins/songs/add', headers=H, json={'id': 99999}).status_code == 404)
    b = http.post(U + '/api/v2/plugins/songs/live', headers=H, json={'id': a.json().get('id')}); time.sleep(3)
    check('does not crash', p.poll() is None, f'code {p.poll()}')
    if p.poll() is None: live = http.get(U + '/api/v2/controller/live-items', headers=H).json(); check('live', 'Uno' in str(live), (b.status_code, str(live)[:300]))
if ready and len(sys.argv) > 4:
    # Like the app on a phone: it asks, sends its video in real time, and stops. Live only comes when a picture is decoded.
    import json, socket, ssl
    data = Path(sys.argv[4]).read_bytes(); share = http.post(U + '/api/v2/presenter/share', headers=H).json(); context = ssl.create_default_context(); context.check_hostname = False; context.verify_mode = ssl.CERT_NONE; S_ = f"https://127.0.0.1:{share['port']}"
    post = lambda action, **k: http.post(f'{S_}/{action}', json=k, verify=False, timeout=10).json(); titles = lambda: str(http.get(U + '/api/v2/controller/live-items', headers=H).json())
    token = post('request', ticket=share['ticket'], name='Telefono di prova', kind='video')['token']; before = titles(); c = context.wrap_socket(socket.create_connection(('127.0.0.1', share['port'])))
    c.sendall(f'POST /stream HTTP/1.1\r\nHost: x\r\nX-OpenLP-Token: {token}\r\nConnection: close\r\n\r\n'.encode()); check('takes the video', b' 200 ' in c.recv(200))
    states = set()
    for i in range(80):
        c.sendall(data[i * len(data) // 80:(i + 1) * len(data) // 80]); time.sleep(.1)
        if i % 10 == 9: states.add(post('status', token=token, numbers={'pictures': i, 'lost': 0, 'bitrate': 1})['state'])
    check('the video is live', titles() != before and 'Telefono' in titles(), titles()[:300]); check('it is still wanted', states == {'accepted'}, states); post('stop', token=token); c.close(); time.sleep(1)
    # The screen gets black instead of showing the desktop
    from websockets.sync.client import connect
    with connect('ws://127.0.0.1:4393') as w: state = json.loads(w.recv())['results']
    check('and the screen gets black when it ends', state['blank'] and p.poll() is None, state)
u.EnumWindows(found, 0); print('windows', [w[1] for w in wins]); app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([]); main = [h for h, t in wins if 'OpenLP' in t and 'rror' not in t]
if main:
    # Only this window, and never what else is on the screen
    import win32gui, win32ui
    x0, y0, x1, y1 = win32gui.GetWindowRect(main[0]); dc = win32gui.GetWindowDC(main[0]); source = win32ui.CreateDCFromHandle(dc); memory = source.CreateCompatibleDC(); bitmap = win32ui.CreateBitmap(); bitmap.CreateCompatibleBitmap(source, x1 - x0, y1 - y0); memory.SelectObject(bitmap)
    u.PrintWindow(main[0], memory.GetSafeHdc(), 2); QtGui.QImage(bitmap.GetBitmapBits(True), x1 - x0, y1 - y0, QtGui.QImage.Format.Format_RGB32).save(sys.argv[2])
    for h in main[:1]: u.PostMessageW(h, 0x10, 0, 0)
    # With a second screen the window for the audience is there too. The service was changed, so OpenLP asks: D is the key of the button which does not save, in English, N in Italian
    time.sleep(3); wins.clear(); u.EnumWindows(found, 0); shown = ('Display Window', 'Finestra di visualizzazione'); asks = [w for w in wins if w[0] != main[0] and w[1] not in shown]; print('asks', [w[1] for w in asks]); check('asks about the changed service', len(asks) == 1 and p.poll() is None, wins)
    if len(asks) == 1: u.PostMessageW(asks[0][0], 0x100, 0x09, 0); time.sleep(.3); u.PostMessageW(asks[0][0], 0x100, 0x20, 0); u.PostMessageW(asks[0][0], 0x101, 0x20, 0)
try: check('closes', p.wait(20) == 0, p.returncode)
except subprocess.TimeoutExpired: check('closes', False, 'still running'); p.kill()
check('the PDF is deleted after its use', not sent(), sent())
for f in root.rglob('*.log'):
    lines = [l for l in f.read_text(encoding='utf-8', errors='replace').splitlines() if any(x in l for x in ('ERROR', 'CRITICAL', 'Error:', 'Exception', 'WARNING'))]; print(f.name, len(lines), 'problems'); print('\n'.join(l[:260] for l in lines[:25]))
check('no error in the log', not any('Traceback' in f.read_text(encoding='utf-8', errors='replace') for f in root.rglob('*.log')))
print('RESULT', 'FAILED ' + str(fails) if fails else 'ALL PASSED'); sys.exit(bool(fails))
