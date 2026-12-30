# flake8: noqa
"""versionsweb.py <repo> [folder for pictures]: the versions of a song in the web remote and in the web editor, in a real browser"""
import json, os, sys, threading, requests; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import boot
OUT = (sys.argv + [None])[2]
def scenario(check, spin, root):
    from PySide6 import QtCore, QtTest, QtWebEngineCore, QtWebEngineWidgets
    from openlp.core.common.registry import Registry
    from openlp.plugins.songs.lib.db import Song
    from openlp.plugins.songs.lib.versions import create_version, set_default_version
    r = Registry(); live = r.get('live_controller'); songs = r.get('songs'); manager = songs.plugin.manager; U = 'http://127.0.0.1:4396'
    def http(method, path, **k):
        res = []; t = threading.Thread(target=lambda: res.append(requests.request(method, U + '/api/v2/' + path, timeout=20, **k))); t.start()
        while t.is_alive(): spin(10)
        return res[0]
    token = http('POST', 'core/login', json={'username': 'openlp', 'password': 'prova-e2e'}).json()['token']
    first = http('POST', 'songs/', headers={'Authorization': token}, json={'title': 'Canto del mattino', 'authors': ['Bruno'], 'verse_order': '', 'copyright': '', 'verses': [{'type': 'v', 'number': '1', 'text': 'Sorge il sole'}, {'type': 'v', 'number': '2', 'text': 'su di noi'}]}).json()['id']
    song = manager.get_object(Song, first); short = create_version(manager, song, 'Breve'); short_id = short.id; short.lyrics = short.lyrics.replace('Sorge il sole', 'Versione breve'); short.search_lyrics = 'versione breve'; manager.save_object(short)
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
    chip = lambda name: f"[...document.querySelectorAll('.versions button')].find(e => e.textContent === {name!r})"
    def find(text): js(f"(() => {{ const t = document.getElementById('text'); t.value = {text!r}; t.dispatchEvent(new Event('input')); return 1; }})()")
    shown = lambda: ' '.join(d['text'] for d in live.service_item.display_slides) if live.service_item else ''
    def wait(test):
        for _ in range(120):
            if test(): return True
            spin(50)
    print('--- remote'); page.load(QtCore.QUrl(U + '/')); until("!!document.querySelector('nav [data-view=search]')"); js("(() => { const t = document.getElementById('tap'); t.value = 'never'; t.dispatchEvent(new Event('change')); return 1; })()"); tap("document.querySelector('nav [data-view=search]')"); find('mattino'); login()
    spin(500); js("document.querySelectorAll('.versions').length") or find('canto'); check('one result for both', until("document.querySelectorAll('.versions').length === 1") and js("document.querySelectorAll('#results .row').length") == 1); check('both can be chosen', js("document.querySelectorAll('.versions .chips button').length") == 2, js("[...document.querySelectorAll('.versions .chips button')].map(e => e.textContent)")); shot('web_remote')
    tap("document.querySelector('#results .row .go')"); check('a tap shows the default one', wait(lambda: 'Sorge il sole' in shown()), shown())
    tap("document.querySelector('nav [data-view=search]')"); tap(chip('Breve')); check('the other one is marked', until(f"{chip('Breve')}.getAttribute('aria-pressed') === 'true'")); tap("document.querySelector('#results .row .go')"); check('and goes live', wait(lambda: 'Versione breve' in shown()), shown())
    set_default_version(manager, manager.get_object(Song, short_id)); tap("document.querySelector('nav [data-view=search]')"); find('canto del'); until("document.querySelectorAll('#results .row').length === 1"); check('the new default one is first', until(f"{chip('Breve')} && {chip('Breve')}.getAttribute('aria-pressed') === 'true' && {chip('Breve')} === document.querySelector('.versions .chips button')"))
    print('--- editor'); page.load(QtCore.QUrl(U + '/song-editor')); spin(1200)
    js("document.getElementById('username') && document.getElementById('username').offsetWidth > 0") and login()
    check('one row in the editor', until("document.querySelectorAll('#songs li').length === 1")); check('with both versions', js("document.querySelectorAll('#songs .versions button').length") == 2); shot('web_editor')
    tap("[...document.querySelectorAll('#songs .versions button')].find(e => e.textContent !== 'Breve')"); check('the chosen one opens', until("[...document.querySelectorAll('textarea')].some(e => e.value.includes('Sorge il sole'))"))
    check('no errors in the page', not errors, errors)
boot.run(sys.argv[1], scenario, {'api/password': 'prova-e2e', 'api/authentication enabled': True, 'api/port': 4396, 'api/websocket port': 4398, 'api/ip address': '127.0.0.1', 'core/display on monitor': True}, web=True, timeout=80)
