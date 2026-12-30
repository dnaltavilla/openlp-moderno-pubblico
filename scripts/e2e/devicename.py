# flake8: noqa
"""devicename.py <repo> <folder for pictures>: the computer asks for the name of a new device which has logged in"""
import sys, threading, requests; ARGS = list(sys.argv); sys.path.insert(0, __file__.replace('\\','/').rsplit('/',1)[0]); import boot
out = ARGS[2]; U = 'http://127.0.0.1:4390'
def scenario(check, spin, root):
    from PySide6 import QtWidgets
    from openlp.core.api import pairing
    from openlp.core.api.devices import get_devices
    from openlp.core.common.registry import Registry
    from openlp.core.ui import notices
    r = Registry(); st = r.get('settings'); st.setValue('api/password', 'prova-e2e'); notices.is_in_the_way = lambda: False; main = r.get('main_window')
    def ask(method, path, agent='Mozilla/5.0 (Linux; Android 14; wv) Chrome/134 OpenLPDevice/Tel%20di%20Anna%20%C3%A8', token='', **k):
        res = []; t = threading.Thread(target=lambda: res.append(requests.request(method, U + '/api/v2/' + path, timeout=30, headers={'User-Agent': agent, 'Authorization': token}, **k))); t.start()
        while t.is_alive(): spin(10)
        spin(300); return res[0]
    forms = lambda: [w for w in QtWidgets.QApplication.topLevelWidgets() if isinstance(w, notices.DeviceNameForm) and w.isVisible()]; names = lambda: sorted(d['name'] for d in get_devices())
    login = {'username': 'openlp', 'password': 'prova-e2e', 'remember': True}
    ask('POST', 'core/login', json={**login, 'password': 'x'}); check('not for who can not log in', not forms())
    a = ask('POST', 'core/login', json=login).json()['token']; f = forms(); check('it asks', len(f) == 1 and f[0].name_edit.text() == 'Tel di Anna è' and not f[0].isModal(), [x.name_edit.text() for x in f]); f[0].grab().save(f'{out}/dn_form.png')
    b = ask('POST', 'core/pair', agent='Mozilla/5.0 (iPhone; CPU iPhone OS 17_0) Safari/604.1', json={'code': pairing.create_code()}).json()['token']; check('one at a time', len(forms()) == 1)
    f[0].name_edit.setText('Tablet del coro'); f[0].accept(); spin(200); f = forms(); check('then the next one', len(f) == 1 and f[0].name_edit.text() == 'iPhone - Safari'); f[0].reject(); spin(100); check('names', names() == ['Tablet del coro', 'iPhone - Safari'], names())
    ask('GET', 'presenter/', token=a); check('the name is used', 'Tablet del coro' in pairing.get_seen_devices(), pairing.get_seen_devices())
    check('the same device is not asked again', ask('POST', 'core/device', token=a).json()['token'] == a and not forms())
    c = ask('POST', 'core/login', agent='x', json=login).json()['token']; forms()[0].ask_check_box.setChecked(False); forms()[0].remove_button.click(); spin(100); check('sent away', len(names()) == 2 and ask('POST', 'core/device', token=c).status_code == 401)
    ask('POST', 'core/login', agent='y', json=login); check('not asked any more', not forms() and len(names()) == 3)
    form = r.get('settings_form'); tab = form.api_tab; tab.load(); check('in the settings', not tab.ask_name_check_box.isChecked()); tab.ask_name_check_box.setChecked(True); tab.save(); check('and on again', st.value('api/ask device name') is True)
boot.run(sys.argv[1], scenario, {'api/port': 4390, 'api/websocket port': 4391, 'core/language': 'it'}, web=True, timeout=60)
