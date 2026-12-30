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
The :mod:`~openlp.plugins.songs.forms.duplicatesform` module contains the window for the songs which are there more than
once. The user compares them, and then makes versions of one song out of them, keeps only one or keeps them separate.
"""
import logging
import sqlite3
from itertools import combinations

from PySide6 import QtCore, QtWidgets

from openlp.core.common.i18n import UiStrings, translate
from openlp.core.common.mixins import RegistryProperties
from openlp.core.common.registry import Registry
from openlp.core.lib.ui import critical_error_message_box
from openlp.core.ui.icons import UiIcons
from openlp.core.widgets.dialogs import fit_to_screen
from openlp.core.widgets.wheelguard import WheelGuard
from openlp.plugins.songs.lib.db import Song
from openlp.plugins.songs.lib.duplicates import INNARI_MASTER_KEY, MASTER_KEY, NOT_INNARI, SAME_TEXT, \
    compare, describe_difference, find_in_database, find_separate_songs, get_book_names, \
    get_default_song, get_innari_songs, get_kind, have_same_lyrics, keep_apart, merge_songs, propose_songs, save_copy, \
    stop_keeping_apart
from openlp.plugins.songs.lib.versions import get_innari_source

log = logging.getLogger(__name__)

OPEN, MERGED, SEPARATE = 'open', 'merged', 'separate'
# Leave out the groups with several songs from Innari.it. No song book has such a name.
ASK = '?'
DEFAULT_COLUMN, TITLE_COLUMN, BOOK_COLUMN, AUTHOR_COLUMN, INNARI_COLUMN, INCLUDED_COLUMN = range(6)


class MergeAllForm(QtWidgets.QDialog, RegistryProperties):
    """
    Asks by which rules many groups become versions at once
    """
    def __init__(self, parent, groups, books, innari_books):
        """
        :param parent: The window with the groups
        :param groups: A list of groups of songs
        :param books: The names of all the song books
        :param innari_books: The names of the song books with songs from Innari.it
        """
        super().__init__(parent, QtCore.Qt.WindowType.WindowSystemMenuHint |
                         QtCore.Qt.WindowType.WindowTitleHint | QtCore.Qt.WindowType.WindowCloseButtonHint)
        self.groups = groups
        self.chosen = []
        self.setObjectName('merge_all_form')
        self.setWindowTitle(translate('SongsPlugin.DuplicatesForm', 'Merge All'))
        self.setWindowIcon(UiIcons().clone)
        layout = QtWidgets.QVBoxLayout(self)
        help_label = QtWidgets.QLabel(translate(
            'SongsPlugin.DuplicatesForm', 'The songs of each group become versions of one song, with one row in the '
            'library. No song is deleted.'), self)
        help_label.setWordWrap(True)
        layout.addWidget(help_label)
        form_layout = QtWidgets.QFormLayout()
        form_layout.setRowWrapPolicy(QtWidgets.QFormLayout.RowWrapPolicy.WrapLongRows)
        self.groups_combo_box = QtWidgets.QComboBox(self)
        self.groups_combo_box.addItem(translate('SongsPlugin.DuplicatesForm', 'All the groups'), False)
        self.groups_combo_box.addItem(translate('SongsPlugin.DuplicatesForm', 'Only with identical lyrics'), True)
        form_layout.addRow(translate('SongsPlugin.DuplicatesForm', '&Groups:'), self.groups_combo_box)
        self.master_combo_box = QtWidgets.QComboBox(self)
        self.master_combo_box.addItem(translate('SongsPlugin.DuplicatesForm', 'The song added first'), '')
        self.master_combo_box.addItem(translate('SongsPlugin.DuplicatesForm', 'The song not from Innari.it'),
                                      NOT_INNARI)
        form_layout.addRow(translate('SongsPlugin.DuplicatesForm', '&Default version:'), self.master_combo_box)
        self.innari_combo_box = QtWidgets.QComboBox(self)
        self.innari_combo_box.addItem(translate('SongsPlugin.DuplicatesForm', 'The one of the default version'), '')
        self.innari_combo_box.addItem(translate('SongsPlugin.DuplicatesForm', 'Decide for each group'), ASK)
        self.innari_label = QtWidgets.QLabel(translate('SongsPlugin.DuplicatesForm', '&Song on Innari.it:'), self)
        self.innari_label.setBuddy(self.innari_combo_box)
        form_layout.addRow(self.innari_label, self.innari_combo_box)
        for combo_box, names, key in ((self.master_combo_box, books, MASTER_KEY),
                                      (self.innari_combo_box, innari_books, INNARI_MASTER_KEY)):
            for name in sorted(names, key=str.lower):
                combo_box.addItem(translate('SongsPlugin.DuplicatesForm', 'The song from {book}').format(book=name),
                                  name)
            combo_box.setCurrentIndex(max(0, combo_box.findData(self.settings.value(key))))
        has_conflicts = any(len(set(get_innari_songs(songs).values())) > 1 for songs in groups)
        for widget in (self.innari_label, self.innari_combo_box):
            widget.setVisible(has_conflicts)
        layout.addLayout(form_layout)
        self.result_label = QtWidgets.QLabel(self)
        self.result_label.setWordWrap(True)
        layout.addWidget(self.result_label)
        layout.addStretch()
        self.button_box = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.StandardButton.Cancel, self)
        self.merge_button = self.button_box.addButton(translate('SongsPlugin.DuplicatesForm', 'Merge'),
                                                      QtWidgets.QDialogButtonBox.ButtonRole.AcceptRole)
        self.merge_button.setDefault(True)
        layout.addWidget(self.button_box)
        self.button_box.accepted.connect(self.accept)
        self.button_box.rejected.connect(self.reject)
        for combo_box in (self.groups_combo_box, self.master_combo_box, self.innari_combo_box):
            combo_box.currentIndexChanged.connect(lambda _: self.update_result())
        self.update_result()
        self.resize(520, self.sizeHint().height())

    def update_result(self):
        """
        Tell what is going to happen
        """
        self.chosen = []
        for number, songs in enumerate(self.groups):
            if self.groups_combo_box.currentData() and not have_same_lyrics(songs):
                continue
            if self.innari_combo_box.currentData() == ASK and len(set(get_innari_songs(songs).values())) > 1:
                continue
            self.chosen.append((number, *propose_songs(songs, self.master_combo_box.currentData(),
                                                       self.innari_combo_box.currentData())))
        text = translate('SongsPlugin.DuplicatesForm', 'Groups to merge: {count} of {total}.').format(
            count=len(self.chosen), total=len(self.groups))
        if len(self.chosen) < len(self.groups):
            text += ' ' + translate('SongsPlugin.DuplicatesForm', 'The others stay in the list, to be checked one by '
                                    'one.')
        self.result_label.setText(text)
        self.merge_button.setEnabled(bool(self.chosen))

    def accept(self):
        """
        Remember the rules
        """
        self.settings.setValue(MASTER_KEY, self.master_combo_box.currentData())
        self.settings.setValue(INNARI_MASTER_KEY, self.innari_combo_box.currentData())
        super().accept()


class DuplicatesForm(QtWidgets.QDialog, RegistryProperties):
    """
    Shows the groups of similar songs. Nothing is changed before the user wants it.
    """
    def __init__(self, media_item):
        """
        :param media_item: The library of the songs
        """
        super().__init__(media_item, QtCore.Qt.WindowType.WindowSystemMenuHint |
                         QtCore.Qt.WindowType.WindowTitleHint | QtCore.Qt.WindowType.WindowMaximizeButtonHint |
                         QtCore.Qt.WindowType.WindowCloseButtonHint)
        self.media_item = media_item
        self.manager = media_item.plugin.manager
        self.groups = {OPEN: [], MERGED: [], SEPARATE: []}
        # How the songs of a group are different, by their ids
        self.descriptions = {}
        self.songs = []
        self.numbers = {}
        self.copy_path = None
        self.is_closing = False
        self.setObjectName('duplicates_form')
        self.setWindowTitle(translate('SongsPlugin.DuplicatesForm', 'Manage Duplicates'))
        self.setWindowIcon(UiIcons().clone)
        fit_to_screen(self, QtCore.QSize(1120, 720))
        layout = QtWidgets.QVBoxLayout(self)
        self.tab_bar = QtWidgets.QTabBar(self)
        self.tab_bar.setDrawBase(False)
        self.tab_bar.setExpanding(False)
        for name in self.groups:
            self.tab_bar.setTabData(self.tab_bar.addTab(''), name)
        layout.addWidget(self.tab_bar)
        self.state_label = QtWidgets.QLabel(self)
        self.state_label.setWordWrap(True)
        layout.addWidget(self.state_label)
        self.progress_bar = QtWidgets.QProgressBar(self)
        layout.addWidget(self.progress_bar)
        self.splitter = QtWidgets.QSplitter(self)
        self.group_list = QtWidgets.QListWidget(self.splitter)
        self.group_list.setWordWrap(True)
        self.group_list.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.group_list.setAccessibleName(translate('SongsPlugin.DuplicatesForm', 'Groups of songs'))
        self.details = QtWidgets.QWidget(self.splitter)
        details_layout = QtWidgets.QVBoxLayout(self.details)
        details_layout.setContentsMargins(0, 0, 0, 0)
        self._add_table(details_layout)
        self._add_source(details_layout)
        self._add_texts(details_layout)
        self.splitter.setStretchFactor(0, 1)
        self.splitter.setStretchFactor(1, 3)
        self.splitter.setSizes([280, 840])
        self.splitter.setChildrenCollapsible(False)
        layout.addWidget(self.splitter, 1)
        self.copy_label = QtWidgets.QLabel(self)
        self.copy_label.setWordWrap(True)
        self.copy_label.setTextInteractionFlags(QtCore.Qt.TextInteractionFlag.TextSelectableByMouse)
        self.copy_label.hide()
        layout.addWidget(self.copy_label)
        self._add_buttons(layout)
        self.wheel_guard = WheelGuard(self)
        self.group_list.currentRowChanged.connect(self.show_group)
        self.tab_bar.currentChanged.connect(lambda _: self.show_groups())
        self.table.currentCellChanged.connect(lambda *_: self.show_texts())
        self.set_active(False)
        QtCore.QTimer.singleShot(0, self.search)

    def _add_table(self, layout):
        """
        Add the songs of a group
        """
        self.table = QtWidgets.QTableWidget(0, 6, self.details)
        self.table.setHorizontalHeaderLabels([
            translate('SongsPlugin.DuplicatesForm', 'Default'), translate('SongsPlugin.DuplicatesForm', 'Title'),
            translate('SongsPlugin.DuplicatesForm', 'Songbook'), translate('SongsPlugin.DuplicatesForm', 'Authors'),
            'Innari.it', translate('SongsPlugin.DuplicatesForm', 'Include')])
        self.table.horizontalHeaderItem(DEFAULT_COLUMN).setToolTip(translate(
            'SongsPlugin.DuplicatesForm', 'The version which opens from the library'))
        self.table.horizontalHeaderItem(INCLUDED_COLUMN).setToolTip(translate(
            'SongsPlugin.DuplicatesForm', 'A song which is not included stays a separate song'))
        self.table.verticalHeader().hide()
        self.table.setObjectName('duplicates_table')
        self.table.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QtWidgets.QAbstractItemView.SelectionMode.SingleSelection)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(QtWidgets.QHeaderView.ResizeMode.ResizeToContents)
        for column in (TITLE_COLUMN, BOOK_COLUMN, AUTHOR_COLUMN):
            header.setSectionResizeMode(column, QtWidgets.QHeaderView.ResizeMode.Stretch)
        layout.addWidget(self.table)
        self.default_buttons = QtWidgets.QButtonGroup(self)
        self.include_boxes = []

    def _add_source(self, layout):
        """
        Add the choice of the song which is shown on Innari.it
        """
        row = QtWidgets.QHBoxLayout()
        self.source_label = QtWidgets.QLabel(
            translate('SongsPlugin.DuplicatesForm', '&Song shown on Innari.it:'), self.details)
        self.source_combo_box = QtWidgets.QComboBox(self.details)
        self.source_label.setBuddy(self.source_combo_box)
        for widget in (self.source_label, self.source_combo_box):
            widget.setToolTip(translate(
                'SongsPlugin.DuplicatesForm', 'These versions are linked to different songs on Innari.it. This one '
                'is shown there, whichever version is live.'))
        row.addWidget(self.source_label)
        row.addWidget(self.source_combo_box, 1)
        layout.addLayout(row)

    def _add_texts(self, layout):
        """
        Add the two texts which are compared
        """
        self.difference_label = QtWidgets.QLabel(self.details)
        self.difference_label.setWordWrap(True)
        layout.addWidget(self.difference_label)
        texts_layout = QtWidgets.QGridLayout()
        self.title_labels, self.text_browsers = [], []
        for column in (0, 1):
            label = QtWidgets.QLabel(self.details)
            label.setWordWrap(True)
            label.setTextFormat(QtCore.Qt.TextFormat.PlainText)
            browser = QtWidgets.QTextBrowser(self.details)
            texts_layout.addWidget(label, 0, column)
            texts_layout.addWidget(browser, 1, column)
            texts_layout.setColumnStretch(column, 1)
            self.title_labels.append(label)
            self.text_browsers.append(browser)
        # Both texts are moved together
        bars = [browser.verticalScrollBar() for browser in self.text_browsers]
        for bar, other in (bars, bars[::-1]):
            bar.valueChanged.connect(other.setValue)
        texts_layout.setRowStretch(1, 1)
        layout.addLayout(texts_layout, 1)

    def _add_buttons(self, layout):
        """
        Add what can be done
        """
        row = QtWidgets.QHBoxLayout()
        self.all_button = QtWidgets.QPushButton(translate('SongsPlugin.DuplicatesForm', 'Merge All...'), self)
        self.restore_button = QtWidgets.QPushButton(
            UiIcons().undo, translate('SongsPlugin.DuplicatesForm', 'Check Again'), self)
        self.restore_button.setToolTip(translate(
            'SongsPlugin.DuplicatesForm', 'Move this group back to the ones to check'))
        self.apart_button = QtWidgets.QPushButton(translate('SongsPlugin.DuplicatesForm', 'Keep Separate'), self)
        self.apart_button.setToolTip(translate(
            'SongsPlugin.DuplicatesForm', 'They are different songs. They are not proposed again.'))
        self.delete_button = QtWidgets.QPushButton(
            UiIcons().delete, translate('SongsPlugin.DuplicatesForm', 'Keep Only the Default...'), self)
        self.delete_button.setToolTip(translate(
            'SongsPlugin.DuplicatesForm', 'Delete the other songs of this group'))
        self.merge_button = QtWidgets.QPushButton(UiIcons().clone, '', self)
        self.close_button = QtWidgets.QPushButton(translate('SongsPlugin.DuplicatesForm', 'Close'), self)
        for button, action in ((self.all_button, self.on_all_clicked), (None, None),
                               (self.restore_button, self.on_restore_clicked),
                               (self.apart_button, self.on_apart_clicked),
                               (self.delete_button, self.on_delete_clicked),
                               (self.merge_button, self.on_merge_clicked), (self.close_button, self.reject)):
            if button is None:
                row.addStretch()
                continue
            button.setAutoDefault(False)
            button.clicked.connect(action)
            row.addWidget(button)
        layout.addLayout(row)

    @property
    def view(self):
        """
        Which groups are shown?
        """
        return self.tab_bar.tabData(self.tab_bar.currentIndex())

    def set_active(self, is_active):
        """
        While it works only the window can be closed
        """
        self.progress_bar.setVisible(not is_active)
        for widget in (self.splitter, self.tab_bar, self.all_button, self.apart_button, self.restore_button,
                       self.delete_button, self.merge_button):
            widget.setEnabled(is_active)

    def show_progress(self, part):
        """
        Show how much is done

        :param part: From 0 to 1
        :return: Go on?
        """
        self.progress_bar.setValue(round(part * 100))
        QtWidgets.QApplication.processEvents()
        return not self.is_closing

    def search(self):
        """
        Look at all the songs
        """
        self.state_label.setText(translate('SongsPlugin.DuplicatesForm', 'Comparing the songs...'))
        self.update_tabs()
        groups = find_in_database(self.manager, self.show_progress)
        if groups is None:
            return
        self.groups[OPEN] = groups
        self.load_other_groups()
        self.set_active(True)
        self.show_groups()

    def load_other_groups(self):
        """
        Find the groups which the user has already looked at
        """
        songs = self.manager.get_all_objects(Song, order_by_ref=Song.id)
        merged = {}
        for song in songs:
            if song.version_group and not song.temporary:
                merged.setdefault(song.version_group, []).append(song)
        open_ids = {song.id for group in self.groups[OPEN] for song in group}
        self.groups[MERGED] = sorted((group for group in merged.values()
                                      if len(group) > 1 and group[0].id not in open_ids),
                                     key=lambda group: get_default_song(group).title.lower())
        self.groups[SEPARATE] = find_separate_songs(songs, self.settings)

    def describe(self, songs):
        """
        Get the text of a group in the list
        """
        key = tuple(song.id for song in songs)
        if key not in self.descriptions:
            self.descriptions[key] = describe_difference(songs)
        title = (get_default_song(songs) if self.view == MERGED else songs[0]).title
        count = translate('SongsPlugin.DuplicatesForm', '{count} songs').format(count=len(songs))
        return f'{title}\n{count} \u00b7 {self.descriptions[key]}'

    def update_tabs(self):
        """
        Show how many groups there are
        """
        names = {OPEN: translate('SongsPlugin.DuplicatesForm', 'To check'),
                 MERGED: translate('SongsPlugin.DuplicatesForm', 'Merged'),
                 SEPARATE: translate('SongsPlugin.DuplicatesForm', 'Kept separate')}
        for index in range(self.tab_bar.count()):
            name = self.tab_bar.tabData(index)
            self.tab_bar.setTabText(index, f'{names[name]} ({len(self.groups[name])})')

    def show_groups(self, row=0):
        """
        Show the groups which the user wants to see

        :param row: The row to select
        """
        self.update_tabs()
        view, groups = self.view, self.groups[self.view]
        self.application.set_busy_cursor()
        try:
            self.group_list.blockSignals(True)
            self.group_list.clear()
            for songs in groups:
                self.group_list.addItem(self.describe(songs))
        finally:
            self.group_list.blockSignals(False)
            self.application.set_normal_cursor()
        self.group_list.setCurrentRow(min(row, len(groups) - 1))
        self.show_group(self.group_list.currentRow())
        for button, views in ((self.all_button, (OPEN,)), (self.apart_button, (OPEN,)),
                              (self.restore_button, (SEPARATE,)), (self.delete_button, (OPEN, MERGED)),
                              (self.merge_button, (OPEN, MERGED))):
            button.setVisible(view in views)
        self.all_button.setEnabled(bool(groups))
        self.merge_button.setText(translate('SongsPlugin.DuplicatesForm', 'Merge as Versions') if view == OPEN else
                                  translate('SongsPlugin.DuplicatesForm', 'Save Changes'))
        texts = {
            OPEN: translate('SongsPlugin.DuplicatesForm', 'Similar songs. Merged as versions they have one row in the '
                            'library, and no lyrics are lost.') if groups else
            translate('SongsPlugin.DuplicatesForm', 'There are no duplicates to check.'),
            MERGED: translate('SongsPlugin.DuplicatesForm', 'Songs with several versions. The default version can '
                              'still be changed.'),
            SEPARATE: translate('SongsPlugin.DuplicatesForm', 'Similar songs which are kept as different songs.')}
        self.state_label.setText(texts[view])

    def show_group(self, row):
        """
        Show the songs of a group

        :param row: The row in the list
        """
        self.songs = self.groups[self.view][row] if row >= 0 else []
        self.details.setEnabled(bool(self.songs))
        self.numbers = get_innari_songs(self.songs)
        default, source = None, None
        if self.view == MERGED and self.songs:
            default = get_default_song(self.songs)
            source = (get_innari_source(self.manager, default) or (None,))[0]
        elif self.songs:
            default, source = propose_songs(self.songs, self.settings.value(MASTER_KEY),
                                            self.settings.value(INNARI_MASTER_KEY))
        for button in self.default_buttons.buttons():
            self.default_buttons.removeButton(button)
        self.table.blockSignals(True)
        self.table.setRowCount(0)
        self.table.setRowCount(len(self.songs))
        self.include_boxes = []
        for index, song in enumerate(self.songs):
            button = QtWidgets.QRadioButton(self.table)
            button.setAccessibleName(translate('SongsPlugin.DuplicatesForm', 'Default version'))
            button.setChecked(song is default)
            self.default_buttons.addButton(button, index)
            button.clicked.connect(lambda _, row=index: self.on_default_clicked(row))
            self._add_button(index, DEFAULT_COLUMN, button)
            self._add_text(index, TITLE_COLUMN,
                           f'{song.title} \u2013 {song.version_name}' if song.version_name else song.title)
            self._add_text(index, BOOK_COLUMN, ', '.join(str(entry) for entry in song.songbook_entries))
            self._add_text(index, AUTHOR_COLUMN, ', '.join(author.display_name for author in song.authors))
            self._add_text(index, INNARI_COLUMN, str(self.numbers.get(song.id, '')))
            check_box = QtWidgets.QCheckBox(self.table)
            check_box.setAccessibleName(translate('SongsPlugin.DuplicatesForm', 'Include'))
            check_box.setChecked(True)
            check_box.toggled.connect(lambda _: self.update_state())
            self.include_boxes.append(check_box)
            self._add_button(index, INCLUDED_COLUMN, check_box)
        # Without one of two songs there is nothing left to do
        self.table.setColumnHidden(INCLUDED_COLUMN, len(self.songs) < 3 or self.view == SEPARATE)
        self.table.setColumnHidden(DEFAULT_COLUMN, self.view == SEPARATE)
        self.table.setColumnHidden(INNARI_COLUMN, not self.numbers)
        self.table.resizeRowsToContents()
        # The table is as high as its songs, the texts get the rest
        self.table.setFixedHeight(self.table.horizontalHeader().sizeHint().height() + 2 * self.table.frameWidth() + sum(
            self.table.rowHeight(index) for index in range(max(2, min(5, len(self.songs))))) + 4)
        self.table.blockSignals(False)
        if self.songs:
            self.table.setCurrentCell(next(index for index, song in enumerate(self.songs) if song is not default),
                                      TITLE_COLUMN)
        self.update_state(source)

    def _add_text(self, row, column, text):
        """
        Add a cell which can only be read
        """
        item = QtWidgets.QTableWidgetItem(text)
        item.setFlags(item.flags() & ~QtCore.Qt.ItemFlag.ItemIsEditable)
        item.setToolTip(text)
        self.table.setItem(row, column, item)

    def _add_button(self, row, column, button):
        """
        Add a cell with a button in its middle
        """
        widget = QtWidgets.QWidget(self.table)
        layout = QtWidgets.QHBoxLayout(widget)
        layout.setContentsMargins(6, 0, 6, 0)
        layout.addWidget(button, 0, QtCore.Qt.AlignmentFlag.AlignCenter)
        self.table.setCellWidget(row, column, widget)

    def on_default_clicked(self, row):
        """
        The user has chosen the default version. When it comes from Innari.it it is usually also the one shown there.
        """
        if self.table.currentRow() == row:
            self.table.setCurrentCell(next(index for index in range(len(self.songs)) if index != row), TITLE_COLUMN)
        self.update_state(self.numbers.get(self.songs[row].id))

    def get_default(self):
        """
        Get the default version
        """
        return self.songs[self.default_buttons.checkedId()]

    def get_others(self):
        """
        Get the other songs which are included
        """
        default = self.get_default()
        return [song for song, box in zip(self.songs, self.include_boxes) if box.isChecked() and song is not default]

    def update_state(self, source=None):
        """
        Only offer what makes sense

        :param source: The number of the song which is shown on Innari.it, or None to keep the one which is chosen
        """
        default_row = self.default_buttons.checkedId()
        for row, box in enumerate(self.include_boxes):
            box.setEnabled(row != default_row)
            if row == default_row:
                box.blockSignals(True)
                box.setChecked(True)
                box.blockSignals(False)
        others = self.get_others() if self.songs else []
        if source is None:
            source = self.source_combo_box.currentData()
        self.source_combo_box.clear()
        for song in [self.get_default(), *others] if self.songs else []:
            number = self.numbers.get(song.id)
            if number is not None and self.source_combo_box.findData(number) < 0:
                self.source_combo_box.addItem(f'{song.title} \u2013 {number}', number)
        self.source_combo_box.setCurrentIndex(max(0, self.source_combo_box.findData(source)))
        for widget in (self.source_label, self.source_combo_box):
            widget.setVisible(self.source_combo_box.count() > 1 and self.view != SEPARATE)
        for button in (self.merge_button, self.delete_button):
            button.setEnabled(bool(others))
        for button in (self.apart_button, self.restore_button):
            button.setEnabled(bool(self.songs))
        self.show_texts()

    def show_texts(self):
        """
        Show the text of the default version next to the one of the selected song
        """
        first = max(self.default_buttons.checkedId(), 0)
        second = self.table.currentRow()
        if second == first or not 0 <= second < len(self.songs):
            second = next((row for row in range(len(self.songs)) if row != first), -1)
        if not self.songs or second < 0:
            for widget in (self.difference_label, *self.title_labels, *self.text_browsers):
                widget.clear()
            return
        songs = self.songs[first], self.songs[second]
        self.difference_label.setText(describe_difference(songs) + (
            '. ' + translate('SongsPlugin.DuplicatesForm', 'The differences are highlighted.')
            if not have_same_lyrics(songs) else ''))
        for song, html, label, browser in zip(songs, compare(*songs), self.title_labels, self.text_browsers):
            details = [song.version_name] if song.version_name else [str(entry) for entry in song.songbook_entries]
            if song.id in self.numbers and not song.version_name:
                details.append(f'Innari.it {self.numbers[song.id]}')
            label.setText(f'{song.title} \u2013 {", ".join(details)}' if details else song.title)
            browser.setHtml(html)

    def save_copy(self):
        """
        Before the first change the database is copied

        :return: Was it possible?
        """
        if self.copy_path is None:
            try:
                self.copy_path = save_copy(self.manager, self.settings)
            except (OSError, sqlite3.Error) as error:
                log.exception('The songs could not be copied')
                critical_error_message_box(message=translate(
                    'SongsPlugin.DuplicatesForm', 'Nothing was changed, because the backup of the songs could not be '
                    'made: {error}').format(error=error), parent=self)
                return False
            self.copy_label.setText(translate('SongsPlugin.DuplicatesForm', 'Backup of the songs before the changes: '
                                              '{path}').format(path=self.copy_path))
            self.copy_label.show()
        return True

    def is_editing(self, songs):
        """
        The song editor would write back what it has read before
        """
        if not any(self.media_item.edit_song_form.is_editing(song.id) for song in songs):
            return False
        critical_error_message_box(message=translate(
            'SongsPlugin.DuplicatesForm', 'One of these songs is open in the song editor. Close it first.'),
            parent=self)
        return True

    def _merge(self, default, versions, deleted, source_id=None):
        """
        Change the songs of a group

        :return: Did it work?
        """
        deleted_ids = [song.id for song in deleted]
        links = get_innari_songs(versions)
        for song in versions:
            if not song.version_name and song.id in links:
                song.version_name = f'Innari.it {links[song.id]}'
        songs = merge_songs(self.manager, default, versions, deleted, source_id)
        if songs is None:
            self.manager.session.rollback()
            critical_error_message_box(message=translate('SongsPlugin.DuplicatesForm', 'The songs could not be saved.'),
                                       parent=self)
            return False
        for song in songs:
            song.init_on_load(True)
            Registry().execute('song_changed', song.id)
        log.info('Duplicates: %s are versions, %s were deleted', [song.id for song in songs], deleted_ids)
        return True

    def _finish_group(self, versions, deleted):
        """
        Do what the user has chosen for this group. The songs which are not included stay separate ones.
        """
        if self.is_editing(self.songs) or not self.save_copy():
            return
        default, source_id = self.get_default(), self.source_combo_box.currentData()
        staying = [default, *versions, *deleted]
        left = [song for song in self.songs if not any(song is other for other in staying)]
        if left:
            keep_apart(self.settings, [(one, other) for one in left for other in staying])
        if self._merge(default, versions, deleted, source_id if versions else None):
            self.remove_group()

    def on_merge_clicked(self):
        """
        The songs become versions of one song
        """
        self._finish_group(self.get_others(), [])

    def on_delete_clicked(self):
        """
        Only the default version stays
        """
        deleted = self.get_others()
        if self.is_editing(self.songs):
            return
        text = translate('SongsPlugin.DuplicatesForm', 'Delete these songs?') + '\n\n' + '\n'.join(
            f'{song.title} (Innari.it {self.numbers[song.id]})' if song.id in self.numbers else song.title
            for song in deleted)
        if any(get_kind([self.get_default(), song]) != SAME_TEXT for song in deleted):
            text += '\n\n' + translate('SongsPlugin.DuplicatesForm', 'They are not identical to the default version.')
        if QtWidgets.QMessageBox.question(self, UiStrings().ConfirmDelete, text) == \
                QtWidgets.QMessageBox.StandardButton.Yes:
            self._finish_group([], deleted)

    def on_apart_clicked(self):
        """
        The songs are not the same one. They are not proposed again.
        """
        keep_apart(self.settings, combinations(self.songs, 2))
        self.remove_group()

    def on_restore_clicked(self):
        """
        The songs are to be checked again
        """
        stop_keeping_apart(self.settings, self.songs)
        self.groups[OPEN].append(self.songs)
        self.groups[OPEN].sort(key=lambda songs: songs[0].title.lower())
        self.remove_group()

    def remove_group(self):
        """
        This group is done, go to the next one
        """
        row = self.group_list.currentRow()
        del self.groups[self.view][row]
        self.load_other_groups()
        self.show_groups(row)

    def on_all_clicked(self):
        """
        Make versions out of many groups at once
        """
        books, innari_books = set(), set()
        for song in self.manager.get_all_objects(Song):
            names = get_book_names(song)
            books |= names
            if get_innari_songs([song]):
                innari_books |= names
        groups = self.groups[OPEN]
        form = MergeAllForm(self, groups, books, innari_books)
        try:
            if form.exec() != QtWidgets.QDialog.DialogCode.Accepted:
                return
            chosen = form.chosen
        finally:
            form.deleteLater()
        if self.is_editing([song for number, *_ in chosen for song in groups[number]]) or not self.save_copy():
            return
        self.set_active(False)
        done = set()
        for count, (number, default, source_id) in enumerate(chosen):
            if not self._merge(default, [song for song in groups[number] if song is not default], [], source_id):
                break
            done.add(number)
            if not self.show_progress(count / len(chosen)):
                break
        self.groups[OPEN] = [group for number, group in enumerate(groups) if number not in done]
        if not self.is_closing:
            self.load_other_groups()
            self.set_active(True)
            self.show_groups()

    def done(self, result):
        """
        Show the songs as they are now
        """
        self.is_closing = True
        if self.copy_path:
            self.media_item.on_search_text_button_clicked()
            self.media_item.preview_controller.update_version_button()
        super().done(result)


def show_duplicates(media_item):
    """
    Show the songs which are there more than once

    :param media_item: The library of the songs
    """
    form = DuplicatesForm(media_item)
    try:
        form.exec()
    finally:
        form.deleteLater()
