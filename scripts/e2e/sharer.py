# flake8: noqa
"""sharer.py <url> <code> <seconds> [sound]: opens the real page in another process, with a moving picture instead of the screen"""
import os, sys, json; os.environ['QT_QPA_PLATFORM'] = 'offscreen'; os.environ['QTWEBENGINE_CHROMIUM_FLAGS'] = '--disable-gpu --autoplay-policy=no-user-gesture-required'
from PySide6 import QtWidgets, QtCore, QtWebEngineCore
from PySide6.QtWebEngineWidgets import QWebEngineView
a = QtWidgets.QApplication([]); v = QWebEngineView(); v.resize(800, 700); v.show(); js = lambda s, f=lambda r: None: v.page().runJavaScript(s, f)
v.page().certificateError.connect(lambda e: e.acceptCertificate())
FAKE = '''navigator.mediaDevices.getDisplayMedia = async o => { window.asked = o; const c = document.createElement('canvas'); c.width = 1280; c.height = 720; const x = c.getContext('2d'); let n = 0;
setInterval(() => { x.fillStyle = '#c00000'; x.fillRect(0, 0, 1280, 720); x.fillStyle = '#00c000'; x.fillRect(n++ * 8 % 1200, 0, 80, 720); }, 33); const s = c.captureStream(30); if (WITH_SOUND) { const a = new AudioContext(), o = a.createOscillator(), g = a.createGain(), d = a.createMediaStreamDestination(); g.gain.value = SOUND_GAIN; o.connect(g); g.connect(d); o.start(); s.addTrack(d.stream.getAudioTracks()[0]); } return s; };0'''.replace('SOUND_GAIN', os.environ.get('SOUND_GAIN', '1')).replace('WITH_SOUND', 'true' if 'sound' in sys.argv else 'false')
def loaded(ok): js(FAKE); sys.argv[2] and js(f'document.getElementById("name").value="Anna";document.getElementById("code").value="{sys.argv[2]}";document.querySelector("#join button").click();0')
v.loadFinished.connect(loaded); v.load(QtCore.QUrl(sys.argv[1])); last = [None]
def tick():
    js('if(state==="accepted"&&!stream&&!window.done){window.done=1;document.getElementById("choose").click()};document.getElementById("status").textContent', lambda s: s != last[0] and (last.__setitem__(0, s), print('PAGE', s, flush=True)))
for at in (sys.argv[5].split(',') if len(sys.argv) > 5 else []): QtCore.QTimer.singleShot(int(float(at) * 1000), lambda: js('document.getElementById("pause").click();0'))
t = QtCore.QTimer(); t.timeout.connect(tick); t.start(200)
def end(): v.grab().save(os.path.join(os.environ.get('TEMP', '.'), 'sharer.png')); js('document.getElementById("stop").click();0'); QtCore.QTimer.singleShot(1000, lambda: os._exit(0))
QtCore.QTimer.singleShot(int(float(sys.argv[3]) * 1000), end); a.exec()
