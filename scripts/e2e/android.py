# flake8: noqa
"""android.py <repo> <adb> [folder for pictures]: the app in an emulator or device which is connected with adb sends its screen to the real application"""
import subprocess, sys, threading, requests, time, re, os
sys.path.insert(0, __file__.rsplit('\\',1)[0].rsplit('/',1)[0]); import boot
ADB, out = sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else None
def scenario(check, spin, root):
    from PySide6 import QtCore, QtGui
    from openlp.core.common.registry import Registry
    from openlp.core.lib import screenshare
    r = Registry(); live = r.get('live_controller'); address = (screenshare.get_addresses() or ['127.0.0.1'])[0]; U = f'http://{address}:4390'; P = '/api/v2/presenter/'
    def wait(function, seconds=15):
        end = time.time() + seconds
        while time.time() < end:
            if function(): return True
            spin(200)
        return False
    def thread(function):
        result = {}; t = threading.Thread(target=lambda: result.update(r=function())); t.start()
        while t.is_alive(): spin(20)
        return result.get('r')
    adb = lambda *a: thread(lambda: subprocess.run([ADB, *a], capture_output=True, timeout=30).stdout)
    http = lambda method, path, **k: thread(lambda: requests.request(method, U + path, timeout=30, **k))
    def tree(): adb('shell', 'uiautomator', 'dump', '/sdcard/ui.xml'); return adb('exec-out', 'cat', '/sdcard/ui.xml').decode('utf-8', 'replace')
    def tap(*names):
        for _ in range(12):
            text = tree()
            for name in names:
                m = re.search(rf'<node[^>]*(?:text|content-desc)="{name}"[^>]*bounds="\[(\d+),(\d+)\]\[(\d+),(\d+)\]"', text, re.I)
                if m: a = list(map(int, m.groups())); adb('shell', 'input', 'tap', str((a[0] + a[2]) // 2), str((a[1] + a[3]) // 2)); return name
            spin(500)
        print('NOT FOUND', names, re.findall(r'text="([^"]+)"', text)[:20]); return None
    H = {'Authorization': http('POST', '/api/v2/core/login', json={'username': 'openlp', 'password': 'prova-e2e'}).json()['token']}
    adb('shell', 'am', 'force-stop', 'org.openlp.presenter'); adb('shell', 'pm', 'clear', 'org.openlp.presenter'); adb('shell', 'input', 'keyevent', 'KEYCODE_WAKEUP'); adb('shell', 'wm', 'dismiss-keyguard')
    page = http('GET', '/openlp-presenter.apk'); check('the app can be downloaded', page.status_code == 200 and page.content[:2] == b'PK' and page.headers['Content-Type'] == 'application/vnd.android.package-archive')
    t = http('POST', P + 'share', headers=H).json(); query = f'host={address}&page={address}:4390&port={t["port"]}&ticket={t["ticket"]}&fingerprint={t["fingerprint"]}&pair={t["pair"]}'; pair = t["pair"]
    adb('shell', f"am start -a android.intent.action.VIEW -d 'openlp://share?{query}' org.openlp.presenter"); check('it asks first', wait(lambda: 'Without sound' in tree(), 15)); check('slides', tap('Slides and texts') is not None); check('the sound of the device can be chosen', tap('With the sound of this device') is not None); check('share', tap('Share') == 'Share')
    adb('shell', 'am start -a android.intent.action.VIEW -t audio/x-wav -d file:///sdcard/Download/tone.wav') if False else None
    def allow():
        for _ in range(5):
            name = tap('Go on', 'While using the app', 'Allow', 'Start now', 'Start recording'); print('tapped', name)
            if name in (None, 'Start now', 'Start recording'): return
            spin(700)
    allow()
    wait(lambda: r.get('screen_share_form') is not None, 25); form = r.get('screen_share_form'); check('it is live by itself', wait(lambda: form.live_item is not None, 25), form.status_label.text()); print(form.status_label.text())
    from openlp.core.api import pairing
    check('the page in the app has logged in by itself', wait(lambda: not pairing.is_code_open(pair), 10) and pairing.get_seen_devices(), pairing.get_seen_devices())
    # Another app plays a sound: tone.wav has to be in the folder Download of the device
    levels = []; form.receiver.level_changed.connect(levels.append)
    check('there is a sound, still silent', wait(lambda: levels and levels[-1] >= 0, 10) and max(levels) < .001, levels[-3:])
    adb('shell', 'am start -a android.intent.action.VIEW -t audio/x-wav -d file:///sdcard/Download/tone.wav'); check('the sound of another app arrives', wait(lambda: levels[-1] > .05, 15), levels[-5:]); print('level', levels[-1], form.sound_label.text())
    heard = []; form.receiver.web_view.page().runJavaScript('[video.volume, video.muted, video.paused].join()', heard.append); spin(300); check('it is heard', heard == ['1,false,false'], heard)
    def press(name):
        # The player stops when our app is in front, so it starts again, and must really play
        adb('shell', 'am', 'force-stop', 'com.google.android.apps.youtube.music'); adb('shell', 'am', 'start', '-n', 'org.openlp.presenter/.MainActivity'); check(f'{name} in the app', tap(name) == name)
        adb('shell', 'am start -a android.intent.action.VIEW -t audio/x-wav -d file:///sdcard/Download/tone.wav'); check('   the player plays', wait(lambda: re.search(rb'AudioPlaybackConfiguration.*state:started attr:AudioAttributes: usage=USAGE_MEDIA', adb('shell', 'dumpsys', 'audio')), 12)); levels.clear(); spin(3500)
    press('Mute'); check('it is silent', levels and max(levels) == 0, levels); press('Sound on'); check('it is heard again', levels and levels[-1] > .05, levels)
    adb('shell', 'am', 'force-stop', 'com.google.android.apps.youtube.music'); adb('shell', 'am', 'start', '-a', 'android.settings.SETTINGS'); spin(3500)
    def picture():
        i = form.window.get_picture().toImage(); return i, len({i.pixel(x, y) for x in range(5, i.width(), 23) for y in range(5, i.height(), 23)})
    image, colours = picture(); check('the screen of the device is here', colours > 8, colours)
    if out: image.save(f'{out}/android_live.png'); open(f'{out}/android_app.png', 'wb').write(adb('exec-out', 'screencap', '-p'))
    import time as clock; begin = clock.perf_counter(); [form.window.get_picture() for _ in range(20)]; print('one picture for the preview costs', round((clock.perf_counter() - begin) * 50, 1), 'ms')
    ratio = lambda: form.receiver.web_view.page()
    size = []; ratio().runJavaScript('video.videoWidth + "x" + video.videoHeight', size.append); spin(300); print('size', size)
    adb('shell', 'settings', 'put', 'system', 'accelerometer_rotation', '0'); adb('shell', 'settings', 'put', 'system', 'user_rotation', '1'); spin(4000); ratio().runJavaScript('video.videoWidth + "x" + video.videoHeight', size.append); spin(300)
    a, b = [list(map(int, s.split('x'))) for s in size]; check('it follows the rotation', (a[0] > a[1]) != (b[0] > b[1]), size); adb('shell', 'settings', 'put', 'system', 'user_rotation', '0'); spin(1500)
    adb('shell', 'am', 'start', '-n', 'org.openlp.presenter/.MainActivity'); spin(3000)
    if out: open(f'{out}/android_app.png', 'wb').write(adb('exec-out', 'screencap', '-p'))
    check('stop in the app', tap('Stop') == 'Stop'); check('it ends in OpenLP too', wait(lambda: form.live_item is None and form.sharer is None), form.status_label.text())
    # The microphone, with its permission
    t = http('POST', P + 'share', headers=H).json(); adb('shell', 'pm', 'revoke', 'org.openlp.presenter', 'android.permission.RECORD_AUDIO'); levels.clear()
    adb('shell', f"am start -a android.intent.action.VIEW -d 'openlp://share?host={address}&page={address}:4390&port={t['port']}&ticket={t['ticket']}&fingerprint={t['fingerprint']}' org.openlp.presenter"); check('the last choice is remembered', wait(lambda: re.search('text="With the sound of this device"[^>]*checked="true"', tree()) is not None, 12))
    tap('With the microphone'); tap('Share'); allow(); check('live with the microphone', wait(lambda: form.live_item is not None, 25), form.status_label.text()); check('its sound arrives', wait(lambda: levels and levels[-1] >= 0, 10), levels[-3:]); print('level', levels[-1:]); form.disconnect_button.click(); spin(2500)
    print('--- only the sound, with the button of the page')
    awake = lambda: adb('shell', 'dumpsys', 'power').decode().split('Wake Locks: size')[1].split('Suspend Blockers')[0]  # Without the history
    wifi = lambda: adb('shell', 'dumpsys', 'wifi').decode()
    check('the app may go on without the battery optimization', 'org.openlp.presenter' in adb('shell', 'dumpsys', 'deviceidle', 'whitelist').decode())
    check('nothing keeps the device awake', wait(lambda: 'openlp:share' not in awake(), 15)); levels.clear()
    adb('shell', 'am', 'start', '-n', 'org.openlp.presenter/.MainActivity'); check('the button is in the page', tap('[^"]*Send only the sound') is not None); check('it asks only for the sound', wait(lambda: 'With the microphone' in tree(), 8) and 'Slides and texts' not in tree() and 'Without sound' not in tree())
    if out: open(f'{out}/android_sound.png', 'wb').write(adb('exec-out', 'screencap', '-p'))
    tap('With the microphone'); tap('Share'); check('only the sound arrives', wait(lambda: form.is_only_sound and levels and levels[-1] >= 0, 25), form.status_label.text())
    check('the device stays awake', 'openlp:share' in awake()); check('the network too', 'openlp:share' in wifi())
    adb('shell', 'input', 'keyevent', 'KEYCODE_SLEEP'); adb('shell', 'dumpsys', 'battery', 'unplug'); spin(3000); print(adb('shell', 'dumpsys', 'deviceidle', 'force-idle').decode().strip()); levels.clear(); spin(12000)
    check('the sound goes on with the screen off, while the device saves the battery', len(levels) >= 10 and min(levels) > .001 and form.is_only_sound, levels); print('levels', [round(x, 3) for x in levels])  # One every second
    adb('shell', 'dumpsys', 'deviceidle', 'unforce'); adb('shell', 'dumpsys', 'battery', 'reset'); adb('shell', 'input', 'keyevent', 'KEYCODE_WAKEUP'); adb('shell', 'wm', 'dismiss-keyguard'); form.disconnect_button.click(); spin(3000); check('then it may sleep again', wait(lambda: 'openlp:share' not in awake(), 15))
    # Without a valid ticket nothing is sent
    adb('shell', f"am start -a android.intent.action.VIEW -d 'openlp://share?{query}' org.openlp.presenter"); tap('Slides and texts'); tap('Without sound'); tap('Share'); allow(); spin(3000)
    check('a used ticket is refused', form.live_item is None and 'expired' in tree())
    adb('shell', 'am', 'force-stop', 'org.openlp.presenter'); form.stop()
    print('--- the two tabs')
    front = lambda: 'org.openlp.presenter' in adb('shell', 'dumpsys activity activities | grep -m1 topResumedActivity').decode()
    shows = lambda text, seconds=20: wait(lambda: text in tree(), seconds)
    adb('shell', 'am', 'start', '-n', 'org.openlp.presenter/.MainActivity'); check('it opens the last computer', shows('Share the screen'))
    check('to the remote', tap('Remote') == 'Remote' and shows('Service')); spin(1500)
    if out: open(f'{out}/android_remote.png', 'wb').write(adb('exec-out', 'screencap', '-p'))
    check('and back', tap('Present') == 'Present' and shows('Share the screen'))
    check('the switch is in the page, and nothing is below it', 'tab_computer' not in tree() and '⋮' not in tree())
    tap('Remote'); check('to the remote again', shows('Service'))
    adb('shell', 'input', 'keyevent', 'KEYCODE_BACK'); spin(1500); check('Back leaves the app as it is', not front())
    adb('shell', 'am', 'start', '-n', 'org.openlp.presenter/.MainActivity'); check('   and it is still at the remote', shows('Service', 8))
    tap('More'); spin(800); adb('shell', 'input', 'swipe', '300', '1500', '300', '250'); spin(1200); adb('shell', 'input', 'swipe', '300', '1500', '300', '250'); spin(1200)
    if out: open(f'{out}/android_more.png', 'wb').write(adb('exec-out', 'screencap', '-p'))
    tap('Choose another computer'); check('another computer can be chosen', shows('Connect', 8)); adb('shell', 'input', 'keyevent', 'KEYCODE_BACK'); check('   and Back returns to the page', shows('Service', 8))
    print('--- the button in the quick settings'); tile = 'org.openlp.presenter/org.openlp.presenter.ShareTile'
    def press_tile():
        # A tile only works while the user sees it
        adb('shell', 'cmd', 'statusbar', 'expand-settings'); spin(1500); adb('shell', 'cmd', 'statusbar', 'click-tile', tile); spin(500); adb('shell', 'cmd', 'statusbar', 'collapse')
    adb('shell', 'cmd', 'statusbar', 'add-tile', tile); adb('shell', 'am', 'start', '-a', 'android.settings.SETTINGS'); spin(2000)
    press_tile(); check('it asks before it sends', shows('Without sound')); tap('Slides and texts'); tap('Without sound'); tap('Share'); allow()
    check('the screen is live', wait(lambda: r.get('screen_share_form').live_item is not None, 25)); check('the other app is in front again', wait(lambda: not front(), 8))
    press_tile(); check('a second click ends it', wait(lambda: r.get('screen_share_form').live_item is None, 15))
    print('--- a file from another app'); before = len(http('GET', P, headers=H).json()['presentations'])
    i = QtGui.QImage(640, 360, QtGui.QImage.Format.Format_RGB32); i.fill(QtGui.QColor('teal')); i.save(str(root / 'shared.png'))
    adb('push', os.path.join(root, 'shared.png'), '/sdcard/Download/shared.png'); adb('shell', 'content call --uri content://media/external/file --method scan_file --arg /sdcard/Download/shared.png'); spin(2500)
    rows = adb('shell', "content query --uri content://media/external/images/media --projection _id:_display_name").decode(); number = re.findall(r'_id=(\d+), _display_name=shared', rows)
    check('the picture is on the device', bool(number), rows[-200:])
    # Only the address in the data gets the permission here. Real apps give it with the extra too.
    adb('shell', f'am start -a android.intent.action.SEND -t image/png -d content://media/external/images/media/{number[-1] if number else 0} --eu android.intent.extra.STREAM content://media/external/images/media/{number[-1] if number else 0} --grant-read-uri-permission org.openlp.presenter')
    check('the file arrives', wait(lambda: len(http('GET', P, headers=H).json()['presentations']) == before + 1, 25)); check('the page has it', shows('shared'))
    if out: open(f'{out}/android_file.png', 'wb').write(adb('exec-out', 'screencap', '-p'))
    adb('shell', 'am', 'force-stop', 'org.openlp.presenter')
boot.run(sys.argv[1], scenario, {'api/password': 'prova-e2e', 'api/port': 4390, 'api/websocket port': 4391, 'core/screen share port': 4397, 'core/display on monitor': True}, web=True, timeout=300)
