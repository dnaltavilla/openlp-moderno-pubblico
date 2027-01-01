# flake8: noqa
"""connection.py <repo> [folder for pictures]: the pages of a phone while OpenLP, in another process, is closed, opened again and killed. The settings have to show who is there"""
import sys, os, time, json, subprocess, tempfile; from pathlib import Path; sys.path.insert(0, __file__.replace('\\', '/').rsplit('/', 1)[0])
REPO = sys.argv[1]
if sys.argv[2:3] == ['serve']:
    import boot; SHARED = Path(sys.argv[3])
    def scenario(check, spin, root):
        from openlp.core.common.registry import Registry
        from openlp.core.api.tab import ApiTab
        main = Registry().get('main_window'); form = Registry().get('settings_form'); tab = next(t for t in form.findChildren(ApiTab)); tab.device_list.load(); tab.show(); Registry().get('settings').setValue('advanced/enable exit confirmation', False)
        (SHARED / 'ready').write_text('1'); last = None
        while not (SHARED / 'close').exists():
            spin(50); tab.device_list.show_online(); rows = [[tab.device_list.tree.topLevelItem(n).text(c) for c in (0, 2)] for n in range(tab.device_list.tree.topLevelItemCount())]; now = json.dumps([rows, tab.device_list.online_label.text()], ensure_ascii=False)
            if (SHARED / 'load').exists(): (SHARED / 'load').unlink(); tab.device_list.load()
            if now != last: last = now; (SHARED / 'new').write_text(now, encoding='utf-8'); os.replace(SHARED / 'new', SHARED / 'online')
        (SHARED / 'closing').write_text(str(time.time())); main.close(); (SHARED / 'closed').write_text(str(time.time()))
    boot.run(REPO, scenario, web=True, timeout=100, settings={'api/password': 'prova-e2e', 'core/language': 'it'}); sys.exit()
import requests; from PySide6 import QtCore, QtWidgets, QtWebEngineCore, QtWebEngineWidgets
OUT = sys.argv[2] if len(sys.argv) > 2 else None; U = 'http://127.0.0.1:' + os.environ.get('OPENLP_E2E_PORT', '4416'); os.environ['QT_QPA_PLATFORM'] = 'offscreen'; os.environ['QTWEBENGINE_CHROMIUM_FLAGS'] = '--disable-gpu'; shared = Path(tempfile.mkdtemp(prefix='openlp_conn_')); fails = []
def check(name, ok, info=''): print('PASS' if ok else 'FAIL', name, '' if ok else info, flush=True); ok or fails.append(name)
app = QtWidgets.QApplication([]); child = None
def spin(ms): loop = QtCore.QEventLoop(); QtCore.QTimer.singleShot(ms, loop.quit); loop.exec()
def until(test, ms=8000):
    begin = time.time()
    while time.time() - begin < ms / 1000:
        if test(): return True
        spin(20)
    return False
def start():
    global child
    for f in shared.iterdir(): f.unlink()
    child = subprocess.Popen([sys.executable, __file__, REPO, 'serve', str(shared)], stdout=open(shared.parent / (shared.name + '.log'), 'a'), stderr=subprocess.STDOUT); return until(lambda: (shared / 'ready').exists() or child.poll() is not None, 40000) and child.poll() is None
online = lambda: json.loads((shared / 'online').read_text(encoding='utf-8')) if (shared / 'online').exists() else [[], '']
class Phone:
    def __init__(self, path, agent):
        self.path = path; self.view = QtWebEngineWidgets.QWebEngineView(); p = self.profile = QtWebEngineCore.QWebEngineProfile(path + agent, self.view); p.setHttpAcceptLanguage('it'); p.setHttpUserAgent(agent); s = QtWebEngineCore.QWebEngineScript(); s.setWorldId(0); s.setInjectionPoint(QtWebEngineCore.QWebEngineScript.InjectionPoint.DocumentCreation)
        s.setSourceCode("Object.defineProperty(navigator, 'languages', {get: () => ['it']}); Object.defineProperty(navigator, 'language', {get: () => 'it'});"); p.scripts().insert(s); self.page = QtWebEngineCore.QWebEnginePage(p, self.view); self.view.setPage(self.page); self.view.resize(400, 780); self.view.show(); self.page.load(QtCore.QUrl(U + path))
    def js(self, code):
        res = []; self.page.runJavaScript(code, 0, res.append); until(lambda: res, 3000); return res[0] if res else None
    bar = lambda self: self.js("(b => b && !b.hidden ? b.textContent : '')(document.getElementById('connection-bar'))") or ''
