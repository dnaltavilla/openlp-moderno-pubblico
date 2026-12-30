# flake8: noqa
"""panels.py <repo>: the panels, how wide they are the first time, and the ones which listen"""
import os, sys; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import boot
def scenario(check, spin, root):
    from PySide6 import QtCore, QtWidgets
    from openlp.core.common.registry import Registry
    r = Registry(); mw = r.get('main_window'); songs = r.get('songs'); docks = mw.listening_docks; Area = QtCore.Qt.DockWidgetArea
    check('nothing made before it is used', not any(d.widget() or d.isVisible() for d in docks.values()))
    area = mw.screen().availableGeometry(); check('first size', abs(mw.width() - area.width() * .85) < 3 or mw.width() == mw.minimumSizeHint().width(), (mw.size(), area)); mw.resize(1400, 800); spin(300); mw.has_default_layout = True; mw.show(); mw.resize(1400, 800); spin(200); check('first widths', (mw.media_manager_dock.width(), mw.service_manager_dock.width()) == (300, 300), (mw.media_manager_dock.width(), mw.service_manager_dock.width()))
    form = songs.on_listen_click(); spin(200); dock = docks['songs']
    check('it is in the window', dock.isVisible() and not dock.isFloating() and mw.dockWidgetArea(dock) == Area.RightDockWidgetArea and dock in mw.tabifiedDockWidgets(mw.theme_manager_dock))
    check('fits into the panel', not form.scroll_area.horizontalScrollBar().isVisible(), (dock.width(), form.minimumSizeHint().width()))
    dock.titleBarWidget().float_button.click(); spin(200); check('detached', dock.isFloating())
    dock.move(321, 123); dock.resize(420, 500); spin(200); state = mw.saveState(); dock.titleBarWidget().float_button.click(); spin(200); check('back in the window', not dock.isFloating())
    mw.restoreState(state); spin(200); check('where it was', dock.isFloating() and dock.isVisible() and abs(dock.x() - 321) < 12, dock.geometry())
    mw.addDockWidget(Area.LeftDockWidgetArea, dock); dock.setFloating(False); spin(100); state = mw.saveState()
    form.worker = type('W', (), {'stop': lambda self: None})(); dock.titleBarWidget().close_button.click(); spin(100); check('closing stops the microphone', dock.isHidden() and not form.is_running)
    check('the same one again', songs.on_listen_click() is form and form.isVisible() and mw.dockWidgetArea(dock) == Area.LeftDockWidgetArea)
    docks['bibles'].show(); mw.fill_listening_docks(); spin(200); check('open the last time', docks['bibles'].widget() is not None and r.get('bibles').listening_form.isVisible())
    # From the menu of the panels: every one has a name, and it opens with its content also when it was never used
    import shiboken6; action = docks['bibles'].toggleViewAction(); menu = mw.createPopupMenu(); names = [x.text() for x in menu.actions() if x.isVisible() and not x.isSeparator()]; check('no line without a name', all(names) and {'Song Listening', 'Bible Listening'} <= set(names), names)
    docks['bibles'].close(); spin(50); songs_form = docks['songs'].widget(); docks['songs'].close(); docks['songs'].setWidget(None); songs.listening_form = None; docks['songs'].toggleViewAction().trigger(); spin(200); check('from the menu it is not empty', docks['songs'].isVisible() and docks['songs'].widget() is not None)
    for _ in range(3): action.trigger(); spin(100)
    check('again and again', docks['bibles'].isVisible() and r.get('bibles').listening_form.isVisible()); widths = []
    for d in docks.values(): d.setFloating(False); mw.addDockWidget(Area.RightDockWidgetArea, d); d.show()
    for width in (260, 460, 320): mw.resizeDocks([docks['bibles']], [width], QtCore.Qt.Orientation.Horizontal); spin(150); widths.append(docks['bibles'].width())
    check('it can be made wider and narrower', max(widths) - min(widths) > 100 and abs(widths[1] - 460) < 10, widths)
    r.get('settings').setValue('songs/listening offered', False); mw.createPopupMenu(); check('not in the menu when it is not used', not docks['songs'].toggleViewAction().isVisible()); r.get('settings').setValue('songs/listening offered', True)
    F = QtWidgets.QDockWidget.DockWidgetFeature; mw.set_lock_panel(True); check('locked like the others, but it can be closed', all(d.features() == F.DockWidgetClosable for d in docks.values())); mw.set_lock_panel(False); check('and free again', all(d.features() & F.DockWidgetMovable for d in docks.values()))
    docks['songs'].hide(); mw.set_lock_panel(True); spin(50); title = mw.theme_manager_dock.titleBarWidget(); check('locked', title.close_button.isHidden() and title.float_button.isHidden() and not docks['bibles'].titleBarWidget().close_button.isHidden())
    mw.set_lock_panel(False); spin(50); check('unlocked', not title.close_button.isHidden())
boot.run(sys.argv[1], scenario, {'core/display on monitor': True, 'user interface/lock panel': False}, timeout=60)
