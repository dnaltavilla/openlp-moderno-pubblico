# flake8: noqa
"""zoom.py <repo> [file.pptx] [folder for pictures]: from the page of the presenter a part of the slide is made bigger with two fingers, two taps or the button, and the audience sees the same part"""
import sys, threading, requests, json; sys.path.insert(0, __file__.rsplit('\\',1)[0].rsplit('/',1)[0]); import boot
pptx = sys.argv[2] if len(sys.argv) > 2 and sys.argv[2] != '-' else None; out = sys.argv[3] if len(sys.argv) > 3 else None
def scenario(check, spin, root):
    import base64; from pathlib import Path
    from PySide6 import QtCore, QtGui, QtWebEngineCore, QtWebEngineWidgets
    from openlp.core.common.registry import Registry
    from openlp.core.api.mainpicture import MainPicture; from openlp.core.lib.windowpicture import get_window_image
    U = 'http://127.0.0.1:4390'; r = Registry(); live = r.get('live_controller')
    def ask(method, path, **k):
        res = []; t = threading.Thread(target=lambda: res.append(requests.request(method, U + '/api/v2/' + path, timeout=60, **k))); t.start()
        while t.is_alive(): spin(20)
        return res[0]
    if not pptx:
        # The screen of these tests is a square
        from openlp.core.display.screens import ScreenList
        ScreenList().current.custom_geometry = QtCore.QRect(0, 0, 800, 450); next(d for d in live.displays if d.is_display).update_from_screen(ScreenList().current); live.screen_size_changed(); spin(500)
    token = ask('POST', 'core/login', json={'username': 'openlp', 'password': 'prova-e2e'}).json()['token']; H = {'Authorization': token}
    if pptx:
        r.get('main_window').tools_screen_share_item.trigger(); form = r.get('screen_share_form'); form.show_kind('file'); spin(200); form.office_button.isVisible() and form.office_button.click(); spin(300); form.close(); source = Path(pptx)
    else:
        source = root / 'n.pdf'; w = QtGui.QPdfWriter(str(source)); w.setPageLayout(QtGui.QPageLayout(QtGui.QPageSize(QtCore.QSizeF(320, 180), QtGui.QPageSize.Unit.Millimeter), QtGui.QPageLayout.Orientation.Portrait, QtCore.QMarginsF())); p = QtGui.QPainter(w)
        for i in range(2):
            if i: w.newPage()
            for n, c in enumerate(('#ff0000', '#00ff00', '#0000ff', '#ffff00')): p.fillRect(n % 2 * w.width() // 2, n // 2 * w.height() // 2, w.width() // 2 + 2, w.height() // 2 + 2, QtGui.QColor(c))
        p.end()
    a = ask('POST', 'presenter/', headers=H, files={'files': (source.name, open(source, 'rb'))}).json(); check('present', ask('POST', f'presenter/{a["id"]}/live', headers=H).status_code == 204, a); spin(1500 if pptx else 300)
    view = QtWebEngineWidgets.QWebEngineView(); profile = QtWebEngineCore.QWebEngineProfile(view); page = QtWebEngineCore.QWebEnginePage(profile, view); view.setPage(page); view.resize(1100, 640); view.show()
    def js(code):
        res = []; page.runJavaScript(code, 0, res.append); n = 0
        while not res and n < 300: spin(10); n += 1
        return res[0] if res else None
    def until(test, ms=6000):
        for _ in range(ms // 50):
            if js(test) if isinstance(test, str) else test(): return True
            spin(50)
        return False
    def open_page():
        page.load(QtCore.QUrl('about:blank')); spin(150); page.load(QtCore.QUrl(U + '/presenter')); until("document.readyState === 'complete' && Boolean(window.openlpLogin)")
    open_page(); js(f"openlpLogin.set('{token}', true); 1"); open_page(); check('the page is there', until("state && (shown || enter(), Boolean(shown))"))
    js("""window.finger = (type, ...points) => { const box = document.getElementById('now').getBoundingClientRect(), place = getPlace();
      const touches = points.map(([x, y], n) => new Touch({identifier: n, target: document.getElementById('slide'), clientX: place.left + x * place.width, clientY: place.top + y * place.height}));
      document.getElementById('slide').dispatchEvent(new TouchEvent(type, {bubbles: true, cancelable: true, touches: type === 'touchend' ? [] : touches, changedTouches: touches})); return 1; }; 1""")
    fingers = lambda type, *points: js(f"finger('{type}', {', '.join(json.dumps(p) for p in points)})")
    def tap(x, y): fingers('touchstart', [x, y]); fingers('touchend', [x, y])
    display = next(d for d in live.displays if d.is_display)
    def corners(image): return [image.pixelColor(int(image.width() * x), int(image.height() * y)).name() for x, y in ((.05, .27), (.95, .27), (.05, .73), (.95, .73))]
    if not pptx:
        near = lambda name: min((sum(abs(a - b) for a, b in zip(QtGui.QColor(name).getRgb(), QtGui.QColor(c).getRgb())), n) for n, c in (('red', '#ff0000'), ('green', '#00ff00'), ('blue', '#0000ff'), ('yellow', '#ffff00'), ('black', '#000000')))[1]
        audience = lambda: [near(c) for c in corners(display.webview.grab().toImage())]; panel = lambda: [near(c) for c in corners(live.preview_display.webview.grab().toImage())]
        own = lambda: [near(c) for c in corners(view.grab(QtCore.QRect(*json.loads(js("(() => { const r = document.getElementById('now').getBoundingClientRect(), p = getPlace(); return JSON.stringify([p.left, p.top, p.width, p.height].map(Math.round)); })()")))).toImage())]
        four = ['red', 'green', 'blue', 'yellow']; check('the normal size', until(lambda: audience() == four) and until(lambda: own() == four), (audience(), own()))
        tap(.25, .25); tap(.25, .25); check('two taps: the audience sees that part', until(lambda: audience() == ['red'] * 4), audience()); check('   and the panel', until(lambda: panel() == ['red'] * 4), panel()); check('   and the presenter', own() == ['red'] * 4, own()); out and view.grab().save(f'{out}/zoom_page.png')
        fingers('touchstart', [.6, .5]); fingers('touchmove', [.1, .5]); fingers('touchmove', [-.7, .5]); fingers('touchend', [-.7, .5]); check('one finger moves it', until(lambda: audience() == ['green'] * 4), (audience(), js('JSON.stringify(zoom)'))); check('   and the slide stays the same', live.selected_row == 0)
        tap(.5, .5); tap(.5, .5); check('two taps: normal again', until(lambda: audience() == four) and own() == four, (audience(), own()))
        fingers('touchstart', [.70, .75], [.80, .75]); fingers('touchmove', [.65, .75], [.85, .75]); fingers('touchmove', [.6, .75], [.9, .75]); fingers('touchend', [.6, .75]); check('two fingers', until(lambda: audience() == ['yellow'] * 4), (audience(), js('JSON.stringify(zoom)')))
        js("document.getElementById('forward').click(); 1"); check('the next slide is normal', until(lambda: live.selected_row == 1 and audience() == four) and until(lambda: own() == four), (live.selected_row, audience(), own()))
        js("document.getElementById('zoom').click(); 1"); check('the button: the middle', until(lambda: live.zoom.area is not None and abs(live.zoom.area.x() - .25) < .01), live.zoom.area); text = js("document.getElementById('zoom').textContent"); check('   and it tells how much', text == '2 ×', text)
        js("document.getElementById('hide').click(); 1"); check('hidden: normal, and no button', until(lambda: live.zoom.area is None) and until("document.getElementById('zoom').hidden"))
    else:
        window = MainPicture.get_window(live.service_item); check('PowerPoint is there', bool(window)); far = lambda a, b: sum(abs(x - y) for x, y in zip(a, b)) / len(a)
        small = lambda i: [v for i in [i.scaled(48, 27, QtCore.Qt.AspectRatioMode.IgnoreAspectRatio, QtCore.Qt.TransformationMode.SmoothTransformation)] for y in range(27) for x in range(48) for v in i.pixelColor(x, y).getRgb()[:3]]
        def panel(): i = QtGui.QImage(); i.loadFromData(base64.b64decode(live.screen_capture)) if isinstance(live.screen_capture, str) else None; return small(i) if not i.isNull() else [0] * 3888
        def wanted(): i = get_window_image(window); s = live.zoom.area; return small(i.copy(int(s.x() * i.width()), int(s.y() * i.height()), int(s.width() * i.width()), int(s.height() * i.height())))
        check('the page may zoom', until("!document.getElementById('zoom').hidden")); until("!document.getElementById('screen').hidden", 3000); whole = small(get_window_image(window))
        tap(.3, .3); tap(.3, .3); check('two taps: a window with the bigger part', until(lambda: live.zoom.window and live.zoom.window.isVisible())); spin(900); check('   with that part', far(small(live.zoom.window.grab().toImage()), wanted()) < 1 and far(wanted(), whole) > 1.5, (far(small(live.zoom.window.grab().toImage()), wanted()), far(wanted(), whole)))
        check('   the panel shows the same', until(lambda: far(panel(), wanted()) < 4), far(panel(), wanted())); out and (live.zoom.window.grab().save(f'{out}/zoom_ppt.png'), view.grab().save(f'{out}/zoom_ppt_page.png')); before = QtCore.QRectF(live.zoom.area)
        fingers('touchstart', [.6, .5]); fingers('touchmove', [.3, .5]); fingers('touchend', [.3, .5]); check('one finger moves it', until(lambda: live.zoom.area and live.zoom.area.x() > before.x() + .05), (before, live.zoom.area))
        js("document.getElementById('forward').click(); 1"); check('the next step is normal', until(lambda: live.zoom.area is None and not live.zoom.window.isVisible())); spin(1200); check('   and the panel is whole', until(lambda: far(panel(), small(get_window_image(window))) < 3), far(panel(), small(get_window_image(window))))
        live.interrupt(); spin(1200)
    view.setPage(None); view.close()
boot.run(sys.argv[1], scenario, {'api/password': 'prova-e2e', 'api/port': 4390, 'api/websocket port': 4391, 'core/display on monitor': True}, web=True, timeout=100, qpa='windows' if pptx else 'offscreen')
