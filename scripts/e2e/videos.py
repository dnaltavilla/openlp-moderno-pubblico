# flake8: noqa
"""videos.py <repo> <video.pptx: text, a video which starts by itself, a video which starts with a click, text, text>: PowerPoint while videos play. Its slides are on the screen for half a minute."""
import os, sys, time; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import boot
SOURCE = os.path.abspath(sys.argv[2])
OUT = sys.argv[3] if len(sys.argv) > 3 else None
def scenario(check, spin, root):
    from pathlib import Path
    from PySide6 import QtCore
    from openlp.core.common.registry import Registry
    from openlp.core.common.enum import PluginStatus
    from openlp.core.lib import presenter; from openlp.core.ui import HideMode; globals()['HideMode'] = HideMode
    r = Registry(); live = r.get('live_controller'); form = __import__('openlp.core.ui.screenshareform', fromlist=['x']).get_screen_share_form(); form.switch_on_office()
    errors = []; r.get('main_window').error_message = lambda *a: errors.append(a)
    d = presenter.add_presentation([(Path(SOURCE), 'video.pptx')], '', QtCore.QSize(1280, 720)); check('read', d['count'] == 5, d)
    def timed(name, function, wanted, wait=1200):
        t = time.perf_counter(); function(); took = time.perf_counter() - t; spin(wait); doc = handler.doc; number = doc.get_slide_number() if doc else None
        check(f'{name}: slide {wanted}', number == wanted and live.selected_row == wanted - 1 and not errors, (number, live.selected_row, errors)); print(f'     {took * 1000:.0f} ms'); check('   at once', took < 1.5, took); return number
    handler = r.get('plugin_manager').get_plugin_by_name('presentations').media_item.message_listener.live_handler
    t = time.perf_counter(); live.add_service_item(presenter.build_service_item(d['id'])); print('start', round(time.perf_counter() - t, 1)); live.set_hide_mode(None); spin(1500)
    nxt = live.on_slide_selected_next; prev = live.on_slide_selected_previous; go = lambda i: lambda: live.on_slide_selected_index([i])
    timed('next to the video', nxt, 2, 2500); timed('list, while it plays', go(3), 4); timed('list, back to the video', go(1), 2, 1500); timed('list, to the video of the click', go(2), 3)
    bar = live.media_bar; check('no controls without a video', bar.isHidden() == (live.media_status is None), live.media_status); spin(700)
    check('controls', bar.isVisible() and live.media_status and not live.media_status['is_playing'], live.media_status)
    t = time.perf_counter(); bar.play_button.click(); spin(1500); check('play', live.media_status['is_playing'] and live.media_status['position'] > 500, live.media_status)
    bar.requested.emit('forward'); spin(700); check('10 seconds forward', live.media_status['position'] > 10000, live.media_status); bar.play_button.click(); spin(300); a = live.media_status; spin(900); check('pause', not a['is_playing'] and a['position'] > 9000 and live.media_status == a, (a, live.media_status))
    if OUT: r.get('main_window').grab().save(f'{OUT}/videos_live.png')
    bar.requested.emit('stop'); spin(300); check('stop', live.media_status['position'] == 0, live.media_status); bar.play_button.click(); spin(300)
    timed('next, while it plays', nxt, 4); check('controls are gone', bar.isHidden())
    timed('list, first', go(0), 1); timed('fast one', go(1), 2, 50); timed('fast two', go(3), 4, 50); timed('fast three', go(4), 5, 800)
    timed('previous', prev, 4); live.set_hide_mode(HideMode.Blank); spin(400); live.set_hide_mode(None); spin(800); check('black and back', handler.doc.get_slide_number() == 4 and not errors, errors)
    extra(r, live, handler, check, spin, timed, go, errors)
    from openlp.core.lib.serviceitem import ServiceItem
    x = ServiceItem(); x.name = 'custom'; x.title = 'T'; x.add_icon(); x.add_from_text('Dopo'); live.add_service_item(x); spin(1000)
    r.get('plugin_manager').finalise_plugins()
def extra(r, live, handler, check, spin, timed, go, errors):
    timed('to the video again', go(1), 2); live.set_hide_mode(HideMode.Blank); spin(300); a = live.media_status; live.set_hide_mode(None); spin(900); check('black does not start the video again', live.media_status and (not a or live.media_status['position'] >= a['position']), (a, live.media_status))
    # Somebody presses Esc in PowerPoint
    handler.doc.presentation.SlideShowWindow.View.Exit(); spin(1200); check('closed by hand', not handler.is_running and not errors, errors); timed('next starts it again', live.on_slide_selected_next, 3, 1500)
    # The same file, from another place
    from openlp.core.lib import presenter; d = presenter.get_presentations()[0]['id']; live.add_service_item(presenter.build_service_item(d)); spin(1500); check('the same file again', handler.doc and handler.doc.is_active() and handler.doc.get_slide_number() == 1 and not errors, errors)
    timed('it is followed', lambda: handler.doc.get_view().GotoSlide(4), 4, 1500)
    # PowerPoint is busy: what OpenLP asks is rejected
    import pywintypes; from openlp.plugins.presentations.lib import comfilter; check('filter', comfilter._filter is not None)
boot.run(sys.argv[1], scenario, {'core/display on monitor': True, 'api/password': 'prova-e2e'}, web=False, timeout=85)
