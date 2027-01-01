# flake8: noqa
"""newremote.py <repo> <folder with the web remote> [folder for pictures]: the web remote of OpenLP on a phone and on a tablet, in a real browser, with real taps"""
import json, os, sys, threading, time, requests; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import boot
REMOTE, OUT = (sys.argv + [None])[2:4]
def scenario(check, spin, root):
    import shutil
    from pathlib import Path
    from PySide6 import QtCore, QtGui, QtTest, QtWebEngineCore, QtWebEngineWidgets
    from openlp.core.common.registry import Registry
    from openlp.core.common.applocation import AppLocation
    from openlp.core.ui import HideMode
    r = Registry(); live = r.get('live_controller'); songs = r.get('songs'); sm = r.get('service_manager'); U = 'http://127.0.0.1:4390'
    shutil.copytree(REMOTE, AppLocation.get_section_data_path('remotes'), dirs_exist_ok=True); out = Path(OUT) if OUT else None
    def http(method, path, **k):
        res = []; t = threading.Thread(target=lambda: res.append(requests.request(method, U + '/api/v2/' + path, timeout=20, **k))); t.start()
        while t.is_alive(): spin(10)
        return res[0]
    H = {'Authorization': http('POST', 'core/login', json={'username': 'openlp', 'password': 'prova-e2e'}).json()['token']}
    ids = {}
    for title, author, words in (('Gesù è la via', 'Anna Rossi', ('Cammino con te\nogni giorno', 'Sei la mia luce\nnella notte', 'Alleluia')), ('Canto del mattino', 'Bruno', ('Sorge il sole\nsu di noi', 'Gesù ci chiama')), ('Mattino di festa', '', ('Cantiamo insieme', 'Tutti in coro'))):
        ids[title] = http('POST', 'songs/', headers=H, json={'title': title, 'authors': [author] if author else [], 'verse_order': 'v1 c1 v2 c1' if len(words) == 3 else '', 'copyright': '', 'verses': [{'type': 'v' if n != 2 else 'c', 'number': '1' if n == 2 else str(n + 1), 'text': w} for n, w in enumerate(words)]}).json()['id']
    songs.add_to_service_remote([songs.create_item_from_id(ids['Mattino di festa']), True]); songs.add_to_service_remote([songs.create_item_from_id(ids['Canto del mattino']), True]); sm.service_items[0]['service_item'].notes = 'Attendere il pastore'; spin(300)
    view = QtWebEngineWidgets.QWebEngineView(); profile = QtWebEngineCore.QWebEngineProfile(f'e2e{time.time()}', view); profile.setHttpAcceptLanguage('it')
    page = QtWebEngineCore.QWebEnginePage(profile, view); view.setPage(page); view.resize(400, 780); view.show(); errors = []
    page.javaScriptConsoleMessage = lambda level, text, line, source: errors.append((text, line)) if level == QtWebEngineCore.QWebEnginePage.JavaScriptConsoleMessageLevel.ErrorMessageLevel and '401' not in text and '409' not in text else None
    def js(code):
        res = []; page.runJavaScript(f'JSON.stringify({code.strip().rstrip(";")})' if not code.endswith('; 1') else code, 0, lambda v: res.append(json.loads(v) if isinstance(v, str) and v else v)); n = 0
        while not res and n < 300: spin(10); n += 1
        return res[0] if res else None
    def until(code, ms=6000):
        for _ in range(ms // 50):
            if js(code): return True
            spin(50)
        print('   not reached:', code[:140], '|', js("document.getElementById('toast').textContent")); return False
    taps = [0]
    def tap(find):
        """Tap the middle of an element, like a finger: whatever covers it would get the tap"""
        spot = js(f"(() => {{ const e = {find}; if (!e) return null; const b = e.getBoundingClientRect(), x = b.x + b.width / 2, y = b.y + b.height / 2, top = document.elementFromPoint(x, y); return [x, y, b.width, b.height, !!top && (e === top || e.contains(top))]; }})()")
        if not spot or not spot[4]: print('   cannot tap', find, spot); return False
        target = view.focusProxy(); QtTest.QTest.mouseClick(target, QtCore.Qt.MouseButton.LeftButton, pos=QtCore.QPoint(round(spot[0]), round(spot[1]))); taps[0] += 1; spin(60); return spot[3] >= 44 and spot[2] >= 44
    def shot(name):
        if out: spin(300); view.grab().save(str(out / f'nr_{name}.png'))
    def type_text(text): js(f"(() => {{ const t = document.getElementById('text'); t.value = {text!r}; t.dispatchEvent(new Event('input')); return 1; }})()"); spin(250)
    row = lambda text, part='.go': f"[...document.querySelectorAll('section:not([hidden]) .row')].find(e => e.innerText.includes({text!r})).querySelector('{part}')"
    nav = lambda name: f"document.querySelector('nav [data-view={name}]')"
    titles = lambda: js("[...document.querySelectorAll('#results .row b')].map(e => e.textContent)")
    # The first page can still have the language of the system
    page.load(QtCore.QUrl(U + '/')); until("document.readyState === 'complete'"); js("localStorage.setItem('openlp-remote-tap', JSON.stringify('never'))"); page.triggerAction(QtWebEngineCore.QWebEnginePage.WebAction.Reload); spin(1500)
    check('the service is there without a login', until("document.querySelectorAll('#items .row').length === 2") and js("document.querySelector('#items').innerText.includes('Attendere il pastore')")); shot('1-service')
    # From the service: one tap. The first command asks for the login, and goes on after it.
    check('a tap in the service', tap(row('Mattino di festa'))); check('asks who it is', until("document.getElementById('login').open")); shot('2-login')
    js("document.getElementById('username').value='openlp'; document.getElementById('password').value='prova-e2e'; document.querySelector('#login form').requestSubmit(); 1")
    check('goes live after the login', until("document.body.dataset.view === 'live' && document.querySelectorAll('.slide').length === 2") and live.service_item.title == 'Mattino di festa'); check('remembered', js("localStorage.getItem('openlp-token') !== null")); shot('3-live')
    check('the green light', js("document.body.classList.contains('live') && document.getElementById('state').textContent === 'IN DIRETTA'"), js("document.getElementById('state').textContent"))
    tap("document.getElementById('next')"); check('next', until("document.querySelectorAll('.slide')[1].getAttribute('aria-current') === 'true'") and live.selected_row == 1, live.selected_row)
    tap("document.querySelectorAll('.slide')[0]"); spin(300); check('a tap on a slide', live.selected_row == 0, live.selected_row)
    check('what comes then', js("document.getElementById('next-item').textContent") == 'Poi: Canto del mattino'); tap("document.getElementById('next-item')"); check('and it is one tap', until("document.getElementById('title').textContent === 'Canto del mattino'") and live.service_item.title == 'Canto del mattino')
    # The title: from another page it only goes to the live one, there it is the switch between the slides and the desktop
    from openlp.core.ui import HideMode; what = "document.getElementById('what')"; hidden = lambda: live.current_hide_mode
    for other in ('search', 'more', 'service'):
        tap(nav(other)); until(f"document.body.dataset.view === {other!r}"); tap(what); spin(400); check(f'the title goes from {other} to live', js("document.body.dataset.view") == 'live' and hidden() is None, (js("document.body.dataset.view"), hidden()))
    tap(what); check('a tap on it shows the desktop', until("document.getElementById('state').textContent !== 'IN DIRETTA'") and hidden() == HideMode.Screen, hidden()); shot('title-desktop'); check('   and it tells what comes', js("document.getElementById('what').title") != '')
    tap(what); check('and again the slides', until("document.getElementById('state').textContent === 'IN DIRETTA'") and hidden() is None, hidden()); check('a browser has no switch of the app', js("document.getElementById('app-switch').hidden && document.getElementById('computer').hidden"))
    # From the search: open it, type, tap
    taps[0] = 0; tap(nav('search')); check('ready to type', js("document.activeElement.id") == 'text'); check('songs before typing', until("document.querySelectorAll('#results .row').length >= 3")); shot('4-search')
    type_text('gesu'); check('the title first, without the accent', until("document.querySelectorAll('#results .row').length === 2") and titles() == ['Gesù è la via', 'Canto del mattino'], titles()); check('and why the other one', js("document.querySelectorAll('#results .row')[1].innerText.includes('Gesù ci chiama')")); shot('5-found')
    check('big enough', tap(row('Gesù è la via'))); check('live in two taps', until("document.body.dataset.view === 'live' && document.getElementById('title').textContent === 'Gesù è la via'") and live.service_item.title == 'Gesù è la via' and taps[0] == 2, taps); check('it is not in the service', len(sm.service_items) == 2)
    check('the verses to jump to', js("[...document.querySelectorAll('#verses button')].map(e => e.textContent)") == ['V1', 'C1', 'V2', 'C1'], js("[...document.querySelectorAll('#verses button')].map(e => e.textContent)")); tap("document.querySelectorAll('#verses button')[2]"); spin(300); check('jumps', live.service_item.slides[live.selected_row]['verse'] == 'V2', live.selected_row); shot('6-verses')
    check('back to the service', js("document.getElementById('next-item').hidden") is True, js("document.getElementById('next-item').textContent"))
    tap(nav('search')); type_text('rossi via'); check('words in any order, and the author', until("document.querySelectorAll('#results .row').length === 1") and titles() == ['Gesù è la via'], titles()); type_text('matino'); check('a typing error', until("document.querySelectorAll('#results .row').length === 2"), titles())
    n = len(sm.service_items); check('add', tap(row('Canto del mattino', '.side'))); spin(500); check('added, and nothing else is live', len(sm.service_items) == n + 1 and live.service_item.title == 'Gesù è la via' and js("document.body.dataset.view") == 'search', len(sm.service_items))
    type_text('zzzz'); check('nothing found', until("!!document.querySelector('#results .empty')"), js("document.getElementById('results').innerText")); type_text(''); check('used recently', until("document.querySelector('#results h2').textContent === 'Usati di recente'") and titles()[0] == 'Canto del mattino', titles()); shot('7-recent')
    # The screen
    tap("document.getElementById('black')"); check('black', until("!document.getElementById('hidden').hidden && !document.body.classList.contains('live')") and live.current_hide_mode is not None); shot('8-black'); tap("document.getElementById('hidden')"); check('back', until("document.getElementById('hidden').hidden") and live.current_hide_mode is None)
    # Removing
    tap(nav('service')); until("document.querySelectorAll('#items .row').length === 3"); tap("document.getElementById('change')"); shot('9-remove'); keep = live.service_item.title; tap("document.querySelectorAll('#items .row')[0].querySelector('.side')"); check('removed just that one', until("document.querySelectorAll('#items .row').length === 2") and [i['service_item'].title for i in sm.service_items] == ['Canto del mattino'] * 2 and live.service_item.title == keep, [i['service_item'].title for i in sm.service_items]); tap("document.getElementById('change')")
    # Something on the computer
    live.add_service_manager_item(sm.service_items[1]['service_item'], 1); check('follows the computer', until("document.querySelectorAll('#items .row')[1].getAttribute('aria-current') === 'true' && document.getElementById('title').textContent === 'Canto del mattino'"))
    tap(nav('more')); spin(200); shot('10-more'); check('the version', js("document.getElementById('version').textContent") == 'Remote 1.5.0'); check('nothing too wide', js("document.documentElement.scrollWidth <= innerWidth"))
    view.resize(1100, 720); spin(300); tap(nav('search')); type_text('mattino'); until("document.querySelectorAll('#results .row').length === 2"); check('a tablet shows both', js("document.getElementById('live-view').offsetWidth > 300 && document.getElementById('search-view').offsetWidth > 300 && getComputedStyle(document.querySelector('nav [data-view=live]')).display === 'none'")); tap(row('Mattino di festa')); check('and stays in the search', until("document.getElementById('title').textContent === 'Mattino di festa'") and js("document.body.dataset.view") == 'search'); shot('11-tablet')
    # A Bible, and an item with pictures
    from openlp.plugins.bibles.lib.db import BibleDB; from openlp.core.lib.serviceitem import ServiceItem
    bibles = r.get('bibles'); m = bibles.plugin.manager; b = BibleDB(bibles.plugin, path=m.path, name='Prova', file=Path('Prova.sqlite')); [b.save_meta(k, v) for k, v in (('name', 'Prova'), ('language_id', 73), ('copyright', ''), ('permissions', ''))]
    book = b.create_book('Giovanni', 43, 2); [b.create_verse(book.id, c, v, f'Giovanni testo {c} {v}') for c in (1, 2, 3) for v in range(1, 37)]; b.session.commit(); m.reload_bibles(); bibles.reload_bibles()
    view.resize(400, 780); spin(300); tap(nav('search')); type_text('Giovanni 3:16'); check('a Bible verse', until("[...document.querySelectorAll('#results .row')].some(e => e.innerText.includes('testo 3 16'))"), js("document.getElementById('results').innerText")); tap(row('testo 3 16')); check('goes live', until("document.body.dataset.view === 'live' && document.getElementById('slides').innerText.includes('testo 3 16')"), js("document.getElementById('slides').innerText")); shot('12-bible')
    images = ServiceItem(r.get('images').plugin); images.title = 'Foto'; from PySide6.QtGui import QPixmap, QColor
    from openlp.core.lib.serviceitem import ItemCapabilities; images.add_capability(ItemCapabilities.HasThumbnails)
    for n, color in enumerate(('red', 'blue')):
        p = QPixmap(320, 180); p.fill(QColor(color)); f = Path(root) / f'{color}.png'; p.save(str(f)); images.add_from_image(f, color, thumbnail=f)
    live.add_service_item(images); check('pictures', until("document.querySelectorAll('.slide img').length === 2 && document.querySelectorAll('.slide img')[1].naturalWidth > 0"), (live.service_item.title, http('GET', 'controller/live-text').text[:300], http('GET', 'controller/live-items').text[:300], js("document.getElementById('slides').innerHTML.slice(0, 200)"))); tap("document.querySelectorAll('.slide')[1]"); spin(300); check('the second picture', live.selected_row == 1, live.selected_row); shot('13-pictures')
    end = "document.getElementById('interrupt')"; check('it can be ended', until(end + ".offsetWidth > 0") and tap(end)); check('it is closed, and stays so', until(end + ".hasAttribute('data-on')") and live.current_hide_mode is not None, live.current_hide_mode); shot('interrupted')
    live.on_slide_selected_next(); spin(400); check('   also when the next one is chosen', live.current_hide_mode is not None); tap(end); check('it goes on again', until("!" + end + ".hasAttribute('data-on')") and live.current_hide_mode is None, live.current_hide_mode)
    # A list which is loaded again between a finger and its tap would lose the tap
    view.resize(400, 780); tap(nav('service')); until("document.querySelectorAll('#items .row').length === 2"); js("(() => { window.first = document.querySelector('#items .row'); return 1; })()"); js("(() => { loadService(); loadService(); return 1; })()"); spin(400); check('the list stays when nothing has changed', js("window.first === document.querySelector('#items .row')"))
    # The connection which tells about the changes is blocked, and so is the way back of the login
    js("(() => { window.WebSocket = function () { throw new Error('blocked'); }; isConnected = false; connect = () => {}; return 1; })()"); live.set_hide_mode(HideMode.Blank); check('black without the connection', until("!document.getElementById('hidden').hidden", 3000)); tap("document.getElementById('hidden')"); check('and back', until("document.getElementById('hidden').hidden", 3000) and live.current_hide_mode is None)
    tap(row('Canto del mattino')); until("document.body.dataset.view === 'live' && document.querySelectorAll('.slide').length === 2 && document.getElementById('title').textContent === 'Canto del mattino'"); tap("document.getElementById('next')"); check('next without the connection', until("document.querySelectorAll('.slide')[1].getAttribute('aria-current') === 'true'", 3000) and live.selected_row == 1)
    js("(() => { openlpLogin.forget(); return 1; })()"); tap("document.getElementById('previous')"); check('asks again', until("document.getElementById('login').open")); js("(() => { document.getElementById('login').close(); return 1; })()"); spin(200); tap("document.getElementById('previous')"); check('and once more after the way back', until("document.getElementById('login').open")); js("(() => { document.getElementById('login').close(); return 1; })()")
    page.load(QtCore.QUrl(U + '/service')); check('the previous one is still there', until("document.getElementById('openlp-extras') && document.querySelectorAll('.service-item').length === 2", 9000)); check('with the way back', js("document.getElementById('openlp-extras').shadowRoot.querySelector('a[href=\"/?remote=new\"]').textContent") == 'Nuovo Remote')
    check('no errors in the page', not errors, errors)
boot.run(sys.argv[1], scenario, {'api/password': 'prova-e2e', 'api/authentication enabled': True, 'api/port': 4390, 'api/websocket port': 4391, 'api/ip address': '127.0.0.1', 'core/display on monitor': True, 'songs/add song from service': True}, web=True, timeout=85)
