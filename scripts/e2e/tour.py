# flake8: noqa
"""tour.py <repo> [folder for pictures]: the tour opens by itself, every page points at something which is there, and every button opens its window"""
import os, sys; os.environ.setdefault('QT_QPA_FONTDIR', 'C:/Windows/Fonts'); sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import boot; out = sys.argv[2] if len(sys.argv) > 2 else None
def scenario(check, spin, root):
    from PySide6 import QtCore, QtGui, QtWidgets
    from openlp.core.common.registry import Registry
    from openlp.core.ui.tourform import show_tour_when_ready
    from openlp.core.lib.verseorder import get_parts
    from openlp.core.widgets.tourscene import SCENES
    r = Registry(); mw = r.get('main_window'); mw.resize(1300, 800); spin(300); form = r.get('tour_form'); check('opens by itself', form is not None and form.isVisible())
    if form is None: return
    check('the main window can be used', not form.isModal() and QtWidgets.QApplication.activeModalWidget() is None)
    for i, step in enumerate(form.steps):
        spin(300); rect = form.get_target(); check(f'page {i + 1}: {step.title}', form.title_label.text() == step.title and (rect is not None) == bool(step.targets) and form.highlight.isVisible() == bool(step.targets), (rect, step.targets))
        if rect: g = QtCore.QRect(mw.mapToGlobal(rect.topLeft()), rect.size()); check('   it is not covered', not g.intersects(form.frameGeometry()), (g, form.frameGeometry()))
        bar = form.scroll_area.verticalScrollBar(); check('   the text has its place', bar.maximum() == 0 and form.scroll_area.horizontalScrollBar().maximum() == 0, bar.maximum())
        if out:
            image = mw.grab(); p = QtGui.QPainter(image); p.drawPixmap(mw.mapFromGlobal(form.pos()), form.grab()); p.end(); image.save(f'{out}/tour{i + 1:02}.png')
        if step.action:
            before = set(map(id, (w for w in QtWidgets.QApplication.topLevelWidgets() if w.isVisible()))); docks = [d for d in mw.findChildren(QtWidgets.QDockWidget) if d.isVisible()]; seen = []
            def look():
                m = QtWidgets.QApplication.activeModalWidget(); new = [w for w in QtWidgets.QApplication.topLevelWidgets() if w.isVisible() and id(w) not in before and w.windowTitle()]
                seen.extend(w.windowTitle() for w in new); seen.extend(d.windowTitle() for d in mw.findChildren(QtWidgets.QDockWidget) if d.isVisible() and d not in docks)
                if m: m.reject()
                else: [w.close() for w in new]
            QtCore.QTimer.singleShot(1200, look); form.action_button.click(); spin(1500); check('   its button opens something', bool(seen), seen); print('    ', seen[:2])
        if step.task:
            check('   not done yet', '<br>' + step.task in form.task_label.text() and i not in form.done_steps, form.task_label.text())
            if step.needs_song and r.get('preview_controller').service_item is None: form.example_button.click(); spin(700); check('   an example song', r.get('preview_controller').service_item.title.startswith(('Example', 'Esempio')) and r.get('songs').list_view.count() == 0); check('   opening it is not enough', i not in form.done_steps)
            live, preview = r.get('live_controller'), r.get('preview_controller'); st = r.get('settings'); old = step.setting and st.value(step.setting)
            if step.scene == 'live': preview.on_go_live()
            elif step.scene == 'next': live.on_slide_selected_next()
            elif step.scene == 'edit':
                live.on_edit_verse(); spin(200); editor = live.preview_widget.findChild(QtWidgets.QPlainTextEdit) or live.preview_widget.findChild(QtWidgets.QTextEdit); editor.setPlainText('Altre parole'); live.preview_widget.finish_editing()
            elif step.scene == 'order': order = [(p.verse, n) for n, p in enumerate(get_parts(live.service_item.slides))]; live.on_verse_order_changed(order[1:] + order[:1])
            elif step.scene == 'lines': live.set_text_parts('themes/lines per slide', 2); spin(300); check('   two lines', any(s.get('parts') == 2 for s in live.service_item.display_slides), live.service_item.display_slides)
            elif step.scene == 'output': live.projector_action.trigger()
            spin(900); check('   it notices that it is done', i in form.done_steps and form.example_button.isHidden(), (form.first_value, step.watch()))
            if out and step.scene == 'lines': form.grab().save(f'{out}/tour_done.png')
        form.next_button.click()
        if step.setting: spin(300); check('   the setting comes back', st.value(step.setting) == old, st.value(step.setting))
    check('it closes at the end', not form.isVisible() and not form.highlight.isVisible()); show_tour_when_ready(); check('and does not come back', not form.isVisible()); mw.tour_item.trigger(); check('but it is in the help menu', form.isVisible() and form.index == 0); form.close()
from PySide6 import QtCore, QtGui
sys.path.insert(0, sys.argv[1]); import openlp.core.ui.style as style
_old = style.set_default_theme; style.is_system_darkmode = lambda: 'TOUR_DARK' in os.environ
def _set(app):
    # The translation, compiled with lrelease, can be given to look at the pages in that language
    _old(app); app.setFont(QtGui.QFont('Segoe UI', 9)); app.tour_translator = QtCore.QTranslator()
    if 'TOUR_QM' in os.environ and app.tour_translator.load(os.environ['TOUR_QM']): app.installTranslator(app.tour_translator)
style.set_default_theme = _set
boot.run(sys.argv[1], scenario, {'core/tour version': 0, 'core/display on monitor': True}, timeout=100)
