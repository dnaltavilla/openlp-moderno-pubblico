"""
Test the menu with what does not fit into a toolbar
"""
from unittest.mock import MagicMock

import pytest
from PySide6 import QtCore, QtGui, QtWidgets

from openlp.core.widgets.toolbar import OpenLPToolbar


@pytest.fixture
def toolbar(settings, qtbot):
    parent = QtWidgets.QWidget()
    qtbot.addWidget(parent)
    bar = OpenLPToolbar(parent)
    bar.resize(30, 30)
    parent.resize(300, 100)
    parent.show()
    yield bar


def add_button(toolbar, name, **kwargs):
    button = QtWidgets.QToolButton(toolbar)
    button.setObjectName(name)
    button.setText(kwargs.get('text', ''))
    if 'mode' in kwargs:
        button.setPopupMode(kwargs['mode'])
        button.setMenu(QtWidgets.QMenu(button))
    toolbar.add_toolbar_widget(button)
    return button


def fill(toolbar):
    """
    Fill the menu as if nothing had a place in the toolbar
    """
    QtWidgets.QApplication.processEvents()
    for action in toolbar.actions():
        if action.isVisible():
            toolbar.widgetForAction(action).hide()
    toolbar.fill_more_menu()
    return [action for action in toolbar.more_menu.actions() if not action.isSeparator()]


def test_an_action_without_text_gets_the_name_of_its_tooltip(toolbar):
    """Test that nothing is only an icon in the menu"""
    slot = MagicMock()
    icon = QtGui.QIcon(QtGui.QPixmap(16, 16))
    toolbar.add_toolbar_action('one', icon=icon, tooltip='Do the first.', triggers=slot)
    toolbar.add_toolbar_action('two', icon=icon, text='Second', tooltip='Do the second.')
    entries = fill(toolbar)
    assert [entry.text() for entry in entries] == ['Do the first', 'Second']
    entries[0].trigger()
    slot.assert_called_once()


def test_buttons_with_a_menu(toolbar):
    """Test that a button with a menu is there, and what it does by itself too"""
    mode = QtWidgets.QToolButton.ToolButtonPopupMode
    only_menu = add_button(toolbar, 'only_menu', text='Go To', mode=mode.InstantPopup)
    both = add_button(toolbar, 'both', text='Translation', mode=mode.MenuButtonPopup)
    both.setAccessibleName('Show Translation')
    clicked = MagicMock()
    both.clicked.connect(clicked)
    entries = fill(toolbar)
    assert [entry.text() for entry in entries] == ['Go To', 'Show Translation', 'Translation']
    assert entries[0].menu() is only_menu.menu() and entries[2].menu() is both.menu()
    entries[1].trigger()
    clicked.assert_called_once()


def test_what_is_hidden_on_purpose_is_not_there(toolbar):
    """Test that the menu only has what the toolbar would show"""
    add_button(toolbar, 'shown', text='Shown')
    add_button(toolbar, 'hidden', text='Hidden')
    toolbar.set_widget_visible('hidden', False)
    assert [entry.text() for entry in fill(toolbar)] == ['Shown']


def test_choices_and_values(toolbar):
    """Test that a combo box and a spin box can be used from the menu"""
    combo_box = QtWidgets.QComboBox(toolbar)
    combo_box.addItems(['Blue', 'Red & White'])
    combo_box.setToolTip('Theme.')
    spin_box = QtWidgets.QSpinBox(toolbar)
    spin_box.setToolTip('Seconds.')
    activated = MagicMock()
    combo_box.activated.connect(activated)
    toolbar.add_toolbar_widget(combo_box)
    toolbar.add_toolbar_widget(spin_box)
    choices, seconds = fill(toolbar)
    assert choices.text() == 'Theme'
    choices.menu().actions()[1].trigger()
    assert combo_box.currentText() == 'Red & White'
    activated.assert_called_once_with(1)
    seconds.defaultWidget().findChild(QtWidgets.QSpinBox).setValue(12)
    assert spin_box.value() == 12


def test_the_button_works_when_only_widgets_do_not_fit(toolbar, qtbot):
    """Test that Qt cannot disable the button because it does not know how to show the widgets"""
    add_button(toolbar, 'one', text='First')
    add_button(toolbar, 'two', text='Second')
    toolbar.show()
    toolbar.resize(31, 30)
    QtWidgets.QApplication.processEvents()
    assert toolbar.more_button.isVisible() and toolbar.more_button.isEnabled()
    seen = []

    def look():
        popup = QtWidgets.QApplication.activePopupWidget()
        seen.extend(action.text() for action in popup.actions() if popup)
        popup.close()
    QtCore.QTimer.singleShot(200, look)
    qtbot.mouseClick(toolbar.more_button, QtCore.Qt.MouseButton.LeftButton)
    qtbot.waitUntil(lambda: bool(seen), timeout=2000)
    assert 'Second' in seen
