# flake8: noqa
"""ndistyle.py <repo> <folder for the pictures>: two outputs with only the text, received as another program does"""
import json, os, subprocess, sys; HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); import boot; OUT = sys.argv[2]
OUTPUTS = [{'enabled': True, 'name': 'Due Righe', 'kind': 'text', 'style': {'fade': 300}},
           {'enabled': True, 'name': 'Fascia', 'kind': 'text', 'style': {'band': 'wide', 'overflow': 'join', 'content': 'both', 'footer': True, 'resolution': '1366x700', 'fade': 0}},
           {'enabled': True, 'name': 'Terza', 'kind': 'text', 'style': {'resolution': '500x900'}}]
def scenario(check, spin, root):
    from PySide6 import QtCore, QtTest, QtWidgets
    from openlp.core.common.registry import Registry
    from openlp.core.lib import translation as tr
    from openlp.core.ui import HideMode
    from openlp.plugins.songs.lib.db import Song; from openlp.plugins.songs.lib import clean_song; from openlp.plugins.songs.lib.openlyricsxml import SongXML
    r = Registry(); live = r.get('live_controller'); songs = r.get('songs'); mw = r.get('main_window'); st = r.get('stream_manager')
    def wait(f, ms=12000):
        t = QtCore.QDeadlineTimer(ms)
        while not f() and not t.hasExpired(): spin(50)
        return f()
    two, band, third = st.outputs; check('no web page for them', live.ndi_displays == [] and len(st.outputs) == 3)
    x = SongXML(); x.add_verse_to_lyrics('v', '1', 'Prima riga\nSeconda riga\nTerza riga\nQuarta riga\nQuinta riga'); x.add_verse_to_lyrics('v', '2', 'Altra strofa')
    s = Song(title='Prova', lyrics=str(x.extract_xml(), 'utf-8'), search_title='', search_lyrics='', verse_order='', copyright='2026 Prova'); s.init_on_load(True); clean_song(songs.plugin.manager, s); songs.plugin.manager.save_object(s)
    recv = [subprocess.Popen([sys.executable, '-u', HERE + '/recvcheck.py', n, '8', f'{OUT}/ndi_{i}.png'], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True) for i, n in enumerate(('Due Righe', 'Fascia', 'Terza'))]
    songs.go_live(s.id); spin(800); text = lambda o: [t for _, t in o.content[0]]
    base = live.selected_row; nxt = live.on_next_lines; prv = live.on_previous_lines
    check('receivers connected', wait(lambda: two.sender.get_connections() and band.sender.get_connections()), (two.error, band.error)); spin(2500)
    check('first two lines', text(two) == ['Prima riga', 'Seconda riga'], text(two)); check('joined in two', text(band) == ['Prima riga Seconda riga Terza riga', 'Quarta riga Quinta riga'], text(band))
    reveal = lambda: live.displays[0]._run_javascript('Reveal.getIndices().v + "/" + Reveal.getIndices().h', is_sync=True); before = reveal()
    nxt(); check('next: two more, screen still', text(two) == ['Terza riga', 'Quarta riga'] and live.selected_row == base and reveal() == before, (text(two), live.selected_row)); spin(600)
    spin(600); nxt(); check('last one', text(two) == ['Quinta riga'] and live.selected_row == base, text(two))
    spin(600); nxt(); spin(200); check('then the next slide', text(two) == ['Altra strofa'] and live.selected_row == base + 1, (text(two), live.selected_row))
    prv(); spin(200); check('back to the end of the slide', text(two) == ['Quinta riga'] and live.selected_row == base, (text(two), live.selected_row))
    spin(600); prv(); check('and one step back', text(two) == ['Terza riga', 'Quarta riga'], text(two))
    live.set_hide_mode(HideMode.Blank); spin(500); check('hidden with the screen', two.content[0] == [] and band.content[0] == []); live.set_hide_mode(None); spin(500); check('shown again', text(two) == ['Terza riga', 'Quarta riga'], text(two))
    slides = tr.get_slides(live.service_item); r.get('translation_manager').store.save([(lines, [f'EN {n}' for n in range(len(lines))]) for lines in slides], 'en', 'manual'); live.translate_item('en'); spin(400)
    check('translation in the band only', text(band) == ['Prima riga Seconda riga Terza riga', 'Quarta riga Quinta riga', 'EN 0 EN 1 EN 2', 'EN 3 EN 4'] and all('EN' not in t for t in text(two)), (text(band), text(two)))
    live.on_translate_clicked(); spin(300); check('hidden translation', len(text(band)) == 2, text(band)); live.on_translate_clicked(); spin(300)
    st.step = 1; st.update_text()
    while any(p.poll() is None for p in recv): spin(50)
    for i, p in enumerate(recv):
        seen = p.stdout.read(); rows = [eval(l.split(' ', 1)[1]) for l in seen.split('\n') if '(' in l]; print(seen[-60:].strip())
        check(f'received {i}', bool(rows) and rows[0][:2] == [(1920, 1080), (1366, 700), (500, 900)][i] and any(x[2] == 0 for x in rows) and rows[-1][2] > 0, seen)
    check('no errors', not two.error and not band.error, (two.error, band.error))
    form = r.get('settings_form'); tab = form.stream_tab; tab.load(); tab.resize(760, 720); tab.show(); tab.update_status(); w = tab.output_widgets[0]
    check('state is told', 'active' in w.status_label.text(), w.status_label.text()); tab.grab().save(f'{OUT}/ndi_tab.png'); tab.tabs.setCurrentWidget(tab.obs_widget); spin(200); tab.grab().save(f'{OUT}/ndi_obs.png'); tab.tabs.setCurrentIndex(0)
    # The parts are dragged on the picture, and arrive there
    w.kind_combo_box.setCurrentIndex(0); w.place_button.click(); tab.window().resize(1100, 1000); tab.window().show(); r.get("settings_form") and None; [p.setCurrentWidget(c) for p, c in ((tab.parentWidget(), tab),) if hasattr(p, "setCurrentWidget")]; spin(300); tab.grab().save(f'{OUT}/ndi_one.png'); check('one text can be placed', len(w.preview_label.places) == 1); w.place_button.click(); w.option_tabs.setCurrentWidget(w.movement_page); w.widgets['fade'].setValue(800); seen = set(); [(spin(60), seen.add(w.preview_label.picture.cacheKey())) for _ in range(30)]; check('the movement is shown', len(seen) > 6, len(seen)); w.option_tabs.setCurrentIndex(0); check('and stops', not w.movement_timer.isActive()); tab.window().hide(); w.widgets['parts'].setValue(2); w.place_button.click(); w.widgets['parts_from'].setValue(2); w.widgets['max_lines'].setValue(0); placer = w.preview_label; spin(100)
    def drag(a, b):
        a, b = a.toPoint(), b.toPoint(); QtTest.QTest.mousePress(placer, QtCore.Qt.MouseButton.LeftButton, pos=a); QtTest.QTest.mouseMove(placer, (a + b) / 2); QtTest.QTest.mouseMove(placer, b); QtTest.QTest.mouseRelease(placer, QtCore.Qt.MouseButton.LeftButton, pos=b); spin(60)
    f = placer.get_rect; a = f(placer.places[0]); drag(QtCore.QPointF(a.right() - 3, a.bottom() - 3), QtCore.QPointF(a.left() + placer.get_picture_rect().width() * .42, a.bottom() - 15)); a = f(placer.places[0]); drag(a.center(), a.center() + QtCore.QPointF(placer.get_picture_rect().width() * .48, 0))
    a = f(placer.places[1]); drag(QtCore.QPointF(a.right() - 3, a.center().y()), QtCore.QPointF(a.left() + placer.get_picture_rect().width() * .42, a.center().y())); print(placer.places); tab.grab().save(f'{OUT}/ndi_free.png'); w.option_tabs.setCurrentIndex(2); spin(50); tab.grab().save(f'{OUT}/ndi_free2.png')
    check('dragged', placer.places[0][0] > 45 and placer.places[0][2] < 60 and placer.places[1][2] < 60, placer.places)
    tab.save(); Registry().execute('config_stream_changed'); spin(500); o = st.outputs[0]; check('the output has the places', o.style['parts_places'] == placer.places and o.style['parts_layout'] == 'free' and None in o.content[0], (o.style['parts_places'], o.content[0]))
    main = live.displays[0]; w.gallery.buttons[list(w.gallery.buttons)[2]].click(); w.name_edit.setText('Nuovo'); [x.enabled_check_box.setChecked(False) for x in tab.output_widgets[1:]]; tab.grab().save(f'{OUT}/ndi_tab2.png'); tab.save(); Registry().execute('config_stream_changed'); spin(400)
    check('changed without touching the screen', live.displays[0] is main and [o.sender.name for o in st.outputs] == ['Nuovo'] and st.outputs[0].style['band'] == 'text' and text(st.outputs[0])[:1] == ['Prima riga'], [o.sender.name for o in st.outputs])
    w.kind_combo_box.setCurrentIndex(1); tab.save(); Registry().execute('config_stream_changed'); spin(1500)
    check('with the slides', st.outputs == [] and len(live.ndi_displays) == 1 and live.displays[0] is main); w.enabled_check_box.setChecked(False); tab.save(); Registry().execute('config_stream_changed'); check('all off', st.outputs == [] and live.ndi_displays == [])
boot.run(sys.argv[1], scenario, settings={'core/ndi outputs': json.dumps(OUTPUTS), 'core/display on monitor': True}, timeout=80)
