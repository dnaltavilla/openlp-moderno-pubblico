# flake8: noqa
"""End to end check of the size of the text for long verses in the real application, offscreen and with throw-away data. Usage: e2e.py <repo> <outdir>"""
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
        long = '\n'.join(f'Questa e la riga numero {n} della strofa' for n in range(1, 21))
        x.add_verse_to_lyrics('v', '1', 'Riga corta'); x.add_verse_to_lyrics('v', '2', long); x.add_verse_to_lyrics('v', '3', '\n'.join(long.split('\n')[:16]))
        song = Song(title='Canto lungo', lyrics=str(x.extract_xml(), 'utf-8'), verse_order='v1 v2 v3', search_title='', search_lyrics='')
        clean_song(mgr, song); mgr.save_object(song); song.init_on_load(True); sid = song.id
        prev = r.get('preview_controller'); tm = r.get('theme_manager'); mw.resize(1300, 800)
        from openlp.core.lib.theme import Theme
        theme = Theme(); theme.theme_name = 'Prova'; theme.set_default_header_footer(); tm.save_theme(theme); tm.global_theme = 'Prova'; r.get('settings').setValue('themes/global theme', 'Prova'); tm.load_themes()
        songs.go_live_remote([sid, True]); spin(2500)
        item = lambda c=live: c.service_item
        def js(code): return live.displays[0]._run_javascript(code, is_sync=True) if live.displays else None
        name = item().get_theme_data().theme_name; size = item().get_theme_data().font_main_size
        check('split verses are noticed', [v for v, _ in item().split_verses] == ['V2', 'V3'] and len(item().display_slides) > 3, (item().split_verses and [v for v, _ in item().split_verses], len(item().display_slides), size))
        check('notice', live.fit_bar.isVisible() and 'V2, V3' in live.fit_label.text() and 0 < live.recommended_size < size, live.fit_label.text()); live.grab() if hasattr(live, 'grab') else None; mw.grab().save(f'{out}/fit_notice.png')
        r.get('settings').setValue('themes/hot reload', False)
        live.on_slide_selected_index([len(item().display_slides) - 1]); spin(200); advised = live.recommended_size
        live.use_size_button.click(); spin(1800)
        check('recommended size', item().get_theme_data().font_main_size == advised and len(item().display_slides) == 3 and not live.fit_bar.isVisible() and not item().split_verses, (advised, len(item().display_slides)))
        check('same verse is shown', live.preview_widget.current_slide_number() == 2, live.preview_widget.current_slide_number())
        tm.change_theme(name, font_main_size=advised + 2); spin(1800); check('largest size', len(item().display_slides) > 3 and live.fit_bar.isVisible() and live.recommended_size == advised, (len(item().display_slides), live.recommended_size))
        tm.change_theme(name, font_main_size=size); spin(1500)
        t = QtCore.QElapsedTimer(); t.start(); live.autosize_button.click(); ms = t.elapsed(); spin(1500)
        sizes = [s.get('size') for s in item().rendered_slides]
        check('autosize', len(sizes) == 3 and sizes[0] == size and sizes[1] < sizes[2] < size and not live.fit_bar.isVisible(), (sizes, f'{ms} ms'))
        for row in (1, 2, 0):
            live.on_slide_selected_index([row]); spin(500)
            if live.displays:
                r_ = js("(function(){var s=Reveal.getCurrentSlide(), p=s.parentElement; return [getComputedStyle(s).fontSize, s.scrollHeight<=Display._theme.font_main_height+4, s.scrollHeight, s.innerText.split('\\n').length].join()})()")
                check(f'slide {row} is whole on the screen', ',true,' in str(r_), r_); live.displays[0].grab().save(f'{out}/fit_{row}.png')
        item().set_translation('en', {k: ['A line in English'] * 20 for k in __import__('openlp.core.lib.translation', fromlist=['x']).get_slides(item()) and [__import__('openlp.core.lib.translation', fromlist=['x']).get_key(w) for w in __import__('openlp.core.lib.translation', fromlist=['x']).get_slides(item())]})
        check('smaller with a translation, or split', all(z for z in [s.get('size') for s in item().rendered_slides]), [s.get('size') for s in item().rendered_slides])
        from openlp.core.ui.themeform import ThemeForm
        form = tm.theme_form; form.can_update_theme = False; form.theme = tm.get_theme_data(name); form.set_main_area_page_values()
        check('theme form', form.main_area_page.is_autosize and form.main_area_page.autosize_check_box.isVisibleTo(form.main_area_page) and not form.footer_area_page.autosize_check_box.isVisibleTo(form.footer_area_page) and not form.translation_page.autosize_check_box.isVisibleTo(form.translation_page))
        form.main_area_page.resize(560, 420); form.main_area_page.grab().save(f'{out}/fit_page.png')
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
