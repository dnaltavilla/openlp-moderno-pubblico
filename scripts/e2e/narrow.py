# flake8: noqa
"""narrow.py <repo> [folder for pictures]: the panel which listens fits into every width without losing anything, and it does not look like a part of the panel above"""
import os, sys; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import boot
out = sys.argv[2] if len(sys.argv) > 2 else None
def scenario(check, spin, root):
    from PySide6 import QtCore, QtWidgets
    from openlp.core.common.registry import Registry
    from openlp.core.widgets.fitting import FittingButton
    r = Registry(); mw = r.get('main_window'); docks = mw.listening_docks; mw.resize(1300, 900); mw.show(); spin(300)
    form = r.get('bibles').on_listen_click(); r.get('songs').on_listen_click(); spin(200); right = QtCore.Qt.DockWidgetArea.RightDockWidgetArea
    mw.tabifyDockWidget(mw.service_manager_dock, mw.theme_manager_dock); mw.addDockWidget(right, docks['bibles']); mw.tabifyDockWidget(docks['bibles'], docks['songs']); docks['bibles'].raise_(); mw.theme_manager_dock.raise_(); spin(300)
    boxes = (form.prepare_check_box, form.add_check_box, form.context_check_box); buttons = form.findChildren(FittingButton)
    for width in (420, 300, 240, 190, 150):
        mw.resizeDocks([docks['bibles']], [width], QtCore.Qt.Orientation.Horizontal); mw.resizeDocks([mw.theme_manager_dock, docks['bibles']], [330, 470], QtCore.Qt.Orientation.Vertical); spin(400)
        print('  asked', width, 'is', docks['bibles'].width(), 'form', form.width(), form.height())
        bars = [b for b in mw.findChildren(QtWidgets.QTabBar, options=QtCore.Qt.FindChildOption.FindDirectChildrenOnly) if b.isVisible()]; print('  ', [(b.geometry().getRect(), [b.tabText(i) for i in range(b.count())]) for b in bars])
        check(f'{width}: one row of tabs for every place', not any(a is not b and a.geometry().intersects(b.geometry()) for a in bars for b in bars))
        if out: mw.grab(QtCore.QRect(mw.width() - max(width, docks['bibles'].width()) - 12, 0, max(width, docks['bibles'].width()) + 12, mw.height())).save(f'{out}/narrow_{width}.png')
        inside = form.scroll_area.widget(); check(f'{width}: nothing is wider', inside.width() <= form.scroll_area.viewport().width(), (inside.width(), form.scroll_area.viewport().width()))
        check(f'{width}: cut words are in the tool tip', all(b.toolTip() or b._get_text_width(b.text()) <= b._get_room() for b in buttons if b.isVisible()))
        check(f'{width}: the buttons are there', all(form.rect().contains(QtCore.QRect(b.mapTo(form, QtCore.QPoint(0, 0)), b.size())) for b in (form.preview_button, form.service_button, form.live_button)))
    from PySide6 import QtGui
    form.options_button.click(); spin(200); popup = form.options_panel; check('options open in the panel', popup.isVisible() and popup.window() is form.window() and popup.width() <= form.scroll_area.viewport().width() and form.scroll_area.verticalScrollBar().value() == 0, popup.geometry()); docks['bibles'].grab().save(f'{out or root}/panel.png'); popup.grab().save(f'{out or root}/options.png')
    check('all of the words', all(b.height() >= b.heightForWidth(b.width()) for b in boxes), [(b.height(), b.heightForWidth(b.width())) for b in boxes])
    for combo in (form.device_combo_box, form.language_combo_box):
        old = combo.currentIndex(); app = QtWidgets.QApplication.instance()
        for step in (-120, 120): app.sendEvent(combo, QtGui.QWheelEvent(QtCore.QPointF(5, 5), QtCore.QPointF(combo.mapToGlobal(QtCore.QPoint(5, 5))), QtCore.QPoint(), QtCore.QPoint(0, step), QtCore.Qt.MouseButton.NoButton, QtCore.Qt.KeyboardModifier.NoModifier, QtCore.Qt.ScrollPhase.NoScrollPhase, False)); check('the wheel changes nothing', combo.currentIndex() == old and not combo.view().isVisible())
    box = boxes[1]; was = box.isChecked(); from PySide6.QtTest import QTest; QTest.mouseClick(box, QtCore.Qt.MouseButton.LeftButton, pos=QtCore.QPoint(box.width() - 12, box.height() - 4)); check('the last line can be clicked', box.isChecked() != was)
    form.options_button.click(); check('the same button closes them', popup.isHidden() and not form.options_button.isChecked()); title = lambda n: docks[n].titleBarWidget().title_label.is_shown(); check('the title is there once', not title('bibles') and not title('songs'))
    docks['songs'].close(); spin(100); check('alone it has its title', title('bibles'))
    from openlp.core.ui.pluginform import PluginForm
    plugins = PluginForm(mw); plugins.select('bibles'); check('can be hidden', plugins.features_layout.count() == 1 and plugins.features_layout.itemAt(0).widget().isChecked()); plugins.show(); spin(100); plugins.grab().save(f'{out or root}/plugins.png')
    plugins.features_layout.itemAt(0).widget().click(); spin(100); action = r.get('bibles').toolbar.actions_map['listen_action']; check('hidden', docks['bibles'].isHidden() and not action.isVisible() and r.get('songs').toolbar.actions_map['listen_action'].isVisible())
    plugins.features_layout.itemAt(0).widget().click(); check('back', action.isVisible()); plugins.select('alerts'); check('nothing to hide', not plugins.features_widget.isVisible()); plugins.close()
    check('tabs above', mw.tabPosition(right) == QtWidgets.QTabWidget.TabPosition.North)
boot.run(sys.argv[1], scenario, {'core/display on monitor': True, 'core/language': 'it', 'user interface/lock panel': False}, timeout=60)
