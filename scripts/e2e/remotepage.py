# flake8: noqa
"""remotepage.py <repo> <folder with the web remote> [folder for pictures]: what OpenLP adds to the web remote, in a real browser"""
import sys, threading, json, requests; sys.path.insert(0, __file__.rsplit('\\',1)[0].rsplit('/',1)[0]); import boot
REMOTE, OUT = (sys.argv + [None])[2:4]
def scenario(check, spin, root):
    import shutil
    from pathlib import Path
    from PySide6 import QtCore, QtWidgets, QtWebEngineCore, QtWebEngineWidgets
    from openlp.core.common.registry import Registry
    from openlp.core.common.applocation import AppLocation
    from openlp.core.api.devices import get_devices, forget_device
    r = Registry(); live = r.get('live_controller'); songs = r.get('songs'); sm = r.get('service_manager'); U = 'http://127.0.0.1:4390'
    shutil.copytree(REMOTE, AppLocation.get_section_data_path('remotes'), dirs_exist_ok=True)
    out = Path(OUT) if OUT else None
    def http(method, path, **k):
        res = []; t = threading.Thread(target=lambda: res.append(requests.request(method, U + '/api/v2/' + path, timeout=20, **k))); t.start()
        while t.is_alive(): spin(10)
        return res[0]
    H = {'Authorization': http('POST', 'core/login', json={'username': 'openlp', 'password': 'prova-e2e'}).json()['token']}
    ids = []
    for n in range(3): ids.append(http('POST', 'songs/', headers=H, json={'title': f'Canto {n}', 'authors': [], 'verse_order': '', 'copyright': '', 'verses': [{'type': 'v', 'number': str(v), 'text': f'Canto {n} strofa {v}'} for v in (1, 2)]}).json()['id'])
    for i in ids: songs.add_to_service_remote([songs.create_item_from_id(i), True])
    spin(300)
    view = QtWebEngineWidgets.QWebEngineView(); profile = QtWebEngineCore.QWebEngineProfile('e2e', view); profile.setHttpUserAgent('Mozilla/5.0 (Linux; Android 10; K) AppleWebKit/537.36 Chrome/134.0.0.0 Mobile Safari/537.36')
    page = QtWebEngineCore.QWebEnginePage(profile, view); view.setPage(page); view.resize(420, 780); view.show()
    def js(code):
        res = []; page.runJavaScript(code, 0, lambda v: res.append(v)); n = 0
        while not res and n < 300: spin(10); n += 1
        return res[0] if res else None
    def until(code, ms=6000):
        for _ in range(ms // 50):
            if js(code): return True
            spin(50)
        print('   not reached:', code[:110], '| at', js('location.href')); return False
    def loaded(code):
        # A filter of the computer (like AdGuard) sometimes keeps a file for some seconds, which has nothing to do with OpenLP
        for _ in range(3):
            if until(code, 4000): return True
            print('   loading again'); page.triggerAction(QtWebEngineCore.QWebEnginePage.WebAction.Reload); spin(300)
        return False
    def shot(name):
        if out: spin(250); view.grab().save(str(out / f'{name}.png'))
    X = "document.getElementById('openlp-extras').shadowRoot.getElementById"
    page.load(QtCore.QUrl(U + '/service')); check('loads', until(f"document.getElementById('openlp-extras') && {X}('login').hidden === false && document.body.innerText.includes('Canto 1')"))
    js(f"{X}('open').click(); 1"); js(f"{X}('username').value='openlp'; {X}('password').value='prova-e2e'; {X}('login').requestSubmit(); 1"); check('remembered', until("localStorage.getItem('openlp-token') !== null") and [d['name'] for d in get_devices()] == ['Android - Chrome'], get_devices()); shot('1-menu')
    js(f"{X}('close').click(); 1")
    # OpenLP starts again: the login of the session is lost, the one of the device is not
    r.remove('authentication_token'); r.register('authentication_token', 'after-the-restart'); page.load(QtCore.QUrl(U + '/service')); spin(300); loaded("document.body && document.body.innerText.includes('Canto 1')"); spin(500)
    item = "[...document.querySelectorAll('.service-item')].find(e => e.innerText.includes('%s')).click(); 1"
    check('the web remote knows it too', until("!/Accedi|Login/.test(document.querySelector('mat-toolbar').innerText)"))
    js(item % 'Canto 1'); check('goes live and says so', until(f"{X}('toast').hidden === false && {X}('toast').innerText.includes('Canto 1')") and live.service_item.title == 'Canto 1', js(f"{X}('toast').innerText")); shot('2-live')
    from openlp.core.ui import HideMode
    live.set_hide_mode(HideMode.Blank); page.load(QtCore.QUrl(U + '/service')); spin(300); loaded("document.getElementById('openlp-extras') && document.querySelectorAll('.service-item').length === 3"); js(item % 'Canto 2'); check('says that the screen is hidden', until(f"{X}('toast').className === 'warning' && {X}('toast').innerText.includes('Canto 2')")); shot('3-hidden')
    js(f"{X}('toast').querySelector('button').click(); 1"); check('shows the screen', until(f"{X}('toast').className === ''") and live.current_hide_mode is None)
    js("(() => { const x = new XMLHttpRequest(); x.open('POST', '/api/v2/plugins/songs/live'); x.setRequestHeader('Content-Type', 'application/json'); x.send('{\"id\": 9999}'); })(); 1"); check('says what did not work', until(f"{X}('toast').className === 'error'")); shot('4-error')
    js("window.fetch('/api/v2/plugins/songs/live', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: '{\"id\": %d}'}); 1" % ids[2]); check('also with fetch', until(f"{X}('toast').className === '' && {X}('toast').innerText.includes('Canto 2')"))
    # The song which is live is changed, and the page goes back to it
    page.load(QtCore.QUrl(U + '/song-editor#live')); check('editor', until("document.getElementById('title') && document.getElementById('title').value === 'Canto 2'")); shot('5-editor')
    js("document.querySelector('.verse textarea').value = 'Parole nuove'; document.getElementById('editor').requestSubmit(); 1")
    check('says that it is saved', until(f"location.pathname === '/' && document.getElementById('slides') && document.getElementById('toast').hidden === false")); check('back to the live song', loaded("document.body.innerText.includes('Parole nuove')"), js('location.href')); shot('6-back')
    page.load(QtCore.QUrl(U + '/song-editor')); check('list', until("document.querySelectorAll('#songs button').length === 3"))
    js("document.querySelector('#songs button').click(); 1"); until("document.getElementById('title').value === 'Canto 0'") or print(js("document.getElementById('message').textContent + document.getElementById('title').value + document.querySelector('#songs').innerText")); js("document.getElementById('editor').requestSubmit(); 1"); check('another song stays in the editor', until("document.getElementById('message').className === 'ok' && document.getElementById('message').textContent") and js('location.pathname') == '/song-editor')
    # The translation, with a package which is not there: only the buttons
    r.get('settings').setValue('translation/languages', ['en']); page.load(QtCore.QUrl(U + '/slides')); spin(300); loaded("document.body.innerText.includes('V1')"); check('quick button', until(f"document.getElementById('openlp-extras') && {X}('quick').hidden === false")); shot('7-quick')
    js(f"{X}('open').click(); 1"); until(f"{X}('translation').hidden === false"); js(f"{X}('all').click(); 1"); check('for all the songs', until(f"{X}('all').checked") and (spin(400), r.get('settings').value('translation/for all songs'))[1]); shot('8-panel')
    js(f"{X}('close').click(); 1"); forget_device(get_devices()[0]['id']); page.load(QtCore.QUrl(U + '/service')); check('a removed device logs in again', until(f"document.getElementById('openlp-extras') && {X}('login').hidden === false && localStorage.getItem('openlp-token') === null"))
    page.load(QtCore.QUrl(U + '/presenter')); check('presenter', until("document.getElementById('login') && !document.getElementById('login').hidden")); js("document.getElementById('username').value='openlp'; document.getElementById('password').value='prova-e2e'; document.getElementById('password-form').requestSubmit(); 1"); check('presenter remembers', until("localStorage.getItem('openlp-token') !== null && !document.getElementById('choose').hidden")); shot('9-presenter')
boot.run(sys.argv[1], scenario, {'api/password': 'prova-e2e', 'api/port': 4390, 'api/websocket port': 4391, 'api/ip address': '127.0.0.1', 'core/display on monitor': True}, web=True, timeout=85)
