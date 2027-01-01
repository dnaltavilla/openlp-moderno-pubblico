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
"""
The :mod:`~openlp.plugins.songs.forms.duplicatesform` module contains the window for the songs which are there more than
once. Three rules say what becomes of them, and the table shows the result for each song, where it can be changed.
"""
import logging
import sqlite3
from itertools import combinations

from PySide6 import QtCore, QtGui, QtWidgets
from sqlalchemy.orm import joinedload, selectinload

from openlp.core.common.i18n import UiStrings, translate
from openlp.core.common.mixins import RegistryProperties
from openlp.core.common.registry import Registry
from openlp.core.lib.ui import critical_error_message_box
from openlp.core.ui.icons import UiIcons
from openlp.core.ui.style import is_ui_theme_dark
from openlp.core.widgets.dialogs import fit_to_screen
from openlp.core.widgets.wheelguard import WheelGuard
from openlp.plugins.songs.lib.db import Song, SongBookEntry
from openlp.plugins.songs.lib.duplicates import SAME_TEXT, compare, describe_difference, find_in_database, \
    find_separate_songs, get_book_names, get_default_song, get_innari_songs, get_kind, get_words, have_same_lyrics, \
    keep_apart, merge_songs, save_copy, stop_keeping_apart
from openlp.plugins.songs.lib.mergerules import INNARI, OPENLP, SOURCE, TEXT, TITLE, MergedSongs, MergeRules, \
    apply_choice, divide, get_choice, get_source_books, has_many_sources, propose
from openlp.plugins.songs.lib.versions import get_sources, get_version_labels

log = logging.getLogger(__name__)

OPEN, MERGED, SEPARATE = 'open', 'merged', 'separate'
SONG_COLUMN, COUNT_COLUMN, TEXT_COLUMN, TITLE_COLUMN, SOURCE_COLUMN = range(5)
CHOICES = {TEXT_COLUMN: TEXT, TITLE_COLUMN: TITLE, SOURCE_COLUMN: SOURCE}
# What is known about a cell: whether it can be changed, and why it is marked
CAN_CHANGE, MARK = QtCore.Qt.ItemDataRole.UserRole + 1, QtCore.Qt.ItemDataRole.UserRole + 2
BY_HAND, MISSING = 'hand', 'missing'
LONGEST_TITLE = 255


class Group:
    """
    Some songs which are the same one, and what becomes of them
    """
    def __init__(self, songs, choice=None, chosen=None):
        """
        :param songs: The songs
        :param choice: The Choice
        :param chosen: What the user has chosen by hand, by its name
        """
        self.songs = songs
        self.choice = choice
        self.chosen = chosen or {}
        self.labels = get_version_labels(songs)
        self.numbers = get_innari_songs(songs)
        self.words = ' '.join(get_words(' '.join(
            [text for song in songs for text in (song.title, song.alternate_title, *sorted(get_book_names(song)))
             if text])))

    def get_label(self, song):
        """
        Get a name which tells a song apart from the others
        """
        label = self.labels[song.id]
        same = [other for other in self.songs if self.labels[other.id] == label]
        if len(same) < 2:
            return label
        # They are not merged yet, so they have no names
        return f'{song.title} ({same.index(song) + 1})' if len({other.title for other in same}) < len(same) else \
            song.title

    def get_source_text(self, number):
        """
        Get what stands for a song of Innari.it
        """
        song = next(song for song in self.songs if self.numbers.get(song.id) == number)
        books = ', '.join(sorted(get_book_names(song), key=str.lower))
        return f'{number} \u2013 {books or song.title}'


class ChoiceDelegate(QtWidgets.QStyledItemDelegate):
    """
    Draws the cells which can be changed like the lists which they open
    """
    def __init__(self, parent):
        """
        :param parent: The table
        """
        super().__init__(parent)
        # It only lends its looks
        self.combo_box = QtWidgets.QComboBox(parent)
        self.combo_box.hide()

    def paint(self, painter, option, index):
        """
        Draw a cell
        """
        if not index.data(CAN_CHANGE):
            super().paint(painter, option, index)
            return
        cell = QtWidgets.QStyleOptionViewItem(option)
        self.initStyleOption(cell, index)
        cell.text = ''
        style = option.widget.style()
        style.drawControl(QtWidgets.QStyle.ControlElement.CE_ItemViewItem, cell, painter, option.widget)
        box = QtWidgets.QStyleOptionComboBox()
        box.initFrom(self.combo_box)
        box.rect = option.rect.adjusted(3, 3, -3, -3)
        box.state = QtWidgets.QStyle.StateFlag.State_Enabled
        box.subControls = QtWidgets.QStyle.SubControl.SC_ComboBoxFrame | QtWidgets.QStyle.SubControl.SC_ComboBoxArrow
        painter.save()
        style.drawComplexControl(QtWidgets.QStyle.ComplexControl.CC_ComboBox, box, painter, self.combo_box)
        mark = index.data(MARK)
        font = QtGui.QFont(option.font)
        font.setBold(bool(mark))
        painter.setFont(font)
        painter.setPen(get_mark_color(mark) or self.combo_box.palette().color(QtGui.QPalette.ColorRole.Text))
        area = box.rect.adjusted(9, 0, -24, 0)
        text = QtGui.QFontMetrics(font).elidedText(index.data(), QtCore.Qt.TextElideMode.ElideRight, area.width())
        painter.drawText(area, QtCore.Qt.AlignmentFlag.AlignVCenter | QtCore.Qt.AlignmentFlag.AlignLeft, text)
        painter.restore()

    def sizeHint(self, option, index):
        """
        There is room for the frame of a list
        """
        size = super().sizeHint(option, index)
        return QtCore.QSize(size.width(), max(size.height(), self.combo_box.sizeHint().height() + 6))


def get_mark_color(mark):
    """
    Get the colour of a choice

    :param mark: BY_HAND, MISSING or nothing
    """
    if not mark:
        return None
    colors = {BY_HAND: ('#1d4fa3', '#8ab4f8'), MISSING: ('#b3261e', '#ff8a80')}[mark]
    return QtGui.QColor(colors[int(is_ui_theme_dark())])


