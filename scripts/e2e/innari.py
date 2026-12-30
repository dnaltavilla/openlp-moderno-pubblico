# flake8: noqa
"""innari.py <repo> <folder for pictures> [live]: songs of Innari.it from a copy of its answers with invented songs, or with "live" a few real requests. The collections are in innaribook.py"""
import os; import sys, json; sys.path.insert(0, __file__.replace('\\','/').rsplit('/',1)[0]); import boot
out = sys.argv[2]; live = 'live' in sys.argv; COUNT = 40
def scenario(check, spin, root):
    import time
    from PySide6 import QtCore, QtTest, QtWebEngineCore, QtWebEngineWidgets, QtWidgets
    from openlp.core.common.registry import Registry
    from openlp.plugins.songs.lib import innari
    from openlp.plugins.songs.lib.db import Song
    plugin = Registry().get('plugin_manager').get_plugin_by_name('songs')
    check('menu in Italian', plugin.import_innari_item.isVisible() and plugin.import_innari_collection_item.isVisible())
    from openlp.core.ui.webbrowserform import WebBrowserForm
    if not live:
        entries = [{'iddoc': 100 + n, 'titolo': f'Canto {n}' if n % 7 else 'Canto uguale', 'autore': 'Anna Prova; Ugo Prova', 'innario': 'Raccolta prova', 'numero': str(n), 'chiave': 'SOL', 'tempo': '4/4', 'bpm': '80', 'primoVerso': f'Prima riga {n}\nseconda'} for n in range(1, COUNT + 1)]
        asked = []
        def fetch(url, parameters):
            asked.append(parameters)
            if parameters.get('mode') == 'innari': return json.dumps({'innari': [{'id': '7', 'nome': 'Raccolta prova', 'numeroBrani': COUNT}, {'id': '8', 'nome': 'Altra', 'numeroBrani': 2}]}).encode()
            if 'iddoc' not in parameters: return json.dumps({'results': [e for e in entries if parameters.get('q', '').lower() in e['titolo'].lower()]}).encode()
            n = int(parameters['iddoc']) - 100
            if n == 5: raise innari.InnariError('not-found')
            e = entries[n - 1]
            return f'''<title>{e['titolo']} | Raccolta prova | Testo e accordi</title><textarea id="sorgente" style="display: none;">\r\n{{v1}}\r\nPri{{SOL}}ma riga {n}\r\ndue{{DO}} è\r\n{{c}}\r\nRi{{RE}}tornello {n}\r\n{{v2}}\r\nTer{{MIm}}za {n}</textarea><div class="innari2026SongDetailRow"><span>Autore</span><strong class="x"><a>Anna Prova; Ugo Prova</a></strong></div><div class="innari2026SongDetailRow"><span>Traduzione</span><strong>Ivo Prova</strong></div><div class="innari2026SongDetailRow"><span>Note</span><strong>Nota &quot;prova&quot;</strong></div><div class="innari2026SongDetailRow"><span>Visualizzazioni totali</span><strong>9</strong></div>'''.encode('cp1252')
        innari._fetch = fetch
    # The remote
    page = QtWebEngineWidgets.QWebEngineView(); page.resize(420, 860); page.show()
    def js(code):
        r = []; page.page().runJavaScript(code, 0, r.append)
        for _ in range(100):
            spin(30)
            if r: return r[0]
    page.load(QtCore.QUrl('http://127.0.0.1:' + os.environ.get('OPENLP_E2E_PORT', '4416') + '/song-editor')); spin(1500)
    js("document.getElementById('username').value='openlp';document.getElementById('password').value='prova-e2e';document.getElementById('login').requestSubmit()"); spin(1500)
    js("document.getElementById('new').click()"); spin(800); check('offered in the remote', js("!document.getElementById('innari').hidden && document.getElementById('innari').open"))
    words = 'Alle-Alle-Alle' if live else 'canto 3'
    js(f"document.getElementById('innari_text').value='{words}';document.getElementById('innari_find').click()"); spin(4000 if live else 700)
    n = js("document.querySelectorAll('#innari_songs button').length"); check('found', n >= 1, (n, js("document.getElementById('message').textContent"))); page.grab().save(f'{out}/innari_remote1.png')
    js("document.querySelector('#innari_songs button').click()"); spin(5000 if live else 900)
    v = js("JSON.stringify([document.getElementById('title').value, document.getElementById('authors').value, document.querySelectorAll('.verse').length, document.querySelector('.verse textarea').value])"); print('INFO', v[:200]); check('read', json.loads(v)[2] >= 2 and '[' in json.loads(v)[3], v); page.grab().save(f'{out}/innari_remote2.png')
    js("window.confirm=()=>true;document.getElementById('title').value='Dal remote';document.getElementById('save').click()"); spin(1200)
    s = plugin.manager.get_object_filtered(Song, Song.title == 'Dal remote'); check('saved with its book', s is not None and s.songbook_entries and 'iddoc=' in s.comments, js("document.getElementById('message').textContent")); print('INFO', s and [(e.songbook.name, e.entry) for e in s.songbook_entries], s and s.comments)
    js("document.getElementById('back').click()"); spin(600); js("document.getElementById('new').click()"); spin(600)
    link = 'https://innari.it/innari/?iddoc=2866' if live else 'https://innari.it/innari/?iddoc=104'
    js(f"document.getElementById('innari_text').value='{link}';document.getElementById('innari_find').click()"); spin(5000 if live else 900); check('by link', js("document.querySelectorAll('.verse').length") >= 2, js("document.getElementById('message').textContent"))
    js("document.getElementById('innari').open=true;document.getElementById('innari_text').value='https://innari.it/innari/';document.getElementById('innari_find').click()"); spin(900); print('INFO', js("document.getElementById('message').textContent"))
boot.run(sys.argv[1], scenario, {'core/language': 'it', 'api/password': 'prova-e2e'}, web=True, timeout=75)
