# flake8: noqa
"""sharesound.py <repo>: only Windows. The sound of another device really comes out of the chosen output of this computer. It is almost silent."""
import os, subprocess, sys; HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); import boot; out = sys.argv[2] if len(sys.argv) > 2 and sys.argv[2] != 'one' else None
os.environ['SOUND_GAIN'] = '0.004'; os.environ['QTWEBENGINE_CHROMIUM_FLAGS'] = '--disable-gpu'
def scenario(check, spin, root):
    import ctypes
    from PySide6 import QtCore
    from openlp.core.common.registry import Registry
    from openlp.core.lib import programsound as ps
    def wait(f, ms=15000):
        t = QtCore.QDeadlineTimer(ms)
        while not f() and not t.hasExpired(): spin(100)
        return f()
    def sessions():
        # What the volume mixer of Windows shows for this program: the state and how loud it is
        result = []
        for s in ps._get_sessions(ps.get_process_family(os.getpid()) - ps.get_process_family(p.pid)):
            state = ctypes.c_int(); ps._call(s, 3, (ctypes.c_void_p,), ctypes.byref(state))
            with ps._query(s, ps.IID_METER) as m: peak = ctypes.c_float(); ps._call(m, 3, (ctypes.c_void_p,), ctypes.byref(peak))
            result.append((state.value, round(peak.value, 5)))
        return result
    def places():
        # The numbers of the outputs which play something of this program
        result, family = [], ps.get_process_family(os.getpid()) - ps.get_process_family(p.pid); e = ctypes.c_void_p()
        ctypes.oledll.ole32.CoCreateInstance(ps._guid(ps.DEVICE_ENUMERATOR), None, ps.CLSCTX_ALL, ps._guid(ps.IID_DEVICE_ENUMERATOR), ctypes.byref(e))
        with ps._get(e, 3, (ctypes.c_int, ctypes.c_ulong), 0, 1) as outputs:
            for number, output in enumerate(ps._get_items(outputs)):
                with ps._get(output, 3, (ctypes.c_void_p, ctypes.c_ulong, ctypes.c_void_p), ps._guid(ps.IID_SESSION_MANAGER), ps.CLSCTX_ALL, None) as m, ps._get(m, 5) as ss:
                    for x in ps._get_items(ss):
                        with ps._query(x, ps.IID_SESSION_CONTROL) as c, ps._query(x, ps.IID_METER) as meter:
                            pid = ctypes.c_ulong(); peak = ctypes.c_float(); ps._call(c, 14, (ctypes.c_void_p,), ctypes.byref(pid)); ps._call(meter, 3, (ctypes.c_void_p,), ctypes.byref(peak))
                            if pid.value in family and peak.value > .0005: result.append(number)
        return result
    r = Registry(); r.get('main_window').tools_screen_share_item.trigger(); form = r.get('screen_share_form'); form.show_kind('guest'); form.receive_button.click(); spin(1500)
    p = subprocess.Popen([sys.executable, '-X', 'utf8', '-u', HERE + '/sharer.py', f'https://127.0.0.1:{form.server.port}/', form.server.code, '40', 'sound'], stdout=open(os.path.join(root, 'sharer.txt'), 'w'), stderr=subprocess.STDOUT)
    check('asks', wait(lambda: form.request_list.count(), 25000), open(os.path.join(root, 'sharer.txt'), errors='replace').read()[-600:]); form.request_list.setCurrentRow(0); form.accept_button.click(); check('connected', wait(lambda: form.is_connected)); spin(3000)
    check('the window tells that it is not heard yet', 'Go Live' in form.sound_help_label.text() and form.output_box.isVisible(), form.sound_help_label.text()); out and form.grab().save(f'{out}/sound_ready.png')
    form.show_button.click(); spin(3000); found = sessions()
    box = form.output_box; check('the window tells where', box.get_name() in form.sound_help_label.text(), form.sound_help_label.text()); out and form.grab().save(f'{out}/sound_live.png')
    check('Windows plays it', any(state == 1 and peak > 0.0005 for state, peak in found), found)
    first = places(); other = next((i for i in range(1, box.combo_box.count()) if box.combo_box.itemData(i) != box.get_name()), None)
    if other is not None:
        box.combo_box.setCurrentIndex(other); box.combo_box.activated.emit(other); spin(2500); second = places(); check('another output', first and second and first != second, (first, second)); check('and its name', box.combo_box.itemText(other) in form.sound_help_label.text().replace('&amp;', '&'), form.sound_help_label.text())
        box.combo_box.setCurrentIndex(0); box.combo_box.activated.emit(0); spin(2500); check('back to the one of the system', places() == first, places())
    live = r.get('live_controller'); live.set_hide_mode(1); spin(2500); check('nothing is heard while it is hidden', not places() and 'hidden' in form.sound_help_label.text(), (places(), form.sound_help_label.text())); live.set_hide_mode(None); spin(2500); check('heard again', places() == first, places())
    form.mute_button.click(); spin(1500); check('muted', not places() and 'off here' in form.sound_help_label.text(), form.sound_help_label.text())
    p.kill()
# With 'one' as the last argument there is only one screen, as on a computer without a projector: the sound has to be heard too
boot.run(sys.argv[1], scenario, {'core/display on monitor': sys.argv[-1] != 'one', 'core/screen share port': 4397}, web=True, timeout=85)
