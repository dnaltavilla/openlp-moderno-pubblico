# flake8: noqa
"""accesssettings.py <repo>: a device asks to be let in while the settings are open, or the settings are opened afterwards. The question can be answered with the mouse, and it stops nothing when the settings are closed"""
import sys; ARGS = list(sys.argv); sys.path.insert(0, __file__.replace('\\', '/').rsplit('/', 1)[0]); import boot
U = 'http://127.0.0.1:4390'
def scenario(check, spin, root):
    import threading, requests
    from PySide6 import QtCore, QtTest, QtWidgets
    from openlp.core.api import access
    from openlp.core.common.registry import Registry
    from openlp.core.ui import notices
    notices.is_in_the_way = lambda: False; r = Registry(); sf = r.get('settings_form'); mw = r.get('main_window'); mw.show(); App = QtWidgets.QApplication
    def form():
        for _ in range(60):
            found = [w for w in App.topLevelWidgets() if isinstance(w, notices.AccessRequestForm) and w.isVisible()]
            if found: return found[0]
            spin(50)
    def ask(n):
        access.clear(); res = []
        threading.Thread(target=lambda: res.append(requests.post(f'{U}/api/v2/core/access', headers={'User-Agent': 'Mozilla/5.0 (Linux; Android 14; Pixel 8) Chrome/143'}, timeout=5).text), daemon=True).start()
        f = form(); print('   asked', res); return f
    def click(window, button):
        """Like the mouse: a blocked window does not get it"""
        QtTest.QTest.mouseClick(window.windowHandle(), QtCore.Qt.MouseButton.LeftButton, pos=button.mapTo(window, button.rect().center())); spin(200)
    def closed(f):
        import shiboken6; return not shiboken6.isValid(f) or not f.isVisible()
    def settings(then):
        QtCore.QTimer.singleShot(700, lambda: (then(), sf.reject())); sf.exec()
    def first():
        f = ask(1); check('settings first: the question is there', f is not None); click(f, f.allow_button); check('allowed with the mouse', closed(f)); check('the settings are usable again', App.activeModalWidget() is sf, App.activeModalWidget())
    settings(first)
    f2 = ask(2); check('without settings nothing is stopped', App.activeModalWidget() is None)
    def second():
        check('settings afterwards: the question stays in front', App.activeModalWidget() is f2, App.activeModalWidget()); click(f2, f2.refuse_button); check('refused with the mouse', closed(f2))
    settings(second)
    def third():
        global f3; f3 = ask(3)
        sf.hide()
    settings(third); spin(300); check('settings closed: the question stays', f3.isVisible()); check('and stops nothing', App.activeModalWidget() is None); click(f3, f3.allow_button); check('allowed later', closed(f3))
boot.run(ARGS[1], scenario, {'api/password': 'prova-e2e', 'api/port': 4390, 'api/websocket port': 4391, 'core/language': 'it', 'api/authentication enabled': True, 'core/display on monitor': True}, web=True, timeout=50)
