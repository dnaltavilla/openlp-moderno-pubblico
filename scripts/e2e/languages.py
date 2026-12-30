# flake8: noqa
"""languages.py <repo> [folder for pictures]: songs in many alphabets from the remote to the screen, and the pages in every language"""
import sys, threading, json, requests; sys.path.insert(0, __file__.rsplit('\\',1)[0].rsplit('/',1)[0]); import boot
OUT = sys.argv[2] if len(sys.argv) > 2 else None; PORT = 4394
TEXTS = {'Arabic': ('باركي يا نفسي الرب', 'وكل ما في باطني ليبارك اسمه القدوس'), 'Hebrew': ('הללו את יהוה כל גוים', 'שבחוהו כל האמים'), 'Persian': ('خداوند شبان من است', 'محتاج به هیچ چیز نخواهم بود'), 'Russian': ('Господь — Пастырь мой', 'я ни в чем не буду нуждаться'),
         'Greek': ('Ο Κύριος είναι ο ποιμένας μου', 'δεν θα στερηθώ τίποτα'), 'Chinese': ('耶和华是我的牧者', '我必不致缺乏'), 'Japanese': ('主は私の羊飼い', '私は乏しいことがありません'), 'Korean': ('여호와는 나의 목자시니', '내게 부족함이 없으리로다'), 'Hindi': ('यहोवा मेरा चरवाहा है', 'मुझे कुछ घटी न होगी'),
         'Tamil': ('கர்த்தர் என் மேய்ப்பராயிருக்கிறார்', 'நான் தாழ்ச்சியடையேன்'), 'Thai': ('พระเจ้าทรงเลี้ยงดูข้าพเจ้าดุจเลี้ยงแกะ', 'ข้าพเจ้าจะไม่ขัดสน'), 'Amharic': ('እግዚአብሔር እረኛዬ ነው', 'የሚያሳጣኝም የለም'), 'Vietnamese': ('Đức Giê-hô-va là Đấng chăn giữ tôi', 'tôi sẽ chẳng thiếu thốn gì'), 'Georgian': ('უფალი ჩემი მწყემსია', 'არაფერი მომაკლდება')}
