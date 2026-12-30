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
The base of the windows where songs and custom slides are written. They stay open next to the main window, so that the
service can go on in the meantime, and what is being written is saved as a draft in case OpenLP is interrupted.
"""
import json
import logging

from PySide6 import QtCore, QtWidgets

from openlp.core.common.applocation import AppLocation
from openlp.core.common.i18n import translate
from openlp.core.common.registry import Registry

log = logging.getLogger(__name__)

# How often the draft is saved, in milliseconds
DRAFT_INTERVAL = 5000


def exec_next_to_main_window(dialog):
    """
    Show a dialog and wait for it, while the main window can still be used

    :param dialog: The dialog
    :return: The result of the dialog
    """
    def close_dialog():
        """Close the dialog because OpenLP is being closed"""
        dialog.activateWindow()
        dialog.reject()
        return not dialog.isVisible()

    loop = QtCore.QEventLoop()
    dialog.finished.connect(loop.quit)
    dialog.setModal(False)
    Registry().register_function('editors_close', close_dialog)
    try:
        dialog.show()
        dialog.activateWindow()
        loop.exec()
    finally:
        Registry().remove_function('editors_close', close_dialog)
    return dialog.result()


class EditorWindow(QtWidgets.QDialog):
    """
    A window which does not block the main window. The classes which use it say what is in the window with
    ``get_state``, and restore it with ``restore_state``.
    """
    # The section of the data folder where the draft is
    draft_section = ''

    def __init__(self):
        """
        The window has no parent: it would always cover the main window, and the dialogs which belong to it would block
        the main window as well.
        """
        super().__init__(None, QtCore.Qt.WindowType.WindowSystemMenuHint | QtCore.Qt.WindowType.WindowTitleHint |
                         QtCore.Qt.WindowType.WindowMinimizeButtonHint |
                         QtCore.Qt.WindowType.WindowCloseButtonHint)
        self.on_saved = None
        self.saved_state = None
        self.last_draft = None
        self.draft_timer = QtCore.QTimer(self)
        self.draft_timer.setInterval(DRAFT_INTERVAL)
        self.draft_timer.timeout.connect(self.save_draft)
        Registry().register_function('editors_close', self.try_close)

    def get_state(self):
        """
        Get what is written in the window, as something which can be saved as JSON
        """
        raise NotImplementedError()

    def restore_state(self, state):
        """
        Fill the window with a state

        :param state: What ``get_state`` returned
        """
        raise NotImplementedError()

    def close_inner_dialog(self):
        """
        Close the dialog which is open in front of this window, if there is one
        """

    @property
    def draft_path(self):
        """
        The file with the draft
        """
        return AppLocation.get_section_data_path(self.draft_section) / 'draft.json'

    def is_modified(self):
        """
        Is there something which has not been saved?
        """
        return self.isVisible() and self.saved_state is not None and self.get_state() != self.saved_state

    def bring_to_front(self):
        """
        Show the window in front of the others
        """
        if self.isMinimized():
            self.showNormal()
        self.raise_()
        self.activateWindow()

    def can_open(self):
        """
        Check that nothing gets lost by loading something else in this window

        :return: False when there is something which has not been saved. The window is shown to the user.
        """
        if not self.isVisible():
            return True
        if self.is_modified():
            self.bring_to_front()
            QtWidgets.QMessageBox.information(
                self, self.windowTitle(),
                translate('OpenLP.EditorWindow', 'Save or close what you are writing here before you open something '
                          'else.'))
            return False
        self.done(QtWidgets.QDialog.DialogCode.Rejected)
        return True

    def open_editor(self, on_saved=None, state=None):
        """
        Show the window, once the thing to edit has been loaded

        :param on_saved: Called without arguments when the user has saved and closed the window
        :param state: A draft to continue
        """
        self.on_saved = on_saved
        self.saved_state = self.get_state()
        self.last_draft = None
        if state:
            self.restore_state(state)
        main_window = Registry().get('main_window')
        if isinstance(main_window, QtWidgets.QWidget):
            self.setStyleSheet(main_window.styleSheet())
        self.draft_timer.start()
        self.show()
        self.bring_to_front()

    def save_draft(self):
        """
        Save what has been written so far, if it changed
        """
        if not self.is_modified():
            return
        state = self.get_state()
        if state == self.last_draft:
            return
        try:
            path = self.draft_path
            temporary_path = path.with_suffix('.tmp')
            temporary_path.write_text(json.dumps(state), encoding='utf-8')
            temporary_path.replace(path)
            self.last_draft = state
        except OSError:
            log.exception('Unable to save the draft')

    def load_draft(self):
        """
        Get the draft which was left by an interrupted session

        :return: The state, or None
        """
        try:
            state = json.loads(self.draft_path.read_text(encoding='utf-8'))
        except FileNotFoundError:
            return None
        except (OSError, ValueError):
            log.exception('Unable to read the draft')
            return None
        return state if isinstance(state, dict) else None

    def remove_draft(self):
        """
        The draft is not needed any more
        """
        try:
            self.draft_path.unlink(missing_ok=True)
        except OSError:
            log.exception('Unable to remove the draft')

    def ask_to_recover(self, title):
        """
        Ask the user what to do with a draft

        :param title: What the draft is about
        :return: True to continue it, False if it has been thrown away
        """
        button = QtWidgets.QMessageBox.StandardButton
        answer = QtWidgets.QMessageBox.question(
            Registry().get('main_window'), translate('OpenLP.EditorWindow', 'Recover the unsaved text?'),
            translate('OpenLP.EditorWindow', 'OpenLP was closed while you were writing "{title}". Do you want to '
                      'recover it?').format(title=title),
            button.Yes | button.Discard, button.Yes)
        if answer != button.Yes:
            self.remove_draft()
        return answer == button.Yes

    def try_close(self):
        """
        Close the window because OpenLP is being closed

        :return: False when the user wants to keep it open
        """
        if self.isVisible():
            self.bring_to_front()
            self.reject()
        return not self.isVisible()

    def reject(self):
        """
        Close the window without saving, asking for a confirmation if there are changes
        """
        if self.is_modified():
            button = QtWidgets.QMessageBox.StandardButton
            answer = QtWidgets.QMessageBox.question(
                self, translate('OpenLP.EditorWindow', 'Discard changes?'),
                translate('OpenLP.EditorWindow', 'What you have written has not been saved. Do you want to discard '
                          'the changes?'), button.Discard | button.Cancel, button.Cancel)
            if answer != button.Discard:
                return
        self.close_inner_dialog()
        super().reject()

    def done(self, result):
        """
        The window is closed, with or without saving
        """
        was_open = self.saved_state is not None
        self.draft_timer.stop()
        self.saved_state = None
        super().done(result)
        if was_open:
            self.remove_draft()
        on_saved, self.on_saved = self.on_saved, None
        if on_saved and result == QtWidgets.QDialog.DialogCode.Accepted:
            on_saved()
