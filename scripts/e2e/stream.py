# flake8: noqa
"""stream.py <repo>: a video over the network, like the one of OBS, goes live, is interrupted and comes back"""
import sys, subprocess, os; HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); import boot
def scenario(check, spin, root):
    from PySide6 import QtCore, QtWidgets
    from openlp.core.common.registry import Registry
    from openlp.plugins.media.forms.obsstreamform import ObsStreamForm
    r = Registry(); mc = r.get('media_controller'); live = r.get('live_controller'); media = r.get('media'); mw = r.get('main_window')
    send = lambda s: subprocess.Popen([sys.executable, HERE + '/udpsend.py', '5044', str(s)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    def wait(f, ms=9000):
        t = QtCore.QDeadlineTimer(ms)
        while not f() and not t.hasExpired(): spin(100)
        return f()
    saved = []; form = ObsStreamForm(mw, saved.append); form.port_spin_box.setValue(5044); form.show(); form.test_button.click(); spin(4500); p = send(9)
    check('test finds video and audio', wait(lambda: 'Video and audio' in form.status_label.text()), form.status_label.text()); form.accept(); check('test closed', form.player is None); p.wait()
    item = media.build_service_item if False else None
    from openlp.core.lib.serviceitem import ServiceItem, ItemCapabilities
    path = saved[0]; si = ServiceItem(media.plugin); si.add_capability(ItemCapabilities.CanStream); si.add_capability(ItemCapabilities.RequiresMedia); si.title = 'OBS'; si.processor = 'qt6'; si.add_from_command(path, 'OBS', None)
    p = send(6); live.add_service_item(si); spin(300); pl = live.media_player; n = [0]
    pl.video_widget.videoSink().videoFrameChanged.connect(lambda f: n.__setitem__(0, n[0] + 1))
    check('frames arrive live', wait(lambda: n[0] > 20), n); check('audio too', pl.media_player.hasAudio())
    p.wait(); check('interruption is told', wait(lambda: 'interrupted' in mw.status_bar.currentMessage()), mw.status_bar.currentMessage())
    k = n[0]; p = send(12); check('stream comes back', wait(lambda: n[0] > k + 20, 14000), n); check('told', 'connected again' in mw.status_bar.currentMessage(), mw.status_bar.currentMessage())
    mc.media_reset(live); spin(500); k = n[0]; spin(1000); check('closed', n[0] == k and not pl.is_stream_wanted); p.kill()
boot.run(sys.argv[1], scenario, timeout=75)
