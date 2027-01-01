# flake8: noqa
"""appback.py <repo> <adb> [folder for pictures]: in the app on an emulator, the button for going back leads to where the user came from, and not to the first page"""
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
    from openlp.core.lib.serviceitem import ServiceItem
    item = ServiceItem(r.get('songs').plugin); item.title = 'Canto di prova'; item.add_icon(); [item.add_from_text('Riga ' + tag, tag) for tag in ('V1', 'V2')]; live.add_service_item(item)
    adb('uninstall', 'org.openlp.presenter'); adb('shell', 'input', 'keyevent', 'KEYCODE_WAKEUP'); adb('shell', 'wm', 'dismiss-keyguard'); check('installed', b'Success' in adb('install', '-r', '-g', str(APP_PATH)))
    back = lambda: (adb('shell', 'input', 'keyevent', 'KEYCODE_BACK'), spin(1200))
    selected = lambda: (re.findall(r'text="(Service|Search|Live|More)"[^>]*selected="true"', tree()) or [''])[0]
    adb('logcat', '-c'); adb('shell', f"am start -a android.intent.action.VIEW -d 'openlp://open?page={HOST}:4390&view=remote' org.openlp.presenter"); check('the remote opens', shows('text="Search"', 30)); 
    for _ in range(6):
        if not tap('Skip', 'Close the guide', tries=1): break
    shot('back_1'); tap('Live'); check('the live page', shows('Riga V2')); shot('back_2')
    tap('More'); check('the other page', shows('Stage|Words for the singers')); back(); check('back to the live page', shows('Riga V2') and front(), tree()[-400:])
    tap('More'); print([t for t in re.findall(r'(?:text|content-desc)="([^"]+)"', tree())]); tap('Singers', 'Words for the singers', 'Stage', 'Stage view'); spin(2000); shot('back_3'); back(); check('from another page back to the one with the others', shows('text="Search"') and front()); shot('back_4'); back(); check('and then to the live page', shows('Riga V2') and front())
    print('--- the other side of the app'); tap('Present'); check('the presenter', shows('Code shown by OpenLP|Password|With user name|Ask', 20)); shot('back_5'); back(); check('back to the live page of the remote', shows('Riga V2') and front()); shot('back_6')
    back(); check('to the first page, and only then out of the app', front() and 'Riga V2' not in tree()); back(); check('out of it', wait(lambda: not front(), 6)); print(adb('logcat', '-d', '-s', 'AndroidRuntime:E').decode(errors='replace')[-800:])
boot.run(sys.argv[1], scenario, {'api/password': 'prova-e2e', 'api/port': 4390, 'api/websocket port': 4391, 'api/ip address': '0.0.0.0', 'core/display on monitor': True}, web=True, timeout=165)
