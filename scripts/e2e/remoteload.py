# flake8: noqa
"""remoteload.py <repo>: the commands of the web remote while OpenLP is busy, and wrong ones. Nothing may get lost or go wrong."""
import os, sys, threading, time, requests; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import boot
def scenario(check, spin, root):
    import gc, logging
    from openlp.core.common.registry import Registry
    r = Registry(); live = r.get('live_controller'); sm = r.get('service_manager'); U = 'http://127.0.0.1:4390/api/v2/'
    problems = []; old_hook = sys.excepthook; sys.excepthook = lambda kind, error, trace: problems.append(repr(error))
    class Watch(logging.Handler):
        def emit(self, record): problems.append(record.getMessage()[:300])
    watch = Watch(logging.ERROR); logging.getLogger().addHandler(watch)
    def http(method, path, busy=0, **k):
        res = []; t = threading.Thread(target=lambda: res.append(requests.request(method, U + path, timeout=20, **k))); t.start()
        if busy: time.sleep(busy); gc.collect()
        while t.is_alive(): spin(5)
        return res[0]
    H = {'Authorization': http('POST', 'core/login', json={'username': 'openlp', 'password': 'prova-e2e'}).json()['token']}
    ids = [http('POST', 'songs/', headers=H, json={'title': f'Canto {n}', 'authors': [], 'verse_order': '', 'copyright': '', 'verses': [{'type': 'v', 'number': '1', 'text': f'Parole {n}'}]}).json()['id'] for n in range(4)]
    problems.clear(); codes = []
    for n in range(12): codes.append(http('POST', 'plugins/songs/add', busy=.12 if n % 2 else 0, headers=H, json={'id': ids[n % 4]}).status_code)
    spin(500); check('all of them are added while OpenLP is busy', len(sm.service_items) == 12 and set(codes) == {204}, (len(sm.service_items), codes)); check('no errors', not problems, problems[:3])
    check('in the right order', [i['service_item'].title for i in sm.service_items] == [f'Canto {n % 4}' for n in range(12)], [i['service_item'].title for i in sm.service_items])
    # Every kind of item, live and into the service
    from pathlib import Path; from PySide6.QtGui import QPixmap, QColor; import wave, shutil
    from openlp.plugins.custom.lib.db import CustomSlide; from openlp.plugins.custom.lib.customxmlhandler import CustomXML
    from openlp.plugins.bibles.lib.db import BibleDB
    x = CustomXML(); x.add_verse_to_lyrics('custom', '1', 'Avviso personale'); cm = r.get('custom').plugin.db_manager; cm.save_object(CustomSlide(title='Avviso', text=str(x.extract_xml(), 'utf-8'), credits='', theme_name=''))
    bibles = r.get('bibles'); m = bibles.plugin.manager; b = BibleDB(bibles.plugin, path=m.path, name='Prova', file=Path('Prova.sqlite')); [b.save_meta(k, v) for k, v in (('name', 'Prova'), ('language_id', 73), ('copyright', ''), ('permissions', ''))]
    book = b.create_book('Giovanni', 43, 2); [b.create_verse(book.id, c, v, f'Giovanni testo {c} {v}') for c in (1, 2, 3) for v in range(1, 37)]; b.session.commit(); m.reload_bibles(); bibles.reload_bibles()
    p = QPixmap(320, 180); p.fill(QColor('red')); f = Path(root) / 'fotoprova.png'; p.save(str(f)); from openlp.plugins.images.lib.db import Item as Picture; from openlp.plugins.media.lib.db import Item as Sound; from openlp.core.common import sha256_file_hash; r.get('images').manager.save_object(Picture(name=f.name, file_path=str(f), file_hash=sha256_file_hash(f)))
    w = Path(root) / 'suonoprova.wav'
    with wave.open(str(w), 'wb') as sound: sound.setnchannels(1); sound.setsampwidth(2); sound.setframerate(8000); sound.writeframes(bytes(16000 * 3))
    r.get('media').manager.save_object(Sound(name=w.name, file_path=str(w))); 
    from PySide6.QtGui import QPdfWriter, QPainter; from openlp.plugins.presentations.lib.db import Item as Slides
    pdf = Path(root) / 'relazioneprova.pdf'; writer = QPdfWriter(str(pdf)); painter = QPainter(writer); painter.drawText(500, 500, 'Uno'); writer.newPage(); painter.drawText(500, 500, 'Due'); painter.end(); r.get('presentations').manager.save_object(Slides(name=pdf.name, file_path=str(pdf))); spin(500)
    wanted = [('presentations', 'relazioneprova'), ('songs', 'Canto 1'), ('custom', 'Avviso'), ('images', 'fotoprova'), ('bibles', 'Giovanni 3:16'), ('media', 'suonoprova')]
    for plugin, text in wanted:
        problems.clear(); found = http('GET', f'plugins/{plugin}/search', headers=H, params={'text': text}); found = found.json() if found.ok else found.status_code
        check(f'{plugin}: found', isinstance(found, list) and len(found) == 1, found)
        if not isinstance(found, list) or not found: continue
        n = len(sm.service_items); added = http('POST', f'plugins/{plugin}/add', headers=H, json={'id': found[0][0]}).status_code; spin(400); check(f'{plugin}: added', added == 204 and len(sm.service_items) == n + 1, (added, problems[:2]))
        problems.clear(); shown = http('POST', f'plugins/{plugin}/live', headers=H, json={'id': found[0][0]}).status_code; spin(300); check(f'{plugin}: live', shown == 204 and live.service_item.name in (plugin, 'images' if plugin == 'presentations' else plugin), (shown, problems[:2]))
    # What is wrong gets an answer, and changes nothing. It is written in the log, which is no problem.
    logging.getLogger().removeHandler(watch)
    title, n = live.service_item.title, len(sm.service_items); problems.clear()
    for method, path, body in (('POST', 'plugins/songs/add', {'id': 9999}), ('POST', 'plugins/songs/add', {'id': None}), ('POST', 'plugins/songs/add', [1]), ('POST', 'plugins/songs/live', {'id': None}), ('POST', 'plugins/songs/live', {'id': 'abc'}), ('POST', 'plugins/none/add', {'id': 1}), ('POST', 'plugins/none/live', {'id': 1}),
                               ('POST', 'plugins/bibles/add', {'id': 'Nessuno 9:9'}), ('POST', 'plugins/images/add', {'id': 9999}), ('POST', 'plugins/media/add', {'id': 9999}), ('POST', 'plugins/custom/add', {'id': 9999}), ('POST', 'service/show', [1]), ('POST', 'service/show', {'id': 'abc'}), ('POST', 'service/delete_item', {'id': 'abc'}), ('POST', 'controller/show', {'id': None}), ('POST', 'controller/show', {'id': 'x'}), ('POST', 'controller/show', {'id': -1}),
                               ('POST', 'controller/progress', [1]), ('POST', 'core/display', [1]), ('POST', 'plugins/alerts', [1]), ('POST', 'plugins/bibles/search-options', [1]), ('POST', 'core/login', [1])):
        a = http(method, path, headers=H, json=body); spin(80); check(f'{method} {path} {body}', 400 <= a.status_code < 500 and live.service_item.title == title and len(sm.service_items) == n and not problems, (a.status_code, live.service_item.title, len(sm.service_items) - n, problems[:2])); problems.clear()
        title, n = live.service_item.title, len(sm.service_items)
    http('POST', 'plugins/songs/live', headers=H, json={'id': ids[0]}); http('POST', 'controller/show', headers=H, json={'id': 999}); spin(200); check('a slide which is not there', live.selected_row == 0 and not problems, (live.selected_row, problems[:2]))
    check('the state', http('GET', 'controller/state').json()['display'] == 'show'); http('POST', 'core/display', headers=H, json={'display': 'theme'}); spin(200); check('the state when hidden', http('GET', 'controller/state').json()['display'] == 'theme')
    sys.excepthook = old_hook
boot.run(sys.argv[1], scenario, {'api/password': 'prova-e2e', 'api/authentication enabled': True, 'api/port': 4390, 'api/websocket port': 4391, 'api/ip address': '127.0.0.1', 'core/display on monitor': True, 'custom/status': 1, 'presentations/status': 1}, web=True, timeout=60)