class RulesPanel(QtWidgets.QFrame):
    """
    The three rules which are used for all the songs
    """
    changed = QtCore.Signal()

    def __init__(self, parent, rules):
        """
        :param parent: The parent
        :param rules: The MergeRules, which are changed here
        """
        super().__init__(parent)
        self.rules = rules
        self.setObjectName('options_panel')
        layout = QtWidgets.QHBoxLayout(self)
        layout.setSpacing(24)
        self.text_layout, self.titles_layout, self.sources_layout = (
            self._add_part(layout, title, text) for title, text in (
                (translate('SongsPlugin.DuplicatesForm', '1. Text to use'),
                 translate('SongsPlugin.DuplicatesForm', 'The version which opens from the library. The others stay '
                           'available.')),
                (translate('SongsPlugin.DuplicatesForm', '2. Title to show'),
                 translate('SongsPlugin.DuplicatesForm', 'For the songs which are also in these collections:')),
                (translate('SongsPlugin.DuplicatesForm', '3. Song to send to Innari.it'),
                 translate('SongsPlugin.DuplicatesForm', 'When a song is in more than one collection:'))))
        self.text_combo_box = self._make_combo_box(
            [(translate('SongsPlugin.DuplicatesForm', 'Already in OpenLP'), OPENLP), ('Innari.it', INNARI)],
            rules.text, self.on_text_changed)
        self.text_combo_box.setAccessibleName(translate('SongsPlugin.DuplicatesForm', '1. Text to use'))
        self.text_layout.addWidget(self.text_combo_box, 0, 0, 1, 2)
        self.title_boxes, self.source_boxes = {}, {}

    def _add_part(self, layout, title, text):
        """
        Add the place for a rule

        :return: The layout for its choices
        """
        column = QtWidgets.QVBoxLayout()
        column.setSpacing(6)
        title_label = QtWidgets.QLabel(title, self)
        font = QtGui.QFont(title_label.font())
        font.setBold(True)
        title_label.setFont(font)
        text_label = QtWidgets.QLabel(text, self)
        text_label.setWordWrap(True)
        column.addWidget(title_label)
        column.addWidget(text_label)
        grid = QtWidgets.QGridLayout()
        grid.setSpacing(6)
        grid.setColumnStretch(0, 1)
        grid.setColumnStretch(1, 1)
        column.addLayout(grid)
        column.addStretch()
        layout.addLayout(column, 1)
        return grid

    def _make_combo_box(self, items, value, on_changed):
        """
        Make a list for a rule
        """
        combo_box = QtWidgets.QComboBox(self)
        for text, data in items:
            combo_box.addItem(text, data)
        combo_box.setCurrentIndex(max(0, combo_box.findData(value)))
        combo_box.currentIndexChanged.connect(lambda _: on_changed(combo_box.currentData()))
        return combo_box

    def _fill(self, layout, boxes, rows):
        """
        Show one list for each row

        :param layout: The layout of the rule
        :param boxes: The dictionary for the lists
        :param rows: Tuples with the key, the text, the items, the value and what to do with a new one
        """
        while layout.count():
            layout.takeAt(0).widget().deleteLater()
        boxes.clear()
        for row, (key, text, items, value, on_changed) in enumerate(rows):
            label = QtWidgets.QLabel(text, self)
            label.setWordWrap(True)
            boxes[key] = self._make_combo_box(items, value, on_changed)
            boxes[key].setAccessibleName(text)
            layout.addWidget(label, row, 0)
            layout.addWidget(boxes[key], row, 1)

    def set_books(self, books, combinations_of_books):
        """
        Show the collections for which there is something to decide

        :param books: The names of the collections
        :param combinations_of_books: Sets of collections which have the same songs
        """
        if set(books) == set(self.title_boxes) and \
                {self.rules.get_key(names) for names in combinations_of_books} == set(self.source_boxes):
            return
        title_items = [(translate('SongsPlugin.DuplicatesForm', 'Title in OpenLP'), OPENLP),
                       (translate('SongsPlugin.DuplicatesForm', 'Title on Innari.it'), INNARI)]
        self._fill(self.titles_layout, self.title_boxes, [
            (name, name, title_items, self.rules.titles.get(name, OPENLP),
             lambda value, name=name: self.on_changed(self.rules.titles, name, value))
            for name in sorted(books, key=str.lower)])
        rows = []
        for names in sorted(combinations_of_books, key=self.rules.get_key):
            key, names = self.rules.get_key(names), sorted(names, key=str.lower)
            rows.append((key, key, [(translate('SongsPlugin.DuplicatesForm', 'Ask for each song'), ''),
                                    *((name, name) for name in names)], self.rules.sources.get(key, ''),
                         lambda value, key=key: self.on_changed(self.rules.sources, key, value)))
        self._fill(self.sources_layout, self.source_boxes, rows)

    def on_text_changed(self, value):
        """
        Another text is used
        """
        self.rules.text = value
        self.changed.emit()

    def on_changed(self, rules, key, value):
        """
        Another title or another song is used for a collection
        """
        rules[key] = value
        self.changed.emit()


class ChangesForm(QtWidgets.QDialog):
    """
    Shows what is going to change before the rules are used for all the songs
    """
    def __init__(self, parent, text, changes, button_text):
        """
        :param parent: The window with the songs
        :param text: What is going to happen
        :param changes: Tuples with the song, what changes, how it is now and how it is going to be
        :param button_text: The text of the button which does it
        """
        super().__init__(parent, QtCore.Qt.WindowType.WindowSystemMenuHint |
                         QtCore.Qt.WindowType.WindowTitleHint | QtCore.Qt.WindowType.WindowCloseButtonHint)
        self.setObjectName('changes_form')
        self.setWindowTitle(translate('SongsPlugin.DuplicatesForm', 'Apply the Rules'))
        self.setWindowIcon(UiIcons().clone)
        layout = QtWidgets.QVBoxLayout(self)
        self.label = QtWidgets.QLabel(text, self)
        self.label.setWordWrap(True)
        layout.addWidget(self.label)
        self.tree = QtWidgets.QTreeWidget(self)
        self.tree.setRootIsDecorated(False)
        self.tree.setUniformRowHeights(True)
        self.tree.setHeaderLabels([translate('SongsPlugin.DuplicatesForm', 'Song'),
                                   translate('SongsPlugin.DuplicatesForm', 'What'),
                                   translate('SongsPlugin.DuplicatesForm', 'Now'),
                                   translate('SongsPlugin.DuplicatesForm', 'Then')])
        self.tree.addTopLevelItems([QtWidgets.QTreeWidgetItem(list(change)) for change in changes])
        for column, width in enumerate((220, 130, 240)):
            self.tree.setColumnWidth(column, width)
        self.tree.setVisible(bool(changes))
        layout.addWidget(self.tree, 1)
        self.button_box = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.StandardButton.Cancel, self)
        self.apply_button = self.button_box.addButton(button_text, QtWidgets.QDialogButtonBox.ButtonRole.AcceptRole)
        self.apply_button.setDefault(True)
        self.button_box.accepted.connect(self.accept)
        self.button_box.rejected.connect(self.reject)
        layout.addWidget(self.button_box)
        fit_to_screen(self, QtCore.QSize(860, 520 if changes else 180))


