# flake8: noqa
"""unplug.py <repo> <folder with vosk/> <part of the name of a real audio input> [built OpenLP.exe which has to read it]: the input stops to answer while OpenLP listens, as when it is pulled out"""
import sys, os, time, threading; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import boot; ARGS = list(sys.argv); DATA, NAME = ARGS[2:4]
def scenario(check, spin, root):
    import psutil; from pathlib import Path; from PySide6 import QtCore, QtMultimedia
    from openlp.core.common.registry import Registry; from openlp.core.lib import speech
    if len(ARGS) > 4: from openlp.core.lib import audioinput; audioinput.get_command = lambda: [ARGS[4]]
    speech.get_models_path = lambda: Path(DATA) / 'vosk'
    form = Registry().get('songs').on_listen_click(); type(form).can_sing = False; form.finder.prepare = lambda: True; form.finder.find = lambda *a: []; form.language_combo_box.setCurrentIndex(0)
    form.device_combo_box.setCurrentIndex(next(i for i in range(form.device_combo_box.count()) if NAME in form.device_combo_box.itemText(i))); form.update_state()
    beat = [time.monotonic(), 0]; t = QtCore.QTimer(); t.timeout.connect(lambda: beat.__setitem__(0, time.monotonic())); t.start(5)
    def watch():
        while True: beat[1] = max(beat[1], time.monotonic() - beat[0]); time.sleep(.005)
    threading.Thread(target=watch, daemon=True).start(); heard = []
    def wait(f, ms=15000):
        d = QtCore.QDeadlineTimer(ms)
        while not f() and not d.hasExpired(): spin(30)
        return f()
    def is_reader(process):
        try: return '--audio-input' in ' '.join(process.cmdline())
        except psutil.NoSuchProcess: return False
    kids = lambda: [p for p in psutil.Process().children(recursive=True) if is_reader(p)]
    def start(): heard.clear(); form.start_button.click(); form.microphone.sound.connect(heard.append); return wait(lambda: sum(map(len, heard)) > 20000)
    for way in ('silent', 'ended', 'many changes'):
        check(f'{way}: it listens', start(), form.status_label.text()); beat[1] = 0; begin = time.monotonic()
        if way == 'silent': [p.suspend() for p in kids()]
        if way == 'ended': [p.kill() for p in kids()]
        if way == 'many changes':
            for _ in range(200): form.media_devices.audioInputsChanged.emit()
            spin(5000); check('many changes: it goes on listening', form.is_running and form.microphone.input); form.stop_button.click()
        else: check(f'{way}: it is told', wait(lambda: 'not available' in form.status_label.text(), 6000), form.status_label.text())
        print('  after', round(time.monotonic() - begin, 1), 's; OpenLP did not answer for at most', round(beat[1] * 1000), 'ms'); check(f'{way}: OpenLP always answers', beat[1] < 1, beat[1])
        check(f'{way}: nothing is left', wait(lambda: not kids(), 4000) and not form.is_running, kids())
    check('it starts again', start(), form.status_label.text()); form.close(); check('closing ends it', wait(lambda: not kids(), 3000), kids())
boot.run(sys.argv[1], scenario, timeout=100, qpa=os.environ.get('E2E_QPA', 'offscreen'))
