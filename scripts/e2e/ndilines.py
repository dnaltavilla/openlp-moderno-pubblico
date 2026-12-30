# flake8: noqa
"""ndilines.py <repo> [picture]: the arrow goes through all the lines when the livestream and the projection have different numbers of them"""
import json, os, sys; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import boot
def scenario(check, spin, root):
    from PySide6 import QtCore, QtTest
    from openlp.core.common.registry import Registry
    from openlp.plugins.songs.lib.db import Song; from openlp.plugins.songs.lib import clean_song; from openlp.plugins.songs.lib.openlyricsxml import SongXML
    r = Registry(); live = r.get('live_controller'); songs = r.get('songs'); sm = r.get('stream_manager'); mw = r.get('main_window'); st = r.get('settings'); K = QtCore.Qt.Key; mw.show()
    x = SongXML(); x.add_verse_to_lyrics('v', '1', '\n'.join(f'riga {n}' for n in range(1, 9))); s = Song(title='Prova', lyrics=str(x.extract_xml(), 'utf-8'), search_title='', search_lyrics='', verse_order=''); s.init_on_load(True); clean_song(songs.plugin.manager, s); songs.plugin.manager.save_object(s)
    out = lambda: ''.join(t[-1] for _, t in sm.outputs[0].content[0]); proj = lambda: ''.join(l[-1] for l in live.service_item.display_slides[live.preview_widget.current_slide_number()]['text'].split('\n'))
    def go(slide, stream):
        st.setValue('themes/lines per slide', slide); st.setValue('core/ndi outputs', json.dumps([{'enabled': True, 'name': 'Prova Righe', 'kind': 'text', 'style': {'max_lines': stream, 'fade': 0}}])); r.execute('config_stream_changed'); songs.go_live(s.id); spin(900)
        w = live.preview_widget; w.setFocus(); seen = [(proj(), out())]
        for _ in range(8):
            QtTest.QTest.keyClick(w, K.Key_Down); spin(120)
            if (proj(), out()) == seen[-1]: break
            seen.append((proj(), out()))
        return seen
    a = go(2, 4); check('more lines in the livestream', a == [('12', '1234'), ('34', '1234'), ('56', '5678'), ('78', '5678')], a); check('no mark', not live.preview_widget.item(3, 0).data(QtCore.Qt.ItemDataRole.UserRole + 21))
    b = go(4, 2); check('less lines in the livestream', b == [('1234', '12'), ('1234', '34'), ('5678', '56'), ('5678', '78')], b); check('told', live.preview_widget.item(1, 0).data(QtCore.Qt.ItemDataRole.UserRole + 21) == 'NDI 2/2')
    if len(sys.argv) > 2: live.preview_widget.grab().save(sys.argv[2])
    c = []
    for _ in range(3): QtTest.QTest.keyClick(live.preview_widget, K.Key_Up); spin(120); c.append((proj(), out()))
    check('and back', c == b[:3][::-1], c)
    mark = lambda: [live.preview_widget.item(n, 0).data(QtCore.Qt.ItemDataRole.UserRole + 21) or '' for n in range(live.preview_widget.rowCount())]
    before = mark(); row = live.preview_widget.current_slide_number(); st.setValue('core/ndi outputs', json.dumps([{'enabled': False, 'name': 'Prova Righe', 'kind': 'text', 'style': {'max_lines': 2, 'fade': 0}}])); r.execute('config_stream_changed'); spin(300)
    check('the mark goes when the output is switched off', any(before) and not any(mark()) and sm.shown is None, (before, mark())); check('the slide stays', live.preview_widget.current_slide_number() == row)
    st.setValue('core/ndi outputs', json.dumps([{'enabled': True, 'name': 'Prova Righe', 'kind': 'text', 'style': {'max_lines': 2, 'fade': 0}}])); r.execute('config_stream_changed'); spin(300); check('and comes back', any(mark()), mark())
    from openlp.core.widgets.verseprogress import get_progress_text; check('only the parts', get_progress_text(1, 2) == '1/2')
boot.run(sys.argv[1], scenario, {'core/display on monitor': True, 'advanced/slide limits': 1}, timeout=60)
