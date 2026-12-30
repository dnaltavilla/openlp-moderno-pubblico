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
Test the windows which stay open next to the main window
"""
import json
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from PySide6 import QtCore, QtWidgets

from openlp.core.common.registry import Registry
from openlp.core.common.settings import Settings
from openlp.core.ui.editorwindow import EditorWindow, exec_next_to_main_window

BUTTON = QtWidgets.QMessageBox.StandardButton


class NoteEditor(EditorWindow):
    """A small editor with just a text"""
    draft_section = 'notes'

    def __init__(self):
        super().__init__()
        self.edit = QtWidgets.QLineEdit(self)

    def get_state(self):
        return {'text': self.edit.text()}

    def restore_state(self, state):
        self.edit.setText(state['text'])


@pytest.fixture()
def editor(registry: Registry, settings: Settings, temp_folder: str, qapp):
    registry.register('main_window', QtWidgets.QMainWindow())
    with patch('openlp.core.ui.editorwindow.AppLocation.get_section_data_path') as mocked_path:
        mocked_path.return_value = Path(temp_folder)
        window = NoteEditor()
        yield window
        window.saved_state = None
        window.close()


def test_does_not_block(editor: NoteEditor):
    """The main window can be used while the editor is open"""
    editor.open_editor()
    assert editor.isVisible()
    assert editor.parent() is None
    assert editor.windowModality() == QtCore.Qt.WindowModality.NonModal
    assert QtWidgets.QApplication.activeModalWidget() is None


def test_saved(editor: NoteEditor):
    """The callback is only called when the user saves, and the draft is removed"""
    on_saved = MagicMock()
    editor.open_editor(on_saved)
    editor.edit.setText('Ciao')
    editor.save_draft()
    assert json.loads(editor.draft_path.read_text(encoding='utf-8')) == {'text': 'Ciao'}
    editor.accept()
    on_saved.assert_called_once_with()
    assert not editor.draft_path.exists()
    assert not editor.draft_timer.isActive()


@pytest.mark.parametrize('answer, is_open', [(BUTTON.Cancel, True), (BUTTON.Discard, False)])
def test_close_with_changes(answer: BUTTON, is_open: bool, editor: NoteEditor):
    """What has been written is not lost without a confirmation"""
    on_saved = MagicMock()
    editor.open_editor(on_saved)
    editor.edit.setText('Ciao')
    editor.save_draft()
    with patch('openlp.core.ui.editorwindow.QtWidgets.QMessageBox.question', return_value=answer):
        assert editor.try_close() is not is_open
    assert editor.isVisible() is is_open
    assert editor.draft_path.exists() is is_open
    on_saved.assert_not_called()


def test_close_without_changes(editor: NoteEditor):
    """Nothing is asked when nothing changed, and no draft is written"""
    editor.open_editor()
    editor.save_draft()
    assert not editor.draft_path.exists()
    with patch('openlp.core.ui.editorwindow.QtWidgets.QMessageBox.question') as mocked_question:
        assert editor.try_close() is True
    mocked_question.assert_not_called()


def test_can_open(editor: NoteEditor):
    """Something else can only be loaded when nothing gets lost"""
    assert editor.can_open() is True
    editor.open_editor()
    editor.edit.setText('Ciao')
    with patch('openlp.core.ui.editorwindow.QtWidgets.QMessageBox.information') as mocked_information:
        assert editor.can_open() is False
    mocked_information.assert_called_once()
    assert editor.isVisible()
    editor.edit.setText('')
    assert editor.can_open() is True
    assert not editor.isVisible()


def test_recover(editor: NoteEditor):
    """A draft is something unsaved, also when nothing else is written"""
    editor.open_editor(state={'text': 'Ciao'})
    assert editor.edit.text() == 'Ciao'
    assert editor.is_modified() is True


@pytest.mark.parametrize('content', ['', '{', '[]', '"text"'])
def test_damaged_draft(content: str, editor: NoteEditor):
    """A draft which cannot be read is ignored"""
    assert editor.load_draft() is None
    editor.draft_path.write_text(content, encoding='utf-8')
    assert editor.load_draft() is None


def test_exec_next_to_main_window(registry: Registry, qapp):
    """The dialog is waited for without being modal, and it is closed together with OpenLP"""
    dialog = QtWidgets.QDialog()
    seen = []

    def close():
        seen.append((dialog.isVisible(), QtWidgets.QApplication.activeModalWidget()))
        seen.append(registry.execute('editors_close'))
    QtCore.QTimer.singleShot(0, close)
    assert exec_next_to_main_window(dialog) == QtWidgets.QDialog.DialogCode.Rejected
    assert seen == [(True, None), [True]]
    assert registry.execute('editors_close') == []
