# flake8: noqa
"""remote.py <repo> [seconds to go on for a browser] [folder with the language packages] [folder with the web remote]: a song is made and changed from a phone, only with a login, and a change which comes too late is refused"""
import sys, threading, requests
sys.path.insert(0, __file__.rsplit('\\',1)[0].rsplit('/',1)[0]); import boot
# Usage: remote.py <repo> [seconds to go on for a browser] [folder with the language packages] [folder with the web remote]
serve = int(sys.argv[2]) if len(sys.argv) > 2 else 0
models, remotes = (sys.argv + [None] * 4)[3:5]
def scenario(check, spin, root):
    from openlp.core.common.registry import Registry
    r = Registry(); live = r.get('live_controller'); songs = r.get('songs'); U = 'http://127.0.0.1:4390'
    def http(method, path, **k):
        out = {}
        t = threading.Thread(target=lambda: out.update(r=requests.request(method, U + path, timeout=20, **k))); t.start()
        while t.is_alive(): spin(20)
        return out['r']
    tok = http('POST', '/api/v2/core/login', json={'username': 'openlp', 'password': 'prova-e2e'}).json()['token']; H = {'Authorization': tok}
    check('no login', http('GET', '/api/v2/songs/').status_code == 401)
    p = http('POST', '/api/v2/songs/parse', headers=H, json={'text': 'Grande sei\n\n1) Uno\n\nCoro: Alleluia\n\n2) Due\n\nCoro'}).json()
    a = http('POST', '/api/v2/songs/', headers=H, json={**p, 'authors': []}); check('created', a.status_code == 201, a.text); d = a.json()
    check('in the list', any('Grande sei' in songs.list_view.item(i).text() for i in range(songs.list_view.count())))
    songs.go_live_remote([d['id'], True]); spin(1200)
    d = http('GET', f"/api/v2/songs/{d['id']}", headers=H).json(); check('is live', d['is_live'])
    d['verses'][1]['text'] = 'Alleluia nuovo'; b = http('PUT', f"/api/v2/songs/{d['id']}", headers=H, json=d); spin(600); check('changed', b.status_code == 200, b.text)
    t = [x['text'] for x in live.service_item.display_slides]; check('live updated', t == ['Uno', 'Alleluia nuovo', 'Due', 'Alleluia nuovo'], t)
    check('conflict', http('PUT', f"/api/v2/songs/{d['id']}", headers=H, json=d).status_code == 409)
    check('page', 'id="editor"' in http('GET', '/song-editor').text)
    C = '/api/v2/controller/'
    check('nobody else can change the slides', [http('POST', path, json={'action': 'next', 'id': 1, 'display': 'blank', 'visible': True}).status_code
          for path in (C + 'show', C + 'progress', '/api/v2/service/show', '/api/v2/core/display', C + 'translation')] == [401] * 5)
    s = http('GET', C + 'live-text').json(); check('words for the singers', [x['lines'] for x in s['slides']] == [['Uno'], ['Alleluia nuovo'], ['Due'], ['Alleluia nuovo']] and s['selected'] == live.selected_row, s)
    http('POST', C + 'show', headers=H, json={'id': 2}); spin(300); check('follow', http('GET', C + 'live-text').json()['selected'] == 2)
    check('live song', http('GET', '/api/v2/songs/live', headers=H).json()['id'] == d['id'])
    check('no translation yet', http('GET', C + 'translation', headers=H).json()['visible'] is False)
    if models:
        from pathlib import Path
        from openlp.core.lib import translation as tr; tr.get_packages_path = lambda: Path(models)
        r.get('settings').setValue('translation/languages', ['en'])
        p = http('POST', C + 'translation', headers=H, json={'visible': True, 'language': 'en'}); check('translate', p.status_code == 200, p.text)
        for _ in range(100):
            state = http('GET', C + 'translation', headers=H).json()
            if state['visible']: break
            spin(200)
        s = http('GET', C + 'live-text').json(); check('translated', state['visible'] and all(x['translation'] for x in s['slides']), (state, s))
        http('POST', C + 'translation', headers=H, json={'visible': False}); spin(200); check('hidden', not live.service_item.has_visible_translation())
    if remotes:
        import shutil; from openlp.core.common.applocation import AppLocation
        shutil.copytree(remotes, AppLocation.get_section_data_path('remotes'), dirs_exist_ok=True); check('menu in the web remote', '/remote-extras.js' in http('GET', '/').text)
    if serve: print('SERVING', flush=True); spin(serve * 1000)
boot.run(sys.argv[1], scenario, {'api/password': 'prova-e2e', 'api/port': 4390, 'api/websocket port': 4391, 'api/ip address': '127.0.0.1'}, web=True, timeout=60 + serve)
