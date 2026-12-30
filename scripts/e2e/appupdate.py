# flake8: noqa
"""appupdate.py <repo> <adb> <folder for pictures> <old app of the singers, the first one> <old app of the singers, the second one> <old presenter app> <1|2>: on an emulator, every app gets the new one from the page, and the browser really asks OpenLP for it"""
import subprocess, sys, threading, time, re
sys.path.insert(0, __file__.replace('\\', '/').rsplit('/', 1)[0]); import boot
ADB, OUT, FIRST, SECOND, OLD, turn = sys.argv[2:8]; HOST = '10.0.2.2:4390'; S, P = 'org.openlp.singers', 'org.openlp.presenter'
def scenario(check, spin, root):
    from flask import request
    from openlp.core.api import app
    from openlp.core.api.versions.v2.presenter import APP_PATH
    asked = []
    # The browser has to load the whole file, also when it knows it from the last time
    @app.before_request
    def forget(): [request.environ.pop(k, None) for k in ('HTTP_IF_NONE_MATCH', 'HTTP_IF_MODIFIED_SINCE') if request.path.endswith('.apk')]; return None
    @app.after_request
    def see(answer):
        if request.path.endswith('.apk') and request.method == 'GET': asked.append((request.path, request.user_agent.string[-60:], answer.status_code))
        return answer
    def adb(*a):
        result = []; t = threading.Thread(target=lambda: result.append(subprocess.run([ADB, *a], capture_output=True, timeout=60).stdout)); t.start()
        while t.is_alive(): spin(20)
        return result[0] if result else b''
    tree = lambda: adb('exec-out', 'uiautomator dump /sdcard/ui.xml > /dev/null; cat /sdcard/ui.xml').decode('utf-8', 'replace')
    def tap(*names, tries=8):
        for _ in range(tries):
            text = tree()
            for name in names:
                m = re.search(rf'<node[^>]*(?:text|content-desc)="{name}"[^>]*bounds="\[(\d+),(\d+)\]\[(\d+),(\d+)\]"', text, re.I)
                if m: a = list(map(int, m.groups())); adb('shell', 'input', 'tap', str((a[0] + a[2]) // 2), str((a[1] + a[3]) // 2)); return name
            spin(250)
        print('NOT FOUND', names, re.findall(r'(?:text|content-desc)="([^"]+)"', text)[:30]); return None
    def shows(text, seconds=10):
        end = time.time() + seconds
        while time.time() < end:
            if re.search(text, tree()): return True
        return False
    shot = lambda name: open(f'{OUT}/{name}.png', 'wb').write(adb('exec-out', 'screencap', '-p'))
    front = lambda: (re.search(r'topResumedActivity=.*? (\S+)/', adb('shell', 'dumpsys', 'activity', 'activities').decode('utf-8', 'replace')) or [0, ''])[1]
    version = lambda package: re.findall(r'version(?:Code|Name)=(\S+)', adb('shell', 'dumpsys', 'package', package).decode())[:2]
    new = {S: str(APP_PATH.parent / 'openlp-singers.apk'), P: str(APP_PATH.parent / 'openlp-presenter.apk')}
    def install(package, file): adb('uninstall', package); check('installed', b'Success' in adb('install', file))
    def singers():
        adb('shell', 'am', 'start', '-n', f'{S}/.MainActivity'); spin(1200); text = tree()
        for name in ('Skip', 'Close', 'Start'):
            if f'"{name}"' in text: tap(name); break
        tap('.*4316'); adb('shell', 'input', 'text', HOST); adb('shell', 'input', 'keyevent', '111'); tap('Connect')
    def browser(name, path):
        end = time.time() + 15
        while time.time() < end and not any(a[0] == path for a in asked):
            spin(300)
            if front() == 'com.android.chrome' and 'Enable Google Play' in tree(): adb('shell', 'input', 'keyevent', '4')
            if front() == 'com.android.chrome': [tap(x, tries=1) for x in ('Use without an account', 'No thanks', 'Accept &amp; continue', 'Download anyway') if f'"{x}"' in tree()]
        check(name, any(a[0] == path and a[2] == 200 and 'wv' not in a[1] for a in asked), (asked, front())); print('  ', asked[-1:], front()); shot(name.replace(' ', '_')); asked.clear(); adb('shell', 'am', 'force-stop', 'com.android.chrome')

    adb('shell', 'am', 'force-stop', 'com.android.chrome')
    if turn == '1':
        print('--- the first app of the singers'); install(S, FIRST); singers(); check('it offers to copy the address', shows('Copy the address')); tap('Copy the address'); check('it is copied', shows('Copied. Paste it')); shot('copied')
        adb('shell', 'am', 'start', '-a', 'android.intent.action.VIEW', '-d', 'about:blank', 'com.android.chrome'); spin(1500); [tap(x, tries=1) for x in ('Use without an account', 'No thanks') if f'"{x}"' in tree()]
        adb('shell', 'am', 'force-stop', 'com.android.chrome'); check('the new one installs over it', b'Success' in adb('install', '-r', new[S])); print('  ', version(S)); adb('shell', 'am', 'start', '-n', f'{S}/.MainActivity'); spin(3500); check('no offer any more', not shows('Copy the address|new version', 1.5)); shot('singers_new')
        print('--- the second app of the singers'); install(S, SECOND); singers(); check('it offers the update', shows('new version')); tap('Update'); browser('the browser gets the singers app', '/openlp-singers.apk')
    else:
        for name, file in (('old', OLD), ('new', new[P])):
            print('--- the page of the singers in the other app,', name); install(P, file); adb('shell', 'am', 'start', '-a', 'android.intent.action.VIEW', '-d', f'"openlp://open?page={HOST}&view=remote"', P); spin(3000)
            text = tree(); [tap(x, tries=1) for x in ('Skip', 'Close', 'Later', 'Not now') if f'"{x}"' in text]; tap('.*More'); shot('more_' + name); tap('Words for the singers', 'For the singers', '.*singers.*'); check('the page offers the app', shows('Install the app')); tap('Install the app'); browser(f'the browser gets it from the {name} app', '/openlp-singers.apk')
        check('the update installs over the old one', (adb('uninstall', P), adb('install', OLD), adb('install', '-r', new[P]))[-1].count(b'Success') == 1); print('  ', version(P), version(S))
    log = adb('logcat', '-d', '-s', 'AndroidRuntime:E').decode('utf-8', 'replace'); check('no crash', 'org.openlp' not in log, log[-800:])
boot.run(sys.argv[1], scenario, {'api/password': 'prova-e2e', 'api/port': 4390, 'api/websocket port': 4391, 'api/ip address': '0.0.0.0'}, web=True, timeout=112)
