# flake8: noqa
"""textsize.py <repo> [folder for pictures]: the size of the text in the page of the phone, with real taps, is for everything and is remembered"""
import json, os, sys, threading, time, requests; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import boot
OUT = sys.argv[2] if len(sys.argv) > 2 else None
def scenario(check, spin, root):
    from PySide6 import QtCore, QtTest, QtWebEngineCore, QtWebEngineWidgets
    from openlp.core.common.registry import Registry
    r = Registry(); songs = r.get('songs'); port = r.get('settings').value('api/port'); U = f'http://127.0.0.1:{port}'
    def http(method, path, **k):
        res = []; t = threading.Thread(target=lambda: res.append(requests.request(method, U + '/api/v2/' + path, timeout=20, **k))); t.start()
        while t.is_alive(): spin(10)
        return res[0]
    token = http('POST', 'core/login', json={'username': 'openlp', 'password': 'prova-e2e'}).json()['token']
    a = http('POST', 'songs/', headers={'Authorization': token}, json={'title': 'Prova', 'authors': [], 'verse_order': '', 'copyright': '', 'verses': [{'type': 'v', 'number': str(n + 1), 'text': f'Riga uno {n}\nriga due'} for n in range(6)]}).json()['id']; songs.go_live_remote([a, True]); spin(800)
    view = QtWebEngineWidgets.QWebEngineView(); profile = QtWebEngineCore.QWebEngineProfile(f'e2e{time.time()}', view); page = QtWebEngineCore.QWebEnginePage(profile, view); view.setPage(page); view.resize(390, 780); view.show()
    def js(code):
        res = []; page.runJavaScript(code, 0, res.append); n = 0
        while not res and n < 300: spin(10); n += 1
        return res[0] if res else None
    def tap(name):
        b = json.loads(js(f"(() => {{ const e = document.getElementById('{name}'); e.scrollIntoView({{block: 'center'}}); const b = e.getBoundingClientRect(), x = b.x + b.width / 2, y = b.y + b.height / 2, t = document.elementFromPoint(x, y); return JSON.stringify([x, y, e === t || e.contains(t)]); }})()")); check(f'{name} can be tapped', b[2], b) if not b[2] else None
        QtTest.QTest.mouseClick(view.focusProxy(), QtCore.Qt.MouseButton.LeftButton, pos=QtCore.QPoint(round(b[0]), round(b[1]))); spin(120)
    heights = lambda: json.loads(js("""JSON.stringify(['.slide', '.row b', '#more-view h2', '#size-now'].map(s => { const e = [...document.querySelectorAll(s)].find(x => x.getClientRects().length); return e ? Math.round(e.getBoundingClientRect().height * 10) / 10 : 0; }))"""))
    page.load(QtCore.QUrl(U + '/')); spin(1000); js(f"localStorage.setItem('openlp-token', '{token}'); 1"); page.load(QtCore.QUrl(U + '/?again')); spin(1500)
    js("[...document.querySelectorAll('nav button')].find(b => /more/i.test(b.id + b.dataset.view + b.dataset.t))?.click(); 1"); spin(500); check('the page of the settings', js("!document.getElementById('more-view').hidden")); before = heights(); check('100 %', js("document.getElementById('size-now').textContent") == '100%')
    for _ in range(3): tap('bigger')
    after = heights(); check('it tells the size', js("document.getElementById('size-now').textContent") == '130%', js("document.getElementById('size-now').textContent")); check('what is on the screen is bigger', after[2] > before[2] * 1.2, (before, after)); view.grab().save(f'{OUT}/size.png') if OUT else None
    fits = lambda: js("""(() => { const bad = []; for (const v of document.querySelectorAll('.view')) { if (!v.clientWidth) continue; if (v.scrollWidth > v.clientWidth + 1) bad.push(v.id + ' ' + v.scrollWidth + '/' + v.clientWidth);
      for (const r of v.querySelectorAll('.list > *, #tools')) { const c = [...r.children].filter(e => e.getClientRects().length).map(e => e.getBoundingClientRect()); const b = r.getBoundingClientRect();
        c.forEach((x, n) => { if (x.right > b.right + 1) bad.push('out ' + r.textContent.slice(0, 30)); c.slice(n + 1).forEach(y => { if (x.right > y.left + 1 && y.right > x.left + 1 && x.bottom > y.top + 1 && y.bottom > x.top + 1) bad.push('over ' + r.textContent.slice(0, 30)); }); }); } } return bad.join('; '); })()""")
    check('everything has its room', fits() == '', fits())
    view_of = lambda name: (js(f"document.querySelector('nav [data-view={name}]').click(); 1"), spin(500))
    def slide():
        view_of('live'); h = js("document.querySelector('#live-view .slide').getBoundingClientRect().height"); view_of('more'); return h
    big = slide(); page.load(QtCore.QUrl(U + '/?third')); spin(1500); check('remembered', js("document.getElementById('size-now').textContent") == '130%')
    js("[...document.querySelectorAll('nav button')].find(b => /more/i.test(b.id + b.dataset.view + b.dataset.t))?.click(); 1"); spin(400)
    for _ in range(7): tap('smaller')
    small = slide(); check('the slides too', big > small * 1.4, (big, small)); check('the end is seen', js("document.getElementById('size-now').textContent + document.getElementById('smaller').disabled") == '70%true')
    for _ in range(13): js("document.getElementById('bigger').click(); 1")
    check('up to 200 %', js("document.getElementById('size-now').textContent + document.getElementById('bigger').disabled") == '200%true'); check('also then everything has its room', fits() == '', fits()); bar = "['header', 'nav', '#bar'].map(s => document.querySelector(s).scrollWidth - document.querySelector(s).clientWidth).join()"; check('the buttons below stay as they are', js(bar) == '0,0,0', js(bar)); view.grab().save(f'{OUT}/size200.png') if OUT else None
    view_of('live'); check('the live view too', fits() == '', fits()); view.grab().save(f'{OUT}/live200.png') if OUT else None
boot.run(sys.argv[1], scenario, {'api/password': 'prova-e2e', 'core/language': 'it'}, web=True, timeout=60)
