# flake8: noqa
"""muteclose.py <repo> <folder for pictures> <file.pptx with a video>: loading, muting and closing a presentation of PowerPoint, from the computer, the page of the presenter and the remote"""
import sys, json, time, threading, requests; ARGS = list(sys.argv); sys.path.insert(0, __file__.replace('\\','/').rsplit('/',1)[0]); import boot
out = sys.argv[2]
def scenario(check, spin, root):
    from PySide6 import QtCore, QtWebEngineCore, QtWebEngineWidgets, QtWidgets
    from openlp.core.common.registry import Registry
    from openlp.core.lib import programsound as ps
    r = Registry(); live = r.get('live_controller'); U = 'http://127.0.0.1:4390'
    def ask(method, path, **k):
        res = []; t = threading.Thread(target=lambda: res.append(requests.request(method, U + '/api/v2/' + path, timeout=60, **k))); t.start()
        while t.is_alive(): spin(10)
        return res[0]
    def until(f, ms=9000):
        t = QtCore.QDeadlineTimer(ms)
        while not t.hasExpired():
            if f(): return True
            spin(40)
        return False
    token = ask('POST', 'core/login', json={'username': 'openlp', 'password': 'prova-e2e'}).json()['token']; H = {'Authorization': token}
    bar = live.show_bar; seen = []; real = bar.set_loading
    def loading(title): real(title); seen.append((title, bar.progress_bar.isVisibleTo(live))); QtCore.QTimer.singleShot(0, lambda: seen.append(('painted', live.loading_title)))
    bar.set_loading = loading
    r.get('main_window').tools_screen_share_item.trigger(); form = r.get('screen_share_form'); form.show_kind('file'); spin(200); form.office_button.isVisible() and form.office_button.click(); spin(300)
    a = ask('POST', 'presenter/', headers=H, files={'files': ('Prova.pptx', open(ARGS[3], 'rb'))}).json()
    profile = QtWebEngineCore.QWebEngineProfile('mc'); views = []
    def page(path, w, h):
        v = QtWebEngineWidgets.QWebEngineView(); p = QtWebEngineCore.QWebEnginePage(profile, v); v.setPage(p); v.resize(w, h); v.show(); views.append(v)
        def js(code):
            res = []; p.runJavaScript(code, 0, res.append); n = 0
            while not res and n < 500: spin(10); n += 1
            return res[0] if res else None
        p.load(QtCore.QUrl(U + path)); until(lambda: js("document.readyState === 'complete' && Boolean(window.openlpLogin)")); js(f"openlpLogin.set('{token}', true); 1"); p.load(QtCore.QUrl('about:blank')); spin(150); p.load(QtCore.QUrl(U + path)); spin(1500)
        return v, js
    v, js = page('/presenter', 420, 860); rv, rjs = page('/', 420, 860)
    js("window.told = []; setInterval(() => { const w = document.getElementById('working'); if (!w.hidden) { told.push(w.textContent); } }, 20); 1"); rjs("window.told = []; setInterval(() => { const w = document.getElementById('loading'); if (!w.hidden) { told.push(w.textContent); } }, 10); 1")
    js("document.querySelector('#files button.main').click(); 1"); spin(30); v.grab().save(f'{out}/mc_loading.png')
    check('goes live', until(lambda: js("!document.getElementById('stage').hidden"), 20000), js("document.getElementById('message').textContent")); spin(1500)
    check('the page tells that it is loading', js('told.length') > 0 and 'Prova' in js('told[0]'), js('told[0]')); check('and it stops', js("document.getElementById('working').hidden")); print('INFO loading on the computer', seen, '| remote', rjs('[...new Set(told)].join()'))
    check('the computer too', seen and 'Prova' in seen[0][0] and seen[0][1] and not bar.progress_bar.isVisibleTo(live)); check('remote told', bool(rjs('told.length')))
    check('buttons on the computer', all(b.isVisibleTo(live) for b in (bar.mute_button, bar.stop_button, bar.close_button)))
    handler = r.get('plugin_manager').get_plugin_by_name('presentations').media_item; import gc; from openlp.plugins.presentations.lib.messagelistener import Controller; handler = next(c for c in gc.get_objects() if isinstance(c, Controller) and c.is_live and c.doc)
    pid = ps.get_process_of_handle(handler.doc._get_slide_window()); check('process', bool(pid))
    def muted():
        from ctypes import wintypes, byref, c_void_p, POINTER
        res = []
        for s in ps._get_sessions(ps.get_process_family(pid)):
            with ps._query(s, ps.IID_VOLUME) as c: m = wintypes.BOOL(); ps._call(c, 6, (c_void_p,), byref(m)); res.append(bool(m.value))
        return res
    for _ in range(4):
        if handler.media_status: break
        js("document.getElementById('forward').click(); 1"); spin(1200)
    print('INFO video', handler.media_status); handler.media_status and not handler.media_status['is_playing'] and live.control_media('play'); spin(1500); print('INFO sessions', muted())
    v.grab().save(f'{out}/mc_presenter.png'); rjs("open('live'); 1"); spin(700); check('the remote has all the buttons', rjs("[...document.querySelectorAll('#show-tools button')].filter(b => b.offsetParent).length") == 3); rv.grab().save(f'{out}/mc_remote.png'); live.grab().save(f'{out}/mc_live.png')
    js("document.getElementById('mute').click(); 1"); check('muted from the page', until(lambda: live.is_show_muted and handler.sound)); spin(700); m = muted(); print('INFO muted', m); check('Windows does not play it', bool(m) and all(m), m)
    check('everybody knows', until(lambda: bar.mute_button.isChecked() and rjs("document.getElementById('mute').getAttribute('aria-pressed')") == 'true' and js("document.getElementById('mute').getAttribute('aria-pressed')") == 'true'))
    check('it goes on', handler.is_running); rjs("document.getElementById('mute').click(); 1"); check('heard again', until(lambda: not live.is_show_muted)); spin(200); check('Windows too', not any(muted()), muted())
    bar.mute_button.click(); spin(300); check('muted on the computer', all(muted())); bar.stop_button.click(); check('stopped', until(lambda: live.is_interrupted)); check('no mute without a show', not bar.mute_button.isVisibleTo(live) and bar.close_button.isVisibleTo(live)); bar.resume_button.click(); check('goes on', until(lambda: handler.is_running)); spin(800); print('INFO after resuming', live.is_show_muted, muted())
    t = time.time(); js("document.getElementById('close').click(); 1"); check('closed', until(lambda: live.service_item is None)); spin(800)
    check('the page is back at the files', js("document.getElementById('stage').hidden && !document.getElementById('start').hidden && document.getElementById('show-tools').hidden")); check('nothing in PowerPoint', handler.doc is None and handler.sound is None); check('sound back', not any(muted()), muted())
    check('the bar is away', bar.isHidden()); check('the remote too', until(lambda: rjs("document.getElementById('show-tools').hidden"))); check('black for the audience', live.get_hide_mode() is not None); live.grab().save(f'{out}/mc_closed.png')
    js("document.querySelector('#files button.main').click(); 1"); check('live again', until(lambda: handler.is_running and live.get_hide_mode() is None, 20000)); spin(500); bar.close_button.click(); spin(700); check('closed on the computer', live.service_item is None and js("document.getElementById('stage').hidden"))
    for x in views: x.close(); x.deleteLater()
    form.close(); r.get('plugin_manager').finalise_plugins()
boot.run(sys.argv[1], scenario, {'api/password': 'prova-e2e', 'api/port': 4390, 'api/websocket port': 4391, 'core/display on monitor': True, 'core/language': 'it'}, web=True, timeout=95)
