# flake8: noqa
"""appguide.py <repo> <adb> <folder for pictures>: on an emulator, both apps explain themselves the first time and when the user wants it, and the computer asks for the name of the phone"""
import re, subprocess, sys, threading, time
sys.path.insert(0, __file__.replace('\\','/').rsplit('/',1)[0]); import boot
ADB, out = sys.argv[2:4]; HOST = '10.0.2.2:4390'
def scenario(check, spin, root):
    from PySide6 import QtWidgets
    from openlp.core.api import pairing
    from openlp.core.api.devices import get_devices
    from openlp.core.api.versions.v2.presenter import APP_PATH
    from openlp.core.common.registry import Registry
    from openlp.core.ui import notices
    notices.is_in_the_way = lambda: False
    def thread(function):
        result = {}; t = threading.Thread(target=lambda: result.update(r=function())); t.start()
        while t.is_alive(): spin(20)
        return result.get('r')
    def wait(function, seconds=12):
        end = time.time() + seconds
        while time.time() < end:
            if function(): return True
            spin(150)
        return False
    adb = lambda *a: thread(lambda: subprocess.run([ADB, *a], capture_output=True, timeout=60).stdout)
    tree = lambda: adb('exec-out', 'uiautomator dump /sdcard/ui.xml > /dev/null; cat /sdcard/ui.xml').decode('utf-8', 'replace')
    shows = lambda text, seconds=12: wait(lambda: text in tree(), seconds)
    def tap(name):
        for _ in range(8):
            m = re.search(rf'<node[^>]*(?:text|content-desc)="{name}"[^>]*bounds="\[(\d+),(\d+)\]\[(\d+),(\d+)\]"', tree())
            if m: a = list(map(int, m.groups())); adb('shell', 'input', 'tap', str((a[0] + a[2]) // 2), str((a[1] + a[3]) // 2)); return True
            spin(300)
        print('NOT FOUND', name, re.findall(r'(?:text|content-desc)="([^"]+)"', tree())[:40]); return False
    shot = lambda name: open(f'{out}/{name}.png', 'wb').write(adb('exec-out', 'screencap', '-p'))
    def start(app, *more): adb('shell', 'am', 'start', '-a', 'android.intent.action.MAIN', '-c', 'android.intent.category.LAUNCHER', *more, '-n', f'{app}/.MainActivity')
    # Where to tap in every animation, as in GuideScene.java
    PLACES = {'pre': (None, (60, 62), (87, 98), (60, 84), (60, 128)), 'sin': (None, (60, 62), (81, 134), (60, 128), (81, 84))}
    def try_it(short, n):
        place = PLACES[short][n]; hint = 'Prova: tocca il punto indicato'; words = tree()
        if place is None: check(f'{short}: nothing to try in step {n + 1}', hint not in words); return
        m = re.search(rf'<node[^>]*content-desc="{hint}"[^>]*bounds="\[(\d+),(\d+)\]\[(\d+),(\d+)\]"', words); check(f'{short}: something to try in step {n + 1}', m is not None)
        if not m: return
        a = list(map(int, m.groups())); f = (a[2] - a[0]) / 300
        adb('shell', 'input', 'tap', str(a[0] + 5), str(a[1] + 5)); spin(300); check('   elsewhere is not enough', hint in tree())
        adb('shell', 'input', 'tap', str(round(a[0] + place[0] * f)), str(round(a[1] + place[1] * f))); check('   it notices the tap', shows('Fatto! Puoi andare avanti', 6)); spin(700)
    adb('shell', 'settings put global hide_error_dialogs 1')  # Bluetooth of the emulator
    old = adb('shell', 'settings', 'get', 'global', 'device_name').decode().strip(); adb('shell', "settings put global device_name 'Telefono di Prova è'")
    for app, name, title, count in (('org.openlp.presenter', 'openlp-presenter.apk', 'Benvenuto in OpenLP', 6), ('org.openlp.singers', 'openlp-singers.apk', 'Benvenuto in OpenLP Singers', 5)):
        short = name[7:10]; adb('uninstall', app); check(f'{short}: installed', b'Success' in adb('install', str(APP_PATH.parent / name))); adb('shell', 'cmd', 'locale', 'set-app-locales', app, '--locales', 'it-IT')
        start(app); check(f'{short}: the guide comes the first time', shows(title)); 
        for n in range(count - 1): shot(f'ag_{short}{n + 1}'); check(f'{short}: step {n + 1}', f'Passo {n + 1} di {count}' in tree()); try_it(short, n); shot(f'ag_{short}{n + 1}_done'); tap('Avanti')
        try_it(short, count - 1) if short == 'sin' else None; shot(f'ag_{short}{count}'); adb('shell', 'input', 'keyevent', 'BACK'); check(f'{short}: back', shows(f'Passo {count - 1} di {count}', 5)); tap('Avanti'); tap('Inizia'); check(f'{short}: then the computers', shows('Collegati a OpenLP') and 'Passo' not in tree()); shot(f'ag_{short}_connect')
        adb('shell', 'am', 'force-stop', app); start(app); check(f'{short}: only once', shows('Collegati a OpenLP') and 'Passo' not in tree())
        if short == 'sin': tap('Altre opzioni')
        tap('Guida'); check(f'{short}: when the user wants it', shows(title)); tap('Salta'); check(f'{short}: closed', wait(lambda: 'Passo' not in tree(), 5))
    adb('shell', 'am', 'start', '-a', 'android.intent.action.VIEW', '-d', f"'openlp://open?page={HOST}&pair={pairing.create_code()}'", 'org.openlp.presenter')
    forms = lambda: [w for w in QtWidgets.QApplication.topLevelWidgets() if isinstance(w, notices.DeviceNameForm) and w.isVisible()]
    check('the computer asks for the name', wait(forms, 20) and forms()[0].name_edit.text() == 'Telefono di Prova è', [f.name_edit.text() for f in forms()]); forms() and forms()[0].accept(); check('remembered', [d['name'] for d in get_devices()] == ['Telefono di Prova è'], get_devices())
    spin(1500); shot('ag_page'); check('in the page, too', tap('Guida dell’app') and shows('Benvenuto in OpenLP')); tap('Salta')
    adb('shell', f"settings put global device_name '{old}'")
boot.run(sys.argv[1], scenario, {'api/password': 'prova-e2e', 'api/port': 4390, 'api/websocket port': 4391, 'core/language': 'it'}, web=True, timeout=330)
