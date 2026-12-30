# flake8: noqa
"""apply.py <repo> <folder for the pictures> [windows, for the real fonts]: the button "Apply" of the settings, with the real pages, and the font of a NDI output"""
import json, sys
sys.path.insert(0, __file__.rsplit('\\', 1)[0].rsplit('/', 1)[0]); import boot; OUT = sys.argv[2]; boot_qpa = sys.argv[3] if len(sys.argv) > 3 else 'offscreen'  # Its fonts are wider than the real ones
def scenario(check, spin, root):
    from PySide6 import QtCore, QtGui, QtWidgets
    from openlp.core.common.i18n import LanguageManager
    from openlp.core.common.registry import Registry
    r = Registry(); s = r.get('settings'); form = r.get('settings_form'); manager = r.get('stream_manager'); step = []
    saved = lambda: json.loads(s.value('core/ndi outputs'))[0]['style']
    def run():
        try:
            tab = form.stream_tab; w = tab.output_widgets[0]
            for i in range(form.setting_list_widget.count()):
                form.setting_list_widget.setCurrentRow(i); spin(30)
                if form.stacked_layout.currentWidget() is tab or tab.isVisible(): break
            check('the page of NDI is open', tab.isVisible()); print('page', tab.size(), tab.minimumSizeHint(), sorted(((x.minimumSizeHint().width(), type(x).__name__, x.objectName(), getattr(x, 'text', str)()[:40]) for x in tab.findChildren(QtWidgets.QWidget) if x.isVisible()), key=lambda a: -a[0])[:14])
            view = tab.parentWidget(); check('nothing is wider than the window', boot_qpa == 'offscreen' or tab.width() <= view.width(), (tab.width(), view.width())); w.place_button.click(); spin(300)
            form.grab().save(f'{OUT}/ndi.png'); print('size', form.size(), 'needs', form.minimumSizeHint())
            old = manager.outputs[0]; font = w.widgets['font']; font.setCurrentFont(QtGui.QFont('Segoe UI')); spin(50)
            styles = [w.widgets['font_style'].itemData(i) for i in range(w.widgets['font_style'].count())]; print(styles); check('the styles of the font', 'Light' in styles and styles[0] == '', styles)
            w.widgets['font_style'].setCurrentIndex(styles.index('Light')); w.widgets['italic'].setChecked(True); spin(200); form.grab().save(f'{OUT}/ndi_light.png')
            check('nothing is saved before', saved().get('font') != 'Segoe UI'); form.apply_button.click(); spin(300)
            check('applied, and the window is open', form.isVisible() and saved()['font'] == 'Segoe UI' and saved()['font_style'] == 'Light', saved()); form.grab().save(f'{OUT}/applied.png')
            check('the output uses it', manager.outputs[0].style['font_style'] == 'Light' and manager.outputs[0].style['font'] == 'Segoe UI', manager.outputs[0].style)
            check('the page still shows it', w is tab.output_widgets[0] and w.widgets['font_style'].currentData() == 'Light' or tab.output_widgets[0].widgets['font_style'].currentData() == 'Light')
            spin(2300); check('it can be pressed again', form.apply_button.isEnabled(), form.apply_button.text())
            tab.output_widgets[0].widgets['size'].setValue(77); form.apply_button.click(); spin(300); check('a second time', saved()['size'] == 77 and manager.outputs[0].style['size'] == 77, saved())
            tab.output_widgets[0].widgets['size'].setValue(33); spin(50)
        finally: form.reject()
    form.setAttribute(QtCore.Qt.WidgetAttribute.WA_DontShowOnScreen); QtCore.QTimer.singleShot(300, run); form.exec(); spin(300)
    check('Cancel keeps what was applied', saved()['size'] == 77 and manager.outputs[0].style['size'] == 77, saved())
    QtCore.QTimer.singleShot(300, lambda: (step.append(form.stream_tab.output_widgets[0].widgets['size'].value()), form.accept())); form.exec(); check('and it is there the next time', step == [77], step)
    check('no error', not manager.outputs[0].error, manager.outputs[0].error)
boot.run(sys.argv[1], scenario, settings={'core/ndi outputs': json.dumps([{'enabled': True, 'name': 'Prova', 'kind': 'text', 'style': {}}]), 'core/display on monitor': True, 'core/language': 'it'}, timeout=60, qpa=boot_qpa)
