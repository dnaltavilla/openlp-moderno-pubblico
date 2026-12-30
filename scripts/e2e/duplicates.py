# flake8: noqa
"""duplicates.py <repo> [folder for pictures] [songs.sqlite]: find the songs which are there twice, merge, delete and keep them apart; the last argument is a copy of a real database, which is changed"""
import os, shutil, sys, tempfile, time; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import boot
out = sys.argv[2] if len(sys.argv) > 2 else None; REAL = sys.argv[3] if len(sys.argv) > 3 else None
if REAL:
    make = tempfile.mkdtemp
    def with_songs(*a, **k):
        p = make(*a, **k)
        if k.get('prefix') == 'openlp_e2e_': os.makedirs(p + '/Data/songs'); shutil.copy(REAL, p + '/Data/songs/songs.sqlite'); tempfile.mkdtemp = make
        return p
    tempfile.mkdtemp = with_songs
    import pathlib; _m = pathlib.Path.mkdir; pathlib.Path.mkdir = lambda self, *a, **k: _m(self, *a, **{**k, 'exist_ok': True})
def scenario(check, spin, root):
    from PySide6 import QtCore, QtWidgets
    from openlp.core.common.registry import Registry
    from openlp.plugins.songs.lib.db import Song; from openlp.plugins.songs.lib import clean_song; from openlp.plugins.songs.lib.openlyricsxml import SongXML
    from openlp.plugins.songs.lib.versions import get_versions, get_innari_source; from openlp.plugins.songs.forms.duplicatesform import DuplicatesForm, MergeAllForm
    r = Registry(); songs = r.get('songs'); mgr = songs.plugin.manager; r.get('main_window').show(); MB = QtWidgets.QMessageBox; asked = []; answer = [MB.StandardButton.Yes]
    MB.question = staticmethod(lambda *a, **k: (asked.append(a[2]), answer[0])[1])
    def add(title, text, number=None):
        x = SongXML(); x.add_verse_to_lyrics('v', '1', text); s = Song(title=title, lyrics=str(x.extract_xml(), 'utf-8'), search_title='', search_lyrics='', verse_order='', comments=f'https://innari.it/innari/?iddoc={number}' if number else ''); s.init_on_load(True); clean_song(mgr, s); mgr.save_object(s); return s.id
    def open_form():
        f = DuplicatesForm(songs); f.show(); t = time.time()
        while not f.group_list.isEnabled() and time.time() - t < 60: spin(20)
        print('     seconds', round(time.time() - t, 1), 'groups', f.group_list.count()); return f
    count = lambda: mgr.get_object_count(Song); titles_of = lambda form: [form.group_list.item(i).text().split('\n')[0] for i in range(form.group_list.count())]
    if REAL:
        n = count(); f = open_form(); check('some groups', f.group_list.count() > 5); f.grab().save(f'{out}/dup_real.png'); MergeAllForm.exec = lambda self: (self.accept(), 1)[1]; t = time.time(); f.on_all_clicked(); print('     merged in', round(time.time() - t, 1)); check('no song is lost', count() == n and f.copy_path.exists()); check('all are done', f.group_list.count() == 0, f.group_list.count()); f.grab().save(f'{out}/dup_real2.png'); f.reject(); f = open_form(); check('still the same after a new search', f.group_list.count() == 0, f.group_list.count()); f.reject(); return
    A = 'Grazia infinita quanto dolce il suono\nche un misero come me salvò\nEro perduto ma ora son trovato'; B = 'Le montagne si sciolgono come cera\ndavanti al volto del Signore\ntutti i popoli vedono la gloria'; C = 'Come un fiume scorre la tua pace\nnel mio cuore stanco e affaticato\ne mi porta verso il mare'; D = 'Alzati e risplendi perché la tua luce\nè giunta e la gloria del Signore\nsi è levata sopra di te'
    a1, a2 = add('Grazia', A), add('Grazia', A); b1, b2 = add('Montagne', B), add('Le montagne', B.replace('gloria', 'santità'), 21); c1, c2, c3 = add('Fiume', C), add('Fiume di pace', C + '\nper sempre', 31), add('Il fiume', C.replace('mare', 'cielo'), 32); d1, d2 = add('Alzati', D), add('Risplendi', D.replace('luce', 'vita')); e = add('Solo', 'Un testo che non somiglia a nessun altro qui')
    f = open_form(); L = f.group_list; titles = lambda: [L.item(i).text().split('\n')[0] for i in range(L.count())]; box = f.source_combo_box; go = lambda t: L.setCurrentRow(titles().index(t))
    check('four groups', titles() == ['Alzati', 'Fiume', 'Grazia', 'Montagne'], titles())
    texts = lambda form: [b.text() for b in form.findChildren(QtWidgets.QPushButton) if not b.isHidden()]
    # The same text: only one is kept, after a question
    go('Grazia'); check('nothing to choose for two songs', f.table.isColumnHidden(5) and f.default_buttons.checkedId() == 0 and box.isHidden() and f.difference_label.text() == 'Identical lyrics', f.difference_label.text()); answer[0] = MB.StandardButton.No; f.delete_button.click(); check('No keeps it', len(asked) == 1 and 'not identical' not in asked[0] and mgr.get_object(Song, a2) and f.copy_path is None); answer[0] = MB.StandardButton.Yes; f.delete_button.click(); spin(100)
    check('deleted', mgr.get_object(Song, a2) is None and mgr.get_object(Song, a1) and f.copy_path.exists() and f.copy_label.isVisible() and titles() == ['Alzati', 'Fiume', 'Montagne'], titles())
    # One from Innari.it: another one can be the default version
    go('Montagne'); check('the oldest one is proposed', f.default_buttons.checkedId() == 0 and f.merge_button.isEnabled() and box.isHidden() and f.table.item(1, 4).text() == '21'); check('the difference is marked', 'gloria' in f.text_browsers[0].toHtml().split('background-color:#ffd54f')[1][:80] and 'highlighted' in f.difference_label.text())
    if out: f.grab().save(f'{out}/dup_one.png')
    f.merge_button.click(); spin(100); v = get_versions(mgr, mgr.get_object(Song, b1)); check('two versions', [(x.id, x.version_name) for x in v] == [(b1, None), (b2, 'Innari.it 21')], [(x.id, x.version_name) for x in v]); check('the song of Innari.it is sent', get_innari_source(mgr, v[0])[0] == 21)
    # Two from Innari.it: one is proposed, and it is changed in one place
    go('Fiume'); check('one is proposed', f.default_buttons.checkedId() == 0 and f.merge_button.isEnabled() and box.isVisible() and [box.itemData(i) for i in range(box.count())] == [31, 32] and box.currentData() == 31)
    if out: f.grab().save(f'{out}/dup_conflict.png')
    f.default_buttons.button(2).click(); check('it follows the default version', box.currentData() == 32); f.include_boxes[1].click(); check('only the included ones', box.isHidden() and box.currentData() == 32 and f.merge_button.isEnabled()); f.default_buttons.button(1).click(); check('the default one is always included', f.include_boxes[1].isChecked() and not f.include_boxes[1].isEnabled() and box.currentData() == 31)
    f.include_boxes[0].click(); f.include_boxes[2].click(); check('one alone is nothing', not f.merge_button.isEnabled() and not f.delete_button.isEnabled()); f.include_boxes[0].click(); f.include_boxes[2].click(); f.default_buttons.button(0).click(); box.setCurrentIndex(1); f.table.setCurrentCell(2, 1); check('another text does not change it', box.currentData() == 32 and f.title_labels[1].text().startswith('Il fiume')); f.merge_button.click(); spin(100)
    check('sent for all the versions', [get_innari_source(mgr, mgr.get_object(Song, i))[0] for i in (c1, c2, c3)] == [32] * 3 and get_versions(mgr, mgr.get_object(Song, c2))[0].id == c1)
    from openlp.plugins.songs.lib.innarisync import InnariSync; sync = InnariSync(mgr); sync.page = type('P', (), {'runJavaScript': lambda *a: None})(); songs.go_live(c1); spin(500); check('live', sync.song == (32, 'Il fiume') and not sync.is_other_live, sync.song); sync.page = None
    go('Alzati'); f.apart_button.click(); check('all done', not titles() and not f.merge_button.isEnabled() and not f.all_button.isEnabled() and 'no duplicates' in f.state_label.text(), titles()); f.reject(); spin(200)
    f = open_form(); check('nothing comes back', f.group_list.count() == 0); f.reject(); check('the others are there', count() == 9); check('counted', songs.count_label.text() == 'Songs: 6' and songs.count_label.toolTip().endswith('9'), (songs.count_label.text(), songs.count_label.toolTip()))
    songs.search_text_edit.setText('montagne si'); songs.on_search_text_button_clicked(); spin(50); check('found of all', songs.count_label.text() == 'Songs: 1 of 6', songs.count_label.text()); songs.search_text_edit.setText(''); songs.on_search_text_button_clicked(); spin(50)
    # Kept apart by mistake: they can be restored, and what is merged can still be changed
    show = lambda name: f.tab_bar.setCurrentIndex(next(i for i in range(3) if f.tab_bar.tabData(i) == name))
    f = open_form(); L, box = f.group_list, f.source_combo_box; tabs = [f.tab_bar.tabText(i) for i in range(3)]; check('how many there are', tabs == ['To check (0)', 'Merged (2)', 'Kept separate (1)'], tabs); show('separate'); check('they can be found again', titles() == ['Alzati'] and texts(f) == ['Check Again', 'Close'], (titles(), texts(f))); f.grab().save(f'{out}/dup_separate.png') if out else None
    f.restore_button.click(); check('restored', not titles()); show('open'); check('to check again', titles() == ['Alzati'], titles()); show('merged'); check('the merged ones', sorted(titles()) == ['Fiume', 'Montagne'] and texts(f) == ['Keep Only the Default...', 'Save Changes', 'Close'], (titles(), texts(f)))
    go('Fiume'); check('as they are', f.default_buttons.checkedId() == 0 and box.currentData() == 32); f.default_buttons.button(1).click(); f.merge_button.click(); spin(100)
    check('changed afterwards', get_versions(mgr, mgr.get_object(Song, c1))[0].id == c2 and get_innari_source(mgr, mgr.get_object(Song, c1))[0] == 31 and len(titles()) == 2, titles()); f.reject(); spin(100)
    f = open_form(); check('restored for good', titles_of(f) == ['Alzati'], titles_of(f)); f.reject()
    # A song book decides for all the groups
    from openlp.plugins.songs.lib.db import SongBook
    def book(i, name): s = mgr.get_object(Song, i); s.add_songbook_entry(mgr.get_object_filtered(SongBook, SongBook.name == name) or SongBook(name=name, publisher=''), '1'); mgr.save_object(s)
    D, E = 'Roccia eterna sei per me\nrifugio certo nella notte\nsu di te io poggerò', 'Vieni o fuoco dal cielo\nscendi sopra il tuo altare\nbrucia ogni nostro peccato'
    d1, d2, d3 = add('Roccia', D), add('Roccia eterna', D + '\nsempre', 51), add('La roccia', D + '\namen', 52); e1, e2 = add('Fuoco', E, 61), add('Fuoco dal cielo', E + '\namen', 62); book(d2, 'Blu'); book(d3, 'Rosso'); book(e1, 'Rosso'); book(e2, 'Rosso')
    f = open_form(); L = f.group_list; pick = lambda box, value: box.setCurrentIndex(box.findData(value)); results = []
    def run_all(self):
        self.show(); spin(50); self.grab().save(f'{out}/dup_all.png') if out else None
        results.append(self.result_label.text()); pick(self.innari_combo_box, '?'); pick(self.master_combo_box, 'Blu'); results.append(self.result_label.text()); pick(self.groups_combo_box, True); results.append(self.merge_button.isEnabled()); pick(self.groups_combo_box, False); self.hide(); do_all[0](self); return self.result()
    MergeAllForm.exec = run_all; do_all = [lambda form: form.reject()]; f.all_button.click(); check('what is going to happen', results[0] == 'Groups to merge: 3 of 3.' and results[1].startswith('Groups to merge: 1 of 3') and results[2] is False, results); check('cancelled', titles() == ['Alzati', 'Fuoco', 'Roccia'] and not r.get('settings').value('songs/master book'), titles())
    do_all[0] = lambda form: (pick(form.innari_combo_box, '?'), form.accept()); f.all_button.click(); spin(100); check('merged at once, the rest is left', titles() == ['Fuoco', 'Roccia'], titles())
    do_all[0] = lambda form: (pick(form.innari_combo_box, 'Rosso'), pick(form.master_combo_box, 'Blu'), form.accept()); f.all_button.click(); spin(100); check('now all of them', titles() == [] and get_innari_source(mgr, mgr.get_object(Song, e2))[0] == 61 and [x.id for x in get_versions(mgr, mgr.get_object(Song, d1))][0] == d2 and get_innari_source(mgr, mgr.get_object(Song, d1))[0] == 52, titles()); f.reject(); check('remembered', r.get('settings').value('songs/master book') == 'Blu'); [r.get('settings').setValue(k, '') for k in ('songs/master book', 'songs/innari master book')]
    # Joining by hand asks too, and the songs can be dragged onto each other or into the window of the versions
    from types import SimpleNamespace as N; from openlp.plugins.songs.forms.joinversionsform import JoinVersionsForm; seen = []; do = [None]
    def run(self): seen.append(([b.text() for b in self.buttons.buttons()], self.source_combo_box.count())); self.show(); spin(50); self.grab().save(f'{out}/join.png') if out else None; self.hide(); return do[0](self)
    JoinVersionsForm.exec = run; yes, no = QtWidgets.QDialog.DialogCode.Accepted, QtWidgets.QDialog.DialogCode.Rejected
    x, y, z = add('Uno', 'aa bb cc', 41), add('Due', 'dd ee ff', 42), add('Tre', 'gg hh ii'); songs.on_search_text_button_clicked(); spin(200); lv = songs.list_view; rows = lambda: {lv.item(i).data(QtCore.Qt.ItemDataRole.UserRole): lv.item(i) for i in range(lv.count())}
    def drop(source, target, dx=0, src=lv):
        lv.clearSelection(); rows()[source].setSelected(True); lv.scrollToItem(rows()[target]); lv.press_position = QtCore.QPoint(-60, 0) if not dx else lv.visualItemRect(rows()[target]).center(); done = []
        e = N(source=lambda: src, position=lambda: QtCore.QPointF(lv.visualItemRect(rows()[target]).center()), mimeData=lambda: QtCore.QMimeData(), accept=lambda: done.append(1), ignore=lambda: done.append(0), setDropAction=lambda a: None)
        lv.dragMoveEvent(e); marked = lv.target_item is not None; spin(30); mw_grab(); lv.dropEvent(e); spin(150); return marked, done[-1]
    mw_grab = lambda: lv.grab().save(f'{out}/drag.png') if out else None
    do[0] = lambda form: no; check('asks before', drop(x, y) == (True, 1) and seen == [(['Due \u2013 Innari.it 42', 'Uno \u2013 Innari.it 41'], 2)] and len(get_versions(mgr, mgr.get_object(Song, x))) == 1, seen); check('a click is no drag', drop(x, y, 1)[1] == 0 and len(seen) == 1); check('not from elsewhere', drop(x, y, 0, None)[1] == 0 and len(seen) == 1)
    do[0] = lambda form: (form.buttons.button(1).click(), yes)[1]; drop(x, y); check('dragged onto the other one', [s.id for s in get_versions(mgr, mgr.get_object(Song, y))] == [x, y] and get_innari_source(mgr, mgr.get_object(Song, y))[0] == 41 and y not in rows())
    songs.manage_versions(x); spin(100); w = songs.versions_form; check('the library can still be used', w.isVisible() and not w.isModal()); lv.clearSelection(); rows()[z].setSelected(True); ok = []; e = N(source=lambda: lv, acceptProposedAction=lambda: ok.append(1)); w.dragEnterEvent(e); do[0] = lambda form: yes; w.dropEvent(e); spin(200)
    check('dragged into the window', len(ok) == 2 and w.list_widget.count() == 3 and len(get_versions(mgr, mgr.get_object(Song, z))) == 3 and get_versions(mgr, mgr.get_object(Song, z))[0].id == x, w.list_widget.count()); w.grab().save(f'{out}/versions_window3.png') if out else None; w.close(); spin(50); check('closed', songs.versions_form is None)
boot.run(sys.argv[1], scenario, {}, timeout=100)
