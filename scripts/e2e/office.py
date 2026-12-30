# flake8: noqa
"""It uses PowerPoint, or LibreOffice when OPENLP_E2E_LIBREOFFICE is set.
office.py <repo> <folder of LibreOffice> <file.pptx with 3 slides, notes, an animation on the 2nd> [folder for pictures] [seconds to go on for a browser]"""
import os, sys, threading, requests, time
sys.path.insert(0, __file__.rsplit('\\',1)[0].rsplit('/',1)[0]); import boot
from pathlib import Path
office, source = Path(sys.argv[2]), Path(sys.argv[3]); out = sys.argv[4] if len(sys.argv) > 4 else None; serve = int(sys.argv[5]) if len(sys.argv) > 5 else 0
def scenario(check, spin, root):
    from PySide6 import QtCore
    from openlp.core.common.registry import Registry
    from openlp.core.ui import HideMode
    from openlp.plugins.presentations.lib import officeclient
    r = Registry(); live = r.get('live_controller'); U = 'http://127.0.0.1:4390'; P = '/api/v2/presenter/'
    def http(method, path, **k):
        result = {}
        t = threading.Thread(target=lambda: result.update(r=requests.request(method, U + path, timeout=90, **k))); t.start(); longest = 0
        while t.is_alive(): start = time.perf_counter(); spin(10); longest = max(longest, time.perf_counter() - start)
        http.longest = longest; return result['r']
    H = {'Authorization': http('POST', '/api/v2/core/login', json={'username': 'openlp', 'password': 'prova-e2e'}).json()['token']}
    send = lambda: http('POST', P, headers=H, files={'files': ('Predica: 1/2.pptx', open(source, 'rb'))})
    a = send(); check('clear error while it is off', a.status_code >= 400 and a.json()['error'] == 'plugin-off', a.text); check('told before too', http('GET', P, headers=H).json()['has_office'] is False)
    officeclient.get_office_path = lambda: office; is_libre = 'OPENLP_E2E_LIBREOFFICE' in os.environ
    if is_libre:
        from openlp.plugins.presentations.lib.powerpointcontroller import PowerpointController; PowerpointController.check_available = lambda self: False
        for c in r.get('plugin_manager').get_plugin_by_name('presentations').controllers.values(): c.available = None
    r.get('main_window').tools_screen_share_item.trigger(); form = r.get('screen_share_form'); form.show_kind('file'); spin(200); check('button to switch it on', form.office_button.isVisible() and 'Switch on' in form.office_button.text(), form.office_button.text())
    form.office_button.click(); spin(300); check('switched on', http('GET', P, headers=H).json()['has_office'] and not form.office_button.isVisible(), form.status_label.text())
    if out: form.grab().save(f'{out}/office_form.png')
    t = time.time(); a = send(); check('sent', a.status_code == 201 and a.json()['count'] == 3, a.text); print('seconds', round(time.time() - t, 1), 'longest wait of the window', round(http.longest * 1000), 'ms')
    d = a.json(); check('notes', len(d['notes']) == 3 and all(n.strip() for n in d['notes']), d.get('notes')); check('small picture', http('GET', f"{P}{d['id']}/1/small", headers=H).status_code in (200, 404))
    t = time.time(); check('present', http('POST', P + d['id'] + '/live', headers=H).status_code == 204, ''); print('live after', round(time.time() - t, 1), 's'); spin(1500)
    state = lambda: http('GET', P, headers=H).json()['live']; s = state(); check('state', (s['id'], s['selected'], s['count'], s['has_steps'], s['hidden']) == (d['id'], 0, 3, True, False), s)
    print('program', r.get('plugin_manager').get_plugin_by_name('presentations').media_item.find_controller_by_type(source))
    step = lambda f: (http('POST', P + 'step', headers=H, json={'forward': f}), spin(900))[0].status_code
    check('second', step(True) == 204 and state()['selected'] == 1, state()); check('the animation comes first', step(True) == 204 and state()['selected'] == 1, state()); check('then the third', step(True) == 204 and state()['selected'] == 2, state())
    step(True); step(True); s = state(); check('it stays on the last one', s['id'] == d['id'] and s['selected'] == 2, s); step(False); step(False); check('back', state()['selected'] == 1, state()); check('step needs login', http('POST', P + 'step', json={'forward': True}).status_code == 401)
    http('POST', '/api/v2/controller/show', headers=H, json={'id': 0}); spin(900); check('jump', state()['selected'] == 0, state())
    http('POST', P + 'hide', headers=H, json={'hidden': True}); spin(600); check('black', state()['hidden']); http('POST', P + 'hide', headers=H, json={'hidden': False}); spin(600); check('back again', not state()['hidden'])
    check('not deleted while live', http('DELETE', P + d['id'], headers=H).status_code == 409)
    if serve: print('SERVING', flush=True); spin(serve * 1000)
    from openlp.core.lib.serviceitem import ServiceItem
    x = ServiceItem(); x.name = 'custom'; x.title = 'Testo'; x.add_icon(); 
    from openlp.core.lib import ItemCapabilities
    x.add_from_text('Dopo'); live.add_service_item(x); spin(1200); check('something else takes its place', state()['id'] is None, state()); check('now it can be deleted', http('DELETE', P + d['id'], headers=H).status_code == 204)
    form.close(); r.get('plugin_manager').finalise_plugins()
boot.run(sys.argv[1], scenario, {'api/password': 'prova-e2e', 'api/port': 4390, 'api/websocket port': 4391, 'core/display on monitor': True}, web=True, timeout=95 + serve)
