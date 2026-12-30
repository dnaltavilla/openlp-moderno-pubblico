# flake8: noqa
"""moremenu.py <repo> [folder for pictures]: what does not fit into a toolbar is in the menu of its last button, with a name, and it works"""
import os, sys; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import boot
out = sys.argv[2] if len(sys.argv) > 2 else None
def scenario(check, spin, root):
    from PySide6 import QtCore, QtTest, QtWidgets
    from openlp.core.common.registry import Registry
    from openlp.plugins.songs.lib.db import Song
    r = Registry(); mw = r.get('main_window'); mw.resize(1300, 850); mw.show(); spin(300); songs = r.get('songs'); manager = songs.plugin.manager
    from openlp.plugins.songs.lib import clean_song; from openlp.plugins.songs.lib.openlyricsxml import SongXML; x = SongXML(); [x.add_verse_to_lyrics('v', str(n), f'Prima riga {n}\nSeconda riga {n}') for n in range(1, 5)]
    song = Song(title='Prova', lyrics=str(x.extract_xml(), 'utf-8'), verse_order='', search_title='', search_lyrics=''); clean_song(manager, song); manager.save_object(song); song.init_on_load(True); songs.on_search_text_button_clicked(); spin(200)
    lv = songs.list_view; row = next(i for i in range(lv.count()) if lv.item(i).text().startswith('Prova')); lv.setCurrentItem(lv.item(row), QtCore.QItemSelectionModel.SelectionFlag.Select); songs.on_preview_click(); spin(900); songs.go_live_remote([song.id, True]); spin(1500)
    check('the song is there', all(r.get(n).service_item and r.get(n).service_item.is_text() for n in ('preview_controller', 'live_controller')))
    def hidden(bar): return [n for n, a in bar.actions_map.items() if a.isVisible() and not a.isSeparator() and bar.widgetForAction(a) and not bar.widgetForAction(a).isVisibleTo(bar)]
    def opened(bar, act):
        """Click the button like a person does, and do something with the open menu"""
        got = []; ext = bar.findChild(QtWidgets.QToolButton, 'qt_toolbar_ext_button')
        def look():
            menu = QtWidgets.QApplication.activePopupWidget(); got.append(menu is not None)
            try: got.append(act(menu) if menu else None)
            except Exception as e: print('   in the menu:', repr(e)); got.append(None)
            if menu: menu.close()
        QtCore.QTimer.singleShot(300, look); QtTest.QTest.mouseClick(ext, QtCore.Qt.MouseButton.LeftButton); spin(400); return got[1] if got and got[0] else None
    def words(menu):
        res = []
        for a in menu.actions():
            if a.isSeparator() or not a.isVisible(): continue
            w = a.defaultWidget() if isinstance(a, QtWidgets.QWidgetAction) else None; res.append(w.findChild(QtWidgets.QLabel).text() if w else a.text())
        return res
    for name in ('preview_controller', 'live_controller'):
        c = r.get(name); bar = c.toolbar; first = name[0] == 'p'
        for width in (150, 230, 330, 420):
            mw.control_splitter.setSizes([width, 900] if first else [900, width]); spin(300); left = hidden(bar)
            if not left: print('  all of them fit', name, bar.width()); continue
            seen = opened(bar, lambda m: (words(m), out and m.grab().save(f'{out}/more_{name[:4]}_{width}.png')))
            check(f'{name} {bar.width()}: it opens', seen is not None, left)
            if seen: print('   ', left, seen[0]); wanted = len(left) + ('translate_button' in left); check('every one is there, with a name', len(seen[0]) == wanted and all(seen[0]), (left, seen[0]))
        mw.control_splitter.setSizes([150, 900] if first else [900, 150]); spin(300)
        def submenu(menu, text):
            a = next(a for a in menu.actions() if a.menu() and a.text() == text); a.menu().popup(QtCore.QPoint(5, 5)); spin(100); res = [x.text() for x in a.menu().actions() if x.text()]; a.menu().close(); return res
        check('the menu of the translation is full', 'Languages...' in (opened(bar, lambda m: submenu(m, 'Translation')) or [])); check('the menu of the lines is full', len(opened(bar, lambda m: submenu(m, 'Lines per slide')) or []) > 1)
    live = r.get('live_controller'); got = opened(live.toolbar, lambda m: submenu(m, 'Go To')); check('the verses', got and len(got) == 4, got)
    def delay(menu): menu.findChildren(QtWidgets.QSpinBox)[-1].setValue(17)
    opened(live.toolbar, delay); check('the seconds', live.delay_spin_box.value() == 17, live.delay_spin_box.value())
    opened(live.toolbar, lambda m: [a.menu().actions()[-1].trigger() for a in m.actions() if a.menu() and a.text() == 'Go To']); spin(200); check('go to the last verse', live.preview_widget.current_slide_number() == 3, live.preview_widget.current_slide_number())
    clicks = []; live.on_translate_clicked = None; live.translate_button.clicked.disconnect(); live.translate_button.clicked.connect(lambda: clicks.append(1)); opened(live.toolbar, lambda m: next(a for a in m.actions() if a.text() == 'Show Translation').trigger()); check('what the button itself does', clicks == [1], clicks)
    mw.control_splitter.setSizes([150, 900]); spin(300); p = r.get('preview_controller'); opened(p.toolbar, lambda m: next(a for a in m.actions() if a.text() == 'Clear the preview').trigger()); spin(300); check('clear', p.service_item is None or not p.preview_widget.slide_count(), p.service_item)
    s = r.get('service_manager'); mw.service_manager_dock.show(); mw.service_manager_dock.raise_(); mw.resizeDocks([mw.service_manager_dock], [120], QtCore.Qt.Orientation.Horizontal); spin(300)
    for bar in (s.toolbar, s.order_toolbar):
        left = hidden(bar); print('  service', bar.width(), left)
        if left: seen = opened(bar, words); check('service', bool(seen) and all(seen), seen)
boot.run(sys.argv[1], scenario, {'core/display on monitor': True}, timeout=90)