class DuplicatesForm(QtWidgets.QDialog, RegistryProperties):
    """
    Shows the songs which are there more than once. Nothing is changed before the user wants it.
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
        self.rules = MergeRules.load(self.settings)
        self.state = MergedSongs(self.manager)
        self.groups = {OPEN: [], MERGED: [], SEPARATE: []}
        # The groups of the rows
        self.rows = []
        # How the merged songs were before the last change
        self.undo_steps = []
        self.copy_path = None
        self.is_closing = False
        self.is_stopped = False
        self.setObjectName('duplicates_form')
        self.setWindowTitle(translate('SongsPlugin.DuplicatesForm', 'Manage Duplicates'))
        self.setWindowIcon(UiIcons().clone)
        fit_to_screen(self, QtCore.QSize(1180, 760))
        layout = QtWidgets.QVBoxLayout(self)
        self.rules_panel = RulesPanel(self, self.rules)
        layout.addWidget(self.rules_panel)
        self._add_filters(layout)
        self.splitter = QtWidgets.QSplitter(QtCore.Qt.Orientation.Vertical, self)
        self.splitter.setChildrenCollapsible(False)
        self._add_table()
        self._add_texts()
        self.splitter.setStretchFactor(0, 3)
        self.splitter.setStretchFactor(1, 2)
        layout.addWidget(self.splitter, 1)
        self.progress_bar = QtWidgets.QProgressBar(self)
        layout.addWidget(self.progress_bar)
        self._add_buttons(layout)
        self.copy_label = QtWidgets.QLabel(self)
        self.copy_label.setWordWrap(True)
        self.copy_label.setTextInteractionFlags(QtCore.Qt.TextInteractionFlag.TextSelectableByMouse)
        self.copy_label.hide()
        layout.addWidget(self.copy_label)
        self.wheel_guard = WheelGuard(self)
        self.wheel_guard.protect(self.rules_panel)
        self.rules_panel.changed.connect(self.on_rules_changed)
        self.set_active(False)
        QtCore.QTimer.singleShot(0, self.search)

    def _add_filters(self, layout):
        """
        Add what decides which songs are shown
        """
        row = QtWidgets.QHBoxLayout()
        self.tab_bar = QtWidgets.QTabBar(self)
        self.tab_bar.setDrawBase(False)
        self.tab_bar.setExpanding(False)
        self.tab_bar.setUsesScrollButtons(False)
        self.tab_bar.setElideMode(QtCore.Qt.TextElideMode.ElideNone)
        for name in self.groups:
            self.tab_bar.setTabData(self.tab_bar.addTab(''), name)
        row.addWidget(self.tab_bar)
        row.addStretch()
        self.search_edit = QtWidgets.QLineEdit(self)
        self.search_edit.setPlaceholderText(translate('SongsPlugin.DuplicatesForm', 'Search a song or a collection'))
        self.search_edit.setAccessibleName(self.search_edit.placeholderText())
        self.search_edit.setClearButtonEnabled(True)
        self.search_edit.setMinimumWidth(160)
        row.addWidget(self.search_edit)
        self.missing_check_box = QtWidgets.QCheckBox(self)
        row.addWidget(self.missing_check_box)
        self.all_button = QtWidgets.QPushButton(self)
        self.all_button.setAutoDefault(False)
        row.addWidget(self.all_button)
        layout.addLayout(row)
        self.tab_bar.currentChanged.connect(lambda _: self.show_groups())
        self.search_edit.textChanged.connect(lambda _: self.filter_groups())
        self.missing_check_box.toggled.connect(lambda _: self.filter_groups())
        self.all_button.clicked.connect(self.on_all_clicked)

    def _add_table(self):
        """
        Add the songs
        """
        widget = QtWidgets.QWidget(self.splitter)
        layout = QtWidgets.QVBoxLayout(widget)
        layout.setContentsMargins(0, 0, 0, 0)
        self.table = QtWidgets.QTableWidget(0, 5, widget)
        self.table.setObjectName('duplicates_table')
        self.table.setHorizontalHeaderLabels([
            translate('SongsPlugin.DuplicatesForm', 'Song'), translate('SongsPlugin.DuplicatesForm', 'Versions'),
            translate('SongsPlugin.DuplicatesForm', 'Text to use'), translate('SongsPlugin.DuplicatesForm', 'Title'),
            translate('SongsPlugin.DuplicatesForm', 'On Innari.it')])
        self.table.verticalHeader().hide()
        self.table.setShowGrid(False)
        self.table.setWordWrap(False)
        self.table.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QtWidgets.QAbstractItemView.SelectionMode.ExtendedSelection)
        self.table.setEditTriggers(QtWidgets.QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setVerticalScrollMode(QtWidgets.QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.delegate = ChoiceDelegate(self.table)
        self.table.setItemDelegate(self.delegate)
        header = self.table.horizontalHeader()
        header.setHighlightSections(False)
        header.setDefaultAlignment(QtCore.Qt.AlignmentFlag.AlignLeft | QtCore.Qt.AlignmentFlag.AlignVCenter)
        header.setSectionResizeMode(QtWidgets.QHeaderView.ResizeMode.Stretch)
        # Its texts are shorter than its title. Looking at the contents again for every new cell takes many seconds.
        header.setSectionResizeMode(COUNT_COLUMN, QtWidgets.QHeaderView.ResizeMode.Fixed)
        header.resizeSection(COUNT_COLUMN, header.sectionSizeHint(COUNT_COLUMN) + 8)
        self.table.verticalHeader().setDefaultSectionSize(self.delegate.combo_box.sizeHint().height() + 8)
        layout.addWidget(self.table)
        self.state_label = QtWidgets.QLabel(widget)
        self.state_label.setWordWrap(True)
        layout.addWidget(self.state_label)
        self.table.itemSelectionChanged.connect(self.on_selection_changed)
        self.table.cellClicked.connect(self.on_cell_clicked)
        self.table.installEventFilter(self)

    def _add_texts(self):
        """
        Add the two texts which are compared
        """
        self.details = QtWidgets.QWidget(self.splitter)
        layout = QtWidgets.QGridLayout(self.details)
        layout.setContentsMargins(0, 0, 0, 0)
        self.default_label = QtWidgets.QLabel(self.details)
        self.default_label.setTextFormat(QtCore.Qt.TextFormat.PlainText)
        self.version_combo_box = QtWidgets.QComboBox(self.details)
        self.version_combo_box.setAccessibleName(translate('SongsPlugin.DuplicatesForm', 'Version to compare'))
        self.version_combo_box.setSizeAdjustPolicy(
            QtWidgets.QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        layout.addWidget(self.default_label, 0, 0)
        layout.addWidget(self.version_combo_box, 0, 1)
        self.text_browsers = [QtWidgets.QTextBrowser(self.details) for _ in range(2)]
        for column, browser in enumerate(self.text_browsers):
            layout.addWidget(browser, 1, column)
            layout.setColumnStretch(column, 1)
        self.difference_label = QtWidgets.QLabel(self.details)
        layout.addWidget(self.difference_label, 2, 0, 1, 2)
        layout.setRowStretch(1, 1)
        # Both texts are moved together
        bars = [browser.verticalScrollBar() for browser in self.text_browsers]
        for bar, other in (bars, bars[::-1]):
            bar.valueChanged.connect(other.setValue)
        self.version_combo_box.currentIndexChanged.connect(lambda _: self.show_texts())

    def _add_buttons(self, layout):
        """
        Add what can be done with the selected songs
        """
        row = QtWidgets.QHBoxLayout()
        self.merge_button = QtWidgets.QPushButton(
            UiIcons().clone, translate('SongsPlugin.DuplicatesForm', 'Merge'), self)
        self.merge_button.setToolTip(translate(
            'SongsPlugin.DuplicatesForm', 'They get one row in the library. No text is lost.'))
        self.divide_button = QtWidgets.QPushButton(translate('SongsPlugin.DuplicatesForm', 'Divide'), self)
        self.divide_button.setToolTip(translate(
            'SongsPlugin.DuplicatesForm', 'They become separate songs again, with the titles which they had before.'))
        self.restore_button = QtWidgets.QPushButton(translate('SongsPlugin.DuplicatesForm', 'Propose Again'), self)
        self.restore_button.setToolTip(translate(
            'SongsPlugin.DuplicatesForm', 'Move them back to the songs to merge'))
        self.more_button = QtWidgets.QPushButton(translate('SongsPlugin.DuplicatesForm', 'More'), self)
        self.more_menu = QtWidgets.QMenu(self.more_button)
        self.more_button.setMenu(self.more_menu)
        self.more_menu.aboutToShow.connect(self.fill_menu)
        self.undo_button = QtWidgets.QPushButton(
            UiIcons().undo, translate('SongsPlugin.DuplicatesForm', 'Undo the Last Change'), self)
        self.stop_button = QtWidgets.QPushButton(translate('SongsPlugin.DuplicatesForm', 'Stop'), self)
        self.close_button = QtWidgets.QPushButton(translate('SongsPlugin.DuplicatesForm', 'Close'), self)
        for button, action in ((self.merge_button, self.on_merge_clicked),
                               (self.divide_button, self.on_divide_clicked),
                               (self.restore_button, self.on_restore_clicked), (self.more_button, None),
                               (self.undo_button, self.on_undo_clicked), (None, None),
                               (self.stop_button, self.on_stop_clicked), (self.close_button, self.reject)):
            if button is None:
                row.addStretch()
                continue
            button.setAutoDefault(False)
            if action:
                button.clicked.connect(action)
            row.addWidget(button)
        self.stop_button.hide()
        layout.addLayout(row)

    @property
    def view(self):
        """
        Which songs are shown?
        """
        return self.tab_bar.tabData(self.tab_bar.currentIndex())

    def set_active(self, is_active):
        """
        While it works only the window can be closed
        """
        self.progress_bar.setVisible(not is_active)
        for widget in (self.rules_panel, self.tab_bar, self.search_edit, self.missing_check_box, self.splitter,
                       self.all_button, self.merge_button, self.divide_button, self.restore_button, self.more_button,
                       self.undo_button):
            widget.setEnabled(is_active)

    def show_progress(self, part):
        """
        Show how much is done

        :param part: From 0 to 1
        :return: Go on?
        """
        self.progress_bar.setValue(round(part * 100))
        QtWidgets.QApplication.processEvents()
        return not self.is_closing and not self.is_stopped

    def search(self):
        """
        Look at all the songs
        """
        self.state_label.setText(translate('SongsPlugin.DuplicatesForm', 'Comparing the songs...'))
        self.update_tabs()
        groups = find_in_database(self.manager, self.show_progress)
        if groups is None:
            return
        self.groups[OPEN] = [Group(songs) for songs in groups]
        self.load_other_groups()
        self.propose_all()
        self.set_active(True)
        if not self.groups[OPEN] and self.groups[MERGED]:
            # They are shown below, and not twice
            self.tab_bar.blockSignals(True)
            self.tab_bar.setCurrentIndex(list(self.groups).index(MERGED))
            self.tab_bar.blockSignals(False)
        self.show_groups()

    def load_other_groups(self):
        """
        Find the songs which are merged, and the ones which are kept separate
        """
        # With their books: asking for those of each song takes much longer
        songs = self.manager.session.query(Song).options(
            selectinload(Song.songbook_entries).options(joinedload(SongBookEntry.songbook))).order_by(Song.id).all()
        merged = {}
        for song in songs:
            if song.version_group and not song.temporary:
                merged.setdefault(song.version_group, []).append(song)
        open_ids = {song.id for group in self.groups[OPEN] for song in group.songs}
        sources = get_sources()
        self.groups[MERGED] = sorted((self.read_group(group, sources) for group in merged.values()
                                      if len(group) > 1 and group[0].id not in open_ids), key=self.get_sort_key)
        self.groups[SEPARATE] = [Group(group) for group in find_separate_songs(songs, self.settings)]
        groups = self.groups[OPEN] + self.groups[MERGED]
        books = [(get_source_books(group.songs), has_many_sources(group.songs)) for group in groups]
        self.rules_panel.set_books(set().union(*(names for names, _ in books)),
                                   {frozenset(names) for names, has_many in books if has_many and len(names) > 1})
        self.wheel_guard.protect(self.rules_panel)

    def read_group(self, songs, sources):
        """
        Get what was chosen for songs which are merged

        :param songs: The songs
        :param sources: See get_sources
        """
        choice, chosen = get_choice(songs, self.state, sources), self.state.get_chosen(songs[0])
        values = {TEXT: choice.default, TITLE: choice.title, SOURCE: choice.source}
        return Group(songs, choice, {name: value for name, value in values.items() if name in chosen})

    @staticmethod
    def get_sort_key(group):
        """
        The songs are sorted by the title which the library shows
        """
        song = get_default_song(group.songs)
        return get_words(group.choice.title if group.choice else song.title), song.id

    def propose_all(self):
        """
        Use the rules for the songs which are not merged yet
        """
        for group in self.groups[OPEN]:
            group.choice = propose(group.songs, self.rules, self.state, chosen=group.chosen)

    def update_tabs(self):
        """
        Show how many songs there are
        """
        names = {OPEN: translate('SongsPlugin.DuplicatesForm', 'To merge'),
                 MERGED: translate('SongsPlugin.DuplicatesForm', 'Merged'),
                 SEPARATE: translate('SongsPlugin.DuplicatesForm', 'Kept separate')}
        for index in range(self.tab_bar.count()):
            name = self.tab_bar.tabData(index)
            self.tab_bar.setTabText(index, f'{names[name]} ({len(self.groups[name])})')

    def show_groups(self, row=0):
        """
        Show the songs which the user wants to see

        :param row: The row to select
        """
        self.update_tabs()
        view = self.view
        self.rows = list(self.groups[view])
        self.table.blockSignals(True)
        self.table.setUpdatesEnabled(False)
        try:
            self.table.clearContents()
            self.table.setRowCount(len(self.rows))
            for index in range(len(self.rows)):
                self.show_row(index)
            for column in CHOICES:
                self.table.setColumnHidden(column, view == SEPARATE)
            self.table.setColumnHidden(SOURCE_COLUMN, view == SEPARATE or not any(group.numbers for group in self.rows))
        finally:
            self.table.setUpdatesEnabled(True)
            self.table.blockSignals(False)
        for widget, views in ((self.all_button, (OPEN, MERGED)), (self.merge_button, (OPEN,)),
                              (self.divide_button, (MERGED,)), (self.restore_button, (SEPARATE,)),
                              (self.more_button, (OPEN, MERGED)), (self.undo_button, (MERGED,))):
            widget.setVisible(view in views)
        self.all_button.setText(translate('SongsPlugin.DuplicatesForm', 'Merge All...') if view == OPEN else
                                translate('SongsPlugin.DuplicatesForm', 'Apply the Rules to All...'))
        self.undo_button.setEnabled(bool(self.undo_steps))
        self.update_state()
        self.filter_groups(min(row, len(self.rows) - 1))

    def update_state(self):
        """
        Tell what the list shows
        """
        count = sum(bool(group.choice and group.choice.is_open) for group in self.rows)
        self.missing_check_box.setVisible(self.view != SEPARATE and (count > 0 or self.missing_check_box.isChecked()))
        self.missing_check_box.setText(
            translate('SongsPlugin.DuplicatesForm', 'Only to choose ({count})').format(count=count))
        if not count:
            self.missing_check_box.setChecked(False)
        by_hand = translate('SongsPlugin.DuplicatesForm', 'In blue: what you have chosen by hand. The rules do not '
                            'change it.')
        self.state_label.setText({
            OPEN: translate('SongsPlugin.DuplicatesForm', 'Nothing changes until you merge them.') + ' ' + by_hand
            if self.rows else translate('SongsPlugin.DuplicatesForm', 'There are no songs to merge.'),
            MERGED: translate('SongsPlugin.DuplicatesForm', 'A change is saved at once.') + ' ' + by_hand,
            SEPARATE: translate('SongsPlugin.DuplicatesForm', 'Similar songs which are kept as different songs.')
        }[self.view])

    def show_row(self, row):
        """
        Show some songs

        :param row: Their row
        """
        group = self.rows[row]
        choice = group.choice
        title = choice.title if choice and self.view == MERGED else get_default_song(group.songs).title
        texts = {SONG_COLUMN: title, COUNT_COLUMN: str(len(group.songs))}
        if choice:
            texts.update({TEXT_COLUMN: group.get_label(choice.default), TITLE_COLUMN: choice.title, SOURCE_COLUMN:
                          translate('SongsPlugin.DuplicatesForm', 'To choose') if choice.is_open else
                          group.get_source_text(choice.source) if choice.source is not None else '\u2013'})
        for column, text in texts.items():
            item = QtWidgets.QTableWidgetItem(text)
            name = CHOICES.get(column)
            can_change = bool(name) and (name != SOURCE or has_many_sources(group.songs))
            item.setData(CAN_CHANGE, can_change)
            if can_change:
                item.setData(MARK, MISSING if name == SOURCE and choice.is_open else
                             BY_HAND if name in group.chosen else None)
            item.setToolTip(text)
            self.table.setItem(row, column, item)

    def filter_groups(self, row=0):
        """
        Hide the songs which are not wanted

        :param row: The row to select, or the next one which is shown
        """
        words, shown = get_words(self.search_edit.text()), []
        for index, group in enumerate(self.rows):
            is_wanted = all(word in group.words for word in words) and (
                not self.missing_check_box.isChecked() or bool(group.choice and group.choice.is_open))
            self.table.setRowHidden(index, not is_wanted)
            if is_wanted:
                shown.append(index)
        self.table.blockSignals(True)
        self.table.clearSelection()
        if shown:
            row = next((index for index in shown if index >= row), shown[-1])
            self.table.setCurrentCell(row, SONG_COLUMN)
            self.table.selectRow(row)
        self.table.blockSignals(False)
        self.all_button.setEnabled(bool(shown))
        self.on_selection_changed()

    def get_shown(self):
        """
        Get the groups which are not hidden
        """
        return [group for index, group in enumerate(self.rows) if not self.table.isRowHidden(index)]

    def get_selected(self):
        """
        Get the groups which are selected
        """
        rows = sorted({index.row() for index in self.table.selectedIndexes()})
        return [self.rows[row] for row in rows if not self.table.isRowHidden(row)]

    def get_group(self):
        """
        Get the only group which is selected, or None
        """
        selected = self.get_selected()
        return selected[0] if len(selected) == 1 else None

    def on_selection_changed(self):
        """
        Only offer what can be done
        """
        selected, group = self.get_selected(), self.get_group()
        for button in (self.divide_button, self.restore_button, self.more_button):
            button.setEnabled(bool(selected))
        self.merge_button.setEnabled(any(not one.choice.is_open for one in selected if one.choice))
        self.details.setEnabled(group is not None)
        self.version_combo_box.blockSignals(True)
        self.version_combo_box.clear()
        if group:
            first = self.get_first(group)
            for song in group.songs:
                if song is not first:
                    self.version_combo_box.addItem(self.describe(group, song), song.id)
        self.version_combo_box.blockSignals(False)
        self.show_texts()

    @staticmethod
    def get_first(group):
        """
        Get the song whose text is used
        """
        return group.choice.default if group.choice else group.songs[0]

    @staticmethod
    def describe(group, song):
        """
        Get the title and the origin of a song
        """
        label = group.get_label(song)
        return label if label.startswith(song.title) else f'{label}: {song.title}'

    def show_texts(self):
        """
        Show the text which is used next to another one
        """
        group = self.get_group()
        song_id = self.version_combo_box.currentData()
        if not group or song_id is None:
            for widget in (self.default_label, self.difference_label, *self.text_browsers):
                widget.clear()
            count = len(self.get_selected())
            if count > 1:
                self.default_label.setText(translate(
                    'SongsPlugin.DuplicatesForm', '{count} songs are selected').format(count=count))
            return
        songs = self.get_first(group), next(song for song in group.songs if song.id == song_id)
        self.default_label.setText(self.describe(group, songs[0]))
        self.difference_label.setText(describe_difference(songs) + (
            '. ' + translate('SongsPlugin.DuplicatesForm', 'The differences are highlighted.')
            if not have_same_lyrics(songs) else ''))
        for browser, html in zip(self.text_browsers, compare(*songs)):
            browser.setHtml(html)

    def eventFilter(self, watched, event):
        """
        The lists open with the keyboard too
        """
        keys = QtCore.Qt.Key
        if watched is self.table and event.type() == QtCore.QEvent.Type.KeyPress and \
                event.key() in (keys.Key_Return, keys.Key_Enter, keys.Key_F2, keys.Key_Space):
            self.open_choices(self.table.currentRow(), self.table.currentColumn())
            return True
        return super().eventFilter(watched, event)

    def on_cell_clicked(self, row, column):
        """
        Open the list of a cell, unless the user selects more rows
        """
        if not QtWidgets.QApplication.keyboardModifiers() & (
                QtCore.Qt.KeyboardModifier.ControlModifier | QtCore.Qt.KeyboardModifier.ShiftModifier):
            self.open_choices(row, column)

    def make_menu(self, group, name):
        """
        Make the list of a cell

        :param group: The group
        :param name: What is chosen
        """
        menu = QtWidgets.QMenu(self.table)
        if name == TEXT:
            choices = [(self.describe(group, song), song, song is group.choice.default) for song in group.songs]
        elif name == TITLE:
            titles = [self.state.get_own_title(song)[0] for song in group.songs]
            choices = [(title, title, title == group.choice.title)
                       for title in dict.fromkeys([*titles, group.choice.title])]
        else:
            choices = [(group.get_source_text(number), number, number == group.choice.source)
                       for number in dict.fromkeys(group.numbers.values())]
        for text, value, is_checked in choices:
            action = menu.addAction(text.replace('&', '&&'))
            action.setCheckable(True)
            action.setChecked(is_checked)
            action.triggered.connect(lambda _, value=value: self.choose(group, name, value))
        menu.addSeparator()
        if name == TITLE:
            menu.addAction(translate('SongsPlugin.DuplicatesForm', 'Another Title...')).triggered.connect(
                lambda: self.ask_title(group))
        if name in group.chosen:
            menu.addAction(translate('SongsPlugin.DuplicatesForm', 'Follow the Rules')).triggered.connect(
                lambda: self.choose(group, name, None))
        return menu

    def open_choices(self, row, column):
        """
        Open the list of a cell

        :param row: The row
        :param column: The column
        """
        item = self.table.item(row, column) if row >= 0 else None
        if item is None or not item.data(CAN_CHANGE):
            return
        rect = self.table.visualItemRect(item)
        menu = self.make_menu(self.rows[row], CHOICES[column])
        menu.setMinimumWidth(rect.width())
        menu.exec(self.table.viewport().mapToGlobal(rect.bottomLeft()))
        menu.deleteLater()

    def ask_title(self, group):
        """
        Ask for a title which none of the songs has
        """
        title, is_ok = QtWidgets.QInputDialog.getText(
            self, translate('SongsPlugin.DuplicatesForm', 'Another Title'),
            translate('SongsPlugin.DuplicatesForm', 'Title in the library:'), QtWidgets.QLineEdit.EchoMode.Normal,
            group.choice.title)
        if is_ok and title.strip():
            self.choose(group, TITLE, title.strip()[:LONGEST_TITLE])

    def choose(self, group, name, value):
        """
        The user has chosen something for one song

        :param group: The group
        :param name: What was chosen
        :param value: The choice, or None to follow the rules again
        """
        chosen = {key: one for key, one in group.chosen.items() if key != name}
        if value is not None:
            chosen[name] = value
        is_merged = self.view == MERGED
        choice = propose(group.songs, self.rules, self.state, group.choice if is_merged else None, chosen)
        if is_merged and value is not None:
            # Only this one changes, whatever the rules say
            choice = group.choice._replace(**{{TEXT: 'default', TITLE: 'title', SOURCE: 'source'}[name]: value})
            choice = choice._replace(is_open=choice.source is None and has_many_sources(group.songs))
        row = next(index for index, one in enumerate(self.rows) if one is group)
        if is_merged:
            if self.is_editing([group]) or not self.save_copy():
                return
            step = [self.remember(group)]
            if not self.apply(group, choice, chosen):
                return
            self.undo_steps.append(step)
            self.undo_button.setEnabled(True)
        group.choice, group.chosen = choice, chosen
        self.show_row(row)
        self.update_state()
        self.on_selection_changed()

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

    def is_editing(self, groups):
        """
        The song editor would write back what it has read before
        """
        if not any(self.media_item.edit_song_form.is_editing(song.id) for group in groups for song in group.songs):
            return False
        critical_error_message_box(message=translate(
            'SongsPlugin.DuplicatesForm', 'One of these songs is open in the song editor. Close it first.'),
            parent=self)
        return True

    def tell_changed(self, songs):
        """
        The songs are read again wherever they are shown
        """
        for song in songs:
            song.init_on_load(True)
            Registry().execute('song_changed', song.id)

    def finish(self, is_saved, songs):
        """
        Tell everyone what has changed, or the user that it did not work

        :param is_saved: Did it work?
        :param songs: The songs
        """
        if not is_saved:
            self.manager.session.rollback()
            critical_error_message_box(message=translate('SongsPlugin.DuplicatesForm', 'The songs could not be saved.'),
                                       parent=self)
            return False
        self.tell_changed(songs)
        return True

    def apply(self, group, choice, chosen):
        """
        Merge songs, or change songs which are merged

        :param group: The group
        :param choice: The Choice
        :param chosen: What the user has chosen by hand
        :return: Did it work?
        """
        return self.finish(apply_choice(self.manager, group.songs, choice, self.state, set(chosen)), group.songs)

    def remember(self, group):
        """
        Get what is needed to undo a change
        """
        return [song.id for song in group.songs], group.choice, dict(group.chosen)

    def work(self, groups, action):
        """
        Do something with many groups. The user can stop it, and what is done until then stays.

        :param groups: The groups
        :param action: What to do with each of them. It returns whether it worked.
        :return: The groups which are done
        """
        done = []
        self.is_stopped = False
        self.set_active(False)
        self.stop_button.show()
        # Otherwise all the songs are read again after each of them is saved
        session = self.manager.session()
        expire_on_commit, session.expire_on_commit = session.expire_on_commit, False
        try:
            for count, group in enumerate(groups, 1):
                if not action(group):
                    break
                done.append(group)
                if not self.show_progress(count / len(groups)):
                    break
        finally:
            session.expire_on_commit = expire_on_commit
            self.stop_button.hide()
            if not self.is_closing:
                self.set_active(True)
        return done

    def on_stop_clicked(self):
        """
        Stop after the song which is being changed now
        """
        self.is_stopped = True

    def merge(self, groups):
        """
        Merge some songs. Those for which the user has to choose something stay in the list.

        :param groups: The groups
        """
        groups = [group for group in groups if not group.choice.is_open]
        if not groups or self.is_editing(groups) or not self.save_copy():
            return
        row = self.table.currentRow()
        done = self.work(groups, lambda group: self.apply(group, group.choice, group.chosen))
        log.info('%s groups of songs were merged', len(done))
        self.remove_open(done, row)

    def remove_open(self, groups, row):
        """
        Some songs are not in the list any more

        :param groups: The groups
        :param row: The row which was selected
        """
        if self.is_closing:
            return
        self.groups[OPEN] = [group for group in self.groups[OPEN] if not any(group is other for other in groups)]
        self.load_other_groups()
        self.show_groups(max(0, row))

    def on_merge_clicked(self):
        """
        Merge the selected songs
        """
        self.merge(self.get_selected())

    def on_rules_changed(self):
        """
        The rules are used at once for the songs which are not merged yet
        """
        self.rules.save(self.settings)
        self.propose_all()
        if self.view == OPEN:
            self.show_groups(max(0, self.table.currentRow()))

    def on_all_clicked(self):
        """
        Use the rules for all the songs which are shown
        """
        groups = self.get_shown()
        if self.view == OPEN:
            self.merge_all(groups)
        else:
            self.apply_rules(groups)

    def ask(self, text, changes, button_text):
        """
        Show what is going to happen

        :return: Does the user want it?
        """
        form = ChangesForm(self, text, changes, button_text)
        try:
            return form.exec() == QtWidgets.QDialog.DialogCode.Accepted
        finally:
            form.deleteLater()

    def get_missing_text(self, count):
        """
        Tell how many songs are left out
        """
        return ' ' + translate('SongsPlugin.DuplicatesForm', 'To choose first, so they stay as they are: {count}.'
                               ).format(count=count) if count else ''

    def merge_all(self, groups):
        """
        Merge all the songs which are shown

        :param groups: The groups
        """
        ready = [group for group in groups if not group.choice.is_open]
        text = translate('SongsPlugin.DuplicatesForm', 'Songs to merge: {count}. They get one row in the library, and '
                         'no text is lost.').format(count=len(ready)) + self.get_missing_text(len(groups) - len(ready))
        if not ready:
            QtWidgets.QMessageBox.information(self, self.windowTitle(), translate(
                'SongsPlugin.DuplicatesForm', 'Choose first which song is sent to Innari.it.'))
        elif self.ask(text, [], translate('SongsPlugin.DuplicatesForm', 'Merge')):
            self.merge(ready)

    def get_changes(self, group, choice):
        """
        Get what is different in a choice, to show it
        """
        now, changes = group.choice, []
        if choice.default is not now.default:
            changes.append((translate('SongsPlugin.DuplicatesForm', 'Text to use'), group.get_label(now.default),
                            group.get_label(choice.default)))
        if choice.title != now.title:
            changes.append((translate('SongsPlugin.DuplicatesForm', 'Title'), now.title, choice.title))
        if choice.source != now.source:
            changes.append((translate('SongsPlugin.DuplicatesForm', 'On Innari.it'), *(
                translate('SongsPlugin.DuplicatesForm', 'To choose') if source is None else
                group.get_source_text(source) for source in (now.source, choice.source))))
        return [(now.title, *change) for change in changes]

    def apply_rules(self, groups):
        """
        Use the rules for songs which are merged

        :param groups: The groups
        """
        changes, choices, missing = [], {}, 0
        for group in groups:
            choice = propose(group.songs, self.rules, self.state, group.choice, group.chosen)
            missing += choice.is_open
            different = self.get_changes(group, choice)
            if different:
                changes.extend(different)
                choices[id(group)] = choice
        if not choices:
            QtWidgets.QMessageBox.information(self, self.windowTitle(), translate(
                'SongsPlugin.DuplicatesForm', 'All these songs already follow the rules.'))
            return
        changed = [group for group in groups if id(group) in choices]
        text = translate('SongsPlugin.DuplicatesForm', 'Songs which change: {count} of {total}. What you have chosen '
                         'by hand stays. A backup is made first.').format(count=len(changed), total=len(groups))
        if missing:
            text += ' ' + translate('SongsPlugin.DuplicatesForm', 'Songs where the one for Innari.it is still to '
                                    'choose: {count}.').format(count=missing)
        if not self.ask(text, changes, translate('SongsPlugin.DuplicatesForm', 'Apply')) or \
                self.is_editing(changed) or not self.save_copy():
            return
        step = []

        def apply(group):
            """Change one of them"""
            step.append(self.remember(group))
            return self.apply(group, choices[id(group)], group.chosen)

        row = self.table.currentRow()
        done = self.work(changed, apply)
        log.info('The rules were used for %s songs', len(done))
        if step:
            self.undo_steps.append(step)
        if not self.is_closing:
            self.load_other_groups()
            self.show_groups(max(0, row))

    def on_undo_clicked(self):
        """
        Take back the last change of songs which are merged
        """
        if not self.undo_steps:
            return
        groups = {tuple(sorted(song.id for song in group.songs)): group for group in self.groups[MERGED]}
        # Songs which were divided in the meantime are left out
        steps = [(groups[tuple(sorted(ids))], choice, chosen) for ids, choice, chosen in self.undo_steps[-1]
                 if tuple(sorted(ids)) in groups]
        if self.is_editing([group for group, *_ in steps]):
            return
        self.undo_steps.pop()

        def restore(step):
            """Give back what one of them had"""
            group, choice, chosen = step
            default = next(song for song in group.songs if song.id == choice.default.id)
            return self.apply(group, choice._replace(default=default), chosen)

        row = self.table.currentRow()
        self.work(steps, restore)
        if not self.is_closing:
            self.load_other_groups()
            self.show_groups(max(0, row))

    def on_divide_clicked(self):
        """
        Make separate songs again
        """
        groups = self.get_selected()
        if not groups or self.is_editing(groups):
            return
        if len(groups) > 1 and QtWidgets.QMessageBox.question(
                self, self.windowTitle(), translate(
                    'SongsPlugin.DuplicatesForm', 'Divide {count} songs? All their versions become separate songs '
                    'again.').format(count=len(groups))) != QtWidgets.QMessageBox.StandardButton.Yes:
            return
        self.divide(groups)

    def divide(self, groups, divided=None):
        """
        Make separate songs again

        :param groups: The groups
        :param divided: The songs of the only group which leave it, or None for all of them
        """
        if not self.save_copy():
            return
        row = self.table.currentRow()
        self.work(groups, lambda group: self.finish(
            divide(self.manager, group.songs, self.state, self.settings, divided), group.songs))
        if not self.is_closing:
            self.load_other_groups()
            self.show_groups(max(0, row))

    def on_restore_clicked(self):
        """
        The selected songs can be merged after all
        """
        groups = self.get_selected()
        for group in groups:
            stop_keeping_apart(self.settings, group.songs)
            group.choice = propose(group.songs, self.rules, self.state)
        self.groups[OPEN] = sorted(self.groups[OPEN] + groups, key=self.get_sort_key)
        row = self.table.currentRow()
        self.load_other_groups()
        self.show_groups(max(0, row))

    def fill_menu(self):
        """
        Show what else can be done with the selected songs
        """
        self.more_menu.clear()
        groups, group = self.get_selected(), self.get_group()
        if self.view == OPEN:
            self.more_menu.addAction(translate('SongsPlugin.DuplicatesForm', 'They Are Different Songs')
                                     ).triggered.connect(lambda: self.keep_separate(groups))
        if group is None:
            return
        if len(group.songs) > 2:
            menu = self.more_menu.addMenu(translate('SongsPlugin.DuplicatesForm', 'Take Out a Song'))
            for song in group.songs:
                menu.addAction(self.describe(group, song).replace('&', '&&')).triggered.connect(
                    lambda _, song=song: self.take_out(group, song))
        self.more_menu.addAction(UiIcons().delete, translate(
            'SongsPlugin.DuplicatesForm', 'Keep Only the Text to Use...')).triggered.connect(
                lambda: self.keep_one(group))

    def keep_separate(self, groups):
        """
        The songs are not the same one. They are not proposed again.
        """
        keep_apart(self.settings, [pair for group in groups for pair in combinations(group.songs, 2)])
        self.remove_open(groups, self.table.currentRow())

    def take_out(self, group, song):
        """
        One of the songs is another one

        :param group: The group
        :param song: The song
        """
        others = [other for other in group.songs if other is not song]
        if self.view == MERGED:
            if not self.is_editing([group]):
                self.divide([group], [song])
            return
        keep_apart(self.settings, [(song, other) for other in others])
        left = Group(others, None, {name: value for name, value in group.chosen.items() if value is not song})
        left.choice = propose(others, self.rules, self.state, chosen=left.chosen)
        self.groups[OPEN] = [left if one is group else one for one in self.groups[OPEN]]
        row = self.table.currentRow()
        self.load_other_groups()
        self.show_groups(max(0, row))

    def keep_one(self, group):
        """
        Delete all the songs but the one whose text is used
        """
        default = group.choice.default
        deleted = [song for song in group.songs if song is not default]
        if self.is_editing([group]):
            return
        text = translate('SongsPlugin.DuplicatesForm', 'Delete these songs?') + '\n\n' + '\n'.join(
            self.describe(group, song) for song in deleted)
        if any(get_kind([default, song]) != SAME_TEXT for song in deleted):
            text += '\n\n' + translate('SongsPlugin.DuplicatesForm', 'Their text is not identical to the one which '
                                       'stays.')
        if QtWidgets.QMessageBox.question(self, UiStrings().ConfirmDelete, text) != \
                QtWidgets.QMessageBox.StandardButton.Yes or not self.save_copy():
            return
        row, is_open = self.table.currentRow(), self.view == OPEN
        is_saved = self.state.set_title(default, group.choice.title)
        songs = merge_songs(self.manager, default, [], deleted) if is_saved else None
        if songs is None:
            self.finish(False, [])
            return
        if default.version_group:
            self.state.set_chosen(default.version_group, ())
        self.tell_changed(songs)
        if is_open:
            self.remove_open([group], row)
        else:
            self.load_other_groups()
            self.show_groups(max(0, row))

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
