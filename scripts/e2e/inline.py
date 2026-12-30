# flake8: noqa
"""inline.py <repo> <out>: edit a verse right in the list, live and in the preview, with real clicks and keys"""
import os, sys; HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); sys.path.insert(0, sys.argv[1]); import boot
os.environ.setdefault('QT_QPA_FONTDIR', 'C:/Windows/Fonts')
OUT = sys.argv[2]
def scenario(check, spin, root):
    from PySide6 import QtCore, QtGui, QtTest, QtWidgets
    from openlp.core.common.registry import Registry
    from openlp.plugins.songs.lib.db import Song; from openlp.plugins.songs.lib import clean_song; from openlp.plugins.songs.lib.openlyricsxml import SongXML
    QtWidgets.QApplication.setFont(QtGui.QFont('Segoe UI', 9))
    r = Registry(); live = r.get('live_controller'); prev = r.get('preview_controller'); songs = r.get('songs'); mw = r.get('main_window'); svc = r.get('service_manager'); mgr = songs.plugin.manager
    K = QtCore.Qt.Key; B = QtCore.Qt.MouseButton; T = QtTest.QTest
    mw.resize(1280, 660); mw.show(); mw.activateWindow()
    x = SongXML()
    for t, i, text in (('v', '1', 'Signore, tu sei la mia luce\nCanterò la tua bontà'), ('c', '1', 'Santo, santo\nè il Signore'), ('v', '2', 'La roccia su cui sto\nper tutta la vita')): x.add_verse_to_lyrics(t, i, text)
    s = Song(title='Tu sei la mia luce', lyrics=str(x.extract_xml(), 'utf-8'), search_title='', search_lyrics='', verse_order='v1 c1 v2 c1', copyright=''); s.init_on_load(); clean_song(mgr, s); mgr.save_object(s); sid = s.id
    songs.on_search_text_button_clicked(); songs.add_to_service_remote([songs.create_item_from_id(sid), True]); spin(500)
    item = lambda: svc.service_items[0]['service_item']; live.add_service_manager_item(item(), 0); spin(800)
    prev.add_service_item(songs.build_service_item(songs.create_item_from_id(sid))); spin(500)
    texts = lambda c: [x['text'] for x in c.service_item.display_slides]; stored = lambda: (mgr.session.expire_all(), mgr.get_object(Song, sid).lyrics)[1]
    def menu(c, row):
        v = c.preview_widget; p = v.visualItemRect(v.item(row, 0)).center(); T.mousePress(v.viewport(), B.RightButton, pos=p); T.mouseRelease(v.viewport(), B.RightButton, pos=p); v.customContextMenuRequested.emit(p); spin(150)
        m = QtWidgets.QApplication.activePopupWidget(); check('the menu opens', isinstance(m, QtWidgets.QMenu)); a = m.actions(); m.hide(); a[0].trigger(); spin(150); return v.editor
    # Live: correct the third slide while the first one is on the screen
    ed = menu(live, 2); check('editor is in the list, no window', live.preview_widget.cellWidget(2, 0) is ed and not [w for w in QtWidgets.QApplication.topLevelWidgets() if isinstance(w, QtWidgets.QDialog) and w.isVisible()])
    ed.text_edit.moveCursor(QtGui.QTextCursor.MoveOperation.End); T.keyClicks(ed.text_edit, ' mia'); T.keyClick(ed.text_edit, K.Key_Return); T.keyClicks(ed.text_edit, 'con te'); spin(200); mw.grab().save(f'{OUT}/inline_live.png')
    check('the slide on the screen stays', (live.selected_row, live.preview_widget.current_slide_number()) == (0, 0)); check('nothing is saved yet', 'con te' not in stored())
    live.on_slide_selected_next(); spin(200); check('next works while typing', live.selected_row == 1 and live.preview_widget.editor is ed, live.selected_row)
    T.keyClick(ed.text_edit, K.Key_Return, QtCore.Qt.KeyboardModifier.ControlModifier); spin(600)
    check('saved with Ctrl+Enter', 'con te' in stored()); check('live has the text', 'con te' in texts(live)[2], texts(live)); check('live stays on the same slide', live.selected_row == 1, live.selected_row); check('preview has the text', 'con te' in texts(prev)[2]); check('service has the text', 'con te' in item().display_slides[2]['text'])
    out = []; live.displays[0].webview.page().runJavaScript("Reveal.getCurrentSlide().innerText", 0, out.append) if live.displays else None; spin(400); check('the audience sees the chorus', not out or 'Santo' in str(out[0]), out)
    # Click on another slide while typing: it is saved, and the click still sends the other slide live
    ed = menu(live, 0); ed.text_edit.selectAll(); T.keyClicks(ed.text_edit, 'Testo nuovo'); v = live.preview_widget; T.mouseClick(v.viewport(), B.LeftButton, pos=v.visualItemRect(v.item(2, 0)).center()); ed.text_edit.clearFocus() if v.editor else None; ed.on_left() if v.editor else None; spin(700)
    check('click elsewhere saves', 'Testo nuovo' in stored()); check('and the click arrives', live.selected_row == 2, live.selected_row)
    ed = menu(live, 1); T.keyClicks(ed.text_edit, 'xxx'); T.keyClick(ed.text_edit, K.Key_Escape); spin(200); check('Esc cancels', 'xxx' not in stored() and live.preview_widget.editor is None)
    # Another verse is edited while the first text is not saved yet
    ed = menu(live, 0); ed.text_edit.selectAll(); T.keyClicks(ed.text_edit, 'Primo testo'); live.edit_verse(2); spin(500); check('the first text is saved when another verse is edited', 'Primo testo' in stored()); check('the other editor is open', live.preview_widget.editor_row == 2); live.preview_widget.editor.on_cancel()
    # Preview: what is live only changes when the user says so
    ed = menu(prev, 1); ed.text_edit.selectAll(); T.keyClicks(ed.text_edit, 'Coro corretto'); spin(150); mw.grab().save(f'{OUT}/inline_preview.png'); T.keyClick(ed.text_edit, K.Key_Return, QtCore.Qt.KeyboardModifier.ControlModifier); spin(600)
    check('preview has the new text', 'Coro corretto' in texts(prev)[1]); check('live has the old text', 'Santo' in texts(live)[1]); check('live offers the update', live.edited_bar.isVisible()); live.on_update_live(); spin(500); check('live updated on request', 'Coro corretto' in texts(live)[1])
    prev.preview_widget.setFocus(); prev.preview_widget.selectRow(0); prev.edit_verse_action.trigger(); spin(100); check('F2 edits the selected slide', prev.preview_widget.editor_row == 0); prev.preview_widget.editor.on_cancel()
    mw.grab().save(f'{OUT}/main.png')
    # Settings: what every page needs, in logical pixels
    form = r.get('settings_form')
    def look():
        for n in range(form.setting_list_widget.count()):
            form.setting_list_widget.setCurrentRow(n); spin(30); w = form.stacked_layout.currentWidget(); h = w.minimumSizeHint(); print('TAB', form.setting_list_widget.item(n).text(), h.width(), h.height())
        form.setting_list_widget.setCurrentRow(5); spin(100); print('FORM', form.width(), form.height(), form.minimumSizeHint().toTuple()); form.grab().save(f'{OUT}/settings.png'); form.reject()
    QtCore.QTimer.singleShot(600, look); form.exec()
boot.run(sys.argv[1], scenario, settings={'core/display on monitor': True}, timeout=80)
