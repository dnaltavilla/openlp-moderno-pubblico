# flake8: noqa
"""look.py <repo> <out> <light|dark>: pictures of the main windows, as large as on a screen with a scale of 150 %"""
import os, sys; HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); sys.path.insert(0, sys.argv[1]); import boot
OUT, MODE = sys.argv[2:4]; os.environ.setdefault('QT_QPA_FONTDIR', 'C:/Windows/Fonts'); os.environ['QT_SCALE_FACTOR'] = '1.5'
def scenario(check, spin, root):
    from PySide6 import QtCore, QtGui, QtWidgets
    from openlp.core.common.registry import Registry
    from openlp.plugins.songs.lib.db import Song; from openlp.plugins.songs.lib import clean_song; from openlp.plugins.songs.lib.openlyricsxml import SongXML
    r = Registry(); live = r.get('live_controller'); prev = r.get('preview_controller'); songs = r.get('songs'); mw = r.get('main_window'); mgr = songs.plugin.manager
    mw.resize(1280, 660); mw.show(); mw.activateWindow(); ids = []
    for title in ('Tu sei la mia luce', 'Grande è la tua fedeltà', 'Santo il Signore', 'Quanto è bello', 'Vieni, Spirito'):
        x = SongXML()
        for t, i, text in (('v', '1', f'{title}\nCanterò la tua bontà'), ('c', '1', 'Santo, santo\nè il Signore'), ('v', '2', 'La roccia su cui sto\nper tutta la vita')): x.add_verse_to_lyrics(t, i, text)
        s = Song(title=title, lyrics=str(x.extract_xml(), 'utf-8'), search_title='', search_lyrics='', verse_order='v1 c1 v2 c1', copyright=''); s.init_on_load(); clean_song(mgr, s); mgr.save_object(s); ids.append(s.id)
    songs.on_search_text_button_clicked(); [songs.add_to_service_remote([songs.create_item_from_id(i), True]) for i in ids[:3]]; spin(300)
    live.add_service_manager_item(r.get('service_manager').service_items[0]['service_item'], 1); prev.add_service_item(songs.build_service_item(songs.create_item_from_id(ids[1]))); spin(700)
    live.edit_verse(2); spin(200); shot = lambda w, n: w.grab().save(f'{OUT}/{MODE}_{n}.png'); shot(mw, 'main'); live.preview_widget.editor.on_cancel()
    form = r.get('settings_form')
    def look():
        form.resize(1200, 624)
        for n, name in ((0, 'general'), (5, 'ndi'), (10, 'songs')): form.setting_list_widget.setCurrentRow(n); spin(100); shot(form, name)
        form.reject()
    QtCore.QTimer.singleShot(500, look); form.exec()
    songs._open_song(ids[0]); spin(500); shot(songs.edit_song_form, 'editor'); songs.edit_song_form.reject(); check('done', True)
from PySide6 import QtWidgets, QtGui
import openlp.core.ui.style as style
style.is_system_darkmode = lambda: MODE == 'dark'; _old = style.set_default_theme
def _set(app): _old(app); app.setFont(QtGui.QFont('Segoe UI', 9))
style.set_default_theme = _set
boot.run(sys.argv[1], scenario, settings={'core/display on monitor': True}, timeout=60)
