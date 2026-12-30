# flake8: noqa
"""projector.py <repo> [folder for pictures]: with two screens the output to the projector is switched off and on, while the livestream, the remote and the previews go on"""
import json, os, sys, tempfile, time; sys.path.insert(0, __file__.rsplit('\\',1)[0].rsplit('/',1)[0]); import boot
out = sys.argv[2] if len(sys.argv) > 2 else None
config = os.path.join(tempfile.mkdtemp(), 'screens.json').replace('\\', '/')
open(config, 'w').write(json.dumps({'screens': [{'name': n, 'x': x, 'y': 0, 'width': 1280, 'height': 720, 'logicalDpi': 96, 'logicalBaseDpi': 96, 'dpr': 1} for n, x in (('Computer', 0), ('Projector', 1280))]}))
os.chdir(os.path.dirname(config))  # a colon in the path would end the option
def scenario(check, spin, root):
    import threading
    from PySide6 import QtCore, QtGui
    from openlp.core.common.registry import Registry
    from openlp.core.display.screens import ScreenList
    from openlp.core.lib.serviceitem import ServiceItem
    from openlp.core.ui import HideMode
    r = Registry(); live = r.get('live_controller'); songs = r.get('songs'); st = r.get('settings'); mw = r.get('main_window'); display = live.displays[0]
    check('two screens', len(ScreenList()) == 2 and not ScreenList().current.is_primary, [str(s) for s in ScreenList()])
    def call(method, path, headers=None, **kw):
        import requests; box = []
        t = threading.Thread(target=lambda: box.append(requests.request(method, f'http://127.0.0.1:{os.environ.get("OPENLP_E2E_PORT", 4416)}/api/v2/{path}', headers=headers, timeout=20, **kw))); t.start()
        while t.is_alive(): spin(20)
        a = box[0]; return a.status_code, a.json() if a.content and a.status_code == 200 else None
    H = {'Authorization': call('POST', 'core/login', json={'username': 'openlp', 'password': 'prova-e2e'})[1]['token']}
    on = lambda: display.isVisible() and not display.testAttribute(QtCore.Qt.WidgetAttribute.WA_DontShowOnScreen)
    seen = lambda: display._run_javascript("Reveal.getCurrentSlide().innerText", is_sync=True).strip()
    def show(text):
        item = ServiceItem(songs.plugin); item.title = text; item.add_icon(); item.add_from_text(text, 'V1'); item.add_from_text(text + ' due', 'V2'); live.add_service_item(item); spin(900)
    def is_black(image):
        return not any(image.pixelColor(x, y).lightness() > 120 for x in range(0, image.width(), 3) for y in range(0, image.height(), 3))
    show('Primo'); check('on the projector', on() and display.screen().name() == 'Projector' and live.output_bar.isHidden(), display.screen().name())
    t = time.perf_counter(); live.projector_action.trigger(); ms = round((time.perf_counter() - t) * 1000); print('ms', ms); spin(300)
    check('off', not on() and not live.output_bar.isHidden() and st.value('core/projector output') is False and not live.projector_action.isChecked())
    live.close_output_button.click(); live.update_output_bar(); live.on_slide_selected_next(); live.on_slide_selected_previous(); spin(200); check('the message is closed, and stays closed', live.output_bar.isHidden() and not on())
    live.set_projector_output(True); live.set_projector_output(False); spin(300); check('turned off again it tells it again', not live.output_bar.isHidden() and not on())
    if out: mw.resize(1500, 850); spin(300); live.panel.grab().save(f'{out}/projector_off.png')
    live.on_slide_selected_next(); spin(500); check('stays off with another slide', not on()); check('the page goes on', seen() == 'Primo due', seen())
    show('Secondo'); check('stays off with another song', not on() and seen() == 'Secondo', seen()); check('the live panel has a picture', not is_black(live._capture_maindisplay().toImage()))
    for mode in (HideMode.Blank, HideMode.Theme, HideMode.Screen, None): live.set_hide_mode(mode); spin(250); check(f'stays off when hidden {mode}', not on() and display.hide_mode == mode, display.hide_mode)
    check('state', call('GET', 'controller/state')[1]['projector_output'] is False)
    display.set_unseen(True, None); spin(500); check('drawn for the web page only', display.isVisible() and not on())
    check('needs a login', call('POST', 'controller/projector-output', json={'on': True})[0] == 401); check('from the remote', call('POST', 'controller/projector-output', H, json={'on': True})[0] == 204); spin(600)
    check('on again', on() and live.output_bar.isHidden() and seen() == 'Secondo' and display.geometry() == ScreenList().current.display_geometry and display.isFullScreen(), (on(), display.geometry()))
    check('wrong', call('POST', 'controller/projector-output', H, json={'on': 'x'})[0] == 400)
    live.set_projector_output(False); live.set_hide_mode(HideMode.Blank); spin(200); live.set_projector_output(True); spin(500); check('comes back black', on() and display.hide_mode == HideMode.Blank)
    live.set_projector_output(False); live.set_hide_mode(HideMode.Screen); spin(200); live.set_projector_output(True); spin(500); check('the desktop stays', not on()); live.set_hide_mode(None); spin(500); check('and then the song', on() and seen() == 'Secondo')
    live.set_projector_output(False); live.setup_displays(); display = live.displays[0]; spin(1800); check('new windows stay away', not display.isVisible()); live.set_projector_output(True); spin(800); check('and come back', display.isVisible())
    form = r.get('settings_form'); QtCore.QTimer.singleShot(900, lambda: (form.screens_tab.projector_output_check.setChecked(False), form.accept())); form.exec(); spin(500); check('from the settings', not display.isVisible() and not live.output_bar.isHidden())
boot.run(sys.argv[1], scenario, {'api/authentication enabled': True, 'api/password': 'prova-e2e'}, timeout=80, web=True, qpa='offscreen:configfile=screens.json')
