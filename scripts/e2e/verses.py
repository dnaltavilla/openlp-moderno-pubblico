# flake8: noqa
"""End to end check of the bar with the order of the verses in the real application, offscreen and with throw-away data. Usage: e2e.py <repo> <outdir>"""
import faulthandler, os, sys, tempfile, traceback
repo, out = sys.argv[1], sys.argv[2]
sys.path.insert(0, repo)
faulthandler.dump_traceback_later(90, exit=True)
os.environ['QT_QPA_PLATFORM'] = 'offscreen'
os.environ['QTWEBENGINE_CHROMIUM_FLAGS'] = '--disable-gpu'

from pathlib import Path
from PySide6 import QtCore, QtTest, QtWidgets, QtGui
import openlp.core.app as appmod
from openlp.core.common.registry import Registry
from openlp.core.common.settings import Settings
from openlp.core.common.enum import PluginStatus
from openlp.core.version import get_version
root = Path(tempfile.mkdtemp(prefix='openlp_e2e_')); (root / 'Data').mkdir()
Settings.setDefaultFormat(Settings.IniFormat); Settings.set_filename(root / 'Data' / 'OpenLP.ini')
QtCore.QCoreApplication.setApplicationName('OpenLPPortable')
s = Settings()
for k, v in {'core/has run wizard': True, 'core/update check': False, 'api/update check': False, 'core/show splash': False, 'core/tour version': 99,
             'core/application version': get_version()['version'], 'songs/status': PluginStatus.Active, 'custom/status': PluginStatus.Active, 'core/auto unblank': True, 'api/port': 4416, 'api/websocket port': 4417}.items():
    s.setValue(k, v)
s.setValue('settings/version', 4)
s.sync(); del s
def _box(*a, **k): raise RuntimeError(f'unexpected message box: {a[1:3]}')
for n in ('information', 'warning', 'critical', 'question'): setattr(QtWidgets.QMessageBox, n, staticmethod(_box))
appmod.is_win = lambda: False
# Do not touch an OpenLP which the user is running
from openlp.core import server as servermod
_init = servermod.Server.__init__
def _own_init(self): _init(self); self.id = f'OpenLPe2e{os.getpid()}'
servermod.Server.__init__ = _own_init
fails = []
def check(name, ok, info=''):
    print('PASS' if ok else 'FAIL', name, info, flush=True); ok or fails.append(name)
def spin(ms):
    loop = QtCore.QEventLoop(); QtCore.QTimer.singleShot(ms, loop.quit); loop.exec()
