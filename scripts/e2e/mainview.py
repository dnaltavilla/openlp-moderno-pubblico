# flake8: noqa
"""mainview.py <repo> <clip.mp4> [folder for pictures] [file.pptx]: the page /main shows what the audience sees, also videos"""
import sys, time, os
sys.path.insert(0, __file__.rsplit('\\',1)[0].rsplit('/',1)[0]); import boot
clip = sys.argv[2]; out = sys.argv[3] if len(sys.argv) > 3 else None; office = sys.argv[4] if len(sys.argv) > 4 else None; PORT = 4404 if office else 4400
def scenario(check, spin, root):
    from PySide6 import QtCore, QtGui, QtWebEngineCore, QtWebEngineWidgets
    from openlp.core.common.registry import Registry
    from openlp.core.lib import ItemCapabilities
    from openlp.core.lib.serviceitem import ServiceItem
    from openlp.core.ui import HideMode
    from openlp.core.api.websockets import main_picture
    r = Registry(); live = r.get('live_controller')
    check('nothing is done without a page', main_picture.timer is None and main_picture.thread_pool is None)
    # How long the user interface has to wait
    worst = [0, time.perf_counter()]; beat = QtCore.QTimer(timerType=QtCore.Qt.TimerType.PreciseTimer)
    def on_beat(): now = time.perf_counter(); worst[0] = max(worst[0], now - worst[1]); worst[1] = now
    beat.timeout.connect(on_beat); beat.start(10)
    view = QtWebEngineWidgets.QWebEngineView(); profile = QtWebEngineCore.QWebEngineProfile('e2emain', view); profile.setHttpAcceptLanguage('it'); page = QtWebEngineCore.QWebEnginePage(profile, view); view.setPage(page)
    view.setAttribute(QtCore.Qt.WidgetAttribute.WA_DontShowOnScreen); view.resize(640, 360); view.show()
    def js(code):
        res = []; page.runJavaScript(code, 0, res.append); n = 0
        while not res and n < 300: spin(10); n += 1
        return res[0] if res else None
    script = QtWebEngineCore.QWebEngineScript(); script.setInjectionPoint(QtWebEngineCore.QWebEngineScript.InjectionPoint.DocumentCreation); script.setWorldId(QtWebEngineCore.QWebEngineScript.ScriptWorldId.MainWorld)
    script.setSourceCode("window.shown = 0; Object.defineProperty(Document.prototype, 'hidden', {get: () => false}); const drawImage = CanvasRenderingContext2D.prototype.drawImage; CanvasRenderingContext2D.prototype.drawImage = function (...a) { if (this.canvas.id === 'screen') { window.shown += 1; } return drawImage.apply(this, a); };"); page.scripts().insert(script)
    page.load(QtCore.QUrl(f'http://127.0.0.1:{PORT}/main'))
    for _ in range(60):
        spin(250)
        if js('window.shown') and js('window.shown') > 0: break
    spin(500)
    middle = lambda x=.5, y=.5: js(f"JSON.stringify([...document.getElementById('screen').getContext('2d').getImageData(Math.round(document.getElementById('screen').width * {x}), Math.round(document.getElementById('screen').height * {y}), 1, 1).data].slice(0, 3))")
    def rate(ms=3000):
        a = js('window.shown'); t = time.perf_counter(); worst[0] = 0; spin(ms); b = js('window.shown'); return round((b - a) / (time.perf_counter() - t), 1)
    def shot(name):
        if out: view.grab().save(f'{out}/{name}.png')
    has_white = "(() => { const c = document.getElementById('screen'), d = c.getContext('2d').getImageData(0, 0, c.width, c.height).data; let n = 0; for (let i = 0; i < d.length; i += 4) { if (d[i] > 200 && d[i + 1] > 200 && d[i + 2] > 200) { n += 1; } } return n; })()"
    check('a page looks at it', js('window.shown') > 0 and main_picture.timer.isActive(), js('window.shown'))
    x = ServiceItem(); x.name = 'custom'; x.title = 'Testo'; x.add_icon(); x.add_capability(ItemCapabilities.CanPreview); x.add_from_text('Prima slide\ncon due righe'); x.add_from_text('Seconda'); live.add_service_item(x); spin(2200)
    a = js(has_white); check('words', a > 100, a); shot('main_text'); live.on_slide_selected_index([1]); spin(1500); b = js(has_white); check('the next slide', b > 100 and b != a, (a, b))
    spin(4000); quiet = rate(); print('words: pictures per second', quiet); check('nothing is sent when nothing moves', quiet < 1, quiet)
    live.set_hide_mode(HideMode.Blank); spin(1200); check('black', js(has_white) == 0, js(has_white)); live.set_hide_mode(None); steps = []
    for _ in range(12): spin(250); steps.append(js(has_white))
    check('words again', max(steps[:6]) > 100, steps)
    if office:
        import requests, threading
        res = {}; U = f'http://127.0.0.1:{PORT}'
        def go():
            t = requests.post(U + '/api/v2/core/login', json={'username': 'openlp', 'password': 'prova-e2e'}).json()['token']; H = {'Authorization': t}
            d = requests.post(U + '/api/v2/presenter/', headers=H, files={'files': ('Predica.pptx', open(office, 'rb'))}).json(); res['live'] = requests.post(U + '/api/v2/presenter/' + d['id'] + '/live', headers=H).status_code
        t = threading.Thread(target=go); t.start()
        while t.is_alive(): spin(20)
        check('PowerPoint', res.get('live') == 204, res); spin(3000); shot('main_ppt_1'); a = [middle(i / 10, j / 10) for i in range(1, 10) for j in range(1, 10)]
        live.on_slide_selected_index([1]); spin(2000); n = rate(); print('PowerPoint with a video: pictures per second', n, 'longest wait', round(worst[0] * 1000), 'ms'); check('the video in PowerPoint is smooth', n >= 10, n); b = [middle(i / 10, j / 10) for i in range(1, 10) for j in range(1, 10)]; check('its next slide', a != b, (a[:3], b[:3])); shot('main_ppt_2')
    else:
        v = ServiceItem(); v.name = 'media'; v.title = 'Video'; v.add_icon(); v.processor = 'qt6'; v.add_capability(ItemCapabilities.RequiresMedia); v.add_capability(ItemCapabilities.CanAutoStartForLive); v.add_from_command(os.path.dirname(clip), os.path.basename(clip), '')
        live.add_service_item(v); spin(1200); live.media_player.media_player.playbackState() == live.media_player.media_player.PlaybackState.PlayingState or r.get('media_controller').media_play(live); spin(1500); m = live.media_player; f = m.video_widget.videoSink().videoFrame(); print('state', m.media_player.playbackState(), m.media_player.mediaStatus(), m.media_player.position(), 'frame', f.isValid(), f.size(), 'item', live.service_item.title, live.service_item.is_media(), live.service_item.requires_media(), 'hide', live.get_hide_mode(), 'equal', main_picture.equal_count, 'interval', main_picture.timer.interval(), 'visible', live.media_widget.isVisible()); a = middle(.3, .3); n = rate(4000); print('video: pictures per second', n, 'longest wait', round(worst[0] * 1000), 'ms'); shot('main_video'); check('the video is smooth', n >= 15, n); check('and not black', js("(() => { const c = document.getElementById('screen'), d = c.getContext('2d').getImageData(0, 0, c.width, c.height).data; let n = 0; for (let i = 0; i < d.length; i += 4) { if (d[i] + d[i + 1] + d[i + 2] > 60) { n += 1; } } return n / (c.width * c.height); })()") > .1)
        live.add_service_item(x); spin(2200); check('words after the video', js(has_white) > 100)
    page.load(QtCore.QUrl('about:blank')); spin(1200); check('nothing is done any more', not main_picture.timer.isActive() and main_picture.thread_pool is None)
    view.close(); view.deleteLater(); spin(200); r.get('plugin_manager').finalise_plugins()
boot.run(sys.argv[1], scenario, {'api/password': 'prova-e2e', 'api/user id': 'openlp', 'api/authentication enabled': True, 'api/port': PORT, 'api/websocket port': PORT + 1, 'core/display on monitor': 'SINGLE' not in os.environ, 'presentations/status': 1}, web=True, timeout=75, qpa='windows' if office else 'offscreen')
