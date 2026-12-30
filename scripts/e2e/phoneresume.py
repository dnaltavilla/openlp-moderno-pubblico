# flake8: noqa
"""phoneresume.py <repo> <adb> [kind: video, slides or audio] [folder for pictures] [replace]: OpenLP is closed and opened again while a device shares (Windows, with an emulator). With "replace" another device takes its place instead. Use it with hidden.py."""
import ctypes, os, re, subprocess, sys, tempfile, time
from ctypes import wintypes
from pathlib import Path
repo = Path(sys.argv[1]); sys.path.insert(0, str(repo)); ADB = sys.argv[2]; kind = (sys.argv + ['video'])[3] if len(sys.argv) > 3 else 'video'; out = sys.argv[4] if len(sys.argv) > 4 else None
import requests
from PySide6 import QtCore
from openlp.core.common.settings import Settings
from openlp.core.version import get_version
port = 4394; fails = []; u = ctypes.windll.user32
def check(name, ok, info=''): print('PASS' if ok else 'FAIL', name, '' if ok else info, flush=True); ok or fails.append(name)
root = Path(tempfile.mkdtemp(prefix='openlp_resume_')); (root / 'Data').mkdir(); (root / 'app').mkdir(); Settings.setDefaultFormat(Settings.IniFormat); Settings.set_filename(root / 'Data' / 'OpenLP.ini'); QtCore.QCoreApplication.setApplicationName('OpenLPPortable'); s = Settings()
for k, v in {'core/has run wizard': True, 'core/update check': False, 'api/update check': False, 'core/show splash': False, 'core/tour version': 5, 'core/language': 'it', 'api/authentication enabled': True, 'core/application version': get_version()['version'], 'core/display on monitor': True, 'advanced/enable exit confirmation': False, 'api/password': 'prova-e2e', 'api/port': port, 'api/websocket port': port + 1, 'api/ip address': '127.0.0.1', 'core/screen share port': 4397, 'settings/version': 4}.items(): s.setValue(k, v)
s.sync(); del s; U = f'http://127.0.0.1:{port}/api/v2/'; p = None; __import__('atexit').register(lambda: p and p.poll() is None and p.kill())
def wait(f, seconds=30):
    end = time.time() + seconds
    while time.time() < end:
        try:
            if f(): return True
        except requests.RequestException: pass
        time.sleep(.2)
    return False
def start():
    global p, H
    p = subprocess.Popen([sys._base_executable, '-m', 'openlp', '-p', '-P', str(root), '-l', 'info'], cwd=str(repo), env={**os.environ, 'APPDATA': str(root / 'app'), '__PYVENV_LAUNCHER__': sys.executable}, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    ok = wait(lambda: requests.get(U + 'core/system', timeout=3).ok, 40); H = {'Authorization': requests.post(U + 'core/login', json={'username': 'openlp', 'password': 'prova-e2e'}).json()['token']}; return ok
def close():
    @ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)
    def found(h, _):
        pid = wintypes.DWORD(); u.GetWindowThreadProcessId(h, ctypes.byref(pid)); t = ctypes.create_unicode_buffer(300); u.GetWindowTextW(h, t, 300)
        if pid.value in pids and u.IsWindowVisible(h) and t.value.startswith('OpenLP'): u.PostMessageW(h, 0x10, 0, 0)
        return True
    import psutil; pids = {p.pid, *(c.pid for c in psutil.Process(p.pid).children(recursive=True))}; u.EnumWindows(found, 0)
    try: p.wait(15); return True
    except subprocess.TimeoutExpired: p.kill(); return False
