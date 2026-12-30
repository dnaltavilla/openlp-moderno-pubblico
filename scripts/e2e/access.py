# flake8: noqa
"""access.py <repo> [folder for pictures]: a phone without a code or a password asks to be let in, and the user of the computer decides. Then the remote with the verses in parts"""
import sys; ARGS = list(sys.argv); sys.path.insert(0, __file__.replace('\\', '/').rsplit('/', 1)[0]); import boot
OUT = ARGS[2] if len(ARGS) > 2 else None; U = 'http://127.0.0.1:4390'
def scenario(check, spin, root):
    from PySide6 import QtCore, QtWidgets, QtWebEngineCore, QtWebEngineWidgets
    from openlp.core.api import access
    from openlp.core.api.devices import get_devices
    from openlp.core.common.registry import Registry
    from openlp.core.lib.serviceitem import ItemCapabilities, ServiceItem
    from openlp.core.ui import notices
    notices.is_in_the_way = lambda: False; r = Registry(); live = r.get('live_controller'); item = ServiceItem(r.get('songs').plugin); item.title = 'Canto di prova'; item.add_icon(); item.add_capability(ItemCapabilities.CanSoftBreak)
    for tag, t in (('V1', 'Prima riga\nSeconda riga\nTerza riga\nQuarta riga'), ('C1', 'Alleluia\nAlleluia'), ('V2', 'Uno\nDue\nTre\nQuattro\nCinque')): item.add_from_text(t, tag)
    live.set_text_parts('themes/lines per slide', 2); live.add_service_item(item); spin(1200)
    class Phone:
        def __init__(self, path, name):
            self.view = QtWebEngineWidgets.QWebEngineView(); p = QtWebEngineCore.QWebEngineProfile(name, self.view); p.setHttpAcceptLanguage('it'); p.setHttpUserAgent(f'Mozilla/5.0 (Linux; Android 14; wv) Chrome/143 OpenLPDevice/{name}'); s = QtWebEngineCore.QWebEngineScript(); s.setWorldId(0); s.setInjectionPoint(QtWebEngineCore.QWebEngineScript.InjectionPoint.DocumentCreation)
            s.setSourceCode("Object.defineProperty(navigator, 'languages', {get: () => ['it']}); Object.defineProperty(navigator, 'language', {get: () => 'it'});"); p.scripts().insert(s); self.page = QtWebEngineCore.QWebEnginePage(p, self.view); self.view.setPage(self.page); self.view.resize(400, 780); self.view.show(); self.page.load(QtCore.QUrl(U + path)); self.until("document.readyState === 'complete' && Boolean(window.openlpLogin)", 15000); spin(500)
        def js(self, code):
            res = []; self.page.runJavaScript(code, 0, res.append); n = 0
            while not res and n < 300: spin(10); n += 1
            return res[0] if res else None
        text = lambda self: self.js("document.getElementById('ask').innerText") or ''
        def until(self, code, ms=6000):
            for _ in range(ms // 50):
                if self.js(code): return True
                spin(50)
            return False
        def shot(self, name):
            if OUT: spin(250); self.view.grab().save(f'{OUT}/{name}.png')
        press = lambda self: self.js("document.querySelector('.ask-access').click(); 1")
    def form():
        for _ in range(60):
            found = [w for w in QtWidgets.QApplication.topLevelWidgets() if isinstance(w, notices.AccessRequestForm) and w.isVisible()]
            if found: return found[0]
            spin(50)
    a = Phone('/', 'Tablet'); a.js("document.getElementById('login-open').click(); 1"); spin(200); a.shot('access_login'); a.press(); f = form(); check('the computer asks', f is not None and f.name_edit.text() == 'Tablet'); check('both show the same number', f.number_label.text() in a.text() and a.js("document.getElementById('ask').innerText.includes('questo numero')"), a.text()); a.shot('access_wait')
    if OUT: f.grab().save(f'{OUT}/access_form.png')
    check('nobody is in yet', not get_devices() and not a.js("openlpLogin.get()")); f.name_edit.setText('Tablet del coro'); f.allow_button.click()
    check('let in', a.until("openlpLogin.get() && !document.getElementById('login').open") and [d['name'] for d in get_devices()] == ['Tablet del coro'], get_devices()); spin(300); check('no other question', not any(isinstance(w, notices.DeviceNameForm) and w.isVisible() for w in QtWidgets.QApplication.topLevelWidgets()))
    a.js("document.querySelector('nav [data-view=live]').click(); 1"); check('verses in parts', a.until("document.querySelectorAll('.slide.part').length === 5 && document.querySelectorAll('.slide.follows').length === 3")); a.js("document.querySelectorAll('.slide')[1].click(); 1"); check('it works', a.until("document.querySelectorAll('.slide')[1].getAttribute('aria-current') === 'true'") and live.preview_widget.current_slide_number() == 1); a.shot('access_parts')
    b = Phone('/presenter', 'Telefono'); b.press(); f = form(); b.shot('access_presenter'); f.refuse_button.click(); check('refused', b.until("document.getElementById('ask').innerText.includes('rifiutato')") and not b.js("openlpLogin.get()") and len(get_devices()) == 1, b.text()); b.press(); spin(600); check('not again at once', 'Attendere un minuto' in b.text(), b.text())
    access.clear(); b.press(); f = form(); [x.click() for x in [f.allow_button]]; check('presenter let in', b.until("openlpLogin.get() && document.getElementById('login').hidden"), b.text())
    c = Phone('/song-editor', 'Altro'); c.press(); f = form(); c.js("[...document.querySelectorAll('#ask button')].pop().click(); 1"); spin(1500); check('cancelled: the window goes away', not f.isVisible() if __import__('shiboken6').isValid(f) else True); c.press(); f = form(); f.allow_button.click(); check('editor let in', c.until("openlpLogin.get() && document.getElementById('login').hidden"), c.text())
    s = Phone('/stage', 'Palco'); s.view.resize(900, 560); spin(600); s.shot('access_stage')
    r.get('settings').setValue('api/access requests', False); d = Phone('/presenter', 'Nuovo'); d.press(); spin(600); check('switched off', 'non accetta richieste' in d.text(), d.text())
boot.run(ARGS[1], scenario, {'api/password': 'prova-e2e', 'api/port': 4390, 'api/websocket port': 4391, 'core/language': 'it', 'api/authentication enabled': True, 'core/display on monitor': True}, web=True, timeout=90)
