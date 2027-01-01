# flake8: noqa
"""duplicatesreal.py <repo> <folder for pictures> <songs.sqlite> [settings as JSON]: the window for the duplicates with a copy of a real library: the rules for all the songs, undo, divide; no text is lost"""
import json, os, pathlib, shutil, sys, tempfile, time; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import boot
out, REAL = sys.argv[2], sys.argv[3]; SETTINGS = json.load(open(sys.argv[4], encoding='utf-8')) if len(sys.argv) > 4 else {}
make = tempfile.mkdtemp
def with_songs(*a, **k):
    p = make(*a, **k)
    if k.get('prefix') == 'openlp_e2e_': os.makedirs(p + '/Data/songs'); shutil.copy(REAL, p + '/Data/songs/songs.sqlite'); tempfile.mkdtemp = make
    return p
tempfile.mkdtemp = with_songs; _m = pathlib.Path.mkdir; pathlib.Path.mkdir = lambda self, *a, **k: _m(self, *a, **{**k, 'exist_ok': True})
def scenario(check, spin, root):
    from PySide6 import QtWidgets; from openlp.core.common.registry import Registry; from openlp.plugins.songs.lib.db import Song; from openlp.plugins.songs.lib.versions import get_versions
    from openlp.plugins.songs.forms.duplicatesform import ChangesForm, DuplicatesForm
    songs = Registry().get('songs'); mgr = songs.plugin.manager; Registry().get('main_window').show(); MB = QtWidgets.QMessageBox; MB.question = staticmethod(lambda *a, **k: MB.StandardButton.Yes); told = []; MB.information = staticmethod(lambda *a, **k: told.append(a[2]))
    look = lambda: {s.id: (s.title, s.alternate_title or '', s.lyrics, s.comments, s.verse_order) for s in mgr.get_all_objects(Song)}; before = look(); last = [time.time()]
    def lap(name): print('    ', name, round(time.time() - last[0], 1), 's'); last[0] = time.time()
    # Windows calls a window "not responding" when it is busy for some seconds
    from PySide6 import QtCore; busy = [0]; beat = [time.time()]
    def on_beat(): busy[0] = max(busy[0], time.time() - beat[0]); beat[0] = time.time()
    def answers(name): spin(50); print('    ', name, 'longest block', round(busy[0], 2), 's'); check(f'{name}: the window always answers', busy[0] < 1.5, busy[0]); busy[0] = 0; beat[0] = time.time()
    songs.on_song_list_load(); rows = [songs.list_view.item(i).text() for i in range(songs.list_view.count())]; check('the library has no empty brackets', rows and not any('( )' in row for row in rows)); check('a number which all the songs have is not shown', not any('(1 Cantici' in row for row in rows))
    clock = QtCore.QTimer(); clock.timeout.connect(on_beat); clock.start(10); spin(50); busy[0] = 0; opened = time.time()
    f = DuplicatesForm(songs); f.show()
    while not f.splitter.isEnabled(): spin(20)
    check('it opens quickly', time.time() - opened < 5, time.time() - opened); answers('opened')
    lap('opened'); n = [len(f.groups[k]) for k in ('open', 'merged', 'separate')]; print('    ', len(before), 'songs', n); check('the groups are there', n[1] > 100, n); f.grab().save(f'{out}/real_merged.png')
    for b in f.rules_panel.title_boxes.values(): b.setCurrentIndex(b.findData('openlp' if b is f.rules_panel.title_boxes.get('Cantici') else 'innari'))
    def run(self): self.show(); spin(50); self.grab().save(f'{out}/real_changes.png'); print('    ', self.label.text(), [self.tree.topLevelItem(i).text(c) for i in range(min(2, self.tree.topLevelItemCount())) for c in range(4)]); self.hide(); return 1
    ChangesForm.exec = run; last[0] = time.time(); state = {s.id: (s.title, bool(s.is_default_version)) for s in mgr.get_all_objects(Song)}; f.search_edit.setText('a'); shown = len(f.get_shown()); f.all_button.click(); lap(f'rules for {shown}'); answers('rules'); spin(50); now = look()
    check('no text has changed', all(now[i][2:] == before[i][2:] for i in before) and len(now) == len(before)); f.grab().save(f'{out}/real_after.png'); f.all_button.click(); check('nothing is left to do', len(told) == 1, told); last[0] = time.time(); f.undo_button.click(); lap('undone'); check('everything is back', {s.id: (s.title, bool(s.is_default_version)) for s in mgr.get_all_objects(Song)} == state and {i: x for i, x in look().items() if x != before[i]} == {}, [(before[i][:2], x[:2]) for i, x in look().items() if x != before[i]][:3])
    f.table.clearSelection(); ids = [s.id for group in f.rows[:30] for s in group.songs]; f.table.selectionModel().select(__import__('PySide6.QtCore', fromlist=['x']).QItemSelection(f.table.model().index(0, 0), f.table.model().index(29, 4)), f.table.selectionModel().SelectionFlag.Select); shown = [s.id for g in f.get_selected() for s in g.songs]; f.divide_button.click(); spin(50); lap('divided'); check('separate songs again', len(shown) > 50 and not any(mgr.get_object(Song, i).version_group for i in shown) and len(f.groups['separate']) >= n[2] + 20, (len(shown), len(f.groups['separate']))); f.reject(); spin(100); check('the library is as big as before', mgr.get_object_count(Song) == len(before))
boot.run(sys.argv[1], scenario, SETTINGS, timeout=170)
