# flake8: noqa
"""run it with meter.py: energy.py <repo> <folder with vosk/, tts/, packs/> <video.mp4> [phases]: how much of the computer OpenLP uses, from rest to everything together. A real window and the real graphics. One hundred per cent is the whole computer."""
import sys, os, time, subprocess, json, wave
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); import boot
data, clip = sys.argv[2:4]; only = sys.argv[4].split(';') if len(sys.argv) > 4 and sys.argv[4] else None; PORT = 4436; LENGTH = float(os.environ.get('LENGTH', 6))
os.environ.setdefault('QTWEBENGINE_CHROMIUM_FLAGS', '')
VIEWER = "import sys,asyncio,websockets\nasync def one(p):\n    async with websockets.connect(f'ws://127.0.0.1:%d{p}', max_size=None) as w:\n        async for _ in w:\n            if p == '/main': await w.send('ok')\nasync def go(): await asyncio.gather(*[one(p) for p in sys.argv[1:]])\nasyncio.run(go())" % (PORT + 1)
def scenario(check, spin, root):
    from pathlib import Path
    from PySide6 import QtCore
    from openlp.core.common.registry import Registry
    from openlp.core.lib import ItemCapabilities, speech, translation as tr
    from openlp.core.lib.serviceitem import ServiceItem
    from openlp.core.ui import HideMode
    r = Registry(); live = r.get('live_controller'); bibles = r.get('bibles'); mw = r.get('main_window')
    speech.get_models_path = lambda: Path(data) / 'vosk'; tr.get_packages_path = lambda: Path(data) / 'packs'
    beat = QtCore.QTimer(timerType=QtCore.Qt.TimerType.PreciseTimer); worst = [0, 0]
    def on_beat(): now = time.perf_counter(); worst[0] = max(worst[0], now - worst[1]); worst[1] = now
    beat.timeout.connect(on_beat)
    def step(name): print('step', name, round(time.perf_counter() - born), flush=True)
    born = time.perf_counter()
    def measure(name):
        step(name)
        if only and name not in only: return
        spin(2000); print(f'@{name} {LENGTH}', flush=True); worst[:] = [0, time.perf_counter()]; beat.start(100); spin(int(LENGTH * 1000) + 400); beat.stop(); print(f'  {name}: longest wait {max(0, worst[0] - .1) * 1000:.0f} ms', flush=True)
    def viewers(*paths): p = subprocess.Popen([sys.executable, '-c', VIEWER, *paths]); print(f'!{p.pid}', flush=True); return p
    def text(name='Canto'): x = ServiceItem(); x.name = 'songs'; x.title = name; x.add_icon(); x.add_capability(ItemCapabilities.CanPreview); [x.add_from_text(f'{w} strofa del canto\ncon la seconda riga\ne con la terza') for w in ('Prima', 'Seconda', 'Terza')]; return x
    def video(): v = ServiceItem(); v.name = 'media'; v.title = 'Video'; v.add_icon(); v.processor = 'qt6'; v.add_capability(ItemCapabilities.RequiresMedia); v.add_capability(ItemCapabilities.CanAutoStartForLive); v.add_capability(ItemCapabilities.CanLoopForLive) if hasattr(ItemCapabilities, 'CanLoopForLive') else None; v.add_from_command(os.path.dirname(clip), os.path.basename(clip), ''); return v
    def outputs(*kinds): mw.settings.setValue('core/ndi outputs', json.dumps([{'enabled': True, 'name': f'Prova {i}', 'kind': k, 'style': {}} for i, k in enumerate(kinds)])); r.execute('config_stream_changed'); spin(800)
    def play(): live.add_service_item(video()); spin(1500); live.media_player.media_player.playbackState() == live.media_player.media_player.PlaybackState.PlayingState or r.get('media_controller').media_play(live)
    turn = QtCore.QTimer(interval=2000); turn.timeout.connect(lambda: live.on_slide_selected_index([(live.selected_row + 1) % 3]))
    spin(5000)
    if 'LATE' not in os.environ:
        measure('rest'); mw.showMinimized(); measure('rest, minimised'); mw.showNormal()
        live.add_service_item(text()); measure('song'); turn.start(); measure('song, a slide every 2 s'); turn.stop()
        p = viewers('/', '/'); measure('song, two remotes'); p.kill()
        p = viewers('/main'); measure('song, main view'); p.kill()
        outputs('text'); measure('song, NDI text'); outputs('text', 'text'); measure('song, two NDI texts'); outputs('theme'); measure('song, NDI slides'); outputs()
        play(); measure('video'); play(); p = viewers('/main'); measure('video, main view'); p.kill(); live.add_service_item(text())
    else:
        live.add_service_item(text())
        from openlp.plugins.bibles.lib.db import BibleDB
        m = bibles.plugin.manager; b = BibleDB(bibles.plugin, path=m.path, name='Prova', file=Path('Prova.sqlite')); [b.save_meta(k, v) for k, v in (('name', 'Prova'), ('language_id', 73), ('copyright', ''), ('permissions', ''))]
        for n, ref, chapters in (('Giovanni', 43, 3), ('Romani', 45, 8), ('Salmi', 19, 23), ('1 Corinzi', 46, 13)):
            book = b.create_book(n, ref, 2); [b.create_verse(book.id, c, v, f'{n} testo {c} {v}') for c in range(1, chapters + 1) for v in range(1, 40)]
        b.session.commit(); m.reload_bibles(); bibles.reload_bibles()
        speech.Microphone.start = lambda self: setattr(self, 'input', type('Input', (), {'close': lambda s: None})()); form = bibles.on_listen_click(); form.language_combo_box.setCurrentIndex(0); form.start_button.click(); [spin(200) for _ in range(100) if form.status_label.text().startswith(('Getting', 'Prep'))]
        sound = b''.join(wave.open(os.path.join(data, 'tts', f'it{i}.wav')).readframes(10 ** 8) + bytes(16000) for i in range(1, 8)); place = [0]; talk = QtCore.QTimer(interval=100, timerType=QtCore.Qt.TimerType.PreciseTimer)
        def say(): form.on_sound(sound[place[0]:place[0] + 3200]); place[0] = (place[0] + 3200) % (len(sound) - 3200)
        print('listening', form.status_label.text()); talk.timeout.connect(lambda: form.on_sound(bytes(3200))); talk.start(); measure('song, listening to silence'); talk.timeout.disconnect(); talk.timeout.connect(say); measure('song, listening to speech'); talk.stop(); form.close(); spin(1500); measure('song, listening ended'); form = bibles.on_listen_click(); form.start_button.click()
        mw.settings.setValue('translation/source', 'it'); mw.settings.setValue('translation/languages', ['en', 'es']); mw.settings.setValue('guests/port', PORT + 3); from openlp.core.ui.guestform import show_guest_form; guest = show_guest_form(); guest.enabled_check_box.click(); spin(1500); guest.close(); turn.start(); print('@song, being translated 3', flush=True); spin(12000); measure('song, guests, slides change')
        p = viewers('/', '/', '/main'); outputs('text', 'theme'); talk.start(); measure('all with a song'); turn.stop(); play(); measure('all with a video'); talk.stop(); p.kill(); step('killed'); spin(300); outputs(); step('outputs'); live.add_service_item(text()); measure('song at the end')
    r.get('plugin_manager').finalise_plugins()
boot.run(sys.argv[1], scenario, {'api/port': PORT, 'api/websocket port': PORT + 1, 'core/display on monitor': False, 'core/language': 'it', 'core/auto unblank': True, 'custom/status': 1, 'presentations/status': 1}, web=True, timeout=float(os.environ.get('MOST', 140)), qpa='windows')
