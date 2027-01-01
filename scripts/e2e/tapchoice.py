# flake8: noqa
"""tapchoice.py <repo> [folder for pictures]: who uses the remote chooses what a tap does. It asks before it replaces what is live, and shows the words of a song or of the Bible first"""
import json, os, sys, threading, requests; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import boot
OUT = (sys.argv + [None])[2]
def scenario(check, spin, root):
    from pathlib import Path
    from PySide6 import QtCore, QtGui, QtTest, QtWebEngineCore, QtWebEngineWidgets
    from openlp.core.common.registry import Registry
    r = Registry(); live = r.get('live_controller'); preview = r.get('preview_controller'); songs = r.get('songs'); sm = r.get('service_manager'); U = 'http://127.0.0.1:4390'
    def http(method, path, **k):
        res = []; t = threading.Thread(target=lambda: res.append(requests.request(method, U + '/api/v2/' + path, timeout=20, **k))); t.start()
        while t.is_alive(): spin(10)
        return res[0]
    token = http('POST', 'core/login', json={'username': 'openlp', 'password': 'prova-e2e'}).json()['token']; H = {'Authorization': token}; ids = {}
    for title, words in (('Canto del mattino', ['Sorge il sole\nsu di noi', 'Un giorno nuovo']), ('Canto della sera', ['Scende la notte']), ('Canto lungo', [f'Strofa numero {n}\ncon due righe' for n in range(1, 31)])):
        ids[title] = http('POST', 'songs/', headers=H, json={'title': title, 'authors': [], 'verse_order': '', 'copyright': '', 'verses': [{'type': 'v', 'number': str(n + 1), 'text': w} for n, w in enumerate(words)]}).json()['id']
    from openlp.plugins.bibles.lib.db import BibleDB
    bibles = r.get('bibles'); m = bibles.plugin.manager; b = BibleDB(bibles.plugin, path=m.path, name='Prova', file=Path('Prova.sqlite')); [b.save_meta(k, v) for k, v in (('name', 'Prova'), ('language_id', 73), ('copyright', ''), ('permissions', ''))]
    book = b.create_book('Giovanni', 43, 2); [b.create_verse(book.id, c, v, f'Giovanni testo {v}') for c in (1, 2, 3) for v in range(1, 37)]; b.session.commit(); m.reload_bibles(); bibles.reload_bibles()
    for title in ('Canto del mattino', 'Canto della sera'): songs.add_to_service_remote([songs.create_item_from_id(ids[title]), True])
    picture = QtGui.QImage(640, 360, QtGui.QImage.Format.Format_RGB32); picture.fill(QtGui.QColor('teal')); picture.save(str(root / 'verde.png'))
    from openlp.core.lib.serviceitem import ServiceItem; pictures = ServiceItem(r.get('images').plugin if r.get('images') else None); pictures.title = 'Fotografie'; pictures.name = 'images'; pictures.add_icon(); pictures.add_capability(__import__('openlp.core.lib.serviceitem', fromlist=['x']).ItemCapabilities.HasThumbnails)
    pictures.add_from_image(root / 'verde.png', 'verde', thumbnail=root / 'verde.png'); sm.add_service_item(pictures); spin(400)
    view = QtWebEngineWidgets.QWebEngineView(); profile = QtWebEngineCore.QWebEngineProfile('e2e', view); profile.setHttpAcceptLanguage('it'); page = QtWebEngineCore.QWebEnginePage(profile, view); view.setPage(page); view.resize(400, 780); view.show(); errors = []
    page.javaScriptConsoleMessage = lambda level, text, line, source: errors.append((text, line)) if level == QtWebEngineCore.QWebEnginePage.JavaScriptConsoleMessageLevel.ErrorMessageLevel and '404' not in text else None
    def js(code):
        res = []; page.runJavaScript(f'JSON.stringify({code})', 0, lambda v: res.append(json.loads(v) if v else v)); n = 0
        while not res and n < 300: spin(10); n += 1
        return res[0] if res else None
    def until(code, ms=6000):
        for _ in range(ms // 50):
            if js(code): return True
            spin(50)
        print('   not reached:', code[:160]); return False
    def tap(find, wait=60, quietly=False):
        """Tap the middle of an element, like a finger: whatever covers it would get the tap"""
        spot = js(f"(() => {{ const e = {find}; if (!e) return null; const b = e.getBoundingClientRect(), x = b.x + b.width / 2, y = b.y + b.height / 2, top = document.elementFromPoint(x, y); return [x, y, b.width, b.height, !!top && (e === top || e.contains(top))]; }})()")
        if not spot or not spot[4]:
            if not quietly: print('   cannot tap', find, spot)
            return False
        QtTest.QTest.mouseClick(view.focusProxy(), QtCore.Qt.MouseButton.LeftButton, pos=QtCore.QPoint(round(spot[0]), round(spot[1]))); spin(wait); return spot[3] >= 44 and spot[2] >= 44
    def shot(name):
        if OUT: spin(300); view.grab().save(f'{OUT}/tap_{name}.png')
    row = lambda text, part='.go': f"[...document.querySelectorAll('section:not([hidden]) .row')].find(e => e.innerText.includes({text!r})).querySelector('{part}')"
    nav = lambda name: f"document.querySelector('nav [data-view={name}]')"
    el = lambda name: f"document.getElementById('{name}')"
    is_open, closed = "document.getElementById('preview').open", "!document.getElementById('preview').open"
    words = lambda: js("document.getElementById('preview-slides').innerText") or ''
    title = lambda: live.service_item.title if live.service_item else None
    def type_text(text): js(f"(() => {{ const t = document.getElementById('text'); t.value = {text!r}; t.dispatchEvent(new Event('input')); return 1; }})()"); spin(300)
    def choose(value): js(f"(() => {{ const t = document.getElementById('tap'); t.value = '{value}'; t.dispatchEvent(new Event('change')); return 1; }})()")
    page.load(QtCore.QUrl(U + '/')); until("document.readyState === 'complete'"); js(f"(localStorage.clear(), localStorage.setItem('openlp-token', {token!r}), 1)"); page.triggerAction(QtWebEngineCore.QWebEnginePage.WebAction.Reload); spin(1200); tap(nav('service')); until("document.querySelectorAll('#items .row').length === 3")
    check('it asks when something else is live, until it is changed', js("document.getElementById('tap').value") == 'ask')
    print('--- nothing is live: one tap'); tap(row('mattino')); check('live at once', until("document.body.dataset.view === 'live'") and title() == 'Canto del mattino' and js(closed))
    print('--- something else is live'); tap(nav('service')); tap(row('sera')); check('it asks', until(is_open)); check('   with the words', until("document.getElementById('preview-slides').innerText.includes('Scende la notte')"), words()); shot('ask')
    check('   and what would be replaced', js("document.getElementById('preview-live').innerText") == 'Ora in diretta: Canto del mattino. Verrà sostituito.', js("document.getElementById('preview-live').innerText")); check('nothing has changed', title() == 'Canto del mattino' and preview.service_item is None, title())
    spin(450); tap(el('preview-cancel')); check('cancel', until(closed) and title() == 'Canto del mattino' and js("document.body.dataset.view") == 'service')
    tap(row('sera')); until(is_open); spin(500); check('the button is easy to tap', tap(el('preview-go'))); check('confirmed: live', until("document.body.dataset.view === 'live' && document.getElementById('title').textContent === 'Canto della sera'") and title() == 'Canto della sera', title())
    tap(nav('service')); tap(row('sera')); spin(700); check('what is live already needs no question', js(closed) and title() == 'Canto della sera')
    tap(nav('service')); tap(row('mattino'), 0); [tap(e, 0, True) for e in (row('mattino'), el('preview-go'), el('preview-go'))]; spin(300); check('a quick double tap does not confirm', title() == 'Canto della sera', title()); spin(400); tap(el('preview-cancel')); until(closed)
    print('--- the preview of what is not live'); check('its button', tap(row('mattino', '.eye'))); check('the words of the song', until("document.querySelectorAll('#preview-slides .slide').length === 2") and 'Un giorno nuovo' in words(), words())
    spin(500); page.runJavaScript("document.getElementById('preview').dispatchEvent(new Event('cancel')) && document.getElementById('preview').close()"); until(closed); tap(row('verde', '.eye')); check('the pictures', until("document.querySelector('#preview-slides img') && document.querySelector('#preview-slides img').naturalWidth > 0")); shot('pictures'); spin(300); tap(el('preview-cancel')); until(closed)
    tap(nav('search')); type_text('Canto lungo'); until("[...document.querySelectorAll('#results .row')].some(e => e.innerText.includes('Canto lungo'))"); tap(row('Canto lungo', '.eye')); check('a long song', until("document.querySelectorAll('#preview-slides .slide').length === 30")); shot('long')
    for size in ((400, 780), (320, 560), (740, 340), (1100, 760)):
        view.resize(*size); spin(350); inside = js("[...document.querySelectorAll('#preview .buttons button, #preview-live, #preview-title')].every(e => { const b = e.getBoundingClientRect(), d = document.getElementById('preview').getBoundingClientRect(); return b.top >= d.top && b.bottom <= d.bottom + 1 && b.left >= 0 && b.right <= innerWidth; }) && document.getElementById('preview-slides').clientHeight >= 60 && document.getElementById('preview').scrollWidth <= document.getElementById('preview').clientWidth")
        check(f'everything has its place at {size}', inside); shot(f'size_{size[0]}')
    view.resize(400, 780); spin(300); n = len(sm.service_items); tap(el('preview-add')); check('to the service, and not live', until(closed) and (spin(600) or len(sm.service_items) == n + 1) and title() == 'Canto della sera', (len(sm.service_items), title()))
    type_text('Giovanni 3:16-18'); until("[...document.querySelectorAll('#results .row')].some(e => e.innerText.includes('testo 16'))"); tap(row('testo 16', '.eye')); check('the verses of the Bible', until("document.getElementById('preview-slides').innerText.includes('testo 16')"), words()); shot('bible'); check('   are not live', title() == 'Canto della sera')
    spin(400); tap(el('preview-go')); check('   until they are sent', until("document.getElementById('title').textContent.includes('Giovanni')") and live.service_item.name == 'bibles', title())
    print('--- the other choices'); tap(nav('more')); js("(document.getElementById('tap').scrollIntoView({block: 'center'}), 1)"); shot('choice'); choose('never'); tap(nav('service')); tap(row('mattino')); check('at once: no question', until("document.getElementById('title').textContent === 'Canto del mattino'") and js(closed))
    choose('always'); live.on_clear(); spin(800); page.triggerAction(QtWebEngineCore.QWebEnginePage.WebAction.Reload); spin(1200); tap(nav('service')); until("document.querySelectorAll('#items .row').length > 2"); check('it is remembered', js("document.getElementById('tap').value") == 'always')
    tap(row('sera')); check('always: also when nothing is live', until(is_open)); check('   and then nothing is replaced', js("document.getElementById('preview-live').hidden"), title()); live.add_service_item(sm.service_items[0]['service_item']); check('it notices what goes live in the meantime', until("!document.getElementById('preview-live').hidden && document.getElementById('preview-live').innerText.includes('mattino')"))
    sm.remove_item(str(sm.service_items[1]['service_item'].unique_identifier)); spin(300); tap(el('preview-go')); spin(1500); check('what was removed in the meantime is told', title() == 'Canto del mattino' and js("document.getElementById('toast').className") == 'error', title())
    check('no errors in the page', not [e for e in errors if '409' not in e[0]], errors)
boot.run(sys.argv[1], scenario, {'api/password': 'prova-e2e', 'api/authentication enabled': True, 'api/port': 4390, 'api/websocket port': 4391, 'api/ip address': '127.0.0.1', 'core/display on monitor': True, 'songs/add song from service': True}, web=True, timeout=85)
