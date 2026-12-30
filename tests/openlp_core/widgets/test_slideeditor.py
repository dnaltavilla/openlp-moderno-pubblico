# -*- coding: utf-8 -*-

##########################################################################
# OpenLP - Open Source Lyrics Projection                                 #
# ---------------------------------------------------------------------- #
# Copyright (c) 2008 OpenLP Developers                                   #
# ---------------------------------------------------------------------- #
# This program is free software: you can redistribute it and/or modify   #
# it under the terms of the GNU General Public License as published by   #
# the Free Software Foundation, either version 3 of the License, or      #
# (at your option) any later version.                                    #
#                                                                        #
# This program is distributed in the hope that it will be useful,        #
# but WITHOUT ANY WARRANTY; without even the implied warranty of         #
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the          #
# GNU General Public License for more details.                           #
#                                                                        #
# You should have received a copy of the GNU General Public License      #
# along with this program.  If not, see <https://www.gnu.org/licenses/>. #
##########################################################################
"""
Test editing the text of a slide right in the list of the slides, with real key presses and clicks.
"""
from unittest.mock import MagicMock, patch

import pytest
from PySide6 import QtCore, QtGui, QtTest, QtWidgets

from openlp.core.common.registry import Registry
from openlp.core.common.settings import Settings
from openlp.core.lib.serviceitem import ServiceItem
from openlp.core.ui.icons import UiIcons
from openlp.core.widgets.slideeditor import SlideEditor
from openlp.core.widgets.views import ListPreviewWidget

Key = QtCore.Qt.Key
CTRL = QtCore.Qt.KeyboardModifier.ControlModifier


def create_item(edit_id=5, texts=('Uno', 'Due', 'Tre')):
    """A song with some verses"""
    item = ServiceItem(None)
    item.name = 'songs'
    item.edit_id = edit_id
    item.is_text = lambda: True
    item._display_slides = [{'verse': f'V{index + 1}', 'text': text} for index, text in enumerate(texts)]
    return item


@pytest.fixture
def view(qapp, registry: Registry, settings: Settings):
    """The list of the slides, with the second one selected as it is live"""
    UiIcons()
    window = QtWidgets.QWidget()
    window.resize(400, 500)
    widget = ListPreviewWidget(window, 16 / 9)
    widget.resize(400, 400)
    other = QtWidgets.QLineEdit(window)
    other.move(0, 450)
    window.other = other
    window.show()
    window.activateWindow()
    widget.replace_service_item(create_item(), 400, 1)
    yield widget
    widget.stop_editing()
    window.hide()
    window.deleteLater()


def test_save_with_keyboard(view: ListPreviewWidget):
    """The text is typed in the list, and saved with Ctrl+Enter"""
    # GIVEN: The editor in the first row, while the second one is live
    save = MagicMock(return_value=None)
    editor = view.start_editing(0, 'Uno', save)
    assert view.cellWidget(0, 0) is editor
    height = view.rowHeight(0)

    # WHEN: A line is added
    editor.text_edit.moveCursor(QtGui.QTextCursor.MoveOperation.End)
    QtTest.QTest.keyClick(editor.text_edit, Key.Key_Return)
    QtTest.QTest.keyClicks(editor.text_edit, 'altro')

    # THEN: The row grows, the live slide stays selected, and nothing is saved before Ctrl+Enter
    assert view.rowHeight(0) > height
    assert view.current_slide_number() == 1
    save.assert_not_called()
    QtTest.QTest.keyClick(editor.text_edit, Key.Key_Return, CTRL)
    save.assert_called_once_with('Uno\naltro')
    assert view.editor is None
    assert view.cellWidget(0, 0) is None


@pytest.mark.parametrize('end', ['save', 'cancel', 'tab', 'fill'])
def test_live_slide_stays_selected(end: str, view: ListPreviewWidget):
    """However the editor is left, the selected slide is the one on the screen"""
    editor = view.start_editing(2, 'Tre', MagicMock(return_value=None))
    editor.text_edit.setFocus()
    assert editor.text_edit.hasFocus()
    rows = []
    view.currentCellChanged.connect(lambda row, *args: rows.append(row))
    QtTest.QTest.keyClicks(editor.text_edit, 'x')
    if end == 'save':
        QtTest.QTest.keyClick(editor.text_edit, Key.Key_Return, CTRL)
    elif end == 'cancel':
        QtTest.QTest.keyClick(editor.text_edit, Key.Key_Escape)
    elif end == 'tab':
        QtTest.QTest.keyClick(editor.text_edit, Key.Key_Tab)
        QtTest.QTest.qWait(100)
    else:
        view.replace_service_item(create_item(), 400, 1)
    assert view.current_slide_number() == 1
    assert set(rows) <= {-1, 1}


def test_cancel(view: ListPreviewWidget):
    """Escape leaves the text as it was"""
    save = MagicMock()
    editor = view.start_editing(0, 'Uno', save)
    QtTest.QTest.keyClicks(editor.text_edit, 'x')
    QtTest.QTest.keyClick(editor.text_edit, Key.Key_Escape)
    save.assert_not_called()
    assert view.editor is None


def test_not_changed(view: ListPreviewWidget):
    """Nothing is saved when the text is the same"""
    save = MagicMock()
    view.start_editing(0, 'Uno', save).on_save()
    save.assert_not_called()
    assert view.editor is None