def scenario():
    try:
        from openlp.plugins.songs.lib import clean_song
        from openlp.plugins.songs.lib.db import Song
        from openlp.plugins.songs.lib.openlyricsxml import SongXML
        r = Registry(); live = r.get('live_controller'); svc = r.get('service_manager'); mw = r.get('main_window'); songs = r.get('songs')
        mgr = songs.plugin.manager; x = SongXML()
        x.add_verse_to_lyrics('v', '1', 'Prima strofa\n[--}{--]\nseconda parte'); x.add_verse_to_lyrics('c', '1', 'Il coro')
        song = Song(title='Canto di prova', lyrics=str(x.extract_xml(), 'utf-8'), verse_order='v1 c1 v1', search_title='', search_lyrics='')
        clean_song(mgr, song); mgr.save_object(song); song.init_on_load(True); sid = song.id
        for i in (2, 3):
            x = SongXML(); x.add_verse_to_lyrics('v', '1', f'Testo {i}'); other = Song(title=f'Canto {i}', lyrics=str(x.extract_xml(), 'utf-8'), verse_order='', search_title='', search_lyrics='')
            clean_song(mgr, other); mgr.save_object(other); other.init_on_load(True)
        prev = r.get('preview_controller'); B = QtWidgets.QMessageBox.StandardButton
        texts = lambda c: [d['text'] for d in c.service_item.display_slides]
        click = QtTest.QTest.mouseClick; L = QtCore.Qt.MouseButton.LeftButton
        songs.go_live_remote([sid, True]); spin(1200)
        def js(): return live.displays[0]._run_javascript("Reveal.getCurrentSlide().innerText", is_sync=True) if live.displays else None
        order = lambda c: ' '.join(v for v, _ in c.verse_bar.get_order()); cur = lambda c: c.verse_bar.verse_list.currentRow()
        songs.on_search_text_button_clicked()
        for _ in range(2): songs.add_to_service_remote([songs.create_item_from_id(sid), True]); spin(150)
        entries = lambda: [e['service_item'] for e in svc.service_items]
        live.add_service_manager_item(entries()[0], 2); prev.add_service_manager_item(entries()[0], 0); spin(600); mw.resize(1300, 760); spin(200)
        check('both bars', live.verse_bar.isVisible() and prev.verse_bar.isVisible() and order(live) == order(prev) == 'V1 C1 V1', (order(live), order(prev)))
        check('current verse', (cur(live), cur(prev)) == (1, 0))
        bar = live.verse_bar; vl = bar.verse_list; click(vl.viewport(), L, pos=vl.visualItemRect(vl.item(2)).center()); spin(200)
        check('click goes to the verse', live.selected_row == 3 and cur(live) == 2, live.selected_row)
        click(vl.viewport(), L, pos=vl.visualItemRect(vl.item(1)).center()); spin(200); shown = js()
        n = []; orig_f = type(live).renderer.fget(live).format_slide
        live.renderer.format_slide = lambda *a, **k: (n.append(1), orig_f(*a, **k))[1]
        t = QtCore.QElapsedTimer(); t.start(); bar.add_verse('C1', 0); ms = t.elapsed(); spin(300)
        check('verse added in front, same slide live', order(live) == 'C1 V1 C1 V1' and live.selected_row == 3 and cur(live) == 2 and js() == shown == 'Il coro' and bar.height() < 60, (order(live), live.selected_row, js(), f'{ms} ms'))
        check('nothing rendered again', not n, len(n))
        check('same order in the preview and in that service entry only', order(prev) == 'C1 V1 C1 V1' and [len(i.slides) for i in entries()] == [6, 5], [len(i.slides) for i in entries()])
        check('song unchanged', mgr.get_object(Song, sid).verse_order == 'v1 c1 v1')
        mw.grab().save(f'{out}/bars.png')
        bar.remove_verse(2); spin(500); gone = (order(live), js(), live.selected_row); bar.add_verse('C1', 2); spin(300); live.on_verse_clicked(2); spin(200)
        check('removing the verse which is shown goes on to the next one', gone[0] == 'C1 V1 V1' and gone[1] == 'Prima strofa' and gone[2] == 3 and order(live) == 'C1 V1 C1 V1', (gone, order(live)))
        bar.save_requested.emit(); spin(300)
        check('saved in the song', mgr.get_object(Song, sid).verse_order == 'c1 v1 c1 v1' and all(len(i.slides) == 6 and not i.verse_order for i in entries()) and not live.edited_bar.isVisible(), [len(i.slides) for i in entries()])
        bar.remove_verse(3); bar.reset_requested.emit(); spin(300)
        check('back to the order of the song', order(live) == 'C1 V1 C1 V1' and bar.menu_button.isHidden(), order(live))
        mw.settings.setValue('songs/verse order bar', 'preview'); r.execute('songs_config_updated')
        check('setting', not live.verse_bar.isVisible() and prev.verse_bar.isVisible())
        path = root / 'x.osz'; svc.set_file_name(path); bar.add_verse('C1', 0); prev.verse_bar.add_verse('V1', 0); svc.save_file() ; svc.new_file(); svc.load_file(path); spin(800)
        check('order kept in the service file', entries() and [d['verse'] for d in entries()[0].slides][:2] == ['V1', 'V1'] and entries()[0].verse_order[0] == 'V1' and 'V1' in entries()[0].available_verses, [d['verse'] for d in entries()[0].slides])
    except Exception:
        traceback.print_exc(); fails.append('exception')
    print('RESULT', 'FAILED ' + str(fails) if fails else 'ALL PASSED', flush=True)
    os._exit(bool(fails))
orig = appmod.OpenLP.exec
def patched(self):
    QtCore.QTimer.singleShot(1500, scenario); return orig(self)
appmod.OpenLP.exec = patched
sys.argv = ['openlp', '-p', '-P', str(root), '-w', '-e']
appmod.main()
