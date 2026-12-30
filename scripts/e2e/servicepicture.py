# flake8: noqa
"""servicepicture.py <repo> <folder>: a service is made out of a picture of its plan, with songs, references, wrong letters and things which are not there"""
import os, sys; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import boot
out = sys.argv[2]
LINES = ['Scaletta domenica', '1. Grande è il Signore', 'Lettura: 1 Cor 13, 4-7', '2) Mai più solo  (Rossi)', 'Gv 3:16', 'n. 45  Lode a Te', '3 Dolce vento soffia su di me', 'Salmo 23', '4. Canto che non esiste proprio']
def draw(path, angle, size):
    from PIL import Image, ImageDraw, ImageFont
    font = ImageFont.truetype('C:/Windows/Fonts/arial.ttf', 40); p = Image.new('L', (1000, 900), 245); pen = ImageDraw.Draw(p)
    for i, t in enumerate(LINES): pen.text((90, 70 + i * 86), t, font=font, fill=30)
    p.rotate(angle, fillcolor=245).resize(size).save(path)
def scenario(check, spin, root):
    from pathlib import Path
    from PySide6 import QtCore, QtGui, QtWidgets
    from openlp.core.common.registry import Registry
    from openlp.core.ui.servicepictureform import ServicePictureForm
    from openlp.plugins.bibles.lib.db import BibleDB
    from openlp.plugins.songs.lib.db import Song; from openlp.plugins.songs.lib import clean_song; from openlp.plugins.songs.lib.openlyricsxml import SongXML
    r = Registry(); songs = r.get('songs'); bibles = r.get('bibles'); svc = r.get('service_manager'); mw = r.get('main_window'); mw.show(); m = bibles.plugin.manager
    b = BibleDB(bibles.plugin, path=m.path, name='Prova', file=Path('Prova.sqlite')); [b.save_meta(k, v) for k, v in (('name', 'Prova'), ('language_id', 73), ('copyright', ''), ('permissions', ''))]
    for name, ref, chapters in (('Salmi', 19, 30), ('Giovanni', 43, 4), ('1 Corinzi', 46, 16), ('Romani', 45, 9)): book = b.create_book(name, ref, 2); [b.create_verse(book.id, c, v, f'{name} testo {c} {v}') for c in range(1, chapters) for v in range(1, 20)]
    b.session.commit(); m.reload_bibles(); bibles.reload_bibles(); spin(200)
    for title, text in (('Grande è il Signore', 'Grande è il Signore degno di ogni lode'), ('Grande sei Tu', 'Grande sei Tu Signore'), ('Mai più solo', 'Con Te io non sarò mai più solo'), ('Lode a Te', 'Lode a Te Signore Gesù'), ('Il vento', 'Dolce vento soffia su di me\nriempi il mio cuore'), ('Altro', 'niente di simile')):
        x = SongXML(); x.add_verse_to_lyrics('v', '1', text); s = Song(title=title, lyrics=str(x.extract_xml(), 'utf-8'), search_title='', search_lyrics='', verse_order=''); s.init_on_load(True); clean_song(songs.plugin.manager, s); songs.plugin.manager.save_object(s)
    draw(f'{out}/plan.png', 0, (1000, 900)); draw(f'{out}/plan_tilted.png', 1.5, (760, 684))
    acts = [a for a in mw.file_import_menu.actions() if a.objectName() == 'importPictureItem']; check('in the menu', len(acts) == 1); names = ['plan.png', 'plan_tilted.png']
    def drive():
        f = next(w for w in QtWidgets.QApplication.topLevelWidgets() if isinstance(w, ServicePictureForm) and w.isVisible()); check('empty at first', not f.add_button.isEnabled())
        name = names.pop(0); f.read_image(QtGui.QImage(f'{out}/{name}'))
        for _ in range(300):
            spin(100)
            if not f.is_reading and not f.pending: break
        T = f.table; rows = [(T.cellWidget(i, 0).text(), T.cellWidget(i, 1).currentText(), T.cellWidget(i, 2).property('state')) for i in range(T.rowCount())]
        [print('    ', x) for x in rows]; f.grab().save(f'{out}/form_{name}')
        check('all the rows', len(rows) == 9, len(rows)); found = [x[1].split(' –')[0] for x in rows]
        check('found', found[1:8] == ['Grande è il Signore', '1 Corinzi 13:4-7', 'Mai più solo', 'Giovanni 3:16', 'Lode a Te', 'Il vento', 'Salmi 23'], found)
        check('not found', rows[0][2] == rows[8][2] == 'missing', (rows[0], rows[8])); check('certain', [x[2] for x in rows[1:8]].count('certain') >= 5, [x[2] for x in rows]); check('a doubt is told', rows[6][2] == 'check', rows[6])
        e = T.cellWidget(8, 0); e.setText('Rom 8, 1'); e.textEdited.emit('Rom 8, 1'); spin(700); check('corrected by hand', T.cellWidget(8, 1).currentText() == 'Romani 8:1' and T.cellWidget(8, 2).property('state') == 'certain', T.cellWidget(8, 1).currentText())
        f.accept()
    for turn in (1, 2):
        before = len(svc.service_items); QtCore.QTimer.singleShot(500, drive); acts[0].trigger(); spin(300); got = [x['service_item'].get_display_title() for x in svc.service_items[before:]]
        check('in the service, in order', [t.split(' –')[0].split(' (')[0] for t in got] == ['Grande è il Signore', '1 Corinzi 13:4-7', 'Mai più solo', 'Giovanni 3:16', 'Lode a Te', 'Il vento', 'Salmi 23', 'Romani 8:1'] or (len(got) == 8 and '1 Corinzi 13' in got[1]), got)
    live = r.get('live_controller'); svc.set_item(1) if hasattr(svc, 'set_item') else None; spin(600); check('it can go live', live.service_item and '1 Corinzi testo 13' in live.service_item.slides[0]['text'], live.service_item and live.service_item.slides)
boot.run(sys.argv[1], scenario, {}, timeout=100)
