# flake8: noqa
"""liststeps.py <repo> [picture]: while a key runs along the songs the selected line is always visible, and the corner between the scroll bars has no box"""
import sys
PICTURE = sys.argv[2] if len(sys.argv) > 2 else None
sys.path.insert(0, __file__.rsplit('\\',1)[0].rsplit('/',1)[0]); import boot
def scenario(check, spin, root):
    from PySide6 import QtCore, QtGui, QtWidgets
    from openlp.core.common.registry import Registry
    from openlp.plugins.songs.lib.db import Song
    r = Registry(); item = r.get('songs_plugin').media_item; manager = item.plugin.manager
    from openlp.plugins.songs.lib.openlyricsxml import SongXML
    for n in range(80):
        xml = SongXML(); [xml.add_verse_to_lyrics('v', str(v), '\n'.join(f'Riga {n} {v} {k} con altre parole da cantare' for k in range(7))) for v in range(1, 5)]
        song = Song(); song.title = f'Brano {n:03} ' + 'con un titolo lungo ' * 5; song.lyrics = str(xml.extract_xml(), 'utf-8'); song.search_title = song.title.lower(); song.search_lyrics = 'riga'; song.verse_order = ''
        song.init_on_load(); manager.save_object(song)
    window = r.get('main_window'); window.show(); r.get('settings').setValue('advanced/single click preview', True)
    item.on_clear_text_button_click(); item.on_search_text_button_clicked(); spin(1500); view = item.list_view; check('songs in the list', view.count() >= 80, view.count())
    view.window().activateWindow(); view.setFocus(); view.setCurrentRow(0); spin(500)
    hidden = []; painted = [0]
    class Watch(QtCore.QObject):
        def eventFilter(self, target, event):
            if event.type() == QtCore.QEvent.Type.Paint:
                painted[0] += 1; rows = view.selectionModel().selectedRows()
                if rows and not view.viewport().rect().intersects(view.visualRect(rows[0])): hidden.append(rows[0].row())
            return False
    import time; during = []; inside = [False]; original = item.on_preview_click
    def preview_click(*args):
        start, count = time.time(), painted[0]; row = view.selectionModel().selectedRows()[0]; out = not view.viewport().rect().intersects(view.visualRect(row)); original(*args); during.append((round((time.time() - start) * 1000), painted[0] - count, out))
    item.on_preview_click = preview_click
    watch = Watch(); view.viewport().installEventFilter(watch)
    for key, count in ((QtCore.Qt.Key.Key_Down, 60), (QtCore.Qt.Key.Key_Up, 55)):
        for _ in range(count):
            QtWidgets.QApplication.sendEvent(view, QtGui.QKeyEvent(QtCore.QEvent.Type.KeyPress, key, QtCore.Qt.KeyboardModifier.NoModifier)); spin(15)
    print('painted', painted[0]); check('the selected line is visible in every picture', painted[0] > 50 and not hidden, (painted[0], hidden[:8]))
    print('previews', len(during), 'longest', max(during), 'made before the list had moved', sum(d[2] for d in during), 'painted meanwhile', sum(d[1] for d in during)); check('no preview before the list has moved', not any(d[2] for d in during), '')
    spin(1500); preview = r.get('preview_controller').service_item
    check('the last one is in the preview', preview and preview.title == view.currentItem().text().split(' (')[0].strip() or preview and view.currentItem().text().startswith(preview.title.strip()), preview and preview.title)
    view.resize(200, 200); spin(300); picture = view.grab().toImage(); bars = view.horizontalScrollBar().isVisible() and view.verticalScrollBar().isVisible()
    ratio = picture.devicePixelRatio(); area = view.viewport().geometry()
    colours = {picture.pixelColor(int(x * ratio), int(y * ratio)).name() for x in range(area.right() + 1, view.width() - 5) for y in range(area.bottom() + 1, view.height() - 5)}
    check('no box in the corner', bars and len(colours) == 1, (bars, colours))
    if PICTURE: view.grab().save(PICTURE)
boot.run(sys.argv[1], scenario)
