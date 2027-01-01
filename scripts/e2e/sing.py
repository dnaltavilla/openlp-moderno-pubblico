# flake8: noqa
"""sing.py <repo> <folder with songs.json, meta.json and the sung verses> <folder of the model>: the real engine and the real window. The sound comes as fast as from a microphone."""
import sys; sys.path.insert(0, __file__.rsplit('\\',1)[0].rsplit('/',1)[0]); import boot
DATA, MODEL = sys.argv[2:4]; SHOT = sys.argv[4] if len(sys.argv) > 4 else None
def scenario(check, spin, root):
    import json, time, wave; from pathlib import Path; from PySide6 import QtCore
    from openlp.core.common.registry import Registry; from openlp.core.lib import singing, speech
    from openlp.plugins.songs.lib import VerseType, clean_song; from openlp.plugins.songs.lib.db import Song; from openlp.plugins.songs.lib.openlyricsxml import SongXML
    r = Registry(); songs = r.get('songs'); live = r.get('live_controller'); prev = r.get('preview_controller'); data = Path(DATA)
    texts = json.loads((data / 'songs.json').read_text(encoding='utf-8')); meta = [m for m in json.loads((data / 'meta.json').read_text()) if m[0] in (2, 9, 12)]
    wanted = {str(m[1]) for m in meta}; ids = {}
    with songs.plugin.manager.session.no_autoflush if hasattr(songs.plugin.manager.session, 'no_autoflush') else __import__('contextlib').nullcontext():
        for key in [k for k in texts if k in wanted] + [k for k in texts if k not in wanted][:250]:
            x = SongXML(); [x.add_verse_to_lyrics(tag[0], tag[1:] or '1', text.replace(' / ', '\n')) for tag, text in texts[key][2]]
            s = Song(title=texts[key][1], lyrics=str(x.extract_xml(), 'utf-8'), search_title='', search_lyrics='', verse_order=''); s.init_on_load(True); clean_song(songs.plugin.manager, s); songs.plugin.manager.save_object(s); ids[key] = s.id
    def wait(f, ms=9000):
        t = QtCore.QDeadlineTimer(ms)
        while not f() and not t.hasExpired(): spin(50)
        return f()
    speech.Microphone.start = lambda self: setattr(self, 'input', type('Input', (), {'close': lambda s: None})())  # the microphone of this computer stays off
    form = songs.on_listen_click(); form.language_combo_box.setCurrentIndex(form.language_combo_box.findData('it')); form.update_state()
    check('the model has to be downloaded once', form.download_button.isVisible() and str(singing.MODEL_SIZE) in form.download_button.text(), (form.download_button.text(), form.status_label.text()))
    singing.get_model_path = lambda: Path(MODEL); form.update_state(); check('and then it can start', form.start_button.isEnabled() and not form.download_button.isVisible(), form.status_label.text())
    form.start_button.click(); check('listening with the engine for singing', wait(lambda: 'Listening' in form.status_label.text(), 20000) and form.is_singing, form.status_label.text())
    from openlp.core.lib.serviceitem import ServiceItem
    x = ServiceItem(); x.name = 'custom'; x.title = 'T'; x.add_icon(); x.add_from_text('Testo'); live.add_service_item(x); spin(800)
    for n, song, label, seconds in meta:
        w = wave.open(str(data / f'{n}_6.wav')); w.readframes(0); start = time.monotonic(); sent = 0; found = None
        tag = f'{VerseType.translated_tag(label[0])}{label[1:] or 1}'.upper()
        def is_right(): return prev.service_item and prev.service_item.edit_id == ids[str(song)] and str(prev.service_item.slides[prev.preview_widget.current_slide_number()].get('verse')).upper() == tag
        while time.monotonic() - start < min(seconds, 20) + 6:
            while sent < (time.monotonic() - start) * 10: form.on_sound(w.readframes(1600) or bytes(3200)); sent += 1
            spin(40)
            if not found and is_right(): found = time.monotonic() - start
        check(f'song {n}: the preview is at the verse', is_right(), (prev.service_item and prev.service_item.title, tag, form.candidate_list.count() and form.candidate_list.item(0).text()[:60])); print('   after', found and round(found, 1), 's; heard', len(form.heard_label.text().split()), 'words')
        check('   and it is there once', len({c.key[0] for c in form.candidates}) == len(form.candidates)); check('   live is not touched', live.service_item is x or live.service_item.title == 'T')
    if SHOT: form.grab().save(SHOT)
    form.stop_button.click(); check('stopped', not form.is_running); spin(300)
boot.run(sys.argv[1], scenario, {}, timeout=150)
