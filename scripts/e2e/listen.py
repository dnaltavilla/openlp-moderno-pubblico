# flake8: noqa
"""listen.py <repo> <folder with vosk/ and tts/>: real Vosk, real windows, synthetic voices instead of a microphone"""
import sys, os, wave, shutil; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import boot; DATA = sys.argv[2]
def scenario(check, spin, root):
    from pathlib import Path
    from PySide6 import QtCore
    from openlp.core.common.registry import Registry
    from openlp.core.lib import speech
    from openlp.core.ui.icons import UiIcons
    from openlp.core.display.screens import ScreenList
    from openlp.plugins.bibles.lib.db import BibleDB
    from openlp.core.ui import HideMode
    data = Path(DATA); r = Registry(); live = r.get('live_controller'); prev = r.get('preview_controller'); bibles = r.get('bibles'); songs = r.get('songs')
    speech.get_models_path = lambda: data / 'vosk'
    # a small Bible
    m = bibles.plugin.manager; b = BibleDB(bibles.plugin, path=m.path, name='Prova', file=Path('Prova.sqlite')); b.save_meta('name', 'Prova'); b.save_meta('language_id', 73); b.save_meta('copyright', ''); b.save_meta('permissions', '')
    for i, (n, ref, ch) in enumerate([('Giovanni', 43, {3: 36}), ('Matteo', 40, {5: 48}), ('1 Corinzi', 46, {13: 13}), ('Romani', 45, {8: 39}), ('2 Timoteo', 55, {2: 26}), ('Salmi', 19, {23: 6}), ('1 Re', 11, {3: 28}), ('1 Cronache', 13, {16: 43})]):
        book = b.create_book(n, ref, 2)
        for c, count in [(c, n) for last, n in ch.items() for c in range(1, last + 1)]:
            for v in range(1, count + 1): b.create_verse(book.id, c, v, f'{n} testo {c} {v}')
    b.session.commit(); m.reload_bibles(); bibles.reload_bibles(); check('bible loaded', bibles.bible is not None)
    from openlp.plugins.songs.lib.db import Song, Author; from openlp.plugins.songs.lib import clean_song; from openlp.plugins.songs.lib.openlyricsxml import SongXML
    for title, text in (('Quanto sei grande', 'Quanto sei grande\nSignore della terra\nvoglio cantare la tua lode\nogni giorno'), ('Santo', 'Santo santo santo\nil Signore della terra')):
        x = SongXML(); x.add_verse_to_lyrics('v', '1', text); s = Song(title=title, lyrics=str(x.extract_xml(), 'utf-8'), search_title='', search_lyrics='', verse_order=''); s.init_on_load(True); clean_song(songs.plugin.manager, s); songs.plugin.manager.save_object(s)
    def wait(f, ms=9000):
        t = QtCore.QDeadlineTimer(ms)
        while not f() and not t.hasExpired(): spin(50)
        return f()
    def say(form, name):
        w = wave.open(str(data / 'tts' / f'{name}.wav')); n = len(form.candidates); 
        while d := w.readframes(1600): form.on_sound(d)
        for _ in range(8): form.on_sound(bytes(3200))
        wait(lambda: form.worker.sounds.empty()); spin(700)
    form = bibles.on_listen_click(); form.language_combo_box.setCurrentIndex(0)
    speech.Microphone.start = lambda self: setattr(self, 'input', type('Input', (), {'close': lambda s: None})())  # the microphone of this computer stays off
    check('can start', form.start_button.isEnabled(), form.status_label.text()); form.start_button.click(); check('listening', wait(lambda: 'Listening' in form.status_label.text()), form.status_label.text())
    live.set_hide_mode(HideMode.Blank); say(form, 'it1')
    check('reference found', form.candidates and form.candidates[0].text == 'Giovanni 3:16', form.candidates); shows = lambda c: (c.service_item.title, len(c.service_item.display_slides), c.service_item.display_slides[c.preview_widget.current_slide_number()]['text']) if c.service_item else None; check('live has the chapter with the verse', live.service_item and 'Giovanni 3:1-36' in shows(live)[0] and shows(live)[1] == 36 and 'testo 3 16' in shows(live)[2], shows(live))
    check('still hidden', live._current_hide_mode == HideMode.Blank and live.displays[0]._is_visible if hasattr(live.displays[0], '_is_visible') else live._current_hide_mode == HideMode.Blank)
    say(form, 'it5'); check('talking finds nothing', len(form.candidates) == 1, form.candidates)
    live.set_hide_mode(None); shown = live.service_item.title; say(form, 'it6')
    check('two references', [c.text for c in form.candidates[:2]] == ['2 Timoteo 2:3-7', 'Romani 8:28'], form.candidates); check('live not touched', live.service_item.title == shown and live._current_hide_mode is None); check('in preview', '2 Timoteo 2:1-26' in shows(prev)[0] and 'testo 2 3' in shows(prev)[2], shows(prev))
    say(form, 'it3'); check('corinthians', form.candidates[0].text == '1 Corinzi 13:4', form.candidates[0]); say(form, 'it4'); check('psalm', form.candidates[0].text == 'Salmi 23', form.candidates[0])
    # The names which got lost: "primo re" was heard as "primo". While something is live they also go to the service.
    svc = r.get('service_manager'); titles = lambda: [i['service_item'].title.split(',')[0] for i in svc.service_items]; before = len(titles()); print('service', titles())
    say(form, 're1'); check('first Kings', form.candidates[0].text == '1 Re 3:5', form.candidates[0]); say(form, 'cr1'); check('first Chronicles', form.candidates[0].text == '1 Cronache 16:34', form.candidates[0])
    say(form, 're1'); check('both are in the service once', len(titles()) == before + 2 and '1 Re 3' in titles()[-2] and '1 Cronache 16' in titles()[-1], titles()); check('live is still the same', live.service_item.title == shown)
    form.pause_button.click(); check('paused', form.microphone.input is None and form.start_button.isEnabled()); form.start_button.click(); check('continues', form.microphone.input is not None)
    form.correction_edit.setText('Giovanni 3:17'); form.on_correction(); form.live_button.click(); same = live.service_item.unique_identifier; check('corrected goes live', 'testo 3 17' in shows(live)[2], shows(live))
    form.correction_edit.setText('Giovanni 3:20'); form.on_correction(); form.live_button.click(); first = live.service_item.unique_identifier; form.correction_edit.setText('Giovanni 3:5'); form.on_correction(); form.live_button.click(); check('only the slide changes in the same chapter', first == live.service_item.unique_identifier and 'testo 3 5' in shows(live)[2], shows(live))
    svc = r.get('service_manager'); form.service_button.click(); tree = svc.service_manager_list; check('service opens at the verse', len(svc.service_items[-1]['service_item'].display_slides) == 36 and tree.currentItem() and '3 5' in tree.currentItem().text(0), tree.currentItem() and tree.currentItem().text(0))
    form.context_check_box.setChecked(False); form.live_button.click(); check('only the verse', shows(live)[1] == 1 and '3:5' in shows(live)[0], shows(live)); form.context_check_box.setChecked(True)
    check('languages', [form.language_combo_box.itemData(i) for i in range(form.language_combo_box.count())] == ['it', 'en', 'es', 'fr', 'de', 'pt', 'nl'])
    form.grab().save(str(data / 'listen.png')); worker = form.worker; form.close(); check('stopped by closing', not form.is_running and worker.is_stopped)
    form = songs.on_listen_click(); form.language_combo_box.setCurrentIndex(0); form.start_button.click(); wait(lambda: 'Listening' in form.status_label.text()); say(form, 'it7')
    check('song found', form.candidates and form.candidates[0].text == 'Quanto sei grande', form.candidates); check('song in preview', prev.service_item.title == 'Quanto sei grande', prev.service_item.title); form.close(); spin(800)
    check('threads over', not [t for t in r.get('application').worker_threads if t.startswith('listening')], list(r.get('application').worker_threads))
boot.run(sys.argv[1], scenario, timeout=75)
