# flake8: noqa
"""linesweb.py <repo> [folder for pictures]: the lines per slide, their progress and the projector output in the web pages, in a real browser"""
import json, os, sys, threading, requests; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import boot
OUT = (sys.argv + [None])[2]
def scenario(check, spin, root):
    from PySide6 import QtCore, QtTest, QtWebEngineCore, QtWebEngineWidgets
    from openlp.core.common.registry import Registry
    from openlp.core.ui import HideMode
    r = Registry(); live = r.get('live_controller'); songs = r.get('songs'); manager = songs.plugin.manager; U = 'http://127.0.0.1:4396'
    def http(method, path, **k):
        res = []; t = threading.Thread(target=lambda: res.append(requests.request(method, U + '/api/v2/' + path, timeout=20, **k))); t.start()
        while t.is_alive(): spin(10)
        return res[0]
    token = http('POST', 'core/login', json={'username': 'openlp', 'password': 'prova-e2e'}).json()['token']
    view = QtWebEngineWidgets.QWebEngineView(); profile = QtWebEngineCore.QWebEngineProfile('e2e', view); profile.setHttpAcceptLanguage('it'); page = QtWebEngineCore.QWebEnginePage(profile, view); view.setPage(page); view.resize(400, 780); view.show(); errors = []
    page.javaScriptConsoleMessage = lambda level, text, line, source: errors.append((text, line)) if level == QtWebEngineCore.QWebEnginePage.JavaScriptConsoleMessageLevel.ErrorMessageLevel and '401' not in text else None
    def js(code):
        res = []; page.runJavaScript(f'JSON.stringify({code})', 0, lambda v: res.append(json.loads(v) if isinstance(v, str) and v else v)); n = 0
        while not res and n < 300: spin(10); n += 1
        return res[0] if res else None
    def until(code, ms=8000):
        for _ in range(ms // 50):
            if js(code): return True
            spin(50)
        print('   not reached:', code[:200]); return False
    def tap(find):
        spot = js(f"(() => {{ const e = {find}; if (!e) return null; e.scrollIntoView({{block: 'center'}}); const b = e.getBoundingClientRect(), x = b.x + b.width / 2, y = b.y + b.height / 2, top = document.elementFromPoint(x, y); return [x, y, !!top && (e === top || e.contains(top))]; }})()")
        if not spot or not spot[2]: print('   cannot tap', find, spot); return
        QtTest.QTest.mouseClick(view.focusProxy(), QtCore.Qt.MouseButton.LeftButton, pos=QtCore.QPoint(round(spot[0]), round(spot[1]))); spin(100)
    def shot(name):
        if OUT: spin(300); view.grab().save(f'{OUT}/{name}.png')
    def login():
        until("!!document.getElementById('username') && document.getElementById('username').offsetWidth > 0"); js("(() => { document.getElementById('username').value='openlp'; document.getElementById('password').value='prova-e2e'; document.getElementById('password').form.requestSubmit(); return 1; })()")
    def wait(test):
        for _ in range(120):
            if test(): return True
            spin(50)
    http('POST', 'songs/', headers={'Authorization': token}, json={'title': 'Canto', 'authors': [], 'verse_order': '', 'copyright': '', 'verses': [{'type': 'v', 'number': '1', 'text': 'Prima riga\nSeconda riga\nTerza riga\nQuarta riga'}, {'type': 'v', 'number': '2', 'text': 'Altra strofa'}]})
    number = songs.find_quickly('Canto')[0]['id']; item = songs.build_service_item(songs.create_item_from_id(number)); live.add_service_item(item); spin(800); st = r.get('settings')
    page.load(QtCore.QUrl(U + '/')); until("location.protocol === 'http:' && document.readyState === 'complete'"); js("(() => { localStorage.setItem('openlp-page-language', 'it'); return 1; })()"); page.load(QtCore.QUrl(U + '/')); login(); check('the slides', until("document.querySelectorAll('#slides button').length === 2")); check('no progress for whole verses', js("document.querySelectorAll('#slides .progress').length") == 0)
    more = "document.querySelector('nav [data-view=more]')"; tap(more); spin(400); names = js("[...document.querySelectorAll('nav [data-view]')].map(e => e.dataset.view)"); print(names)
    check('the lists', until("!document.getElementById('lines-list').hidden && document.getElementById('lines').options.length === 7"), js("document.getElementById('lines').options.length")); check('in Italian', js("[...document.querySelectorAll('#lines-list span')].map(e => e.textContent)") == ['Righe per slide', 'Uscita al proiettore'], js("[...document.querySelectorAll('#lines-list span')].map(e => e.textContent)")); check('the projector is on', js("document.getElementById('projector').checked") is True)
    js("(() => { const t = document.getElementById('lines'); t.value = '2'; t.dispatchEvent(new Event('change')); return 1; })()"); check('two lines', wait(lambda: st.value('themes/lines per slide') == 2))
    js("document.getElementById('projector').scrollIntoView({block: 'center'})"); shot('lines_more'); tap("document.getElementById('projector')"); check('the projector is off', wait(lambda: st.value('core/projector output') is False) and not live.output_bar.isHidden()); tap("document.getElementById('projector')"); check('and on', wait(lambda: st.value('core/projector output') is True))
    tap("document.querySelector('nav [data-view=live]')"); check('progress', until("document.querySelectorAll('#slides .progress').length === 2") and js("[...document.querySelectorAll('#slides .progress')].map(e => e.textContent)") == ['1/2', '2/2'], js("[...document.querySelectorAll('#slides .progress')].map(e => e.textContent)")); shot('lines_live')
    tap("document.querySelectorAll('#slides button')[1]"); check('the second part is live', wait(lambda: live.selected_row == 1), live.selected_row)
    page.load(QtCore.QUrl(U + '/stage')); check('the stage has the bar', until("!!document.getElementById('progress') && document.getElementById('progress').offsetWidth > 0"), js("document.body.innerText")); shot('lines_stage')
    st.setValue('themes/lines per slide', 0); st.setValue('core/ndi outputs', json.dumps([{'enabled': True, 'name': 'Prova Remote', 'kind': 'text', 'style': {'max_lines': 2, 'fade': 0}}])); r.execute('config_stream_changed'); songs.go_live(number); spin(900)
    page.load(QtCore.QUrl(U + '/#live')); air = "[...document.querySelectorAll('.slide[aria-current=true] p.on-air')].map(e => e.textContent)"; badge = "[...document.querySelectorAll('.on-air-step')].map(e => e.textContent)"
    check('the remote tells the lines of NDI', until(f"{badge}.join() === 'NDI 1/2'") and js(air) == ['Prima riga', 'Seconda riga'], (js(badge), js(air))); shot('ndi_live')
    http('POST', 'controller/progress', headers={'Authorization': token}, json={'action': 'next'}); check('and the next ones at once', until(f"{badge}.join() === 'NDI 2/2'", 1500) and js(air) == ['Terza riga', 'Quarta riga'], (js(badge), js(air)))
    live.set_hide_mode(HideMode.Blank); check('nothing when it is hidden', until(f"{badge}.length === 0")); live.set_hide_mode(None)
    st.setValue('core/ndi outputs', '[]'); r.execute('config_stream_changed'); check('nothing without NDI', until(f"{badge}.length === 0"))
    check('no errors in the pages', not errors, errors)

boot.run(sys.argv[1], scenario, {'api/password': 'prova-e2e', 'api/authentication enabled': True, 'api/port': 4396, 'api/websocket port': 4398, 'api/ip address': '127.0.0.1', 'core/display on monitor': True}, web=True, timeout=80)