adb = lambda *a: subprocess.run([ADB, *a], capture_output=True, timeout=30).stdout
def tree(): adb('shell', 'uiautomator', 'dump', '/sdcard/ui.xml'); return adb('exec-out', 'cat', '/sdcard/ui.xml').decode('utf-8', 'replace')
def tap(*names):
    for _ in range(10):
        text = tree()
        for name in names:
            m = re.search(rf'<node[^>]*(?:text|content-desc)="{name}"[^>]*bounds="\[(\d+),(\d+)\]\[(\d+),(\d+)\]"', text, re.I)
            if m: a = list(map(int, m.groups())); adb('shell', 'input', 'tap', str((a[0] + a[2]) // 2), str((a[1] + a[3]) // 2)); return name
        time.sleep(.5)
    print('NOT FOUND', names, re.findall(r'text="([^"]+)"', text)[:20]); return None
def shot(name): out and Path(out, f'{name}.png').write_bytes(adb('exec-out', 'screencap', '-p'))
live = lambda: requests.get(U + 'presenter/', headers=H, timeout=5).json()['live']
def arrives():
    # What really arrives now is only known by the window of OpenLP, so its log tells it
    return 'openlp:share' in adb('shell', 'dumpsys', 'power').decode().split('Wake Locks: size')[1].split('Suspend Blockers')[0]
check('starts', start())
adb('shell', 'am', 'force-stop', 'org.openlp.presenter'); adb('shell', 'pm', 'clear', 'org.openlp.presenter'); [adb('shell', 'pm', 'grant', 'org.openlp.presenter', f'android.permission.{x}') for x in ('RECORD_AUDIO', 'POST_NOTIFICATIONS')]; adb('shell', 'dumpsys', 'deviceidle', 'whitelist', '+org.openlp.presenter'); adb('shell', 'input', 'keyevent', 'KEYCODE_WAKEUP'); adb('shell', 'wm', 'dismiss-keyguard'); adb('logcat', '-c')
t = requests.post(U + 'presenter/share', headers=H).json(); query = '&'.join(f'{k}={v}' for k, v in {'host': '10.0.2.2', 'page': f'10.0.2.2:{port}', 'port': t['port'], 'ticket': t['ticket'], 'fingerprint': t['fingerprint'], 'pair': t['pair'], 'stream': 1, **({'kind': 'audio'} if kind == 'audio' else {})}.items())
adb('shell', f"am start -a android.intent.action.VIEW -d 'openlp://share?{query}' org.openlp.presenter"); time.sleep(3)
if 'text="Skip"' in tree(): tap('Skip'); time.sleep(1)
if kind != 'audio': tap({'video': 'Video', 'slides': 'Slides and texts'}[kind]); tap('Without sound')
else: tap('With the microphone')
tap('Share')
if kind != 'audio':
    for _ in range(4):
        if tap('Not now', 'While using the app', 'Allow', 'Start now', 'Start recording', 'Share screen', 'Next') in (None, 'Start now', 'Start recording', 'Share screen'): break
        time.sleep(.7)
WORDS = {'audio': 'Your sound is live'}.get(kind, 'Your screen is live'); check('it is live on the device', wait(lambda: WORDS in tree(), 25), re.findall(r'text="([^"]+)"', tree())[:12]); shot(f'{kind}_1')
if kind != 'audio': check('and in OpenLP', wait(lambda: live()['is_screen'], 10), live()); check('the page has the two buttons', wait(lambda: 'Pause the sharing' in tree(), 8))
if sys.argv[5:] == ['replace']:
    # Another device, with another address, takes its place
    from requests.adapters import HTTPAdapter
    class Other(HTTPAdapter):
        def init_poolmanager(self, *a, **k): super().init_poolmanager(*a, source_address=('127.0.0.2', 0), **k)
    two = requests.Session(); two.mount('http://', Other()); two.mount('https://', Other()); two.headers.update(H)
    a = two.post(U + 'presenter/share', json={}); check('the other one is asked', a.status_code == 409 and a.json()['error'] == 'already-sharing' and a.json()['name'], a.text); print('  sharing', a.json().get('name')); check('and nothing has changed', (kind == 'audio' or live()['is_screen']) and WORDS in tree())
    t = two.post(U + 'presenter/share', json={'replace': True}).json(); time.sleep(3); check('it goes on until the other one is there', WORDS in tree())
    requests.packages.urllib3.disable_warnings(); b = two.post(f'https://127.0.0.1:{t["port"]}/request', json={'ticket': t['ticket'], 'name': 'Tablet', 'kind': 'video'}, verify=False).json(); check('the other one is there', b.get('state') == 'accepted', b)
    TEXT = 'The sharing was interrupted: Tablet is sharing now.'; check('the first one is told', wait(lambda: TEXT in tree(), 12), re.findall(r'text="([^"]+)"', tree())[:12]); shot(f'{kind}_replaced')
    check('also in the notifications', TEXT in adb('shell', 'dumpsys', 'notification', '--noredact').decode(errors='replace')); check('nothing keeps the device awake', wait(lambda: not arrives(), 8))
    time.sleep(6); check('it does not take its place back', two.post(f'https://127.0.0.1:{t["port"]}/status', json={'token': b['token']}, verify=False).json()['state'] == 'accepted')
    adb('shell', 'am', 'force-stop', 'org.openlp.presenter'); p.kill(); p.wait(); print('RESULT', 'ALL PASSED' if not fails else f'FAILED {fails}'); sys.exit(bool(fails))
check('closes', close()); check('the device tells it', wait(lambda: 'connection is interrupted' in tree(), 40), re.findall(r'text="([^"]+)"', tree())[:8]); shot(f'{kind}_2'); check('it still wants to share', arrives()); time.sleep(6)
check('opens again', start()); begin = time.time(); check('it goes on by itself', wait(lambda: WORDS in tree(), 30), re.findall(r'text="([^"]+)"', tree())[:8]); print('  after', round(time.time() - begin, 1), 's'); shot(f'{kind}_3')
if kind != 'audio': check('and it is live in OpenLP', wait(lambda: live()['is_screen'], 10), live())
begin = time.time(); check('stop in the bar', tap('Stop') == 'Stop')
if kind != 'audio': check('OpenLP knows it', wait(lambda: not live()['is_screen'], 8), live()); check('the page has no buttons for it any more', wait(lambda: 'Pause the sharing' not in tree() and '■ Stop' not in tree(), 9), re.findall(r'text="([^"]+)"', tree())); shot(f'{kind}_4')
check('the bar has gone', wait(lambda: WORDS not in tree(), 5)); check('nothing keeps the device awake', wait(lambda: not arrives(), 8))
check('nobody can come back', not (root / 'Data' / 'screenshare' / 'resume.json').exists() or (root / 'Data' / 'screenshare' / 'resume.json').read_text() == '{}')
fails and print(adb('logcat', '-d', '-s', 'OpenLP:*', 'VideoSender:*', 'ScreenSender:*', 'openlp:*').decode(errors='replace')[-2500:]); adb('shell', 'am', 'force-stop', 'org.openlp.presenter'); p.kill(); p.wait(); print('RESULT', 'ALL PASSED' if not fails else f'FAILED {fails}')
