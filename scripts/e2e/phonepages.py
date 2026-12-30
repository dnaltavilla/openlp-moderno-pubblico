# flake8: noqa
"""phonepages.py <repo> [folder for pictures] [site]: the pages of the phone, after the computer has forgotten it. It gets in with a code everywhere, reads a photo, and sends a new song live. With "site" it also searches on Innari.it"""
import sys, threading, json, base64, requests; sys.path.insert(0, __file__.replace('\\', '/').rsplit('/', 1)[0]); import boot
OUT = sys.argv[2] if len(sys.argv) > 2 and sys.argv[2] != 'site' else None; SITE = 'site' in sys.argv
def scenario(check, spin, root):
    from PySide6 import QtCore, QtWebEngineCore, QtWebEngineWidgets
    from openlp.core.common.registry import Registry
    from openlp.core.api import pairing
    from openlp.plugins.songs.lib.db import Song
    r = Registry(); live = r.get('live_controller'); songs = r.get('songs'); U = 'http://127.0.0.1:4416'
    view = QtWebEngineWidgets.QWebEngineView(); profile = QtWebEngineCore.QWebEngineProfile('e2e', view); profile.setHttpAcceptLanguage('it'); profile.setHttpUserAgent('Mozilla/5.0 (Linux; Android 10; K) AppleWebKit/537.36 Chrome/134.0.0.0 Mobile Safari/537.36')
    page = QtWebEngineCore.QWebEnginePage(profile, view); view.setPage(page); view.resize(400, 780); view.show()
    # The language of the pages
    script = QtWebEngineCore.QWebEngineScript(); script.setWorldId(0); script.setInjectionPoint(QtWebEngineCore.QWebEngineScript.InjectionPoint.DocumentCreation)
    script.setSourceCode("Object.defineProperty(navigator, 'languages', {get: () => ['it']}); Object.defineProperty(navigator, 'language', {get: () => 'it'});"); profile.scripts().insert(script)
    def js(code):
        res = []; page.runJavaScript(code, 0, res.append); n = 0
        while not res and n < 300: spin(10); n += 1
        return res[0] if res else None
    def until(code, ms=8000):
        for _ in range(ms // 50):
            if js(code): return True
            spin(50)
        print('   not reached:', code[:120], '| at', js('location.href'), '|', js("document.body.innerText.slice(0, 300)")); return False
    def shot(name):
        if OUT: spin(250); view.grab().save(f'{OUT}/{name}.png')
    G = "document.getElementById"; shown = lambda i: f"{G}('{i}') && {G}('{i}').getClientRects().length > 0"
    open_page = lambda path: (page.load(QtCore.QUrl(U + path)), spin(700))
    old = "localStorage.setItem('openlp-token', 'forgotten-by-the-computer'); 1"
    print('--- Present: a late answer to the old login comes while the code is accepted')
    open_page('/presenter'); js(old)
    script2 = QtWebEngineCore.QWebEngineScript(); script2.setName('late'); script2.setWorldId(0); script2.setInjectionPoint(QtWebEngineCore.QWebEngineScript.InjectionPoint.DocumentCreation)
    # The first answer starts the login with the code, and the second one comes before it has ended
    script2.setSourceCode("""(() => { localStorage.setItem('openlp-token', 'forgotten-by-the-computer'); const real = window.fetch; let n = 0; window.fetch = async (path, options) => { const isPair = String(path).endsWith('core/pair'); const answer = await real(path, options);
      if (isPair) { await new Promise(f => setTimeout(f, 900)); } else if (options && options.headers && options.headers.Authorization === 'forgotten-by-the-computer') { await new Promise(f => setTimeout(f, 300 + 400 * n++)); } return answer; }; })();""")
    open_page('/')  # Only another address loads the page again
    profile.scripts().insert(script2)
    page.load(QtCore.QUrl(U + '/presenter#pair=' + pairing.create_code() + '&web')); spin(4000)  # The page asks when it opens, and again when its socket is connected
    check('the files are there', js(shown('choose')), js("document.body.innerText.slice(0, 200)")); check('no error stays', js(f"{G}('message').textContent") == '', js(f"{G}('message').textContent"))
    check('the new login is kept', js("localStorage.getItem('openlp-token') !== 'forgotten-by-the-computer' && Boolean(localStorage.getItem('openlp-token')) && token === localStorage.getItem('openlp-token')"), js("[token, localStorage.getItem('openlp-token')].join('|').length")); shot('present')
    for found in profile.scripts().find('late'): profile.scripts().remove(found)
    print('--- Present: a code which was used, then a good one, in the same page')
    used = pairing.create_code(); pairing.use_code(used); open_page('/'); js(old); open_page('/presenter#pair=' + used)
    check('it says that the code is wrong', until(f"{G}('message').textContent === T.wrongCode"), js(f"{G}('message').textContent")); js(f"location.hash = '#pair={pairing.create_code()}'; 1")
    check('a second code works without opening the page again', until(shown('choose')) and js(f"{G}('message').textContent") == '', js(f"{G}('message').textContent"))
    print('--- Remote'); open_page('/'); js(old); open_page('/'); js("askLogin(); 1"); check('the remote asks for a code', until(shown('code'))); shot('remote_code')
    js(f"{G}('code').value = '000 000'; {G}('login').querySelector('form').requestSubmit(); 1"); check('a wrong code is told', until(f"{G}('problem').textContent === T.wrongCode")); 
    code = pairing.create_code(is_short=True); js(f"{G}('code').value = '{code[:3]} {code[3:]}'; {G}('login').querySelector('form').requestSubmit(); 1"); check('the code opens the remote', until(f"!{G}('login').open") and js("request('GET', 'songs/').then(a => { window.st = a.status; }); 1") and until("window.st === 200"))
    print('--- Songs'); js(old); open_page('/song-editor'); check('the editor asks for a code', until(shown('code'))); shot('editor_code')
    code = pairing.create_code(is_short=True); js(f"{G}('code').value = '{code}'; {G}('login').requestSubmit(); 1"); check('the code opens the songs', until(shown('new')))
    js(f"{G}('new').click(); 1"); check('a photo is offered', until(shown('photo')))
    source = open(__file__.replace('\\', '/').rsplit('/', 1)[0] + '/ocr.py', encoding='utf-8').read(); names = {}; exec(source[source.index('def draw'):source.index('def scenario')], names)
    names['draw'](root / 'photo.png'); data = base64.b64encode((root / 'photo.png').read_bytes()).decode()
    js(f"""(async () => {{ const blob = await (await fetch('data:image/png;base64,{data}')).blob(); const files = new DataTransfer(); files.items.add(new File([blob], 'foto.png', {{type: 'image/png'}}));
      {G}('photo').open = true; {G}('photo_files').files = files.files; {G}('photo_files').dispatchEvent(new Event('change')); }})(); 1""")
    check('it tells what it does', until(f"{G}('photo_state').textContent !== ''", 4000), ''); shot('photo_reading')
    check('the photo becomes verses', until("readVerses().length >= 3 && readVerses()[0].text.includes('Grande è il Signore')", 40000), js("JSON.stringify(readVerses())")); check('the title too', js(f"{G}('title').value") == 'Grande è il Signore', js(f"{G}('title').value")); print('  ', js(f"{G}('message').textContent")); shot('photo_read')
    js("save(false); 1"); check('it asks about live', until(shown('ask_live'))); shot('ask_live'); check('nothing is live before the answer', live.service_item is None)
    js(f"{G}('live_yes').click(); 1"); spin(2500); check('the new song is live', live.service_item is not None and live.service_item.title == 'Grande è il Signore'); check('the remote shows what is live', until("location.pathname === '/'") and until(shown('live-view')) and until("document.querySelectorAll('#slides > *').length > 0") and js("document.body.innerText.includes('Grande è il Signore')"), js("document.body.innerText.slice(0, 300)")); shot('is_live')
    open_page('/song-editor'); until("document.querySelectorAll('#list li, #songs li').length > 0", 3000); js("document.querySelector('#list button, #songs button').click(); 1"); spin(800); js(f"{G}('title').value = 'Grande è il Signore'; save(false); 1"); spin(1200); check('a change does not ask again', not js(f"{G}('ask_live').open"))
    js(f"{G}('back').click(); 1"); spin(800); js(f"{G}('new').click(); 1"); spin(500); js(f"{G}('title').value = 'Secondo'; document.querySelector('.verse textarea').value = 'Uno'; save(false); 1"); check('it asks again for another new song', until(shown('ask_live'))); js(f"{G}('live_no').click(); 1"); spin(500); check('not now changes nothing', live.service_item.title == 'Grande è il Signore' and len(songs.plugin.manager.get_all_objects(Song)) == 2)
    if SITE:
        js(f"{G}('back').click(); 1"); spin(800); js(f"{G}('new').click(); 1"); check('Innari.it is offered', until(shown('innari'))); js(f"{G}('innari_text').value = 'mira la bellezza'; findInnari(); 1")
        check('the words inside of a song are found on Innari.it', until(f"document.querySelectorAll('#innari_songs li').length > 0", 15000)); print('  ', js(f"{G}('innari_songs').innerText")[:300] if js(f"{G}('innari_songs').innerText") else ''); shot('innari')
boot.run(sys.argv[1], scenario, web=True, timeout=110, settings={'api/password': 'prova-e2e', 'core/language': 'it'})
