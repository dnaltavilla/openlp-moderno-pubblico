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
The form which creates a song from a text or from images of a text.
"""
import logging
from pathlib import Path

from PySide6 import QtCore, QtGui, QtWidgets

from openlp.core.common import get_images_filter
from openlp.core.common.i18n import UiStrings, translate
from openlp.core.common.mixins import RegistryProperties
from openlp.core.lib.ui import create_button_box, critical_error_message_box
from openlp.core.threading import is_thread_finished, run_thread
from openlp.core.ui.icons import UiIcons
from openlp.core.widgets.dialogs import fit_to_screen
from openlp.plugins.songs.lib import VerseType
from openlp.plugins.songs.lib.ocr import OcrWorker, is_available
from openlp.plugins.songs.lib.songstore import SongConflictError, SongSaveError, SongValidationError, save_song
from openlp.plugins.songs.lib.textstructure import format_sections, parse_sections, parse_text

log = logging.getLogger(__name__)

OCR_THREAD = 'song_ocr'
# How long to wait after the last change before the verses are searched again, in milliseconds
PARSE_DELAY = 300


class SourceTextEdit(QtWidgets.QPlainTextEdit):
    """
    A text editor where images can be pasted and dropped too
    """
    image_received = QtCore.Signal(QtGui.QImage)

    def canInsertFromMimeData(self, source):
        return source.hasImage() or bool(self._get_image_paths(source)) or super().canInsertFromMimeData(source)

    def insertFromMimeData(self, source):
        """
        Text comes first: what is copied from an office program or a web page often contains a picture of itself too
        """
        paths = self._get_image_paths(source)
        if paths:
            for path in paths:
                self.image_received.emit(QtGui.QImage(str(path)))
        elif source.hasText() and source.text().strip():
            super().insertFromMimeData(source)
        elif source.hasImage():
            self.image_received.emit(QtGui.QImage(source.imageData()))

    @staticmethod
    def _get_image_paths(source):
        """
        Get the images among the files which were copied or dropped
        """
        extensions = {bytes(extension).decode() for extension in QtGui.QImageReader.supportedImageFormats()}
        paths = [Path(url.toLocalFile()) for url in source.urls() if url.isLocalFile()] if source.hasUrls() else []
        return [path for path in paths if path.suffix[1:].lower() in extensions]


class TextImportForm(QtWidgets.QDialog, RegistryProperties):
    """
    Shows the source text on one side and the verses found in it on the other. Only the verses are saved, and only when
    the user asks for it.
    """
    def __init__(self, parent, manager, are_tags_valid):
        """
        :param parent: The parent widget
        :param manager: The manager of the songs database
        :param are_tags_valid: A function which checks the formatting tags of a verse
        """
        super().__init__(parent, QtCore.Qt.WindowType.WindowSystemMenuHint | QtCore.Qt.WindowType.WindowTitleHint |
                         QtCore.Qt.WindowType.WindowCloseButtonHint | QtCore.Qt.WindowType.WindowMaximizeButtonHint)
        self.manager = manager
        self.are_tags_valid = are_tags_valid
        self.saved_song_id = None
        # Where the text comes from
        self.address = ''
        self.pending_images = []
        self.is_reading = False
        self.is_verses_text_edited = False
        self.is_title_edited = False
        self.parse_timer = QtCore.QTimer(self)
        self.parse_timer.setSingleShot(True)
        self.parse_timer.setInterval(PARSE_DELAY)
        self.parse_timer.timeout.connect(self.on_parse_timeout)
        self.setup_ui()

    def setup_ui(self):
        """
        Create the widgets
        """
        self.setObjectName('text_import_form')
        self.setWindowTitle(translate('SongsPlugin.TextImportForm', 'New song from text or image'))
        self.setWindowIcon(UiIcons().music)
        fit_to_screen(self, QtCore.QSize(900, 620))
        layout = QtWidgets.QVBoxLayout(self)
        columns = QtWidgets.QSplitter(self)
        columns.setChildrenCollapsible(False)
        # The source
        source_widget = QtWidgets.QWidget(columns)
        source_layout = QtWidgets.QVBoxLayout(source_widget)
        source_layout.setContentsMargins(0, 0, 0, 0)
        source_label = QtWidgets.QLabel(translate('SongsPlugin.TextImportForm', '&1. Paste the text or an image'))
        source_layout.addWidget(source_label)
        self.source_edit = SourceTextEdit(source_widget)
        self.source_edit.setObjectName('source_edit')
        source_label.setBuddy(self.source_edit)
        source_layout.addWidget(self.source_edit)
        source_buttons = QtWidgets.QHBoxLayout()
        self.open_image_button = QtWidgets.QPushButton(translate('SongsPlugin.TextImportForm', '&Read an image...'))
        self.open_image_button.setIcon(UiIcons().picture)
        self.paste_image_button = QtWidgets.QPushButton(
            translate('SongsPlugin.TextImportForm', 'Read the &copied screenshot'))
        source_buttons.addWidget(self.open_image_button)
        source_buttons.addWidget(self.paste_image_button)
        source_buttons.addStretch()
        source_layout.addLayout(source_buttons)
        self.chords_check_box = QtWidgets.QCheckBox(translate('SongsPlugin.TextImportForm', '&Keep the chords'),
                                                    source_widget)
        self.chords_check_box.setToolTip(translate('SongsPlugin.TextImportForm', 'Chords above the words or inside of '
                                                   'them. Notes for the musicians are always left out.'))
        source_layout.addWidget(self.chords_check_box)
        # The verses
        verses_widget = QtWidgets.QWidget(columns)
        verses_layout = QtWidgets.QVBoxLayout(verses_widget)
        verses_layout.setContentsMargins(0, 0, 0, 0)
        verses_label = QtWidgets.QLabel(translate('SongsPlugin.TextImportForm', '&2. Check the verses'))
        verses_layout.addWidget(verses_label)
        form_layout = QtWidgets.QFormLayout()
        self.title_edit = QtWidgets.QLineEdit(verses_widget)
        self.title_edit.setMaxLength(255)
        form_layout.addRow(translate('SongsPlugin.TextImportForm', '&Title:'), self.title_edit)
        self.authors_edit = QtWidgets.QLineEdit(verses_widget)
        self.authors_edit.setPlaceholderText(translate('SongsPlugin.TextImportForm', 'Separated by commas'))
        form_layout.addRow(translate('SongsPlugin.TextImportForm', '&Authors:'), self.authors_edit)
        verses_layout.addLayout(form_layout)
        self.verses_edit = QtWidgets.QPlainTextEdit(verses_widget)
        self.verses_edit.setObjectName('verses_edit')
        verses_label.setBuddy(self.verses_edit)
        verses_layout.addWidget(self.verses_edit)
        order_layout = QtWidgets.QFormLayout()
        self.verse_order_edit = QtWidgets.QLineEdit(verses_widget)
        self.verse_order_edit.setMaxLength(128)
        order_layout.addRow(translate('SongsPlugin.TextImportForm', 'Verse &order:'), self.verse_order_edit)
        verses_layout.addLayout(order_layout)
        self.parse_button = QtWidgets.QPushButton(
            translate('SongsPlugin.TextImportForm', '&Find the verses again'))
        verses_layout.addWidget(self.parse_button, 0, QtCore.Qt.AlignmentFlag.AlignLeft)
        columns.addWidget(source_widget)
        columns.addWidget(verses_widget)
        columns.setSizes([430, 470])
        layout.addWidget(columns, 1)
        self.status_label = QtWidgets.QLabel(self)
        self.status_label.setObjectName('status_label')
        self.status_label.setWordWrap(True)
        layout.addWidget(self.status_label)
        self.button_box = create_button_box(self, 'button_box', ['cancel', 'save'])
        self.save_button = self.button_box.button(QtWidgets.QDialogButtonBox.StandardButton.Save)
        layout.addWidget(self.button_box)
        # Enter in the title must not save a song that has not been checked yet
        for button in self.findChildren(QtWidgets.QPushButton):
            button.setAutoDefault(False)
        self.source_edit.textChanged.connect(self.parse_timer.start)
        self.source_edit.image_received.connect(self.read_image)
        self.open_image_button.clicked.connect(self.on_open_image_clicked)
        self.paste_image_button.clicked.connect(self.on_paste_image_clicked)
        self.parse_button.clicked.connect(self.on_parse_clicked)
        self.chords_check_box.toggled.connect(self.on_parse_clicked)
        self.title_edit.textEdited.connect(self.on_title_edited)
        self.verses_edit.textChanged.connect(self.on_verses_text_changed)
        self.verse_order_edit.textEdited.connect(self.on_verses_text_changed)
        if not is_available():
            for button in (self.open_image_button, self.paste_image_button):
                button.setEnabled(False)
                button.setToolTip(translate('SongsPlugin.TextImportForm',
                                            'To read images the "rapidocr" and "onnxruntime" packages are needed.'))
        self.show_status()

    def set_text(self, text, title=''):
        """
        Set the source text

        :param text: The text
        :param title: The title, when it is not part of the text
        """
        if title:
            self.title_edit.setText(title[:255])
            self.is_title_edited = True
        self.source_edit.setPlainText(text)
        self.on_parse_timeout()

    def show_status(self, *messages):
        """
        Show what the user should know before saving
        """
        self.status_label.setText('\n'.join(message for message in messages if message) or translate(
            'SongsPlugin.TextImportForm', 'Nothing is saved until you press Save.'))

    def on_title_edited(self):
        """
        From now on the title is the one of the user
        """
        self.is_title_edited = True

    def on_verses_text_changed(self):
        """
        From now on the verses are the ones of the user, and are only replaced on request
        """
        self.is_verses_text_edited = True

    def on_open_image_clicked(self):
        """
        Choose one or more images to read
        """
        names, _ = QtWidgets.QFileDialog.getOpenFileNames(
            self, translate('SongsPlugin.TextImportForm', 'Select the images to read'), '',
            f'{get_images_filter()};;{UiStrings().AllFiles} (*)')
        for name in names:
            self.read_image(QtGui.QImage(name))

    def on_paste_image_clicked(self):
        """
        Read the image which is in the clipboard
        """
        image = QtWidgets.QApplication.clipboard().image()
        if image.isNull():
            self.show_status(translate('SongsPlugin.TextImportForm',
                                       'There is no image in the clipboard. Copy a screenshot first.'))
        else:
            self.read_image(image)

    def read_image(self, image):
        """
        Read an image in the background. The text is added after the one which is already there.

        :param image: A QImage
        """
        if not is_available():
            return
        if image.isNull():
            self.show_status(translate('SongsPlugin.TextImportForm', 'This image cannot be opened.'))
            return
        self.pending_images.append(image)
        self._read_next_image()

    def _read_next_image(self):
        """
        Start reading the next image, if no other one is being read
        """
        if self.is_reading or not self.pending_images:
            return
        if not is_thread_finished(OCR_THREAD):
            QtCore.QTimer.singleShot(100, self, self._read_next_image)
            return
        self.is_reading = True
        self.save_button.setEnabled(False)
        self.show_status(translate('SongsPlugin.TextImportForm', 'Reading the image on this computer...'))
        worker = OcrWorker(self.pending_images.pop(0))
        run_thread(worker, OCR_THREAD, queued_connections=[(worker.finished, self.on_image_read),
                                                           (worker.failed, self.on_image_failed)])

    def _finish_reading(self):
        """
        Go on after an image
        """
        self.is_reading = False
        self.save_button.setEnabled(not self.pending_images)
        self._read_next_image()

    @QtCore.Slot(str, list)
    def on_image_read(self, text, doubtful):
        """
        Add the text of an image

        :param text: The text
        :param doubtful: The lines which may be wrong
        """
        if text:
            source_text = self.source_edit.toPlainText().rstrip()
            self.source_edit.setPlainText(f'{source_text}\n\n{text}' if source_text else text)
            messages = self.on_parse_timeout()
            if doubtful:
                messages.append(translate('SongsPlugin.TextImportForm',
                                          'These lines were hard to read: {lines}').format(lines=' | '.join(doubtful)))
            self.show_status(translate('SongsPlugin.TextImportForm',
                                       'Image read. Compare the text with the image before saving.'), *messages)
        else:
            self.show_status(translate('SongsPlugin.TextImportForm', 'No text was found in the image.'))
        self._finish_reading()

    @QtCore.Slot(str)
    def on_image_failed(self, error):
        """
        Tell that an image could not be read

        :param error: The technical reason
        """
        self.show_status(translate('SongsPlugin.TextImportForm', 'The image could not be read: {error}').format(
            error=error))
        self._finish_reading()

    def on_parse_timeout(self):
        """
        Find the verses again, unless the user has already changed them

        :return: A list of messages about the verses
        """
        self.parse_timer.stop()
        if self.is_verses_text_edited:
            message = translate('SongsPlugin.TextImportForm',
                                'You have changed the verses, so they were not replaced. Press "Find the verses '
                                'again" to start over from the text.')
            self.show_status(message)
            return [message]
        return self._parse()

    def on_parse_clicked(self):
        """
        Find the verses again because the user wants to
        """
        if self.is_verses_text_edited and self.verses_edit.toPlainText().strip():
            answer = QtWidgets.QMessageBox.question(
                self, translate('SongsPlugin.TextImportForm', 'Replace the verses?'),
                translate('SongsPlugin.TextImportForm', 'Your changes to the verses will be lost. Continue?'),
                QtWidgets.QMessageBox.StandardButton.Yes | QtWidgets.QMessageBox.StandardButton.No,
                QtWidgets.QMessageBox.StandardButton.No)
            if answer != QtWidgets.QMessageBox.StandardButton.Yes:
                return
        self._parse()

    def _parse(self):
        """
        Find the verses in the source text and show them
        """
        song = parse_text(self.source_edit.toPlainText(), keep_chords=self.chords_check_box.isChecked(),
                          notation=self.settings.value('songs/chord notation'))
        self.verses_edit.setPlainText(format_sections(song.sections))
        self.verse_order_edit.setText(song.verse_order)
        self.is_verses_text_edited = False
        if not self.is_title_edited:
            self.title_edit.setText(song.title[:255])
        if song.authors and not self.authors_edit.text().strip():
            self.authors_edit.setText(', '.join(song.authors))
        messages = [self._describe_warning(code, section) for code, section in song.warnings]
        self.show_status(*messages)
        return messages

    @staticmethod
    def _describe_warning(code, section):
        """
        Describe something which should be checked

        :param code: The code of the warning
        :param section: The section, e.g. "v1"
        """
        name = f'{VerseType.translated_name(section)} {section[1:]}' if section else ''
        return {
            'no-heading': translate('SongsPlugin.TextImportForm', 'There is some text before the first heading.'),
            'paragraphs': translate('SongsPlugin.TextImportForm',
                                    '{name} has an empty line inside: a heading may be missing.'),
            'duplicate': translate('SongsPlugin.TextImportForm', '{name} was there twice, one has a new number.'),
            'empty': translate('SongsPlugin.TextImportForm', '{name} has no text and was left out.'),
            'numbering': translate('SongsPlugin.TextImportForm', 'The numbers of the verses are not consecutive.')
        }[code].format(name=name)

    @staticmethod
    def _describe_error(field, code):
        """
        Describe why a song cannot be saved
        """
        if field == 'title':
            return translate('SongsPlugin.TextImportForm', 'The song needs a title.')
        if field == 'verse_order':
            return translate('SongsPlugin.TextImportForm', 'The verse order contains a verse which is not there.')
        return {
            'required': translate('SongsPlugin.TextImportForm', 'There are no verses.'),
            'misplaced-tags': translate('SongsPlugin.TextImportForm', 'There are misplaced formatting tags.'),
            'invalid-characters': translate('SongsPlugin.TextImportForm', 'Some characters cannot be saved.')
        }.get(code, translate('SongsPlugin.TextImportForm', 'The song is not valid or too long.'))

    def accept(self):
        """
        Save the song, and close the form only if that succeeded
        """
        if self.parse_timer.isActive():
            # The last change of the source was not shown yet, so the user could not check it
            self.on_parse_timeout()
            return
        try:
            sections = parse_sections(self.verses_edit.toPlainText())
        except ValueError as error:
            critical_error_message_box(message=translate(
                'SongsPlugin.TextImportForm', 'Every verse needs its own heading in square brackets, such as '
                '[{name} 1]. Check this line: {line}').format(name=VerseType.translated_names[0], line=error),
                parent=self)
            return
        data = {
            'title': self.title_edit.text(), 'verse_order': self.verse_order_edit.text(),
            'authors': self.authors_edit.text().split(','),
            'verses': [{'type': section.type, 'number': section.number, 'text': section.text} for section in sections]}
        if self.address:
            data['comments'] = self.address
        try:
            self._save(data)
        except SongValidationError as error:
            critical_error_message_box(message='\n'.join(
                self._describe_error(field, code) for field, code in error.errors.items()), parent=self)
        except SongSaveError:
            critical_error_message_box(message=translate('SongsPlugin.TextImportForm', 'The song could not be saved.'),
                                       parent=self)

    def _save(self, data):
        """
        Save the song, asking what to do if the title is already there
        """
        try:
            song = save_song(self.manager, data, are_tags_valid=self.are_tags_valid)
        except SongConflictError:
            answer = QtWidgets.QMessageBox.question(
                self, UiStrings().Duplicate,
                translate('SongsPlugin.TextImportForm', 'There is already a song with this title, and it will not be '
                          'changed. Do you want to create another one?'),
                QtWidgets.QMessageBox.StandardButton.Yes | QtWidgets.QMessageBox.StandardButton.No,
                QtWidgets.QMessageBox.StandardButton.No)
            if answer != QtWidgets.QMessageBox.StandardButton.Yes:
                return
            song = save_song(self.manager, data, allow_duplicate=True, are_tags_valid=self.are_tags_valid)
        self.saved_song_id = song.id
        super().accept()

    def reject(self):
        """
        Close the form without saving, asking for a confirmation if there is something to lose
        """
        if self.verses_edit.toPlainText().strip():
            answer = QtWidgets.QMessageBox.question(
                self, translate('SongsPlugin.TextImportForm', 'Discard the song?'),
                translate('SongsPlugin.TextImportForm', 'The song has not been saved. Do you want to discard it?'),
                QtWidgets.QMessageBox.StandardButton.Discard | QtWidgets.QMessageBox.StandardButton.Cancel,
                QtWidgets.QMessageBox.StandardButton.Cancel)
            if answer != QtWidgets.QMessageBox.StandardButton.Discard:
                return
        self.pending_images.clear()
        super().reject()
