# flake8: noqa
"""androidvideo.py <repo> <adb> [folder for pictures]: the app in an emulator sends a video, only its sound and opens the copied link. A page of its browser shows a moving picture."""
import subprocess, sys, threading, requests, time, re, os, http.server
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import boot
ADB, out = sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else None
def scenario(check, spin, root):
    from PySide6 import QtCore, QtGui, QtWidgets
    from openlp.core.common.registry import Registry
    from openlp.core.api import pairing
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
        while t.is_alive(): spin(10)
        return result.get('r')
    adb = lambda *a: thread(lambda: subprocess.run([ADB, *a], capture_output=True, timeout=40).stdout)
    http_ = lambda method, path, **k: thread(lambda: requests.request(method, U + path, timeout=30, **k))
    def tree(): adb('shell', 'uiautomator', 'dump', '/sdcard/ui.xml'); return adb('exec-out', 'cat', '/sdcard/ui.xml').decode('utf-8', 'replace')
    def tap(*names):
        for _ in range(12):
            text = tree()
            for name in names:
                m = re.search(rf'<node[^>]*(?:text|content-desc)="{name}"[^>]*bounds="\[(\d+),(\d+)\]\[(\d+),(\d+)\]"', text, re.I)
                if m: a = list(map(int, m.groups())); adb('shell', 'input', 'tap', str((a[0] + a[2]) // 2), str((a[1] + a[3]) // 2)); return name
            spin(500)
        print('NOT FOUND', names, re.findall(r'text="([^"]+)"', text)[:20]); return None
    def allow():
        for _ in range(5):
            name = tap('Not now', 'While using the app', 'Allow', 'Start now', 'Start recording')
            if name in (None, 'Start now', 'Start recording'): return
            spin(700)
    def shot(name): out and open(f'{out}/{name}.png', 'wb').write(adb('exec-out', 'screencap', '-p'))
    H = {'Authorization': http_('POST', '/api/v2/core/login', json={'username': 'openlp', 'password': 'prova-e2e'}).json()['token']}
    adb('shell', 'am', 'force-stop', 'org.openlp.presenter'); adb('shell', 'pm', 'clear', 'org.openlp.presenter'); adb('shell', 'input', 'keyevent', 'KEYCODE_WAKEUP'); adb('shell', 'wm', 'dismiss-keyguard')
    r.get('main_window').tools_screen_share_item.trigger(); form = r.get('screen_share_form'); form.show_kind('screen'); spin(500)
    print('--- the link'); form.link_button.click(); link = QtWidgets.QApplication.clipboard().text(); check('the link has the code', re.fullmatch(re.escape(f'http://{address}:4390/presenter#pair=') + r'[\w-]{16,}', link), link); out and form.grab().save(f'{out}/link_window.png')
    code = link.split('=')[1]; adb('shell', f"am start -a android.intent.action.VIEW -d '{link}'"); spin(3000); front = adb('shell', 'dumpsys activity activities | grep -m1 topResumedActivity').decode(); print('opened with', front.split('u0 ')[-1][:60])
    if 'org.openlp' not in front: tap('Use without an account', 'No thanks', 'Accept &amp; continue') if 'chrome' in front and 'Share the screen' not in tree() else None
    check('the app opens from the link', wait(lambda: 'org.openlp.presenter' in adb('shell', 'dumpsys activity activities | grep -m1 topResumedActivity').decode(), 15)); check('   and nobody has to log in', wait(lambda: 'Share the screen' in tree(), 15)); check('   the code is used', not pairing.is_code_open(code)); shot('link_app')
    if out:
        # What the device sends, to give it to the built program with bundled.py
        from openlp.core.lib import videostream; feed = videostream.VideoStream.feed; record = open(f'{out}/phone.mkv', 'wb'); videostream.VideoStream.feed = lambda self, data: record.write(data) and feed(self, data)
    print('--- video'); check('share', tap('Share the screen')); check('the three kinds', wait(lambda: all(x in tree() for x in ('Video', 'Slides and texts', 'Only the sound')), 8)); shot('kinds')
    tap('Video'); tap('With the sound of this device'); tap('Share'); allow()
    check('the video is live', wait(lambda: form.live_item is not None and form.window is form.streamer, 60), form.status_label.text()); numbers = []; levels = []; form.streamer.numbers_changed.connect(numbers.append); form.streamer.level_changed.connect(levels.append)
    adb('shell', f"am start -a android.intent.action.VIEW -d 'http://{address}:{MOVING}/'"); adb('shell', 'am start -a android.intent.action.VIEW -t audio/x-wav -d file:///sdcard/Download/tone.wav') if False else None; spin(4000); numbers.clear(); times = []
    form.streamer.player.videoSink().videoFrameChanged.connect(lambda f: times.append((time.perf_counter(), f.startTime()))); spin(12000)
    stamps = [t for _, t in times]; gaps = sorted(round((b[0] - a[0]) * 1000) for a, b in zip(times, times[1:])); phone = form.server.get_numbers(form.sharer[0])
    print('shown', len(times), 'different', len(set(stamps)), 'longest gaps', gaps[-5:]); print(numbers[-3:]); print('phone', phone); print(form.network_label.text())
    check('pictures arrive', len(times) > 60, len(times)); check('always forward', all(b > a for a, b in zip(stamps, stamps[1:]))); check('nothing is lost', phone.get('lost') == 0, phone)
    check('full HD', numbers and numbers[-1]['width'] == 1920 and numbers[-1]['height'] == 1080, numbers[-1:]); image = form.window.get_picture().toImage(); colours = len({image.pixel(x, y) for x in range(5, image.width(), 23) for y in range(5, image.height(), 23)}); check('the picture is the one of the device', colours > 4, colours)
    out and (image.save(f'{out}/video_live.png'), form.grab().save(f'{out}/video_window.png')); check('a sound comes with it', levels and levels[-1] >= 0, levels[-3:])
    before = form.streamer.delay; form.buffer_combo_box.setCurrentIndex(form.buffer_combo_box.findData(2000)); spin(4000); check('a longer buffer waits', form.streamer.delay > 1.7, (before, form.streamer.delay)); print('delay', round(before, 2), round(form.streamer.delay, 2))
    print('--- the network stops for 0.8 seconds')  # The emulator needs one of the two seconds for its slow encoder
    count = len(times); lost = threading.Event(); stream = form.streamer.stream; real = stream.feed
    def slow(data): lost.is_set() or (time.sleep(.8), lost.set()); return real(data)
    stream.feed = slow; spin(6000); stamps = [t for _, t in times[count:]]; gaps = sorted(round((b[0] - a[0]) * 1000) for a, b in zip(times[count:], times[count + 1:])); print('longest gaps', gaps[-4:]); check('the audience does not see it', gaps[-1] < 400, gaps[-4:]); check('   nothing is lost', form.server.get_numbers(form.sharer[0]).get('lost') == 0)
    adb('shell', 'am', 'start', '-n', 'org.openlp.presenter/.MainActivity'); check('stop in the app', tap('Stop') == 'Stop'); check('it ends here too', wait(lambda: form.live_item is None and form.sharer is None, 10), form.status_label.text()); check('   and the player is gone', form.streamer.player is None)
    print('--- only the sound'); live_before = live.service_item; tap('Share the screen'); tap('Only the sound'); spin(500); check('without sound can not be chosen', 'Without sound' not in tree()); shot('only_sound'); tap('With the microphone'); tap('Share')
    allowed = tap('While using the app', 'Mute') ; check('it arrives', wait(lambda: form.is_only_sound and form.is_connected, 25), form.status_label.text()); spin(1500); check('it is heard, and nothing changes on the screen', form.window is form.receiver and form.window.is_heard and not form.window.is_shown and live.service_item is live_before and form.live_item is None)
    print(form.state_label.text(), '|', form.sound_help_label.text(), '|', form.network_label.text()); out and form.grab().save(f'{out}/sound_window.png'); form.show_button.click(); check('it can be switched off here', not form.window.is_heard and form.is_connected); form.show_button.click(); check('   and on', form.window.is_heard)
    form.disconnect_button.click(); check('the app ends too', wait(lambda: 'Your sound is live' not in tree(), 12)); check('nothing is left', not form.receiver.is_heard and form.sharer is None)
    tap('Share the screen'); tap('Only the sound'); tap('With the sound of this device'); tap('Share'); allow(); check('the sound of the device alone', wait(lambda: form.is_only_sound and form.is_connected, 25), form.status_label.text()); form.disconnect_button.click(); spin(1500)
    print(adb('logcat', '-d', '-s', 'OpenLP:*', 'AndroidRuntime:E').decode(errors='replace')[-1500:]); adb('shell', 'am', 'force-stop', 'org.openlp.presenter'); form.stop(); form.close()
class Moving(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_GET(self):
        page = b'<!DOCTYPE html><meta name=viewport content="width=device-width"><body style="margin:0;background:#235"><canvas id=c width=400 height=500></canvas><script>let n=0,x=c.getContext("2d");(function f(){n++;x.fillStyle=`hsl(${n%360} 60% 40%)`;x.fillRect(0,0,400,500);x.fillStyle="#fff";x.fillRect(n*7%360,200,40,80);x.font="60px sans-serif";x.fillText(n,40,120);requestAnimationFrame(f)})()</script>'
        self.send_response(200); self.send_header('Content-Type', 'text/html'); self.send_header('Content-Length', str(len(page))); self.end_headers(); self.wfile.write(page)
server = http.server.ThreadingHTTPServer(('0.0.0.0', 0), Moving); MOVING = server.server_address[1]; threading.Thread(target=server.serve_forever, daemon=True).start()
boot.run(sys.argv[1], scenario, {'api/password': 'prova-e2e', 'api/port': 4390, 'api/websocket port': 4391, 'core/screen share port': 4397, 'core/display on monitor': True}, web=True, timeout=280)
