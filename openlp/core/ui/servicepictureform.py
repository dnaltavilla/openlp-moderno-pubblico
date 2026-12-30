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
The :mod:`~openlp.core.ui.servicepictureform` module makes a service out of a picture of its plan. The picture is read
on this computer, and the user checks what was found before anything is added.
"""
import logging
import re

from PySide6 import QtCore, QtGui, QtWidgets

from openlp.core.common import get_images_filter
from openlp.core.common.i18n import UiStrings, translate
from openlp.core.common.mixins import RegistryProperties
from openlp.core.common.registry import Registry
from openlp.core.lib.ui import critical_error_message_box
from openlp.core.threading import is_thread_finished, run_thread
from openlp.core.ui.icons import UiIcons
from openlp.core.widgets.dialogs import fit_to_screen
from openlp.core.widgets.wheelguard import WheelGuard

log = logging.getLogger(__name__)

OCR_THREAD = 'song_ocr'
SEARCH_DELAY = 400
# How certain it is, and how much better than the next one
CERTAIN, GAP = 0.85, 0.05
TEXT_COLUMN, FOUND_COLUMN, STATE_COLUMN = range(3)
# The time of a message stands at the end of its last row
TIME = re.compile(r'(?:^|\s+)\d{1,2}[:.]\d{2}(?:\s*[AaPp][Mm])?\W*$')
DAYS = 'luned[i\u00ec]|marted[i\u00ec]|mercoled[i\u00ec]|gioved[i\u00ec]|venerd[i\u00ec]|sabato|domenica|oggi|ieri|' \
    'domani|monday|tuesday|wednesday|thursday|friday|saturday|sunday|today|yesterday|tomorrow'
MONTHS = 'gen|feb|mar|apr|mag|giu|lug|ago|set|ott|nov|dic|jan|may|jun|jul|aug|sep|oct|dec'
DATE = rf'\d{{1,2}}(?:\s*[./-]\s*\d{{1,2}}(?:\s*[./-]\s*\d{{2,4}})?|\u00b0?\s+(?:{MONTHS})[a-z]*\.?(?:\s+\d{{4}})?)'
# Rows which are never a thing of the service: dates, what a messenger adds, and numbers with nothing after them
NOISE = re.compile(rf'(?:(?:{DAYS})?[\s,]*(?:{DATE})?|(?:inoltrato|forwarded)(?:\s+(?:da|from)\b.*|\s+message)?|'
                   r'\d{1,2}\s*[.)\]:-]+)\W*', re.IGNORECASE)


class PictureView(QtWidgets.QLabel):
    """
    Shows the picture as large as possible. Pictures can be dropped on it.
    """
    dropped = QtCore.Signal(QtGui.QImage)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.picture = QtGui.QPixmap()
        self.setAcceptDrops(True)
        self.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        self.setWordWrap(True)
        self.setMinimumSize(200, 200)
        self.setFrameShape(QtWidgets.QFrame.Shape.StyledPanel)
        self.setText(translate('OpenLP.ServicePictureForm', 'Open, paste or drop here a picture of the service: songs '
                                                            'and Bible references, one in each row.'))

    def set_picture(self, image):
        """
        Show a picture
        """
        self.picture = QtGui.QPixmap.fromImage(image)
        self.fit()

    def fit(self):
        """
        Fill the space
        """
        if not self.picture.isNull():
            ratio = self.devicePixelRatioF()
            pixmap = self.picture.scaled(self.contentsRect().size() * ratio,
                                         QtCore.Qt.AspectRatioMode.KeepAspectRatio,
                                         QtCore.Qt.TransformationMode.SmoothTransformation)
            pixmap.setDevicePixelRatio(ratio)
            self.setPixmap(pixmap)

    def resizeEvent(self, event):
        """
        There is another space now
        """
        super().resizeEvent(event)
        self.fit()

    def minimumSizeHint(self):
        """
        The picture never makes the window larger
        """
        return QtCore.QSize(200, 200)

    def sizeHint(self):
        """
        The picture never makes the window larger
        """
        return QtCore.QSize(320, 420)

    def dragEnterEvent(self, event):
        """
        Only pictures
        """
        if event.mimeData().hasImage() or event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event):
        """
        Read what was dropped
        """
        data = event.mimeData()
        if data.hasUrls():
            for url in data.urls():
                if url.isLocalFile():
                    self.dropped.emit(read_picture(url.toLocalFile()))
        elif data.hasImage():
            self.dropped.emit(QtGui.QImage(data.imageData()))
        event.acceptProposedAction()


def split_row(row):
    """
    Get the things of the service which a row of the picture stands for

    :param row: What was read
    :return: A list of texts, empty when there is nothing of the service in it
    """
    from openlp.plugins.bibles.lib.writtenreference import find_written_references, split_references
    row = row.strip()
    rest = TIME.sub('', row)
    if rest != row and (find_written_references(rest) or not find_written_references(row)):
        # "John 3:16" does not end with a time, but "John 3:16 17:43" does
        row = rest
    if sum(char.isalnum() for char in row) < 2 or NOISE.fullmatch(row):
        return []
    return split_references(row)


def read_picture(path):
    """
    Open a picture. The ones of a phone are often turned.
    """
    reader = QtGui.QImageReader(str(path))
    reader.setAutoTransform(True)
    return reader.read()


class ServicePictureForm(QtWidgets.QDialog, RegistryProperties):
    """
    Shows the rows of the picture and what was found for each of them
    """
    def __init__(self, parent=None):
        super().__init__(parent, QtCore.Qt.WindowType.WindowSystemMenuHint |
                         QtCore.Qt.WindowType.WindowTitleHint | QtCore.Qt.WindowType.WindowMaximizeButtonHint |
                         QtCore.Qt.WindowType.WindowCloseButtonHint)
        self.setObjectName('service_picture_form')
        self.setWindowTitle(translate('OpenLP.ServicePictureForm', 'Service from a Picture'))
        self.setWindowIcon(UiIcons().picture)
        fit_to_screen(self, QtCore.QSize(1100, 680))
        self.pending = []
        self.is_reading = False
        # The finders of the libraries which are active
        self.finders = []
        layout = QtWidgets.QVBoxLayout(self)
        row = QtWidgets.QHBoxLayout()
        self.open_button = QtWidgets.QPushButton(
            UiIcons().open, translate('OpenLP.ServicePictureForm', 'Open a Picture...'), self)
        self.paste_button = QtWidgets.QPushButton(
            translate('OpenLP.ServicePictureForm', 'Paste a Picture'), self)
        self.status_label = QtWidgets.QLabel(self)
        self.status_label.setWordWrap(True)
        row.addWidget(self.open_button)
        row.addWidget(self.paste_button)
        row.addWidget(self.status_label, 1)
        layout.addLayout(row)
        self.splitter = QtWidgets.QSplitter(self)
        self.picture_view = PictureView(self.splitter)
        right = QtWidgets.QWidget(self.splitter)
        right_layout = QtWidgets.QVBoxLayout(right)
        right_layout.setContentsMargins(0, 0, 0, 0)
        self.table = QtWidgets.QTableWidget(0, 3, right)
        self.table.setHorizontalHeaderLabels([
            translate('OpenLP.ServicePictureForm', 'Read in the picture'),
            translate('OpenLP.ServicePictureForm', 'Goes into the service'), ''])
        self.table.setObjectName('picture_table')
        self.table.verticalHeader().hide()
        self.table.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QtWidgets.QAbstractItemView.SelectionMode.SingleSelection)
        header = self.table.horizontalHeader()
        for column in (TEXT_COLUMN, FOUND_COLUMN):
            header.setSectionResizeMode(column, QtWidgets.QHeaderView.ResizeMode.Stretch)
        # The labels in the cells do not count for the width of the column
        header.setSectionResizeMode(STATE_COLUMN, QtWidgets.QHeaderView.ResizeMode.Fixed)
        font = self.font()
        font.setBold(True)
        self.table.setColumnWidth(STATE_COLUMN, 24 + max(
            QtGui.QFontMetrics(font).horizontalAdvance(text) for text in (
                translate('OpenLP.ServicePictureForm', 'To check'),
                translate('OpenLP.ServicePictureForm', 'Not found'))))
        right_layout.addWidget(self.table, 1)
        self.detail_label = QtWidgets.QLabel(right)
        self.detail_label.setWordWrap(True)
        self.detail_label.setMinimumHeight(self.fontMetrics().lineSpacing() * 3)
        self.detail_label.setAlignment(QtCore.Qt.AlignmentFlag.AlignTop)
        self.detail_label.setTextFormat(QtCore.Qt.TextFormat.PlainText)
        right_layout.addWidget(self.detail_label)
        help_label = QtWidgets.QLabel(translate(
            'OpenLP.ServicePictureForm', 'Compare the rows with the picture. You can correct what was read: the search '
            'starts again. Handwriting is often read wrongly.'), right)
        help_label.setWordWrap(True)
        right_layout.addWidget(help_label)
        self.splitter.setStretchFactor(0, 2)
        self.splitter.setStretchFactor(1, 3)
        self.splitter.setChildrenCollapsible(False)
        layout.addWidget(self.splitter, 1)
        self.button_box = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.StandardButton.Cancel, self)
        self.add_button = self.button_box.addButton(
            translate('OpenLP.ServicePictureForm', 'Add to the Service'),
            QtWidgets.QDialogButtonBox.ButtonRole.AcceptRole)
        layout.addWidget(self.button_box)
        for button in (self.open_button, self.paste_button):
            button.setAutoDefault(False)
        self.wheel_guard = WheelGuard(self)
        self.search_timer = QtCore.QTimer(self, interval=SEARCH_DELAY, singleShot=True)
        self.search_timer.timeout.connect(self.on_search_timeout)
        self.changed_edits = []
        self.open_button.clicked.connect(self.on_open_clicked)
        self.paste_button.clicked.connect(self.on_paste_clicked)
        self.picture_view.dropped.connect(self.read_image)
        self.table.currentCellChanged.connect(lambda *_: self.update_state())
        self.button_box.accepted.connect(self.accept)
        self.button_box.rejected.connect(self.reject)
        self.update_state()

    def prepare(self):
        """
        Find out what can be looked for

        :return: Is there something?
        """
        for name in ('bibles', 'songs'):
            plugin = Registry().get('plugin_manager').get_plugin_by_name(name)
            media_item = Registry().get(name)
            if plugin and plugin.is_active() and media_item:
                finder = media_item.get_written_finder()
                if finder.prepare():
                    self.finders.append(finder)
        return bool(self.finders)

    def on_open_clicked(self):
        """
        Choose the pictures
        """
        names, _ = QtWidgets.QFileDialog.getOpenFileNames(
            self, translate('OpenLP.ServicePictureForm', 'Open a Picture'), '',
            f'{get_images_filter()};;{UiStrings().AllFiles} (*)')
        for name in names:
            self.read_image(read_picture(name))

    def on_paste_clicked(self):
        """
        Read the picture which was copied
        """
        self.read_image(QtWidgets.QApplication.clipboard().image())

    def keyPressEvent(self, event):
        """
        Ctrl+V works everywhere in the window
        """
        if event.matches(QtGui.QKeySequence.StandardKey.Paste):
            self.on_paste_clicked()
        else:
            super().keyPressEvent(event)

    def read_image(self, image):
        """
        Read a picture in the background. Its rows come after the ones which are already there.

        :param QtGui.QImage image: The picture
        """
        if image.isNull():
            self.status_label.setText(translate('OpenLP.ServicePictureForm', 'There is no picture which can be read.'))
            return
        self.pending.append(image)
        self.read_next()

    def read_next(self):
        """
        Start with the next picture
        """
        if self.is_reading or not self.pending:
            return
        if not is_thread_finished(OCR_THREAD):
            QtCore.QTimer.singleShot(100, self, self.read_next)
            return
        from openlp.plugins.songs.lib.ocr import OcrWorker
        image = self.pending.pop(0)
        self.is_reading = True
        self.picture_view.set_picture(image)
        self.status_label.setText(translate('OpenLP.ServicePictureForm', 'Reading the picture on this computer...'))
        self.update_state()
        worker = OcrWorker(image, is_list=True)
        run_thread(worker, OCR_THREAD, queued_connections=[(worker.finished, self.on_read),
                                                           (worker.failed, self.on_failed)])

    @QtCore.Slot(str, list)
    def on_read(self, text, _):
        """
        Look for every row

        :param text: The rows of the picture
        """
        rows = [part for row in text.split('\n') for part in split_row(row)]
        for row in rows:
            self.add_row(row)
            QtWidgets.QApplication.processEvents()
        if rows and self.table.currentRow() < 0:
            self.table.setCurrentCell(0, TEXT_COLUMN)
        self.is_reading = False
        self.status_label.setText('' if rows else translate('OpenLP.ServicePictureForm',
                                                            'No text was found in the picture.'))
        self.update_state()
        self.read_next()

    @QtCore.Slot(str)
    def on_failed(self, error):
        """
        The picture could not be read

        :param error: The technical reason
        """
        self.is_reading = False
        self.status_label.setText(translate('OpenLP.ServicePictureForm', 'The picture could not be read: {error}'
                                            ).format(error=error))
        self.update_state()
        self.read_next()

    def find(self, text):
        """
        Find what a row can be

        :param text: The row
        :return: Tuples with the finder and the candidate, the best one first
        """
        found = []
        for finder in self.finders:
            found.extend((finder, candidate) for candidate in finder.find_written(text))
        return sorted(found, key=lambda item: -item[1].confidence)

    def add_row(self, text):
        """
        Add a row to the table

        :param text: What was read
        """
        row = self.table.rowCount()
        self.table.insertRow(row)
        edit = QtWidgets.QLineEdit(text, self.table)
        edit.setCursorPosition(0)
        combo_box = QtWidgets.QComboBox(self.table)
        combo_box.setSizeAdjustPolicy(
            QtWidgets.QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.table.setCellWidget(row, TEXT_COLUMN, edit)
        self.table.setCellWidget(row, FOUND_COLUMN, combo_box)
        self.table.setCellWidget(row, STATE_COLUMN, QtWidgets.QLabel(self.table))
        self.wheel_guard.protect(self.table)
        self.fill_row(row)
        edit.textEdited.connect(lambda _: self.on_edited(edit))
        combo_box.activated.connect(lambda _: self.on_activated(combo_box))
        self.table.resizeRowToContents(row)

    def fill_row(self, row):
        """
        Show what was found for a row
        """
        combo_box = self.table.cellWidget(row, FOUND_COLUMN)
        found = self.find(self.table.cellWidget(row, TEXT_COLUMN).text())
        combo_box.clear()
        for finder, candidate in found:
            combo_box.addItem(finder.media_item.plugin.icon, candidate.text, (finder, candidate))
        combo_box.addItem(translate('OpenLP.ServicePictureForm', '(nothing)'), None)
        is_certain = bool(found) and found[0][1].confidence >= CERTAIN and (
            len(found) < 2 or found[0][1].confidence - found[1][1].confidence >= GAP)
        combo_box.setCurrentIndex(0)
        self.set_state(row, 'certain' if is_certain else 'check' if found else 'missing')

    def set_state(self, row, state):
        """
        Tell the user what to look at

        :param row: The row
        :param state: 'certain', 'check', 'missing' or 'chosen'
        """
        label = self.table.cellWidget(row, STATE_COLUMN)
        text, color = {
            'certain': ('\u2713', '#2e7d32'), 'chosen': ('\u2713', '#2e7d32'),
            'check': (translate('OpenLP.ServicePictureForm', 'To check'), '#b26a00'),
            'missing': (translate('OpenLP.ServicePictureForm', 'Not found'), '#c62828')}[state]
        label.setText(text)
        label.setStyleSheet(f'color: {color}; font-weight: bold; padding: 0 6px')
        label.setProperty('state', state)

    def _get_row(self, widget, column):
        """
        Get the row of a widget
        """
        return next((row for row in range(self.table.rowCount()) if self.table.cellWidget(row, column) is widget), -1)

    def on_edited(self, edit):
        """
        The user corrects a row
        """
        if edit not in self.changed_edits:
            self.changed_edits.append(edit)
        self.search_timer.start()

    def on_search_timeout(self):
        """
        Look again for the rows which were corrected
        """
        self.search_timer.stop()
        edits, self.changed_edits = self.changed_edits, []
        for edit in edits:
            self.fill_row(self._get_row(edit, TEXT_COLUMN))
        self.update_state()

    def on_activated(self, combo_box):
        """
        The user has chosen what a row is
        """
        row = self._get_row(combo_box, FOUND_COLUMN)
        self.set_state(row, 'chosen')
        self.table.setCurrentCell(row, FOUND_COLUMN)
        self.update_state()

    def get_chosen(self):
        """
        Get what goes into the service
        """
        rows = (self.table.cellWidget(row, FOUND_COLUMN).currentData() for row in range(self.table.rowCount()))
        return [data for data in rows if data]

    def update_state(self):
        """
        Show the beginning of the selected thing, and what can be added
        """
        row = self.table.currentRow()
        widget = self.table.cellWidget(row, FOUND_COLUMN) if row >= 0 else None
        data = widget.currentData() if widget else None
        self.detail_label.setText(f'{data[1].text}\n{data[1].detail}' if data else '')
        self.add_button.setEnabled(not self.is_reading and bool(self.get_chosen()))

    def accept(self):
        """
        Add everything to the service, in the order of the picture
        """
        if self.changed_edits:
            self.on_search_timeout()
        failed = []
        self.application.set_busy_cursor()
        try:
            for finder, candidate in self.get_chosen():
                item, _ = finder.create_item(candidate)
                if item:
                    self.service_manager.add_service_item(item)
                else:
                    failed.append(candidate.text)
        finally:
            self.application.set_normal_cursor()
        if failed:
            critical_error_message_box(message=translate(
                'OpenLP.ServicePictureForm', 'This could not be added: {names}').format(names=', '.join(failed)),
                parent=self)
        super().accept()

    def done(self, result):
        """
        What is still being read is not needed any more
        """
        self.pending = []
        self.search_timer.stop()
        super().done(result)


def show_service_picture_form(parent):
    """
    Make a service out of a picture

    :param parent: The parent window
    """
    from openlp.plugins.songs.lib.ocr import is_available
    if not is_available():
        critical_error_message_box(message=translate(
            'OpenLP.ServicePictureForm', 'To read pictures the "rapidocr" and "onnxruntime" packages are needed.'),
            parent=parent)
        return
    form = ServicePictureForm(parent)
    try:
        if not form.prepare():
            critical_error_message_box(message=translate(
                'OpenLP.ServicePictureForm', 'There are no songs and no Bible to look in. Add some first.'),
                parent=parent)
            return
        form.exec()
    finally:
        form.deleteLater()