def scenario(check, spin, root):
    from PySide6 import QtCore, QtWebEngineCore, QtWebEngineWidgets
    from openlp.core.common.registry import Registry
    r = Registry(); live = r.get('live_controller'); songs = r.get('songs'); display = live.displays[0]; U = f'http://127.0.0.1:{PORT}'
    def http(method, path, **k):
        res = []; t = threading.Thread(target=lambda: res.append(requests.request(method, U + '/api/v2/' + path, timeout=20, **k))); t.start()
        while t.is_alive(): spin(10)
        return res[0]
    H = {'Authorization': http('POST', 'core/login', json={'username': 'openlp', 'password': 'prova-e2e'}).json()['token']}
    for name, (one, two) in ({} if '-pages' in sys.argv else TEXTS).items():
        made = http('POST', 'songs/parse', headers=H, json={'text': f'{one}\n\n1) {one}\n{two}\n\n2) {two}\n{one}'}).json()
        texts = [v['text'] for v in made.get('verses', [])]; saved = http('POST', 'songs/', headers=H, json={**made, 'authors': [name]}); number = saved.json().get('id')
        went = http('POST', 'plugins/songs/live', headers=H, json={'id': number}); spin(500)
        m = json.loads(display._run_javascript("""(() => { const s = Reveal.getCurrentSlide(), a = s.parentElement.getBoundingClientRect(), r = document.createRange(); const box = (word) => { const w = document.createTreeWalker(s, NodeFilter.SHOW_TEXT); while (w.nextNode()) { const i = w.currentNode.data.indexOf(word); if (i >= 0) { r.setStart(w.currentNode, i); r.setEnd(w.currentNode, i + word.length); return r.getBoundingClientRect().left; } } return null; };
            const words = %s; const b = s.getBoundingClientRect(); return JSON.stringify({text: s.innerText, first: box(words[0]), last: box(words[1]), inside: s.scrollWidth <= a.width + 2}); })()""" % json.dumps([one.split()[0], one.split()[-1]]), is_sync=True))
        found = http('GET', 'plugins/songs/search', headers=H, params={'text': two.split()[0]}).json(); rtl = name in ('Arabic', 'Hebrew', 'Persian')
        shown = m['text'].replace('\xa0', ' ')
        check(name, texts == [f'{one}\n{two}', f'{two}\n{one}'] and saved.status_code == 201 and went.status_code == 204 and one in shown and two in shown and m['inside'] and any(number in item for item in found), (texts, saved.text[:200], went.status_code, m, found))
        if ' ' in one and name != 'Thai': check(f'{name}: reads from the {"right" if rtl else "left"}', (m['first'] > m['last']) == rtl, m)
        if OUT and name in ('Arabic', 'Chinese', 'Hindi'): display.grab().save(f'{OUT}/{name}.png')
    # The pages
    view = QtWebEngineWidgets.QWebEngineView(); view.resize(420, 780); view.show(); pages = []
    def js(code):
        res = []; pages[-1].runJavaScript(code, 0, lambda v: res.append(v)); n = 0
        while not res and n < 300: spin(10); n += 1
        return res[0] if res else None
    for code in ('en', 'it', 'es', 'fr', 'de', 'pt', 'ro', 'ja') * (3 if '-pages' in sys.argv else 1):
        profile = QtWebEngineCore.QWebEngineProfile(f'e2e{code}', view); profile.setHttpAcceptLanguage(code); page = QtWebEngineCore.QWebEnginePage(profile, view); pages.append(page); view.setPage(page); bad = []; seen = {}
        for path in ('', 'presenter', 'song-editor', 'singers'):
            loop = QtCore.QEventLoop(); page.loadFinished.connect(loop.quit); QtCore.QTimer.singleShot(8000, loop.quit); page.load(QtCore.QUrl(f'{U}/{path}')); loop.exec(); page.loadFinished.disconnect(loop.quit)
            got = json.loads(js("""(() => { const missing = []; const walk = (a, b, k) => { for (const key in a) { if (typeof a[key] === 'object') { walk(a[key], b[key] || {}, k + key + '.'); continue; } if (!(key in b) || !b[key]) { missing.push(k + key); } if (openlpTexts.isMissing(a[key])) { missing.push('no line: ' + a[key]); }
                if ((a[key].match(/\\{\\w+\\}/g) || []).join() !== (b[key].match(/\\{\\w+\\}/g) || []).join()) { missing.push('place: ' + key); } } }; walk(TEXTS.en, T, ''); walk(TEXTS.en, TEXTS.it, 'it.'); return JSON.stringify({lang: document.documentElement.lang, missing, words: document.body.innerText.slice(0, 300), wide: document.documentElement.scrollWidth > innerWidth, sample: T.login || T.follow}); })()""") or json.dumps({'missing': ['no answer'], 'state': js("JSON.stringify([document.readyState, location.href, typeof openlpTexts, typeof openlpLogin, performance.getEntriesByType('resource').map(e => [e.name, Math.round(e.duration), e.transferSize])])")}))
            seen[path] = got.get('sample')
            if got['missing'] or got['lang'] != ('en' if code == 'ja' else code) or got['wide']: bad.append((path, got))
        check(f'pages in {code}', not bad, bad); print('  ', seen)
        if OUT and code in ('de', 'ro'): view.grab().save(f'{OUT}/page_{code}.png')
    check('every line has every language', js("openlpTexts.rows.every(row => row.length === openlpTexts.languages.length + 1 && row.every(Boolean)) && new Set(openlpTexts.rows.map(row => row[0])).size === openlpTexts.rows.length"))
    # The screen of another computer has its own server, which allows less
    r.get('screen_share_form') if False else None
boot.run(sys.argv[1], scenario, {'api/port': PORT, 'api/websocket port': PORT + 1, 'api/password': 'prova-e2e', 'core/display on monitor': True}, web=True, timeout=110)
