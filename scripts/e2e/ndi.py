# flake8: noqa
"""ndi.py <repo> <folder for the picture>: a real NDI source is sent and received"""
import sys, subprocess, os; HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); import boot; TMP = sys.argv[2]
def scenario(check, spin, root):
    from PySide6 import QtCore
    from openlp.core.common.registry import Registry
    from openlp.core.lib import ndi
    from openlp.core.lib.serviceitem import ServiceItem, ItemCapabilities
    from openlp.plugins.media.forms.ndistreamform import NdiStreamForm
    from openlp.plugins.songs.lib.db import Song; from openlp.plugins.songs.lib import clean_song; from openlp.plugins.songs.lib.openlyricsxml import SongXML
    from openlp.core.ui import HideMode
    r = Registry(); live = r.get('live_controller'); media = r.get('media'); mw = r.get('main_window'); songs = r.get('songs'); mc = r.get('media_controller')
    def wait(f, ms=12000):
        t = QtCore.QDeadlineTimer(ms)
        while not f() and not t.hasExpired(): spin(100)
        return f()
    # output
    d = (live.ndi_displays or [None])[0]; check('output is there', d is not None and live.display is not d, live.displays); check('page ready', wait(lambda: d.is_initialised))
    x = SongXML(); x.add_verse_to_lyrics('v', '1', 'Quanto sei grande\nSignore della terra'); s = Song(title='Prova', lyrics=str(x.extract_xml(), 'utf-8'), search_title='', search_lyrics='', verse_order=''); s.init_on_load(True); clean_song(songs.plugin.manager, s); songs.plugin.manager.save_object(s)
    out = subprocess.Popen([sys.executable, '-u', os.path.join(os.path.dirname(os.path.abspath(__file__)), 'recvcheck.py'), 'Regia Prova', '9', TMP + '/ndi_out.png'], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    songs.go_live(s.id); check('receiver connected', wait(lambda: d.sender.get_connections() > 0), d.error); spin(3000); live.set_hide_mode(HideMode.Blank); spin(3000); live.set_hide_mode(None)
    while out.poll() is None: spin(100)
    seen = out.stdout.read(); print(seen); rows = [eval(l.split(' ', 1)[1]) for l in seen.split('\n') if '(' in l]; check('text in the lower third, hidden, shown again', rows[0][3][0] > 60 and any(x[2] == 0 for x in rows) and rows[-1][2] > 0, rows); check('no error', not d.error, d.error)
    # input
    p = subprocess.Popen([sys.executable, HERE + '/ndisend.py', 'Camera Prova', '8'], stderr=subprocess.DEVNULL); spin(1500); saved = []; form = NdiStreamForm(mw, saved.append)
    check('source found', wait(lambda: form.source_list.findItems('Camera Prova', QtCore.Qt.MatchFlag.MatchContains)), form.status_label.text()); form.source_list.setCurrentItem(form.source_list.findItems('Camera Prova', QtCore.Qt.MatchFlag.MatchContains)[0]); form.accept(); print(saved)
    si = ServiceItem(media.plugin); si.add_capability(ItemCapabilities.CanStream); si.add_capability(ItemCapabilities.RequiresMedia); si.title = 'NDI'; si.processor = 'qt6'; si.add_from_command(saved[0], 'NDI', None)
    live.add_service_item(si); pl = live.media_player; n = [0]; b = []; pl.video_widget.videoSink().videoFrameChanged.connect(lambda f: n.__setitem__(0, n[0] + 1)); push = pl.ndi_player.push
    print('PLAYER', pl.ndi_player.worker, pl.ndi_player.source_name, [t for t in r.get('application').worker_threads], mw.status_bar.currentMessage())
    pl.ndi_player.push = lambda data: (b.append(data), push(data)); check('pictures', wait(lambda: n[0] > 25), n); spin(1500)
    import array; pcm = array.array('h', b''.join(b))[::2][-24000:] or [0]; zc = sum(1 for i in range(1, len(pcm)) if pcm[i - 1] < 0 <= pcm[i]) / (len(pcm) / 48000)
    check('tone of 440 Hz', abs(zc - 440) < 8, zc); p.wait(); check('interruption told', wait(lambda: 'not available' in mw.status_bar.currentMessage()), mw.status_bar.currentMessage())
    k = n[0]; p = subprocess.Popen([sys.executable, HERE + '/ndisend.py', 'Camera Prova', '12'], stderr=subprocess.DEVNULL); check('comes back', wait(lambda: n[0] > k + 10), n); check('told', 'connected again' in mw.status_bar.currentMessage(), mw.status_bar.currentMessage())
    mc.media_reset(live); spin(800); k = n[0]; spin(800); check('closed', n[0] == k and pl.ndi_player is None and not [t for t in r.get('application').worker_threads if 'ndi' in t]); p.kill()
    name = d.sender.name; live.close_displays(); check('output closed', d.sender.instance is None)
boot.run(sys.argv[1], scenario, settings={'core/ndi enabled': True, 'core/ndi name': 'Regia Prova', 'core/display on monitor': True}, timeout=90)
