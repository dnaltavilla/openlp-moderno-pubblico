# flake8: noqa
"""web.py <repo> <folder for pictures> [live]: the browser of OpenLP imports pictures and songs from a small site on this computer, or with "live" from the real one"""
import sys, json; sys.path.insert(0, __file__.replace('\\','/').rsplit('/',1)[0]); import boot
out = sys.argv[2]; live = 'live' in sys.argv
def scenario(check, spin, root):
    import threading, http.server
    from PySide6 import QtCore, QtGui, QtTest, QtWidgets
    from openlp.core.common.registry import Registry
    from openlp.core.ui.webbrowserform import open_web_browser
    from openlp.plugins.images.lib.db import Item
    from openlp.plugins.songs.forms.textimportform import TextImportForm
    im = QtGui.QImage(1600, 900, QtGui.QImage.Format.Format_RGB32); im.fill(QtCore.Qt.GlobalColor.blue); im.save(str(root/'big.png')); im.scaled(320, 180).save(str(root/'small.png'))
    page = '''<title>Prova</title>
<body style="margin:0"><a href="/imgres?imgurl=http%3A%2F%2F127.0.0.1%3A4395%2Fbig.png"><img id=i src=small.png alt="Mare blu" style="display:block"></a>
<pre>x</pre><div id=t><p>Strofa 1</p><p>Uno</p><p></p><p>due<br></p>
 <p>&nbsp;</p>
 <p>Coro:</p><p>Amen</p></div><script>window.fake=typeof bridge+typeof window.openlpReady+typeof QWebChannel</script>'''
    (root/'p.html').write_text(page, encoding='utf-8')
    class H(http.server.SimpleHTTPRequestHandler):
        protocol_version = 'HTTP/1.1'
        def __init__(s, *a): super().__init__(*a, directory=str(root))
        def log_message(s, *a): pass
    srv = http.server.ThreadingHTTPServer(('127.0.0.1', 4395), H); threading.Thread(target=srv.serve_forever, daemon=True).start()
    images = Registry().get('images')
    def js(code, world=0):
        r = []; f.web_view.page().runJavaScript(code, world, r.append)
        for _ in range(100):
            spin(30)
            if r: return r[0]
    def load(url, ms=800):
        loop = QtCore.QEventLoop(); f.web_view.loadFinished.connect(loop.quit); QtCore.QTimer.singleShot(20000, loop.quit); f.web_view.load(QtCore.QUrl(url)); loop.exec(); f.web_view.loadFinished.disconnect(loop.quit); spin(ms)
    def song(expect):
        seen = {}
        def drive():
            w = next((w for w in QtWidgets.QApplication.topLevelWidgets() if isinstance(w, TextImportForm) and w.isVisible()), None)
            if w: seen.update(title=w.title_edit.text(), text=w.verses_edit.toPlainText(), status=w.status_label.text()); w.verses_edit.clear(); w.reject()
        QtCore.QTimer.singleShot(1500, drive); f.song_button.click(); spin(2200); return seen
    def hover(sel):
        x, y = json.loads(js(f"(()=>{{const b=document.querySelector('{sel}').getBoundingClientRect();return JSON.stringify([b.left+b.width/2,b.top+b.height/2])}})()"))
        w = f.windowHandle(); o = f.web_view.mapTo(f, QtCore.QPoint(0, 0)); x += o.x(); y += o.y()
        QtTest.QTest.mouseMove(w, QtCore.QPoint(int(x), int(y))); spin(150)
        for k in range(1, 6): QtTest.QTest.mouseMove(w, QtCore.QPoint(int(x)+k, int(y)+k)); spin(80)
        b = js("(()=>{const e=[...document.documentElement.children].find(e=>e.tagName==='BUTTON');if(!e||e.style.display==='none')return null;const b=e.getBoundingClientRect();return JSON.stringify([b.left+b.width/2,b.top+b.height/2])})()")
        b = json.loads(b) if b else None
        return w, [b[0] + o.x(), b[1] + o.y()] if b else None
    f = open_web_browser('about:blank'); spin(500)
    if not live:
        load('http://127.0.0.1:4395/p.html')
        check('page cannot reach the bridge', js('window.fake') == 'undefinedundefinedundefined', js('window.fake'))
        n = lambda: images.manager.get_all_objects(Item)
        js("window.mv=[];addEventListener('mousemove',e=>mv.push([e.clientX,e.clientY]),true)")
        for k in range(3):
            w, b = hover('#i'); print('INFO moves', k, b, js('JSON.stringify(mv)'), js('typeof window.openlpReady', 1), js("[...document.documentElement.children].map(e=>e.tagName+e.style.display).join()"), w)
        check('import button shown', bool(b), b)
        js("[...document.documentElement.children].find(e=>e.tagName==='BUTTON').click()"); spin(500); check('simulated click ignored', len(n()) == 0)
        QtTest.QTest.mouseClick(w, QtCore.Qt.MouseButton.LeftButton, pos=QtCore.QPoint(int(b[0]), int(b[1]))); spin(1500)
        its = n(); check('full size image imported', len(its) == 1 and QtGui.QImage(str(its[0].file_path)).width() == 1600, [i.file_path for i in its]); check('named', 'Mare blu' in str(its[0].file_path))
        check('page not left', f.web_view.url().path() == '/p.html', f.web_view.url())
        check('no selection asks for it', song('') == {} and 'Select' in f.status_label.text(), f.status_label.text())
        js("getSelection().selectAllChildren(document.querySelector('#t'))"); s = song(''); check('selected text', s.get('text') == '[Verse 1]\nUno\ndue\n\n[Chorus 1]\nAmen', s)
        f.web_view.load(QtCore.QUrl('file:///C:/Windows/win.ini')); spin(500); check('files are not opened', f.web_view.url().scheme() == 'http')
    else:
        load('https://innari.it/innari/?iddoc=2866', 3500); s = song('')
        check('innari title', s.get('title') == 'Alle-Alle-Alle', s.get('title'))
        t = s.get('text', ''); check('innari verses without chords', t.count('[Verse') == 2 and 'SOL' not in t and 'Rocca Eterna' in t, t[:300]); print(t.replace('\n','/')[-170:]); check('no warnings', 'empty line' not in s.get('status', ''), s.get('status')); f.grab().save(f'{out}/innari.png')
        f.search_edit.setText('tramonto sul mare'); f.on_search(); spin(5000); f.grab().save(f'{out}/google.png'); print('INFO', f.web_view.url().host(), f.web_view.title(), js("document.querySelectorAll('img').length"))
        r = js("(()=>{const b=[...document.querySelectorAll('button')].find(b=>/Rifiuta tutto|Reject all/.test(b.innerText));if(b)b.click();return !!b})()"); print('INFO rejected', r); spin(3000)
        js("document.querySelectorAll('[data-img-wrapper] img').forEach((e,i)=>e.id='o'+i)")
        for k in range(3):
            w, b = hover(f'#o{k}')
            if b: QtTest.QTest.mouseClick(w, QtCore.Qt.MouseButton.LeftButton, pos=QtCore.QPoint(int(b[0]), int(b[1])))
            spin(4000); print('INFO', k, bool(b), f.status_label.text())
        its = images.manager.get_all_objects(Item); w = [QtGui.QImage(str(i.file_path)).width() for i in its]; check('google images imported', len(its) >= 1, its); print('INFO widths', w); f.grab().save(f'{out}/google2.png')
boot.run(sys.argv[1], scenario, timeout=90)
