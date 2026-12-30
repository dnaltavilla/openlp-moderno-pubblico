# flake8: noqa
"""apppair.py <repo> <adb> [folder for pictures]: on an emulator without the app, the remote invites to install it. Then the app lists every OpenLP which is open, connects to the chosen one, and pauses what it shares"""
import subprocess, sys, threading, requests, time, re, os
sys.path.insert(0, __file__.rsplit('\\',1)[0].rsplit('/',1)[0]); import boot
ADB, out = sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else None; HOST = '10.0.2.2'  # The computer, seen from the emulator
def scenario(check, spin, root):
    from openlp.core.api import discovery
    from openlp.core.api.versions.v2.presenter import APP_PATH
    from openlp.core.common.registry import Registry
    from openlp.core.threading import run_thread
    r = Registry(); live = r.get('live_controller')
    def thread(function):
        result = {}; t = threading.Thread(target=lambda: result.update(r=function())); t.start()
        while t.is_alive(): spin(20)
        return result.get('r')
    def wait(function, seconds=15):
        end = time.time() + seconds
        while time.time() < end:
            if function(): return True
            spin(200)
        return False
    adb = lambda *a: thread(lambda: subprocess.run([ADB, *a], capture_output=True, timeout=90).stdout)
    def tree(): adb('shell', 'uiautomator', 'dump', '/sdcard/ui.xml'); return adb('exec-out', 'cat', '/sdcard/ui.xml').decode('utf-8', 'replace')
    def tap(*names, tries=12):
        for _ in range(tries):
            text = tree()
            for name in names:
                m = re.search(rf'<node[^>]*(?:text|content-desc)="{name}"[^>]*bounds="\[(\d+),(\d+)\]\[(\d+),(\d+)\]"', text, re.I)
                if m: a = list(map(int, m.groups())); adb('shell', 'input', 'tap', str((a[0] + a[2]) // 2), str((a[1] + a[3]) // 2)); return name
            spin(400)
        print('NOT FOUND', names, re.findall(r'(?:text|content-desc)="([^"]+)"', text)[:25]); return None
    def shot(name):
        if out: open(f'{out}/{name}.png', 'wb').write(adb('exec-out', 'screencap', '-p'))
    shows = lambda text, seconds=20: wait(lambda: re.search(text, tree()) is not None, seconds)
    front = lambda: 'org.openlp.presenter' in adb('shell', 'dumpsys activity activities | grep -m1 topResumedActivity').decode()
    H = {'Authorization': thread(lambda: requests.post('http://127.0.0.1:4390/api/v2/core/login', json={'username': 'openlp', 'password': 'prova-e2e'}).json())['token']}
    adb('uninstall', 'org.openlp.presenter'); adb('shell', 'pm', 'clear', 'com.android.chrome'); adb('shell', 'input', 'keyevent', 'KEYCODE_WAKEUP'); adb('shell', 'wm', 'dismiss-keyguard')
    browse = lambda path: adb('shell', f"am start -a android.intent.action.VIEW -d 'http://{HOST}:4390{path}' com.android.chrome")
    print('--- Chrome, without the app'); browse('/'); 
    for _ in range(4):
        if 'Install the app' in tree(): break
        tap('Use without an account', 'No thanks', 'Accept.*', 'Got it', 'No, thanks', tries=2)
    check('the remote invites to install the app', shows('Install the app')); shot('pair_invite')
    tap('Open in the app'); check('without the app it is told', shows('not installed')); check('   and the browser is still there', 'com.android.chrome' in adb('shell', 'dumpsys activity activities | grep -m1 topResumedActivity').decode()); shot('pair_missing')
    tap('Install the app')
    for _ in range(3):
        if tap('Download anyway', 'Download', 'Allow', 'Continue', tries=3) is None: break
        spin(800)
    size = str(APP_PATH.stat().st_size); check('it is downloaded', wait(lambda: size in adb('shell', 'ls -l /sdcard/Download').decode(), 40), adb('shell', 'ls -l /sdcard/Download')); shot('pair_steps')
    check('it can be installed', b'Success' in adb('install', '-r', '-g', str(APP_PATH)))
    print('--- the list'); second = discovery.DiscoveryWorker('0.0.0.0', 4326); second.get_answer = lambda: b'{"openlp": "OpenLP Separato", "computer": "Regia", "version": "4", "port": 4326, "id": "two"}'; run_thread(second, 'second')
    adb('shell', 'am', 'start', '-n', 'org.openlp.presenter/.MainActivity'); begun = time.time(); spin(1500); shot('pair_search')
    import socket; name = socket.gethostname(); check('this computer is in the list', shows(re.escape(name), 9)); print('after', round(time.time() - begun, 1), 's'); check('the other OpenLP too', shows('Regia', 6)); shot('pair_list')
    second.stop(); check('who is closed goes away', wait(lambda: 'Regia' not in tree(), 16)); check('   and the other one stays', name in tree())
    is_reachable = '10.0.2.3:' not in tree(); check('it is chosen with a tap', tap(name) == name)  # Some emulators answer the search with an address which leads nowhere
    check('its page opens', shows('Code shown by OpenLP|Password|User name|With user name', 30)) if is_reachable else print('SKIPPED its page opens'); shot('pair_connected')
    print('--- from the browser into the app'); browse('/'); tap('Open in the app'); check('the app opens', wait(front, 12)); check('   at the remote', shows('Service', 15)); shot('pair_remote')
    print('--- the pause'); t = thread(lambda: requests.post('http://127.0.0.1:4390/api/v2/presenter/share', headers=H).json())
    adb('shell', f"am start -a android.intent.action.VIEW -d 'openlp://share?host={HOST}&page={HOST}:4390&port={t['port']}&ticket={t['ticket']}&fingerprint={t['fingerprint']}&pair={t['pair']}' org.openlp.presenter"); tap('Video'); tap('Without sound'); tap('Share')
    def allow():
        for _ in range(4):
            if tap('Not now', 'While using the app', 'Start now', 'Start recording', tries=8) in (None, 'Start now', 'Start recording'): return
            spin(500)
    allow(); wait(lambda: r.get('screen_share_form') is not None, 20); form = r.get('screen_share_form'); check('live', wait(lambda: form.live_item is not None and form.is_connected, 30), form.status_label.text())
    # A clock with seconds, so that something always changes
    move = lambda: adb('shell', 'am', 'start', '-n', 'org.openlp.presenter/.MainActivity')
    move(); spin(2500); see = lambda: form.window.get_picture().toImage().scaled(120, 120)
    def differ(one, other):
        a, b = (i.convertToFormat(i.Format.Format_RGB888).constBits().tobytes() for i in (one, other)); return max(abs(x - y) for x, y in zip(a, b))  # Of 255
    check('the app can pause', tap('Pause') == 'Pause'); check('paused in OpenLP', wait(lambda: form.is_paused, 6)); check('the app tells it', shows('Paused') and 'Resume' in tree()); shot('pair_paused'); spin(500); before = see(); out and form.window.get_picture().save(f'{out}/pair_before.png')
    adb('shell', 'am', 'start', '-a', 'android.settings.SETTINGS'); spin(3500); check('the audience does not see the other app', (gap := differ(see(), before)) <= 2, gap); check('it is still connected', form.is_connected and form.live_item is not None)
    if out: form.window.get_picture().save(f'{out}/pair_kept.png')
    adb('shell', 'cmd', 'statusbar', 'expand-notifications'); spin(3000); shot('pair_notification'); found = tap('Resume', tries=1) or tap('Expand', tries=2) and tap('Resume', tries=4); check('the notification goes on with it', found == 'Resume' and wait(lambda: not form.is_paused, 6)); adb('shell', 'cmd', 'statusbar', 'collapse'); spin(2500); check('now the other app is seen', (gap := differ(see(), before)) > 60, gap)
    if out: form.window.get_picture().save(f'{out}/pair_resumed.png')
    form.pause_button.click(); move(); check('paused on the computer: the app knows it', shows('Resume', 8)); check('it goes on in the app', tap('Resume') == 'Resume' and wait(lambda: not form.is_paused, 6))
    adb('shell', 'svc', 'wifi', 'disable') if False else None
    tap('Pause'); wait(lambda: form.is_paused, 6); check('stopped while it is paused', tap('Stop') == 'Stop' and wait(lambda: form.live_item is None and form.sharer is None, 10)); check('the next one is not paused', not form.is_paused and not live.is_frozen)
    print(adb('logcat', '-d', '-s', 'AndroidRuntime:E').decode(errors='replace')[-800:]); adb('shell', 'am', 'force-stop', 'org.openlp.presenter'); form.stop(); form.close()
boot.run(sys.argv[1], scenario, {'api/password': 'prova-e2e', 'api/port': 4390, 'api/websocket port': 4391, 'core/screen share port': 4397, 'core/display on monitor': True}, web=True, timeout=280)
