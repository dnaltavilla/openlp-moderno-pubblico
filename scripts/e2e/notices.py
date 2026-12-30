# flake8: noqa
"""notices.py <repo> <folder for pictures>: when something from a remote does not work the remote tells why, and the computer opens a window with a button for it"""
import sys, json, threading, requests; ARGS = list(sys.argv); sys.path.insert(0, __file__.replace('\\','/').rsplit('/',1)[0]); import boot
out = sys.argv[2]
def scenario(check, spin, root):
    from PySide6 import QtCore, QtWebEngineCore, QtWebEngineWidgets, QtWidgets
    from openlp.core.common.registry import Registry
    from openlp.core.lib import presenter, translation
    from openlp.core.lib.plugin import PluginStatus
    from openlp.plugins.songs.lib.songstore import save_song
    r = Registry(); live = r.get('live_controller'); main = r.get('main_window'); st = r.get('settings'); U = 'http://127.0.0.1:4390'; pm = r.get('plugin_manager'); songs = pm.get_plugin_by_name('songs')
    def ask(method, path, **k):
        res = []; t = threading.Thread(target=lambda: res.append(requests.request(method, U + '/api/v2/' + path, timeout=60, **k))); t.start()
        while t.is_alive(): spin(10)
        return res[0]
    from openlp.core.ui import notices
    way = notices.is_in_the_way; away = []; notices.is_in_the_way = lambda: bool(away)
    boxes = lambda: [w for w in QtWidgets.QApplication.topLevelWidgets() if isinstance(w, QtWidgets.QMessageBox) and w.isVisible()]
    def press(box, n=0): b = [x for x in box.buttons() if box.buttonRole(x) == QtWidgets.QMessageBox.ButtonRole.AcceptRole][n]; b.click()
    st.setValue('api/password', type(st).__default_settings__['api/password']); check('default password', ask('GET', 'songs/').status_code == 403); spin(200); b = boxes(); check('the computer tells it', len(b) == 1 and 'password' in b[0].text().lower(), [x.text() for x in b]); ask('GET', 'songs/'); spin(200); check('once', len(boxes()) == 1)
    opened = []; real = main.settings_form.exec; main.settings_form.exec = lambda name=None: opened.append(name); press(b[0]); spin(200); check('to the right page', opened == [main.settings_form.api_tab.tab_title_visible], opened); ask('GET', 'songs/'); spin(200); check('not again', not boxes())
    st.setValue('api/password', 'prova-e2e'); token = ask('POST', 'core/login', json={'username': 'openlp', 'password': 'prova-e2e'}).json()['token']; H = {'Authorization': token}
    en = "Praise the Lord with all the people of the earth\nand let us sing to the King of the world"; ita = "Lode al Signore con tutta la terra\ne cantiamo insieme al Re del mondo"
    ids = [save_song(songs.manager, {'title': t, 'authors': [], 'verses': [{'type': 'v', 'number': '1', 'text': x}]}).id for t, x in (('English', en), ('Italiano', ita))]
    tm = r.get('translation_manager'); st.setValue('translation/languages', ['en', 'fr']); st.setValue('translation/service', 'local'); st.setValue('translation/source', 'it')
    page = QtWebEngineWidgets.QWebEngineView(); profile = QtWebEngineCore.QWebEngineProfile('nt', page); p = QtWebEngineCore.QWebEnginePage(profile, page); page.setPage(p); page.resize(420, 860); page.show()
    def js(code):
        res = []; p.runJavaScript(code, 0, res.append); n = 0
        while not res and n < 500: spin(10); n += 1
        return res[0] if res else None
    p.load(QtCore.QUrl(U + '/')); spin(1200); js(f"openlpLogin.set('{token}', true); 1"); p.load(QtCore.QUrl('about:blank')); spin(100); p.load(QtCore.QUrl(U + '/')); spin(1500)
    def go(i): check('live', ask('POST', 'plugins/songs/live', headers=H, json={'id': i}).status_code == 204); spin(900)
    toast = lambda: js("document.getElementById('toast').hidden ? '' : document.getElementById('toast').textContent"); why = lambda: js("document.getElementById('translation-why').hidden ? '' : document.getElementById('translation-why').textContent")
    def want(code, for_all): js(f"open('more'); document.getElementById('toast').hidden = true; document.getElementById('for-all').checked = {'true' if for_all else 'false'}; document.getElementById('language').value = '{code}'; setTranslation(true); 1"); spin(900)
    go(ids[0]); want('en', False); check('already in English', 'già in questa lingua' in toast(), toast()); check('nothing on the computer', not boxes())
    want('en', True); check('for all: on, and it is told', js('translation.on') and 'già in questa lingua' in why(), (js('translation.on'), why(), toast())); page.grab().save(f'{out}/nt_same.png'); check('nothing on the computer yet', not boxes())
    installed = translation.is_installed; translation.is_installed = lambda pair: False; size = translation.get_download_size; translation.get_download_size = lambda pairs: 80_000_000 if pairs else 0; local = translation.is_local_available; translation.is_local_available = lambda: True
    loaded = []; tm.download = lambda pairs, on_ready=None: loaded.append(pairs)
    go(ids[1]); b = boxes(); check('the next song needs the package: it is asked', len(b) == 1 and '80 MB' in b[0].text(), [x.text() for x in b]); b and b[0].grab().save(f'{out}/nt_box.png'); js("loadTranslation(); 1"); spin(500); check('the remote tells it', 'Pacchetto' in why(), why()); page.grab().save(f'{out}/nt_package.png')
    want('en', True); check('still one window', len(boxes()) == 1); press(boxes()[0]); spin(200); check('its button downloads', loaded == [['it-en']], loaded)
    go(ids[0]); go(ids[1]); check('not asked at every song', not boxes()); want('fr', False); check('asked when it is wanted', len(boxes()) == 1); [x.close() for x in boxes()]; spin(100)
    translation.is_installed, translation.get_download_size = lambda pair: True, lambda pairs: 0
    class Bad: name = 'local'; translate = lambda self, *a: (_ for _ in ()).throw(translation.TranslationError('niente rete'))
    tm.get_service = lambda name=None: Bad(); want('fr', False); spin(1200); b = boxes(); check('failed', len(b) == 1 and 'niente rete' in b[0].text(), [x.text() for x in b]); check('the remote too', 'non riuscita' in toast() + why(), (toast(), why())); opened.clear(); b and press(b[0]); spin(200); check('settings of the translation', opened == [main.settings_form.translation_tab.tab_title_visible], opened)
    ask('POST', 'controller/translation', headers=H, json={'visible': False}); spin(200)
    alerts = pm.get_plugin_by_name('alerts'); alerts.toggle_status(PluginStatus.Inactive); alerts.app_startup() if False else None; check('alert', ask('POST', 'plugins/alerts', headers=H, json={'text': 'Ciao'}).status_code == 400); spin(200); b = boxes(); check('plugin off', len(b) == 1 and alerts.name_strings['singular'] in b[0].text(), [x.text() for x in b])
    [x.close() for x in b]; spin(100); away.append(1); ask('POST', 'plugins/alerts', headers=H, json={'text': 'Ciao'}); spin(1500); check('it does not cover what is shown', not boxes()); away.clear(); spin(1300); b = boxes(); check('it comes when the user is back', len(b) == 1)
    chosen = []; main.plugin_form.exec = lambda: chosen.append(main.plugin_form.plugin_list_widget.currentItem().text()); b and b[0].grab().save(f'{out}/nt_plugin.png'); b and press(b[0]); spin(200); check('the plugin is chosen', chosen and alerts.name_strings['singular'] in chosen[0], chosen); alerts.toggle_status(PluginStatus.Active)
    office = presenter.get_office_plugin; presenter.get_office_plugin = lambda: None; a = ask('POST', 'presenter/', headers=H, files={'files': ('a.pptx', b'PK\x03\x04' + b'0' * 200)}); spin(200); b = boxes(); check('PowerPoint is missing', a.json()['error'] in ('no-office', 'plugin-off') and len(b) == 1, (a.json(), [x.text() for x in b])); [x.close() for x in boxes()]; presenter.get_office_plugin = office
    check('gone', ask('POST', 'plugins/songs/live', headers=H, json={'id': 99999}).status_code in (404, 409)); spin(300); print('INFO', [x.text() for x in boxes()]); [x.close() for x in boxes()]; page.close(); page.deleteLater()
boot.run(sys.argv[1], scenario, {'api/port': 4390, 'api/websocket port': 4391, 'core/display on monitor': True, 'core/language': 'it'}, web=True, timeout=75)
