# flake8: noqa
"""themepictures.py <repo> [folder with themes] [folder for pictures]: damaged pictures of themes are made again without a window, and a changed theme gets a new one"""
import os, shutil, sys; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import boot
themes, out = (sys.argv + [None, None])[2:4]
def scenario(check, spin, root):
    import random
    from pathlib import Path
    from PySide6 import QtGui, QtWidgets
    from openlp.core.common.registry import Registry
    from openlp.core.ui.thememanager import is_damaged_preview
    tm = Registry().get('theme_manager'); app = QtWidgets.QApplication.instance(); path = tm.theme_path; load = lambda n: QtGui.QImage(str(path / f'{n}.png'))
    def wait(f, ms=60000):
        n = 0
        while not f() and n < ms: spin(100); n += 100
        return f()
    if themes:
        for x in Path(themes).iterdir():
            (shutil.copytree if x.is_dir() else shutil.copy)(x, path / x.name, **({'dirs_exist_ok': True} if x.is_dir() else {}))
        tm.load_themes()
    if not themes:
        from openlp.core.lib.theme import Theme
        new = Theme(); new.theme_name = 'Sample'; tm.save_theme(new); tm.load_themes()
    names = tm.get_theme_names(); first = names[0]
    if not themes:
        i = QtGui.QImage(481, 271, QtGui.QImage.Format.Format_RGB888); [i.setPixel(x, y, random.randrange(1 << 24)) for x in range(481) for y in range(271)]; i.save(str(path / f'{first}.png'))
    bad = [n for n in names if is_damaged_preview(load(n))]; print('damaged', bad, 'of', len(names)); check('there is a damaged one', bool(bad))
    shown = []; own = tm.progress_form; before = {w for w in app.topLevelWidgets() if w.isVisible()}
    tm.repair_previews(); check('all of them are made again', wait(lambda: not tm.old_previews and not tm.is_making_previews and not tm.preview_timer.isActive()))
    for n in bad: check('good: ' + n, not is_damaged_preview(load(n)) or not tm.get_theme_data(n).font_main_size, load(n).size()); out and load(n).save(f'{out}/theme_{bad.index(n)}.png')
    check('without a window', own.testAttribute(boot_qt().WidgetAttribute.WA_DontShowOnScreen) and not own.isVisible())
    old = load(first); tm.change_theme(first, font_main_size=80 if tm.get_theme_data(first).font_main_size < 60 else 20); check('a changed theme', wait(lambda: load(first) != old and not load(first).isNull(), 15000))
    out and load(first).save(f'{out}/theme_changed.png')
    from openlp.core.display.screens import ScreenList
    g = ScreenList().current.display_geometry; ratio = g.width() / g.height(); sizes = {load(n).width() / load(n).height() for n in bad}
    check('they have the shape of the screen', all(abs(s - ratio) < .03 for s in sizes), (sizes, ratio))
def boot_qt():
    from PySide6 import QtCore
    return QtCore.Qt
boot.run(sys.argv[1], scenario, {'themes/are previews checked': True}, timeout=100, qpa='windows')
