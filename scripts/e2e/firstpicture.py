# flake8: noqa
"""firstpicture.py <repo>: the first song after the start is never seen without the picture of its theme. The pictures of the two previews are looked at all the time."""
import os, sys; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import boot
def scenario(check, spin, root):
    from PySide6 import QtCore, QtGui
    from openlp.core.common.registry import Registry
    from openlp.core.lib.theme import Theme
    from openlp.core.lib.serviceitem import ServiceItem
    r = Registry(); mw = r.get('main_window'); mw.resize(1400, 850); mw.show(); tm = r.get('theme_manager'); live, preview = r.get('live_controller'), r.get('preview_controller')
    def make(name, color):
        # Much detail, so that it really takes time to read it
        image = QtGui.QImage(os.urandom(5000 * 3000 * 3), 5000, 3000, 15000, QtGui.QImage.Format.Format_RGB888); p = QtGui.QPainter(image); p.fillRect(image.rect(), QtGui.QColor(color)); p.end()
        path = root / f'{name}.png'; image.save(str(path), quality=100); theme = Theme(); theme.theme_name = name; theme.background_type = 'image'; theme.background_source = theme.background_filename = path; theme.font_main_size = 40; tm.save_theme(theme); return tm.get_theme_data(name)
    make('Rosso', '#ff3c00b4'); make('Verde', '#ff00783c'); tm.load_themes(); r.get('settings').setValue('themes/theme level', 3); spin(800)
    # The small pictures of the new themes are made in a loop of its own, and nothing could be looked at in the meantime
    while tm.old_previews or tm.is_making_previews or tm.preview_timer.isActive(): spin(50)
    def item(title, theme):
        i = ServiceItem(None); i.name = 'songs'; i.title = title; i.theme = theme; i.add_from_text('Santo santo\nsanto', 'v1'); i.add_from_text('Altra strofa', 'v2'); return i
    def corner(controller):
        picture = controller.preview_display.grab().toImage(); return picture.pixelColor(picture.width() * 7 // 8, picture.height() * 7 // 8).name()  # The words are at the top left
    for name, title, theme in (('first', 'Uno', 'Rosso'), ('another theme', 'Due', 'Verde'), ('back again', 'Tre', 'Rosso')):
        for controller in (preview, live):
            before = corner(controller); seen = []; controller.add_service_item(item(title, theme)); clock = QtCore.QElapsedTimer(); clock.start()
            while clock.elapsed() < 2200: seen.append((clock.elapsed(), corner(controller))); spin(5)
            # The picture is a little darker on the page than in the file
            color = seen[-1][1]; check(f'{name}: the picture is there', len(set(QtGui.QColor(color).getRgb()[:3])) == 3 and color != before, (before, color))
            bad = [(ms, c) for ms, c in seen if c not in (before, color)]; ready = next((ms for ms, c in seen if c == color), None)
            print('  ', name, 'live' if controller is live else 'preview', 'before', before, 'ready after', ready, 'ms,', len(seen), 'pictures')
            check(f'{name}: nothing else is ever seen', not bad, bad[:6]); check(f'{name}: it comes', ready is not None and ready < 1800, ready)
    live.on_slide_selected_index([1]); spin(600); check('the next slide still works', live.selected_row == 1)
boot.run(sys.argv[1], scenario, {'core/display on monitor': False, 'core/logo background color': '#ffffff'}, web=True, timeout=110)
