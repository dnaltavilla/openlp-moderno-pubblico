# flake8: noqa
"""reconnect.py <repo> <adb> <remote|presenter> <seconds>...: on an emulator (as root) the computer does not answer for a while, as behind the firewall of Windows while OpenLP is closed. How long after it is back do the pages of the app work again?"""
import re, subprocess, sys, threading, time
sys.path.insert(0, __file__.replace('\\','/').rsplit('/',1)[0]); import boot
ADB, PAGE = sys.argv[2:4]; TIMES = list(map(int, sys.argv[4:])); PORTS = (4390, 4391)
def scenario(check, spin, root):
    from openlp.core.api import app, pairing
    seen = []
    def note():
        from flask import request
        if request.remote_addr == '127.0.0.1' and 'Android' in request.headers.get('User-Agent', ''): seen.append((time.time(), request.path))
    app.before_request_funcs.setdefault(None, []).append(note)
    from openlp.core.api.presence import Presence; came = []; enter = Presence._enter; Presence._enter = lambda *a: (came.append(time.time()), enter(*a))[1]
    def adb(*a):
        result = {}; t = threading.Thread(target=lambda: result.update(r=subprocess.run([ADB, *a], capture_output=True, timeout=60).stdout)); t.start()
        while t.is_alive(): spin(20)
        return result.get('r')
    def wait(function, seconds):
        end = time.time() + seconds
        while time.time() < end:
            if function(): return True
            spin(50)
        return False
    def wall(is_there):
        for port in PORTS: adb('shell', 'iptables', '-A' if is_there else '-D', 'INPUT', '-p', 'tcp', '--sport', str(port), '-j', 'DROP')
    adb('shell', 'iptables', '-F', 'INPUT')
    tree = lambda: adb('exec-out', 'uiautomator dump /sdcard/ui.xml > /dev/null; cat /sdcard/ui.xml').decode('utf-8', 'replace')
    def tap(name):
        for _ in range(10):
            m = re.search(rf'<node[^>]*(?:text|content-desc)="{name}"[^>]*bounds="\[(\d+),(\d+)\]\[(\d+),(\d+)\]"', tree())
            if m: a = list(map(int, m.groups())); adb('shell', 'input', 'tap', str((a[0] + a[2]) // 2), str((a[1] + a[3]) // 2)); return True
            spin(400)
    adb('shell', 'am', 'force-stop', 'org.openlp.presenter')
    adb('shell', 'am', 'start', '-a', 'android.intent.action.VIEW', '-d', f"'openlp://open?page=10.0.2.2:4390&pair={pairing.create_code()}'", 'org.openlp.presenter')
    check('the app is open', wait(lambda: any('/api/' in p for _, p in seen), 25), seen)
    if PAGE == 'remote': check('the remote is open', tap('Remote') and wait(lambda: any('service/items' in p for _, p in seen), 10), seen[-5:])
    spin(3000)
    for away in TIMES:
        import asyncio; from openlp.core.api.presence import presence; from openlp.core.common.registry import Registry
        # As when OpenLP is closed: it says goodbye, then nothing answers
        Registry().get('main_window').ws_server.say_goodbye(); wall(True); presence.is_closing = False; came.clear(); spin(away * 1000); seen.clear(); came.clear(); wall(False); begin = time.time()
        ok = wait(lambda: any('/api/' in p for t, p in seen), 60); first = seen[0][0] - begin if seen else 99
        print(f'   {PAGE}, away {away} s: first request after {first:.1f} s', flush=True); check('back soon', ok and first < 5, first); spin(4000); print('   connected after', [round(t - begin, 1) for t in came]); print('  ', [(round(t - begin, 1), p.split('v2/')[-1]) for t, p in seen][:12])
    open('reconnect.png', 'wb').write(adb('exec-out', 'screencap', '-p')) if '--picture' in sys.argv else None
boot.run(sys.argv[1], scenario, {'api/password': 'prova-e2e', 'api/port': 4390, 'api/websocket port': 4391, 'core/language': 'it', 'api/ask device name': False}, web=True, timeout=300)
