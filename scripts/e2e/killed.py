# flake8: noqa
"""killed.py <repo>: the panels are where they were after OpenLP was ended by force"""
import sys, os, subprocess, time; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import boot; REPO, IS_CHILD = os.path.abspath(sys.argv[1]), len(sys.argv) > 2
def scenario(check, spin, root):
    from PySide6 import QtCore; from openlp.core.common.registry import Registry; import openlp.core.ui.mainwindow as mw
    w = Registry().get('main_window'); w.resize(1300, 800); spin(300); docks = {'theme': w.theme_manager_dock, 'service': w.service_manager_dock, 'library': w.media_manager_dock}
    if IS_CHILD:
        # This one is ended while it is used
        w.addDockWidget(QtCore.Qt.DockWidgetArea.LeftDockWidgetArea, docks['theme']); w.removeDockWidget(docks['library']); w.addDockWidget(QtCore.Qt.DockWidgetArea.RightDockWidgetArea, docks['library']); docks['library'].show(); spin(300); w.save_layout()
        s = Registry().get('settings'); s.sync(); print('STATE', bytes(s.value('user interface/main window state').toBase64()).decode(), flush=True); print('PLACE', [int(w.dockWidgetArea(d).value) for d in docks.values()], flush=True); time.sleep(60)
    out = []; p = subprocess.Popen([sys.executable, os.path.abspath(__file__), REPO, 'child'], stdout=subprocess.PIPE, text=True, env={**os.environ, 'OPENLP_E2E_PORT': str(boot.PORT + 5)})
    for line in p.stdout:
        out.append(line)
        if line.startswith('PLACE'): break
    p.kill(); state = next(l for l in out if l.startswith('STATE')).split()[1]; place = eval(out[-1][6:]); now = lambda: [int(w.dockWidgetArea(d).value) for d in docks.values()]
    check('the places were not the usual ones', now() != place, place); Registry().get('settings').setValue('user interface/main window state', QtCore.QByteArray.fromBase64(state.encode())); w.load_settings(); spin(300); check('the places are back', now() == place, (now(), place))
boot.run(REPO, scenario, timeout=90)
