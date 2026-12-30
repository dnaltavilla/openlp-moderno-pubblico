# flake8: noqa
"""stageview.py <repo> [folder for pictures]: the pages for the stage and for the chords, reached from the web remote and back, in a real browser"""
import json, os, sys; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import boot
OUT = (sys.argv + [None])[2]
def scenario(check, spin, root):
    from pathlib import Path
    from PySide6 import QtCore, QtTest, QtWebEngineCore, QtWebEngineWidgets
    from openlp.core.common.registry import Registry
    from openlp.plugins.songs.lib.db import Song, Author
    r = Registry(); live = r.get('live_controller'); songs = r.get('songs'); U = 'http://127.0.0.1:4390'; manager = r.get('songs_manager') if 'songs_manager' in r.service_list else songs.plugin.manager
    def add(title, verses, order):
        xml = "<?xml version='1.0' encoding='UTF-8'?><song version='1.0'><lyrics>" + ''.join(f'<verse type="{k}" label="{n}"><![CDATA[{t}]]></verse>' for k, n, t in verses) + '</lyrics></song>'
        song = Song(); song.title = title; song.alternate_title = ''; song.lyrics = xml; song.verse_order = order; song.search_title = title.lower() + '@'; song.search_lyrics = title; song.copyright = ''; song.comments = ''; song.ccli_number = ''; song.theme_name = ''; manager.save_object(song); return song.id
    first = add('Prova accordi', [('v', '1', '[D]Riga di [A/C#]prova\nsecon[Bm7]da riga [x2]'), ('c', '1', '[G]Coro di [D]prova'), ('v', '2', 'Senza accordi')], 'v1 c1 v2 c1'); second = add('Dopo', [('v', '1', 'Altro canto')], '')
    songs.add_to_service_remote([songs.create_item_from_id(first), True]); songs.add_to_service_remote([songs.create_item_from_id(second), True]); spin(300); r.get('service_manager').set_item(0); spin(600)
    view = QtWebEngineWidgets.QWebEngineView(); profile = QtWebEngineCore.QWebEngineProfile('e2e', view); profile.setHttpAcceptLanguage('it'); page = QtWebEngineCore.QWebEnginePage(profile, view); view.setPage(page); view.resize(400, 780); view.show(); errors = []
    page.javaScriptConsoleMessage = lambda level, text, line, source: errors.append((text, line)) if level == QtWebEngineCore.QWebEnginePage.JavaScriptConsoleMessageLevel.ErrorMessageLevel and '401' not in text else None
    def js(code):
        res = []; page.runJavaScript(f'JSON.stringify({code})', 0, lambda v: res.append(json.loads(v) if isinstance(v, str) and v else v)); n = 0
        while not res and n < 300: spin(10); n += 1
        return res[0] if res else None
    def until(code, ms=7000):
        for _ in range(ms // 50):
            if js(code): return True
            spin(50)
        print('   not reached:', code[:150]); return False
    def tap(selector):
        if js("document.body.classList.contains('idle')"): QtTest.QTest.mouseClick(view.focusProxy(), QtCore.Qt.MouseButton.LeftButton, pos=QtCore.QPoint(200, 300)); spin(400)
        spot = js(f"(() => {{ const e = document.querySelector({selector!r}); if (!e) return null; e.scrollIntoView({{block: 'center'}}); const b = e.getBoundingClientRect(), x = b.x + b.width / 2, y = b.y + b.height / 2, top = document.elementFromPoint(x, y); return [x, y, b.height, !!top && (e === top || e.contains(top))]; }})()")
        if not spot or not spot[3]: print('   cannot tap', selector, spot); return False
        QtTest.QTest.mouseClick(view.focusProxy(), QtCore.Qt.MouseButton.LeftButton, pos=QtCore.QPoint(round(spot[0]), round(spot[1]))); spin(100); return spot[2] >= 43
    def shot(name):
        if OUT: spin(300); view.grab().save(str(Path(OUT) / f'stage_{name}.png'))
    text = lambda selector: js(f"(document.querySelector({selector!r}) || {{innerText: ''}}).innerText")
    old = "document.querySelector('app-root') || document.querySelector('mat-sidenav, .mat-toolbar')"
    page.load(QtCore.QUrl(U + '/')); check('the remote', until("document.querySelectorAll('#items .row').length === 2")); page.triggerAction(QtWebEngineCore.QWebEnginePage.WebAction.Reload); spin(1200)
    tap('nav [data-view=more]'); check('no link to the old remote', js("!document.querySelector('a[href=\"/service\"]') && !document.body.innerText.includes('classico')")); check('to the stage', tap('a[href="/stage"]') and until("location.pathname === '/stage' && document.querySelectorAll('#slide p').length === 2"))
    check('it is a new page', js(f"!({old})")); check('the words without chords', text('#slide') and '[D]' not in text('#slide') and 'seconda riga' in text('#slide'), text('#slide')); check('the order', js("[...document.querySelectorAll('#order span')].map(e => e.textContent)") == ['Strofa 1', 'Coro 1', 'Strofa 2', 'Coro 1'], js("[...document.querySelectorAll('#order span')].map(e => e.textContent)"))
    check('what comes next', 'Coro di prova' in text('#following') and 'Senza accordi' in text('#following'), text('#following')); check('the clock', js("/^\\d\\d:\\d\\d$/.test(document.getElementById('clock').textContent)"), text('#clock')); shot('phone')
    live.on_slide_selected_next(); check('follows at once', until("document.querySelector('#slide').innerText.includes('Coro')", 1500)); check('one verse is marked', js("[...document.querySelectorAll('#order span')].findIndex(e => e.hasAttribute('aria-current'))") == 1)
    check('to the chords', tap('#chords') and until("location.pathname === '/chords' && document.querySelectorAll('#slide .part b').length > 1")); chords = lambda: js("[...document.querySelectorAll('#slide .part b')].map(e => e.textContent).filter(Boolean)"); check('the chords', chords() == ['G', 'D'], chords()); shot('chords')
    check('one semitone', tap('#up') and until("[...document.querySelectorAll('#slide .part b')].some(e => /^(G#|Ab)$/.test(e.textContent))"), chords()); tap('#key'); check('and back', until("[...document.querySelectorAll('#slide .part b')].some(e => e.textContent === 'G')"), chords())
    live.on_slide_selected_previous(); until("document.querySelector('#slide').innerText.includes('Riga')"); check('chords in a word, and no remark lost', chords() == ['D', 'A/C#', 'Bm7'] and '[x2]' in text('#slide') and js("[...document.querySelectorAll('#slide .word')].map(e => [...e.querySelectorAll('.part')].map(p => p.lastChild.textContent).join(''))").count('seconda') == 1, (chords(), text('#slide')))
    view.resize(1280, 720); spin(400); shot('chords_wide'); check('nothing goes out on the side', js("document.getElementById('scroller').scrollWidth <= document.getElementById('scroller').clientWidth")); before = js("getComputedStyle(document.getElementById('slide')).fontSize"); tap('#bigger'); check('bigger', js("getComputedStyle(document.getElementById('slide')).fontSize") != before)
    check('the buttons go away', until("document.body.classList.contains('idle') && getComputedStyle(document.querySelector('nav')).pointerEvents === 'none'", 9000)); spin(400); shot('idle')
    r.get('service_manager').set_item(1); check('the other song', until("document.querySelector('#slide').innerText.includes('Altro canto') && document.getElementById('title').textContent === 'Dopo'"))
    r.get('service_manager').set_item(0); check('what comes after it', until("document.getElementById('title').textContent === 'Prova accordi'")); [live.on_slide_selected_next() or spin(150) for _ in range(3)]; check('the next item is told', until("!document.getElementById('next-item').hidden && document.getElementById('next-item').textContent === 'Poi: Dopo'"), text('#next-item'))
    QtTest.QTest.mouseClick(view.focusProxy(), QtCore.Qt.MouseButton.LeftButton, pos=QtCore.QPoint(300, 300)); check('the buttons come back', until("!document.body.classList.contains('idle')", 2000))
    check('back to the new remote', tap('#remote') and until("location.pathname === '/' && document.querySelectorAll('#items .row').length === 2") and js(f"!({old})")); check('no errors in the page', not errors, errors)
boot.run(sys.argv[1], scenario, {'api/twelve hour': False, 'api/authentication enabled': False, 'api/port': 4390, 'api/websocket port': 4391, 'api/ip address': '127.0.0.1', 'core/display on monitor': True, 'songs/add song from service': True}, web=True, timeout=85)
