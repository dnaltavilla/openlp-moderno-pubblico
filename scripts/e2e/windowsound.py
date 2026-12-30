# flake8: noqa
"""windowsound.py <repo> <python program which opens a window with a title and plays a very quiet sound: title seconds>: only Windows. The volume of the program of a captured window"""
import os, subprocess, sys; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import boot; PLAYER = os.path.abspath(sys.argv[2])
def scenario(check, spin, root):
    from openlp.core.lib import programsound; from openlp.core.ui.screenshareform import show_screen_share_form
    from openlp.core.common.registry import Registry; from PySide6 import QtMultimedia
    if not programsound.is_win(): programsound.is_win = lambda: True
    def state():
        # What the volume mixer of Windows shows: the level is measured before the volume, so it says nothing about the mute
        import ctypes; result = []
        for session in programsound._get_sessions(programsound.get_process_family(player.pid)):
            with programsound._query(session, programsound.IID_VOLUME) as c:
                v, m = ctypes.c_float(), ctypes.c_int(); programsound._call(c, 4, (ctypes.c_void_p,), ctypes.byref(v)); programsound._call(c, 6, (ctypes.c_void_p,), ctypes.byref(m)); result.append((round(v.value, 2), m.value))
        return result
    player = subprocess.Popen([sys.executable, PLAYER, 'OpenLP sound test', '40'], env={**os.environ, 'QT_QPA_PLATFORM': 'windows'})
    try:
        spin(4000); found = [w for w in QtMultimedia.QWindowCapture.capturableWindows() if w.description() == 'OpenLP sound test']; check('the window is found', len(found) == 1, found)
        form = show_screen_share_form() or Registry().get('screen_share_form'); levels = [];
        form.sources = [('x', found[0])]; form.window_combo_box.clear(); form.window_combo_box.addItem('x'); form.on_capture_clicked(); form.captured.level_changed.connect(levels.append); spin(2500); check('connected, with a volume', form.is_connected and not form.sound_row.isHidden() and levels and levels[-1] >= 0, levels[-3:]); check('not heard yet', state() == [(1, 1)], state())
        form.show_button.click(); spin(1500); check('live', form.live_item is not None); print(form.sound_label.text()); check('it is heard', levels[-1] > 0 and state() == [(1, 0)], (state(), levels[-3:]))
        form.volume_slider.setValue(40); spin(200); check('volume', state() == [(.4, 0)], state()); form.mute_button.click(); spin(200); check('mute', state() == [(.4, 1)], state()); form.mute_button.click(); spin(200); check('and back', state() == [(.4, 0)], state())
        form.show_button.click(); spin(500); check('off live, silent', form.live_item is None and state() == [(.4, 1)], state())
        form.disconnect_button.click(); spin(300); check('left as it was', state() == [(1, 0)], state())
    finally: player.kill()
boot.run(sys.argv[1], scenario, {'core/display on monitor': True}, web=True, timeout=60)
