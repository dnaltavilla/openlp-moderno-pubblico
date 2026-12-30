# flake8: noqa
"""versions.py <repo> <outdir>: the versions of a song in the library, in the editor, in the service and live"""
import os, sys; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import boot
OUT = sys.argv[2]
def scenario(check, spin, root):
    from PySide6 import QtCore, QtWidgets
    from openlp.core.common.registry import Registry
    from openlp.plugins.songs.lib import clean_song
    from openlp.plugins.songs.lib.db import Song
    from openlp.plugins.songs.lib.openlyricsxml import SongXML
    out = OUT; r = Registry(); mw = r.get('main_window'); songs = r.get('songs'); mgr = songs.plugin.manager; svc = r.get('service_manager'); live = r.get('live_controller')
    x = SongXML(); x.add_verse_to_lyrics('v', '1', 'Prima strofa'); x.add_verse_to_lyrics('c', '1', 'Il coro')
    song = Song(title='Canto di prova', lyrics=str(x.extract_xml(), 'utf-8'), verse_order='v1 c1', search_title='', search_lyrics=''); clean_song(mgr, song); mgr.save_object(song); song.init_on_load(True); sid = song.id
    lv = songs.list_view; texts = lambda: [lv.item(i).text() for i in range(lv.count())]
    def select(*names):
        lv.clearSelection()
        for i in range(lv.count()):
            if lv.item(i).text() in names: lv.setCurrentItem(lv.item(i), QtCore.QItemSelectionModel.SelectionFlag.Select)
        songs.update_versions_menu()
    asked = []; answers = []; QtWidgets.QInputDialog.getText = staticmethod(lambda *a, **k: (asked.append(a[4]), answers.pop(0))[1])
    songs.on_search_text_button_clicked(); spin(200); select('Canto di prova')
    check('menu for one song', [a.isEnabled() for a in (songs.new_version_action, songs.manage_versions_action, songs.join_versions_action)] == [True, True, False])
    svc.add_service_item(songs.build_item_from_id(sid)); spin(300); entry = lambda n=0: svc.service_items[n]['service_item']
    svc.fill_version_menu(entry()); check('no menu for a single version', not svc.version_menu.menuAction().isVisible())
    answers.append(('Breve', True)); songs.new_version_action.trigger(); spin(400); form = songs.edit_song_form
    check('a name is suggested', asked == ['Versione 2'] or asked == ['Version 2'], asked)
    check('the editor opens the new version', form.isVisible() and form.version_edit.text() == 'Breve' and form.song.id != sid)
    form.resize(form.sizeHint()); spin(100); form.grab().save(f'{out}/versions_editor.png')
    check('the draft has the name', form.get_state()['version_name'] == 'Breve')
    vid = form.song.id; form.verse_list_widget.item(0, 0).setText('Parole diverse'); form.verse_order_edit.setText('C1 V1' if form.verse_list_widget.item(0, 0).data(QtCore.Qt.ItemDataRole.UserRole)[0].lower() == 'v' else ''); form.version_edit.setText('Breve bis')
    form.accept(); spin(500); one, two = mgr.get_object(Song, sid), mgr.get_object(Song, vid)
    check('saved without touching the original', 'Parole diverse' in two.lyrics and 'Prima strofa' in one.lyrics and (one.verse_order, two.verse_order) == ('v1 c1', 'c1 v1'), (one.verse_order, two.verse_order))
    row = 'Canto di prova \u00b7 2 versions'; check('one row for both', texts() == [row], texts()); check('the tooltip has them', 'Breve bis' in lv.item(0).toolTip(), lv.item(0).toolTip())
    check('the row is the original one', lv.item(0).data(QtCore.Qt.ItemDataRole.UserRole) == sid)
    svc.fill_version_menu(entry()); actions = svc.version_menu.actions()
    check('menu in the service', svc.version_menu.menuAction().isVisible() and [(a.text(), a.isChecked()) for a in actions][1] == ('Breve bis', False) and actions[0].isChecked(), [a.text() for a in actions])
    svc.service_items[0]['service_item'].notes = 'Piano'; live.add_service_manager_item(entry(), 0); spin(500); shown = live.service_item.slides[0]['text']
    actions[1].trigger(); spin(400)
    check('the other version is in the service', entry().edit_id == vid and entry().notes == 'Piano' and 'Il coro' in entry().slides[0]['text'] and len(svc.service_items) == 1, entry().slides[0])
    check('its name is in the service', svc.service_manager_list.topLevelItem(0).text(0) == 'Canto di prova \u2013 Breve bis', svc.service_manager_list.topLevelItem(0).text(0))
    check('nothing changes live by itself', live.service_item.edit_id == sid and live.service_item.slides[0]['text'] == shown)
    live.add_service_manager_item(entry(), 0); spin(500)
    check('live when the user wants', live.service_item.edit_id == vid and live.info_label.text() == 'Canto di prova \u2013 Breve bis', live.info_label.text())
    check('the audience only sees the title', live.service_item.raw_footer[0] == 'Canto di prova' and 'Breve' not in live.service_item.footer_html, live.service_item.footer_html)
    # The preview: opens the default one, another one can be chosen there and goes live or into the editor
    pre = r.get('preview_controller'); button = pre.version_button; select(row); live_before = live.service_item.edit_id
    mw.resize(1300, 760); songs.on_preview_click(); spin(400); check('the preview has the default one', pre.service_item.edit_id == sid and not button.isHidden() and button.text() == 'Original', (pre.service_item.edit_id, button.text()))
    pre.fill_version_menu(); acts = [a for a in button.menu().actions() if a.text()]; print([a.text() for a in acts]); mw.resize(1300, 760); spin(200); mw.grab().save(f'{out}/versions_preview.png')
    check('menu in the preview', [a.text() for a in acts][:2] == ['Original', 'Breve bis'] and acts[0].isChecked() and not acts[2].isEnabled() and len(acts) == 4)
    acts[1].trigger(); spin(400); check('the chosen one is in the preview', pre.service_item.edit_id == vid and 'Il coro' in pre.service_item.slides[0]['text'] and button.text() == 'Breve bis', button.text())
    check('nothing went live by choosing', live.service_item.edit_id == live_before); pre.on_edit_song(); spin(300)
    check('the chosen one is edited', form.isVisible() and form.song.id == vid and form.default_version_checkbox.isVisible() and not form.default_version_checkbox.isChecked())
    form.resize(form.sizeHint()); form.grab().save(f'{out}/versions_editor2.png'); form.default_version_checkbox.setChecked(True); form.accept(); spin(500)
    check('the flag of the editor makes it the default', [v[0] for v in songs.get_version_choices(sid)] == [vid, sid] and lv.count() == 1 and lv.item(0).data(QtCore.Qt.ItemDataRole.UserRole) == vid, songs.get_version_choices(sid))
    pre.on_go_live(); spin(400); check('the chosen one goes live', live.service_item.edit_id == vid)
    songs._open_song(vid); spin(200); check('the default one stays it', form.default_version_checkbox.isChecked() and not form.default_version_checkbox.isEnabled()); form.reject(); spin(200)
    pre.change_version(sid); spin(300); songs.preview_song(sid); pre.fill_version_menu(); next(a for a in button.menu().actions() if 'default version' in a.text()).trigger(); spin(300); check('default from the preview', songs.get_version_choices(sid)[0][0] == sid)
    # From the service
    svc.service_manager_list.setCurrentItem(svc.service_manager_list.topLevelItem(0)); svc.make_preview(); spin(300); check('service item in the preview', pre.service_item.from_service and pre.service_item.edit_id == vid)
    pre.change_version(sid); spin(300); check('the service gets the chosen one', entry().edit_id == sid and pre.service_item.edit_id == sid and entry().notes == 'Piano'); pre.change_version(vid); spin(300); check('and back', entry().edit_id == vid)
    # The window which manages them
    from openlp.plugins.songs.forms.songversionsform import SongVersionsForm
    win = SongVersionsForm(songs, mgr.get_object(Song, sid)); win.show(); spin(150); win.grab().save(f'{out}/versions_manage.png'); names = lambda: [win.list_widget.item(i).text() for i in range(win.list_widget.count())]
    check('the window shows them', names() == ['Original (default)', 'Breve bis'], names()); win.list_widget.setCurrentRow(1); answers.append(('Per i giovani & altri', True)); win.rename_button.click(); spin(300)
    check('renamed everywhere', names()[1] == 'Per i giovani & altri' and entry().get_display_title().endswith('Per i giovani & altri') and button.text() == 'Per i giovani && al\u2026', (names(), entry().get_display_title(), button.text()))
    win.default_button.click(); spin(200); check('default in the window', names()[0] == 'Per i giovani & altri (default)' and win.list_widget.currentRow() == 0, names())
    third = songs.plugin.manager.get_object(Song, sid); from openlp.plugins.songs.lib.versions import create_version, separate_version
    three = create_version(mgr, third, 'Terza'); win.load_versions(three.id); QtWidgets.QMessageBox.question = staticmethod(lambda *a, **k: QtWidgets.QMessageBox.StandardButton.Yes); win.delete_button.click(); spin(300)
    check('only one is deleted', win.list_widget.count() == 2 and mgr.get_object(Song, vid) is not None and lv.count() == 1, names()); win.close()
    path = root / 'v.osz'; svc.set_file_name(path); svc.save_file(); svc.new_file(); svc.load_file(path); spin(800)
    check('the service finds its version again', entry().edit_id == vid and lv.count() == 1, (entry().edit_id, vid, texts()))
    two = mgr.get_object(Song, vid); two.version_name = 'Rinominata dopo'; mgr.save_object(two); two.init_on_load(True); svc.new_file(); svc.load_file(path); spin(800)
    check('also when it was renamed later', entry().edit_id == vid and mgr.get_all_objects(Song).__len__() == 2, entry().edit_id)
    for name, found in (('editor', songs.find_remote_songs('', 9)), ('remote', songs.find_quickly('prova'))): check(f'one row with its versions in the {name}', len(found) == 1 and found[0]['title'] == 'Canto di prova' and found[0]['id'] == vid and [v['name'] for v in found[0]['versions']] == ['Rinominata dopo', 'Original'], found)
    from openlp.plugins.songs.lib.ui import SongStrings; from openlp.plugins.songs.lib.mediaitem import SongSearch
    from openlp.plugins.songs.lib.db import Author, SongBook, Topic
    for one in (mgr.get_object(Song, sid), mgr.get_object(Song, vid)): one.add_author(mgr.get_object_filtered(Author, Author.display_name == 'Anna') or Author(display_name='Anna', first_name='', last_name='Anna')); one.add_songbook_entry(mgr.get_object_filtered(SongBook, SongBook.name == 'Libro') or SongBook(name='Libro', publisher=''), '7'); one.topics.append(mgr.get_object_filtered(Topic, Topic.name == 'Lode') or Topic(name='Lode')); one.theme_name = 'Tema'; one.ccli_number = '99'; mgr.save_object(one); one.init_on_load(True)
    for kind, text in ((SongSearch.Entire, 'prova'), (SongSearch.Titles, 'prova'), (SongSearch.Lyrics, 'strofa'), (SongSearch.Authors, 'Anna'), (SongSearch.Topics, 'Lode'), (SongSearch.Books, 'Libro 7'), (SongSearch.Themes, 'Tema'), (SongSearch.CCLInumber, '99')):
        songs.search_text_edit.set_current_search_type(kind); songs.search_text_edit.setText(text); songs.on_search_text_button_clicked(); check(f'one row: {kind}', lv.count() == 1 and '2 versions' in lv.item(0).text(), texts())
    songs.search_text_edit.set_current_search_type(SongSearch.Entire); songs.search_text_edit.clear(); songs.on_search_text_button_clicked()
    lv.setCurrentRow(0); songs.on_favourite_click(); check('the favourite is for all of them', mgr.get_object(Song, sid).is_favourite and mgr.get_object(Song, vid).is_favourite)
    spin(200); mw.grab().save(f'{out}/versions_window.png'); songs.separate_version(mgr.get_object(Song, vid)); spin(300)
    check('separated', songs.get_version_choices(sid) == [] and songs.get_version_choices(vid) == [] and lv.count() == 2, texts())
    lv.selectAll(); songs.update_versions_menu(); check('can be joined', songs.join_versions_action.isEnabled() and not songs.new_version_action.isEnabled()); from openlp.plugins.songs.forms.joinversionsform import JoinVersionsForm; JoinVersionsForm.exec = lambda self: QtWidgets.QDialog.DialogCode.Accepted; songs.join_versions_action.trigger(); spin(300)
    check('together again', len(songs.get_version_choices(sid)) == 2 and lv.count() == 1, songs.get_version_choices(sid))
    from openlp.plugins.songs.lib import mediaitem; shown = []; mediaitem.ConfirmationForm = lambda parent, title, names, text: (shown.extend(names), type('F', (), {'exec': lambda self: True})())[1]
    lv.setCurrentRow(0); lv.item(0).setSelected(True); songs.on_delete_click(); spin(300); check('deleting the row says and deletes both', len(shown) == 2 and mgr.get_all_objects(Song) == [] and lv.count() == 0, (shown, texts()))
boot.run(sys.argv[1], scenario, {'core/display on monitor': True, 'core/auto unblank': True}, timeout=60)
