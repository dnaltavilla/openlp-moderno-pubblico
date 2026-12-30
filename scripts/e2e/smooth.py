# flake8: noqa
"""smooth.py <repo> <video.mkv> <its length in seconds> [folder for pictures]: a video from a device in real time. Counts how often the picture changes on this computer, in the window and in the live panel (needs a desktop)"""
import os, socket, ssl, sys, threading, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import boot, requests, urllib3; urllib3.disable_warnings()
from pathlib import Path
DATA, LENGTH, OUT = Path(sys.argv[2]).read_bytes(), float(sys.argv[3]), sys.argv[4] if len(sys.argv) > 4 else None
def scenario(check, spin, root):
    from PySide6 import QtCore, QtGui, QtWidgets
    from openlp.core.common.registry import Registry
    r = Registry(); mw = r.get('main_window'); live = r.get('live_controller'); U = 'http://127.0.0.1:4390'
    r.get('settings').setValue('core/live preview', True)
    mw.showNormal(); mw.setGeometry(20, 40, 1180, 760); mw.tools_screen_share_item.trigger(); form = r.get('screen_share_form'); form.show_kind('screen'); form.move(1230, 40); spin(500); mw.lower(); form.lower()
    done = []
    def send():
        try:
            H = {'Authorization': requests.post(U + '/api/v2/core/login', json={'username': 'openlp', 'password': 'prova-e2e'}).json()['token']}
            share = requests.post(U + '/api/v2/presenter/share', headers=H).json(); context = ssl.create_default_context(); context.check_hostname = False; context.verify_mode = ssl.CERT_NONE
            post = lambda action, **k: requests.post(f"https://127.0.0.1:{share['port']}/{action}", json=k, verify=False, timeout=10).json()
            token = post('request', ticket=share['ticket'], name='Prova', kind='video')['token']; c = context.wrap_socket(socket.create_connection(('127.0.0.1', share['port'])))
            c.sendall(f'POST /stream HTTP/1.1\r\nHost: x\r\nX-OpenLP-Token: {token}\r\nConnection: close\r\n\r\n'.encode()); c.recv(200); steps = int(LENGTH * 50); begin = time.time()
            for i in range(steps):
                c.sendall(DATA[i * len(DATA) // steps:(i + 1) * len(DATA) // steps]); time.sleep(max(0, begin + (i + 1) * LENGTH / steps - time.time()))
                if i % 50 == 49: post('status', token=token, numbers={'pictures': i, 'lost': 0, 'bitrate': 1})
            time.sleep(1.5); post('stop', token=token); c.close()
        except Exception as error: print('sending', repr(error))
        done.append(1)
    threading.Thread(target=send, daemon=True).start(); end = time.time() + 15
    while form.live_item is None and time.time() < end: spin(50)
    check('the video is live', form.live_item is not None, form.status_label.text()); spin(1500); frames = []
    form.streamer.player.videoSink().videoFrameChanged.connect(lambda frame: frames.append(frame.startTime()))
    # What Windows shows of these windows only, never what else is on the screen. They stay behind the ones of the user.
    import ctypes, win32gui, win32ui
    places = {'window': form.preview_video, 'panel': live.preview_video}; check('both are there', all(w and w.isVisible() for w in places.values()), places)
    # Another process looks, so that this one is not busy with it
    import subprocess
    def where(widget):
        top = widget.window(); ratio = top.devicePixelRatio(); p = widget.mapTo(top, QtCore.QPoint(0, 0)); h = int(top.winId()); x0, y0, _, _ = win32gui.GetWindowRect(h); cx, cy = win32gui.ClientToScreen(h, (0, 0))
        return [str(int(v)) for v in (h, cx - x0 + p.x() * ratio, cy - y0 + p.y() * ratio, widget.width() * ratio, widget.height() * ratio)]
    LOOKER = '''
import ctypes, sys, time, win32gui, win32ui
ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
h, x, y, w, t = map(int, sys.argv[1:6]); x0, y0, x1, y1 = win32gui.GetWindowRect(h); W, H = x1 - x0, y1 - y0
dc = win32gui.GetWindowDC(h); source = win32ui.CreateDCFromHandle(dc); memory = source.CreateCompatibleDC(); bitmap = win32ui.CreateBitmap(); bitmap.CreateCompatibleBitmap(source, W, H); memory.SelectObject(bitmap); last = None; changes = []; looks = 0; begin = time.time()
while time.time() - begin < 4:
    ctypes.windll.user32.PrintWindow(h, memory.GetSafeHdc(), 2); bits = bitmap.GetBitmapBits(True); looks += 1
    now = hash(b''.join(bits[(row * W + x) * 4:(row * W + x + w) * 4] for row in range(y + 5, y + t - 5, 6)))
    if last is not None and now != last: changes.append(time.time())
    last = now
gaps = sorted(round((b - a) * 1000) for a, b in zip(changes, changes[1:])); print(looks / 4, len(changes) / 4, gaps[-4:])
'''
    lookers = {name: subprocess.Popen([sys.executable, '-c', LOOKER, *where(w)], stdout=subprocess.PIPE, text=True) for name, w in places.items()}
    while any(p.poll() is None for p in lookers.values()): spin(20)
    for name, p in lookers.items():
        looks, changes, gaps = p.stdout.read().split(' ', 2); print(name, 'looks', looks, 'changes a second', changes, 'longest pauses', gaps.strip()); check(f'{name}: more than 25 pictures a second', float(changes) > 25, changes)
    def grab(widget):
        """The part of its window where the widget is"""
        top = widget.window(); h = int(top.winId()); x0, y0, x1, y1 = win32gui.GetWindowRect(h); dc = win32gui.GetWindowDC(h); source = win32ui.CreateDCFromHandle(dc); memory = source.CreateCompatibleDC(); bitmap = win32ui.CreateBitmap(); bitmap.CreateCompatibleBitmap(source, x1 - x0, y1 - y0); memory.SelectObject(bitmap)
        ctypes.windll.user32.PrintWindow(h, memory.GetSafeHdc(), 2); image = QtGui.QImage(bitmap.GetBitmapBits(True), x1 - x0, y1 - y0, QtGui.QImage.Format.Format_RGB32).copy()
        win32gui.DeleteObject(bitmap.GetHandle()); memory.DeleteDC(); source.DeleteDC(); win32gui.ReleaseDC(h, dc)
        ratio = top.devicePixelRatio(); cx, cy = win32gui.ClientToScreen(h, (0, 0)); p = widget.mapTo(top, QtCore.QPoint(0, 0)); return image.copy(int(cx - x0 + p.x() * ratio), int(cy - y0 + p.y() * ratio), int(widget.width() * ratio), int(widget.height() * ratio))
    print('decoded', len(frames))
    for name, w in places.items(): OUT and grab(w).save(f'{OUT}/smooth_{name}.png')
    end = time.time() + LENGTH + 10
    while not done and time.time() < end: spin(100)
    spin(1500); check('it ends', form.live_item is None and live.preview_video is None, form.status_label.text()); form.stop(); form.close()
boot.run(sys.argv[1], scenario, {'api/port': 4390, 'api/websocket port': 4391, 'api/ip address': '127.0.0.1', 'api/password': 'prova-e2e', 'core/display on monitor': False}, timeout=90, web=True, qpa='windows')
