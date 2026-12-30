# flake8: noqa
"""freeze.py <repo> [folder for pictures]: a shared screen is paused from the other device, here, in the remote and in the page of the presenter. And: the pages do not say that OpenLP is gone when one request is lost"""
import sys, subprocess, os, threading, requests; HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); import boot
out = sys.argv[2] if len(sys.argv) > 2 else None
def scenario(check, spin, root):
    from PySide6 import QtCore, QtWebEngineCore, QtWebEngineWidgets
    from openlp.core.common.registry import Registry
    r = Registry(); live = r.get('live_controller'); U = 'http://127.0.0.1:4390'
    def wait(f, ms=15000):
        t = QtCore.QDeadlineTimer(ms)
        while not f() and not t.hasExpired(): spin(60)
        return f()
    def ask(method, path, **k):
        res = []; t = threading.Thread(target=lambda: res.append(requests.request(method, U + '/api/v2/' + path, timeout=8, **k))); t.start()
        while t.is_alive(): spin(20)
        return res[0]
    token = ask('POST', 'core/login', json={'username': r.get('settings').value('api/user id'), 'password': 'prova-e2e'}).json()['token']; AUTH = {'Authorization': token}
    r.get('main_window').tools_screen_share_item.trigger(); form = r.get('screen_share_form'); form.receive_button.click()
    p = subprocess.Popen([sys.executable, '-X', 'utf8', '-u', HERE + '/sharer.py', f'https://127.0.0.1:{form.server.port}/', form.server.code, '48', 'sound', '13,17'], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, encoding='utf-8'); clock = QtCore.QElapsedTimer(); clock.start()
    check('request arrives', wait(lambda: form.request_list.count() == 1)); form.accept_button.click(); check('connected', wait(lambda: form.is_connected)); form.show_button.click(); spin(1200)
    def bar():
        # Where the green bar is: it moves all the time
        i = form.window.grab().toImage(); y = i.height() // 2; row = [i.pixelColor(x, y) for x in range(0, i.width(), 4)]
        if not any(c.red() > 100 for c in row): return 'black'
        return next((x for x, c in enumerate(row) if c.green() > 100 and c.red() < 100), None)
    def moves():
        seen = set()
        for _ in range(4): seen.add(bar()); spin(250)
        return len(seen) > 1 and 'black' not in seen
    def stays():
        seen = set()
        for _ in range(5): seen.add(bar()); spin(250)
        return len(seen) == 1 and 'black' not in seen and None not in seen
    js = lambda view, code: (lambda res: (view.page().runJavaScript(code, 0, res.append), wait(lambda: res, 3000), res[0] if res else None)[2])([])
    silent = lambda: js(form.window.web_view, 'video.muted')
    check('it moves', moves()); check('it is heard', silent() is False); button = live.freeze_action; check('the button is in the live panel', button.isVisible() and not button.isChecked())
    print('--- the other device', clock.elapsed()); check('paused there', wait(lambda: form.is_paused, 14000)); spin(200); check('the last picture stays', stays()); check('without sound', silent() is True); check('the live panel tells it', button.isChecked() and 'PAUSED' in form.state_label.text(), form.state_label.text()); out and form.grab().save(f'{out}/freeze_window.png')
    check('and goes on there', wait(lambda: not form.is_paused, 6000)); spin(400); check('it moves again', moves()); check('and is heard', silent() is False)
    print('--- here', clock.elapsed()); button.trigger(); spin(200); check('paused in the live panel', form.is_paused and stays() and form.pause_button.isChecked()); form.pause_button.click(); spin(400); check('resumed in the window', not button.isChecked() and moves())
    bad = []
    for n in range(8):
        # The browser engine sometimes did not go on after a pause, or showed black for a moment
        form.pause_button.click(); spin(400); seen = [bar()]; form.pause_button.click(); end = clock.elapsed() + 600
        while clock.elapsed() < end: seen.append(bar()); spin(15)
        if len(set(seen)) < 4 or 'black' in seen: bad.append((n, len(set(seen)), 'black' in seen))
    check('it goes on every time, without a black moment', not bad, bad)
    print('--- the network is away while it is paused', clock.elapsed()); form.pause_button.click(); spin(200); before = bar(); js(form.window.web_view, 'peer.close(); 1'); form.on_state_changed('failed'); spin(400); check('the picture stays', bar() == before, (before, bar())); form.on_state_changed('connected'); form.pause_button.click()
    print('--- the remote', clock.elapsed()); view = QtWebEngineWidgets.QWebEngineView(); view.resize(420, 860); view.show(); page = view.page()
    def load(path): page.load(QtCore.QUrl('about:blank')); spin(150); page.load(QtCore.QUrl(U + path)); wait(lambda: js(view, "document.readyState === 'complete' && Boolean(window.openlpLogin)"), 8000)
    load('/'); js(view, f"openlpLogin.set('{token}', true); 1"); load('/'); visible = "Boolean(document.getElementById('freeze').offsetHeight)"; label = "document.getElementById('freeze').textContent"
    check('the remote has the button', wait(lambda: js(view, visible), 6000)); one = js(view, label); js(view, "document.getElementById('freeze').click(); 1"); check('   it pauses', wait(lambda: form.is_paused, 4000)); check('   and offers to go on', wait(lambda: js(view, label) not in (one, ''), 4000), js(view, label)); out and (spin(300), view.grab().save(f'{out}/freeze_remote.png'))
    js(view, "document.getElementById('freeze').click(); 1"); check('   and it goes on', wait(lambda: not form.is_paused, 4000)); check('nobody else can', ask('POST', 'controller/freeze', json={'frozen': True}).status_code == 401 and not form.is_paused); check('nonsense', ask('POST', 'controller/freeze', json={'frozen': 'x'}, headers=AUTH).status_code == 400)
    print('--- the page of the presenter', clock.elapsed()); load('/presenter'); check('it has the button', wait(lambda: js(view, visible), 6000), js(view, 'document.body.innerText')); js(view, "document.getElementById('freeze').click(); 1"); check('   it pauses', wait(lambda: form.is_paused, 4000)); check('   and tells it', wait(lambda: '▶' in (js(view, label) or ''), 4000), js(view, label)); out and view.grab().save(f'{out}/freeze_presenter.png'); js(view, "document.getElementById('freeze').click(); 1"); check('   and it goes on', wait(lambda: not form.is_paused, 4000))
    print('--- requests which are lost', clock.elapsed()); message = "document.getElementById('message').textContent"; js(view, "window.real = fetch; window.lost = 0; window.left = 1; window.fetch = (...a) => String(a[0]).includes('presenter/') && left-- > 0 ? (lost++, Promise.reject(new TypeError('lost'))) : real(...a); load(); 1")
    spin(2500); check('one lost request is not told', js(view, 'lost') == 1 and js(view, message) == '', js(view, message)); js(view, 'left = 1000; load(); 1'); check('it is told when nobody answers', wait(lambda: js(view, message) != '', 12000)); print(js(view, message)); js(view, 'left = 0; 1'); check('and it goes away when OpenLP answers again', wait(lambda: js(view, message) == '', 12000), js(view, message))
    print('--- the end', clock.elapsed()); form.set_paused(True); form.disconnect_button.click(); spin(300); check('the next one is not paused', not form.is_paused and not button.isChecked() and form.set_paused(True) is False); check('nothing to pause', ask('POST', 'controller/freeze', json={'frozen': True}, headers=AUTH).status_code == 404)
    p.terminate(); print(p.communicate()[0]); view.close(); view.deleteLater(); form.stop(); form.close()
boot.run(sys.argv[1], scenario, {'api/password': 'prova-e2e', 'api/port': 4390, 'api/websocket port': 4391, 'core/screen share port': 4397, 'core/display on monitor': True}, web=True, timeout=130)
