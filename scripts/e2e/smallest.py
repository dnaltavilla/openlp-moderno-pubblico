# flake8: noqa
"""smallest.py <repo> [folder for pictures]: how small the main window can become, and what does not let it"""
import os, sys; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import boot
OUT = sys.argv[2] if len(sys.argv) > 2 else None
def scenario(check, spin, root):
    from PySide6 import QtCore, QtWidgets
    from openlp.core.common.registry import Registry
    r = Registry(); mw = r.get('main_window'); songs = r.get('songs'); live = r.get('live_controller')
    from openlp.plugins.songs.lib.db import Song; from openlp.plugins.songs.lib import clean_song; from openlp.plugins.songs.lib.openlyricsxml import SongXML
    x = SongXML(); [x.add_verse_to_lyrics('v', str(n), f'Canterò la tua bontà {n}\nper sempre') for n in range(1, 8)]
    s = Song(title='Un titolo di un brano piuttosto lungo', lyrics=str(x.extract_xml(), 'utf-8'), search_title='', search_lyrics='', verse_order='', copyright=''); s.init_on_load(); clean_song(songs.plugin.manager, s); songs.plugin.manager.save_object(s)
    songs.on_search_text_button_clicked(); songs.add_to_service_remote([songs.create_item_from_id(s.id), True]); live.add_service_manager_item(r.get('service_manager').service_items[0]['service_item'], 0); spin(600)
    mw.resize(1280, 660); mw.show(); spin(300); m = mw.minimumSizeHint(); print('SMALLEST', m.width(), m.height())
    def tell(w, depth, name=''):
        h = w.minimumSizeHint().expandedTo(w.minimumSize())
        if not w.isHidden() and depth < 9 and h.width() > 60 and (type(w).__name__ != 'QToolButton' or depth < 4): print('  ' * depth, type(w).__name__, w.objectName(), h.width(), h.height())
        for c in w.findChildren(QtWidgets.QWidget, options=QtCore.Qt.FindChildOption.FindDirectChildrenOnly):
            if not w.isHidden() and depth < 9: tell(c, depth + 1)
    if '-v' in sys.argv or not OUT:
        for d in (mw.media_manager_dock, mw.service_manager_dock, mw.theme_manager_dock, live.panel, r.get('preview_controller').panel): tell(d, 0)
    mw.resize(500, 300); spin(300); print('WINDOW', mw.width(), mw.height())
    if OUT:
        live.preview_widget.grab(); r.get('service_manager'); mw.media_manager_dock.setFloating(True); spin(200); mw.media_manager_dock.grab().save(f'{OUT}/floating.png'); mw.media_manager_dock.setFloating(False)
        r.get('projector_manager').setVisible(True); songs.on_listen_click(); spin(300)
        for w, h in ((500, 300), (800, 480), (1280, 660)): mw.resize(w, h); spin(300); mw.grab().save(f'{OUT}/small_{w}.png'); b = live.toolbar.findChild(QtWidgets.QToolButton, 'qt_toolbar_ext_button'); print(w, 'EXT', b and (b.isVisible(), b.geometry(), b.icon().isNull()), live.toolbar.size(), live.toolbar.sizeHint())
    check('small enough', m.width() <= 640 and m.height() <= 420, (m.width(), m.height()))
boot.run(sys.argv[1], scenario, {'core/display on monitor': True, 'user interface/lock panel': False}, timeout=60)
