# flake8: noqa
"""insync.py <repo> [file.pptx for PowerPoint]: the slide on the phone and the one which the audience sees are always the same, with a slow network, quick taps, lost pictures and a PowerPoint which is busy"""
import sys, threading, requests, json, random; sys.path.insert(0, __file__.rsplit('\\',1)[0].rsplit('/',1)[0]); import boot
pptx = sys.argv[2] if len(sys.argv) > 2 else None; shots = sys.argv[3] if len(sys.argv) > 3 else None
# Every request takes another time in both directions, and some of the pictures are lost
SLOW = '''window.real = fetch; window.tries = 0; window.fetch = async (...a) => { const wait = ms => new Promise(d => setTimeout(d, Math.random() * ms)); await wait(120); if (String(a[0]).includes('/slides/') && ++tries % 3 === 0) { throw new TypeError('lost'); }
const r = await real(...a); await wait(a[1] && a[1].method === 'GET' ? 700 : 150); return r; }; 1'''
def scenario(check, spin, root):
    from PySide6 import QtCore, QtGui, QtWebEngineCore, QtWebEngineWidgets
    from openlp.core.common.registry import Registry
    r = Registry(); live = r.get('live_controller'); U = 'http://127.0.0.1:4390'
    def ask(method, path, **k):
        res = []; t = threading.Thread(target=lambda: res.append(requests.request(method, U + '/api/v2/' + path, timeout=60, **k))); t.start()
        while t.is_alive(): spin(20)
        return res[0]
    token = ask('POST', 'core/login', json={'username': 'openlp', 'password': 'prova-e2e'}).json()['token']; H = {'Authorization': token}
    if pptx: r.get('main_window').tools_screen_share_item.trigger(); form = r.get('screen_share_form'); form.show_kind('file'); spin(200); form.office_button.isVisible() and form.office_button.click(); spin(300); path, name = pptx, 'Prova.pptx'
    else:
        path, name = root / 'n.pdf', 'Lezione.pdf'; w = QtGui.QPdfWriter(str(path)); w.setPageLayout(QtGui.QPageLayout(QtGui.QPageSize(QtCore.QSizeF(320, 180), QtGui.QPageSize.Unit.Millimeter), QtGui.QPageLayout.Orientation.Portrait, QtCore.QMarginsF())); p = QtGui.QPainter(w); p.setFont(QtGui.QFont('Arial', 90))
        for i in range(12):
            if i: w.newPage()
            p.fillRect(0, 0, w.width(), w.height(), QtGui.QColor.fromHsv(i * 30, 200, 160)); p.drawText(QtCore.QRect(0, 0, w.width(), w.height()), QtCore.Qt.AlignmentFlag.AlignCenter, f'Pagina {i + 1}')
        p.end()
    a = ask('POST', 'presenter/', headers=H, files={'files': (name, open(path, 'rb'))}).json(); check('present', ask('POST', f'presenter/{a["id"]}/live', headers=H).status_code == 204, a); count = a['count']; spin(1500)
    view = QtWebEngineWidgets.QWebEngineView(); profile = QtWebEngineCore.QWebEngineProfile('sync', view); page = QtWebEngineCore.QWebEnginePage(profile, view); view.setPage(page); view.resize(1000, 700); view.show()
    def js(code):
        res = []; page.runJavaScript(code, 0, res.append); n = 0
        while not res and n < 500: spin(10); n += 1
        return res[0] if res else None
    def until(f, ms=8000):
        t = QtCore.QDeadlineTimer(ms)
        while not t.hasExpired():
            if f(): return True
            spin(60)
        return False
    def open_page(): page.load(QtCore.QUrl('about:blank')); spin(150); page.load(QtCore.QUrl(U + '/presenter')); until(lambda: js("document.readyState === 'complete' && Boolean(window.openlpLogin)"))
    open_page(); js(f"openlpLogin.set('{token}', true); 1"); open_page(); until(lambda: js("state && state.live.id ? (enter(), true) : false"))
    handler = r.get('plugin_manager').get_plugin_by_name('presentations').media_item.message_listener.live_handler if pptx and hasattr(r.get('plugin_manager').get_plugin_by_name('presentations').media_item, 'message_listener') else None
    if pptx and handler is None:
        import gc; from openlp.plugins.presentations.lib.messagelistener import Controller; handler = next(c for c in gc.get_objects() if isinstance(c, Controller) and c.is_live and c.doc)
    def projected():
        if pptx: return handler.doc.get_slide_number() - 1
        return int(str(live.displays[0]._run_javascript("(Reveal.getCurrentSlide().querySelector('img') || {src: ''}).src", is_sync=True)).rsplit('slide', 1)[-1][:4]) - 1
    # The picture itself, and not only its number, is compared with the right one
    js('''window.right = {}; window.looks = i => { const c = document.createElement('canvas'); c.width = c.height = 32; const x = c.getContext('2d'); x.imageSmoothingQuality = 'high'; x.drawImage(i, 0, 0, 32, 32); return [...x.getImageData(0, 0, 32, 32).data]; };
      window.near = (a, b) => a.reduce((s, v, n) => s + Math.abs(v - b[n]), 0) / a.length < 6; (async () => { for (let n = 1; n <= %d; n++) { const i = new Image(); i.src = await getPicture(shown, n, true); await i.decode(); right[n - 1] = looks(i); } window.ready = 1; })(); 1''' % count); check('pictures', until(lambda: js('window.ready') == 1))
    js('pictures.clear(); 1'); js(SLOW)
    seen = lambda: json.loads(js("JSON.stringify([row, (i => i.complete && i.naturalWidth ? near(looks(i), right[row]) : false)(document.getElementById('slide')), document.getElementById('place').textContent])"))
    def same(): s = seen(); return s[0] == live.selected_row == projected() and s[1]
    random.seed(5); wrong = []
    js('window.wrongs = 0; setInterval(() => { const i = document.getElementById("slide"); if (i.src && i.complete && i.naturalWidth && !near(looks(i), right[row])) { wrongs++; } }, 50); 1')
    press = lambda i: js(f"document.getElementById('{i}').disabled || document.getElementById('{i}').click(); 1")
    def finished(): js('window.done = 0; commands.then(() => { window.done = 1; }); 1'); return until(lambda: js('window.done') == 1, 12000)
    for turn in range(7):
        for _ in range(random.randint(1, 4)): press(random.choice(['forward', 'forward', 'previous'])); spin(random.choice([30, 150, 400]))
        finished()
        if not until(same, 6000): wrong.append((turn, seen(), live.selected_row, projected()))
        spin(300)
        if not same(): wrong.append((turn, 'later', seen(), live.selected_row, projected()))
    check('always together after quick taps', not wrong, wrong); print('samples with the picture of another slide', js('wrongs')); check('never the picture of another slide for long', js('wrongs') <= 7 * 4 * 9, js('wrongs'))
    if not pptx:
        js('go(0); 1'); until(lambda: same() and seen()[0] == 0); [press('forward') for _ in range(4)]; check('four quick taps are four slides', until(lambda: same() and seen()[0] == 4), (seen(), live.selected_row))
    else:
        print('--- the animations are seen one by one')
        from openlp.core.lib.windowpicture import get_window_image
        shows = "!document.getElementById('screen').hidden"; canvas = lambda: json.loads(js("JSON.stringify(looks(document.getElementById('screen')))")); picture = lambda: json.loads(js("JSON.stringify(looks(document.getElementById('slide')))"))
        def window():
            i = get_window_image(handler.doc._get_slide_window()).scaled(32, 32, QtCore.Qt.AspectRatioMode.IgnoreAspectRatio, QtCore.Qt.TransformationMode.SmoothTransformation); return [v for y in range(32) for x in range(32) for v in (*i.pixelColor(x, y).getRgb()[:3], 255)]
        far = lambda a, b: sum(abs(x - y) for x, y in zip(a, b)) / len(a)
        for number in range(count):
            js(f'go({number}); 1'); until(lambda: same() and seen()[0] == number); spin(1200); clicks = handler.doc.get_view().GetClickCount()
            check(f'slide {number + 1}: what is projected is seen', js(shows) and far(canvas(), window()) < 8, (js(shows), far(canvas(), window())))
            steps = lambda: js("document.getElementById('steps').textContent"); check('   and where the presenter is', until(lambda: ('0' in steps() and str(clicks) in steps()) if clicks else steps() == '', 4000), steps())
            for click in range(clicks):
                before, old_window = canvas(), window(); shots and get_window_image(handler.doc._get_slide_window()).save(f'{shots}/w{number}_{click}a.png'); shots and view.grab().save(f'{shots}/c{number}_{click}a.png'); press('forward'); until(lambda: handler.doc.get_view().GetClickIndex() == click + 1); spin(1500); shots and get_window_image(handler.doc._get_slide_window()).save(f'{shots}/w{number}_{click}b.png'); shots and view.grab().save(f'{shots}/c{number}_{click}b.png'); print('   window changed by', round(far(old_window, window()), 2), 'page by', round(far(before, canvas()), 2), 'apart', round(far(canvas(), window()), 2)); check(f'   animation {click + 1}: it appears here too, on the same slide', far(canvas(), before) > .15 and far(canvas(), window()) < 8 and seen()[0] == number == live.selected_row, (far(canvas(), before), far(canvas(), window()), seen()))
                check('   it is counted', until(lambda: f'{click + 1}' in steps(), 4000), steps()); print('   the picture of the whole slide was different before by', round(far(picture(), before), 1))
        js("document.getElementById('hide').click(); 1"); check('black: the slide is still seen here', until(lambda: js(shows) is False)); js("document.getElementById('hide').click(); 1"); check('and what is projected again', until(lambda: js(shows))); js("document.getElementById('back').click(); 1"); spin(300); check('nothing is sent when nobody looks', js('screenSocket === null')); js('enter(); 1')
        print('--- PowerPoint does not follow'); finished(); js('go(0); 1'); finished(); until(lambda: same() and seen()[0] == 0); doc = handler.doc; doc.goto_slide = lambda n: None; js('go(2); 1'); finished(); check('everybody tells the slide which is seen', until(lambda: live.selected_row == 0 and seen()[0] == 0 and projected() == 0, 4000), (seen(), live.selected_row, projected())); del doc.goto_slide; js('go(2); 1'); finished(); check('and it follows again', until(lambda: same() and seen()[0] == 2), (seen(), live.selected_row, projected()))
    print('--- moved on the computer')
    if pptx:
        import time; from openlp.plugins.presentations.lib import powerpointcontroller as pc; real_goto, real_error = type(doc).goto_slide, type(doc).on_error; T0 = time.time()
        def goto(self, n): b = self.get_slide_number(); real_goto(self, n); print('   goto', n, 'was', b, 'is', self.get_slide_number(), round(time.time() - T0, 2))
        type(doc).goto_slide = goto; type(doc).on_error = lambda self, e, *a, **k: (print('   error', repr(e), a, round(time.time() - T0, 2)), real_error(self, e, *a, **k))[1]
        for n in (0, 2, 0, 1, 2, 0, 2): live.on_slide_selected_index([n]); spin(700); print('   wanted', n, 'row', live.selected_row, 'projected', projected())
    live.on_slide_selected_index([1]); check('the page follows', until(lambda: same() and seen()[0] == 1), (seen(), live.selected_row, projected()))
    view.close(); view.deleteLater(); spin(100)
    if pptx: form.close(); r.get('plugin_manager').finalise_plugins()
boot.run(sys.argv[1], scenario, {'api/password': 'prova-e2e', 'api/port': 4390, 'api/websocket port': 4391, 'core/display on monitor': True}, web=True, timeout=150)
