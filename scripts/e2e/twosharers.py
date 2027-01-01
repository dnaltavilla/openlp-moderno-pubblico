# flake8: noqa
"""twosharers.py <repo> [folder for pictures]: a second device wants to share while another one does. It is asked first, and only then the other one is interrupted and told. Then Esc hides what is shared, and the computer tells how it comes back."""
import os, subprocess, sys, threading, requests; HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); import boot
OUT = (sys.argv + [None])[2]
def scenario(check, spin, root):
    from PySide6 import QtCore, QtGui, QtTest, QtWebEngineCore, QtWebEngineWidgets
    from openlp.core.common.registry import Registry
    from openlp.core.lib import screenshare
    r = Registry(); mw = r.get('main_window'); live = r.get('live_controller'); r.get('settings').setValue('core/screen share port', 4389); mw.show(); mw.tools_screen_share_item.trigger(); form = r.get('screen_share_form')
    def wait(f, ms=15000):
        t = QtCore.QDeadlineTimer(ms)
        while not f() and not t.hasExpired(): spin(50)
        return f()
    address = next((a for a in screenshare.get_addresses() if a != '127.0.0.1'), None); U = 'http://127.0.0.1:4386'
    if not address: print('no network: the second address is missing'); check('network', False); return
    def http(path, **k):
        res = []; t = threading.Thread(target=lambda: res.append(requests.post(U + '/api/v2/' + path, timeout=20, **k))); t.start()
        while t.is_alive(): spin(10)
        return res[0]
    H = {'Authorization': http('core/login', json={'username': 'openlp', 'password': 'prova-e2e'}).json()['token']}
    ticket = form.create_ticket()
    first = subprocess.Popen([sys.executable, '-X', 'utf8', '-u', HERE + '/sharer.py', f'https://{address}:4389/#ticket={ticket["ticket"]}', '', '45'], stdout=open(os.path.join(root, 'first.txt'), 'w', encoding='utf-8'), stderr=subprocess.DEVNULL)
    check('the first one is live', wait(lambda: form.live_item is not None, 20000), form.status_label.text()); name = form.sharer[1]; spin(1000); print('sharing', name)
    # The second one, in the page of the presenter
    view = QtWebEngineWidgets.QWebEngineView(); page = QtWebEngineCore.QWebEnginePage(QtWebEngineCore.QWebEngineProfile('two', view), view); page.profile().setHttpAcceptLanguage('it'); view.setPage(page); view.resize(420, 800); view.show()
    def js(code):
        res = []; page.runJavaScript(code, 0, res.append)
        wait(lambda: res, 3000); return res[0] if res else None
    page.load(QtCore.QUrl(U + '/presenter')); wait(lambda: js("!!document.getElementById('username')"))
    js("window.opened = []; window.open = () => { const p = {close: () => { p.isClosed = true; }}; window.opened.push(p); return p; }; document.getElementById('username').value='openlp'; document.getElementById('password').value='prova-e2e'; document.querySelector('#password-form button').click(); 0")
    check('logged in', wait(lambda: js("document.getElementById('shareScreen').offsetWidth > 0")))
    js("document.getElementById('shareScreen').click(); 0"); text = lambda: js("document.getElementById('shareHelp').innerText") or ''
    check('the page asks', wait(lambda: name in text() and 'interrotta' in text(), 5000), text()); check('the first one goes on', form.sharer and form.sharer[1] == name and form.live_item is not None); check('no empty page stays open', js('window.opened.every(p => p.isClosed)'))
    if OUT: spin(300); view.grab().save(f'{OUT}/two_ask.png')
    js("[...document.querySelectorAll('#shareHelp button')].pop().click(); 0"); spin(300); check('cancelled', text() == '' and form.live_item is not None)
    # Esc: the keys of the main window, as an operator does it
    check('no message', live.hidden_bar.isHidden()); live.desktop_screen.trigger(); spin(300); check('told how it comes back', not live.hidden_bar.isHidden() and 'Esc' in live.hidden_label.text(), live.hidden_label.text()); check('still connected', form.is_connected)
    if OUT: mw.resize(1500, 850); spin(400); live.panel.grab().save(f'{OUT}/hidden_bar.png')
    live.desktop_screen.trigger(); spin(300); check('back again', live.hidden_bar.isHidden() and live.get_hide_mode() is None and form.window.is_shown)
    live.desktop_screen.trigger(); live.show_again_button.click(); spin(300); check('also with the button', live.hidden_bar.isHidden() and live.get_hide_mode() is None)
    js("document.getElementById('shareScreen').click(); 0"); wait(lambda: name in text(), 5000); js("document.getElementById('interruptOther').click(); 0"); check('a page for the second one', wait(lambda: js("(window.opened[window.opened.length - 1].location || '').includes('#ticket=')"), 5000))
    check('the first one goes on until the second one is there', form.sharer and form.sharer[1] == name)
    second = subprocess.Popen([sys.executable, '-X', 'utf8', '-u', HERE + '/sharer.py', js('window.opened[window.opened.length - 1].location'), '', '12'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    check('the second one is live', wait(lambda: form.sharer and form.sharer[1] != name and form.live_item is not None, 20000), form.status_label.text())
    told = lambda: open(os.path.join(root, 'first.txt'), encoding='utf-8').read()
    check('the first one is told who shares now', wait(lambda: 'ora condivide ' + form.sharer[1] in told(), 6000), told()); print(told())
    check('it does not come back', wait(lambda: form.sharer is None, 16000), form.status_label.text()); second.wait(); first.terminate(); form.stop()
boot.run(sys.argv[1], scenario, {'api/password': 'prova-e2e', 'api/authentication enabled': True, 'api/port': 4386, 'api/websocket port': 4388, 'api/ip address': '127.0.0.1', 'core/display on monitor': True}, web=True, timeout=110)
