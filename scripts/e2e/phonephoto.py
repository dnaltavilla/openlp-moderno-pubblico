# flake8: noqa
"""phonephoto.py <repo> <adb> [folder for pictures]: the app on an emulator, which the computer has forgotten, gets in with a code again without a restart. Then it makes a song from a photo and sends it live"""
import subprocess, sys, threading, requests, time, re, os
sys.path.insert(0, __file__.replace('\\', '/').rsplit('/', 1)[0]); import boot
ADB, out = sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else None; HOST = '10.0.2.2'  # The computer, seen from the emulator
def scenario(check, spin, root):
    from openlp.core.api import pairing
    from openlp.core.api.devices import get_devices, forget_device
    from openlp.core.common.registry import Registry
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
    apk = f'{REPO}/openlp/core/api/pages/openlp-presenter.apk'
    print(adb('install', '-r', apk).decode()[-40:].strip()); adb('shell', 'pm', 'clear', 'org.openlp.presenter'); adb('shell', 'input', 'keyevent', 'KEYCODE_WAKEUP'); adb('shell', 'wm', 'dismiss-keyguard')
    source = open(__file__.replace('\\', '/').rsplit('/', 1)[0] + '/ocr.py', encoding='utf-8').read(); names = {}; exec(source[source.index('def draw'):source.index('def scenario')], names)
    names['draw'](root / 'foto.png'); adb('push', str(root / 'foto.png'), '/sdcard/Pictures/foto.png'); adb('shell', 'am', 'broadcast', '-a', 'android.intent.action.MEDIA_SCANNER_SCAN_FILE', '-d', 'file:///sdcard/Pictures/foto.png')
    link = lambda: adb('shell', f"am start -W -a android.intent.action.VIEW -d 'openlp://open?page={HOST}:4416&pair={pairing.create_code()}' org.openlp.presenter")
    link(); check('the app is in', wait(lambda: len(get_devices()) == 1, 25))
    if not get_devices(): return
    spin(1500); shot('a_in')
    for device in get_devices(): forget_device(device['id'])
    print('--- The computer has forgotten it'); link(); check('a new code lets it in again, without a restart', wait(lambda: len(get_devices()) == 1, 20)); spin(2500); text = tree(); shot('b_again')
    check('no error stays', not re.search('You have to log in|Accesso necessario|code is wrong', text), re.findall(r'text="([^"]+)"', text)[:12])
    print('--- A song from a photo'); tap('Remote'); tap('More', 'Altro'); spin(500); check('songs', tap('Write or edit a song', 'Scrivi o modifica un brano') is not None); check('new song', tap('New song', 'Nuovo brano') is not None)
    check('photo', tap('Take it from a photo', 'Importa da foto') is not None); check('choose', tap('Choose or take photos', 'Scegli o scatta foto') is not None); spin(2500); shot('c_choose'); text = tree(); print('  chooser:', re.findall(r'text="([^"]+)"', text)[:14])
    tap('Media', 'Files', 'File', 'Photos', tries=3); spin(1500); shot('d_files')
    if 'foto.png' not in tree(): print('  ', re.findall(r'(?:text|content-desc)="([^"]+)"', tree())[:25])
    tap('foto.png', 'foto.png, [^"]*', 'Photo taken[^"]*', tries=5); spin(800); tap('Select', 'Open', r'Add[^"]*', 'Done', tries=4)
    check('the verses are there', shows('Verses found: 3|Strofe trovate: 3', 40)); shot('e_verses')
    check('save', tap('Save', 'Salva') is not None); check('it asks', shows('Send live|Manda in diretta', 10)); shot('f_ask'); tap('Send live', 'Manda in diretta'); check('it is live', wait(lambda: live.service_item is not None and live.service_item.title == 'Grande è il Signore', 10)); shot('g_live')
    left = adb('shell', 'content query --uri content://media/external/images/media --projection _display_name').decode(); check('no empty photo stays', 'OpenLP-' not in left, left)
REPO = os.path.abspath(sys.argv[1])
boot.run(sys.argv[1], scenario, web=True, timeout=170, settings={'api/password': 'prova-e2e'})
