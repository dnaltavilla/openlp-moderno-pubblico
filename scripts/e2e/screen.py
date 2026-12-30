# flake8: noqa
"""screen.py <repo>: another process shares a moving picture with sound, which is accepted on the computer and goes live"""
import sys, subprocess, os; HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); import boot
def scenario(check, spin, root):
    from PySide6 import QtCore, QtGui
    from openlp.core.common.registry import Registry
    from openlp.core.lib import screenshare
    from openlp.core.ui import HideMode
    r = Registry(); mw = r.get('main_window'); live = r.get('live_controller')
    def wait(f, ms=15000):
        t = QtCore.QDeadlineTimer(ms)
        while not f() and not t.hasExpired(): spin(100)
        return f()
    r.get('settings').setValue('core/screen share port', 4397); mw.tools_screen_share_item.trigger(); form = r.get('screen_share_form'); form.receive_button.click(); check('receiving', form.server is not None, form.status_label.text())
    address = (screenshare.get_addresses() or ['127.0.0.1'])[0]; print('address is private', screenshare.is_local_address(address))
    p = subprocess.Popen([sys.executable, '-X', 'utf8', '-u', HERE + '/sharer.py', f'https://{address}:4397/', form.server.code, '20', 'sound'], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, encoding='utf-8')
    check('request arrives', wait(lambda: form.request_list.count() == 1), form.status_label.text()); form.accept_button.click(); check('connected', wait(lambda: form.is_connected), form.status_label.text()); spin(1500)
    def colour():
        i = form.window.grab().toImage(); q = [i.pixelColor(i.width() * x // 10, i.height() // 2) for x in (2, 5, 8)]; return any(c.red() > 120 and c.green() < 80 for c in q)
    check('picture', colour()); check('not shown yet', not form.window.is_shown and form.window.testAttribute(QtCore.Qt.WidgetAttribute.WA_DontShowOnScreen)); check('preview', form.preview_video.videoSink().videoFrame().isValid()); frames = []; form.preview_video.videoSink().videoFrameChanged.connect(frames.append); spin(2000); print('pictures in the preview', len(frames) / 2, 'a second'); check('the preview is smooth', len(frames) > 30, len(frames))
    muted = []; form.window.web_view.page().runJavaScript('video.muted', muted.append); spin(300); check('silent', muted == [True], muted)
    check('the sound arrives in stereo, and is not heard yet', wait(lambda: 'only heard when live' in form.sound_label.text(), 5000) and form.sound_row.isVisible(), form.sound_label.text()); stereo = []; form.window.web_view.page().runJavaScript('peer.localDescription.sdp.includes("stereo=1")', stereo.append); spin(300); check('stereo', stereo == [True], stereo)
    form.show_button.click(); spin(1500); form.receiver.web_view.page().runJavaScript('video.muted', muted.append); spin(300); check('shown with sound', form.window.is_shown and muted[-1] is False and colour(), muted)
    form.volume_slider.setValue(30); spin(200); volume = []; form.window.web_view.page().runJavaScript('JSON.stringify([video.volume, video.muted])', volume.append); form.mute_button.click(); form.window.web_view.page().runJavaScript('JSON.stringify([video.volume, video.muted])', volume.append); spin(300); check('volume and mute', volume == ['[0.3,false]', '[0.3,true]'], volume); form.mute_button.click()
    check('it is in the live panel', live.service_item is not None and live.service_item.title == 'Screen: Anna', live.service_item and live.service_item.title)
    def panel():
        import base64; from PySide6 import QtCore as c; d = live.grab_maindisplay(); i = QtGui.QImage.fromData(base64.b64decode(d.split(',')[-1])); q = [i.pixelColor(i.width() * x // 10, i.height() // 2) for x in (2, 5, 8)]; return any(e.red() > 120 and e.green() < 80 for e in q)
    check('the live panel has the picture', panel())
    form.grab().save(os.path.join(os.environ['TEMP'], 'screenshare.png'))
    live.set_hide_mode(HideMode.Blank); check('hidden with the output', not form.window.is_shown); live.set_hide_mode(None); check('and back', form.window.is_shown)
    form.show_button.click(); check('off live, still connected', not form.window.is_shown and form.is_connected and live.get_hide_mode() == HideMode.Blank); form.show_button.click(); check('live again', form.window.is_shown and live.get_hide_mode() is None)
    check('the end is told', wait(lambda: 'stopped' in form.status_label.text()), form.status_label.text()); print(p.communicate()[0]); check('nothing left', form.sharer is None and not form.show_button.isEnabled())
    # Somebody who has logged in: nobody has to accept it
    t = form.create_ticket(); p = subprocess.Popen([sys.executable, '-X', 'utf8', '-u', HERE + '/sharer.py', f'https://{address}:4397/#ticket={t["ticket"]}', '', '9'], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, encoding='utf-8')
    check('a ticket goes live by itself', wait(lambda: form.live_item is not None) and form.window.is_shown, form.status_label.text()); spin(1500); check('with its picture', colour()); form.done(0); check('closing the window does not stop it', form.window.is_shown)
    check('a ticket works only once', form.server.handle('request', {'ticket': t['ticket']}, '127.0.0.1', '127.0.0.1')[0] == 403)
    check('it ends', wait(lambda: form.sharer is None)); p.communicate(); form.stop(); check('server closed', form.server is None)
boot.run(sys.argv[1], scenario, settings={'core/display on monitor': True}, timeout=75)
