# flake8: noqa
"""End to end check of the editors which do not block the main window in the real application, offscreen and with throw-away data. Usage: e2e.py <repo> <outdir>"""
import faulthandler, os, sys, tempfile, traceback
repo, out = sys.argv[1], sys.argv[2]
sys.path.insert(0, repo)
faulthandler.dump_traceback_later(45, exit=True)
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
             'core/application version': get_version()['version'], 'songs/status': PluginStatus.Active, 'custom/status': PluginStatus.Active, 'core/auto unblank': True}.items():
    s.setValue(k, v)
s.setValue('settings/version', 4)
s.sync(); del s
def _box(*a, **k): raise RuntimeError(f'unexpected message box: {a[1:3]}')
for n in ('information', 'warning', 'critical', 'question'): setattr(QtWidgets.QMessageBox, n, staticmethod(_box))
appmod.is_win = lambda: False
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
        prev = r.get('preview_controller'); form = songs.edit_song_form; B = QtWidgets.QMessageBox.StandardButton
        texts = lambda c: [d['text'] for d in c.service_item.display_slides]
        click = QtTest.QTest.mouseClick; L = QtCore.Qt.MouseButton.LeftButton
        songs.go_live_remote([sid, True]); spin(1200)
        # 1: write a new song while the service goes on, also with the verse form open
        songs.on_new_click(); spin(300)
        check('the editor is open and does not block', form.isVisible() and QtWidgets.QApplication.activeModalWidget() is None)
        form.title_edit.setText('Canto nuovo'); seen = {}
        def in_verse_form():
            v = form.verse_form; seen['visible'] = v.isVisible(); v.verse_text_edit.setPlainText('Riga scritta')
            pw = live.preview_widget; pos = pw.visualItemRect(pw.item(2, 0)).center(); click(pw.viewport(), L, pos=pos)
            seen['row'] = pw.current_slide_number(); songs.go_live_remote([sid + 1, True]); seen['title'] = live.service_item.title
            form.save_draft(); seen['draft'] = form.load_draft(); form.grab().save(f'{out}/editor.png'); mw.grab().save(f'{out}/editor_main.png')
            click(v.button_box.button(QtWidgets.QDialogButtonBox.StandardButton.Ok), L)
        QtCore.QTimer.singleShot(500, in_verse_form); click(form.verse_add_button, L)
        check('slides and items change with the verse form open', seen.get('row') == 2 and seen.get('title') == 'Canto 2', {k: v for k, v in seen.items() if k != 'draft'})
        check('the draft has the open verse', (seen.get('draft') or {}).get('open_verse', {}).get('text') == 'Riga scritta')
        form.accept(); spin(300)
        new = mgr.get_object_filtered(Song, Song.title == 'Canto nuovo')
        check('saved without an author', new is not None and new.authors == [] and not form.isVisible())
        check('the draft is gone', form.load_draft() is None)
        # 2: change the live song with the editor
        songs.go_live_remote([sid, True]); spin(500); songs.on_remote_edit(sid); spin(200)
        form.verse_list_widget.item(1, 0).setText('Coro cambiato'); form.accept(); spin(300)
        check('live waits for the user', 'Il coro' in texts(live) and live.edited_bar.isVisible(), texts(live))
        mw.resize(1200, 760); spin(200); mw.grab().save(f'{out}/edited_bar.png')
        click(live.update_live_button, L); spin(300)
        check('live updated on request', 'Coro cambiato' in texts(live) and not live.edited_bar.isVisible(), texts(live))
        # 3: edit a verse in the preview
        songs.remote_song, songs.remote_triggered = sid, True; item = songs.build_service_item(remote=True); songs.remote_song, songs.remote_triggered = -1, None
        item.from_plugin = True; prev.add_service_item(item); spin(500); prev.preview_widget.change_slide(2); spin(100)
        prev.edit_verse_action.trigger(); spin(100); quick = prev.preview_widget.editor; quick.text_edit.setPlainText('Coro in anteprima'); click(quick.save_button, L); spin(300)
        check('preview updated', 'Coro in anteprima' in texts(prev), texts(prev))
        check('live not updated by the preview', 'Coro cambiato' in texts(live) and live.edited_bar.isVisible())
        mw.grab().save(f'{out}/preview.png')
        # 4: closing OpenLP with something unsaved, then recovering a draft
        songs.on_remote_edit(sid); form.title_edit.setText('Titolo a metà'); form.save_draft(); draft = form.draft_path.read_text(encoding='utf-8')
        QtWidgets.QMessageBox.question = staticmethod(lambda *a, **k: B.Cancel); mw.close()
        check('OpenLP stays open', mw.isVisible() and form.isVisible())
        QtWidgets.QMessageBox.question = staticmethod(lambda *a, **k: B.Discard); form.reject()
        form.draft_path.write_text(draft, encoding='utf-8'); QtWidgets.QMessageBox.question = staticmethod(lambda *a, **k: B.Yes); songs.recover_draft()
        check('draft recovered', form.isVisible() and form.title_edit.text() == 'Titolo a metà' and form.song.id == sid)
        form.saved_state = form.get_state(); form.reject()
        cust = r.get('custom'); cust.on_new_click(); cf = cust.edit_custom_form; cf.title_edit.setText('Avviso'); cf.slide_list_view.addItems(['Benvenuti']); cf.accept(); spin(200)
        check('custom slide saved', cust.list_view.count() == 1)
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
