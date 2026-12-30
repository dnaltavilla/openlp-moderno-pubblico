# flake8: noqa
"""steadypreview.py <repo> [folder for pictures]: the picture of the slide keeps its size and its place while the user goes through songs with few and with many verses"""
import os, sys; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import boot
OUT = (sys.argv + [None])[2]
def scenario(check, spin, root):
    from pathlib import Path
    from PySide6 import QtCore
    from openlp.core.common.registry import Registry
    from openlp.plugins.songs.lib.db import Song
    r = Registry(); songs = r.get('songs'); manager = songs.plugin.manager; preview, live = r.get('preview_controller'), r.get('live_controller'); window = r.get('main_window'); window.resize(1280, 700); window.show(); spin(500)
    def add(title, count):
        xml = "<?xml version='1.0' encoding='UTF-8'?><song version='1.0'><lyrics>" + ''.join(f'<verse type="v" label="{n}"><![CDATA[Riga {n}\nAltra riga]]></verse>' for n in range(1, count + 1)) + '</lyrics></song>'
        song = Song(); song.title = title; song.alternate_title = ''; song.lyrics = xml; song.verse_order = ''; song.search_title = title.lower() + '@'; song.search_lyrics = title; song.copyright = ''; song.comments = ''; song.ccli_number = ''; song.theme_name = ''; manager.save_object(song); return songs.build_service_item(songs.create_item_from_id(song.id))
    items = [add('Corto', 1), add('Medio', 4), add('Lungo', 26), add('Corto bis', 1)]
    for name, controller in (('preview', preview), ('live', live)):
        seen, bars = [], []
        class Watch(QtCore.QObject):
            def eventFilter(self, target, event):
                if event.type() in (QtCore.QEvent.Type.Resize, QtCore.QEvent.Type.Move): seen.append((controller.preview_display.width(), controller.preview_display.height(), controller.preview_display.mapTo(window, QtCore.QPoint(0, 0)).y()))
                return False
        controller.add_service_item(items[0]); spin(700); watch = Watch(); controller.preview_display.installEventFilter(watch); controller.preview_frame.installEventFilter(watch); before = controller.preview_display.size(), controller.preview_display.mapTo(window, QtCore.QPoint(0, 0))
        for index in (1, 2, 3, 2, 0, 1):
            controller.add_service_item(items[index]); spin(350); bars.append(controller.verse_bar.height() if controller.verse_bar.isVisible() else 0)
            if OUT and index == 2: window.grab().save(str(Path(OUT) / f'steady_{name}.png'))
        check(f'{name}: the bar really changes', len(set(bars)) > 1, bars); check(f'{name}: the picture never changes', not seen and before == (controller.preview_display.size(), controller.preview_display.mapTo(window, QtCore.QPoint(0, 0))), seen[:8])
        check(f'{name}: the list still has room', controller.preview_widget.height() > 60, controller.preview_widget.height()); controller.preview_display.removeEventFilter(watch); controller.preview_frame.removeEventFilter(watch)
boot.run(sys.argv[1], scenario, {'core/display on monitor': False}, web=True, timeout=60)
