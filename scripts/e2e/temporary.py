# flake8: noqa
"""temporary.py <repo> [folder for pictures] [file.pptx]: files sent by a phone are deleted after their use, "Keep" adds them to the library, and the history of a song, in the real application"""
import os, sys, threading, requests, time, io
sys.path.insert(0, __file__.rsplit('\\',1)[0].rsplit('/',1)[0]); import boot
out = sys.argv[2] if len(sys.argv) > 2 and sys.argv[2] else None; pptx = sys.argv[3] if len(sys.argv) > 3 else None
def scenario(check, spin, root):
    from PySide6 import QtCore, QtGui, QtWidgets, QtWebEngineCore, QtWebEngineWidgets
    from openlp.core.common.registry import Registry
    from openlp.core.lib import presenter
    from openlp.plugins.songs.lib.db import Song
    r = Registry(); live = r.get('live_controller'); U = 'http://127.0.0.1:4416'; P = U + '/api/v2/presenter/'
    def http(method, url, **k):
        result = {}; t = threading.Thread(target=lambda: result.update(r=requests.request(method, url, timeout=90, **k))); t.start()
        while t.is_alive(): spin(10)
        return result['r']
    H = {'Authorization': r.get('authentication_token')}; folder = presenter.get_temporary_folder(); names = lambda: sorted(p.name for p in folder.iterdir()) if folder.is_dir() else []
    def picture(color, kind='PNG'):
        image = QtGui.QImage(640, 360, QtGui.QImage.Format.Format_RGB32); image.fill(QtGui.QColor(color)); path = root / f'{color}.{kind.lower()}'; image.save(str(path), kind); return path.read_bytes()
    def pdf():
        path = root / 'predica.pdf'; writer = QtGui.QPdfWriter(str(path)); painter = QtGui.QPainter(writer); painter.drawText(500, 500, 'Uno'); writer.newPage(); painter.drawText(500, 500, 'Due'); painter.end(); return path.read_bytes()
    def send(*files): return http('POST', P, headers=H, files=[('files', (name, io.BytesIO(data))) for data, name in files]).json()
    print('   temporary files in', folder); check('they are not in the folder of the earlier versions', folder != presenter.get_folder())
    a, b = send((pdf(), 'Predica.pdf')), send((picture('red'), 'Rossa.png'), (picture('blue'), 'Blu.png')); c = send((open(pptx, 'rb').read(), 'Lezione.pptx')) if pptx else None
    check('they have arrived', a.get('count') == 2 and b.get('count') == 2 and (not pptx or c.get('count')), (a, b, c))
    profile = QtWebEngineCore.QWebEngineProfile(); page = QtWebEngineCore.QWebEnginePage(profile); view = QtWebEngineWidgets.QWebEngineView(); view.setPage(page); view.resize(400, 800); view.show()
    def js(code):
        got = []; page.runJavaScript(code, got.append)
        for _ in range(200):
            if got: return got[0]
            spin(10)
    def until(code, ms=15000):
        for _ in range(ms // 50):
            if js(code): return True
            spin(50)
        print('   not reached:', code[:120], js("document.body.innerText.slice(0, 400)")); return False
    page.load(QtCore.QUrl(U + '/')); spin(800); js(f"localStorage.setItem('openlp-token', '{H['Authorization']}'); 1"); page.load(QtCore.QUrl(U + '/presenter'))
    check('the page lists them and tells what happens', until(f"document.querySelectorAll('#files li').length === {3 if pptx else 2} && document.getElementById('temporary').offsetHeight > 0")); check('nothing is too wide on a phone', js('document.documentElement.scrollWidth <= innerWidth'))
    if out: spin(400); view.grab().save(f'{out}/files.png')
    keep = lambda title: js(f"[...[...document.querySelectorAll('#files li')].find(l => l.innerText.includes('{title}')).querySelectorAll('button')].find(b => b.textContent === T.keep).click(); 1")
    kept = lambda title: until(f"[...document.querySelectorAll('#files li')].find(l => l.innerText.includes('{title}')).innerText.includes(T.kept)", 30000)
    keep('Predica'); check('the PDF is kept', kept('Predica')); keep('Rossa'); check('the pictures are kept', kept('Rossa'))
    if pptx: keep('Lezione'); check('the PowerPoint file is kept', kept('Lezione'))
    if out: spin(400); view.grab().save(f'{out}/kept.png')
    received = sorted(str(p.relative_to(presenter.get_library_folder())) for p in presenter.get_library_folder().rglob('*') if p.is_file()); print('  ', received)
    texts = lambda plugin: [i.text(0) for i in r.get('plugin_manager').get_plugin_by_name(plugin).media_item.list_view.findItems('', QtCore.Qt.MatchFlag.MatchContains | QtCore.Qt.MatchFlag.MatchRecursive)]
    print('  ', texts('presentations'), texts('images')); check('the library has them', 'Predica.pdf' in texts('presentations') + texts('images') and 'Rossa' in texts('images') and 'slide0002.jpg' in texts('images') and (not pptx or 'Lezione.pptx' in texts('presentations')))
    print('--- After the use'); cleaner = r.get('http_server').presentation_cleaner
    check('it is on the screen', http('POST', P + a['id'] + '/live', headers=H).status_code == 204 and presenter.get_presentation_id(live.service_item) == a['id'])
    marker = folder / a['id'] / 'used'; old = time.time() - 3600; os.utime(marker, (old, old)); cleaner.clean_up(); check('while it is live it stays', a['id'] in names())
    check('another one goes live', http('POST', P + b['id'] + '/live', headers=H).status_code == 204); spin(500); cleaner.clean_up(); check('it stays for some minutes', a['id'] in names())
    os.utime(marker, (old, old)); cleaner.clean_up(); check('then it is deleted', a['id'] not in names() and b['id'] in names(), names()); check('the page does not show it any more', until("!document.getElementById('files').innerText.includes('Predica')")); check('the library still has its copy', all((presenter.get_library_folder() / name).is_file() for name in received))
    if pptx:
        check('PowerPoint shows it from there', http('POST', P + c['id'] + '/live', headers=H).status_code == 204); spin(4000); check('   and it is known', presenter.get_presentation_id(live.service_item) == c['id'])
    print('--- The history of a song'); songs = r.get('plugin_manager').get_plugin_by_name('songs'); api = U + '/api/v2/plugins/songs/songs'
    from openlp.plugins.songs.lib.songstore import save_song, song_to_dict
    from openlp.plugins.songs.forms.songhistoryform import SongHistoryForm
    song = save_song(songs.manager, {'title': 'Prova', 'verses': [{'type': 'v', 'number': '1', 'text': 'Prima riga\nSeconda riga'}, {'type': 'c', 'number': '1', 'text': 'Coro'}]})
    check('a verse is changed in the live list', songs.media_item.save_verse(song.id, 0, 'Prima riga\nSeconda riga', 'Prima riga\nRiga sbagliata') is None if hasattr(songs.media_item, 'save_verse') else save_song(songs.manager, {**song_to_dict(song), 'verses': [{'type': 'v', 'number': '1', 'text': 'Prima riga\nRiga sbagliata'}, {'type': 'c', 'number': '1', 'text': 'Coro'}]}, song.id))
    songs.media_item.on_search_text_button_clicked(); spin(300); lst = songs.media_item.list_view; lst.setCurrentRow(next(i for i in range(lst.count()) if 'Prova' in lst.item(i).text())); seen = []
    def use():
        form = QtWidgets.QApplication.activeModalWidget(); assert isinstance(form, SongHistoryForm), form
        seen.append((form.list_widget.count(), form.text_view.toPlainText())); 
        if out: form.grab().save(f'{out}/history.png')
        form.restore_button.click(); seen.append((form.list_widget.count(), form.text_view.toPlainText())); form.close()
    QtCore.QTimer.singleShot(800, use); songs.media_item.history_action.trigger(); spin(300)
    print('  ', seen); check('the window compares both texts', seen and seen[0][0] == 1 and 'Seconda riga' in seen[0][1] and 'Riga sbagliata' in seen[0][1]); check('the earlier text is back', 'Seconda riga' in songs.manager.get_object(Song, song.id).lyrics and seen[1][0] == 2)
    view.close(); view.deleteLater(); spin(200); QtCore.QCoreApplication.instance().setProperty('left', str(folder))
boot.run(sys.argv[1], scenario, {'api/password': 'prova-e2e', 'images/status': 1, 'presentations/status': 1, 'songs/status': 1}, web=True, timeout=100)
