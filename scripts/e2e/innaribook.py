# flake8: noqa
"""innaribook.py <repo> <folder for pictures>: import whole collections of Innari.it, from a small copy of the site with invented songs"""
import sys, json, threading, time; ARGS = list(sys.argv); sys.path.insert(0, __file__.replace('\\','/').rsplit('/',1)[0]); import boot
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse
out = ARGS[2]; site = {'login': False, 'down': False, 'pages': 0, 'slow': 0}; COUNT = 300
def entry(n): return {'id': str(1000 + n), 'titolo': f'Canto {n}', 'autore': 'grupposito', 'innario': 'Privata ', 'numero': str(n), 'chiaveLabel': 'SOLm', 'tempo': '4/4', 'bpm': '0', 'primoVerso': 'Prima',
    'testo': '' if n == 5 else f'{{v1}}\r\nPri{{SOL}}ma riga {n} perché\r\nseconda{{DO}} riga\r\n{{c}}\r\nRi{{RE}}tornello {n}\r\n{{v2}}\r\nAncora {n}'}
class Site(BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'
    def log_message(self, *a): pass
    def answer(self, text, kind='application/json; Charset=UTF-8', encoding='utf-8'):
        data = text.encode(encoding); self.send_response(500 if site['down'] else 200); self.send_header('Content-Type', kind); self.send_header('Content-Length', str(len(data))); self.end_headers(); self.wfile.write(data)
    def do_GET(self):
        u = urlparse(self.path); q = {k: v[0] for k, v in parse_qs(u.query).items()}
        if 'termini' in u.path: return self.answer('<title>Termini</title><p>Pagina', 'text/html')
        if 'groups' in u.path: return self.answer('{"ok":true,"groups":[]}' if site['login'] else '{"ok":false,"error":"login_required"}')
        if q.get('mode') == 'innari': return self.answer(json.dumps({'innari': [{'id': '1', 'nome': 'Pubblica', 'numeroBrani': 2}] + ([{'id': '9', 'nome': 'Privata ', 'numeroBrani': COUNT}] if site['login'] else [])}))
        if q.get('action') == 'downloadinnario':
            if q['id'] == '9' and not site['login']: return self.answer('{"ok":false,"error":"no"}')
            return self.answer(json.dumps({'ok': True, 'innario': {}, 'songs': [entry(n) for n in (range(1, COUNT + 1) if q['id'] == '9' else (901, 902))]}, ensure_ascii=False))
        if 'iddoc' not in q: return self.answer('')
        site['pages'] += 1; n = int(q['iddoc']) - 1000; time.sleep(site['slow'])
        self.answer(f'<title>Canto</title>{"x" * 200000}<div class="innari2026SongDetailRow"><span>Autore</span><strong class="a"><a href="#">grupposito</a></strong></div><div class="innari2026SongDetailRow"><span>Traduzione</span><strong>Ivo Prov\u00e0</strong></div>\n<div class="innari2026SongDetailRow"><span>Album</span><strong>Album {n}</strong></div><div class="innari2026SongDetailRow"><span>Visualizzazioni totali</span><strong>9</strong></div>', 'text/html', 'cp1252')
server = ThreadingHTTPServer(('127.0.0.1', 0), Site); U = f'http://127.0.0.1:{server.server_port}'; threading.Thread(target=server.serve_forever, daemon=True).start()
def scenario(check, spin, root):
    from PySide6 import QtCore
    from openlp.core.common.registry import Registry
    from openlp.plugins.songs.lib import innarisite
    from openlp.plugins.songs.lib.db import AuthorType, Song
    innarisite.PAGE_URL = U + '/innari/termini.htm'
    plugin = Registry().get('plugin_manager').get_plugin_by_name('songs'); media = plugin.media_item; window = Registry().get('main_window')
    def until(f, ms=9000):
        t = QtCore.QDeadlineTimer(ms)
        while not t.hasExpired():
            if f(): return True
            spin(30)
        return False
    texts = lambda: [f.collection_combo_box.itemText(i) for i in range(f.collection_combo_box.count())]; songs = lambda: plugin.manager.get_all_objects(Song); numbers = lambda s: [(e.songbook.name, e.entry) for e in s.songbook_entries]
    plugin.import_innari_collection_item.trigger(); f = plugin.innari_form; check('OpenLP can be used beside it', f.isVisible() and not f.isModal())
    check('the public ones', until(lambda: len(texts()) == 1 and f.login_button.isVisible()), (texts(), f.status_label.text())); f.permission_check_box.setChecked(True); f.grab().save(f'{out}/ib_login.png')
    site['login'] = True; check('those of the login come by themselves', until(lambda: len(texts()) == 2) and not f.login_button.isVisible(), texts()); f.collection_combo_box.setCurrentIndex(1); spin(100); f.grab().save(f'{out}/ib_form.png')
    # Without the numbers first. The longest time without an answer of OpenLP is what the user would feel.
    gaps = []; last = [time.monotonic()]
    def tick(): now = time.monotonic(); gaps.append(now - last[0]); last[0] = now
    timer = QtCore.QTimer(); timer.timeout.connect(tick); f.numbers_check_box.setChecked(False); f.details_check_box.setChecked(False); last[0] = begin = time.monotonic(); timer.start(5); f.import_button.click()
    until(lambda: 40 < f.progress_bar.value() < COUNT); check('the way back while it runs', plugin.innari_import_button.isVisible() and 'Innari.it' in plugin.innari_import_button.text(), plugin.innari_import_button.text()); f.reject(); check('it goes on when it is closed', f.is_importing and not f.isVisible())
    check('all are there', until(lambda: not f.is_importing, 30000)); timer.stop(); took = time.monotonic() - begin; print(f'INFO {COUNT} songs in {took:.1f} s, longest wait {max(gaps) * 1000:.0f} ms'); check('OpenLP goes on', max(gaps) < .3, max(gaps)); check('fast', took < 20, took)
    check('count', len(songs()) == COUNT - 1, len(songs())); s = next(s for s in songs() if s.title == 'Canto 3'); check('no number', numbers(s) == [('Privata', '')], numbers(s)); check('shown', s.song_detail == 'Canto 3 (Privata)', s.song_detail)
    check('text', 'Pri[G]ma riga 3 perché' in s.lyrics and 'Tonalità: SOLm' in s.comments and 'iddoc=1003' in s.comments, (s.lyrics, s.comments)); check('no page was read', site['pages'] == 0)
    # Now with the numbers
    plugin.import_innari_collection_item.trigger(); until(lambda: f.status_label.text() == ''); f.numbers_check_box.setChecked(True); f.collection_combo_box.setCurrentIndex(1); f.import_button.click(); check('ends', until(lambda: not f.is_importing, 20000)); print('INFO', f.status_label.text())
    s = next(s for s in songs() if s.title == 'Canto 131'); check('they get their number', len(songs()) == COUNT - 1 and numbers(s) == [('Privata', '131')] and s.song_detail == 'Canto 131 (131 Privata)', (len(songs()), numbers(s), s.song_detail)); check('the empty one is named', 'Canto 5' in f.status_label.text())
    f.grab().save(f'{out}/ib_end.png')
    def find(text): media.search_text_edit.setText(text); media.on_search_text_button_clicked(); return [media.list_view.item(i).text() for i in range(media.list_view.count())]
    for text in ('131', 'privata 131', '131 privata'): check('find ' + text, 'Canto 131 (131 Privata)' in find(text) and len(find(text)) <= 1, find(text)[:4])
    find('canto 1'); spin(200); window.grab().save(f'{out}/ib_list.png')
    # The details, with a stop in the middle
    for s in songs()[:]: plugin.manager.delete_object(Song, s.id)
    site['slow'] = .03; f.details_check_box.setChecked(True); f.import_button.click(); check('the songs first', until(lambda: f.step == 'details') and len(songs()) == COUNT - 1); until(lambda: f.progress_bar.value() >= 12); f.grab().save(f'{out}/ib_details.png'); f.stop_button.click(); spin(300)
    s = next(s for s in songs() if s.title == 'Canto 3'); check('details', s.comments.startswith('Album: Album 3\nTonalità') and {(a.author.display_name, a.author_type) for a in s.authors_songs} == {('grupposito', ''), ('Ivo Provà', AuthorType.Translation)}, (s.comments, [(a.author.display_name, a.author_type) for a in s.authors_songs]))
    check('the rest is counted', 'senza' in f.status_label.text() or 'without' in f.status_label.text(), f.status_label.text())
    # Without the site
    site['down'] = True; f.import_button.click(); check('no answer', until(lambda: not f.is_importing) and len(songs()) == COUNT - 1); print('INFO', f.status_label.text()); site['down'] = False
    f.collection_combo_box.setCurrentIndex(1); site['login'] = False; f.import_button.click(); until(lambda: not f.is_importing); print('INFO', f.status_label.text()); f.finalise(); check('closed', f.site.page is None)
boot.run(sys.argv[1], scenario, {'core/language': 'it'}, timeout=100)
