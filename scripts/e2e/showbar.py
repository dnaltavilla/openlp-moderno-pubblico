# flake8: noqa
"""showbar.py <repo> <file.pptx with animations> [folder for pictures]: the live panel of OpenLP shows every animation of PowerPoint, also when somebody clicks in PowerPoint itself, and the presentation can be stopped, resumed and started again"""
import sys; sys.path.insert(0, __file__.rsplit('\\',1)[0].rsplit('/',1)[0]); import boot
pptx = sys.argv[2]; shots = sys.argv[3] if len(sys.argv) > 3 else None
def scenario(check, spin, root):
    import base64, time; from pathlib import Path; from PySide6 import QtCore, QtGui
    from openlp.core.common.registry import Registry; from openlp.core.lib.serviceitem import ItemCapabilities; from openlp.core.lib.windowpicture import get_window_image
    from openlp.plugins.presentations.lib import powerpointcontroller as pc
    r = Registry(); live = r.get('live_controller'); media = r.get('plugin_manager').get_plugin_by_name('presentations').media_item; bar = live.show_bar
    check('no bar without a presentation', not bar.isVisibleTo(live.panel))
    from openlp.core.lib import presenter
    r.get('main_window').tools_screen_share_item.trigger(); form = r.get('screen_share_form'); form.show_kind('file'); spin(200); form.office_button.isVisible() and form.office_button.click(); spin(300); form.close()
    a = presenter.add_presentation([(Path(pptx), Path(pptx).name)], '', QtCore.QSize(1280, 720)); presenter.prepare(a['id']); live.add_service_item(presenter.build_service_item(a['id'])); spin(2000)
    import gc, pywintypes; from openlp.plugins.presentations.lib.messagelistener import Controller; handler = next(c for c in gc.get_objects() if isinstance(c, Controller) and c.is_live and c.doc); doc = handler.doc
    def until(f, ms=5000):
        t = QtCore.QDeadlineTimer(ms)
        while not t.hasExpired():
            try:
                if f(): return True
            except pywintypes.com_error as error:
                if error.hresult != -2147418111: raise  # PowerPoint is busy for a moment
            spin(40)
        return False
    check('the window of PowerPoint is known at once', bool(doc.presentation_hwnd), doc.presentation_hwnd)
    small = lambda i: [v for i in [i.scaled(48, 27, QtCore.Qt.AspectRatioMode.IgnoreAspectRatio, QtCore.Qt.TransformationMode.SmoothTransformation)] for y in range(27) for x in range(48) for v in i.pixelColor(x, y).getRgb()[:3]]
    far = lambda a, b: sum(abs(x - y) for x, y in zip(a, b)) / len(a)
    window = lambda: small(get_window_image(doc._get_slide_window()))
    def panel():
        i = QtGui.QImage(); i.loadFromData(base64.b64decode(live.screen_capture)) if isinstance(live.screen_capture, str) else None
        return small(i) if not i.isNull() else [0] * 3888
    seen = lambda: far(panel(), window()) < 2
    def pane(name): shots and live.panel.grab().save(f'{shots}/{name}.png')
    times = []
    for turn in range(9):
        view = doc.get_view(); slide, click, count = doc.get_slide_number(), view.GetClickIndex(), view.GetClickCount(); before = window(); inside = turn % 3 == 2
        (view.Next() if inside else live.on_slide_selected_next()); start = time.time(); until(lambda: (doc.get_slide_number(), doc.get_view().GetClickIndex()) != (slide, click), 3000); ok = until(lambda: far(window(), before) > .02 and seen(), 2500) or seen(); times.append(time.time() - start); spin(700)
        check(f'step {turn + 1}{" clicked in PowerPoint" if inside else ""}: the panel shows it (slide {doc.get_slide_number()}, animation {doc.get_view().GetClickIndex()} of {doc.get_view().GetClickCount()})', ok and seen(), (far(panel(), window()), far(window(), before)))
        steps = doc.get_steps(); text = bar.label.text(); check('   and the bar tells it', until(lambda: str(doc.get_slide_number()) in bar.label.text() and (not steps or f'animation {steps["done"]} of {steps["total"]}' in bar.label.text()), 2000), (text, steps)); turn in (1, 2, 5) and pane(f'step{turn + 1}')
    print('longest', round(max(times), 2))
    live.on_slide_selected_index([2]); until(lambda: doc.get_slide_number() == 3); live.on_slide_selected_next(); spin(800); at = doc.get_view().GetClickIndex()
    bar.stop_button.click(); check('stopped: PowerPoint shows nothing any more', until(lambda: not doc.is_active() and not pc.PowerpointDocument._get_show_windows()), pc.PowerpointDocument._get_show_windows()); spin(1500); check('it does not start again by itself', not doc.is_active()); check('the bar tells it', bar.resume_button.isVisibleTo(live.panel) and not bar.stop_button.isVisibleTo(live.panel) and '3' in bar.label.text(), bar.label.text()); pane('stopped')
    bar.resume_button.click(); check('resumed at the same animation', until(lambda: doc.is_active() and doc.get_slide_number() == 3 and doc.get_view().GetClickIndex() == at), (doc.is_active() and doc.get_slide_number(), at)); check('its picture too', until(seen)); check('and can be stopped again', bar.stop_button.isVisibleTo(live.panel))
    bar.stop_button.click(); until(lambda: not doc.is_active()); bar.restart_button.click(); check('from the start', until(lambda: doc.is_active() and doc.get_slide_number() == 1 and doc.get_view().GetClickIndex() == 0 and live.selected_row == 0), (doc.is_active() and doc.get_slide_number(), live.selected_row)); check('its picture too', until(seen))
    print('--- PowerPoint does not tell the name of the file'); doc.file_path = Path('something else.pptx'); doc.presentation_hwnd = None; check('its window is found nevertheless', bool(doc._get_slide_window()))
    r.get('plugin_manager').finalise_plugins()
boot.run(sys.argv[1], scenario, {'core/display on monitor': True}, timeout=75)
