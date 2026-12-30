# flake8: noqa
"""arrows.py <repo>: after a click on a slide the arrows go on from it, in the live list as in the preview, and never leave it"""
import sys
sys.path.insert(0, __file__.rsplit('\\',1)[0].rsplit('/',1)[0]); import boot
def scenario(check, spin, root):
    from PySide6 import QtCore, QtTest, QtWidgets
    from openlp.core.common.registry import Registry
    from openlp.plugins.songs.lib.db import Song
    from openlp.plugins.songs.lib.openlyricsxml import SongXML
    r = Registry(); item = r.get('songs_plugin').media_item; manager = item.plugin.manager
    for n in range(3):
        xml = SongXML(); [xml.add_verse_to_lyrics('v', str(v), f'Brano {n} strofa {v}\nseconda riga') for v in range(1, 7)]
        song = Song(); song.title = f'Brano {n}'; song.lyrics = str(xml.extract_xml(), 'utf-8'); song.search_title = song.title.lower(); song.search_lyrics = 'riga'; song.verse_order = ''
        song.init_on_load(); manager.save_object(song)
    window = r.get('main_window'); window.show(); window.activateWindow(); item.on_clear_text_button_click(); item.on_search_text_button_clicked(); spin(1500)
    view = item.list_view; app = QtWidgets.QApplication; K = QtCore.Qt.Key
    live, preview = r.get('live_controller'), r.get('preview_controller')
    def click(widget, row, double=False):
        index = widget.model().index(row, 0); widget.scrollTo(index); (QtTest.QTest.mouseDClick if double else QtTest.QTest.mouseClick)(widget.viewport(), QtCore.Qt.MouseButton.LeftButton, QtCore.Qt.KeyboardModifier.NoModifier, widget.visualRect(index).center()); spin(400)
    def press(key): QtTest.QTest.keyClick(app.focusWidget() or window, key); spin(250)
    def who():
        w = app.focusWidget(); return w and (type(w).__name__, w.objectName(), 'live' if live.preview_widget is w else 'preview' if preview.preview_widget is w else 'list' if w is view else '')
    def state(c): return c.service_item and c.service_item.title, c.preview_widget.currentRow(), c.selected_row, [i.row() for i in c.preview_widget.selectionModel().selectedRows()]
    s = r.get('settings'); s.setValue('advanced/double click live', True); s.setValue('advanced/single click preview', True); s.setValue('core/click live slide to unblank', True); s.setValue('advanced/autoscrolling', {'dist': 1, 'pos': 0})
    def dclick(widget, row, wait=1500):
        index = widget.model().index(row, 0); widget.scrollTo(index); at = widget.visualRect(index).center(); args = (widget.viewport(), QtCore.Qt.MouseButton.LeftButton, QtCore.Qt.KeyboardModifier.NoModifier, at)
        QtTest.QTest.mousePress(*args); QtTest.QTest.mouseRelease(*args); spin(120); QtTest.QTest.mouseDClick(*args); spin(wait)
    def moves(name, c):
        press(K.Key_Down); a = c.preview_widget.currentRow(); press(K.Key_Down); b = c.preview_widget.currentRow(); print(name, who(), 'live', state(live), 'preview', state(preview)); check(name + ': the arrows move it', app.focusWidget() is c.preview_widget and b == a + 1, (who(), a, b))
    for wait in (30, 1500):
        dclick(view, 1, wait); moves(f'double click in the list, {wait}', live)
        click(view, 0); print('one click in the list', who()); click(live.preview_widget, 1); moves('click in live after a click in the list', live)
        click(preview.preview_widget, 1); moves('click in the preview', preview)
        dclick(preview.preview_widget, 2, wait); moves(f'double click in the preview, {wait}', live)
        click(view, 2); click(live.preview_widget, 0); moves('live again', live); press(K.Key_Return); moves('after Return', live)
    from openlp.core.ui import HideMode
    for mode in (HideMode.Blank, HideMode.Theme, HideMode.Screen):
        for how in ('arrow', 'click'):
            click(live.preview_widget, 1); live.set_hide_mode(mode); spin(500); live.preview_widget.setFocus()
            if how == 'click': click(live.preview_widget, 2)
            press(K.Key_Down); spin(500); print(mode, how, live.get_hide_mode(), app.activeWindow() is window, who(), state(live)); check(f'{mode} {how}: the window keeps the keys', app.activeWindow() is window and app.focusWidget() is live.preview_widget, (app.activeWindow(), who())); moves(f'after {mode} {how}', live)
    live.set_hide_mode(None)
    def fast(c, wait):
        click(c.preview_widget, 0); times = []
        import time
        for key, count in ((K.Key_Down, 5), (K.Key_Up, 4), (K.Key_Down, 3)):
            for _ in range(count):
                start = time.time(); QtTest.QTest.keyClick(app.focusWidget() or window, key); times.append(round((time.time() - start) * 1000)); wait and spin(wait)
        spin(800); return c.preview_widget.currentRow(), c.selected_row, max(times)
    for name, c in (('preview', preview), ('live', live)):
        for wait in (0, 15, 40, 90):
            rows = fast(c, wait); print(name, 'every', wait, rows); check(f'{name}: no key is lost, every {wait} ms', rows[:2] == (4, 4), rows)
    if len(sys.argv) > 2: return
    for in_service in (False, True):
        if in_service:
            view.setCurrentRow(1); item.on_add_click(); view.setCurrentRow(2); item.on_add_click(); spin(500)
        view.setFocus(); view.setCurrentRow(0); item.on_preview_click(); spin(500); item.on_live_click(); spin(800); print('sent', who(), state(live), state(preview))
        for name, c in (('preview', preview), ('live', live)):
            click(c.preview_widget, 2); print(name, 'click', who(), state(c)); before = state(c)[0]
            for key, wanted in ((K.Key_Down, 3), (K.Key_Down, 4), (K.Key_Up, 3), (K.Key_Right, None), (K.Key_Left, None), (K.Key_Down, None), (K.Key_PageDown, None), (K.Key_PageUp, None)):
                press(key); print('  ', key.name, who(), state(c))
                if wanted is not None: check(f'{name} {key.name} service={in_service}', state(c) == (before, wanted, wanted, [wanted]), state(c))
                check(f'{name} keeps the keys after {key.name}', app.focusWidget() is c.preview_widget, who())
import os
sys.path.insert(0, sys.argv[1]); from openlp.core.common.enum import PluginStatus
WEB = 'phone' in sys.argv
def scenario_with_phone(check, spin, root):
    # A phone which looks at what is live, and an OBS Studio which does not answer
    import threading, time, urllib.request
    def look():
        while True:
            for path in ('controller/live-items', 'core/live-image', 'service/items', 'core/system'):
                try: urllib.request.urlopen('http://127.0.0.1:4416/api/v2/' + path, timeout=5).read()
                except Exception: pass
            time.sleep(.3)
    for _ in range(2): threading.Thread(target=look, daemon=True).start()
    scenario(check, spin, root)
boot.run(sys.argv[1], scenario_with_phone if WEB else scenario, web=WEB, timeout=100, qpa=os.environ.get('E2E_QPA', 'offscreen'),
         settings={'core/display on monitor': False, 'advanced/disable transparent display': True, 'obs_studio/status': PluginStatus.Active, 'obs_studio/host': '192.0.2.1', 'custom/status': PluginStatus.Active} if WEB else None)
