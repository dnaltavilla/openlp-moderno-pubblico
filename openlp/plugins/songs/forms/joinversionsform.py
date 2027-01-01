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
The :mod:`~openlp.plugins.songs.forms.joinversionsform` module asks how songs become versions of one song: which one is
the default version, and which one is shown on Innari.it.
"""
from PySide6 import QtCore, QtWidgets
from sqlalchemy.orm import object_session

from openlp.core.common.i18n import translate
from openlp.core.common.registry import Registry
from openlp.core.ui.icons import UiIcons
from openlp.plugins.songs.lib.duplicates import get_book_names, get_innari_songs
from openlp.plugins.songs.lib.mergerules import MergeRules, get_source_books
from openlp.plugins.songs.lib.versions import get_book_texts, get_repeated_numbers, get_version_labels


class JoinVersionsForm(QtWidgets.QDialog):
    """
    Shows the songs which become versions of one song
    """
    def __init__(self, parent, songs):
        """
        :param parent: The parent window
        :param songs: The songs, the one which is proposed as the default version first
        """
        super().__init__(parent, QtCore.Qt.WindowType.WindowSystemMenuHint |
                         QtCore.Qt.WindowType.WindowTitleHint | QtCore.Qt.WindowType.WindowCloseButtonHint)
        self.songs = songs
        self.numbers = get_innari_songs(songs)
        self.labels = get_version_labels(songs)
        session = object_session(songs[0])
        self.repeated = get_repeated_numbers(session) if session else {}
        # The collection which the user prefers, if it has one of them
        rules, default = MergeRules.load(Registry().get('settings')), songs[0]
        book = rules.sources.get(rules.get_key(get_source_books(songs)))
        source = next((self.numbers[song.id] for song in songs
                       if book and song.id in self.numbers and book in get_book_names(song)), None)
        self.setObjectName('join_versions_form')
        self.setWindowTitle(translate('SongsPlugin.JoinVersionsForm', 'Merge as Versions'))
        self.setWindowIcon(UiIcons().clone)
        layout = QtWidgets.QVBoxLayout(self)
        help_label = QtWidgets.QLabel(translate(
            'SongsPlugin.JoinVersionsForm', 'These songs become versions of one song, with one row in the library. No '
            'text is lost. Which one is the default version?'), self)
        help_label.setWordWrap(True)
        layout.addWidget(help_label)
        area = QtWidgets.QScrollArea(self)
        area.setWidgetResizable(True)
        area.setFrameShape(QtWidgets.QFrame.Shape.NoFrame)
        content = QtWidgets.QWidget(area)
        content_layout = QtWidgets.QVBoxLayout(content)
        self.buttons = QtWidgets.QButtonGroup(self)
        for index, song in enumerate(songs):
            button = QtWidgets.QRadioButton(self._get_text(song).replace('&', '&&'), content)
            button.setChecked(song is default)
            self.buttons.addButton(button, index)
            content_layout.addWidget(button)
        content_layout.addStretch()
        area.setWidget(content)
        layout.addWidget(area, 1)
        self.source_label = QtWidgets.QLabel(translate(
            'SongsPlugin.JoinVersionsForm', '&On Innari.it show, whichever version is live:'), self)
        self.source_combo_box = QtWidgets.QComboBox(self)
        self.source_label.setBuddy(self.source_combo_box)
        shown = set()
        for song in songs:
            number = self.numbers.get(song.id)
            if number is not None and number not in shown:
                shown.add(number)
                self.source_combo_box.addItem(self._get_text(song), number)
        self.source_combo_box.setCurrentIndex(max(0, self.source_combo_box.findData(source)))
        for widget in (self.source_label, self.source_combo_box):
            widget.setVisible(len(shown) > 1)
            layout.addWidget(widget)
        self.button_box = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.StandardButton.Cancel, self)
        self.join_button = self.button_box.addButton(translate('SongsPlugin.JoinVersionsForm', 'Merge'),
                                                     QtWidgets.QDialogButtonBox.ButtonRole.AcceptRole)
        self.join_button.setDefault(True)
        layout.addWidget(self.button_box)
        self.button_box.accepted.connect(self.accept)
        self.button_box.rejected.connect(self.reject)
        self.buttons.idClicked.connect(self.on_default_clicked)
        if source is None:
            self.on_default_clicked(self.buttons.checkedId())
        self.resize(480, min(560, 230 + 32 * len(songs)))

    def _get_text(self, song):
        """
        Get a text which tells the songs with the same title apart
        """
        details = get_book_texts(song, self.repeated)
        if song.version_name:
            details.insert(0, self.labels[song.id])
        if song.id in self.numbers:
            details.append(f'Innari.it {self.numbers[song.id]}')
        return f'{song.title} \u2013 {", ".join(details)}' if details else song.title

    def on_default_clicked(self, index):
        """
        A default version from Innari.it is usually also the one which is shown there
        """
        number = self.numbers.get(self.songs[index].id)
        if number is not None:
            self.source_combo_box.setCurrentIndex(self.source_combo_box.findData(number))

    def get_choice(self):
        """
        Get the default version and the number of the song which is shown on Innari.it, or None
        """
        return self.songs[self.buttons.checkedId()], self.source_combo_box.currentData()
