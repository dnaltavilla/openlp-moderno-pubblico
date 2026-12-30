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
The bar with the order of the verses, which is above the slides in the preview and live controllers
"""
from PySide6 import QtCore, QtWidgets

from openlp.core.common.i18n import translate
from openlp.core.ui.icons import UiIcons

VERSE_ROLE = QtCore.Qt.ItemDataRole.UserRole
SOURCE_ROLE = QtCore.Qt.ItemDataRole.UserRole + 1
# How many lines are visible, if the song has a lot of verses
MAX_LINES = 3


class VerseList(QtWidgets.QListWidget):
    """
    The verses, which can be moved with the mouse
    """
    moved = QtCore.Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName('verse_list')
        self.setFlow(QtWidgets.QListView.Flow.LeftToRight)
        self.setWrapping(True)
        self.setResizeMode(QtWidgets.QListView.ResizeMode.Adjust)
        self.setDragDropMode(QtWidgets.QAbstractItemView.DragDropMode.InternalMove)
        self.setDefaultDropAction(QtCore.Qt.DropAction.MoveAction)
        self.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(QtCore.Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.setContextMenuPolicy(QtCore.Qt.ContextMenuPolicy.CustomContextMenu)
        # The keys keep changing the slides
        self.setFocusPolicy(QtCore.Qt.FocusPolicy.NoFocus)

    def dropEvent(self, event):
        """
        A verse has been moved
        """
        super().dropEvent(event)
        # The list is complete only once the event has been handled
        QtCore.QTimer.singleShot(0, self.moved.emit)

    def resizeEvent(self, event):
        """
        The number of lines depends on the width
        """
        super().resizeEvent(event)
        QtCore.QTimer.singleShot(0, self.fit_height)

    def fit_height(self):
        """
        Make the list as high as its lines
        """
        if not self.count():
            return
        self.doItemsLayout()
        line_height = self.visualItemRect(self.item(0)).height()
        last_rect = self.visualItemRect(self.item(self.count() - 1))
        lines = max(1, (last_rect.top() + self.verticalOffset()) // max(line_height, 1) + 1)
        height = min(lines, MAX_LINES) * line_height + 2 * self.frameWidth() + 2
        if height != self.height():
            self.setFixedHeight(height)


class VerseOrderBar(QtWidgets.QWidget):
    """
    Shows the order of the verses, e.g. V1 C1 V2 C1, and lets the user change it
    """
    # The index of the verse to go to
    verse_clicked = QtCore.Signal(int)
    # A list with a tuple for every verse: the verse, and its old index or None
    order_changed = QtCore.Signal(list)
    save_requested = QtCore.Signal()
    reset_requested = QtCore.Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName('verse_order_bar')
        self.available_verses = []
        self.setSizePolicy(QtWidgets.QSizePolicy.Policy.Preferred, QtWidgets.QSizePolicy.Policy.Maximum)
        layout = QtWidgets.QHBoxLayout(self)
        layout.setContentsMargins(4, 2, 4, 2)
        layout.setSpacing(2)
        self.verse_list = VerseList(self)
        self.verse_list.itemClicked.connect(lambda item: self.verse_clicked.emit(self.verse_list.row(item)))
        self.verse_list.moved.connect(self.send_order)
        self.verse_list.customContextMenuRequested.connect(self.on_context_menu)
        layout.addWidget(self.verse_list, stretch=1)
        self.add_button = QtWidgets.QToolButton(self)
        self.add_button.setIcon(UiIcons().add)
        self.add_button.setAutoRaise(True)
        self.add_button.setToolTip(translate('OpenLP.VerseOrderBar', 'Add a verse after the current one'))
        self.add_button.setPopupMode(QtWidgets.QToolButton.ToolButtonPopupMode.InstantPopup)
        self.add_button.setFocusPolicy(QtCore.Qt.FocusPolicy.NoFocus)
        self.add_button.setMenu(QtWidgets.QMenu(self.add_button))
        layout.addWidget(self.add_button, alignment=QtCore.Qt.AlignmentFlag.AlignTop)
        self.menu_button = QtWidgets.QToolButton(self)
        self.menu_button.setIcon(UiIcons().save)
        self.menu_button.setAutoRaise(True)
        self.menu_button.setToolTip(translate('OpenLP.VerseOrderBar', 'Save or restore the order'))
        self.menu_button.setPopupMode(QtWidgets.QToolButton.ToolButtonPopupMode.InstantPopup)
        self.menu_button.setFocusPolicy(QtCore.Qt.FocusPolicy.NoFocus)
        menu = QtWidgets.QMenu(self.menu_button)
        self.save_action = menu.addAction(translate('OpenLP.VerseOrderBar', 'Save this order in the song'),
                                          self.save_requested.emit)
        self.reset_action = menu.addAction(translate('OpenLP.VerseOrderBar', 'Go back to the order of the song'),
                                           self.reset_requested.emit)
        self.menu_button.setMenu(menu)
        layout.addWidget(self.menu_button, alignment=QtCore.Qt.AlignmentFlag.AlignTop)

    def set_order(self, verses, available_verses, is_changed):
        """
        Show the order of an item

        :param verses: The verses, e.g. ['V1', 'C1']
        :param available_verses: The verses which can be added
        :param is_changed: Is the order different from the one of the song?
        """
        self.verse_list.clear()
        for index, verse in enumerate(verses):
            self._insert_verse(index, verse, index)
        self.available_verses = available_verses
        menu = self.add_button.menu()
        menu.clear()
        for verse in available_verses:
            menu.addAction(verse, lambda verse=verse: self.add_verse(verse))
        self.menu_button.setVisible(is_changed)
        self.verse_list.fit_height()

    def _insert_verse(self, row, verse, source):
        """
        Insert a verse in the list
        """
        item = QtWidgets.QListWidgetItem(verse)
        item.setData(VERSE_ROLE, verse)
        item.setData(SOURCE_ROLE, source)
        item.setToolTip(translate('OpenLP.VerseOrderBar', 'Click to go to this verse, drag to move it, right click '
                                  'for more'))
        self.verse_list.insertItem(row, item)

    def get_order(self):
        """
        Get the order as it is in the bar

        :return: A list with a tuple for every verse: the verse, and its old index or None
        """
        items = [self.verse_list.item(row) for row in range(self.verse_list.count())]
        return [(item.data(VERSE_ROLE), item.data(SOURCE_ROLE)) for item in items]

    def set_current(self, index):
        """
        Highlight the verse which is shown

        :param index: The index of the verse, or None
        """
        if index is None or not 0 <= index < self.verse_list.count():
            self.verse_list.clearSelection()
            return
        self.verse_list.setCurrentRow(index)
        self.verse_list.scrollToItem(self.verse_list.item(index))

    def send_order(self):
        """
        Tell that the user has changed the order
        """
        self.order_changed.emit(self.get_order())

    def add_verse(self, verse, row=None):
        """
        Add a verse

        :param verse: The verse, e.g. 'C1'
        :param row: The position, or None to add it after the current one
        """
        if row is None:
            row = self.verse_list.currentRow() + 1 if self.verse_list.selectedItems() else self.verse_list.count()
        self._insert_verse(row, verse, None)
        self.send_order()

    def remove_verse(self, row):
        """
        Remove a verse from the order

        :param row: The position
        """
        self.verse_list.takeItem(row)
        self.send_order()

    def on_context_menu(self, position):
        """
        Show what can be done with a verse

        :param position: The position of the mouse
        """
        item = self.verse_list.itemAt(position)
        if item is None:
            return
        menu = self.create_context_menu(self.verse_list.row(item))
        menu.exec(self.verse_list.viewport().mapToGlobal(position))
        menu.deleteLater()

    def create_context_menu(self, row):
        """
        Create the menu of a verse

        :param row: The position of the verse
        """
        verse = self.verse_list.item(row).data(VERSE_ROLE)
        menu = QtWidgets.QMenu(self)
        menu.addAction(translate('OpenLP.VerseOrderBar', 'Repeat {verse}').format(verse=verse),
                       lambda: self.add_verse(verse, row + 1))
        add_menu = menu.addMenu(translate('OpenLP.VerseOrderBar', 'Add after {verse}').format(verse=verse))
        for other in self.available_verses:
            add_menu.addAction(other, lambda other=other: self.add_verse(other, row + 1))
        menu.addSeparator()
        remove_action = menu.addAction(UiIcons().delete,
                                       translate('OpenLP.VerseOrderBar', 'Remove {verse}').format(verse=verse),
                                       lambda: self.remove_verse(row))
        remove_action.setEnabled(self.verse_list.count() > 1)
        return menu