try:
    check('OpenLP starts', start()); token = requests.post(U + '/api/v2/core/login', json={'username': 'openlp', 'password': 'prova-e2e', 'remember': True}, headers={'User-Agent': 'Mozilla/5.0 (Linux; Android 14; wv) Chrome/143 OpenLPDevice/Telefono%20di%20Anna'}).json()['token']; (shared / 'load').write_text('1')
    tell = f"localStorage.setItem('openlp-token', '{token}'); 1"; paths = ['/', '/presenter', '/song-editor', '/singers', '/stage']; phones = [Phone(p, f'Mozilla/5.0 (Linux; Android 14) Chrome/14{n} Mobile') for n, p in enumerate(paths)]; spin(1500)
    check('five are connected', until(lambda: online()[1].split('\n')[0].endswith(': 5')), online()); known = phones[0]; known.js(tell); known.js('location.reload(); 1')
    check('the phone which is remembered is shown in the list', until(lambda: any(name == 'Telefono di Anna' and '\u25cf' in state for name, state in online()[0])), online()); check('and it counts once', until(lambda: online()[1].split('\n')[0].endswith(': 5') and online()[1].count('Android') == 4), online()); print('  ', online())
    check('no warning while it works', not any(p.bar() for p in phones), [p.bar() for p in phones]); spin(11000); check('and not later either', not any(p.bar() for p in phones) and online()[1].split('\n')[0].endswith(': 5'), [p.bar() for p in phones] + online())
    extra = Phone('/singers', 'Mozilla/5.0 (iPad) Safari/605'); check('one more comes', until(lambda: online()[1].split('\n')[0].endswith(': 6') and 'iPad' in online()[1]), online()); begin = time.time(); extra.page.load(QtCore.QUrl('about:blank')); check('and goes', until(lambda: online()[1].split('\n')[0].endswith(': 5')), online()); print(f'   after {time.time() - begin:.1f} s')
    for turn in range(2):
        loud = phones[:4]; seen = {}; (shared / 'close').write_text('1'); until(lambda: (shared / 'closing').exists(), 3000); begin = float((shared / 'closing').read_text()) if (shared / 'closing').exists() else time.time()
        def look():
            for p in loud:
                if p.path not in seen and 'stato chiuso' in p.bar(): seen[p.path] = round(time.time() - begin, 2)
            return len(seen) == 4
        check('closed: every page tells it', until(look, 9000), [p.bar() for p in loud]); print('   seconds:', seen); check('within one second', len(seen) == 4 and max(seen.values()) < 1, seen); check('the screen for the audience stays clean', not phones[4].bar())
        if OUT and not turn: spin(200); [p.view.grab().save(f"{OUT}/closed_{p.path.strip('/') or 'remote'}.png") for p in loud]
        until(lambda: child.poll() is not None, 20000); spin(6000); check('it still says closed, not a lost Wi-Fi', all('stato chiuso' in p.bar() for p in loud), [p.bar() for p in loud])
        check('OpenLP starts again', start()); back = lambda: all(p.js('openlpConnection.isOn()') for p in phones); check('the pages come back alone', until(back, 12000)); check('the warning goes away', until(lambda: not any(p.bar() for p in loud), 6000), [p.bar() for p in loud])
    child.kill(); begin = time.time(); check('killed: it is told too', until(lambda: all('perso' in p.bar() for p in loud), 12000), [p.bar() for p in loud]); print(f'   after {time.time() - begin:.1f} s')
finally:
    if child and child.poll() is None: child.kill()
log = (shared.parent / (shared.name + '.log')).read_text(errors='replace'); check('no error in OpenLP', 'Traceback' not in log and 'FAIL' not in log, log[-1500:])
print('RESULT', 'FAILED ' + str(fails) if fails else 'ALL PASSED', flush=True); os._exit(bool(fails))
