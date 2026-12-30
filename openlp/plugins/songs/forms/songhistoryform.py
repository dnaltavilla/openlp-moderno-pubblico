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
The window with the earlier texts of a song, where the user compares them with the one of now and restores one.
"""
from difflib import SequenceMatcher
from html import escape

from PySide6 import QtCore, QtWidgets

from openlp.core.common.i18n import translate
from openlp.core.lib.ui import create_button, critical_error_message_box
from openlp.core.ui.icons import UiIcons
from openlp.core.widgets.dialogs import fit_to_screen
from openlp.plugins.songs.lib import VerseType
from openlp.plugins.songs.lib.db import Song
from openlp.plugins.songs.lib.openlyricsxml import SongXML
from openlp.plugins.songs.lib.songhistory import FIELDS

# They can be read on a light and on a dark background, as they bring their own one
ONLY_THEN = 'background-color:#cdeccd; color:#0b3d0b'
ONLY_NOW = 'background-color:#f6d0d0; color:#5c1010; text-decoration:line-through'


def get_lines(data):
    """
    Get everything which the history keeps as lines of text

    :param data: The fields of a song
    """
    names = {'title': translate('SongsPlugin.SongHistoryForm', 'Title'),
             'alternate_title': translate('SongsPlugin.SongHistoryForm', 'Alternate title'),
             'verse_order': translate('SongsPlugin.SongHistoryForm', 'Verse order'),
             'copyright': translate('SongsPlugin.SongHistoryForm', 'Copyright'),
             'ccli_number': translate('SongsPlugin.SongHistoryForm', 'CCLI number'),
             'comments': translate('SongsPlugin.SongHistoryForm', 'Comments')}
    lines = [f'{name}: {line}' for field, name in names.items() for line in (data.get(field) or '').splitlines()]
    for attributes, text in SongXML().get_verses(data.get('lyrics') or ''):
        language = f' ({attributes["lang"]})' if attributes.get('lang') else ''
        lines += ['', f'{VerseType.translated_name(attributes["type"])} {attributes["label"]}{language}',
                  *text.splitlines()]
    return lines


def compare(then, now):
    """
    Show an earlier text, with what is different now

    :param then: The lines of the earlier text
    :param now: The lines of the text of now
    :return: The HTML
    """
    def show(lines, style=''):
        """Every line is a paragraph"""
        return [f'<div><span style="{style}">{escape(line) or "&nbsp;"}</span></div>' for line in lines]

    html = []
    for kind, then_start, then_end, now_start, now_end in SequenceMatcher(None, then, now, False).get_opcodes():
        if kind == 'equal':
            html += show(then[then_start:then_end])
        else:
            html += show(then[then_start:then_end], ONLY_THEN) + show(now[now_start:now_end], ONLY_NOW)
    return ''.join(html)


class SongHistoryForm(QtWidgets.QDialog):
    """
    Shows the earlier texts of a song
    """
    def __init__(self, parent, manager, history, song):
        """
        :param parent: The library of the songs
        :param manager: The manager of the songs database
        :param history: The history of the songs
        :param song: The song
        """
        super().__init__(parent, QtCore.Qt.WindowType.WindowSystemMenuHint | QtCore.Qt.WindowType.WindowTitleHint |
                         QtCore.Qt.WindowType.WindowCloseButtonHint)
        self.manager = manager
        self.history = history
        self.song_id = song.id
        self.entries = []
        self.setObjectName('song_history_form')
        self.setWindowTitle(translate('SongsPlugin.SongHistoryForm', 'History of "{title}"').format(title=song.title))
        self.setWindowIcon(UiIcons().time)
        fit_to_screen(self, QtCore.QSize(820, 560))
        layout = QtWidgets.QVBoxLayout(self)
        self.help_label = QtWidgets.QLabel(self)
        self.help_label.setWordWrap(True)
        layout.addWidget(self.help_label)
        columns = QtWidgets.QHBoxLayout()
        self.list_widget = QtWidgets.QListWidget(self)
        columns.addWidget(self.list_widget, 1)
        self.text_view = QtWidgets.QTextBrowser(self)
        columns.addWidget(self.text_view, 2)
        layout.addLayout(columns, 1)
        self.button_box = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.StandardButton.Close, self)
        self.restore_button = create_button(
            self, 'restore_button', text=translate('SongsPlugin.SongHistoryForm', '&Restore this text'),
            icon=UiIcons().undo, click=self.on_restore_clicked)
        self.restore_button.setAutoDefault(False)
        self.button_box.addButton(self.restore_button, QtWidgets.QDialogButtonBox.ButtonRole.ActionRole)
        self.button_box.rejected.connect(self.reject)
        layout.addWidget(self.button_box)
        self.list_widget.currentRowChanged.connect(self.on_row_changed)
        self.load_entries()

    def load_entries(self):
        """
        Show when the song was changed, the last time first
        """
        song = self.manager.get_object(Song, self.song_id)
        self.entries = self.history.get_entries(song) if song else []
        self.now = get_lines({name: getattr(song, name) for name in FIELDS}) if song else []
        self.list_widget.clear()
        for entry in self.entries:
            date = QtCore.QLocale().toString(QtCore.QDateTime(entry.changed), QtCore.QLocale.FormatType.ShortFormat)
            self.list_widget.addItem(translate('SongsPlugin.SongHistoryForm', 'Before the change of {date}').format(
                date=date))
        if self.entries:
            text = translate('SongsPlugin.SongHistoryForm', 'Green lines are only in the earlier text, red lines are '
                             'only in the text of now. Authors, topics and song books are not part of the history.')
        else:
            text = translate('SongsPlugin.SongHistoryForm', 'There are no earlier texts of this song yet. From now on, '
                             'every change is kept here.')
        self.help_label.setText(text)
        self.list_widget.setCurrentRow(0 if self.entries else -1)
        self.on_row_changed(self.list_widget.currentRow())

    def on_row_changed(self, row):
        """
        Compare the selected text with the one of now

        :param row: Its position
        """
        is_entry = 0 <= row < len(self.entries)
        self.restore_button.setEnabled(is_entry)
        self.text_view.setHtml(compare(get_lines(self.entries[row].data), self.now) if is_entry else '')

    def on_restore_clicked(self, checked=False):
        """
        Use the selected text again. This can be undone in the same way, so there is no question.
        """
        row = self.list_widget.currentRow()
        song = self.manager.get_object(Song, self.song_id)
        if song is None or not 0 <= row < len(self.entries):
            return
        if not self.history.restore(song, self.entries[row]):
            critical_error_message_box(message=translate('SongsPlugin.SongHistoryForm',
                                                         'The text could not be restored.'))
        self.load_entries()
