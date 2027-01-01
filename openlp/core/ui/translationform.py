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
The window to correct a translation by hand
"""
from functools import partial

from PySide6 import QtCore, QtGui, QtWidgets

from openlp.core.common.i18n import translate
from openlp.core.common.mixins import RegistryProperties
from openlp.core.common.registry import Registry
from openlp.core.lib.translation import get_key, get_language_name
from openlp.core.ui.icons import UiIcons
from openlp.core.widgets.dialogs import fit_to_screen


# What Shift+Enter writes, which is not a new paragraph
LINE_SEPARATOR = '\u2028'


class TranslationForm(QtWidgets.QDialog, RegistryProperties):
    """
    Shows every slide next to its translation. The main window can be used in the meantime.
    """
    # The translations have changed
    saved = QtCore.Signal()

    def __init__(self, slides, language, parent=None):
        """
        :param slides: The lines of every slide
        :param language: The code of the language
        :param parent: The parent window
        """
        super().__init__(parent, QtCore.Qt.WindowType.WindowSystemMenuHint | QtCore.Qt.WindowType.WindowTitleHint |
                         QtCore.Qt.WindowType.WindowCloseButtonHint)
        self.setAttribute(QtCore.Qt.WidgetAttribute.WA_DeleteOnClose)
        self.manager = Registry().get('translation_manager')
        self.slides = slides
        self.language = language
        self.setWindowTitle(translate('OpenLP.TranslationForm', 'Correct the translation - {language}').format(
            language=get_language_name(language)))
        fit_to_screen(self, QtCore.QSize(760, 560))
        layout = QtWidgets.QVBoxLayout(self)
        help_label = QtWidgets.QLabel(translate(
            'OpenLP.TranslationForm', 'Keep every line next to the line it translates. What you write is used wherever '
            'the same verse is, and is never replaced by an automatic translation.') + ' ' + translate(
            'OpenLP.TranslationForm', 'The translation can have more lines than the text: the other ones are shown '
            'after the last one. With Shift+Enter you start a line which stays with the same line of the text.'), self)
        help_label.setWordWrap(True)
        layout.addWidget(help_label)
        scroll_area = QtWidgets.QScrollArea(self)
        scroll_area.setWidgetResizable(True)
        content = QtWidgets.QWidget(scroll_area)
        grid = QtWidgets.QGridLayout(content)
        grid.setColumnStretch(0, 1)
        grid.setColumnStretch(1, 1)
        self.text_edits, self.edits, self.version_buttons = [], [], []
        for row, lines in enumerate(slides):
            text_edit = QtWidgets.QPlainTextEdit('\n'.join(lines), content)
            text_edit.setReadOnly(True)
            text_edit.setFocusPolicy(QtCore.Qt.FocusPolicy.ClickFocus)
            edit = QtWidgets.QPlainTextEdit(content)
            edit.setTabChangesFocus(True)
            for column, widget in enumerate((text_edit, edit)):
                # A line which is too long does not move the next ones away from their translation
                widget.setLineWrapMode(QtWidgets.QPlainTextEdit.LineWrapMode.NoWrap)
                grid.addWidget(widget, row, column)
            edit.document().contentsChanged.connect(partial(self.fit_height, row))
            button = QtWidgets.QToolButton(content)
            button.setIcon(UiIcons().translate)
            button.setText(translate('OpenLP.TranslationForm', 'Other versions'))
            button.setToolTip(translate('OpenLP.TranslationForm', 'Translate this slide in different ways, and choose '
                                        'the best one'))
            button.setToolButtonStyle(QtCore.Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
            button.clicked.connect(partial(self.on_versions_clicked, row))
            grid.addWidget(button, row, 2, QtCore.Qt.AlignmentFlag.AlignTop)
            self.text_edits.append(text_edit)
            self.edits.append(edit)
            self.version_buttons.append(button)
            self.fit_height(row)
        grid.setRowStretch(len(slides), 1)
        scroll_area.setWidget(content)
        layout.addWidget(scroll_area)
        buttons = QtWidgets.QDialogButtonBox.StandardButton
        self.button_box = QtWidgets.QDialogButtonBox(buttons.Save | buttons.Cancel, self)
        self.again_button = self.button_box.addButton(translate('OpenLP.TranslationForm', 'Translate again'),
                                                      QtWidgets.QDialogButtonBox.ButtonRole.ResetRole)
        self.again_button.setToolTip(translate('OpenLP.TranslationForm', 'Forget these translations and make them '
                                               'again. What you have corrected stays.'))
        self.button_box.accepted.connect(self.accept)
        self.button_box.rejected.connect(self.reject)
        self.again_button.clicked.connect(self.on_again_clicked)
        layout.addWidget(self.button_box)
        self.load()

    def load(self):
        """
        Show the translations
        """
        self.translations = self.manager.get_translations(self.slides, self.language)
        for lines, edit in zip(self.slides, self.edits):
            edit.setPlainText('\n'.join(line.replace('\n', LINE_SEPARATOR)
                                        for line in self.translations.get(get_key(lines), [])))

    @staticmethod
    def get_lines(edit):
        """
        Get what the user has written, with the lines which belong together in one text

        :param edit: The editor
        """
        document = edit.document()
        blocks = [document.findBlockByNumber(number).text() for number in range(document.blockCount())]
        lines = ['\n'.join(filter(None, map(str.strip, block.split(LINE_SEPARATOR)))) for block in blocks]
        while len(lines) > 1 and not lines[-1]:
            lines.pop()
        return lines

    def fit_height(self, row):
        """
        Make a slide as high as its longest text, so that nobody has to scroll in it

        :param row: The number of the slide
        """
        edits = self.text_edits[row], self.edits[row]
        count = max(edit.toPlainText().count('\n') + 1 for edit in edits)
        for edit in edits:
            edit.setFixedHeight(self.fontMetrics().lineSpacing() * (count + 1) + 24)

    def accept(self):
        """
        Save what has changed
        """
        entries = []
        for lines, edit in zip(self.slides, self.edits):
            new_lines = self.get_lines(edit)
            if new_lines == [line.strip() for line in self.translations.get(get_key(lines), [''])]:
                continue
            # There is an entry for each line of the text, and the last one has all the lines which are left
            if len(new_lines) > len(lines):
                new_lines[len(lines) - 1:] = ['\n'.join(line for line in new_lines[len(lines) - 1:] if line)]
            new_lines += [''] * (len(lines) - len(new_lines))
            entries.append((lines, new_lines))
        if entries:
            self.manager.store.save(entries, self.language, 'manual')
            self.manager.translations_changed.emit()
            self.saved.emit()
        super().accept()

    def on_versions_clicked(self, row):
        """
        Look for other translations of a slide

        :param row: The number of the slide
        """
        for button in self.version_buttons:
            button.setEnabled(False)
        if not self.manager.find_versions(self.slides, row, self.language, partial(self.on_versions_found, row)):
            self.on_versions_found(row, [], translate('OpenLP.TranslationForm', 'Another translation is being made. '
                                                      'Try again in a moment.'))

    def on_versions_found(self, row, versions, error):
        """
        Let the user choose. What is chosen can still be changed, and is saved with the window.

        :param row: The number of the slide
        :param versions: The lines of every version
        :param error: Why there are none, or an empty text
        """
        try:
            for button in self.version_buttons:
                button.setEnabled(True)
        except RuntimeError:
            # The window has been closed in the meantime
            return
        if not versions:
            QtWidgets.QMessageBox.information(
                self, translate('OpenLP.TranslationForm', 'Other versions'),
                error or translate('OpenLP.TranslationForm', 'There are no other versions.'))
            return
        self.versions_menu = QtWidgets.QMenu(self)
        for version in versions:
            action = self.versions_menu.addAction(' / '.join(line for line in version if line).replace('&', '&&'))
            action.triggered.connect(partial(self.on_version_chosen, row, version))
        button = self.version_buttons[row]
        self.versions_menu.popup(button.mapToGlobal(button.rect().bottomLeft()))

    def on_version_chosen(self, row, version, _=False):
        """
        Write a version

        :param row: The number of the slide
        :param version: Its lines
        """
        # Like this it can be undone
        cursor = self.edits[row].textCursor()
        cursor.select(QtGui.QTextCursor.SelectionType.Document)
        cursor.insertText('\n'.join(version))
        self.edits[row].setFocus()

    def on_again_clicked(self):
        """
        Make the translations again
        """
        self.manager.store.forget(self.slides, self.language)
        self.again_button.setEnabled(False)
        self.manager.translate_slides(self.slides, self.language, self.on_translated)

    def on_translated(self):
        """
        The translations have been made again
        """
        self.saved.emit()
        try:
            self.again_button.setEnabled(True)
            self.load()
        except RuntimeError:
            # The window has been closed in the meantime
            pass


class GlossaryForm(QtWidgets.QDialog, RegistryProperties):
    """
    The words which the user wants to be understood or translated in another way, in every song
    """
    def __init__(self, parent=None):
        """
        Create the window
        """
        super().__init__(parent, QtCore.Qt.WindowType.WindowSystemMenuHint | QtCore.Qt.WindowType.WindowTitleHint |
                         QtCore.Qt.WindowType.WindowCloseButtonHint)
        self.setAttribute(QtCore.Qt.WidgetAttribute.WA_DeleteOnClose)
        self.manager = Registry().get('translation_manager')
        self.setWindowTitle(translate('OpenLP.GlossaryForm', 'My words'))
        fit_to_screen(self, QtCore.QSize(620, 420))
        layout = QtWidgets.QVBoxLayout(self)
        help_label = QtWidgets.QLabel(translate(
            'OpenLP.GlossaryForm', 'When a word is always translated badly, correct it here once for all the songs. '
            '"In the song" says how to understand it: Sol = Solo. A language says how to write it in that '
            'translation: Lord = LORD.'), self)
        help_label.setWordWrap(True)
        layout.addWidget(help_label)
        self.table = QtWidgets.QTableWidget(0, 3, self)
        self.table.setHorizontalHeaderLabels([
            translate('OpenLP.GlossaryForm', 'Where'), translate('OpenLP.GlossaryForm', 'Instead of'),
            translate('OpenLP.GlossaryForm', 'Use')])
        self.table.verticalHeader().hide()
        self.table.horizontalHeader().setSectionResizeMode(QtWidgets.QHeaderView.ResizeMode.Stretch)
        self.table.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectionBehavior.SelectRows)
        layout.addWidget(self.table)
        buttons = QtWidgets.QDialogButtonBox.StandardButton
        self.button_box = QtWidgets.QDialogButtonBox(buttons.Save | buttons.Cancel, self)
        role = QtWidgets.QDialogButtonBox.ButtonRole.ActionRole
        self.add_button = self.button_box.addButton(translate('OpenLP.GlossaryForm', 'Add'), role)
        self.remove_button = self.button_box.addButton(translate('OpenLP.GlossaryForm', 'Remove'), role)
        self.add_button.clicked.connect(lambda: self.add_row())
        self.remove_button.clicked.connect(lambda: self.table.removeRow(self.table.currentRow()))
        self.button_box.accepted.connect(self.accept)
        self.button_box.rejected.connect(self.reject)
        layout.addWidget(self.button_box)
        for entry in self.manager.get_glossary():
            self.add_row(*entry)
        if not self.table.rowCount():
            self.add_row()

    def add_row(self, language='', old='', new=''):
        """
        Add a word

        :param language: The language of the translation where it is, or an empty text for the songs
        :param old: What is replaced
        :param new: What is written instead
        """
        row = self.table.rowCount()
        self.table.insertRow(row)
        combo_box = QtWidgets.QComboBox(self.table)
        combo_box.addItem(translate('OpenLP.GlossaryForm', 'In the song'), '')
        for code in dict.fromkeys(self.manager.get_languages() + ([language] if language else [])):
            combo_box.addItem(get_language_name(code), code)
        combo_box.setCurrentIndex(combo_box.findData(language))
        self.table.setCellWidget(row, 0, combo_box)
        self.table.setItem(row, 1, QtWidgets.QTableWidgetItem(old))
        self.table.setItem(row, 2, QtWidgets.QTableWidgetItem(new))
        self.table.resizeRowToContents(row)
        self.table.setCurrentCell(row, 1)

    def get_entries(self):
        """
        Get what the user wrote, without the empty rows
        """
        entries = []
        for row in range(self.table.rowCount()):
            old, new = (' '.join(self.table.item(row, column).text().split()) for column in (1, 2))
            if old:
                entries.append([self.table.cellWidget(row, 0).currentData(), old, new])
        return entries

    def accept(self):
        """
        Save the words, and make the translations of what is shown again
        """
        # What is being written in a cell counts too
        self.table.setCurrentCell(-1, -1)
        self.manager.set_glossary(self.get_entries())
        for controller in (Registry().get('live_controller'), Registry().get('preview_controller')):
            controller.refresh_translation()
        super().accept()
