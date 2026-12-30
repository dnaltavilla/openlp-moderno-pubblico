# flake8: noqa
"""custom.py <repo> [folder for pictures] ["look" or "keys", which can run at the same time]: the look, the language, what stays where it is, the buttons and the themes of the web remote, on a phone, with real taps"""
import json, os, sys, threading, requests; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import boot
OUT = sys.argv[2] if len(sys.argv) > 2 else None
PART = sys.argv[3] if len(sys.argv) > 3 else ''
PORT = 4386 if PART == 'keys' else 4390
def scenario(check, spin, root):
    from pathlib import Path
    from PySide6 import QtCore, QtTest, QtWebEngineCore, QtWebEngineWidgets
    from openlp.core.common.registry import Registry
    from openlp.core.lib.serviceitem import ServiceItem
    from openlp.core.ui import HideMode
    r = Registry(); live = r.get('live_controller'); songs = r.get('songs'); sm = r.get('service_manager'); tm = r.get('theme_manager'); s = r.get('settings'); U = f'http://127.0.0.1:{PORT}'
    def http(method, path, **k):
        res = []; t = threading.Thread(target=lambda: res.append(requests.request(method, U + '/api/v2/' + path, timeout=20, **k))); t.start()
        while t.is_alive(): spin(10)
        return res[0]
    H = {'Authorization': http('POST', 'core/login', json={'username': 'openlp', 'password': 'prova-e2e'}).json()['token']}
    from openlp.core.lib.theme import Theme
    for name, color in (('Rosso', '#aa2222'), ('Verde', '#22aa22')):
        theme = Theme(); theme.theme_name = name; theme.background_type = 'solid'; theme.background_color = color; tm.save_theme(theme); 
    tm.load_themes(); spin(300)
    def song(title, count): return http('POST', 'songs/', headers=H, json={'title': title, 'authors': [], 'verse_order': '', 'copyright': '', 'verses': [{'type': 'v', 'number': str(n + 1), 'text': f'Riga uno {n}\nRiga due {n}'} for n in range(count)]}).json()['id']
    long, other = song('Canto lungo', 14), song('Altro canto', 2)
    for one in (long, other): songs.add_to_service_remote([songs.create_item_from_id(one), True])
    view = QtWebEngineWidgets.QWebEngineView(); profile = QtWebEngineCore.QWebEngineProfile('e2e', view); profile.setHttpAcceptLanguage('it')
    page = QtWebEngineCore.QWebEnginePage(profile, view); view.setPage(page); view.resize(412, 800); view.show(); errors = []
    page.javaScriptConsoleMessage = lambda level, text, line, source: errors.append((text, line)) if level == QtWebEngineCore.QWebEnginePage.JavaScriptConsoleMessageLevel.ErrorMessageLevel and '401' not in text and '404' not in text else None
    def js(code):
        res = []; page.runJavaScript(f'JSON.stringify({code})', 0, lambda v: res.append(json.loads(v) if isinstance(v, str) and v else v)); n = 0
        while not res and n < 300: spin(10); n += 1
        return res[0] if res else None
    def until(code, ms=6000):
        for _ in range(ms // 50):
            if js(code): return True
            spin(50)
        print('   not reached:', code[:140]); return False
    def tap(find):
        spot = js(f"(() => {{ const e = {find}; if (!e) return null; e.scrollIntoView({{block: 'nearest'}}); const b = e.getBoundingClientRect(), x = b.x + b.width / 2, y = b.y + b.height / 2, top = document.elementFromPoint(x, y); return [x, y, b.width, b.height, !!top && (e === top || e.contains(top))]; }})()")
        if not spot or not spot[4]: print('   cannot tap', find, spot); return False
        QtTest.QTest.mouseClick(view.focusProxy(), QtCore.Qt.MouseButton.LeftButton, pos=QtCore.QPoint(round(spot[0]), round(spot[1]))); spin(80); return spot[3] >= 44
    def shot(name):
        if OUT: spin(300); view.grab().save(f'{OUT}/cu_{name}.png')
    def choose(find, value): js(f"(() => {{ const e = {find}; e.value = {value!r}; e.dispatchEvent(new Event('change')); e.dispatchEvent(new Event('input')); return 1; }})()"); spin(150)
    ID = lambda name: f"document.getElementById('{name}')"; nav = lambda name: f"document.querySelector('nav [data-view={name}]')"
    def load(path): 
        loop = QtCore.QEventLoop(); page.loadFinished.connect(loop.quit); QtCore.QTimer.singleShot(8000, loop.quit); page.load(QtCore.QUrl(U + path)); loop.exec(); page.loadFinished.disconnect(loop.quit); spin(300)
    back = lambda: js("getComputedStyle(document.body).backgroundColor")
    load('/'); token = H['Authorization']; js(f"(() => {{ openlpLogin.set({token!r}, true); return 1; }})()"); load('/')
    live.add_service_manager_item(sm.service_items[0]['service_item'], 0); tap(nav('live')); until("document.querySelectorAll('.slide').length === 14")
    if PART != 'keys':
        # What was wrong on the phone: the row of the verses was squeezed by a long song
        size = js("(() => { const v = document.getElementById('verses'), b = v.querySelector('button').getBoundingClientRect(), p = v.getBoundingClientRect(), t = document.getElementById('tools').getBoundingClientRect(); return [b.height, p.height, b.bottom <= p.bottom && b.top >= p.top, t.top >= p.bottom - 1, t.height]; })()")
        check('the verses are not cut', size[0] >= 44 and size[1] >= size[0] and size[2] and size[3] and size[4] >= 44, size); check('nothing too wide', js("document.documentElement.scrollWidth <= innerWidth")); shot('1-live')
        # The look
        start = js("document.documentElement.dataset.look"); tap(nav('more')); choose(ID('look'), 'light'); check('light', back() == 'rgb(236, 239, 246)', back()); shot('2-light'); tap(nav('live')); shot('3-light-live')
        load('/song-editor'); check('light in the songs too', back() == 'rgb(236, 239, 246)', back()); check('the way back is a button at the top', js("(() => { const b = document.getElementById('remote').getBoundingClientRect(); return b.top < 20 && b.height >= 44 && b.left < 20; })()"), js("JSON.stringify(document.getElementById('remote').getBoundingClientRect())")); until("!!document.querySelector('#songs button')"); shot('4-songs')
        tap("document.querySelector('#songs button')"); until("!document.getElementById('editor').hidden"); shot('5-song'); js("(() => { changed = false; return 1; })()"); check('nothing too wide in the editor', js("document.documentElement.scrollWidth <= innerWidth"))
        for path in ('/singers', '/presenter'): load(path); check(f'light in {path}', back() == 'rgb(236, 239, 246)', back()); shot('6' + path.replace('/', '-'))
        load('/'); tap(nav('more')); choose(ID('look'), 'dark'); check('dark', back() == 'rgb(18, 22, 27)', back()); load('/song-editor'); until("!!document.querySelector('#songs button')"); check('dark in the songs', back() == 'rgb(18, 22, 27)', back()); tap("document.querySelector('#songs button')"); until("!document.getElementById('editor').hidden"); shot('7-song-dark'); js("(() => { changed = false; return 1; })()")
        load('/'); tap(nav('more')); choose(ID('look'), ''); check('automatic again', js("document.documentElement.dataset.look") == start)
        for path in ('/singers', '/presenter'): load(path); check(f'dark as usual in {path}', back() == 'rgb(16, 20, 24)', back())
        # The language
        load('/'); tap(nav('more')); check('Italian phone', js("document.querySelector('nav span').textContent") == 'Scaletta'); choose(ID('page-language'), 'en'); spin(800); until("document.readyState === 'complete' && document.documentElement.lang === 'en'")
        check('English, and still in the same place', js("[document.querySelector('nav span').textContent, document.body.dataset.view, document.getElementById('next').textContent]") == ['Service', 'more', 'Next'], js("[document.querySelector('nav span').textContent, document.body.dataset.view]")); shot('8-english')
        load('/song-editor'); check('English in the songs', js("document.querySelector('h1').textContent") == 'Songs'); load('/singers'); check('English for the singers', js("document.getElementById('follow').textContent") == 'Follow the slides'); load('/'); check('remembered', js("document.documentElement.lang") == 'en')
        tap(nav('more')); choose(ID('page-language'), ''); spin(800); until("document.documentElement.lang === 'it'")
    if PART != 'look':
        # Whoever looks at another verse is left alone. This is also asked for every 5 seconds, and after every tap.
        from PySide6 import QtGui
        top = lambda: js("document.getElementById('live-view').scrollTop"); shown = lambda: js("document.getElementById('to-live').classList.contains('shown')"); seen = lambda n: js(f"(() => {{ const v = document.getElementById('live-view').getBoundingClientRect(), b = document.querySelectorAll('.slide')[{n}].getBoundingClientRect(); return b.top >= v.top + 40 && b.bottom <= v.bottom + 1; }})()")
        def wheel(steps):
            for _ in range(abs(steps)):
                w = view.focusProxy(); at = QtCore.QPointF(200, 400); d = 120 if steps > 0 else -120
                QtCore.QCoreApplication.sendEvent(w, QtGui.QWheelEvent(at, w.mapToGlobal(at), QtCore.QPoint(0, d), QtCore.QPoint(0, d), QtCore.Qt.MouseButton.NoButton, QtCore.Qt.KeyboardModifier.NoModifier, QtCore.Qt.ScrollPhase.NoScrollPhase, False)); spin(40)
            spin(500)
        slide = lambda n: f"document.querySelectorAll('.slide')[{n}]"
        tap(nav('live')); until("document.querySelectorAll('.slide').length === 14"); tap(slide(5)); spin(100); before = top(); spin(1500); check('a tap does not move the page', live.selected_row == 5 and abs(top() - before) < 2, (live.selected_row, before, top()))
        wheel(-11); far = top(); check('scrolled by hand', far > before + 200 and shown(), (before, far, shown())); spin(6500); check('it stays where it was put', abs(top() - far) < 2, (far, top())); shot('8b-away')
        live.on_slide_selected_index([6]); spin(1500); check('also when the computer changes the slide', live.selected_row == 6 and abs(top() - far) < 2, (live.selected_row, far, top()))
        tap(ID('to-live')); spin(1300); check('back to what is live', seen(6) and not shown(), top()); wheel(8); tap(ID('next')); spin(1500); check('Next goes there', live.selected_row == 7 and seen(7) and seen(8), (live.selected_row, top()))
        spin(1600); live.on_slide_selected_index([10]); spin(1700); check('it follows whoever does not scroll', seen(10) and seen(11), top()); tap("document.querySelector('#verses button')"); spin(1500); check('the row of the verses goes there', live.selected_row == 0 and seen(0), top())
        # The buttons at the bottom
        names = lambda: js("[...document.querySelectorAll('#bar > div')].map(line => [...line.children].map(e => e.textContent))"); usual = names(); check('the usual buttons', usual == [['Indietro', 'Schermo nero', 'Avanti']], usual)
        tap(nav('more')); tap(ID('keys-open')); check('the window of the buttons', js("document.getElementById('keys-dialog').open")); shot('9-keys')
        field = lambda name: f"(document.querySelector('#keys-one [aria-label=\"{name}\"]') || ([...document.querySelectorAll('#keys-one label')].find(e => e.querySelector('span').textContent === '{name}') || document).querySelector('select, input'))"; sample = lambda n: f"document.querySelectorAll('#keys-sample button')[{n}]"
        choose(field('Funzione'), 'next'); check('two never do the same: they exchange it', names() == [['Avanti', 'Schermo nero', 'Indietro']], names())
        tap(sample(1)); choose(field('Funzione'), 'theme'); check('clear names', names()[0][1] == 'Mostra sfondo', names()); choose(field('Larghezza'), 'large'); choose(field('Colore'), 'green'); tap(sample(2)); choose(field('Funzione'), 'item'); choose(field('Nome'), 'Dopo')
        for action in ('chorus', 'start', 'blank'): tap(ID('keys-add')); choose(field('Funzione'), action)
        check('six buttons, in two lines', names() == [['Inizio del brano', 'Schermo nero'], ['Avanti', 'Mostra sfondo', 'Dopo', 'Ritornello']], names()); shot('10-keys-changed')
        tap(field('Sposta a sinistra')); tap(field('Sposta giù')); check('no room for more than five', names()[1][0] == 'Schermo nero' and len(names()[1]) == 5, names()); tap(sample(0)); check('no room', js(f"{field('Sposta giù')}.disabled")); tap(sample(1)); tap(field('Sposta su')); check('moved', names() == [['Schermo nero', 'Inizio del brano'], ['Avanti', 'Mostra sfondo', 'Dopo', 'Ritornello']], names())
        while not js("document.getElementById('keys-add').disabled"): js("(() => { document.getElementById('keys-add').click(); return 1; })()")
        everything = [name for line in names() for name in line]; check('all of them', len(everything) == len(set(everything)) == 13 and len(names()) <= 3, names()); shot('10b-all'); fits = "[...document.querySelectorAll('#bar button')].filter(e => e.scrollWidth > e.clientWidth + 1 || e.scrollHeight > e.clientHeight + 1 || e.offsetHeight < 44).map(e => e.textContent)"
        check('no word in two pieces', not js("[...document.querySelectorAll('.keys .broken')].filter(e => e.offsetWidth).map(e => e.textContent)"), js("[...document.querySelectorAll('.keys .broken')].map(e => e.textContent)"))
        check('none is cut', js(fits) == [] and js("document.documentElement.scrollWidth <= innerWidth"), js(fits))
        for _ in range(7): js("(() => { document.querySelector('#key-remove').click(); return 1; })()"); js("(() => { const all = document.querySelectorAll('#keys-sample button'); all[all.length - 1].click(); return 1; })()")
        tap(ID('keys-reset')); choose(field('Funzione'), 'chorus'); tap(sample(1)); choose(field('Funzione'), 'theme'); tap(ID('keys-add')); choose(field('Funzione'), 'item'); tap(ID('keys-add')); choose(field('Funzione'), 'itemBack'); js("(() => { document.getElementById('keys-tall').click(); return 1; })()"); spin(200); tap(ID('keys-close'))
        mine = names(); check('mine', mine == [['Elemento prima'], ['Ritornello', 'Mostra sfondo', 'Avanti', 'Elemento dopo']], mine); check('not cut', js(fits) == [], js(fits)); load('/'); check('still there after opening it again', names() == mine, names()); until("!document.getElementById('next').disabled")
        check('without a chorus it is off', js("document.getElementById('key-chorus').disabled")); row = live.selected_row; tap(ID('next')); spin(400); check('next', live.selected_row == row + 1, live.selected_row); tap(ID('key-theme')); spin(400); check('only the background', live.current_hide_mode == HideMode.Theme, live.current_hide_mode)
        check('now it hides the background', until("document.getElementById('key-theme').getAttribute('aria-pressed') === 'true' && document.getElementById('key-theme').textContent === 'Nascondi sfondo'") and js("document.getElementById('hidden').textContent").startswith('Solo sfondo')); shot('11-background'); tap(ID('key-theme')); spin(400); check('and back', live.current_hide_mode is None and until("document.getElementById('key-theme').textContent === 'Mostra sfondo'"), live.current_hide_mode)
        until("!document.getElementById('key-item').disabled"); tap(ID('key-item')); spin(500); check('the next item', live.service_item.title == 'Altro canto', live.service_item.title); until("!document.getElementById('key-item-back').disabled"); tap(ID('key-item-back')); spin(500); check('the previous item', live.service_item.title == 'Canto lungo', live.service_item.title); shot('11-own-keys')
        # A song with a chorus
        sung = http('POST', 'songs/', headers=H, json={'title': 'Con coro', 'authors': [], 'verse_order': 'v1 c1 v2 c1', 'copyright': '', 'verses': [{'type': t, 'number': n, 'text': f'Testo {t}{n}'} for t, n in (('v', '1'), ('c', '1'), ('v', '2'))]}).json()['id']
        songs.add_to_service_remote([songs.create_item_from_id(sung), True]); live.add_service_manager_item(sm.service_items[2]['service_item'], 0); until("document.querySelectorAll('.slide').length === 4 && !document.getElementById('key-chorus').disabled"); rows = []
        for _ in range(3): tap(ID('key-chorus')); spin(500); rows.append(live.selected_row)
        check('the chorus, the next one, and the first one again', rows == [1, 3, 1], rows); sm.remove_item(sm.service_items[2]['service_item'].unique_identifier); spin(300); live.add_service_manager_item(sm.service_items[1]['service_item'], 0); spin(500)
        tap(nav('more')); tap(ID('keys-open')); tap(ID('keys-reset')); tap(ID('keys-close')); check('as at the beginning', names() == usual, names())
        # What an older version has saved, and what makes no sense
        js("(() => { localStorage.setItem('openlp-remote-keys', '[{\"action\":\"previous\",\"size\":\"medium\",\"color\":\"\",\"name\":\"\"},{\"action\":\"theme\",\"size\":\"small\",\"color\":\"\",\"name\":\"Mio\"},{\"action\":\"next\",\"size\":\"large\",\"color\":\"blue\",\"name\":\"\"}]'); return 1; })()"); load('/'); check('the buttons of the version before stay', names() == [['Indietro', 'Mio', 'Avanti']], names())
        for wrong in ('[{\"action\":\"nothing\"},null,3]', '[[]]', '[]', '{}', '[[{\"action\":\"toString\",\"size\":\"small\",\"color\":\"\"}]]'): js(f"(() => {{ localStorage.setItem('openlp-remote-keys', {wrong!r}); return 1; }})()"); load('/'); check('what is not understood is ignored', names() == usual, (wrong, names()))
        until("!document.getElementById('next').disabled"); tap(ID('black')); spin(400); check('black', live.current_hide_mode == HideMode.Blank); until("document.getElementById('black').textContent === 'Mostra schermo'"); tap(ID('black')); spin(400); check('shown again', live.current_hide_mode is None)
    if PART != 'keys':
        live.add_service_manager_item(sm.service_items[1]['service_item'], 0); spin(500)
        # The themes, with every theme level
        theme = lambda: live.service_item.get_theme_data().theme_name; display = live.displays[0]
        pick = lambda name: f"[...document.querySelectorAll('#theme-list button')].find(e => e.textContent === {name!r})"
        tap(nav('live')); until("!document.getElementById('theme').hidden"); first = theme(); tap(ID('theme')); until("document.getElementById('theme-dialog').open"); check('all the themes', until("document.querySelectorAll('#theme-list button').length === 2"), js("document.getElementById('theme-list').textContent")); shot('12-themes')
        for level in (1, 2, 3):
            s.setValue('themes/theme level', level); check(f'level {level}: only this one', tap(pick('Rosso')) and until("[...document.querySelectorAll('#theme-list [aria-pressed=true]')].map(e => e.textContent).join() === 'Rosso'") and theme() == 'Rosso' and tm.global_theme == first, (theme(), tm.global_theme))
            check(f'level {level}: the other song stays as it is', sm.service_items[0]['service_item'].get_theme_data().theme_name != 'Rosso'); tap(ID('theme-usual')); spin(500); check(f'level {level}: the usual one again', theme() == first, theme())
        tap(pick('Verde')); spin(400); saved = json.loads(json.dumps(sm.service_items[1]['service_item'].get_service_repr(False), default=str)); again = ServiceItem(); again.set_from_service({'serviceitem': saved}); check('saved with the service', again.chosen_theme == 'Verde', saved['header'].get('chosen_theme'))
        spin(600); check('on the screen at once', '34, 170, 34' in str(display._run_javascript("[...document.querySelectorAll('*')].map(e => getComputedStyle(e).backgroundColor).filter(c => c === 'rgb(34, 170, 34)').join()", is_sync=True)))
        s.setValue('themes/theme level', 1); tap(ID('theme-all')); tap(pick('Rosso')); spin(700); check('everything', theme() == 'Rosso' and tm.global_theme == 'Rosso' and sm.service_items[0]['service_item'].get_theme_data().theme_name == 'Rosso' and live.service_item.title == 'Altro canto' and not live.service_item.chosen_theme, (theme(), tm.global_theme)); check('the window is still open', js("document.getElementById('theme-dialog').open"), js("document.getElementById('toast').textContent")); tap(ID('theme-close'))
        check('without a login nothing changes', http('POST', 'controller/theme-choice', json={'theme': 'Verde'}).status_code == 401 and theme() == 'Rosso'); check('bad requests', [http('POST', 'controller/theme-choice', headers=H, json=b).status_code for b in ({'theme': 'Non c’è'}, {'theme': 5}, {'for_all': True}, {'theme': None, 'for_all': True})] == [404, 400, 400, 400]); check('a wrong action', http('POST', 'controller/progress', headers=H, json={'action': 5}).status_code == 400)
    check('no errors in the pages', not errors, errors)
boot.run(sys.argv[1], scenario, {'api/password': 'prova-e2e', 'api/authentication enabled': True, 'api/port': PORT, 'api/websocket port': PORT + 1, 'api/ip address': '127.0.0.1', 'core/display on monitor': True}, web=True, timeout=160)
