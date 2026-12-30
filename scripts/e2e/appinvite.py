# flake8: noqa
"""appinvite.py <repo> [folder for pictures]: who opens the remote with Android is invited to install the app, and the app finds OpenLP in the network"""
import sys, threading, requests, time, json, socket
sys.path.insert(0, __file__.rsplit('\\',1)[0].rsplit('/',1)[0]); import boot
out = sys.argv[2] if len(sys.argv) > 2 else None
ANDROID = 'Mozilla/5.0 (Linux; Android 14; SM-X200) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140.0.0.0 Safari/537.36'
def scenario(check, spin, root):
    from PySide6 import QtCore, QtGui, QtWebEngineCore, QtWebEngineWidgets
    from openlp.core.api import discovery
    from openlp.core.lib import screenshare
    U = 'http://127.0.0.1:4390'; links = []
    def find(target):
        found = []
        def run():
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1); s.settimeout(1.5)
            for port in discovery.PORTS * 2: s.sendto(discovery.QUESTION, (target, port)); time.sleep(.1)  # As the app: the first can be lost
            while True:
                try: data, sender = s.recvfrom(1024); found.append((sender[0], json.loads(data)))
                except ConnectionResetError: continue  # Windows tells so that a port is closed. Android does not.
                except OSError: break
        t = threading.Thread(target=run); t.start()
        while t.is_alive(): spin(20)
        return found
    for target in ['127.0.0.1', *screenshare.get_addresses()[:1], '255.255.255.255']:
        found = find(target); check(f'found with {"everybody" if target.startswith("255") else "one address"}', any(a['port'] == 4390 for _, a in found), found)
    print(found[0][1] if found else None)
    class Catcher(QtCore.QObject):
        @QtCore.Slot(QtCore.QUrl)
        def take(self, url): links.append(url.toString())
    class Page(QtWebEngineCore.QWebEnginePage):
        def acceptNavigationRequest(self, url, kind, isMain):
            if url.scheme() == 'intent': links.append(url.toString()); return False
            return super().acceptNavigationRequest(url, kind, isMain)
    view = QtWebEngineWidgets.QWebEngineView(); profile = QtWebEngineCore.QWebEngineProfile('invite', view); downloads = []
    profile.downloadRequested.connect(lambda d: (downloads.append(d.url().toString()), d.cancel())); page = Page(profile, view); page.settings().setUnknownUrlSchemePolicy(QtWebEngineCore.QWebEngineSettings.UnknownUrlSchemePolicy.AllowAllUnknownUrlSchemes); QtGui.QDesktopServices.setUrlHandler('intent', catcher := Catcher(), 'take'); view.setPage(page); view.resize(800, 1100); view.show()
    def js(code):
        res = []; page.runJavaScript(code, 0, lambda v: res.append(v)); n = 0
        while not res and n < 300: spin(10); n += 1
        return res[0] if res else None
    def until(code, ms=6000):
        for _ in range(ms // 50):
            if js(code): return True
            spin(50)
        return False
    def shot(name):
        if out: spin(400); view.grab().save(f'{out}/{name}.png')
    def load(path): page.load(QtCore.QUrl('about:blank')); spin(200); page.load(QtCore.QUrl(U + path)); until("document.readyState === 'complete' && location.host"); spin(700)
    bar = "document.getElementById('app-update')"; text = lambda: js(f"{bar} ? {bar}.innerText : ''")
    press = lambda number: js(f"{bar}.querySelectorAll('button')[{number}].click(); 1")
    load('/'); js('localStorage.clear(); 1'); check('nobody is invited on a computer', text() == '', text())
    profile.setHttpUserAgent(ANDROID)
    for path, name in (('/', 'remote'), ('/presenter', 'present')):
        load(path); check(f'{name}: invited to install the app', until(f'!!{bar}') and js(f"{bar}.querySelectorAll('button').length") == 3, text()); print(repr(text())); shot('invite_' + name)
        check('   nothing is too wide', js('document.documentElement.scrollWidth <= innerWidth'))
        links.clear(); press(1); spin(500); check('   open in the app', links and f'view={name}' in links[0] and '%23no-app' in links[0], links)
        js("location.hash = '#no-app'"); spin(500); check('   it says that the app is not installed', any(t in text() for t in ('not installed', 'non è installata')) and js('location.hash') == '', text())
        before = len(downloads); press(0); spin(1500); check('   the file is downloaded', len(downloads) == before + 1 and downloads[-1].endswith('.apk'), downloads); check('   and what to do next is written', any(t in text() for t in ('finished', 'Al termine')), text())
        if name == 'remote': shot('invite_steps')
    view.resize(380, 780); load('/'); shot('invite_phone'); check('phone: nothing is too wide', js('document.documentElement.scrollWidth <= innerWidth')); check('the service is still visible', js("document.querySelector('main').offsetHeight > 250"), js("document.querySelector('main').offsetHeight"))
    press(2); spin(200); check('not now', text() == ''); load('/'); check('   it is not asked again', text() == '', text())
    load('/#no-app'); check('   but it is told when the app does not open', any(t in text() for t in ('not installed', 'non è installata')), text())
    # The old code was read by the page which was opened with the QR code
    load('/presenter#pair=' + 'x' * 20 + '&web'); check('the code of the window without the app: invited too', any(t in text() for t in ('not installed', 'non è installata')), text())
    load('/singers'); check('the guests are not invited', text() == '', text())
    page.deleteLater(); view.deleteLater(); spin(200)
boot.run(sys.argv[1], scenario, {'api/password': 'prova-e2e', 'api/port': 4390, 'api/websocket port': 4391}, web=True, timeout=100)
