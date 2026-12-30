# flake8: noqa
"""End to end check of the backups, which starts OpenLP three times in the real application, offscreen and with throw-away data. Usage: e2e.py <repo> <outdir>"""
import faulthandler, os, sys, tempfile, traceback
repo, out = sys.argv[1], sys.argv[2]
if len(sys.argv) < 4:
    import subprocess
    root = tempfile.mkdtemp(prefix='openlp_e2e_')
    sys.exit(any(subprocess.call([sys.executable, __file__, repo, out, name, root]) for name in ('first', 'second', 'third')))
stage = sys.argv[3]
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
root = Path(sys.argv[4]) if len(sys.argv) > 4 else Path(tempfile.mkdtemp(prefix='openlp_e2e_')); (root / 'Data').mkdir(exist_ok=True)
Settings.setDefaultFormat(Settings.IniFormat); Settings.set_filename(root / 'Data' / 'OpenLP.ini')
QtCore.QCoreApplication.setApplicationName('OpenLPPortable')
s = Settings()
for k, v in {'core/has run wizard': True, 'core/update check': False, 'api/update check': False, 'core/show splash': False, 'core/tour version': 99,
             'core/application version': get_version()['version'], 'songs/status': PluginStatus.Active, 'custom/status': PluginStatus.Active, 'core/auto unblank': True, 'advanced/enable exit confirmation': False, 'api/port': 4416, 'api/websocket port': 4417}.items():
    s.setValue(k, v)
s.setValue('settings/version', 4)
s.sync(); del s
def _box(*a, **k): raise RuntimeError(f'unexpected message box: {a[1:3]}')
for n in ('information', 'warning', 'critical', 'question'): setattr(QtWidgets.QMessageBox, n, staticmethod(_box))
appmod.is_win = lambda: False
# Do not touch an OpenLP which the user is running
from openlp.core import server as servermod
messages = []
QtWidgets.QMessageBox.information = staticmethod(lambda *a, **k: messages.append(a[2]))
t0 = QtCore.QElapsedTimer()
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
        from openlp.plugins.songs.lib.db import Song
        from openlp.core.ui.backupform import BackupForm
        from openlp.core.lib import backup
        r = Registry(); mw = r.get('main_window'); songs = r.get('songs'); mgr = songs.plugin.manager
        folder = backup.get_backup_folder(mw.settings)
        titles = lambda: [i.title for i in mgr.get_all_objects(Song)]
        if stage == 'first':
            check('folder', folder.parent == root, folder)
            mgr.save_object(Song(title='Prima', lyrics='<song/>', search_title='', search_lyrics='', verse_order=''))
            mw.on_tools_backup_clicked = None; form = BackupForm(mw); form.load(); form.create_button.click()
            check('made by hand', form.backup_list.topLevelItemCount() == 1); form.show(); spin(300); form.grab().save(f'{out}/backup.png')
            mgr.save_object(Song(title='Seconda', lyrics='<song/>', search_title='', search_lyrics='', verse_order=''))
            QtWidgets.QMessageBox.question = staticmethod(lambda *a, **k: QtWidgets.QMessageBox.StandardButton.Yes)
            form.backup_list.topLevelItem(0).setSelected(True); form.restore_button.click(); return
        if stage == 'second':
            check('restored', titles() == ['Prima'] and len(messages) == 1, (titles(), messages))
            check('data saved before', [b.kind for b in backup.list_backups(folder)] == ['restore', 'manual'])
            t0.start(); mw.close(); return
        check('automatic backup on closing', [b.kind for b in backup.list_backups(folder)] == ['auto', 'restore', 'manual'], [(b.kind, b.size) for b in backup.list_backups(folder)])
    except Exception:
        traceback.print_exc(); fails.append('exception')
    print('RESULT', 'FAILED ' + str(fails) if fails else 'ALL PASSED', flush=True)
    os._exit(bool(fails))
orig = appmod.OpenLP.exec
def patched(self):
    QtCore.QTimer.singleShot(1500, scenario); return orig(self)
appmod.OpenLP.exec = patched
sys.argv = ['openlp', '-p', '-P', str(root), '-w', '-e']
try:
    appmod.main()
except Exception:
    traceback.print_exc(); print('RESULT FAILED to start'); os._exit(1)
finally:
    if t0.isValid(): print('closed in', t0.elapsed(), 'ms')
