# flake8: noqa
"""The samples of the first time wizard: argv[2] = folder for the pictures"""
import sys; sys.path.insert(0, __file__.replace('\\','/').rsplit('/',1)[0]); import boot
out = sys.argv[2]
def scenario(check, spin, root):
    from PySide6 import QtCore, QtTest, QtWidgets
    from openlp.core.common.registry import Registry
    from openlp.core.common.applocation import AppLocation
    from openlp.core.ui.firsttimeform import FirstTimeForm
    from openlp.core.ui.firsttimewizard import FirstTimePage
    from openlp.plugins.songs.lib.db import Song
    w = FirstTimeForm(Registry().get('main_window')); w.initialize([]); w.set_defaults(); w.show()
    w._download_index(); check('index', w.has_web_access)
    for page, view in ((FirstTimePage.Bibles, w.bibles_tree_widget), (FirstTimePage.Songs, w.songs_list_widget)):
        w.setStartId(page); w.restart(); spin(600)
        def item(name):
            if view is w.songs_list_widget: return view.findItems(name, QtCore.Qt.MatchFlag.MatchExactly)[0]
            return view.findItems(name, QtCore.Qt.MatchFlag.MatchExactly | QtCore.Qt.MatchFlag.MatchRecursive)[0]
        names = ('Riveduta 1927', 'Diodati 1885') if page == FirstTimePage.Bibles else ('Italiano',)
        for name in names:
            i = item(name); r = view.visualItemRect(i)
            QtTest.QTest.mouseClick(view.viewport(), QtCore.Qt.MouseButton.LeftButton, pos=QtCore.QPoint(r.left() + 60, r.center().y())); spin(200)
            check('click on the name of ' + name, (i.checkState(0) if view is w.bibles_tree_widget else i.checkState()) == QtCore.Qt.CheckState.Checked)
        r = view.visualItemRect(i); QtTest.QTest.mouseClick(view.viewport(), QtCore.Qt.MouseButton.LeftButton, pos=QtCore.QPoint(r.left() + 10, r.center().y())); spin(200)
        check('click on the box', (i.checkState(0) if view is w.bibles_tree_widget else i.checkState()) == QtCore.Qt.CheckState.Unchecked)
        QtTest.QTest.mouseClick(view.viewport(), QtCore.Qt.MouseButton.LeftButton, pos=QtCore.QPoint(r.left() + 10, r.center().y())); spin(200)
        check('nothing is selected', not view.selectedItems()); w.grab().save(f'{out}/samples{int(page)}.png')
    w._pre_wizard(); check('size', w.max_progress > 100000, w.max_progress); w._perform_wizard(); w._post_wizard()
    check('finished', w.progress_bar.value() == w.progress_bar.maximum())
    bibles = AppLocation.get_section_data_path('bibles'); check('files', (bibles / 'Riveduta_1927.sqlite').exists() and (bibles / 'Diodati_1885.sqlite').exists())
    w.close()
    manager = Registry().get('plugin_manager').get_plugin_by_name('bibles').manager; manager.reload_bibles()
    check('bibles', {'Riveduta 1927', 'Diodati 1885'} <= set(manager.get_bibles()), list(manager.get_bibles()))
    verses = manager.get_verses('Riveduta 1927', manager.parse_ref('Riveduta 1927', 'Giovanni 3:16')); check('verse', verses and 'Iddio' in verses[0].text, verses and verses[0].text)
    songs = Registry().get('plugin_manager').get_plugin_by_name('songs'); songs.first_time(); spin(500)
    found = {s.title for s in songs.manager.get_all_objects(Song)}; check('songs', 'Tu scendi dalle stelle' in found and 'Fedeli, alla grotta' in found, sorted(found))
boot.run(sys.argv[1], scenario, timeout=120)
