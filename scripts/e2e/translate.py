# flake8: noqa
"""End to end check of the translation. The language packages have to be in the folder of the third argument in the real application, offscreen and with throw-away data. Usage: e2e.py <repo> <outdir>"""
import faulthandler, os, sys, tempfile, traceback
repo, out, sys_models = sys.argv[1:4]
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
        x.add_verse_to_lyrics('v', '1', 'Signore, tu sei la mia luce,\n[--}{--]\nCanterò per sempre la tua bontà,\nla roccia su cui io starò'); x.add_verse_to_lyrics('c', '1', 'Il coro')
        song = Song(title='Canto di prova', lyrics=str(x.extract_xml(), 'utf-8'), verse_order='v1 c1 v1', search_title='', search_lyrics='')
        clean_song(mgr, song); mgr.save_object(song); song.init_on_load(True); sid = song.id
        for i in (2, 3):
            x = SongXML(); x.add_verse_to_lyrics('v', '1', f'Testo {i}'); other = Song(title=f'Canto {i}', lyrics=str(x.extract_xml(), 'utf-8'), verse_order='', search_title='', search_lyrics='')
            clean_song(mgr, other); mgr.save_object(other); other.init_on_load(True)
        prev = r.get('preview_controller'); B = QtWidgets.QMessageBox.StandardButton
        texts = lambda c: [d['text'] for d in c.service_item.display_slides]
        click = QtTest.QTest.mouseClick; L = QtCore.Qt.MouseButton.LeftButton
        songs.go_live_remote([sid, True]); spin(1200)
        def js(code): 
            value = live.displays[0]._run_javascript(code, is_sync=True); return value if hasattr(value, 'toVariant') else value
        shown = lambda: js("Reveal.getCurrentSlide().innerText.trim()")
        from openlp.core.lib import translation as tr
        from openlp.core.ui.translationform import TranslationForm
        tr.get_packages_path = lambda: Path(sys_models)
        manager = r.get('translation_manager'); mw.settings.setValue('translation/source', 'it')
        def wait(test, seconds=25):
            t = QtCore.QElapsedTimer(); t.start()
            while not test() and t.elapsed() < seconds * 1000: spin(30)
            return t.elapsed()
        songs.on_search_text_button_clicked()
        songs.add_to_service_remote([songs.create_item_from_id(sid), True]); spin(150)
        entry = lambda: svc.service_items[0]['service_item']
        mw.resize(1300, 760); mw.show(); live.add_service_manager_item(entry(), 1); prev.add_service_manager_item(entry(), 0); spin(600)
        before = len(live.service_item.display_slides)
        check('button', live.translate_button.isVisible() and not live.translate_button.isChecked())
        live.translate_item('en'); check('live goes on in the meantime', manager.current_job is not None and live.selected_row == 1)
        ms = wait(lambda: live.service_item.translation_language == 'en')
        spin(300)
        check('translated, slide by slide', live.selected_row == 1 and 'rock on which I will stand' in shown() and shown().startswith('Canterò'), (repr(shown()), f'{ms} ms'))
        check('same in the service and in the preview', entry().translation_language == 'en' and prev.service_item.translation_language == 'en')
        mw.grab().save(f'{out}/tr1.png')
        t = QtCore.QElapsedTimer(); t.start(); live.translate_button.click(); hidden = shown(); ms = t.elapsed()
        check('hidden at once', 'rock' not in hidden and hidden.startswith('Canterò') and hidden.count('\n') == 1, (repr(hidden), f'{ms} ms')); check('button is off', not live.translate_button.isChecked()); live.translate_button.click(); check('and back', 'rock' in shown() and live.translate_button.isChecked())
        form = TranslationForm(tr.get_slides(live.service_item), 'en', mw); form.show(); spin(200); form.grab().save(f'{out}/tr_form.png'); form.close()
        live.on_correct_translation(); form = [w for w in QtWidgets.QApplication.topLevelWidgets() if isinstance(w, TranslationForm) and w.isVisible()][0]
        n = [i for i, l in enumerate(form.slides) if l[0].startswith('Canterò')][0]; form.edits[n].setPlainText('Mine 1\nMine 2\nMine 3'); form.accept(); spin(300)
        check('corrected by hand', 'Mine 1\nMine 2\nMine 3' in shown(), repr(shown()))
        check('button is on in the preview', prev.translate_button.isChecked()); prev.translate_button.click(); spin(100); check('off in the preview', not prev.translate_button.isChecked())
        check('removing it in the preview leaves live alone', 'Mine 1' in shown() and live.edited_bar.isVisible() and not prev.service_item.has_visible_translation())
        prev.translate_button.click(); spin(200); check('used again without translating', prev.service_item.translation_language == 'en' and manager.current_job is None)
        live.show_edited_bar(None)
        theme = live.service_item.get_theme_data(); 
        r.get('theme_manager'); from openlp.core.lib.serviceitem import ServiceItem
        theme.font_translation_below_line = True; theme.font_translation_override = True; theme.font_translation_color = '#ffcc00'; theme.font_translation_size = 30; theme.font_translation_italics = False
        ServiceItem.get_theme_data = lambda self, level=None: theme
        live.service_item._clear_slides_cache(); live._process_item(live.service_item, 1); spin(500)
        check('theme: below every line, own font', shown().split('\n')[1] == 'Mine 1' and js("getComputedStyle(document.querySelector('.present .translation')).color") == 'rgb(255, 204, 0)', (repr(shown()), js("getComputedStyle(document.querySelector('.present .translation')).fontSize")))
        mw.grab().save(f'{out}/tr2.png')
        path = root / 'x.osz'; svc.set_file_name(path); svc.save_file(); svc.new_file(); svc.load_file(path); spin(500)
        check('kept in the service file', entry().translation_language == 'en' and 'Mine 1' in entry().display_slides[1]['translation'])
        from openlp.core.ui.translationtab import TranslationTab
        form = r.get('settings_form'); form.translation_tab.load(); w = form.translation_tab; w.resize(640, 560); w.grab().save(f'{out}/tr_tab.png')
        from openlp.core.ui.themeform import ThemeForm
        tf = r.get('theme_manager').theme_form; tf.theme = theme; tf.set_translation_page_values(); tf.translation_page.resize(640, 480); tf.translation_page.grab().save(f'{out}/tr_theme.png')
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
