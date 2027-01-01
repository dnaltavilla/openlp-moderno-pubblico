# flake8: noqa
"""presenter.py <repo> [folder for a picture] [seconds to go on for a browser]: present a PDF from a tablet, in the real application"""
import sys, threading, requests, time
sys.path.insert(0, __file__.rsplit('\\',1)[0].rsplit('/',1)[0]); import boot
out = sys.argv[2] if len(sys.argv) > 2 else None; serve = int(sys.argv[3]) if len(sys.argv) > 3 else 0
def scenario(check, spin, root):
    from PySide6 import QtCore, QtGui
    from openlp.core.common.registry import Registry
    r = Registry(); live = r.get('live_controller'); U = 'http://127.0.0.1:4390'; P = '/api/v2/presenter/'
    def http(method, path, **k):
        result = {}
        t = threading.Thread(target=lambda: result.update(r=requests.request(method, U + path, timeout=30, **k))); t.start(); longest = 0
        while t.is_alive(): start = time.perf_counter(); spin(10); longest = max(longest, time.perf_counter() - start)
        http.longest = longest; return result['r']
    H = {'Authorization': http('POST', '/api/v2/core/login', json={'username': 'openlp', 'password': 'prova-e2e'}).json()['token']}
    path = root / 'x.pdf'; w = QtGui.QPdfWriter(str(path)); w.setPageLayout(QtGui.QPageLayout(QtGui.QPageSize(QtCore.QSizeF(320, 180), QtGui.QPageSize.Unit.Millimeter), QtGui.QPageLayout.Orientation.Portrait, QtCore.QMarginsF()))
    colors = ['#c0392b', '#27ae60', '#2980b9', '#8e44ad', '#d35400', '#16a085', '#2c3e50', '#f39c12']; p = QtGui.QPainter(w); p.setFont(QtGui.QFont('Arial', 90))
    for i, c in enumerate(colors):
        if i: w.newPage()
        p.fillRect(0, 0, w.width(), w.height(), QtGui.QColor(c)); p.drawText(QtCore.QRect(0, 0, w.width(), w.height()), QtCore.Qt.AlignmentFlag.AlignCenter, f'Pagina {i + 1}')
    p.end()
    check('login needed', http('POST', P, files={'files': open(path, 'rb')}).status_code == 401)
    t = time.time(); a = http('POST', P, headers=H, files={'files': ('Lezione.pdf', open(path, 'rb'))}); check('sent', a.status_code == 201 and a.json()['count'] == 8, a.text); print('seconds', round(time.time() - t, 1), 'longest wait of the window', round(http.longest * 1000), 'ms')
    d = a.json(); check('nothing is shown yet', live.service_item is None)
    check('present', http('POST', P + d['id'] + '/live', headers=H).status_code == 204); spin(1200)
    source = lambda: live.displays[0]._run_javascript("(Reveal.getCurrentSlide().querySelector('img') || {src: ''}).src", is_sync=True)
    check('first page', 'slide0001' in str(source()), source())
    http('POST', '/api/v2/controller/show', headers=H, json={'id': 2}); spin(900); check('third page', 'slide0003' in str(source()) and live.selected_row == 2, source())
    s = http('GET', P, headers=H).json()['live']; check('state', (s['id'], s['selected'], s['count'], s['hidden']) == (d['id'], 2, 8, False), s)
    http('POST', P + 'hide', headers=H, json={'hidden': True}); spin(300); check('black', live.get_hide_mode() is not None and http('GET', P, headers=H).json()['live']['hidden']); http('POST', P + 'hide', headers=H, json={'hidden': False}); spin(300); check('back', live.get_hide_mode() is None)
    # The page of the tablet
    from PySide6 import QtWebEngineCore, QtWebEngineWidgets
    view = QtWebEngineWidgets.QWebEngineView(); profile = QtWebEngineCore.QWebEngineProfile('e2e', view)
    page = QtWebEngineCore.QWebEnginePage(profile, view); view.setPage(page); view.resize(900, 600); view.show()
    def app(version):
        script = QtWebEngineCore.QWebEngineScript(); script.setInjectionPoint(script.InjectionPoint.DocumentCreation); script.setWorldId(0)
        script.setSourceCode(f'window.OpenLPApp = {{getVersion: () => {version}, isSharing: () => false}};' if version else ''); profile.scripts().clear(); profile.scripts().insert(script)
    def js(code):
        res = []; page.runJavaScript(code, 0, lambda v: res.append(v)); n = 0
        while not res and n < 300: spin(10); n += 1
        return res[0] if res else None
    def until(code, ms=8000):
        for _ in range(ms // 50):
            if js(code): return True
            spin(50)
        print('   not reached:', code[:140]); return False
    def shot(name):
        if out: spin(400); view.grab().save(f'{out}/{name}.png')
    app(0); page.load(QtCore.QUrl(U + '/presenter')); check('the page asks who it is', until("!!document.querySelector('input[type=password]')"))
    js("const f = document.querySelector('input[type=password]').form; f.querySelector('input:not([type=password])').value = 'openlp'; f.querySelector('input[type=password]').value = 'prova-e2e'; f.requestSubmit(); 1")
    back = "[...document.querySelectorAll('button')].find(b => b.id === 'resume' && b.offsetWidth > 0)"
    check('it offers to go on', until('!!' + back)); js(back + '.click(); 1')
    check('it shows the page which is live', until("document.querySelectorAll('#sheets button').length === 8 && document.getElementById('showOverview').offsetWidth > 0")); shot('presenter_page')
    js("document.getElementById('showOverview').click(); 1")
    check('all the slides can be seen together', until("[...document.querySelectorAll('#sheets img')].filter(i => i.naturalWidth > 0).length === 8")); shot('presenter_overview')
    check('the current one is marked', js("[...document.getElementById('sheets').children].findIndex(b => b.hasAttribute('aria-current'))") == 2)
    js("document.getElementById('sheets').children[5].click(); 1"); check('a tap goes to a slide and closes them', until("document.getElementById('overview').hidden")); spin(900); check('it is on the screen', 'slide0006' in str(source()) and live.selected_row == 5, source())
    js("document.getElementById('showOverview').click(); document.dispatchEvent(new KeyboardEvent('keydown', {key: 'Escape', bubbles: true})); 1"); check('Esc closes them', until("document.getElementById('overview').hidden", 1000) and live.selected_row == 5)
    view.resize(400, 780); spin(300); js("document.getElementById('showOverview').click(); 1"); shot('presenter_overview_phone'); check('nothing is too wide on a phone', js('document.documentElement.scrollWidth <= innerWidth')); js("document.getElementById('closeOverview').click(); 1")
    # The app for Android tells that there is a newer one
    from openlp.core.api.versions.v2.presenter import APP_PATH
    if APP_PATH.is_file():
        app(4)
        for name, path in ('presenter', '/presenter'), ('remote', '/'):
            page.load(QtCore.QUrl('about:blank')); until("location.href === 'about:blank'")
            page.load(QtCore.QUrl(U + path)); check(f'an old app is told in the {name}', until("location.pathname === '" + path + "' && !!document.getElementById('app-update')"))
            check('   the bar is seen and the page is not longer', js("document.getElementById('app-update').getBoundingClientRect().top === 0 && document.documentElement.scrollHeight <= innerHeight + (location.pathname === '/' ? 0 : 5000)")); spin(800); shot('app_update_' + name)
        js("document.getElementById('app-update').lastChild.click(); 1"); check('later', js("document.getElementById('app-update') === null"))
        app(1000); js('sessionStorage.clear(); 1'); page.load(QtCore.QUrl(U + '/presenter')); check('a new app is not', until('!!' + back) and js("document.getElementById('app-update') === null"))
    view.close(); view.deleteLater(); spin(200)
    check('not deleted while live', http('DELETE', P + d['id'], headers=H).status_code == 409)
    r.get('main_window').tools_screen_share_item.trigger(); form = r.get('screen_share_form'); spin(300); check('window with the address', form.address_combo_box.count() > 0 and 'presenter' in form.address_combo_box.currentText())
    if out: form.grab().save(f'{out}/presenter_form.png')
    form.close()
    if serve: print('SERVING', flush=True); spin(serve * 1000)
boot.run(sys.argv[1], scenario, {'api/password': 'prova-e2e', 'api/port': 4390, 'api/websocket port': 4391, 'core/display on monitor': True}, web=True, timeout=100 + serve)
