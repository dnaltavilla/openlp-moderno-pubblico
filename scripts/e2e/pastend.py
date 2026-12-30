# flake8: noqa
"""pastend.py <repo> <file.pptx with 3 slides>: who clicks in PowerPoint after the last slide ends the show, and PowerPoint does not ask to save the file"""
import sys, threading, requests; sys.path.insert(0, __file__.replace('\\','/').rsplit('/',1)[0]); ARGS = list(sys.argv); import boot
def scenario(check, spin, root):
    import gc, pywintypes, win32gui
    from PySide6 import QtCore
    from openlp.core.common.registry import Registry
    from openlp.plugins.presentations.lib.messagelistener import Controller
    r = Registry(); live = r.get('live_controller')
    U = 'http://127.0.0.1:4394'; r.get('settings').setValue('api/password', 'prova-e2e')
    def ask(method, path, **k):
        res = []; t = threading.Thread(target=lambda: res.append(requests.request(method, U + '/api/v2/' + path, timeout=60, **k))); t.start()
        while t.is_alive(): spin(10)
        return res[0]
    def until(f, ms=8000):
        t = QtCore.QDeadlineTimer(ms)
        while not t.hasExpired():
            if f(): return True
            spin(40)
        return False
    H = {'Authorization': ask('POST', 'core/login', json={'username': 'openlp', 'password': 'prova-e2e'}).json()['token']}
    r.get('main_window').tools_screen_share_item.trigger(); form = r.get('screen_share_form'); form.show_kind('file'); spin(200); form.office_button.isVisible() and form.office_button.click(); spin(300); form.close()
    a = ask('POST', 'presenter/', headers=H, files={'files': ('Prova.pptx', open(ARGS[2], 'rb'))}).json(); check('live', ask('POST', f'presenter/{a["id"]}/live', headers=H).status_code == 204)
    doc = next(c for c in gc.get_objects() if isinstance(c, Controller) and c.is_live and c.doc).doc; check('it runs', until(doc.is_active)); check('PowerPoint sees no changes', doc.is_saved())
    asked = lambda: [h for h in found() if win32gui.GetClassName(h) == 'NUIDialog' and win32gui.IsWindowVisible(h)]
    def found(): hs = []; win32gui.EnumWindows(lambda h, _: hs.append(h), None); return hs
    before = asked(); live.on_slide_selected_index([2]); until(lambda: doc.get_slide_number() == 3); spin(500)
    for _ in range(4):
        try: doc.get_view().Next()
        except (AttributeError, pywintypes.com_error): break
        spin(700)
    spin(2000); check('PowerPoint asks nothing', asked() == before, asked()); check('the show has ended', not doc.is_active())
    check('it can be shown again', until(lambda: (ask('POST', f'presenter/{a["id"]}/live', headers=H).status_code == 204))); check('   and runs', until(lambda: any(c.doc and c.doc.is_active() for c in gc.get_objects() if isinstance(c, Controller) and c.is_live)))
    r.get('plugin_manager').finalise_plugins()
boot.run(sys.argv[1], scenario, {'api/port': 4394, 'api/websocket port': 4395, 'core/display on monitor': True}, web=True, timeout=70)
