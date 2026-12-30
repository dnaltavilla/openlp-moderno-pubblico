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
The window with the versions of a song, where the user chooses the default one and changes the others.
"""
from PySide6 import QtCore, QtGui, QtWidgets

from openlp.core.common.i18n import UiStrings, translate
from openlp.core.lib.ui import create_button
from openlp.core.ui.icons import UiIcons
from openlp.core.widgets.dialogs import fit_to_screen
from openlp.plugins.songs.lib.db import Song
from openlp.plugins.songs.lib.versions import get_version_label, get_versions


class SongVersionsForm(QtWidgets.QDialog):
    """
    Shows the versions of a song. The changes are made by the library, so they are shown everywhere.
    """
    def __init__(self, media_item, song):
        """
        :param media_item: The library of the songs
        :param song: One of the versions
        """
        super().__init__(media_item, QtCore.Qt.WindowType.WindowSystemMenuHint |
                         QtCore.Qt.WindowType.WindowTitleHint | QtCore.Qt.WindowType.WindowCloseButtonHint)
        self.media_item = media_item
        self.manager = media_item.plugin.manager
        self.song_id = song.id
        self.setObjectName('song_versions_form')
        self.setWindowTitle(translate('SongsPlugin.SongVersionsForm', 'Versions of "{title}"').format(title=song.title))
        self.setWindowIcon(UiIcons().clone)
        fit_to_screen(self, QtCore.QSize(560, 360))
        layout = QtWidgets.QVBoxLayout(self)
        help_label = QtWidgets.QLabel(translate(
            'SongsPlugin.SongVersionsForm', 'The song has one row in the library. The default version opens from '
            'there, and you can choose another one in the preview. Drag songs from the library here to add them as '
            'versions.'), self)
        help_label.setWordWrap(True)
        layout.addWidget(help_label)
        columns = QtWidgets.QHBoxLayout()
        self.list_widget = QtWidgets.QListWidget(self)
        columns.addWidget(self.list_widget, 1)
        buttons = QtWidgets.QVBoxLayout()
        self.default_button = self._add_button(
            buttons, 'default_button', translate('SongsPlugin.SongVersionsForm', 'Make it the &default'),
            UiIcons().favourite, self.on_default_clicked)
        self.edit_button = self._add_button(buttons, 'edit_button', UiStrings().Edit, UiIcons().edit,
                                            self.on_edit_clicked)
        self.new_button = self._add_button(
            buttons, 'new_button', translate('SongsPlugin.SongVersionsForm', '&New version...'), UiIcons().new,
            self.on_new_clicked)
        self.rename_button = self._add_button(
            buttons, 'rename_button', translate('SongsPlugin.SongVersionsForm', '&Rename...'), UiIcons().text,
            lambda: self._change(self.media_item.rename_version))
        self.separate_button = self._add_button(
            buttons, 'separate_button', translate('SongsPlugin.SongVersionsForm', '&Separate'), UiIcons().clone,
            lambda: self._change(self.media_item.separate_version))
        self.separate_button.setToolTip(translate('SongsPlugin.SongVersionsForm', 'Make a song of its own out of it'))
        self.delete_button = self._add_button(buttons, 'delete_button', UiStrings().Delete, UiIcons().delete,
                                              lambda: self._change(self.media_item.delete_version))
        buttons.addStretch()
        columns.addLayout(buttons)
        layout.addLayout(columns, 1)
        self.button_box = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.StandardButton.Close, self)
        self.button_box.rejected.connect(self.reject)
        layout.addWidget(self.button_box)
        self.list_widget.currentRowChanged.connect(self.on_row_changed)
        self.list_widget.itemDoubleClicked.connect(self.on_edit_clicked)
        self.setAcceptDrops(True)
        self.load_versions(song.id)

    def _are_songs(self, event):
        """
        Are these songs of the library?
        """
        return event.source() is self.media_item.list_view

    def dragEnterEvent(self, event):
        """
        Songs of the library can be dropped here
        """
        if self._are_songs(event):
            event.acceptProposedAction()

    def dropEvent(self, event):
        """
        The songs become versions of this one
        """
        if self._are_songs(event):
            event.acceptProposedAction()
            # The mouse is only free again after the drag
            QtCore.QTimer.singleShot(0, self, self.add_dragged_songs)

    def add_dragged_songs(self):
        """
        Add the songs which are selected in the library
        """
        song = self.manager.get_object(Song, self.song_id)
        if song and self.media_item.join_with(song):
            self.load_versions(self.song_id)
            self.raise_()

    def event(self, event):
        """
        The songs can be changed elsewhere while the window is open
        """
        if event.type() == QtCore.QEvent.Type.WindowActivate and hasattr(self, 'versions'):
            version = self.get_selected_version()
            self.load_versions(version.id if version else None)
        return super().event(event)

    def _add_button(self, layout, name, text, icon, triggers):
        """
        Add a button next to the list
        """
        button = create_button(self, name, text=text, icon=icon, click=lambda checked=False: triggers())
        button.setAutoDefault(False)
        layout.addWidget(button)
        return button

    def load_versions(self, selected_id=None):
        """
        Show the versions, the default one first

        :param selected_id: The version to select
        """
        song = self.manager.get_object(Song, self.song_id)
        self.versions = get_versions(self.manager, song) if song else []
        self.list_widget.clear()
        for row, version in enumerate(self.versions):
            text = get_version_label(version)
            # They can have different titles, for example in two languages
            if any(other.title != version.title for other in self.versions):
                text = f'{version.title} \u2013 {text}'
            item = QtWidgets.QListWidgetItem(text)
            if not row and len(self.versions) > 1:
                item.setText(translate('SongsPlugin.SongVersionsForm', '{name} (default)').format(name=text))
                font = QtGui.QFont(self.list_widget.font())
                font.setBold(True)
                item.setFont(font)
                item.setIcon(UiIcons().favourite)
            self.list_widget.addItem(item)
        ids = [version.id for version in self.versions]
        self.list_widget.setCurrentRow(ids.index(selected_id) if selected_id in ids else 0)
        self.on_row_changed(self.list_widget.currentRow())

    def get_selected_version(self):
        """
        Get the version which is selected, or None
        """
        row = self.list_widget.currentRow()
        return self.versions[row] if 0 <= row < len(self.versions) else None

    def on_row_changed(self, row):
        """
        Only offer what can be done with the selected version

        :param row: Its position. The first one is the default one.
        """
        has_others = len(self.versions) > 1
        self.default_button.setEnabled(has_others and row > 0)
        self.separate_button.setEnabled(has_others and row >= 0)
        self.delete_button.setEnabled(has_others and row >= 0)
        for button in (self.edit_button, self.new_button, self.rename_button):
            button.setEnabled(row >= 0)

    def _change(self, change):
        """
        Change the selected version and show the outcome

        :param change: The method of the library, which gets the version
        """
        version = self.get_selected_version()
        if version is None:
            return
        version_id = version.id
        # Another one leads back to the group when this one leaves it
        self.song_id = next((other.id for other in self.versions if other.id != version_id), version_id)
        change(version)
        self.load_versions(version_id)

    def on_default_clicked(self):
        """
        Use this version when the user does not choose another one
        """
        self._change(lambda version: self.media_item.make_default_version(version.id))

    def on_edit_clicked(self, _=None):
        """
        Open the version in the song editor
        """
        version = self.get_selected_version()
        if version:
            self.accept()
            self.media_item.edit_version(version.id)

    def on_new_clicked(self):
        """
        Copy the version. The new one opens in the song editor.
        """
        version = self.get_selected_version()
        if version and self.media_item.add_version(version):
            self.accept()
