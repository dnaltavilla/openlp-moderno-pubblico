# flake8: noqa
"""notes.py <repo> [folder for pictures]: who presents can always read the notes, also on a phone or a tablet which is turned"""
import sys, threading, requests; sys.path.insert(0, __file__.rsplit('\\',1)[0].rsplit('/',1)[0]); import boot
out = sys.argv[2] if len(sys.argv) > 2 else None
SHORT = 'Salutare i presenti e presentare il tema.'; MEDIUM = 'Ricordare il contesto storico del capitolo. ' * 6; LONG = 'Leggere con calma il testo, poi spiegare il significato di ogni versetto con un esempio. ' * 25
def scenario(check, spin, root):
    from PySide6 import QtCore, QtGui, QtWebEngineCore, QtWebEngineWidgets
    U = 'http://127.0.0.1:4390'
    def ask(method, path, **k):
        res = []; t = threading.Thread(target=lambda: res.append(requests.request(method, U + '/api/v2/' + path, timeout=20, **k))); t.start()
        while t.is_alive(): spin(20)
        return res[0]
    token = ask('POST', 'core/login', json={'username': 'openlp', 'password': 'prova-e2e'}).json()['token']; H = {'Authorization': token}
    path = root / 'n.pdf'; w = QtGui.QPdfWriter(str(path)); w.setPageLayout(QtGui.QPageLayout(QtGui.QPageSize(QtCore.QSizeF(320, 180), QtGui.QPageSize.Unit.Millimeter), QtGui.QPageLayout.Orientation.Portrait, QtCore.QMarginsF())); p = QtGui.QPainter(w); p.setFont(QtGui.QFont('Arial', 90))
    for i, c in enumerate(('#c0392b', '#27ae60', '#2980b9')):
        if i: w.newPage()
        p.fillRect(0, 0, w.width(), w.height(), QtGui.QColor(c)); p.drawText(QtCore.QRect(0, 0, w.width(), w.height()), QtCore.Qt.AlignmentFlag.AlignCenter, f'Pagina {i + 1}')
    p.end(); a = ask('POST', 'presenter/', headers=H, files={'files': ('Lezione.pdf', open(path, 'rb'))}).json(); check('present', ask('POST', f'presenter/{a["id"]}/live', headers=H).status_code == 204)
    view = QtWebEngineWidgets.QWebEngineView(); profile = QtWebEngineCore.QWebEngineProfile(view); page = QtWebEngineCore.QWebEnginePage(profile, view); view.setPage(page); view.resize(1200, 740); view.show()
    def js(code):
        res = []; page.runJavaScript(code, 0, res.append); n = 0
        while not res and n < 300: spin(10); n += 1
        return res[0] if res else None
    def until(code, ms=8000):
        for _ in range(ms // 50):
            if js(code): return True
            spin(50)
        return False
    def open_page():
        page.load(QtCore.QUrl('about:blank')); spin(150); page.load(QtCore.QUrl(U + '/presenter')); until("document.readyState === 'complete' && Boolean(window.openlpLogin)")
    open_page(); js(f"openlpLogin.set('{token}', true); 1"); open_page()
    # A PDF has no notes, so they are written here as if they came from PowerPoint
    import json; put = f"state && (state.presentations[0].notes = {json.dumps([SHORT, MEDIUM, LONG])}, enter(), true)"; check('the presentation is there', until(put))
    box = lambda i: json.loads(js(f"(() => {{ const r = document.getElementById('{i}').getBoundingClientRect(); return JSON.stringify([r.left, r.top, r.width, r.height].map(Math.round)); }})()"))
    size = lambda: js("parseFloat(getComputedStyle(document.getElementById('note')).fontSize)"); fits = "(n => n.scrollHeight <= n.clientHeight + 1)(document.getElementById('note'))"
    for name, width, height, least in (('phone_landscape', 740, 300, .5), ('small_phone_landscape', 600, 270, .5), ('tablet_landscape', 1200, 700, .5), ('small_tablet_landscape', 960, 520, .5), ('phone_portrait', 380, 720, .3), ('tablet_portrait', 800, 1150, .36)):
        view.resize(width, height); spin(500); print('---', name)
        check('nothing outside of the page', js("document.documentElement.scrollWidth <= innerWidth && document.documentElement.scrollHeight <= innerHeight + 1"), js("JSON.stringify([document.documentElement.scrollWidth, document.documentElement.scrollHeight, innerWidth, innerHeight])"))
        note = box('note'); check('the notes have enough height', note[3] >= height * least, note); check('   and width', note[2] >= width * (.4 if width > height else .8), note)
        for i in ('slide', 'next', 'forward', 'previous', 'clock', 'place', 'larger', 'big'):
            b = box(i); check(f'{i} is seen', b[2] > 20 and b[3] > 14 and b[0] >= 0 and b[1] >= 0 and b[0] + b[2] <= width + 1 and b[1] + b[3] <= height + 1, b)
        sizes = []
        for row in range(3):
            js(f'go({row}); 1'); until(f'row === {row}'); spin(150); sizes.append(size()); view.grab().save(f'{out}/notes_{name}_{row}.png') if out else None
            # On the smallest phone the letters stay large, and the second one scrolls
            if row < (1 if name.startswith('small_phone') else 2): check(f'the whole note {row + 1} is read without scrolling', js(fits), sizes)
        check('they are large, and never small', sizes[0] >= 28 and min(sizes) >= 20, sizes); check('what is longer scrolls, and it is seen', js('document.body.classList.contains("more-notes")')); js("document.getElementById('note').scrollTop = 1e6; 1"); spin(150); check('   until the end', not js('document.body.classList.contains("more-notes")'))
        js("document.getElementById('big').click(); 1"); spin(250); big = box('note'); check('only the notes', big[2] >= width * .85 and big[3] >= height * .55 and box('slide')[2] == 0, big); out and view.grab().save(f'{out}/notes_{name}_big.png'); js("document.getElementById('big').click(); 1"); spin(150)
    print('--- the other buttons of a phone'); view.resize(740, 300); spin(300); check('not seen', box('back')[2] == 0); js("document.getElementById('more').click(); 1"); spin(200); check('seen', all(box(i)[2] > 20 for i in ('back', 'showOverview', 'interrupt'))); check('and inside', js("document.documentElement.scrollHeight <= innerHeight + 1")); out and view.grab().save(f'{out}/notes_more.png'); js("document.getElementById('more').click(); 1")
    before = size(); js("document.getElementById('larger').click(); 1"); check('a chosen size', size() > before, (before, size())); chosen = size(); open_page(); until(put); js('go(2); 1'); spin(500); check('   is kept', abs(size() - chosen) < .1, (chosen, size()))
    view.close(); view.deleteLater(); spin(100)
boot.run(sys.argv[1], scenario, {'api/password': 'prova-e2e', 'api/port': 4390, 'api/websocket port': 4391}, web=True, timeout=130)
