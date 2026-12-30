# flake8: noqa
"""fastkeys.py <repo> [phone] [ndi] [monitor]: the arrows are pressed at fixed times, also while the slide before is still being shown, like a fast hand does. No key may be lost, live as in the preview"""
import os, sys, time
sys.path.insert(0, __file__.replace('\\', '/').rsplit('/', 1)[0]); import boot
PHONE = 'phone' in sys.argv; import json
NDI = [{'enabled': True, 'name': 'Prova Veloce', 'kind': 'text', 'style': {}}] if 'ndi' in sys.argv else []
def scenario(check, spin, root):
    from PySide6 import QtCore, QtTest, QtWidgets
    from openlp.core.common.registry import Registry
    from openlp.plugins.songs.lib.db import Song
    from openlp.plugins.songs.lib.openlyricsxml import SongXML
    r = Registry(); songs = r.get('songs'); manager = songs.plugin.manager; K = QtCore.Qt.Key; app = QtWidgets.QApplication
    for n in range(2):
        xml = SongXML(); [xml.add_verse_to_lyrics('v', str(v), f'Brano {n} strofa {v}\nseconda riga\nterza riga\nquarta riga') for v in range(1, 31)]
        song = Song(); song.title = f'Brano {n}'; song.lyrics = str(xml.extract_xml(), 'utf-8'); song.search_title = song.title.lower(); song.search_lyrics = 'riga'; song.verse_order = ''
        song.init_on_load(); manager.save_object(song)
    window = r.get('main_window'); window.show(); window.activateWindow(); songs.on_clear_text_button_click(); songs.on_search_text_button_clicked(); spin(800)
    live, preview = r.get('live_controller'), r.get('preview_controller'); songs.list_view.setCurrentRow(0); songs.on_preview_click(); spin(500); songs.on_live_click(); spin(1500)
    if PHONE:
        import threading, urllib.request
        def look():
            while True:
                for path in ('core/live-image', 'controller/live-items', 'core/system'):
                    try: urllib.request.urlopen('http://127.0.0.1:' + os.environ.get('OPENLP_E2E_PORT', '4416') + '/api/v2/' + path, timeout=5).read()
                    except Exception: pass
        for _ in range(2): threading.Thread(target=look, daemon=True).start()
    def race(c, every, keys):
        c.preview_widget.change_slide(0); c.slide_selected(); c.preview_widget.setFocus(); spin(700); left = list(keys); depth = [0, 0]; late = []; end = time.time()
        def press():
            if not left: timer.stop(); return
            key = left.pop(0); depth[0] += 1; depth[1] = max(depth); start = time.time(); QtTest.QTest.keyClick(app.focusWidget() or window, key); late.append(time.time() - start); depth[0] -= 1
        timer = QtCore.QTimer(); timer.setTimerType(QtCore.Qt.TimerType.PreciseTimer); timer.timeout.connect(press); timer.start(every)
        while left and time.time() - end < 12: spin(20)
        spin(900); return c.preview_widget.currentRow(), c.selected_row, f'nested {depth[1]}', f'slowest {max(late) * 1000:.0f} ms'
    for name, c in (('preview', preview), ('live', live)):
        for every in (10, 30, 70, 120):
            got = race(c, every, [K.Key_Down] * 15 + [K.Key_Up] * 5); print(name, every, 'ms', got); check(f'{name}: 15 down and 5 up, every {every} ms', got[:2] == (10, 10), got)
    if NDI:
        # Every key is a slide, also the first one. Shift shows the other lines first.
        st = r.get('stream_manager'); live.preview_widget.change_slide(0); live.slide_selected(); live.preview_widget.setFocus(); spin(900); seen = [(live.selected_row, st.step)]; shift = QtCore.Qt.KeyboardModifier.ShiftModifier
        for key, modifier in ((K.Key_Down, None), (K.Key_Down, shift), (K.Key_Down, shift), (K.Key_Up, shift), (K.Key_Up, None), (K.Key_Up, shift)): QtTest.QTest.keyClick(app.focusWidget() or window, key, modifier or QtCore.Qt.KeyboardModifier.NoModifier); spin(700); seen.append((live.selected_row, st.step))
        check('the first key is a slide, shift shows the lines', seen == [(0, 0), (1, 0), (1, 1), (2, 0), (1, 1), (0, 0), (0, 0)], seen)
boot.run(sys.argv[1], scenario, web=PHONE, timeout=110, qpa=os.environ.get('E2E_QPA', 'offscreen'), settings={'core/display on monitor': 'monitor' in sys.argv, 'core/ndi outputs': json.dumps(NDI)})
