# flake8: noqa
"""present.py <repo> [folder for pictures] [language]: the window "Present": every choice, a device which gets in with the code, and a whole screen of this computer, in the real application"""
import os, sys, threading, requests, time
sys.path.insert(0, __file__.rsplit('\\',1)[0].rsplit('/',1)[0]); import boot
out = sys.argv[2] if len(sys.argv) > 2 else None; serve = int(sys.argv[3]) if len(sys.argv) > 3 else 0
def scenario(check, spin, root):
    from PySide6 import QtCore, QtGui, QtWidgets
    from openlp.core.common.registry import Registry
    from openlp.core.lib.serviceitem import ItemCapabilities, ServiceItem
    from openlp.core.ui import HideMode
    from openlp.core.ui import screenshareform
    r = Registry(); live = r.get('live_controller'); U = 'http://127.0.0.1:4416'; P = '/api/v2/presenter/'
    def http(method, path, **k):
        result = {}; t = threading.Thread(target=lambda: result.update(r=requests.request(method, U + path, timeout=30, **k))); t.start()
        while t.is_alive(): spin(10)
        return result['r']
    r.get('main_window').tools_screen_share_item.trigger(); form = r.get('screen_share_form'); spin(400)
    shot = lambda name: out and form.grab().save(f'{out}/present_{name}.png')
    check('it asks what to show', form.pages.currentWidget() is form.choice_page and form.show_button.isHidden()); shot('choice')
    def cut(w): return [l.text()[:40] for l in w.findChildren(QtWidgets.QLabel) if l.isVisible() and l.wordWrap() and l.height() + 2 < l.heightForWidth(l.width())]
    check('no text is cut off', not cut(form), cut(form))
    for kind in form.choice_buttons:
        form.choice_buttons[kind].click(); spin(250); check(f'page {kind}', form.back_button.isVisible() and not cut(form), cut(form)); shot(kind); form.back_button.click()
    form.choice_buttons['file'].click()
    A = {'User-Agent': 'Mozilla/5.0 (Linux; Android 14) AppleWebKit/537.36 Chrome/143 Mobile'}
    check('nobody without a code', http('GET', P, headers=A).status_code in (401, 403)); check('wrong code', http('POST', '/api/v2/core/pair', json={'code': '1'}, headers=A).status_code == 401)
    old = form.codes; a = http('POST', '/api/v2/core/pair', json={'code': form.code_label.text()}, headers=A); check('the code lets in, also with the default password', a.status_code == 200, a.text)
    H = {'Authorization': a.json()['token'], **A}; check('state', http('GET', P, headers=H).status_code == 200); spin(1300); check('the window tells it', 'Android' in form.devices_label.text(), form.devices_label.text()); check('another code', form.codes[1] != old[1]); shot('device')
    t = http('POST', P + 'share', headers=H).json(); check('ticket with a code for the app', len(t.get('pair', '')) > 20 and t['ticket']); check('it waits', form.ask_timer.isActive(), form.status_label.text())
    # The page in a real browser: the code in the address lets it in, and it is gone from the address
    from PySide6 import QtWebEngineCore, QtWebEngineWidgets
    profile = QtWebEngineCore.QWebEngineProfile(); view = QtWebEngineWidgets.QWebEngineView(); view.setPage(QtWebEngineCore.QWebEnginePage(profile, view)); view.resize(800, 900); view.show()
    def js(code):
        box = []; view.page().runJavaScript(code, 0, box.append)
        while not box: spin(20)
        return box[0]
    view.load(QtCore.QUrl(f'{U}/presenter')); spin(2000); check('the page asks for the code', js("!get('login').hidden && document.activeElement !== null && !get('code').disabled") is True); check('the password is folded', js("document.querySelector('#login details').open") is False); out and view.grab().save(f'{out}/present_page_login.png')
    js("get('code').value = '000000'; get('pair').requestSubmit(); 1"); spin(900); check('a wrong code is explained', js("document.body.innerText.includes(T.wrongCode)") is True)
    spin(1100); js(f"get('code').value = '{form.code_label.text()}'; get('pair').requestSubmit(); 1"); spin(1500); check('the short code lets the page in', js("get('login').hidden") is True)
    js("localStorage.clear(); sessionStorage.clear(); 1"); spin(1300); view.load(QtCore.QUrl('about:blank')); spin(300); view.load(QtCore.QUrl(f'{U}/presenter#pair={form.codes[0]}')); spin(2000)
    check('the code of the picture too', js("get('login').hidden") is True and js('location.hash') == '', (js('location.hash'), js("document.body.innerText")[:200]))
    js("setMedia({is_playing: true, is_sound: false, position: 61000, length: 90000}); 1"); spin(100); check('controls of the video', js("!get('media').hidden && get('mediaPlay').textContent === T.mediaPause && get('mediaTime').textContent.startsWith('1:01 / 1:30')") is True, js("get('mediaTime').textContent"))
    # What an Android device is told, and a link which does not get old
    profile.setHttpUserAgent('Mozilla/5.0 (Linux; Android 14; SM-X200) AppleWebKit/537.36 Chrome/143 Safari/537.36'); view.load(QtCore.QUrl(f'{U}/presenter?android')); spin(1500); js("get('shareScreen').click(); 1"); spin(900)
    link = "(document.querySelector('#shareHelp a[href^=intent]') || {href: ''}).href"; first = js(link); check('steps for Android', js("document.querySelectorAll('#shareHelp li').length") == 3 and 'pair=' in first and 'ticket=' in first, js("get('shareHelp').innerText")); out and view.grab().save(f'{out}/present_page_android.png')
    js("document.dispatchEvent(new Event('visibilitychange')); 1"); spin(700); check('another link after coming back', js(link) != first and 'pair=' in js(link))
    # The same with "Desktop site" of Chrome: it says that it is a computer with Linux, and has the function which never works
    profile.setHttpUserAgent('Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/143.0.0.0 Safari/537.36')
    def device(touch, platform):
        x = QtWebEngineCore.QWebEngineScript(); x.setInjectionPoint(x.InjectionPoint.DocumentCreation); x.setWorldId(0); x.setSourceCode(f"Object.defineProperty(Navigator.prototype, 'maxTouchPoints', {{get: () => {touch}}}); Object.defineProperty(Navigator.prototype, 'platform', {{get: () => '{platform}'}});"); view.page().scripts().clear(); view.page().scripts().insert(x)
    device(5, 'Linux armv81'); view.load(QtCore.QUrl(f'{U}/presenter?desktop')); spin(1500); js("window.opened = 0; window.open = () => { window.opened++; return null; }; get('shareScreen').click(); 1"); spin(900)
    check('a phone with "Desktop site" gets the app too', js("document.querySelectorAll('#shareHelp li').length") == 3 and js('window.opened') == 0 and js(link).startswith('intent://'), js("get('shareHelp').innerText")); out and view.grab().save(f'{out}/present_page_desktop_site.png')
    device(0, 'Linux x86_64'); view.load(QtCore.QUrl(f'{U}/presenter?linux')); spin(1500); check('a computer with Linux still shares from the browser', js('isAndroid') is False)
    device(5, 'Linux armv81'); view.page().certificateError.connect(lambda e: e.acceptCertificate()); view.load(QtCore.QUrl(f'https://127.0.0.1:{form.server.port}/'))
    for _ in range(30):
        spin(200)
        if js("typeof isMobile !== 'undefined' && document.getElementById('status').textContent !== ''") is True: break
    check('the page of the browser says that phones need something else', js("document.getElementById('join').hidden && document.body.innerText.includes(t.unsupported)") is True, (view.url().toString(), js('document.body.innerText')))
    view.close(); view.deleteLater(); spin(100)
    # A whole screen. There is only one here, so it is taken although it is the one of the audience.
    sources = screenshareform.get_sources(False); check('screens in the list', isinstance(sources[0][1], QtGui.QScreen), sources[:1]); print(sources[0][0])
    form.back_button.click(); form.choice_buttons['window'].click(); form.sources = sources; form.window_combo_box.clear(); form.window_combo_box.addItems([s[0] for s in sources]); form.capture_button.click(); spin(1500)
    picture = form.captured.label.pixmap(); check('a picture of the screen', not picture.isNull() and picture.width() > 600, picture.size()); check('only a preview', 'pre' in form.state_label.styleSheet() or not form.captured.is_shown); shot('ready')
    form.show_button.click(); spin(900); window = form.captured; check('live', window.is_shown and live.service_item.name == 'screenshare'); shot('live')
    dot = live.live_dot; lights = [dot.is_on]
    for mode in (HideMode.Blank, HideMode.Screen, HideMode.Theme, None): live.set_hide_mode(mode); spin(250); lights.append(dot.is_on); mode == HideMode.Blank and out and r.get('main_window').grab().save(f'{out}/present_dot_off.png')
    check('the dot is green only while the audience sees it', lights == [True, False, False, False, True], lights); out and r.get('main_window').grab().save(f'{out}/present_dot_on.png')
    # The next item fails while it starts: the captured screen must not stay
    def fail(message): raise AttributeError('<unknown>.Activate')
    r.register_function('broken_start', fail); x = ServiceItem(); x.name = 'broken'; x.add_capability(ItemCapabilities.ProvidesOwnDisplay); x.title = 'B'; x.theme = -1; x.add_from_command('', 'b', screenshareform.get_empty_picture()); live.add_service_item(x); spin(900)
    check('the screen goes away although the next item fails', not window.is_shown and form.live_item is None)
    x = ServiceItem(); x.name = 'custom'; x.title = 'T'; x.add_icon(); x.add_from_text('Testo'); live.add_service_item(x); spin(900); check('and a text can follow', live.service_item.name == 'custom' and not window.is_shown and live.displays[0].isVisible(), (live.service_item.name, window.is_shown, live.displays[0].isVisible(), live.get_hide_mode()))
    if serve: print('SERVING', form.codes, flush=True); spin(serve * 1000)
    form.disconnect_button.click(); form.close()
boot.run(sys.argv[1], scenario, {'api/port': 4416, 'api/websocket port': 4417, 'core/screen share port': 4438, 'core/display on monitor': True}, web=True, timeout=75 + serve, qpa='windows')
