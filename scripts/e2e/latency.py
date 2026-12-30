# flake8: noqa
"""latency.py <repo> <file.pptx>: how long after the audience the presenter sees the same picture, and how long a command takes"""
import sys, json, time, subprocess, threading; ARGS = list(sys.argv); sys.path.insert(0, __file__.replace('\\','/').rsplit('/',1)[0])
if sys.argv[1] == 'probe':
    # Another process, so that it does not take the time of OpenLP
    sys.path.insert(0, sys.argv[2]); import asyncio, websockets
    from PySide6 import QtGui, QtCore
    from openlp.core.lib.windowpicture import get_window_image
    window, port, end = int(sys.argv[3]), sys.argv[4], time.time() + float(sys.argv[5]); out = []
    look = lambda i: [i.scaled(16, 9, QtCore.Qt.AspectRatioMode.IgnoreAspectRatio, QtCore.Qt.TransformationMode.SmoothTransformation).pixelColor(x, y).lightness() for y in range(9) for x in range(16)]
    def watch():
        while time.time() < end:
            t = time.time(); i = get_window_image(window)
            if i: out.append(('w', t, look(i.scaled(320, 180))))
            time.sleep(.004)
    threading.Thread(target=watch, daemon=True).start()
    async def main():
        async with websockets.connect(f'ws://127.0.0.1:{port}/main', max_size=None) as s:
            while time.time() < end:
                try: data = await asyncio.wait_for(s.recv(), .3)
                except asyncio.TimeoutError: continue
                t = time.time(); i = QtGui.QImage.fromData(data); out.append(('p', t, look(i.scaled(320, 180)))); await s.send('1')
    asyncio.run(main()); print(json.dumps(out)); sys.exit()
import boot, requests
def scenario(check, spin, root):
    from openlp.core.common.registry import Registry
    r = Registry(); live = r.get('live_controller'); U = 'http://127.0.0.1:4390/api/v2/'
    def ask(method, path, **k):
        res = []; t = threading.Thread(target=lambda: (lambda b: res.append((requests.request(method, U + path, timeout=60, **k), time.time() - b, b)))(time.time())); t.start()
        while t.is_alive(): spin(2)
        return res[0]
    token = ask('POST', 'core/login', json={'username': 'openlp', 'password': 'prova-e2e'})[0].json()['token']; H = {'Authorization': token}
    r.get('main_window').tools_screen_share_item.trigger(); form = r.get('screen_share_form'); form.show_kind('file'); spin(200); form.office_button.isVisible() and form.office_button.click(); spin(300)
    a, t, _ = ask('POST', 'presenter/', headers=H, files={'files': ('Prova.pptx', open(ARGS[2], 'rb'))}); print('INFO upload', round(t, 2)); a = a.json()
    x, t, _ = ask('POST', f'presenter/{a["id"]}/live', headers=H); check('live', x.status_code == 204, (x.status_code, x.text[:200])); print('INFO live', round(t, 2)); spin(2500)
    window = r.execute('presentations_window')[0]; p = subprocess.Popen([sys.executable, __file__, 'probe', ARGS[1], str(window), '4391', '24'], stdout=subprocess.PIPE, text=True); spin(3000)
    presses = []
    for n in range(10): x, t, b = ask('POST', 'presenter/step', headers=H, json={'forward': n < 6}); presses.append((b, t)); spin(1700)
    text = []; w = threading.Thread(target=lambda: text.append(p.communicate()[0])); w.start()
    while w.is_alive(): spin(20)
    out = json.loads(text[0]); far = lambda a, b: sum(abs(x - y) for x, y in zip(a, b)) / len(a); waits = []
    for i, (b, t) in enumerate(presses):
        e = presses[i + 1][0] if i + 1 < len(presses) else b + 1.7; row = [round(t * 1000)]
        for kind in 'wp':
            before = [o for o in out if o[0] == kind and o[1] < b]; now = [o for o in out if o[0] == kind and b <= o[1] < e]
            old = before[-1][2] if before else None; first = next((o[1] for o in now if old and far(o[2], old) > .15), None); final = now[-1][2] if now else None; last = next((o[1] for o in now if far(o[2], final) < .3), None)
            row += [first and round((first - b) * 1000), last and round((last - b) * 1000)]
        waits.append(row); print('INFO command', row[0], '| audience first/last', row[1], row[2], '| presenter', row[3], row[4])
    times = [r[4] - r[2] for r in waits if r[1] and r[3]]; print('INFO behind by', times); check('the presenter sees it at once', times and sorted(times)[len(times) // 2] < 120, times)
    print('INFO window pictures per second', round(sum(o[0] == 'w' for o in out) / 24, 1)); form.close(); r.get('plugin_manager').finalise_plugins()
boot.run(sys.argv[1], scenario, {'api/password': 'prova-e2e', 'api/port': 4390, 'api/websocket port': 4391, 'core/display on monitor': True}, web=True, timeout=95)
