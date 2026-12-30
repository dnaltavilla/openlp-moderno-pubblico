# flake8: noqa
"""innarisync.py <repo> <folder for pictures>: the live songs are shared with a group of Innari.it. The site is a small copy on this computer, with the messages of the real one"""
import sys, json, threading; ARGS = list(sys.argv); sys.path.insert(0, __file__.replace('\\','/').rsplit('/',1)[0]); import boot
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
out = ARGS[2]; sent = []; site = {'login': False, 'answer': {'ok': True}, 'tickets': 0, 'down': False}
IO = '''window.io = (url, options) => { const on = {}, s = {connected: false, active: true, on: (n, f) => { on[n] = f; },
  emit: (name, data, done) => fetch('/sent', {method: 'POST', body: JSON.stringify([name, data])}).then(r => r.json()).then(a => done && done(a)),
  connect: () => { s.active = true; options.auth(a => fetch('/sent', {method: 'POST', body: JSON.stringify(['auth', a])}).then(() => { s.connected = true; on.connect(); })); }};
  window.fake = {drop: () => { s.connected = false; on.disconnect('transport close'); s.connect(); }, tell: (n, d) => on[n](d)}; s.connect(); return s; };'''
class Site(BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'
    def log_message(self, *a): pass
    def answer(self, text, kind='application/json'):
        data = text.encode(); self.send_response(500 if site['down'] else 200); self.send_header('Content-Type', kind); self.send_header('Content-Length', str(len(data))); self.end_headers(); self.wfile.write(data)
    def do_GET(self):
        if 'termini' in self.path: return self.answer('<title>Termini</title><p>Pagina', 'text/html')
        if 'socket.io.js' in self.path: return self.answer(IO, 'text/javascript')
        if not site['login']: return self.answer('{"ok":false,"error":"login_required"}')
        if 'groups' in self.path: return self.answer('{"ok":true,"groups":[{"id":"11","title":"Gruppo Prova"},{"id":"12","title":"Coro"}]}')
        site['tickets'] += 1; self.answer(json.dumps({'ok': True, 'user': 'Prova', 'token': f't{site["tickets"]}', 'realtimeUrl': U, 'socketPath': '/realtime/socket.io'}))
    def do_POST(self):
        name, data = json.loads(self.rfile.read(int(self.headers['Content-Length']))); sent.append((name, data)); self.answer(json.dumps(site['answer'] if name == 'sync:master:start' else {'ok': True}))
server = ThreadingHTTPServer(('127.0.0.1', 0), Site); U = f'http://127.0.0.1:{server.server_port}'; threading.Thread(target=server.serve_forever, daemon=True).start()
def scenario(check, spin, root):
    from PySide6 import QtCore
    from openlp.core.common.registry import Registry
    from openlp.plugins.songs.lib import innarisync
    from openlp.plugins.songs.lib.songstore import save_song
    innarisync.PAGE_URL = U + '/innari/termini.htm'; innarisync.REFRESH_TIME = 1500
    r = Registry(); plugin = r.get('plugin_manager').get_plugin_by_name('songs'); media = plugin.media_item; live = r.get('live_controller'); st = r.get('settings')
    def until(f, ms=9000):
        t = QtCore.QDeadlineTimer(ms)
        while not t.hasExpired():
            if f(): return True
            spin(40)
        return False
    ids = [save_song(plugin.manager, {'title': t, 'authors': [], 'comments': c, 'verses': [{'type': 'v', 'number': '1', 'text': 'Riga di prova'}]}).id for t, c in (("Canto d'uno", 'Note: x\nhttps://innari.it/innari/?iddoc=101'), ('Canto due', 'https://innari.it/innari/?iddoc=102'), ('Canto mio', ''))]
    def go(i): media.go_live(i); spin(700)
    names = lambda: [n for n, d in sent]; last = lambda n: next((d for m, d in reversed(sent) if m == n), None)
    check('menu', plugin.innari_sync_item.isVisible()); go(ids[0]); check('nothing by itself', not sent and plugin.innari_sync is None)
    plugin.innari_sync_item.trigger(); f = plugin.innari_sync_form; s = plugin.innari_sync; spin(200); check('off', not f.on_check_box.isChecked() and not s.is_on); f.grab().save(f'{out}/is_off.png')
    f.on_check_box.click(); check('asks for the login', until(lambda: s.state['code'] == 'login') and f.login_button.isVisible(), s.state); f.grab().save(f'{out}/is_login.png'); check('the main window warns', plugin.innari_button.isVisible())
    site['login'] = True; check('goes on after the login', until(lambda: s.state['code'] == 'waiting', 12000), s.state); check('no group is guessed', 'sync:master:start' not in names() and f.group_combo_box.count() == 3); f.grab().save(f'{out}/is_group.png')
    f.group_combo_box.setCurrentIndex(1); f.group_combo_box.activated.emit(1); check('master', until(lambda: s.state['code'] == 'master'), s.state); check('with the song which is live', last('sync:master:start') == {'groupId': '11', 'state': {'docId': '101', 'title': "Canto d'uno", 'path': '/innari/'}}, last('sync:master:start')); f.grab().save(f'{out}/is_master.png')
    go(ids[1]); check('the next song', until(lambda: (last('sync:master:update') or {}).get('state', {}).get('docId') == '102'), last('sync:master:update')); go(ids[2]); n = len(sent); check('another song changes nothing', last('sync:master:update')['state']['docId'] == '102' and s.is_other_live and 'Canto due' in f.status_label.text(), f.status_label.text()); check('it is repeated', until(lambda: len(sent) > n, 4000)); f.grab().save(f'{out}/is_other.png')
    s.page.runJavaScript('fake.drop()', innarisync.WORLD); check('after a break it is the master again, with a new ticket', until(lambda: names().count('sync:master:start') == 2) and last('auth') == {'token': 't2'}, (names()[-6:], last('auth')))
    until(lambda: s.state['code'] == 'master'); s.page.runJavaScript("fake.tell('sync:master', {groupId: '11', master: 'altro', active: true})", innarisync.WORLD); check('somebody else', until(lambda: s.state['code'] == 'replaced') and 'altro' in f.status_label.text(), f.status_label.text()); k = names().count('sync:master:start'); go(ids[0]); spin(1800); check('it is not taken back by itself', names().count('sync:master:start') == k); f.again_button.click(); check('only when it is wanted', until(lambda: s.state['code'] == 'master') and last('sync:master:start')['state']['docId'] == '101')
    site['answer'] = {'ok': False, 'error': 'Solo i collaboratori'}; f.group_combo_box.setCurrentIndex(2); f.group_combo_box.activated.emit(2); check('refused', until(lambda: s.state['code'] == 'refused') and 'Solo i collaboratori' in f.status_label.text(), f.status_label.text()); check('the first group was left', last('sync:master:stop') == {'groupId': '11'}); site['answer'] = {'ok': True}; f.again_button.click(); until(lambda: s.state['code'] == 'master')
    f.on_check_box.click(); check('stopped', until(lambda: last('sync:master:stop') == {'groupId': '12'}), last('sync:master:stop')); spin(900); check('nothing any more', not s.is_on and not plugin.innari_button.isVisible()); n = len(sent); go(ids[1]); spin(1800); check('   is sent', len(sent) == n)
    f.on_check_box.click(); check('on again', until(lambda: s.state['code'] == 'master')); n = names().count('sync:master:stop'); s.finalise(); check('OpenLP leaves the group when it ends', names().count('sync:master:stop') == n + 1); plugin.innari_sync = None
boot.run(sys.argv[1], scenario, {'core/display on monitor': True, 'core/language': 'it'}, timeout=80)
