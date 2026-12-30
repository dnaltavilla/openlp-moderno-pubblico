# flake8: noqa
"""pptoutput.py <repo> <file.pptx>: PowerPoint leaves the screen of the audience when the projector output is off, goes on at the same slide in a small window, and comes back. Use it with hidden.py."""
import os, sys; sys.path.insert(0, __file__.rsplit('\\',1)[0].rsplit('/',1)[0]); import boot
FILE = sys.argv[2]
def scenario(check, spin, root):
    import shutil, win32gui
    from openlp.core.common.registry import Registry
    from openlp.core.display.screens import ScreenList
    r = Registry(); live = r.get('live_controller'); pres = r.get('presentations'); st = r.get('settings')
    path = root / 'Prova.pptx'; shutil.copy(FILE, path)
    from openlp.core.lib.serviceitem import ServiceItem
    service = ServiceItem(pres.plugin); service.add_icon(); pres.display_type_combo_box.setCurrentIndex(0)
    ok = pres.generate_slide_data(service, item=None, remote=False, file_path=path); print('made', ok, service.processor)
    live.add_service_item(service); spin(6000)
    def show():
        found = []
        win32gui.EnumWindows(lambda h, _: found.append(h) or True, None)
        return [win32gui.GetWindowRect(h) for h in found if win32gui.GetClassName(h) in ('screenClass', 'PPTFrameClass') and win32gui.IsWindowVisible(h) and not win32gui.IsIconic(h)]
    def names():
        found = []; win32gui.EnumWindows(lambda h, _: found.append(h) or True, None)
        return [(win32gui.GetClassName(h), win32gui.GetWindowText(h), win32gui.GetWindowRect(h)) for h in found if win32gui.GetClassName(h) in ('screenClass', 'PPTFrameClass')  and win32gui.IsWindowVisible(h)]
    size = lambda: max([(b[2] - b[0]) for b in show()] or [0]); full = ScreenList().current.raw_screen; width = full.size().width() * full.devicePixelRatio(); print('screen', width, show())
    check('on the whole screen', size() >= width * 0.95, show())
    live.on_slide_selected_index([1]); spin(1500); row = live.selected_row; check('second slide', row == 1, row)
    live.set_projector_output(False); spin(5000); print('off', names()); check('small window', 0 < size() < width * 0.7, show()); check('same slide', live.selected_row == row and live._current_hide_mode is None, live.selected_row); check('no warning', 'NDI' in live.output_label.text(), live.output_label.text())
    live.on_slide_selected_index([2]); spin(1500); check('it goes on', live.selected_row == row + 1, live.selected_row)
    live.set_projector_output(True); spin(5000); print('on', names()); live.set_interrupted(True); spin(1500); print('interrupted', names()); live.set_interrupted(False); spin(4000); print('again', names()); check('whole screen again', size() >= width * 0.95, show()); check('at the same slide', live.selected_row == row + 1, live.selected_row)
boot.run(sys.argv[1], scenario, {'core/display on monitor': True, 'presentations/status': 1, 'core/projector output': True}, timeout=85, qpa='windows')
