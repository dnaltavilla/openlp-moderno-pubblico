# flake8: noqa
"""logo.py <repo> <video> [folder for pictures]: the logos of the projector and of the livestream, over songs, videos and shared screens"""
import json, os, sys, tempfile; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import boot
VIDEO = os.path.abspath(sys.argv[2]); out = sys.argv[3] if len(sys.argv) > 3 else None
config = os.path.join(tempfile.mkdtemp(), 'screens.json').replace('\\', '/')
open(config, 'w').write(json.dumps({'screens': [{'name': n, 'x': x, 'y': 0, 'width': 1280, 'height': 720, 'logicalDpi': 96, 'logicalBaseDpi': 96, 'dpr': 1} for n, x in (('Computer', 0), ('Projector', 1280))]}))
repo = os.path.abspath(sys.argv[1]); os.chdir(os.path.dirname(config))
def scenario(check, spin, root):
    from pathlib import Path
    from PySide6 import QtCore, QtGui, QtTest, QtWidgets
    from openlp.core.common.registry import Registry
    from openlp.core.lib import ItemCapabilities, logo as logos
    from openlp.core.lib.serviceitem import ServiceItem
    from openlp.core.ui import HideMode
    r = Registry(); live = r.get('live_controller'); st = r.get('settings'); sm = r.get('stream_manager'); mw = r.get('main_window'); mw.show(); d = live.displays[0]
    def make(name, colour): i = QtGui.QImage(400, 200, QtGui.QImage.Format.Format_ARGB32); i.fill(QtGui.QColor(colour)); p = str(Path(root) / name); i.save(p); return p
    red, green = make('red.png', 'red'), make('green.png', '#00ff00')
    colour = lambda image, x, y: image.pixelColor(int(image.width() * x), int(image.height() * y)).name()
    song = ServiceItem(r.get('songs').plugin); song.title = 'T'; song.add_icon(); song.add_from_text('Testo', 'V1'); song.add_from_text('Altro', 'V2'); live.add_service_item(song); spin(900)
    check('no logo at first', d.logo.isHidden() and live.preview_display.logo.isHidden())
    # The settings
    form = r.get('settings_form'); tab = form.screens_tab; seen = {}
    def use():
        w = tab.logo_widgets['projector']; p = w.placer; from openlp.core.widgets import logo as module; module.FileDialog.getOpenFileName = lambda *a, **k: (Path(red), '')
        form.list_item_changed(0) if False else None
        for i in range(form.setting_list_widget.count()):
            if form.setting_list_widget.item(i).data(QtCore.Qt.ItemDataRole.UserRole) == tab.tab_title or tab.tab_title_visible == form.setting_list_widget.item(i).text(): form.setting_list_widget.setCurrentRow(i)
        spin(200); w.enabled_check_box.click(); spin(100); seen['on'] = w.get_logo(); seen['size'] = p.places[0][2] / p.places[0][3]
        rect = p.get_rect(p.places[0]); a = rect.center().toPoint(); M = QtCore.Qt.MouseButton.LeftButton; T = QtTest.QTest
        T.mousePress(p, M, pos=a); T.mouseMove(p, a + QtCore.QPoint(-150, 60)); T.mouseRelease(p, M, pos=a + QtCore.QPoint(-150, 60)); spin(50); seen['moved'] = w.get_logo()
        rect = p.get_rect(p.places[0]); a = rect.bottomRight().toPoint(); T.mousePress(p, M, pos=a); T.mouseMove(p, a + QtCore.QPoint(40, 5)); T.mouseRelease(p, M, pos=a + QtCore.QPoint(40, 5)); spin(50); seen['larger'] = w.get_logo(); seen['shape'] = p.places[0][2] / p.places[0][3]
        w.spin_boxes['left'].setValue(10); w.spin_boxes['top'].setValue(99); seen['typed'] = w.get_logo(); w.spin_boxes['top'].setValue(10); w.spin_boxes['width'].setValue(20)
        n = tab.logo_widgets['ndi']; module.FileDialog.getOpenFileName = lambda *a, **k: (Path(green), ''); n.enabled_check_box.click(); n.set_values([60, 20, 30, 0], 100); n.on_value_changed()
        if out: form.grab().save(f'{out}/logo_tab.png')
        form.accept()
    QtCore.QTimer.singleShot(700, use); form.exec(); spin(500)
    check('switched on with a picture', seen['on']['enabled'] and abs(seen['size'] - 2 * 9 / 16) < .02, seen); check('moved with the mouse', seen['moved']['left'] < seen['on']['left'] - 20 and seen['moved']['top'] > seen['on']['top'] + 15 and seen['moved']['width'] == seen['on']['width'], seen)
    check('larger, with the same shape', seen['larger']['width'] > seen['moved']['width'] + 5 and abs(seen['shape'] - 2 * 9 / 16) < .02 and abs(seen['larger']['left'] - seen['moved']['left']) < .1, seen); check('a number too large stays inside', 60 < seen['typed']['top'] < 95, seen['typed'])
    saved = logos.get_logo(st, 'projector'); check('saved, with its own copy', saved['left'] == 10 and saved['width'] == 20 and 'logos' in saved['path'] and Path(saved['path']).exists(), saved)
    d = live.displays[0]; check('on the projector at once', d.logo.isVisible() and d.logo.geometry() == QtCore.QRect(128, 72, 256, 128), d.logo.geometry())
    i = d.grab().toImage(); check('drawn there', (colour(i, .2, .18), colour(i, .6, .18)) == ('#ff0000', '#000000'), (colour(i, .2, .18), colour(i, .6, .18))); check('in the live panel', live.preview_display.logo.isVisible() and colour(live.preview_display.grab().toImage(), .2, .18) == '#ff0000'); check('not in the preview', r.get('preview_controller').preview_display.logo is None)
    if out: i.save(f'{out}/logo_song.png')
    st.setValue('core/ndi outputs', json.dumps([{'enabled': True, 'name': 'Prova Testo', 'kind': 'text', 'hide': True, 'style': {'fade': 0}}, {'enabled': True, 'name': 'Prova Slide', 'kind': 'lower third', 'hide': True}])); r.execute('config_stream_changed'); spin(2500)
    o = sm.outputs[0]; n = live.ndi_displays[0] if live.ndi_displays else None; text = lambda: colour(o.new_image or o.image, .75, .3); slides = lambda: colour(n.grab_picture(), .75, .3)
    check('in the livestream', n and (text(), slides()) == ('#00ff00', '#00ff00'), (text(), n and slides())); check('its own place', colour(o.new_image or o.image, .2, .18) != '#ff0000')
    def state(): i = d.grab().toImage(); return d.logo.isVisible() and d.isVisible(), text() == '#00ff00', slides() == '#00ff00', live.preview_display.logo.isVisible()
    for mode, wanted in ((HideMode.Blank, False), (HideMode.Theme, True), (HideMode.Screen, False), (None, True)): live.set_hide_mode(mode); spin(700); check(f'mode {mode}', state() == (wanted,) * 4, state())
    live.on_slide_selected_next(); spin(500); check('another slide', state() == (True,) * 4)
    # A video and a shared screen are windows of their own
    v = ServiceItem(); v.name = 'media'; v.title = 'Video'; v.add_icon(); v.processor = 'qt6'; v.add_capability(ItemCapabilities.RequiresMedia); v.add_capability(ItemCapabilities.CanAutoStartForLive); v.add_from_command(os.path.dirname(VIDEO), os.path.basename(VIDEO), ''); live.add_service_item(v); spin(1500)
    m = live.media_player; w = m.logo_window; one = lambda: (d.isVisible() and d.logo.isVisible()) + w.isVisible(); check('ready: one logo', w and one() == 1, (w and w.isVisible(), d.isVisible(), d.hide_mode))
    r.get('media_controller').media_play(live); spin(900); check('over a video', w.isVisible() and w.geometry() == QtCore.QRect(1280 + 128, 72, 256, 128) and live.media_widget.isVisible() and one() == 1, (w.geometry(), live.media_widget.isVisible(), d.isVisible(), d.hide_mode))
    live.set_hide_mode(HideMode.Blank); spin(500); check('black over a video', one() == 0, one()); live.set_hide_mode(None); spin(700); check('and back', w.isVisible() and one() == 1); live.add_service_item(song); spin(300); check('one after the video at once', not w.isVisible() and state() == (True,) * 4, state()); spin(2600); check('and later', not live.media_widget.isVisible() and one() == 1)
    from openlp.core.ui.screenshareform import OutputWindow
    s = OutputWindow(); s.set_shown(True); check('the song is still there', not s.logo_window.isVisible()); r.execute('live_display_hide', HideMode.Screen); spin(100); check('over a shared screen', s.logo_window.isVisible() and s.logo_window.geometry() == QtCore.QRect(1280 + 128, 72, 256, 128), s.logo_window.geometry()); s.set_shown(False); check('gone with it', not s.logo_window.isVisible()); s.close(); check('closed', s.logo_window is None)
    st.setValue('core/projector logo', ''); r.execute('logo_changed'); spin(200); check('off', not d.logo.isVisible() and text() == '#00ff00')
boot.run(repo, scenario, {}, timeout=85, qpa='offscreen:configfile=screens.json')
