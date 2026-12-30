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
The :mod:`~openlp.plugins.songs.forms.innariform` module contains the form which imports a collection of Innari.it.
"""
import logging
import time

from PySide6 import QtCore, QtWidgets

from openlp.core.common.i18n import translate
from openlp.core.common.mixins import RegistryProperties
from openlp.core.common.registry import Registry
from openlp.core.lib.ui import create_button_box
from openlp.core.ui.icons import UiIcons
from openlp.core.ui.webbrowserform import INNARI_URL, open_web_browser
from openlp.core.widgets.dialogs import fit_to_screen
from openlp.plugins.songs.lib.db import Song, SongBook
from openlp.plugins.songs.lib.innari import TERMS_URL, InnariError, make_song, read_collection, read_collections, \
    read_details
from openlp.plugins.songs.lib.innarisite import COLLECTION_PAGE, COLLECTIONS_PAGE, GROUPS_PAGE, InnariSite
from openlp.plugins.songs.lib.innari import get_linked_song_id
from openlp.plugins.songs.lib.songstore import SongConflictError, SongSaveError, SongValidationError, \
    add_song_details, save_song

log = logging.getLogger(__name__)

# The songs are saved for this time, and then OpenLP has some time for everything else. In seconds and milliseconds.
WORK_TIME = 0.03
PAUSE_TIME = 15
# How often to look if the user has logged in meanwhile, in milliseconds
LOGIN_TIME = 4000
# So many errors one after the other mean that the site is not there any more
MAX_FAILURES = 4


class InnariForm(QtWidgets.QDialog, RegistryProperties):
    """
    Imports all the songs of a collection with their chords, and puts them in a song book with the same name. OpenLP can
    be used meanwhile, also when this form is closed.
    """
    changed = QtCore.Signal()

    def __init__(self, parent, manager, are_tags_valid):
        """
        :param parent: The parent widget
        :param manager: The manager of the songs database
        :param are_tags_valid: A function which checks the formatting tags of a verse
        """
        super().__init__(parent, QtCore.Qt.WindowType.WindowSystemMenuHint | QtCore.Qt.WindowType.WindowTitleHint |
                         QtCore.Qt.WindowType.WindowCloseButtonHint)
        self.manager = manager
        self.are_tags_valid = are_tags_valid
        self.site = InnariSite(self)
        # What is being done: nothing, "list", "songs" or "details"
        self.step = ''
        self.is_logged_in = False
        self.collection_name = ''
        # The songs which still have to be saved, and those whose details are still missing
        self.entries = []
        self.linked_songs = []
        self.existing = {}
        self.imported_count = self.existing_count = self.numbered_count = 0
        self.failure_count = 0
        self.failed_titles = []
        self.work_timer = QtCore.QTimer(self, interval=PAUSE_TIME)
        self.work_timer.timeout.connect(self.save_songs)
        self.login_timer = QtCore.QTimer(self, interval=LOGIN_TIME)
        self.login_timer.timeout.connect(self.check_login)
        self.setup_ui()

    @property
    def is_importing(self):
        """
        Is there something going on?
        """
        return bool(self.step)

    def setup_ui(self):
        """
        Create the widgets
        """
        self.setObjectName('innari_form')
        self.setWindowTitle(translate('SongsPlugin.InnariForm', 'Import a collection of Innari.it'))
        self.setWindowIcon(UiIcons().download)
        fit_to_screen(self, QtCore.QSize(580, 460))
        layout = QtWidgets.QVBoxLayout(self)
        introduction = QtWidgets.QLabel(translate(
            'SongsPlugin.InnariForm', 'The songs are added to a song book with the name of the collection. Songs which '
            'are already in that song book are left as they are. You can go on using OpenLP meanwhile.'))
        introduction.setWordWrap(True)
        layout.addWidget(introduction)
        login_layout = QtWidgets.QHBoxLayout()
        self.login_label = QtWidgets.QLabel(translate(
            'SongsPlugin.InnariForm', 'After a login the collections of your groups are here too.'), self)
        self.login_label.setObjectName('login_label')
        self.login_label.setWordWrap(True)
        login_layout.addWidget(self.login_label, 1)
        self.login_button = QtWidgets.QPushButton(
            translate('SongsPlugin.InnariForm', '&Log in to Innari.it'), self)
        self.login_button.setIcon(UiIcons().address)
        self.login_button.setAutoDefault(False)
        login_layout.addWidget(self.login_button)
        layout.addLayout(login_layout)
        form_layout = QtWidgets.QFormLayout()
        self.collection_combo_box = QtWidgets.QComboBox(self)
        self.collection_combo_box.setObjectName('collection_combo_box')
        form_layout.addRow(translate('SongsPlugin.InnariForm', '&Collection:'), self.collection_combo_box)
        layout.addLayout(form_layout)
        self.chords_check_box = QtWidgets.QCheckBox(translate('SongsPlugin.InnariForm', 'With the c&hords'), self)
        self.chords_check_box.setChecked(True)
        layout.addWidget(self.chords_check_box)
        self.numbers_check_box = QtWidgets.QCheckBox(
            translate('SongsPlugin.InnariForm', 'With the &number which the song has in the collection'), self)
        self.numbers_check_box.setToolTip(translate(
            'SongsPlugin.InnariForm', 'The number and the song book are shown beside the title in the list of the '
            'songs. Songs which were imported without a number get it now.'))
        self.numbers_check_box.setChecked(self.settings.value('songs/innari numbers'))
        layout.addWidget(self.numbers_check_box)
        self.details_check_box = QtWidgets.QCheckBox(translate(
            'SongsPlugin.InnariForm', 'Also look for translators, album and &notes (goes on afterwards, and takes '
            'longer)'), self)
        self.details_check_box.setToolTip(translate(
            'SongsPlugin.InnariForm', 'The songs can be used at once. The site only has these details in the page of '
            'each song, so they are read one after the other.'))
        self.details_check_box.setChecked(self.settings.value('songs/innari details'))
        layout.addWidget(self.details_check_box)
        permission_layout = QtWidgets.QHBoxLayout()
        self.permission_check_box = QtWidgets.QCheckBox(self)
        self.permission_check_box.setObjectName('permission_check_box')
        permission_layout.addWidget(self.permission_check_box, 0, QtCore.Qt.AlignmentFlag.AlignTop)
        terms = translate('SongsPlugin.InnariForm', 'terms of use')
        self.permission_label = QtWidgets.QLabel(translate(
            'SongsPlugin.InnariForm', 'I manage these collections, or I have the permission to copy them. The {terms} '
            'of Innari.it do not allow to copy many songs without it.').format(
                terms=f'<a href="{TERMS_URL}">{terms}</a>'))
        self.permission_label.setWordWrap(True)
        self.permission_label.setOpenExternalLinks(True)
        self.permission_check_box.setAccessibleName(translate(
            'SongsPlugin.InnariForm', 'I manage these collections, or I have the permission to copy them.'))
        permission_layout.addWidget(self.permission_label, 1)
        layout.addLayout(permission_layout)
        layout.addStretch()
        self.progress_bar = QtWidgets.QProgressBar(self)
        self.progress_bar.hide()
        layout.addWidget(self.progress_bar)
        self.status_label = QtWidgets.QLabel(self)
        self.status_label.setObjectName('status_label')
        self.status_label.setWordWrap(True)
        layout.addWidget(self.status_label)
        self.button_box = create_button_box(self, 'button_box', ['close'])
        self.import_button = self.button_box.addButton(
            translate('SongsPlugin.InnariForm', '&Import'), QtWidgets.QDialogButtonBox.ButtonRole.ActionRole)
        self.stop_button = self.button_box.addButton(
            translate('SongsPlugin.InnariForm', '&Stop'), QtWidgets.QDialogButtonBox.ButtonRole.ActionRole)
        layout.addWidget(self.button_box)
        self.login_button.clicked.connect(lambda: open_web_browser(INNARI_URL))
        self.import_button.clicked.connect(self.on_import_clicked)
        self.stop_button.clicked.connect(lambda: self.finish('cancelled'))
        self.permission_check_box.toggled.connect(self.update_buttons)
        # This is only asked once
        if self.settings.value('songs/innari permission'):
            self.permission_check_box.setChecked(True)
            self.permission_check_box.hide()
            self.permission_label.hide()
        self.set_logged_in(True)
        self.update_buttons()

    def show_form(self):
        """
        Show the form beside OpenLP. An import which is going on is left alone.
        """
        self.show()
        self.raise_()
        self.activateWindow()
        if not self.is_importing:
            self.load_collections()

    def load_collections(self):
        """
        Get the list of the collections
        """
        self.status_label.setText(translate('SongsPlugin.InnariForm', 'Looking for the collections...'))
        self.site.ask(COLLECTIONS_PAGE, {'mode': 'innari', 'counts': '1'}, self.on_collections_read)
        self.check_login()

    def check_login(self):
        """
        Find out if the user is logged in
        """
        if self.isVisible() and not self.is_importing:
            self.site.ask(GROUPS_PAGE, {}, self.on_login_checked)
        else:
            self.login_timer.stop()

    def on_login_checked(self, text):
        """
        Offer the login, or read the collections again when it has been done

        :param text: The answer of the site
        """
        if text is None or self.is_importing:
            return
        was_logged_in = self.is_logged_in
        self.set_logged_in('login_required' not in text)
        if self.is_logged_in and not was_logged_in:
            self.login_timer.stop()
            self.load_collections()
        elif not self.is_logged_in and not self.login_timer.isActive():
            self.login_timer.start()

    def set_logged_in(self, is_logged_in):
        """
        Show the way to the login only if it is needed
        """
        self.is_logged_in = is_logged_in
        self.login_label.setVisible(not is_logged_in)
        self.login_button.setVisible(not is_logged_in)

    def update_buttons(self):
        """
        Only allow what makes sense now
        """
        for widget in (self.collection_combo_box, self.chords_check_box, self.numbers_check_box,
                       self.details_check_box, self.permission_check_box, self.login_button):
            widget.setEnabled(not self.is_importing)
        self.import_button.setVisible(not self.is_importing)
        self.import_button.setEnabled(self.collection_combo_box.count() > 0 and self.permission_check_box.isChecked())
        self.stop_button.setVisible(self.is_importing)
        self.changed.emit()

    def on_collections_read(self, text):
        """
        Show the collections

        :param text: The answer of the site
        """
        if self.is_importing:
            return
        try:
            collections = read_collections(self._check(text))
        except InnariError as error:
            self.status_label.setText(self.get_error(error.reason))
            return
        current = (self.collection_combo_box.currentData() or {}).get('id')
        self.collection_combo_box.clear()
        for collection in collections:
            text = translate('SongsPlugin.InnariForm', '{name} ({count} songs)').format(**collection)
            self.collection_combo_box.addItem(text, collection)
            if collection['id'] == current:
                self.collection_combo_box.setCurrentIndex(self.collection_combo_box.count() - 1)
        self.status_label.setText('')
        self.update_buttons()

    @staticmethod
    def _check(text):
        """
        Get the answer, if there is one
        """
        if text is None:
            raise InnariError('network')
        return text

    @staticmethod
    def get_error(reason):
        """
        Get the words for an error

        :param reason: The code of the reason
        """
        if reason == 'network':
            return translate('SongsPlugin.InnariForm', 'Innari.it does not answer. Check the internet connection and '
                             'try again: what has been imported stays, and the import goes on from there.')
        if reason == 'not-allowed':
            return translate('SongsPlugin.InnariForm', 'Innari.it does not give you this collection. Log in with a '
                             'user who can see it.')
        return translate('SongsPlugin.InnariForm', 'Innari.it has changed, and OpenLP cannot read it any more. Open '
                         'the song in the web browser of OpenLP and take the text from there.')

    def get_existing_songs(self, name):
        """
        Find what is in a song book already

        :param name: The name of the song book
        :return: The ids of the songs by their number on Innari.it, and by their number in the book and their title
        """
        songbook = self.manager.get_object_filtered(SongBook, SongBook.name == name)
        existing = {}
        if songbook is None:
            return existing
        for song in self.manager.get_all_objects(Song, Song.songbook_entries.any(songbook_id=songbook.id)):
            linked_id = get_linked_song_id(song.comments)
            if linked_id is not None:
                existing[linked_id] = song.id
                continue
            for entry in song.songbook_entries:
                if entry.songbook_id == songbook.id:
                    existing[entry.entry, song.title] = song.id
        return existing

    def on_import_clicked(self):
        """
        Start the import
        """
        collection = self.collection_combo_box.currentData()
        if self.is_importing or not collection:
            return
        self.collection_name = collection['name']
        self.step = 'list'
        self.login_timer.stop()
        self.settings.setValue('songs/innari permission', True)
        self.settings.setValue('songs/innari numbers', self.numbers_check_box.isChecked())
        self.settings.setValue('songs/innari details', self.details_check_box.isChecked())
        self.imported_count = self.existing_count = self.numbered_count = self.failure_count = 0
        self.failed_titles = []
        self.linked_songs = []
        self.progress_bar.setRange(0, 0)
        self.progress_bar.show()
        self.status_label.setText(translate('SongsPlugin.InnariForm', 'Reading the collection...'))
        self.update_buttons()
        self.site.ask(COLLECTION_PAGE, {'action': 'downloadinnario', 'id': collection['id'], 'bookChords': '1',
                                        'includeTesto': '1'}, self.on_collection_read)

    def on_collection_read(self, text):
        """
        Begin to save the songs

        :param text: The answer of the site
        """
        if self.step != 'list':
            return
        try:
            entries = read_collection(self._check(text))
        except InnariError as error:
            self.finish(error.reason)
            return
        self.existing = self.get_existing_songs(self.collection_name)
        # The last one is always taken next
        self.entries = entries[::-1]
        self.step = 'songs'
        self.progress_bar.setRange(0, max(1, len(entries)))
        self.progress_bar.setValue(0)
        self.work_timer.start()

    def save_songs(self):
        """
        Save some songs, but not so many that the user would notice it
        """
        end = time.monotonic() + WORK_TIME
        while self.entries and time.monotonic() < end:
            entry = self.entries.pop()
            self._save_entry(entry)
            self._show_progress(entry['title'])
        if self.entries:
            return
        self.work_timer.stop()
        self._show_songs()
        if self.details_check_box.isChecked() and self.linked_songs:
            self.step = 'details'
            self.progress_bar.setRange(0, len(self.linked_songs))
            self.progress_bar.setValue(0)
            self.linked_songs.reverse()
            self.ask_details()
        else:
            self.finish()

    def _save_entry(self, entry):
        """
        Save a song, if it is not there yet

        :param entry: The song in the collection
        """
        number = entry['number'] if self.numbers_check_box.isChecked() else ''
        song_id = self.existing.get(entry['id']) or self.existing.get((entry['number'], entry['title'])) or \
            self.existing.get(('', entry['title']))
        if song_id is not None:
            self.existing_count += 1
            if number:
                self._add_number(song_id, number)
            return
        try:
            data = make_song(entry, self.chords_check_box.isChecked(), self.settings.value('songs/chord notation'))
            data['songbook'] = {'name': self.collection_name, 'number': number}
            song = save_song(self.manager, data, allow_duplicate=True, are_tags_valid=self.are_tags_valid)
            self.imported_count += 1
            self.linked_songs.append((song.id, entry['id'], entry['title']))
        except (InnariError, SongConflictError, SongSaveError, SongValidationError) as error:
            log.warning('A song of Innari.it was not saved: %s', error)
            self.failed_titles.append(entry['title'])

    def _add_number(self, song_id, number):
        """
        Give its number to a song which was imported without it

        :param song_id: The id of the song
        :param number: The number in the collection
        """
        song = self.manager.get_object(Song, song_id)
        entry = next((entry for entry in song.songbook_entries if entry.songbook.name == self.collection_name), None)
        if entry is None or entry.entry:
            return
        entry.entry = number
        if self.manager.save_object(song):
            self.numbered_count += 1
            song.init_on_load(True)

    def ask_details(self):
        """
        Ask for the details of the next song
        """
        if not self.linked_songs:
            self.finish()
            return
        self.site.ask('', {'iddoc': str(self.linked_songs[-1][1])}, self.on_details_read, is_details=True)

    def on_details_read(self, text):
        """
        Add the details to the song

        :param text: The rows with the details
        """
        if self.step != 'details':
            return
        song_id, _, title = self.linked_songs.pop()
        if text is None:
            self.failure_count += 1
            if self.failure_count >= MAX_FAILURES:
                self.linked_songs.append((song_id, None, title))
                self.finish('network')
                return
        else:
            self.failure_count = 0
            try:
                add_song_details(self.manager, song_id, read_details(text))
            except SongSaveError:
                log.warning('The details of a song of Innari.it were not saved')
        self._show_progress(title)
        self.ask_details()

    def _show_progress(self, title):
        """
        Show where the import is
        """
        self.progress_bar.setValue(self.progress_bar.value() + 1)
        text = translate('SongsPlugin.InnariForm', 'Details, {number} of {count}: {title}\nAll the songs can be used '
                         'already.') if self.step == 'details' else \
            translate('SongsPlugin.InnariForm', '{number} of {count}: {title}')
        self.status_label.setText(text.format(number=self.progress_bar.value(), count=self.progress_bar.maximum(),
                                              title=title))
        self.changed.emit()

    @staticmethod
    def _show_songs():
        """
        Show the new songs in the library
        """
        Registry().get('songs').on_search_text_button_clicked()

    def finish(self, reason=''):
        """
        Stop, and tell what has been done

        :param reason: Why not everything was done, or an empty text
        """
        step, self.step = self.step, ''
        if not step:
            return
        self.work_timer.stop()
        self.entries = []
        self.progress_bar.hide()
        messages = [translate('SongsPlugin.InnariForm', 'Imported: {imported}. Already there: {existing}.').format(
            imported=self.imported_count, existing=self.existing_count)]
        if self.numbered_count:
            messages.append(translate('SongsPlugin.InnariForm', 'Songs which got their number: {count}.').format(
                count=self.numbered_count))
        if step == 'details' and self.linked_songs:
            messages.append(translate('SongsPlugin.InnariForm', 'Songs without a look at their details: '
                                      '{count}.').format(count=len(self.linked_songs)))
        elif reason == 'cancelled':
            messages.append(translate('SongsPlugin.InnariForm', 'Stopped. The next import goes on from here.'))
        if reason not in ('', 'cancelled'):
            messages.append(self.get_error(reason))
        if self.failed_titles:
            messages.append(translate('SongsPlugin.InnariForm', 'Not imported: {titles}').format(
                titles=', '.join(self.failed_titles[:12]) + ('...' if len(self.failed_titles) > 12 else '')))
        self.status_label.setText('\n'.join(messages))
        if step == 'songs' and reason:
            self._show_songs()
        self.update_buttons()
        if self.isHidden():
            self.site.close()
            self.main_window.show_status_message(' '.join(messages))

    def done(self, result):
        """
        The form is closed, while an import goes on
        """
        super().done(result)
        self.login_timer.stop()
        if not self.is_importing:
            self.site.close()

    def finalise(self):
        """
        OpenLP is closed
        """
        self.finish('cancelled')
        self.login_timer.stop()
        self.site.close()
