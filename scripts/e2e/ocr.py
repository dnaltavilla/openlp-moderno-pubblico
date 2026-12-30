# flake8: noqa
"""ocr.py <repo> <folder for pictures>: a song is read from a picture with two columns, and changed before it is saved"""
import sys; sys.path.insert(0, __file__.replace('\\','/').rsplit('/',1)[0]); import boot
out = sys.argv[2]
def draw(path):
    """A page with two columns, a refrain which is only named the second time, and a line which is hard to read"""
    from PIL import Image, ImageDraw, ImageFont
    normal, big = ImageFont.truetype('C:/Windows/Fonts/times.ttf', 34), ImageFont.truetype('C:/Windows/Fonts/timesbd.ttf', 46)
    picture = Image.new('L', (1400, 760), 255); pen = ImageDraw.Draw(picture); pen.text((420, 30), 'Grande è il Signore', font=big, fill=0)
    for x, lines in ((60, ('1) Grande è il Signore', 'degno di ogni lode', 'nella città del nostro Dio', '', 'Coro: Perché la Tua bontà', 'dura per sempre', 'e la Tua fedeltà')), (760, ('2) Canterò la Tua grazia', 'ogni giorno, o Signore', 'con tutto il mio cuore', '', 'Coro'))):
        for i, line in enumerate(lines): pen.text((x, 140 + i * 62), line, font=normal, fill=0)
    for x in range(755, 1120, 12): pen.line((x, 200, x + 10, 245), fill=255, width=4)  # scratched
    picture.save(path)
def scenario(check, spin, root):
    from PySide6 import QtCore, QtGui, QtWidgets
    from openlp.core.common.registry import Registry
    from openlp.plugins.songs.forms.textimportform import TextImportForm
    from openlp.plugins.songs.lib.db import Song
    songs = Registry().get('songs')
    acts = [a for m in Registry().get('main_window').findChildren(QtWidgets.QMenu) for a in m.actions() if a.objectName() == 'importSongTextItem']
    check('menu', len(acts) >= 1)
    def drive():
        f = next(w for w in QtWidgets.QApplication.topLevelWidgets() if isinstance(w, TextImportForm) and w.isVisible())
        draw(f'{out}/cols.png'); f.read_image(QtGui.QImage(f'{out}/cols.png'))
        for _ in range(150):
            spin(100)
            if not f.is_reading: break
        t = f.verses_edit.toPlainText(); check('verses from image', t.count('[') == 3 and 'Perché la Tua bontà' in t and '1)' not in t, t)
        check('title', f.title_edit.text() == 'Grande è il Signore', f.title_edit.text())
        check('doubtful line shown', 'hard to read' in f.status_label.text(), f.status_label.text()); f.grab().save(f'{out}/import.png'); f.accept()
    QtCore.QTimer.singleShot(400, drive); acts[0].trigger(); spin(300)
    check('saved', [s.verse_order for s in songs.plugin.manager.get_all_objects(Song)] == ['v1 c1 v2 c1'], [s.verse_order for s in songs.plugin.manager.get_all_objects(Song)])
    check('listed', songs.list_view.count() == 1)
boot.run(sys.argv[1], scenario)