def test_error_keeps_text(view: ListPreviewWidget):
    """The editor stays open with the text when it cannot be saved"""
    save = MagicMock(return_value='There are misplaced tags')
    editor = view.start_editing(0, 'Uno', save)
    editor.text_edit.setPlainText('{st}Uno')
    editor.on_save()
    assert view.editor is editor
    assert editor.hint_label.text() == 'There are misplaced tags'
    assert editor.text_edit.toPlainText() == '{st}Uno'
    save.return_value = None
    editor.on_save()
    assert view.editor is None


def test_shortcuts_are_kept_away(view: ListPreviewWidget):
    """Keys which are shortcuts of the live controller are typed, and do not change the screen"""
    triggered = MagicMock()
    for key in ('V', 'Down', 'Esc', 'Space'):
        shortcut = QtGui.QShortcut(QtGui.QKeySequence(key), view.window())
        shortcut.activated.connect(triggered)
    editor = view.start_editing(0, '', MagicMock(return_value=None))
    for key in (Key.Key_V, Key.Key_Space, Key.Key_Down):
        event = QtGui.QKeyEvent(QtCore.QEvent.Type.ShortcutOverride, key, QtCore.Qt.KeyboardModifier.NoModifier)
        event.ignore()
        QtWidgets.QApplication.sendEvent(editor.text_edit, event)
        assert event.isAccepted()
        QtTest.QTest.keyClick(editor.text_edit, key)
    triggered.assert_not_called()


@pytest.mark.parametrize('reason, is_saved', [(QtCore.Qt.FocusReason.MouseFocusReason, True),
                                              (QtCore.Qt.FocusReason.ActiveWindowFocusReason, False),
                                              (QtCore.Qt.FocusReason.PopupFocusReason, False)])
def test_leave(reason, is_saved: bool, view: ListPreviewWidget):
    """Clicking somewhere else saves, but another program or the menu of the text do not"""
    save = MagicMock(return_value=None)
    editor = view.start_editing(0, 'Uno', save)
    editor.text_edit.setPlainText('Nuovo')
    with patch.object(editor.text_edit, 'hasFocus', return_value=False):
        QtWidgets.QApplication.sendEvent(editor.text_edit, QtGui.QFocusEvent(QtCore.QEvent.Type.FocusOut, reason))
        QtTest.QTest.qWait(100)
    assert save.called is is_saved


def test_leave_waits_for_the_click(view: ListPreviewWidget):
    """The list is not filled again between pressing and releasing the button, or the click would get lost"""
    save = MagicMock(return_value=None)
    editor = view.start_editing(0, 'Uno', save)
    editor.text_edit.setPlainText('Nuovo')
    with patch.object(editor.text_edit, 'hasFocus', return_value=False):
        with patch('openlp.core.widgets.slideeditor.QtWidgets.QApplication.mouseButtons',
                   return_value=QtCore.Qt.MouseButton.LeftButton):
            editor.on_left()
            QtTest.QTest.qWait(100)
            save.assert_not_called()
        QtTest.QTest.qWait(100)
    save.assert_called_once_with('Nuovo')


def test_list_is_filled_again(view: ListPreviewWidget):
    """What has been typed stays when the same song is loaded again, for example with its translation"""
    save = MagicMock(return_value=None)
    editor = view.start_editing(0, 'Uno', save)
    editor.text_edit.setPlainText('Uno e mezzo')
    view.replace_service_item(create_item(), 400, 1)
    assert view.editor is not editor
    assert view.editor.text_edit.toPlainText() == 'Uno e mezzo'
    save.assert_not_called()
    view.editor.on_save()
    save.assert_called_once_with('Uno e mezzo')


@pytest.mark.parametrize('error', [None, 'Error'])
def test_another_item(error, view: ListPreviewWidget):
    """What has been typed is saved when something else goes live, or copied when that does not work"""
    save = MagicMock(return_value=error)
    view.start_editing(0, 'Uno', save).text_edit.setPlainText('Nuovo')
    with patch('openlp.core.widgets.slideeditor.critical_error_message_box') as mocked_box, \
            patch('openlp.core.widgets.slideeditor.QtGui.QGuiApplication.clipboard') as mocked_clipboard:
        view.replace_service_item(create_item(6), 400, 0)
        assert view.editor is None
        QtTest.QTest.qWait(50)
    save.assert_called_once_with('Nuovo')
    assert mocked_box.called is bool(error)
    assert mocked_clipboard.return_value.setText.called is bool(error)


def test_right_click_keeps_selection(view: ListPreviewWidget):
    """The slide which is live stays selected, as "next" starts from there"""
    position = view.visualItemRect(view.item(2, 0)).center()
    QtTest.QTest.mouseClick(view.viewport(), QtCore.Qt.MouseButton.RightButton, pos=position)
    assert view.current_slide_number() == 1
    QtTest.QTest.mouseClick(view.viewport(), QtCore.Qt.MouseButton.LeftButton, pos=position)
    assert view.current_slide_number() == 2


def test_buttons_do_not_take_focus(qapp, registry: Registry, settings: Settings):
    """The buttons of the editor save or cancel once"""
    UiIcons()
    save = MagicMock(return_value=None)
    editor = SlideEditor('Uno', save)
    editor.text_edit.setPlainText('Due')
    assert editor.save_button.focusPolicy() == QtCore.Qt.FocusPolicy.NoFocus
    editor.save_button.click()
    editor.save_button.click()
    editor.on_left()
    save.assert_called_once_with('Due')
