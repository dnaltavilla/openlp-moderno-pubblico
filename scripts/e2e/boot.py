# flake8: noqa
"""Start the real application offscreen with throw-away data, then run scenario(check, spin, root)."""
import faulthandler, os, sys, tempfile, traceback
# Checks which run at the same time each get their own port
PORT = int(os.environ.get('OPENLP_E2E_PORT', 4416))
def run(repo, scenario, settings=None, timeout=60, web=False, qpa='offscreen'):
    sys.path.insert(0, repo)
    faulthandler.dump_traceback_later(timeout, exit=True)
    os.environ['QT_QPA_PLATFORM'] = qpa
    os.environ.setdefault('QTWEBENGINE_CHROMIUM_FLAGS', '--disable-gpu')
    from pathlib import Path
    from PySide6 import QtCore, QtWidgets
    import openlp.core.app as appmod
    from openlp.core.common.settings import Settings
    from openlp.core.common.enum import PluginStatus
    from openlp.core.version import get_version
    root = Path(tempfile.mkdtemp(prefix='openlp_e2e_')); (root / 'Data').mkdir()
    Settings.setDefaultFormat(Settings.IniFormat); Settings.set_filename(root / 'Data' / 'OpenLP.ini')
    QtCore.QCoreApplication.setApplicationName('OpenLPPortable')
    s = Settings()
    v = {'core/has run wizard': True, 'core/update check': False, 'api/update check': False, 'core/show splash': False, 'core/tour version': 99,
         'api/port': PORT, 'api/websocket port': PORT + 1, 'core/application version': get_version()['version'], 'songs/status': PluginStatus.Active, 'images/status': PluginStatus.Active,
         'bibles/status': PluginStatus.Active, 'media/status': PluginStatus.Active}
    v.update(settings or {})
    for k, val in v.items(): s.setValue(k, val)
    s.setValue('settings/version', 4); s.sync(); del s
    def _box(*a, **k): raise RuntimeError(f'unexpected message box: {a[1:3]}')
    for n in ('information', 'warning', 'critical', 'question'): setattr(QtWidgets.QMessageBox, n, staticmethod(_box))
    appmod.is_win = lambda: False
    import openlp.core.server as srv; srv.Server.is_another_instance_running = lambda self: False
    # Do not touch an OpenLP which the user is running
    _init = srv.Server.__init__
    def _own_init(self): _init(self); self.id = f'OpenLPe2e{os.getpid()}'
    srv.Server.__init__ = _own_init
    # The browser of OpenLP keeps the logins of the user there
    from openlp.core.common.applocation import AppLocation
    _directory = AppLocation.get_directory
    AppLocation.get_directory = staticmethod(lambda kind=1: root / 'Cache' if kind == AppLocation.CacheDir else _directory(kind))
    # It uses the same timer as the limit of this script
    from openlp.core.common.freezes import FreezeRecorder
    FreezeRecorder.start = FreezeRecorder.stop = lambda *args: None
    fails = []
    def check(name, ok, info=''):
        print('PASS' if ok else 'FAIL', name, '' if ok else info, flush=True); ok or fails.append(name)
    def spin(ms):
        loop = QtCore.QEventLoop(); QtCore.QTimer.singleShot(ms, loop.quit); loop.exec()
    def go():
        try: scenario(check, spin, root)
        except Exception: traceback.print_exc(); fails.append('exception')
        print('RESULT', 'FAILED ' + str(fails) if fails else 'ALL PASSED', flush=True); os._exit(bool(fails))
    orig = appmod.OpenLP.exec
    def patched(self): QtCore.QTimer.singleShot(1500, go); return orig(self)
    appmod.OpenLP.exec = patched
    sys.argv = ['openlp', '-p', '-P', str(root), '-e'] + ([] if web else ['-w'])
    appmod.main()
