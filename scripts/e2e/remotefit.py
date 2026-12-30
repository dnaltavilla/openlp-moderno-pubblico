# flake8: noqa
"""remotefit.py <repo> [folder for pictures]: no text of the web remote is cut off, on phones of three widths and in every language"""
import json, os, sys, threading, requests; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import boot
OUT = (sys.argv + [None])[2]
CODES = sys.argv[3].split(',') if len(sys.argv) > 3 else None  # Several at the same time are faster
PORT = 4390 + (ord(CODES[0][0]) - 97) * 2 if CODES else 4390
MEASURE = """(() => {
  const bad = [], canvas = document.createElement('canvas').getContext('2d');
  for (const item of document.querySelectorAll('button, a, select, label, h2, nav span, dialog[open] *')) {
    if (!item.offsetParent || item.closest('.row, #what')) { continue; }
    if (item.tagName === 'SELECT') {
      const style = getComputedStyle(item); canvas.font = style.font;
      const width = canvas.measureText(item.selectedOptions[0] ? item.selectedOptions[0].text : '').width + parseFloat(style.paddingLeft) + parseFloat(style.paddingRight) + 18;
      if (width > item.clientWidth + 1) { bad.push(`${item.id}: ${item.selectedOptions[0].text} ${Math.round(width)} > ${item.clientWidth}`); }
    } else if (item.scrollWidth > item.clientWidth + 1 && getComputedStyle(item).display !== 'inline') { bad.push(`${item.tagName} ${item.id}: ${item.textContent} ${item.scrollWidth} > ${item.clientWidth}`); }
    const box = item.getBoundingClientRect();
    if ((box.right > innerWidth + 1 || box.left < -1) && !item.closest('.chips')) { bad.push(`outside: ${item.id} ${item.textContent}`); }
  }
  return JSON.stringify(bad);
})()"""
def scenario(check, spin, root):
    from PySide6 import QtCore, QtWebEngineCore, QtWebEngineWidgets
    from openlp.core.common.registry import Registry
    r = Registry(); songs = r.get('songs'); U = 'http://127.0.0.1:' + str(PORT)
    def http(method, path, **k):
        res = []; t = threading.Thread(target=lambda: res.append(requests.request(method, U + '/api/v2/' + path, timeout=20, **k))); t.start()
        while t.is_alive(): spin(10)
        return res[0]
    token = http('POST', 'core/login', json={'username': 'openlp', 'password': 'prova-e2e'}).json()['token']
    number = http('POST', 'songs/', headers={'Authorization': token}, json={'title': 'Canto', 'authors': [], 'verse_order': '', 'copyright': '', 'verses': [{'type': 'v', 'number': '1', 'text': 'Prima riga\nseconda riga'}]}).json()['id']
    songs.go_live_remote([number, True]); spin(500)
    view = QtWebEngineWidgets.QWebEngineView(); profile = QtWebEngineCore.QWebEngineProfile('e2e', view)
    page = QtWebEngineCore.QWebEnginePage(profile, view); view.setPage(page); view.resize(360, 780); view.show()
    def js(code):
        res = []; page.runJavaScript(code, 0, res.append); n = 0
        while not res and n < 300: spin(10); n += 1
        return res[0] if res else None
    def until(code, ms=8000):
        for _ in range(ms // 40):
            if js(code): return True
            spin(40)
        return False
    page.load(QtCore.QUrl(U + '/')); until("document.body && document.body.dataset.view")
    js(f"localStorage.setItem('openlp-token', '{token}'); 1")
    codes = json.loads(js("JSON.stringify(Object.keys(openlpTexts.names))")); print(codes); check('all the languages', len(codes) >= 7, codes)
    keys = "[[{action:'itemBack',size:'medium',color:''},{action:'chorus',size:'medium',color:'green'},{action:'start',size:'small',color:''},{action:'item',size:'medium',color:''}],[{action:'previous',size:'medium',color:''},{action:'theme',size:'small',color:''},{action:'next',size:'large',color:'blue'}],[{action:'desktop',size:'small',color:''},{action:'show',size:'small',color:''},{action:'blank',size:'small',color:''}]]"
    for code in CODES or codes:
        for width in (320, 360, 412):
            view.resize(width, 780)
            js(f"openlpTexts.setChoice('language', '{code}'); localStorage.setItem('openlp-remote-keys', JSON.stringify({keys})); location.hash = '#more'; document.title = 'old'; location.reload(); 1")
            until("document.title !== 'old' && document.documentElement.lang && document.querySelectorAll('#bar button').length === 10 && document.getElementById('title').textContent === 'Canto'"); spin(60)
            for name in ('more', 'live', 'service'):
                js(f"document.querySelector('nav [data-view={name}]').click(); 1"); spin(60); bad = json.loads(js(MEASURE)); check(f'{code} {width} {name}', not bad, bad)
                if OUT and width == 360 and code in ('it', 'de') and name == 'more':
                    view.grab().save(f'{OUT}/fit_{code}.png'); js("document.getElementById('more-view').scrollTop = 9999; 1"); spin(100); view.grab().save(f'{OUT}/fit_{code}2.png')
            js("document.getElementById('keys-open').click(); 1"); spin(100); bad = json.loads(js(MEASURE)); check(f'{code} {width} keys', not bad, bad)
            if OUT and width == 360 and code == 'it': view.grab().save(f'{OUT}/fit_keys.png')
boot.run(sys.argv[1], scenario, settings={'api/port': PORT, 'api/websocket port': PORT + 1, 'api/authentication enabled': True, 'api/user id': 'openlp', 'api/password': 'prova-e2e', 'core/language': 'it'}, timeout=170, web=True, qpa='windows')
