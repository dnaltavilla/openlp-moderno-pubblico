# flake8: noqa
"""sends.py <repo>: whatever is sent live from the web remote, also many times in a row, is what the audience sees in the end"""
import sys, threading, random, time, json, requests; sys.path.insert(0, __file__.rsplit('\\',1)[0].rsplit('/',1)[0]); import boot
def scenario(check, spin, root):
    from openlp.core.common.registry import Registry
    from openlp.core.lib.serviceitem import ServiceItem
    r = Registry(); live = r.get('live_controller'); songs = r.get('songs'); sm = r.get('service_manager'); U = 'http://127.0.0.1:4390/api/v2/'
    def run(*functions):
        out = [None] * len(functions)
        def go(i, f): out[i] = f()
        ts = [threading.Thread(target=go, args=(i, f)) for i, f in enumerate(functions)]; [t.start() for t in ts]
        while any(t.is_alive() for t in ts): spin(5)
        return out
    http = lambda method, path, **k: requests.request(method, U + path, timeout=30, **k)
    H = {'Authorization': run(lambda: http('POST', 'core/login', json={'username': 'openlp', 'password': 'prova-e2e'}))[0].json()['token']}
    ids = {}
    for n in range(8):
        text = '\n\n'.join(f'{v}) ' + '\n'.join(f'Canto {n} strofa {v} riga {i}' for i in range(1, 19)) for v in range(1, 5))
        p = run(lambda: http('POST', 'songs/parse', headers=H, json={'text': f'Canto {n}\n\n{text}'}))[0].json()
        ids[run(lambda: http('POST', 'songs/', headers=H, json={**p, 'authors': []}))[0].json()['id']] = f'Canto {n}'
    for i in ids: songs.add_to_service_remote([songs.create_item_from_id(i), True])
    spin(500); check('service', len(sm.service_items) == 8, len(sm.service_items))
    shown = lambda: live.displays[0]._run_javascript('Reveal.getCurrentSlide().innerText', is_sync=True) or ''
    def settle():
        old = None
        for _ in range(60):
            spin(100); new = (live.service_item and live.service_item.title, shown())
            if new == old and not live.service_item.is_creating_slides: return new
            old = new
        return old
    # Requests which are sent almost together, on connections of their own, can arrive in another order when the computer is busy. What counts is the last one which arrived.
    from flask import request; arrived = []
    def note(): request.path.endswith(('service/show', 'songs/live')) and arrived.append(request.get_json()['id'])
    from openlp.core.api.http.server import application; application.before_request_funcs.setdefault(None, []).append(note)
    rnd = random.Random(7); keys = list(ids); wrong = []; codes = []
    def song(i): return lambda: http('POST', 'plugins/songs/live', headers=H, json={'id': i}).status_code
    def entry(n): return lambda: http('POST', 'service/show', headers=H, json={'id': sm.service_items[n]['service_item'].unique_identifier}).status_code
    for round_ in range(14):
        last = None; pause = rnd.choice((0.02, 0.04, 0.08, 0.15)); jobs = []
        for _ in range(3):
            n = rnd.randrange(8); last = f'Canto {n}'; jobs.append((song(keys[n]) if rnd.random() < .5 else entry(n)))
        def together():
            result = []; ts = []
            for j in jobs: ts.append(threading.Thread(target=lambda j=j: result.append(j()))); ts[-1].start(); time.sleep(pause)
            [t.join() for t in ts]; return result
        arrived.clear()
        def image(): return http('GET', 'core/live-image').status_code
        codes += run(together, image)[0]; title, text = settle()
        lines = live.preview_widget.current_slide_number(); sent = last; names = {s['service_item'].unique_identifier: s['service_item'].title for s in sm.service_items}; last = ids.get(arrived[-1]) or names.get(arrived[-1], last)
        if last != sent: print('ORDER: sent last', sent, 'arrived last', last)
        if title != last or not text.startswith(last) or 'strofa 1' not in text or lines != 0: wrong.append((round_, pause, last, title, text[:22], lines))
    check('the last one is live', not wrong, f'{len(wrong)} of 14: {wrong[:5]}'); print('codes', sorted(set(codes)))
    title, _ = (run(entry(2)), settle())[1]; rows = [3, 5, 1, 6, 2]; run(lambda: [http('POST', 'controller/show', headers=H, json={'id': n}) for n in rows]); _, text = settle()
    check('the last slide', live.selected_row == 2 and text.split('\n')[0] == live.service_item.display_slides[2]['text'].split('\n')[0], (live.selected_row, text[:30]))
    old_id = sm.service_items[4]['service_item'].unique_identifier; run(entry(1)); settle(); sm.service_items[4]['service_item'].update_theme(None); check('changed in the meantime', sm.service_items[4]['service_item'].unique_identifier != old_id)
    a = run(lambda: http('POST', 'service/show', headers=H, json={'id': old_id}))[0]; title, _ = settle(); check('an entry which has changed goes live too', title == 'Canto 4', (a.status_code, title))
    a = run(lambda: http('POST', 'service/show', headers=H, json={'id': '12345678-1234-11ef-9234-123456789012'}), song(99999)); a = [getattr(x, 'status_code', x) for x in a]; check('what is not there says so', a == [409, 409], a)
    check('nothing has changed', settle()[0] == 'Canto 4')
boot.run(sys.argv[1], scenario, {'api/password': 'prova-e2e', 'api/port': 4390, 'api/websocket port': 4391, 'api/ip address': '127.0.0.1', 'core/display on monitor': True, 'advanced/expand service item': False}, web=True, timeout=85)
