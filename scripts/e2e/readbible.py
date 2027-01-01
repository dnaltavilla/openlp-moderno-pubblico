# flake8: noqa
"""readbible.py <repo> <folder with vosk/, bib/ with real Bibles, tts3/ with voices and expected.json>: verses are read without their reference"""
import sys, os, json, shutil, time, wave; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import boot; DATA = sys.argv[2]; VOICE = sys.argv[3] if len(sys.argv) > 3 else ''
def scenario(check, spin, root):
    from pathlib import Path; from PySide6 import QtCore; from openlp.core.common.registry import Registry; from openlp.core.lib import speech
    data = Path(DATA); r = Registry(); bibles = r.get('bibles'); m = bibles.plugin.manager; speech.get_models_path = lambda: data / 'vosk'
    for f in (data / 'bib').glob('*.sqlite'):
        # What is read from this one has to be found in the others
        if 'ND91' not in f.name: shutil.copy(f, m.path)
    m.reload_bibles(); bibles.reload_bibles(); print('  Bibles', list(m.get_bibles()), 'shown:', bibles.bible.name)
    def wait(f, ms=15000):
        t = QtCore.QDeadlineTimer(ms)
        while not f() and not t.hasExpired(): spin(30)
        return f()
    speech.Microphone.start = lambda self: setattr(self, 'input', type('Input', (), {'close': lambda s: None})())
    rate = wave.open(str(next((data / 'tts3').glob('*.wav')))).getframerate(); speech.Microphone.sample_rate = property(lambda self: rate)
    form = bibles.on_listen_click(); form.language_combo_box.setCurrentIndex(0); t = time.monotonic(); form.start_button.click(); print('  start', round(time.monotonic() - t, 2), 's'); wait(lambda: 'Listening' in form.status_label.text()); wait(lambda: form.finder.text_index.is_ready); print('  ready', round(time.monotonic() - t, 2), 's')
    expected = json.load(open(data / 'tts3' / 'expected.json')); right = wrong = false = 0; longest = [0]; find = form.finder.find
    def timed(*a): t = time.monotonic(); x = find(*a); longest[0] = max(longest[0], time.monotonic() - t); return x
    form.finder.find = timed; files = [f for f in sorted((data / 'tts3').glob('*.wav')) if VOICE in f.name]
    said = []
    form.worker.recognised.connect(lambda *a: said.append(a[0]))
    for f in files:
        w = wave.open(str(f)); form.candidates.clear(); form.candidate_list.clear(); form.finder.chapter = None; form.previous_text = ''; said.clear()
        size = w.getframerate() // 10
        while d := w.readframes(size):
            form.on_sound(d)
            if form.worker.sounds.qsize() > 60: wait(lambda: form.worker.sounds.empty())
        for _ in range(12): form.on_sound(bytes(2 * size))
        wait(lambda: form.worker.sounds.empty()); spin(500); e = expected[int(f.name[:2])]; sure = [c for c in form.candidates if c.confidence >= .6]
        if e is None: false += bool(sure); ok = not sure
        else: ok = bool(sure) and sure[0].key[:2] == tuple(e[:2]) and sure[0].key[2] and e[2] <= sure[0].key[2][0] <= e[3]; right += ok; wrong += bool(sure) and not ok
        print('  ok ' if ok else '  NO ', f.name, e, [(c.text, c.confidence) for c in form.candidates[:3]], '' if ok else said, flush=True)
    total = sum(1 for f in files if expected[int(f.name[:2])]); print(f'  right {right} of {total}, wrong {wrong}, found while talking {false}, longest search {longest[0] * 1000:.0f} ms')
    check('most verses are found', right >= total * .8, right); check('nothing wrong is certain', not wrong and not false, (wrong, false)); check('a search is short', longest[0] < .4, longest); form.stop()
boot.run(sys.argv[1], scenario, timeout=105, qpa=os.environ.get('E2E_QPA', 'offscreen'))
