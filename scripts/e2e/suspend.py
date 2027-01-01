# flake8: noqa
"""suspend.py <repo> [folder for pictures]: the access of a device is taken away and given back while it is used. Then the classic and the new remote, going back between the pages, and renaming a device"""
import sys; ARGS = list(sys.argv); sys.path.insert(0, __file__.replace('\\', '/').rsplit('/', 1)[0]); import boot
OUT = ARGS[2] if len(ARGS) > 2 else None; U = 'http://127.0.0.1:4390'
def scenario(check, spin, root):
    from PySide6 import QtCore, QtTest, QtWidgets, QtWebEngineCore, QtWebEngineWidgets
    from openlp.core.api.devices import find_device, get_devices, set_suspended, trust_device
    from openlp.core.api.devicelist import DevicesForm
    from openlp.core.common.applocation import AppLocation
    from openlp.core.common.registry import Registry
    from openlp.core.lib.serviceitem import ServiceItem
    r = Registry(); live = r.get('live_controller'); item = ServiceItem(r.get('songs').plugin); item.title = 'Canto di prova'; item.add_icon()
    for tag in ('V1', 'V2', 'V3'): item.add_from_text('Riga ' + tag, tag)
    live.add_service_item(item); spin(800)
    def wait(f, ms=8000):
        t = QtCore.QDeadlineTimer(ms)
        while not t.hasExpired():
            if f(): return True
            spin(50)
        return False
    class Phone:
        def __init__(self, path, name):
            self.view = QtWebEngineWidgets.QWebEngineView(); p = QtWebEngineCore.QWebEngineProfile(name, self.view); p.setHttpAcceptLanguage('it'); p.setHttpUserAgent(f'Mozilla/5.0 (Linux; Android 14; wv) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/143.0.0.0 Mobile Safari/537.36 OpenLPDevice/{name}'); s = QtWebEngineCore.QWebEngineScript(); s.setWorldId(0); s.setInjectionPoint(QtWebEngineCore.QWebEngineScript.InjectionPoint.DocumentCreation)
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
    a = Phone('/', 'Tablet'); token = trust_device('Tablet'); a.js(f"openlpLogin.set({token!r}, true); 1"); a.js('location.reload(); 1'); spin(1500)
    window = DevicesForm(); window.show(); tree = window.device_list.tree; check('the list shows it connected', wait(lambda: tree.topLevelItemCount() == 1 and 'Conness' in tree.topLevelItem(0).text(2) or 'Connected' in tree.topLevelItem(0).text(2)), [tree.topLevelItem(0).text(n) for n in range(3)])
    step = "fetch('/api/v2/controller/progress', {method: 'POST', headers: {'Content-Type': 'application/json', Authorization: openlpLogin.get()}, body: JSON.stringify({action: 'next'})}).then(r => window.answer = r.status); window.answer = 0; 1"
    def ask(): a.js(step); wait(lambda: a.js('window.answer')); return a.js('window.answer')
    row = live.selected_row; check('it controls', ask() == 204 and wait(lambda: live.selected_row == row + 1), live.selected_row)
    tree.topLevelItem(0).setSelected(True); window.device_list.suspend_button.click(); spin(3500); calm = lambda: not a.js("document.body.innerText.includes('sospeso')"); check('nothing is told before it wants something', calm(), a.js('document.body.innerText')); row = live.selected_row
    if OUT: window.grab().save(f'{OUT}/suspended_list.png')
    check('it still sees', a.js("document.body.innerText.includes('Canto di prova')"), a.js('document.body.innerText')); a.js('location.reload(); 1'); spin(1800); check('also after loading again', calm() and a.js("document.body.innerText.includes('Canto di prova')"), a.js('document.body.innerText'))
    box = "document.getElementById('suspended-box')"; check('it controls nothing, and is told why', ask() == 403 and live.selected_row == row and a.until(f"!!{box} && {box}.innerText.includes('sospeso')"), a.js('document.body.innerText')); a.shot('suspended_page')
    ask(); check('only once', a.js("document.querySelectorAll('#suspended-box').length") == 1); a.js(f"{box}.querySelector('button:last-of-type').click(); [...{box}.querySelectorAll('button')].at(-1).click(); 1"); check('closed', a.until(f'!{box}'))
    # It asks for the access again
    from openlp.core.ui.notices import AccessRequestForm
    ask(); a.until(f'!!{box}'); a.js(f"{box}.querySelector('.ask-access').click(); 1"); forms = lambda: [w for w in QtWidgets.QApplication.topLevelWidgets() if isinstance(w, AccessRequestForm) and w.isVisible()]; check('the computer is asked', wait(lambda: forms())); a.until(f"{box}.innerText.includes({forms()[0].number_label.text()!r})"); a.shot('suspended_wait'); forms()[0].allow_button.click()
    check('allowed again', a.until(f'!{box}', 9000), a.js('document.body.innerText')); check('it controls again with the same key', ask() == 204 and a.js('openlpLogin.get()') == token)
    # The computer allows it without being asked
    check('the list on the computer knows it', wait(lambda: 'usp' not in tree.topLevelItem(0).text(2) and 'osp' not in tree.topLevelItem(0).text(2), 6000), tree.topLevelItem(0).text(2)); tree.topLevelItem(0).setSelected(True); window.device_list.suspend_button.click(); spin(200); check('suspended again', ask() == 403 and a.until(f'!!{box}')); tree.topLevelItem(0).setSelected(True); window.device_list.suspend_button.click(); check('the window goes away by itself', a.until(f'!{box}', 9000)); check('and works', ask() == 204); a.shot('allowed_page')
    # The name is typed in a field which covers what is behind
    tree.editItem(tree.topLevelItem(0), 0); spin(150); editor = tree.findChild(QtWidgets.QLineEdit); editor.clear(); QtTest.QTest.keyClicks(editor, 'Tab'); spin(150)
    if OUT: window.grab().save(f'{OUT}/rename.png')
    editor.clear(); editor.resize(160, editor.height()); spin(100); picture = tree.viewport().grab(editor.geometry()).toImage(); colours = {picture.pixelColor(x, y).name() for x in range(picture.width() // 8, picture.width() - 3) for y in range(3, picture.height() - 3)}
    check('nothing behind the name', len(colours) == 1, colours); QtTest.QTest.keyClicks(editor, 'Tab'); QtTest.QTest.keyClick(editor, QtCore.Qt.Key.Key_Return); spin(200); check('renamed', [d['name'] for d in get_devices()] == ['Tab'], get_devices()); window.close()
    # Going back
    view = lambda: a.js('document.body.dataset.view')
    def tap(selector):
        # Like a finger: the browser only goes back to what the user has done
        x, y = __import__("json").loads(a.js(f"(() => {{ const b = document.querySelector({selector!r}).getBoundingClientRect(); return JSON.stringify([b.left + b.width / 2, b.top + b.height / 2]); }})()")); QtTest.QTest.mouseClick(a.view.focusProxy(), QtCore.Qt.MouseButton.LeftButton, pos=QtCore.QPoint(int(x), int(y))); spin(400)
    back = lambda: (a.page.history().back(), spin(300)); go = lambda name: tap(f'nav [data-view={name}]')
    a.view.resize(420, 800); spin(300); names = ['search', 'more']; go(names[0]); go(names[1]); check('another view', view() == names[1], view()); back(); check('back to the view before', a.until(f"document.body.dataset.view === '{names[0]}'"), view())
    a.page.setUrl(QtCore.QUrl(U + '/stage')); check('another page', a.until("location.pathname === '/stage'")); spin(700); back(); check('back to the same view of the remote', a.until(f"location.pathname === '/' && document.body && document.body.dataset.view === '{names[0]}'"), (a.js('location.href'), view()))
    a.js("location.href = '/song-editor'; 1"); a.until("location.pathname === '/song-editor'"); spin(900); link = a.js("(() => { const x = [...document.querySelectorAll('a')].find(x => x.id === 'remote'); if (x) { x.click(); } return !!x; })()"); check('the link goes back to it', link and a.until(f"location.pathname === '/' && document.body && document.body.dataset.view === '{names[0]}'"), (a.js('location.href'), view()))
    # The same place as before
    a.view.resize(420, 420); a.js("location.href = '/'; 1"); spin(1200); go('more'); spin(700); a.js("document.querySelector('#more-view a[href=\"/stage\"]').scrollIntoView({block: 'center'}); 1"); spin(200); top = a.js("document.getElementById('more-view').scrollTop"); tap('#more-view a[href="/stage"]'); check('the stage opens', a.until("location.pathname === '/stage'")); spin(900); back(); spin(1800); check('back where the link was', top > 50 and abs((a.js("document.getElementById('more-view').scrollTop") or 0) - top) < 3, (top, a.js("document.getElementById('more-view').scrollTop"))); a.shot('same_place')
    tap('#more-view a[href="/stage"]'); a.until("location.pathname === '/stage'"); spin(900); a.js("document.getElementById('remote').click(); 1"); spin(1900); check('also with the link of the page', a.js('location.pathname') == '/' and abs((a.js("document.getElementById('more-view').scrollTop") or 0) - top) < 3, a.js('location.href'))
    go('search'); a.js("const t = document.getElementById('text'); t.value = 'Gesù'; t.dispatchEvent(new Event('input')); 1"); spin(600); a.page.setUrl(QtCore.QUrl(U + '/presenter')); a.until("location.pathname === '/presenter'"); spin(900); back(); spin(1500); check('the search is still there', a.js("document.getElementById('text').value") == 'Gesù', a.js("document.getElementById('text').value")); a.view.resize(420, 800)
    # The classic remote
    folder = AppLocation.get_section_data_path('remotes'); check('classic remote is there', (folder / 'index.html').is_file())
    a.js("location.href = '/'; 1"); spin(1200); check('offered', a.js("(() => { const x = document.querySelector('[data-t=classic]'); return !!x && !x.hidden && x.textContent; })()") == 'Remote classico', a.js("document.querySelector('[data-t=classic]').outerHTML"))
    a.js("document.querySelector('[data-t=classic]').click(); 1"); check('classic opens', a.until("location.pathname.startsWith('/service') && !!document.querySelector('app-root, openlp-root, body > *')"), a.js('location.href')); spin(1500); a.shot('classic'); a.js("location.href = '/'; 1"); spin(1500); check('and is remembered', a.js('location.pathname') == '/service', a.js('location.href'))
    from openlp.core.api import pairing
    a.js("location.href = '/#pair=' + 'x'; 1"); check('a code opens the new one', a.until("location.pathname === '/' && !!document.querySelector('nav [data-view]')"), a.js('location.href'))
    a.js("location.href = '/?remote=classic'; 1"); spin(2500); link = "document.getElementById('openlp-extras').shadowRoot.getElementById('new')"; check('the classic one leads to the new one', a.js(f"(() => {{ const b = {link}.getBoundingClientRect(); return b.width > 60 && b.height > 30 && {link}.textContent; }})()") == 'Nuovo Remote'); a.shot('classic_new'); a.js(f'{link}.click(); 1'); spin(1200); a.js("location.href = '/'; 1"); spin(1200); check('the new one again', a.js("location.pathname === '/' && !!document.querySelector('nav [data-view]')"), a.js('location.href'))
boot.run(ARGS[1], scenario, {'api/password': 'prova-e2e', 'api/port': 4390, 'api/websocket port': 4391, 'core/language': 'it', 'api/authentication enabled': True, 'core/display on monitor': True}, web=True, timeout=100)
