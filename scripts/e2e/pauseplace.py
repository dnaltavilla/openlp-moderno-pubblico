# flake8: noqa
"""pauseplace.py <repo> <animations.pptx> <video.pptx>: after a verse PowerPoint goes on at the same animation and at the same second of the video.
The first file needs two clicks on its first slide, the second one a video on its second slide. MONITOR=1 uses the whole screen."""
import sys, os, threading, time
sys.path.insert(0, __file__.rsplit('\\',1)[0].rsplit('/',1)[0]); import boot
files = sys.argv[2:4]; PORT = 4432
def scenario(check, spin, root):
    import requests
    from openlp.core.common.registry import Registry
    from openlp.core.lib import ItemCapabilities
    from openlp.core.lib.serviceitem import ServiceItem
    from openlp.core.lib.windowpicture import get_window_image
    from openlp.core.ui import HideMode
    r = Registry(); live = r.get('live_controller'); U = f'http://127.0.0.1:{PORT}/api/v2/'
    def http(method, path, **k):
        result = {}; t = threading.Thread(target=lambda: result.update(r=requests.request(method, U + path, timeout=60, **k))); t.start()
        while t.is_alive(): spin(10)
        return result['r']
    H = {'Authorization': http('POST', 'core/login', json={'username': 'openlp', 'password': 'prova-e2e'}).json()['token']}
    x = ServiceItem(); x.name = 'custom'; x.title = 'Verso'; x.add_icon(); x.add_capability(ItemCapabilities.CanPreview); x.add_from_text('Un verso'); 
    doc = lambda: r.get('plugin_manager').get_plugin_by_name('presentations').media_item.message_listener.live_handler.doc
    def picture():
        window = next(filter(None, r.execute('presentations_window')), None); return get_window_image(window) if window else None
    def differs(a, b):
        points = [(i * a.width() // 40, j * a.height() // 24) for i in range(3, 37) for j in range(4, 22)]
        return sum(sum(abs(p - q) for p, q in zip(a.pixelColor(*z).getRgb(), b.pixelColor(*z).getRgb())) > 60 for z in points)
    def place(): v = doc().get_view(); return doc().get_slide_number(), v.GetClickIndex(), v.GetClickCount()
    def start(path):
        d = http('POST', 'presenter/', headers=H, files={'files': (os.path.basename(path), open(path, 'rb'))}).json(); http('POST', f"presenter/{d['id']}/live", headers=H); spin(2500); return d['id']
    start(files[0]); clean = picture(); print('start', place(), clean and clean.size().toTuple())
    for clicks in (1, 2):
        live.on_slide_selected_next(); spin(1800); before, look = place(), picture(); check(f'{clicks} clicks', before[1] == clicks, before); 
        for name, away, back in (('verse', lambda: live.add_service_item(x), lambda: live.resume_presentation()), ('black', lambda: live.set_hide_mode(HideMode.Blank), lambda: live.set_hide_mode(None)), ('desktop', lambda: live.set_hide_mode(HideMode.Screen), lambda: live.set_hide_mode(None))):
            away(); spin(1200); t = time.perf_counter(); back(); took = time.perf_counter() - t; spin(1800); after, now = place(), picture(); check(f'{name}: the same animation', after == before, (before, after)); check(f'{name}: the same picture', now is not None and differs(look, now) == 0, now and differs(look, now)); print(f'   {took:.1f} s, before the animations it differs in', differs(clean, look))
    # The presenter has chosen another slide in the meantime
    live.add_service_item(x); spin(1000); live.move_paused(2); live.resume_presentation(); spin(1500); check('another slide begins at its start', place()[:2] == (3, 0), place())
    start(files[1]); live.on_slide_selected_index([1]); spin(1500)
    if not doc().get_media_status() or not doc().get_media_status()['is_playing']: live.on_slide_selected_next(); spin(1500)
    spin(3500); a = doc().get_media_status(); t = time.perf_counter(); print('video', a, place()); check('the video plays', a and a['is_playing'], a)
    live.add_service_item(x); spin(2500); live.resume_presentation(); spin(700); b = doc().get_media_status(); print('after the verse', b, place()); check('the video goes on where it was', b and b['is_playing'] and a['position'] - 300 <= b['position'] <= a['position'] + 3500, (a, b))
    doc().control_media('pause'); spin(500); a = doc().get_media_status(); live.add_service_item(x); spin(1500); live.resume_presentation(); spin(1200); b = doc().get_media_status(); check('a paused video stays paused at its place', b and not b['is_playing'] and abs(a['position'] - b['position']) < 400, (a, b))
    r.get('plugin_manager').finalise_plugins()
boot.run(sys.argv[1], scenario, {'api/password': 'prova-e2e', 'api/user id': 'openlp', 'api/authentication enabled': True, 'api/port': PORT, 'api/websocket port': PORT + 1, 'core/display on monitor': 'MONITOR' in os.environ, 'presentations/status': 1}, web=True, timeout=110, qpa='windows')
