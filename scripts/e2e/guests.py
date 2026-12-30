# flake8: noqa
"""End to end check of the page of the guests. The language packages have to be in the folder of the third argument in the real application, offscreen and with throw-away data. Usage: e2e.py <repo> <outdir>"""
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
        from PySide6 import QtWebEngineWidgets, QtWebEngineCore
        import urllib.request, urllib.error, socket as sock
        from openlp.core.lib import translation as tr
        from openlp.core.ui.guestform import show_guest_form
        tr.get_packages_path = lambda: Path(sys_models)
        guests = r.get('guest_manager'); manager = r.get('translation_manager'); s = mw.settings
        s.setValue('translation/source', 'it'); s.setValue('guests/port', 4419); s.setValue('translation/languages', ['en', 'es', 'de', 'fr'])
        def wait(test, seconds=25):
            t = QtCore.QElapsedTimer(); t.start()
            while not test() and t.elapsed() < seconds * 1000: spin(30)
            return t.elapsed()
        def is_open():
            with sock.socket() as c: return c.connect_ex(('127.0.0.1', 4419)) == 0
        check('off by default: nothing listens', not s.value('guests/enabled') and not is_open() and not guests.worker)
        form = show_guest_form(); spin(200); form.enabled_check_box.click(); wait(lambda: guests.is_running); spin(200)
        check('switched on', is_open() and form.link_widget.isVisible() and form.address_combo_box.currentText().endswith(':4419/'), form.languages_label.text())
        # German is ticked too, but has no package. Italian is there for the songs in other languages.
        expected = ['en', 'es'] + [code for code, pair in (('fr', 'en-fr'), ('it', 'en-it')) if (Path(sys_models) / pair).is_dir()]
        check('only languages with a package', guests.languages == expected and not (Path(sys_models) / 'en-de').exists(), guests.languages)
        targets = [code for code in expected if code != 'it']
        view = lambda lang: None
        class Phone:
            def __init__(self, lang):
                self.profile = QtWebEngineCore.QWebEngineProfile(); self.profile.setHttpAcceptLanguage(lang)
                self.v = QtWebEngineWidgets.QWebEngineView(self.profile); self.v.resize(390, 780); self.v.show(); self.v.load(QtCore.QUrl('http://127.0.0.1:4419/'))
            def js(self, code):
                got = []; self.v.page().runJavaScript(code, got.append); wait(lambda: got, 5); return got[0] if got else None
            def words(self): return self.js("[document.querySelector('#words').innerText.trim(), document.querySelector('#note').textContent].join('|')")
        en, it = Phone('en-GB'), Phone('it-IT'); wait(lambda: sum(guests.guests.values()) == 2); spin(300)
        check('the page waits', it.words() == '|Il testo apparirà qui', (it.words(), en.words()))
        songs.on_search_text_button_clicked(); songs.add_to_service_remote([songs.create_item_from_id(sid), True])
        ms = wait(lambda: all(manager.get_translations([['Il coro']], c) for c in targets), 40)
        check('translated when added to the service', ms < 40000, f'{ms} ms for {len(targets)} languages')
        live.add_service_manager_item(svc.service_items[0]['service_item'], 1); t = QtCore.QElapsedTimer(); t.start(); wait(lambda: 'rock' in (en.words() or ''), 5)
        check('live verse in English', 'rock on which I will stand' in en.words() and 'Canter' not in en.words(), (en.words(), f'{t.elapsed()} ms'))
        check('Italian phone sees the original', it.words().startswith('Canterò'), it.words())
        it.js("get('language').value='es'; get('language').onchange({target: get('language')}); get('both').click()"); spin(600)
        check('changed to Spanish, with the original', 'roca' in it.words() and 'Canterò' in it.js("document.querySelector('#original:not([hidden])').innerText"), it.words())
        check('guests counted by language', dict(guests.guests) == {'en': 1, 'es': 1}, form.state_label.text())
        it.v.grab().save(f'{out}/guest_phone.png'); form.grab().save(f'{out}/guest_form.png')
        live.on_blank_display(); spin(400); check('hidden when the screen is blank', en.words().startswith('|'), en.words()); live.set_hide_mode(None); spin(400); check('and back', 'rock' in en.words())
        def get(path, headers={}):
            got = {}
            def run():
                try: got['r'] = urllib.request.urlopen(urllib.request.Request('http://127.0.0.1:4419' + path, headers=headers), timeout=5).status
                except urllib.error.HTTPError as e: got['r'] = e.code
                except Exception as e: got['r'] = repr(e)
            import threading; th = threading.Thread(target=run); th.start(); wait(lambda: 'r' in got, 8); return got.get('r')
        paths = ['/api/v2/core/system', '/api/v2/controller/live-items', '/song-editor', '/../index.html', '/stage', '/ws']
        check('nothing of the remote is there', [get(p) for p in paths] == [404] * len(paths), [get(p) for p in paths])
        row = live.selected_row; en.js("socket.send('x'.repeat(5000))"); spin(700); check('a bad message changes nothing', live.selected_row == row and guests.is_running)
        spin(4000); check('and the phone connects again', 'rock' in en.words(), en.words())
        form.enabled_check_box.click(); wait(lambda: not is_open()); check('switched off: nothing listens', not is_open() and guests.worker is None)
        spin(200); check('the phone tells it', 'Connecting' in en.words(), en.words())
        form.enabled_check_box.click(); wait(lambda: guests.is_running); wait(lambda: sum(guests.guests.values()) == 2, 10); check('on again, the phones come back', sum(guests.guests.values()) == 2, dict(guests.guests))
        form.enabled_check_box.click(); wait(lambda: not is_open()); spin(200)
        with sock.socket() as busy:
            busy.bind(('0.0.0.0', 4419)); busy.listen(); form.enabled_check_box.click(); wait(lambda: guests.error, 5)
            check('busy port is told', bool(guests.error) and form.state_label.isVisible(), form.state_label.text())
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
