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
The :mod:`~openlp.core.widgets.slideeditor` module contains the editor which opens inside the list of the slides, right
where the text is.
"""
from PySide6 import QtCore, QtGui, QtWidgets

from openlp.core.common.i18n import translate
from openlp.core.lib.ui import critical_error_message_box
from openlp.core.ui.icons import UiIcons
from openlp.core.widgets.edits import SpellTextEdit


class SlideTextEdit(SpellTextEdit):
    """
    The text of a slide while it is edited. All the keys belong to the text, even the ones which are shortcuts of the
    live controller, so that typing never changes what is on the screen.
    """
    saved = QtCore.Signal()
    cancelled = QtCore.Signal()
    left = QtCore.Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setTabChangesFocus(True)
        self.setVerticalScrollBarPolicy(QtCore.Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.document().setDocumentMargin(3)

    def event(self, event):
        """
        Keep the shortcuts of the window away
        """
        if event.type() == QtCore.QEvent.Type.ShortcutOverride:
            event.accept()
            return True
        return super().event(event)

    def keyPressEvent(self, event):
        """
        Save with Ctrl+Enter, and leave everything as it was with Escape
        """
        if event.key() == QtCore.Qt.Key.Key_Escape:
            self.cancelled.emit()
        elif event.key() in (QtCore.Qt.Key.Key_Return, QtCore.Qt.Key.Key_Enter) and \
                event.modifiers() & QtCore.Qt.KeyboardModifier.ControlModifier:
            self.saved.emit()
        else:
            super().keyPressEvent(event)

    def focusOutEvent(self, event):
        """
        The user went on with something else in OpenLP. Another program, or the menu of the text, do not count.
        """
        super().focusOutEvent(event)
        if event.reason() not in (QtCore.Qt.FocusReason.ActiveWindowFocusReason,
                                  QtCore.Qt.FocusReason.PopupFocusReason,
                                  QtCore.Qt.FocusReason.MenuBarFocusReason):
            self.left.emit()

    def get_text_height(self):
        """
        Get the height which shows all the lines
        """
        lines = max(self.document().size().height(), 1)
        return int(lines * self.fontMetrics().lineSpacing() + 2 * self.document().documentMargin() +
                   2 * self.frameWidth()) + 4


class SlideEditor(QtWidgets.QFrame):
    """
    The editor which takes the place of a slide in the list
    """
    finished = QtCore.Signal()
    height_changed = QtCore.Signal()

    def __init__(self, text, save, parent=None):
        """
        :param text: The text to edit
        :param save: Called with the new text. Returns an error message, or None when the text has been saved.
        :param parent: The parent widget
        """
        super().__init__(parent)
        self.setObjectName('slide_editor')
        self.setAutoFillBackground(True)
        self.save = save
        self.is_finished = False
        self.text_edit = SlideTextEdit(self)
        self.text_edit.setPlainText(text)
        # Read the text back, as the widget may normalise the line endings
        self.original_text = self.text_edit.toPlainText()
        self.hint_label = QtWidgets.QLabel(self)
        self.hint_label.setObjectName('slide_editor_hint')
        self.hint_label.setWordWrap(True)
        self.hint_label.setText(translate('OpenLP.SlideEditor', 'Ctrl+Enter saves, Esc cancels'))
        self.save_button = self._create_button(UiIcons().save, translate('OpenLP.SlideEditor', 'Save (Ctrl+Enter)'),
                                               self.on_save)
        self.cancel_button = self._create_button(UiIcons().close, translate('OpenLP.SlideEditor', 'Cancel (Esc)'),
                                                 self.on_cancel)
        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.setSpacing(2)
        layout.addWidget(self.text_edit)
        bar = QtWidgets.QHBoxLayout()
        bar.addWidget(self.hint_label, 1)
        bar.addWidget(self.save_button)
        bar.addWidget(self.cancel_button)
        layout.addLayout(bar)
        self.text_edit.textChanged.connect(self.show_all_lines)
        self.text_edit.saved.connect(self.on_save)
        self.text_edit.cancelled.connect(self.on_cancel)
        self.text_edit.left.connect(self.on_left)
        self.setFocusProxy(self.text_edit)

    def _create_button(self, icon, tooltip, triggered):
        """
        Create a small button, which does not take the focus away from the text
        """
        button = QtWidgets.QToolButton(self)
        button.setIcon(icon)
        button.setToolTip(tooltip)
        button.setAccessibleName(tooltip)
        button.setAutoRaise(True)
        button.setFocusPolicy(QtCore.Qt.FocusPolicy.NoFocus)
        button.clicked.connect(triggered)
        return button

    def sizeHint(self):
        """
        The row of the list gets as high as the text needs
        """
        margins = self.layout().contentsMargins()
        width = max(self.hint_label.width(), 100)
        bar_height = max(self.hint_label.heightForWidth(width), self.save_button.sizeHint().height())
        return QtCore.QSize(200, self.text_edit.get_text_height() + bar_height + self.layout().spacing() +
                            margins.top() + margins.bottom())

    def show_all_lines(self):
        """
        Make space for the text. It scrolled while a new line did not fit yet.
        """
        self.height_changed.emit()
        QtCore.QTimer.singleShot(0, self, lambda: self.text_edit.verticalScrollBar().setValue(0))

    def is_modified(self):
        """
        Has the text been changed?
        """
        return self.text_edit.toPlainText() != self.original_text

    def on_save(self):
        """
        Save the text. The editor stays open with the text when that did not work.
        """
        if self.is_finished:
            return
        # Saving fills the list again, this must not come back here
        self.is_finished = True
        error = self.save(self.text_edit.toPlainText()) if self.is_modified() else None
        if error:
            self.is_finished = False
            self.hint_label.setText(error)
            self.hint_label.setProperty('error', True)
            self.hint_label.style().polish(self.hint_label)
            self.height_changed.emit()
            self.text_edit.setFocus()
            return
        self.finished.emit()

    def on_cancel(self):
        """
        Leave the text as it was
        """
        if not self.is_finished:
            self.is_finished = True
            self.finished.emit()

    def on_left(self):
        """
        The user clicked somewhere else: save, but only after the click has reached what it was meant for
        """
        QtCore.QTimer.singleShot(30, self, self._save_after_click)

    def _save_after_click(self):
        """
        Save as soon as the button of the mouse is not pressed any more
        """
        if QtWidgets.QApplication.mouseButtons() != QtCore.Qt.MouseButton.NoButton:
            self.on_left()
        elif not self.text_edit.hasFocus():
            self.on_save()

    def take_state(self):
        """
        Stop editing because the list is filled again

        :return: What is needed to go on editing, or None if there is nothing to keep
        """
        if self.is_finished:
            return None
        self.is_finished = True
        cursor = self.text_edit.textCursor()
        state = {'text': self.original_text, 'save': self.save, 'new_text': self.text_edit.toPlainText(),
                 'position': cursor.position(), 'has_focus': self.text_edit.hasFocus()}
        self.hide()
        return state

    def restore_state(self, state):
        """
        Go on editing after the list has been filled again

        :param state: What :meth:`take_state` returned
        """
        self.text_edit.setPlainText(state['new_text'])
        cursor = self.text_edit.textCursor()
        cursor.setPosition(state['position'])
        self.text_edit.setTextCursor(cursor)
        if not state['has_focus']:
            self.text_edit.clearFocus()


def save_without_editor(state):
    """
    Save the text of an editor whose slide is not in the list any more, so that nothing typed gets lost

    :param state: What :meth:`SlideEditor.take_state` returned
    """
    if state['new_text'] == state['text']:
        return
    error = state['save'](state['new_text'])
    if error:
        QtGui.QGuiApplication.clipboard().setText(state['new_text'])
        critical_error_message_box(message='{error}\n\n{hint}'.format(error=error, hint=translate(
            'OpenLP.SlideEditor', 'Your text has been copied, so that you can paste it.')))
