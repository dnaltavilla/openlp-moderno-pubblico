# flake8: noqa
"""pause.py <repo> [folder for pictures] [file.pptx, for PowerPoint]: a song takes the place of a presentation, which goes on afterwards where it was"""
import sys, threading, requests, time
sys.path.insert(0, __file__.rsplit('\\',1)[0].rsplit('/',1)[0]); import boot
out = sys.argv[2] if len(sys.argv) > 2 else None; office = sys.argv[3] if len(sys.argv) > 3 else None; PORT = 4428 if office else 4424
def scenario(check, spin, root):
    from PySide6 import QtCore, QtGui, QtWebEngineCore, QtWebEngineWidgets
    from openlp.core.common.registry import Registry
    r = Registry(); live = r.get('live_controller'); songs = r.get('songs'); U = f'http://127.0.0.1:{PORT}'; P = '/api/v2/presenter/'
    def http(method, path, **k):
        result = {}; t = threading.Thread(target=lambda: result.update(r=requests.request(method, U + path, timeout=60, **k))); t.start()
        while t.is_alive(): spin(10)
        return result['r']
    token = http('POST', '/api/v2/core/login', json={'username': 'openlp', 'password': 'prova-e2e'}).json()['token']; H = {'Authorization': token}
    path = root / 'x.pdf'; w = QtGui.QPdfWriter(str(path)); w.setPageLayout(QtGui.QPageLayout(QtGui.QPageSize(QtCore.QSizeF(320, 180), QtGui.QPageSize.Unit.Millimeter), QtGui.QPageLayout.Orientation.Portrait, QtCore.QMarginsF()))
    p = QtGui.QPainter(w); p.setFont(QtGui.QFont('Arial', 90))
    for i, c in enumerate(('#c0392b', '#27ae60', '#2980b9', '#8e44ad')):
        if i: w.newPage()
        p.fillRect(0, 0, w.width(), w.height(), QtGui.QColor(c)); p.drawText(QtCore.QRect(0, 0, w.width(), w.height()), QtCore.Qt.AlignmentFlag.AlignCenter, f'Pagina {i + 1}')
    p.end()
    if office:
        from pathlib import Path
        a = http('POST', P, headers=H, files={'files': ('Predica.pptx', open(office, 'rb'))}); check('PowerPoint file sent', a.status_code == 201, a.text)
    else: a = http('POST', P, headers=H, files={'files': ('Lezione.pdf', open(path, 'rb'))})
    d = a.json(); print('slides', d['count'])
    song = http('POST', '/api/v2/plugins/songs/songs/', headers=H, json={}) if False else http('POST', '/api/v2/songs/', headers=H, json={'title': 'Canto', 'authors': [], 'verse_order': '', 'copyright': '', 'verses': [{'type': 'v', 'number': '1', 'text': 'Prima riga\nseconda riga'}, {'type': 'v', 'number': '2', 'text': 'Terza riga'}]}).json()['id']
    http('POST', P + d['id'] + '/live', headers=H); spin(1500); live.on_slide_selected_index([1]); spin(1200)
    get = lambda: http('GET', P, headers=H).json(); s = get(); check('second slide, nothing paused', s['live']['selected'] == 1 and s['paused'] is None and not live.pause_bar.isVisible(), s['live'])
    # The two pages
    views = []
    def make_page(address):
        view = QtWebEngineWidgets.QWebEngineView(); profile = QtWebEngineCore.QWebEngineProfile('e2e' + address.strip('/'), view); profile.setHttpAcceptLanguage('it'); page = QtWebEngineCore.QWebEnginePage(profile, view); view.setPage(page); view.resize(400, 780); view.show()
        def js(code):
            res = []; page.runJavaScript(code, 0, res.append); n = 0
            while not res and n < 300: spin(10); n += 1
            return res[0] if res else None
        def until(code, ms=9000):
            for _ in range(ms // 50):
                if js(code): return True
                spin(50)
            print('   not reached:', code[:140]); return False
        page.load(QtCore.QUrl(U + address)); until("document.readyState === 'complete' && !!window.openlpLogin"); js(f"openlpLogin.set('{token}', true); document.title = 'old'; location.reload(); 1"); until("document.title !== 'old' && document.readyState === 'complete' && !!window.openlpLogin"); views.append(view)
        return js, until, lambda name: (spin(300), view.grab().save(f'{out}/{name}.png')) if out else None
    js, until, shot = make_page('/presenter'); rjs, runtil, rshot = make_page('/')
    X = "document.getElementById('%s')"
    check('the presenter goes on', until("!" + X % 'resume' + ".hidden")); js(X % 'resume' + '.click(); 1'); check('at the second slide', until(X % 'place' + f".textContent.startsWith('2 / {d['count']}')")); check('not paused', js(X % 'paused' + '.hidden') is True); shot('pause_1')
    # A song takes its place
    songs.go_live_remote([song, True]); spin(1200); s = get()
    check('the song is live and the presentation is paused', s['live']['title'] == 'Canto' and s['paused'] and s['paused']['id'] == d['id'] and s['paused']['selected'] == 1, s['live']); print('state', s['paused'], live.pause_label.text())
    check('the computer says it', live.pause_bar.isVisibleTo(live.panel) and '2' in live.pause_label.text())
    if out: r.get('main_window').grab().save(f'{out}/pause_main.png')
    check('the presenter is told', until("!" + X % 'paused' + ".hidden && " + X % 'pausedText' + ".textContent.includes('Canto')"), js(X % 'pausedText' + '.textContent')); check('and keeps the slides', js(X % 'stage' + '.hidden') is False and js(X % 'place' + ".textContent.startsWith('2 / ')")); shot('pause_2')
    check('the remote is told', runtil("!" + X % 'paused' + ".hidden && " + X % 'paused-text' + ".textContent.includes('2')")); rshot('pause_remote')
    live.on_slide_selected_index([1]); spin(700); check('the song goes on', live.selected_row == 1 and get()['paused']['selected'] == 1)
    js(X % 'forward' + '.click(); 1'); check('the presenter looks at the third slide', until(X % 'place' + ".textContent.startsWith('3 / ')")); s = get(); check('and the song has not moved', s['live']['title'] == 'Canto' and s['live']['selected'] == 1 and s['paused']['selected'] == 2, s)
    songs.go_live_remote([song, True]); spin(700); check('another verse, and it is still paused', get()['paused']['selected'] == 2)
    spin(1500); check('nothing moves by itself', live.service_item.title == 'Canto' and get()['paused']['selected'] == 2)
    t = time.time(); js(X % 'goOn' + '.click(); 1'); check('the presenter goes on', until(X % 'paused' + ".hidden && " + X % 'place' + ".textContent.startsWith('3 / ')")); print('seconds', round(time.time() - t, 1)); spin(1500)
    s = get(); check('the third slide is live', (s['live']['id'], s['live']['selected'], s['live']['hidden'], s['paused']) == (d['id'], 2, False, None), s['live']); check('no bar', not live.pause_bar.isVisibleTo(live.panel) and rjs(X % 'paused' + '.hidden') is True); shot('pause_3')
    if office:
        from openlp.plugins.presentations.lib.messagelistener import PresentationList
        doc = r.get('plugin_manager').get_plugin_by_name('presentations').media_item.message_listener.live_handler.doc if hasattr(r.get('plugin_manager').get_plugin_by_name('presentations').media_item, 'message_listener') else None
        if doc: check('PowerPoint shows it', doc.is_active() and doc.get_slide_number() == 3, doc.get_slide_number())
    else: check('it is on the screen', 'slide0003' in str(live.displays[0]._run_javascript("(Reveal.getCurrentSlide().querySelector('img') || {src: ''}).src", is_sync=True)))
    js(X % 'previous' + '.click(); 1'); spin(1500); check('and its buttons work', get()['live']['selected'] == 1, get()['live'])
    # From the remote, with a black screen in the meantime
    songs.go_live_remote([song, True]); spin(1000); http('POST', '/api/v2/core/display', headers=H, json={'display': 'blank'}); spin(400); rjs(X % 'paused-go' + '.click(); 1'); check('the remote goes on', runtil(X % 'paused' + '.hidden')); spin(1800); s = get(); check('at the same slide, and it is shown', (s['live']['id'], s['live']['selected'], s['live']['hidden']) == (d['id'], 1, False), s['live'])
    # From the computer
    songs.go_live_remote([song, True]); spin(1000); live.resume_button.click(); spin(1800); s = get(); check('the computer goes on', (s['live']['id'], s['live']['selected']) == (d['id'], 1), s['live'])
    songs.go_live_remote([song, True]); spin(1000); check('login needed', http('POST', '/api/v2/controller/paused', json={'action': 'forget'}).status_code == 401 and http('POST', P + 'paused', json={'action': 'resume'}).status_code == 401)
    check('a wrong slide', http('POST', P + 'paused', headers=H, json={'action': 'go', 'slide': 99}).status_code == 404 and http('POST', P + 'paused', headers=H, json={'action': 'go'}).status_code == 400)
    check('it is over', http('POST', '/api/v2/controller/paused', headers=H, json={'action': 'forget'}).status_code == 204 and get()['paused'] is None and not live.pause_bar.isVisibleTo(live.panel)); check('the presenter is back at the files', until(X % 'stage' + '.hidden'))
    check('it can not go on', http('POST', '/api/v2/controller/paused', headers=H, json={'action': 'resume'}).status_code == 404 and live.service_item.title == 'Canto')
    http('POST', P + d['id'] + '/live', headers=H); spin(1500); songs.go_live_remote([song, True]); spin(800); check('deleted while it is paused', http('DELETE', P + d['id'], headers=H).status_code == 204 and get()['paused'] is None and not (root / 'Data' / 'presenter' / d['id']).exists())
    for view in views: view.close(); view.deleteLater()
    spin(200); r.get('plugin_manager').finalise_plugins()
boot.run(sys.argv[1], scenario, {'api/password': 'prova-e2e', 'api/user id': 'openlp', 'api/authentication enabled': True, 'api/port': PORT, 'api/websocket port': PORT + 1, 'core/display on monitor': True, 'presentations/status': 1, 'core/language': 'it'}, web=True, timeout=110, qpa='windows' if office else 'offscreen')
