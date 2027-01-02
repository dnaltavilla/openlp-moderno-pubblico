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
from collections import namedtuple
import logging
import mako
import os
from pathlib import Path
from shutil import copyfile
from typing import Any

from PySide6 import QtCore, QtWidgets
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.sql import and_, or_

from openlp.core.state import State
from openlp.core.common.applocation import AppLocation
from openlp.core.common.enum import SongFirstSlideMode, SongSearch
from openlp.core.common.i18n import UiStrings, get_natural_key, translate
from openlp.core.common.path import create_paths
from openlp.core.common.registry import Registry
from openlp.core.lib import ServiceItemContext, check_item_selected, create_separated_list
from openlp.core.lib.mediamanageritem import MediaManagerItem
from openlp.core.lib.plugin import PluginStatus
from openlp.core.lib.serviceitem import ItemCapabilities
from openlp.core.lib.ui import create_widget_action, critical_error_message_box
from openlp.core.ui.icons import UiIcons
from openlp.core.ui.listeningform import is_listening_offered, show_listening_form, update_listening
from openlp.core.ui.confirmationform import ConfirmationForm
from openlp.plugins.songs.forms.editsongform import EditSongForm
from openlp.plugins.songs.forms.songexportform import SongExportForm
from openlp.plugins.songs.forms.songimportform import SongImportForm
from openlp.plugins.songs.forms.songmaintenanceform import SongMaintenanceForm
from openlp.plugins.songs.forms.songhistoryform import SongHistoryForm
from openlp.plugins.songs.forms.joinversionsform import JoinVersionsForm
from openlp.plugins.songs.forms.songversionsform import SongVersionsForm
from openlp.plugins.songs.lib.duplicates import merge_songs
from openlp.plugins.songs.forms.textimportform import TextImportForm
from openlp.plugins.songs.lib import VerseType, innari, clean_song, clean_string, delete_song, remove_notes, \
    transpose_lyrics
from openlp.plugins.songs.lib.db import Author, AuthorType, SongBook, MediaFile, Song, SongBookEntry, Topic
from openlp.plugins.songs.lib.hiddenbooks import get_hidden_songs
from openlp.plugins.songs.lib.mergerules import MergedSongs, MergeRules, has_innari_title, separate_song
from openlp.plugins.songs.lib.openlyricsxml import OpenLyrics, SongXML
from openlp.plugins.songs.lib.quicksearch import find_folded_songs, find_similar_songs, find_songs, \
    find_songs_of_book, fold, is_really_found
from openlp.plugins.songs.lib.songfinder import SongFinder
from openlp.plugins.songs.lib.songstore import save_song, song_to_dict
from openlp.plugins.songs.lib.ui import SongStrings
from openlp.plugins.songs.lib.titlefinder import TitleFinder
from openlp.plugins.songs.lib.versions import VersionGroups, add_version_count, count_songs, create_version, \
    find_version, get_book_texts, get_repeated_numbers, get_version_label, get_version_labels, get_versions, \
    is_name_used, set_default_version, suggest_name
from openlp.plugins.songs.lib.verseedit import VerseConflictError, find_verse, replace_verse_text


log = logging.getLogger(__name__)


class SongMediaItem(MediaManagerItem):
    """
    This is the custom media manager item for Songs.
    """
    songs_go_live = QtCore.Signal(list)
    songs_add_to_service = QtCore.Signal(list)
    log.info('Song Media Item loaded')

    def __init__(self, parent, plugin):
        self.icon_path = 'songs/song'
        super(SongMediaItem, self).__init__(parent, plugin)

    def setup_item(self):
        """
        Do some additional setup.
        """
        self.songs_go_live.connect(self.go_live_remote)
        self.songs_add_to_service.connect(self.add_to_service_remote)
        self.single_service_item = False
        # Holds information about whether the edit is remotely triggered and which Song is required.
        self.remote_song = -1
        # The form to edit just one verse, while it is open
        self.quick_preview_allowed = True
        self.has_search = True
        # It waits for a pause in the typing. Return and the button do not wait.
        self.search_timer = QtCore.QTimer(self, singleShot=True, interval=200)
        self.search_timer.timeout.connect(self.on_search_text_button_clicked)

    def _update_background_audio(self, song, item):
        song.media_files = []
        for i, bga in enumerate(item.background_audio):
            dest_path =\
                AppLocation.get_section_data_path(self.plugin.name) / 'audio' / str(song.id) / os.path.split(bga[0])[1]
            create_paths(dest_path.parent)
            copyfile(AppLocation.get_section_data_path('servicemanager') / bga[0], dest_path)
            song.media_files.append(MediaFile(weight=i, file_path=dest_path, file_hash=bga[1]))
        self.plugin.manager.save_object(song, True)

    def add_middle_header_bar(self):
        self.toolbar.addSeparator()
        # Song Maintenance Button
        self.maintenance_action = self.toolbar.add_toolbar_action('maintenance_action',
                                                                  icon=UiIcons().database,
                                                                  triggers=self.on_song_maintenance_click)
        self.toolbar.add_toolbar_action('listen_action', icon=UiIcons().listen,
                                        text=translate('SongsPlugin.MediaItem', 'Song Listening'),
                                        tooltip=translate('SongsPlugin.MediaItem', 'Listen for songs'),
                                        triggers=self.on_listen_click)
        self.toolbar.actions_map['listen_action'].setVisible(is_listening_offered('songs'))
        Registry().register_function('songs_listening_changed', self.on_listening_changed)

        self.add_search_to_toolbar()
        # Add in an extra toggle button
        self.favourite_toggle_button = QtWidgets.QPushButton(self)
        self.favourite_toggle_button.setObjectName('favourite_toggle_button')
        self.favourite_toggle_button.setIcon(UiIcons().favourite)
        self.favourite_toggle_button.setCheckable(True)
        self.favourite_toggle_button.setChecked(self.settings.value('songs/favourites_toggled'))
        self.search_button_layout.insertWidget(1, self.favourite_toggle_button)
        # Signals and slots
        Registry().register_function('songs_load_list', self.on_song_list_load)
        Registry().register_function('songs_preview', self.on_preview_click)
        self.search_text_edit.searchTypeChanged.connect(self.on_search_text_button_clicked)
        self.favourite_toggle_button.toggled.connect(self.on_favourite_toggle_button_clicked)

    def add_custom_context_actions(self):
        create_widget_action(self.list_view, separator=True)
        create_widget_action(
            self.list_view, text=translate('OpenLP.MediaManagerItem', '&Clone'), icon=UiIcons().clone,
            triggers=self.on_clone_click)
        create_widget_action(
            self.list_view,
            text=translate('OpenLP.SongsPlugin', 'Toggle Favourite'),
            icon=UiIcons().favourite,
            triggers=self.on_favourite_click
        )
        self.versions_menu = QtWidgets.QMenu(translate('SongsPlugin.MediaItem', '&Versions of the song'),
                                             self.list_view)
        self.versions_menu.setIcon(UiIcons().clone)
        self.new_version_action = create_widget_action(
            self.versions_menu, text=translate('SongsPlugin.MediaItem', '&New version...'),
            triggers=self.on_new_version_click)
        self.manage_versions_action = create_widget_action(
            self.versions_menu, text=translate('SongsPlugin.MediaItem', '&Manage the versions...'),
            triggers=self.on_manage_versions_click)
        self.join_versions_action = create_widget_action(
            self.versions_menu, text=translate('SongsPlugin.MediaItem', '&Make versions of one song'),
            triggers=self.on_join_versions_click)
        self.versions_menu.aboutToShow.connect(self.update_versions_menu)
        self.list_view.addAction(self.versions_menu.menuAction())
        self.history_action = create_widget_action(
            self.list_view, text=translate('SongsPlugin.MediaItem', '&History of the changes...'), icon=UiIcons().time,
            triggers=self.on_history_click)

    def on_focus(self):
        self.search_text_edit.setFocus()
        self.search_text_edit.selectAll()

    def config_update(self):
        """
        Is triggered when the songs config is updated
        """
        log.debug('config_updated')
        self.is_search_as_you_type_enabled = self.settings.value('advanced/search as type')
        self.update_service_on_edit = self.settings.value('songs/update service on edit')
        self.add_song_from_service = self.settings.value('songs/add song from service')

    def retranslate_ui(self):
        self.search_text_label.setText('{text}:'.format(text=UiStrings().Search))
        self.search_text_button.setText(UiStrings().Search)
        self.maintenance_action.setText(SongStrings().SongMaintenance)
        self.maintenance_action.setToolTip(translate('SongsPlugin.MediaItem',
                                                     'Maintain the lists of authors, topics and books.'))
        self.favourite_toggle_button.setToolTip(translate('SongsPlugin.MediaItem',
                                                          'Show only favourites'))

    def initialise(self):
        """
        Initialise variables when they cannot be initialised in the constructor.
        """
        self.song_maintenance_form = SongMaintenanceForm(self.plugin.manager, self)
        # The window with the versions of a song, while it is open
        self.versions_form = None
        self.list_view.activate_item_drops()
        self.list_view.items_dropped.connect(self.on_items_dropped)
        self.count_label = QtWidgets.QLabel(self)
        self.count_label.setObjectName('song_count_label')
        self.count_label.setContentsMargins(6, 2, 6, 2)
        # It does not decide how narrow the library can be
        self.count_label.setSizePolicy(QtWidgets.QSizePolicy.Policy.Ignored, QtWidgets.QSizePolicy.Policy.Fixed)
        self.page_layout.addWidget(self.count_label)
        self.count_timer = QtCore.QTimer(self)
        self.count_timer.setSingleShot(True)
        self.count_timer.timeout.connect(self.update_count)
        model = self.list_view.model()
        for signal in (model.rowsInserted, model.rowsRemoved, model.modelReset):
            signal.connect(lambda *_: self.count_timer.start(0))
        self.count_timer.start(0)
        self.edit_song_form = EditSongForm(self, self.main_window, self.plugin.manager)
        self.open_lyrics = OpenLyrics(self.plugin.manager)
        self.search_text_edit.set_search_types([
            (SongSearch.Entire, UiIcons().music,
                translate('SongsPlugin.MediaItem', 'Entire Song'),
                translate('SongsPlugin.MediaItem', 'Search Entire Song...')),
            (SongSearch.Titles, UiIcons().search_text,
                translate('SongsPlugin.MediaItem', 'Titles'),
                translate('SongsPlugin.MediaItem', 'Search Titles...')),
            (SongSearch.Lyrics, UiIcons().search_lyrics,
                translate('SongsPlugin.MediaItem', 'Lyrics'),
                translate('SongsPlugin.MediaItem', 'Search Lyrics...')),
            (SongSearch.Authors, UiIcons().user, SongStrings().Authors,
                translate('SongsPlugin.MediaItem', 'Search Authors...')),
            (SongSearch.Topics, UiIcons().light_bulb, SongStrings().Topics,
                translate('SongsPlugin.MediaItem', 'Search Topics...')),
            (SongSearch.Books, UiIcons().address, SongStrings().SongBooks,
                translate('SongsPlugin.MediaItem', 'Search Songbooks...')),
            (SongSearch.Themes, UiIcons().theme, UiStrings().Themes, UiStrings().SearchThemes),
            (SongSearch.Copyright, UiIcons().copyright,
                translate('SongsPlugin.MediaItem', 'Copyright'),
                translate('SongsPlugin.MediaItem', 'Search Copyright...')),
            (SongSearch.CCLInumber, UiIcons().search_ccli,
                translate('SongsPlugin.MediaItem', 'CCLI number'),
                translate('SongsPlugin.MediaItem', 'Search CCLI number...'))
        ])
        self.config_update()

    def update_count(self):
        """
        Show how many songs are in the list, and how many there are
        """
        # With some searches a song is there more than once
        shown = len({self.list_view.item(row).data(QtCore.Qt.ItemDataRole.UserRole)
                     for row in range(self.list_view.count())} - {None})
        rows, total = count_songs(self.plugin.manager)
        if shown < rows:
            text = translate('SongsPlugin.MediaItem', 'Songs: {shown} of {total}').format(shown=shown, total=rows)
        else:
            text = translate('SongsPlugin.MediaItem', 'Songs: {total}').format(total=rows)
        self.count_label.setText(text)
        self.count_label.setToolTip(translate(
            'SongsPlugin.MediaItem', 'Including all the versions: {total}').format(total=total)
            if total > rows else text)

    def on_favourite_toggle_button_clicked(self, checked: bool) -> None:
        """Run the search when the button is clicked, and save the state to the settings"""
        self.settings.setValue('songs/favourites_toggled', checked)
        self.on_search_text_button_clicked()

    def on_search_text_button_clicked(self):
        self.search_timer.stop()
        # Reload the list considering the new search type.
        search_keywords = str(self.search_text_edit.displayText())
        search_type = self.search_text_edit.current_search_type()
        filter_clauses = []
        is_fav = self.favourite_toggle_button.isChecked()
        if is_fav and search_type not in [SongSearch.Authors, SongSearch.Topics]:
            filter_clauses.append(Song.is_favourite.is_(True))
        if search_type == SongSearch.Entire:
            log.debug('Entire Song Search')
            search_results = self.search_entire(search_keywords, *filter_clauses)
            self.display_results_song(search_results or self.search_similar(search_keywords, *filter_clauses))
        elif search_type == SongSearch.Titles:
            log.debug('Titles Search')
            search_string = '%{text}%'.format(text=clean_string(search_keywords))
            search_results = self.plugin.manager.get_all_objects(
                Song, [*filter_clauses, Song.search_title.like(search_string)])
            search_results = self._add_folded(search_results, search_keywords, True, False, *filter_clauses)
            self.display_results_song(search_results or self.search_similar(
                search_keywords, *filter_clauses, has_lyrics=False))
        elif search_type == SongSearch.Lyrics:
            log.debug('Lyrics Search')
            search_string = '%{text}%'.format(text=clean_string(search_keywords))
            search_results = self.plugin.manager.get_all_objects(
                Song, [*filter_clauses, Song.search_lyrics.like(search_string)])
            search_results = self._add_folded(search_results, search_keywords, False, True, *filter_clauses)
            self.display_results_song(search_results or self.search_similar(
                search_keywords, *filter_clauses, has_titles=False))
        elif search_type == SongSearch.Authors:
            log.debug('Authors Search')
            search_results = [author for author in self.plugin.manager.get_all_objects(Author)
                              if fold(search_keywords) in fold(author.display_name)]
            self.display_results_author(search_results, is_fav)
        elif search_type == SongSearch.Topics:
            log.debug('Topics Search')
            search_results = [topic for topic in self.plugin.manager.get_all_objects(Topic)
                              if fold(search_keywords) in fold(topic.name)]
            self.display_results_topic(search_results, is_fav)
        elif search_type == SongSearch.Books:
            log.debug('Songbook Search')
            search_keywords = search_keywords.rpartition(' ')
            search_book = fold(search_keywords[0])
            book_ids = [book.id for book in self.plugin.manager.get_all_objects(SongBook)
                        if fold(book.name).startswith(search_book)]
            search_entry = '{text}%'.format(text=search_keywords[2])
            filter_clauses.extend([
                SongBook.id.in_(book_ids),
                SongBookEntry.entry.like(search_entry),
                Song.temporary.is_(False)
            ])
            search_results = self.plugin.manager.session.query(
                SongBookEntry.entry,
                SongBook.name,
                Song
            ).join(Song).join(SongBook).filter(*filter_clauses).all()
            groups = VersionGroups(self.plugin.manager)
            # The versions of a song usually have the same number in the same book
            search_results = list(dict.fromkeys(
                (None if groups.repeated.get(book) == entry else entry, book,
                 add_version_count(song.title, versions) if versions else song.full_title, song.id)
                for entry, book, found_song in search_results
                for song, versions in self._collapse_versions([found_song], groups)))
            self.display_results_book(search_results)
        elif search_type == SongSearch.Themes:
            log.debug('Theme Search')
            search_string = '%{text}%'.format(text=search_keywords)
            filter_clauses.append(Song.theme_name.like(search_string))
            search_results = self.plugin.manager.get_all_objects(Song, filter_clauses)
            self.display_results_themes(search_results)
        elif search_type == SongSearch.Copyright:
            log.debug('Copyright Search')
            search_string = '%{text}%'.format(text=search_keywords)
            filter_clauses.extend([
                Song.copyright.like(search_string),
                Song.copyright != ''
            ])
            search_results = self.plugin.manager.get_all_objects(Song, filter_clauses)
            self.display_results_song(search_results)
        elif search_type == SongSearch.CCLInumber:
            log.debug('CCLI number Search')
            search_string = '%{text}%'.format(text=search_keywords)
            filter_clauses.extend([
                Song.ccli_number.like(search_string),
                Song.ccli_number != ''
            ])
            search_results = self.plugin.manager.get_all_objects(Song, filter_clauses)
            self.display_results_cclinumber(search_results)

    def _add_folded(self, songs, search_keywords: str, has_titles: bool, has_lyrics: bool, *filter_clauses):
        """
        Add the songs which have the text with other accents

        :param songs: The songs which the database has found
        :param search_keywords: What is searched
        :param has_titles: Search in the titles
        :param has_lyrics: Search in the words of the songs
        :param filter_clauses: What the songs also have to be
        """
        folded = find_folded_songs(self.plugin.manager, search_keywords, has_titles, has_lyrics, *filter_clauses)
        return self._join(songs, folded)

    @staticmethod
    def _join(songs, others):
        """
        Join two lists of songs. Each song is there only once.
        """
        ids = {song.id for song in songs}
        return [*songs, *(song for song in others if song.id not in ids)]

    def search_entire(self, search_keywords: str, *filter_clauses):
        song_clauses = filter_clauses
        search_string = '%{text}%'.format(text=clean_string(search_keywords))
        filter_clauses = list(filter_clauses)
        filter_clauses.append(
            or_(
                SongBook.name.like(search_string), SongBookEntry.entry.like(search_string),
                # The number can be written before or after the name of the book, as in "131 Hymns"
                (SongBook.name + ' ' + SongBookEntry.entry).like(search_string),
                (SongBookEntry.entry + ' ' + SongBook.name).like(search_string),
                # hint: search_title contains alternate title
                Song.search_title.like(search_string), Song.search_lyrics.like(search_string),
                Song.comments.like(search_string)
            )
        )
        songs = self.plugin.manager.session.query(Song) \
            .join(SongBookEntry, isouter=True) \
            .join(SongBook, isouter=True) \
            .filter(*filter_clauses) \
            .all()
        songs = [song for song in songs if is_really_found(song, clean_string(search_keywords))]
        songs = self._add_folded(songs, search_keywords, True, True, *song_clauses)
        return self._join(songs, find_songs_of_book(self.plugin.manager, search_keywords, *song_clauses))

    def search_similar(self, search_keywords: str, *filter_clauses, **parts):
        """
        Look for songs with nearly the same words, as nothing has exactly these. A typing error should not matter.

        :param search_keywords: What is searched
        :param filter_clauses: What the songs also have to be
        :param parts: Where to search, see find_similar_songs
        """
        songs = find_similar_songs(self.plugin.manager, search_keywords, parts.get('has_titles', True),
                                   parts.get('has_lyrics', True), *filter_clauses)
        if songs:
            self.main_window.show_status_message(translate(
                'SongsPlugin.MediaItem', 'No song has exactly this text. These are similar.'))
        return songs

    def on_song_list_load(self):
        """
        Handle the exit from the edit dialog and trigger remote updates of songs
        """
        log.debug('on_song_list_load - start')
        # Called to redisplay the song list screen edit from a search or from the exit of the Song edit dialog.
        self.on_search_text_button_clicked()
        log.debug('on_song_list_load - finished')

    def _collapse_versions(self, songs, groups=None):
        """
        Get one row for all the versions of a song

        :param songs: The songs which were found. The temporary ones are left out.
        :param groups: The versions, when they have already been read
        :return: A list of tuples with the default version and all the versions
        """
        groups = groups or VersionGroups(self.plugin.manager)
        return groups.collapse(song for song in songs if not song.temporary)

    def _add_song_row(self, text, song, versions):
        """
        Add a song to the list

        :param text: The text of the row
        :param song: The song, or its default version
        :param versions: All its versions, or an empty list
        """
        item = QtWidgets.QListWidgetItem(text)
        item.setData(QtCore.Qt.ItemDataRole.UserRole, song.id)
        if versions:
            item.setToolTip('\n'.join([translate('SongsPlugin.MediaItem', 'Versions, the default one first:'),
                                       *map(get_version_label, versions)]))
        self.list_view.addItem(item)
        return item

    @staticmethod
    def _get_song_text(song, versions, groups, rules, state):
        """
        Get the title of a song with its song books, or with the authors if it is in none

        :param song: The song, or its default version
        :param versions: All its versions, or an empty list
        :param groups: The VersionGroups
        :param rules: The MergeRules
        :param state: The MergedSongs
        """
        title = song.title if versions else song.full_title
        books = groups.get_books(song)
        if not books:
            return song.song_detail.replace(song.full_title, title, 1) if versions else song.song_detail
        if any(version.number is not None for version in versions) and \
                not has_innari_title(versions, [name for name, _ in books], rules, state):
            # An own title next to a song book of Innari.it would look like the title which the song has there
            if not versions[0].books:
                return song.song_detail.replace(song.full_title, title, 1)
            books = []
        sound = ' (A)' if song.song_detail.startswith(f'{song.full_title} (A)') else ''
        return f'{title}{sound} ({groups.describe_books(books)})' if books else f'{title}{sound}'

    def display_results_song(self, search_results):
        """
        Display the song search results in the media manager list

        :param search_results: A list of db Song objects
        :return: None
        """
        def get_row_key(row):
            """Get the key to sort by"""
            return row[0].sort_key, (row[0].version_name or '').lower()

        log.debug('display results Song')
        self.save_auto_select_id()
        self.list_view.clear()
        # Do not display temporary songs
        groups = VersionGroups(self.plugin.manager)
        rows = self._collapse_versions(search_results, groups)
        rows.sort(key=get_row_key)
        rules, state = MergeRules.load(self.settings), MergedSongs(self.plugin.manager)
        for song, versions in rows:
            text = self._get_song_text(song, versions, groups, rules, state)
            song_name = self._add_song_row(add_version_count(text, versions), song, versions)
            # Auto-select the item if name has been set
            if self.auto_select_id == song.id or any(self.auto_select_id == version.id for version in versions):
                self.list_view.setCurrentItem(song_name)
        self.auto_select_id = -1

    def display_results_author(self, search_results: list[Author], is_fav: bool = False):
        """
        Display the song search results in the media manager list, grouped by author

        :param search_results: A list of db Author objects
        :return: None
        """
        def get_author_key(author):
            """Get the key to sort by"""
            return get_natural_key(author.display_name)

        def get_song_key(song):
            """Get the key to sort by"""
            return song.sort_key

        log.debug('display results Author')
        self.list_view.clear()
        search_results.sort(key=get_author_key)
        groups = VersionGroups(self.plugin.manager)
        for author in search_results:
            if is_fav:
                songs = [author_song.song for author_song in author.authors_songs if author_song.song.is_favourite]
            else:
                songs = [author_song.song for author_song in author.authors_songs]
            songs.sort(key=get_song_key)
            for song, versions in self._collapse_versions(songs, groups):
                title = add_version_count(song.title, versions) if versions else song.full_title
                self._add_song_row(f'{author.display_name} ({title})', song, versions)

    def display_results_book(self, search_results):
        """
        Display the song search results in the media manager list, grouped by book and entry

        :param search_results: A tuple containing (songbook entry, book name, song title, song id)
        :return: None
        """
        def get_songbook_key(text):
            """
            Get the key to sort by
            :param text: the text tuple to be processed.
            """
            return get_natural_key('{0} {1} {2}'.format(text[1], text[0] or '', text[2]))

        log.debug('display results Book')
        self.list_view.clear()
        search_results.sort(key=get_songbook_key)
        for result in search_results:
            song_detail = f'{SongBookEntry.get_display_name(result[1], result[0])}: {result[2]}'
            song_name = QtWidgets.QListWidgetItem(song_detail)
            song_name.setData(QtCore.Qt.ItemDataRole.UserRole, result[3])
            self.list_view.addItem(song_name)

    def display_results_topic(self, search_results, is_fav: bool = False):
        """
        Display the song search results in the media manager list, grouped by topic

        :param search_results: A list of db Topic objects
        :return: None
        """
        def get_topic_key(topic):
            """Get the key to sort by"""
            return get_natural_key(topic.name)

        def get_song_key(song):
            """Get the key to sort by"""
            return song.sort_key

        log.debug('display results Topic')
        self.list_view.clear()
        search_results.sort(key=get_topic_key)
        groups = VersionGroups(self.plugin.manager)
        for topic in search_results:
            topic.songs.sort(key=get_song_key)
            songs = [song for song in topic.songs if song.is_favourite or not is_fav]
            for song, versions in self._collapse_versions(songs, groups):
                self._add_song_row(f'{topic.name} ({add_version_count(song.title, versions)})', song, versions)

    def display_results_themes(self, search_results):
        """
        Display the song search results in the media manager list, sorted by theme

        :param search_results: A list of db Song objects
        :return: None
        """
        def get_theme_key(song):
            """Get the key to sort by"""
            return get_natural_key(song.theme_name), song.sort_key

        log.debug('display results Themes')
        self.list_view.clear()
        search_results.sort(key=get_theme_key)
        used = set()
        groups = VersionGroups(self.plugin.manager)
        for song in search_results:
            # The versions of a song can have different themes, so there is one row for each theme
            for default, versions in self._collapse_versions([song], groups):
                if (song.theme_name, default.id) not in used:
                    used.add((song.theme_name, default.id))
                    self._add_song_row(f'{song.theme_name} ({add_version_count(song.title, versions)})', default,
                                       versions)

    def display_results_cclinumber(self, search_results):
        """
        Display the song search results in the media manager list, sorted by CCLI number

        :param search_results: A list of db Song objects
        :return: None
        """
        def get_cclinumber_key(song):
            """Get the key to sort by"""
            return get_natural_key(song.ccli_number), song.sort_key

        log.debug('display results CCLI number')
        self.list_view.clear()
        search_results.sort(key=get_cclinumber_key)
        for song, versions in self._collapse_versions(search_results):
            self._add_song_row(f'{song.ccli_number} ({add_version_count(song.title, versions)})', song, versions)

    def on_clear_text_button_click(self):
        """
        Clear the search text.
        """
        self.search_text_edit.clear()
        self.on_search_text_button_clicked()

    def on_search_text_edit_changed(self, text):
        """
        If search as type enabled invoke the search on each key press. If the Lyrics are being searched do not start
        till 7 characters have been entered.
        """
        if self.is_search_as_you_type_enabled:
            search_length = 1
            if self.search_text_edit.current_search_type() == SongSearch.Entire:
                search_length = 4
            elif self.search_text_edit.current_search_type() == SongSearch.Lyrics:
                search_length = 3
            self.search_timer.stop()
            if len(text) > search_length:
                # Not for each letter: the next one has to appear at once
                self.search_timer.start()
            elif not text:
                self.on_clear_text_button_click()

    def on_listening_changed(self):
        """
        The user has shown or hidden the recognition
        """
        update_listening('songs', self)

    def get_written_finder(self):
        """
        Get what finds the songs in the picture of a service
        """
        return TitleFinder(self)

    def on_listen_click(self):
        """
        Suggest the songs whose words are heard
        """
        return show_listening_form('songs', SongFinder, self)

    def on_import_click(self):
        if not hasattr(self, 'import_wizard'):
            self.import_wizard = SongImportForm(self, self.plugin)
        self.import_wizard.exec()
        # Run song load as list may have been cancelled but some songs loaded
        Registry().execute('songs_load_list')

    def on_export_click(self):
        if not hasattr(self, 'export_wizard'):
            self.export_wizard = SongExportForm(self, self.plugin)
        self.export_wizard.exec()

    def on_new_click(self):
        log.debug('on_new_click')
        if self.edit_song_form.can_open():
            self.edit_song_form.new_song()
            self.edit_song_form.open_editor(self._on_song_created)

    def _on_song_created(self):
        """
        A new song has been written and saved
        """
        self.on_clear_text_button_click()
        self.on_selection_change()
        self.auto_select_id = -1

    def create_song_maintenance_form(self, parent):
        """
        Create a form to maintain the authors, the topics and the songbooks

        :param parent: The window which waits for the form
        """
        return SongMaintenanceForm(self.plugin.manager, parent)

    def recover_draft(self):
        """
        Offer the song which was being written when OpenLP was interrupted
        """
        state = self.edit_song_form.load_draft()
        if state is None or not self.edit_song_form.ask_to_recover(state.get('title', '')):
            return
        song_id = state.get('song_id')
        try:
            if song_id and self.plugin.manager.get_object(Song, song_id):
                self.edit_song_form.load_song(song_id)
                self.edit_song_form.open_editor(lambda: self._on_song_edited(song_id), state)
            else:
                self.edit_song_form.new_song()
                self.edit_song_form.open_editor(self._on_song_created, state)
        except (KeyError, TypeError, ValueError, AttributeError):
            log.exception('The draft is not valid')

    def on_song_maintenance_click(self):
        self.song_maintenance_form.exec()

    def on_remote_edit(self, song_id, preview=False):
        """
        Called by ServiceManager or SlideController by event passing the Song Id in the payload along with an indicator
        to say which type of display is required.
        :param song_id: the id of the song
        :param preview: show we preview after the update
        """
        log.debug('on_remote_edit for song {song}'.format(song=song_id))
        song_id = int(song_id)
        valid = self.plugin.manager.get_object(Song, song_id)
        if valid:
            self._open_song(song_id, preview)

    def _open_song(self, song_id, preview=False, update_service=True):
        """
        Open a song in the song editor

        :param song_id: The id of the song
        :param preview: Show the button to preview the song
        :param update_service: Update the song in the service, once it has been saved
        """
        if self.edit_song_form.can_open():
            self.edit_song_form.load_song(song_id, preview)
            self.edit_song_form.open_editor(lambda: self._on_song_edited(song_id, update_service))

    def preview_song(self, song_id):
        """
        Show a song in the preview, at the same slide if it is already there

        :param song_id: The id of the song
        """
        service_item = self.build_item_from_id(song_id)
        if service_item:
            service_item.from_plugin = True
            self.preview_controller.song_edit = self.preview_controller.is_same_source(service_item)
            self.preview_controller.add_service_item(service_item)

    def _on_song_edited(self, song_id, update_service=True):
        """
        A song has been changed and saved. What the audience sees only changes when the user says so.

        :param song_id: The id of the song
        :param update_service: Update the song in the service
        """
        self.auto_select_id = -1
        self.on_song_list_load()
        self.update_song_items(song_id, update_live=False, update_service=update_service)

    def on_quick_edit(self, song_id, verse_definition, slide_text):
        """
        Called by the live and the preview controller to edit just the verse shown on a slide.

        :param song_id: The id of the song
        :param verse_definition: The verse definition of the slide, e.g. "V1"
        :param slide_text: The text of the slide
        :return: The text of the verse and a function to save it, or None if it cannot be edited. The function gets the
            new text, and returns an error message and the new service item. One of them is None.
        """
        log.debug('on_quick_edit for song {song}'.format(song=song_id))
        if song_id and self.edit_song_form.is_editing(int(song_id)):
            self.edit_song_form.bring_to_front()
            self.main_window.show_status_message(translate(
                'SongsPlugin.MediaItem', 'This song is open in the song editor, change it there.'))
            return None
        song = self.plugin.manager.get_object(Song, int(song_id)) if song_id else None
        verse = find_verse(song.lyrics, verse_definition, slide_text) if song else None
        if verse is None:
            critical_error_message_box(message=translate(
                'SongsPlugin.MediaItem', 'This slide cannot be edited, because it does not match any verse of a song '
                'in the database.'))
            return None
        position, old_text = verse

        def save(new_text):
            """Save the verse and build the new service item"""
            error = self._save_verse(song_id, position, old_text, new_text)
            if error:
                return error, None
            self.remote_song = int(song_id)
            self.remote_triggered = True
            try:
                return None, self.build_service_item(remote=True)
            finally:
                self.remote_song = -1
                self.remote_triggered = None

        return old_text, save

    def import_text(self, text='', title='', parent=None, address=''):
        """
        Create a song from a text, which the user can check and change before it is saved

        :param text: The text to start from. The user can also paste it, or read it from an image.
        :param title: The title, when it is not part of the text
        :param parent: The parent of the form
        :param address: The web page of the text. A song of Innari.it remembers it.
        :return: The id of the new song, or None
        """
        form = TextImportForm(parent or self.main_window, self.plugin.manager, self.edit_song_form.are_tags_valid)
        try:
            if text:
                form.set_text(text, title)
                form.address = address if innari.get_song_id(address) else ''
            if form.exec() != QtWidgets.QDialog.DialogCode.Accepted:
                return None
            song_id = form.saved_song_id
        finally:
            form.deleteLater()
        self.on_search_text_button_clicked()
        self.main_window.show_status_message(translate('SongsPlugin.MediaItem', 'Song saved.'))
        return song_id

    def find_remote_songs(self, text, max_results):
        """
        Search the songs for a remote

        :param text: The text to search for in the titles, the lyrics, the authors and the song books
        :param max_results: The maximum number of songs
        """
        songs = self.search_entire(text) if text else self.plugin.manager.get_all_objects(Song)
        rows = sorted(self._collapse_versions(songs), key=lambda row: row[0].sort_key)
        return [{'id': song.id, 'title': song.title if versions else song.full_title,
                 'alternate_title': song.alternate_title or '',
                 'versions': [{'id': version.id, 'name': get_version_label(version)} for version in versions],
                 'authors': [author.display_name for author in song.authors]}
                for song, versions in rows[:max_results]]

    def find_quickly(self, text, max_results=40):
        """
        Find songs for the web remote, the ones which fit best first

        :param text: What is searched, or nothing for the favourites
        :param max_results: The maximum number of songs
        """
        return find_songs(self.plugin.manager, text, max_results)

    def get_remote_song(self, song_id):
        """
        Get the data of a song for a remote, or None if it does not exist

        :param song_id: The id of the song
        """
        song = self.plugin.manager.get_object(Song, song_id)
        if song is None:
            return None
        live_item = self.live_controller.service_item
        is_live = bool(live_item and live_item.name == self.plugin.name and live_item.edit_id == song_id)
        return {**song_to_dict(song), 'is_live': is_live}

    def open_example_song(self, title, verses):
        """
        Show a song in the preview which is not in the library. Temporary songs are deleted when OpenLP is closed.

        :param title: The title
        :param verses: The texts of the first verse, of the chorus and of the second verse
        """
        manager = self.plugin.manager
        song = manager.get_object_filtered(Song, and_(Song.temporary.is_(True), Song.title == title))
        if song is None:
            xml = SongXML()
            for (kind, number), text in zip((('v', '1'), ('c', '1'), ('v', '2')), verses):
                xml.add_verse_to_lyrics(kind, number, text)
            song = Song(title=title, alternate_title='', lyrics=str(xml.extract_xml(), 'utf-8'), copyright='',
                        comments='', ccli_number='', verse_order='v1 c1 v2 c1', temporary=True)
            clean_song(manager, song)
            manager.save_object(song)
        service_item = self.build_service_item(self.create_item_from_id(song.id))
        if service_item:
            service_item.from_plugin = True
            Registry().get('preview_controller').add_service_item(service_item)

    def get_titles(self):
        """
        Get the names of all the songs, without reading their words

        :return: A list of dictionaries, in the order of the alphabet
        """
        hidden_songs = get_hidden_songs(self.plugin.manager)
        rows = [row[1:] for row in self.plugin.manager.session.query(
            Song.id, Song.title, Song.alternate_title, Song.version_name).filter(Song.temporary.is_(False))
            if row[0] not in hidden_songs]
        return [{'title': title, 'alternate_title': alternate_title or '', 'version': version_name or ''}
                for title, alternate_title, version_name in
                sorted(rows, key=lambda row: (get_natural_key(row[0]), row[2] or ''))]

    def get_live_song(self):
        """
        Get the data of the live song for a remote, or None if there is no song or it is not in the database
        """
        live_item = self.live_controller.service_item
        if not live_item or live_item.name != self.plugin.name or not live_item.edit_id:
            return None
        return self.get_remote_song(live_item.edit_id)

    def save_remote_song(self, data, song_id=None):
        """
        Create or change a song for a remote, then update it wherever it is used

        :param data: The data of the song
        :param song_id: The id of the song to change, or None to create a new one
        :return: The data of the saved song, or None if the song is open in the song editor
        """
        if song_id is not None and self.edit_song_form.isVisible() and self.edit_song_form.song and \
                self.edit_song_form.song.id == song_id:
            return None
        song = save_song(self.plugin.manager, data, song_id, data.get('allow_duplicate') is True,
                         self.edit_song_form.are_tags_valid)
        self.on_search_text_button_clicked()
        if song_id is not None:
            self.update_song_items(song_id)
        return self.get_remote_song(song.id)

    def update_song_items(self, song_id, update_live=True, update_service=True):
        """
        Update a song which has been changed in the service, in the preview and in the live controller, if it is there

        :param song_id: The id of the song
        :param update_live: Change what is live. Otherwise the live controller asks the user.
        :param update_service: Change the song in the service
        """
        items = [entry['service_item'] for entry in self.service_manager.service_items]
        items.extend([self.live_controller.service_item, self.preview_controller.service_item])
        if not any(item and item.name == self.plugin.name and item.edit_id == song_id for item in items):
            return
        self.remote_song = song_id
        self.remote_triggered = True
        try:
            new_item = self.build_service_item(remote=True)
        finally:
            self.remote_song = -1
            self.remote_triggered = None
        if new_item:
            self.preview_controller.refresh_edited_item(new_item)
            self.live_controller.replace_edited_item(new_item, update_live, update_service)

    def _save_verse(self, song_id, position, old_text, new_text):
        """
        Save the new text of a verse.

        :param song_id: The id of the song
        :param position: The position of the verse in the song
        :param old_text: The text before it was edited
        :param new_text: The new text
        :return: An error message, or None if the verse has been saved
        """
        if not new_text.strip():
            return translate('SongsPlugin.MediaItem', 'You need to type some text into the verse.')
        if self.settings.value('songs/enable chords'):
            try:
                transpose_lyrics(new_text, 0)
            except KeyError as error:
                return translate('SongsPlugin.MediaItem', 'An invalid chord was detected: {error}').format(error=error)
        if self.edit_song_form.is_editing(int(song_id)):
            return translate('SongsPlugin.MediaItem', 'This song is open in the song editor, change it there.')
        if not self.edit_song_form.are_tags_valid(new_text):
            return translate('SongsPlugin.MediaItem', 'There are misplaced formatting tags in the verse. Please '
                             'correct these tags before continuing.')
        song = self.plugin.manager.get_object(Song, int(song_id))
        if song is None:
            return translate('SongsPlugin.MediaItem', 'The song has been deleted, the verse cannot be saved.')
        old_lyrics, old_search_lyrics = song.lyrics, song.search_lyrics
        saved = False
        try:
            song.lyrics = replace_verse_text(old_lyrics, position, old_text, new_text)
            clean_song(self.plugin.manager, song)
            saved = self.plugin.manager.save_object(song)
        except VerseConflictError:
            return translate('SongsPlugin.MediaItem', 'The verse has been changed by somebody else in the meantime. '
                             'Copy your text, cancel and edit the verse again.')
        except (ValueError, SQLAlchemyError):
            log.exception('Could not save the verse')
        if not saved:
            song.lyrics, song.search_lyrics = old_lyrics, old_search_lyrics
            return translate('SongsPlugin.MediaItem', 'The verse could not be saved. The live text has not been '
                             'changed.')
        Registry().execute('song_changed', song.id)
        return None

    def on_edit_click(self):
        """
        Edit a song
        """
        log.debug('on_edit_click')
        if check_item_selected(self.list_view, UiStrings().SelectEdit):
            item_id = self.list_view.currentItem().data(QtCore.Qt.ItemDataRole.UserRole)
            self._open_song(item_id, update_service=self.update_service_on_edit)

    def on_delete_click(self):
        """
        Remove a song or songs from the list and database
        """
        if check_item_selected(self.list_view, UiStrings().SelectDelete):
            songs = [version for song in self._get_selected_songs()
                     for version in get_versions(self.plugin.manager, song)]
            if any(self.edit_song_form.is_editing(song.id) for song in songs):
                critical_error_message_box(message=translate(
                    'SongsPlugin.MediaItem', 'A song which is open in the song editor cannot be deleted.'))
                return
            text = translate('SongsPlugin.MediaItem', 'Are you sure you want to delete these songs?')
            if len(songs) > len(self.list_view.selectedItems()):
                text += '\n' + translate('SongsPlugin.MediaItem', 'All the versions are deleted. To delete just one, '
                                         'close this window and choose "Manage the versions" in the menu of the song.')
            delete_confirmed = ConfirmationForm(self, UiStrings().ConfirmDelete, [song.song_detail for song in songs],
                                                text).exec()
            if not delete_confirmed:
                return
            self.application.set_busy_cursor()
            self.main_window.display_progress_bar(len(songs))
            for song_id in [song.id for song in songs]:
                delete_song(song_id, self.plugin)
                self.main_window.increment_progress_bar()
            self.main_window.finished_progress_bar()
            self.application.set_normal_cursor()
            self.on_search_text_button_clicked()

    def on_clone_click(self):
        """
        Clone a Song
        """
        log.debug('on_clone_click')
        if check_item_selected(self.list_view, UiStrings().SelectEdit):
            item_id = self.list_view.currentItem().data(QtCore.Qt.ItemDataRole.UserRole)
            old_song = self.plugin.manager.get_object(Song, item_id)
            song_xml = self.open_lyrics.song_to_xml(old_song)
            new_song = self.open_lyrics.xml_to_song(song_xml)
            # A song of its own, and not a version of the old one
            new_song.version_group = new_song.version_name = None
            new_song.is_default_version = False
            new_song.title = '{title} <{text}>'.format(title=new_song.title,
                                                       text=translate('SongsPlugin.MediaItem',
                                                                      'copy', 'For song cloning'))
            # Copy audio files from the old to the new song
            if len(old_song.media_files) > 0:
                save_path = AppLocation.get_section_data_path(self.plugin.name) / 'audio' / str(new_song.id)
                create_paths(save_path)
                for media_file in old_song.media_files:
                    new_media_file_path = save_path / media_file.file_path.name
                    copyfile(media_file.file_path, new_media_file_path)
                    new_media_file = MediaFile()
                    new_media_file.file_path = new_media_file_path
                    new_media_file.file_hash = media_file.file_hash
                    new_media_file.type = media_file.type
                    new_media_file.weight = media_file.weight
                    new_song.media_files.append(new_media_file)
            self.plugin.manager.save_object(new_song)
            new_song.init_on_load()
            Registry().execute('song_changed', new_song.id)
        self.on_song_list_load()

    def _get_selected_songs(self):
        """
        Get the selected songs, the current one first
        """
        items = self.list_view.selectedItems()
        items.sort(key=lambda item: item is not self.list_view.currentItem())
        songs = [self.plugin.manager.get_object(Song, item.data(QtCore.Qt.ItemDataRole.UserRole)) for item in items]
        return [song for song in songs if song is not None]

    def update_versions_menu(self):
        """
        Only offer what can be done with the selected songs
        """
        songs = self._get_selected_songs()
        self.new_version_action.setEnabled(len(songs) == 1)
        self.manage_versions_action.setEnabled(len(songs) == 1)
        self.join_versions_action.setEnabled(len(songs) > 1)

    def _can_change_versions(self, songs):
        """
        The song editor would write back what it has read before
        """
        if any(self.edit_song_form.is_editing(song.id) for song in songs):
            self.edit_song_form.bring_to_front()
            self.main_window.show_status_message(translate(
                'SongsPlugin.MediaItem', 'This song is open in the song editor, change it there.'))
            return False
        return True

    def _ask_version_name(self, song, title, name, is_new):
        """
        Ask for the name of a version

        :param song: The song
        :param title: The title of the window
        :param name: The name to start from
        :param is_new: The name is for a new version. Otherwise it is for this one, which may have no name.
        :return: The name, or None if the user does not want to go on
        """
        text = translate('SongsPlugin.MediaItem', 'Name of the version of "{title}":').format(title=song.title)
        while True:
            name, is_ok = QtWidgets.QInputDialog.getText(self, title, text, QtWidgets.QLineEdit.EchoMode.Normal, name)
            if not is_ok:
                return None
            name = name.strip()[:100]
            if is_new and not name:
                continue
            if not is_name_used(self.plugin.manager, song, name, is_new):
                return name
            critical_error_message_box(message=translate(
                'SongsPlugin.MediaItem', 'Another version of this song already has this name.'))

    def _on_versions_changed(self, songs):
        """
        Show the new names everywhere

        :param songs: The songs which have been changed, the one to select first
        """
        for song in songs:
            song.init_on_load(True)
            Registry().execute('song_changed', song.id)
        self.auto_select_id = songs[0].id
        self.on_search_text_button_clicked()
        for song in songs:
            self.update_song_items(song.id, update_live=False)
        # There can be another version, or another default one
        self.preview_controller.update_version_button()

    def on_new_version_click(self):
        """
        Copy the selected song into a new version
        """
        songs = self._get_selected_songs()
        if len(songs) == 1:
            self.add_version(songs[0])

    def add_version(self, song):
        """
        Copy a song into a new version and open it in the song editor

        :param song: The song
        :return: Was it copied?
        """
        if not self._can_change_versions([song]) or not self.edit_song_form.can_open():
            return False
        manager = self.plugin.manager
        name = self._ask_version_name(song, translate('SongsPlugin.MediaItem', 'New version'),
                                      suggest_name(manager, song), True)
        if name is None:
            return False
        version = create_version(manager, song, name)
        if version is None:
            critical_error_message_box(message=translate('SongsPlugin.MediaItem', 'The version could not be saved.'))
            return False
        self._on_versions_changed([version])
        self._open_song(version.id, update_service=self.update_service_on_edit)
        return True

    def rename_version(self, song):
        """
        Give another name to a version

        :param song: The version
        """
        if not self._can_change_versions([song]):
            return
        name = self._ask_version_name(song, translate('SongsPlugin.MediaItem', 'Rename the version'),
                                      song.version_name or '', False)
        if name is not None:
            song.version_name = name or None
            self.plugin.manager.save_object(song)
            self._on_versions_changed([song])

    def make_default_version(self, song_id):
        """
        Use a version whenever the user does not choose another one

        :param song_id: The id of the version
        """
        song = self.plugin.manager.get_object(Song, song_id)
        if song and self._can_change_versions(get_versions(self.plugin.manager, song)):
            set_default_version(self.plugin.manager, song)
            self._on_versions_changed([song])

    def delete_version(self, song):
        """
        Delete just one of the versions, after a question

        :param song: The version
        """
        if not self._can_change_versions([song]):
            return
        text = translate('SongsPlugin.MediaItem', 'Delete the version "{name}" of "{title}"? The other versions stay.')
        text = text.format(name=get_version_label(song), title=song.title)
        answer = QtWidgets.QMessageBox.question(self, UiStrings().ConfirmDelete, text)
        if answer != QtWidgets.QMessageBox.StandardButton.Yes:
            return
        delete_song(song.id, self.plugin)
        self.on_search_text_button_clicked()
        self.preview_controller.update_version_button()

    def on_manage_versions_click(self):
        """
        Show the versions of the selected song
        """
        songs = self._get_selected_songs()
        if len(songs) == 1:
            self.manage_versions(songs[0].id)

    def manage_versions(self, song_id):
        """
        Show the versions of a song, to choose the default one and to change them

        :param song_id: The id of one of the versions
        """
        song = self.plugin.manager.get_object(Song, song_id)
        if song:
            if self.versions_form is not None:
                self.versions_form.close()
            # Songs can be dragged into it from the library, so that one has to stay usable
            self.versions_form = SongVersionsForm(self, song)
            self.versions_form.finished.connect(self.on_versions_form_finished)
            self.versions_form.show()

    def on_versions_form_finished(self, _):
        """
        The window with the versions was closed
        """
        self.versions_form.deleteLater()
        self.versions_form = None

    def on_history_click(self):
        """
        Show the earlier texts of the selected song
        """
        songs = self._get_selected_songs()
        if len(songs) == 1 and self._can_change_versions(songs):
            form = SongHistoryForm(self, self.plugin.manager, self.plugin.history, songs[0])
            try:
                form.exec()
            finally:
                form.deleteLater()

    def on_join_versions_click(self):
        """
        Make versions of one song out of the selected songs
        """
        songs = self._get_selected_songs()
        if len(songs) > 1 and self._can_change_versions(songs):
            members = [version for song in songs for version in get_versions(self.plugin.manager, song)]
            self.join_songs(members)

    def on_items_dropped(self, target):
        """
        Songs were dropped on another one: they are versions of the same song

        :param target: The row of the other one
        """
        song = self.plugin.manager.get_object(Song, target.data(QtCore.Qt.ItemDataRole.UserRole))
        if song:
            self.join_with(song)

    def join_with(self, song):
        """
        Make the selected songs versions of another one

        :param song: The other one
        :return: Was it done?
        """
        members = {}
        for one in (song, *self._get_selected_songs()):
            members.update((version.id, version) for version in get_versions(self.plugin.manager, one))
        return self.join_songs(list(members.values()))

    def join_songs(self, songs):
        """
        Ask which one is the default version, and make versions of one song

        :param songs: The songs, with all the versions which they already have
        :return: Was it done?
        """
        if len(songs) < 2 or not self._can_change_versions(songs):
            return False
        form = JoinVersionsForm(self, songs)
        try:
            if form.exec() != QtWidgets.QDialog.DialogCode.Accepted:
                return False
            default, source_id = form.get_choice()
        finally:
            form.deleteLater()
        changed = merge_songs(self.plugin.manager, default, [song for song in songs if song is not default], [],
                              source_id)
        if changed is None:
            critical_error_message_box(message=translate('SongsPlugin.DuplicatesForm', 'The songs could not be saved.'))
            return False
        self._on_versions_changed(changed)
        return True

    def separate_version(self, song):
        """
        Make a song of its own out of a version

        :param song: The version
        """
        if self._can_change_versions([song]):
            versions = get_versions(self.plugin.manager, song)
            if not separate_song(self.plugin.manager, song, self.settings):
                critical_error_message_box(message=translate(
                    'SongsPlugin.DuplicatesForm', 'The songs could not be saved.'))
            # The title of the default version can be another one now, too
            self._on_versions_changed([song, *(version for version in versions if version is not song)])

    def get_version_choices(self, song_id):
        """
        Get the versions of a song, to choose another one in the service

        :param song_id: The id of the song
        :return: A list of tuples with the id and the name. It is empty if there is only one version.
        """
        song = self.plugin.manager.get_object(Song, song_id) if song_id else None
        versions = get_versions(self.plugin.manager, song) if song else []
        labels = get_version_labels(versions)
        return [(version.id, labels[version.id]) for version in versions] if len(versions) > 1 else []

    def add_version_actions(self, menu, song_id):
        """
        Add what can be done with a version to the menu where another one can be chosen

        :param menu: The menu, which already has the versions
        :param song_id: The id of the version
        """
        choices = self.get_version_choices(song_id)
        if not choices:
            return
        menu.addSeparator()
        default_action = menu.addAction(translate('SongsPlugin.MediaItem', 'Make this the default version'))
        default_action.setIcon(UiIcons().favourite)
        # The first one already is
        default_action.setEnabled(choices[0][0] != song_id)
        default_action.triggered.connect(lambda checked=False: self.make_default_version(song_id))
        manage_action = menu.addAction(translate('SongsPlugin.MediaItem', '&Manage the versions...'))
        manage_action.triggered.connect(lambda checked=False: self.manage_versions(song_id))

    def edit_version(self, song_id):
        """
        Open a version in the song editor

        :param song_id: The id of the version
        """
        self._open_song(song_id, update_service=self.update_service_on_edit)

    def on_favourite_click(self):
        """Toggle a song as a favourite"""
        log.debug('on_favourite_click')
        if check_item_selected(self.list_view, UiStrings().SelectEdit):
            for selected_item in self.list_view.selectedItems():
                item_id = selected_item.data(QtCore.Qt.ItemDataRole.UserRole)
                versions = get_versions(self.plugin.manager, self.plugin.manager.get_object(Song, item_id))
                # The row stands for all the versions
                is_favourite = not any(song.is_favourite for song in versions)
                for song in versions:
                    song.is_favourite = is_favourite
                    self.plugin.manager.save_object(song)
                    Registry().execute('song_changed', song.id)
        self.on_song_list_load()

    def generate_slide_data(self, service_item, *, item=None, context=ServiceItemContext.Service, **kwargs):
        """
        Generate the slide data. Needs to be implemented by the plugin.

        :param service_item: The service item to be built on
        :param item: The Song item to be used
        :param context: Why is it being generated
        :param kwargs: Consume other unused args specified by the base implementation, but not use by this one.
        """
        log.debug('generate_slide_data: {service}, {item}, {remote}'.format(service=service_item, item=item,
                                                                            remote=self.remote_song))
        uppercase = bool(self.settings.value('songs/uppercase songs'))

        # Load preview settings
        preview_enabled = bool(self.settings.value('songs/preview_enabled'))
        preview_intro = bool(self.settings.value('songs/preview_intro'))
        preview_verse = bool(self.settings.value('songs/preview_verse'))
        preview_chorus = bool(self.settings.value('songs/preview_chorus'))
        preview_bridge = bool(self.settings.value('songs/preview_bridge'))
        preview_pre_chorus = bool(self.settings.value('songs/preview_pre_chorus'))
        preview_ending = bool(self.settings.value('songs/preview_ending'))
        preview_other = bool(self.settings.value('songs/preview_other'))

        item_id = self._get_id_of_item_to_generate(item, self.remote_song)
        service_item.add_capability(ItemCapabilities.CanEdit)
        service_item.add_capability(ItemCapabilities.CanPreview)
        service_item.add_capability(ItemCapabilities.CanLoop)
        service_item.add_capability(ItemCapabilities.OnLoadUpdate)
        service_item.add_capability(ItemCapabilities.AddIfNewItem)
        service_item.add_capability(ItemCapabilities.CanSoftBreak)
        service_item.add_capability(ItemCapabilities.HasMetaData)
        # Without an id there would be a new and empty song
        song = self.plugin.manager.get_object(Song, item_id) if item_id else None
        if song is None:
            # It has been deleted in the meantime
            self.log_error('The song {number} is not there any more'.format(number=item_id))
            return False
        service_item.theme = song.theme_name
        service_item.edit_id = item_id
        verse_list = [[attributes, remove_notes(text)] for attributes, text in SongXML().get_verses(song.lyrics or '')]
        if not verse_list:
            self.log_error('The song {number} has no words'.format(number=item_id))
            return False
        authors = self._get_music_authors(song)
        songbooks_str = get_book_texts(song, get_repeated_numbers(self.plugin.manager.session))
        mako_vars = self._get_mako_vars(song, authors, songbooks_str)
        service_item.title = song.title
        author_list = self.generate_first_slide_and_footer(service_item, song, authors, songbooks_str, mako_vars)
        # no verse list or only 1 space (in error)
        verse_tags_translated = False
        if VerseType.from_translated_string(str(verse_list[0][0]['type'])) is not None:
            verse_tags_translated = True
        order_list = (song.verse_order or '').lower().split()
        if not any(verse[0]['type'][0].lower() == order[0] and order[1:] in ('', verse[0]['label'].lower())
                   for order in order_list for verse in verse_list):
            # There is no order, or it only has verses which do not exist: then all the verses are better than none
            order_list = []
        if not order_list:
            for verse in verse_list:
                # We cannot use from_loose_input() here, because database is supposed to contain English lowercase
                # single char tags.
                verse_tag = verse[0]['type']
                verse_index = None
                if len(verse_tag) > 1:
                    verse_index = VerseType.from_translated_string(verse_tag)
                    if verse_index is None:
                        verse_index = VerseType.from_string(verse_tag, None)
                if verse_index is None:
                    verse_index = VerseType.from_tag(verse_tag)
                verse_tag = VerseType.translated_tags[verse_index].upper()
                verse_def = '{tag}{label}'.format(tag=verse_tag, label=verse[0]['label'])
                force_verse = verse[1].split('[--}{--]\n')
                for split_verse in force_verse:
                    if uppercase:
                        split_verse = "{uc}" + split_verse + "{/uc}"
                    service_item.add_from_text(split_verse, verse_def)
        else:
            # Loop through the verse list and expand the song accordingly.
            for order_pos, order in enumerate(order_list):
                if not order:
                    break
                for verse in verse_list:
                    if verse[0]['type'][0].lower() == \
                            order[0] and (verse[0]['label'].lower() == order[1:] or not order[1:]):
                        if verse_tags_translated:
                            verse_index = VerseType.from_translated_tag(verse[0]['type'])
                        else:
                            verse_index = VerseType.from_tag(verse[0]['type'])
                        verse_tag = VerseType.translated_tags[verse_index]
                        verse_def = '{tag}{label}'.format(tag=verse_tag, label=verse[0]['label'])
                        force_verse = verse[1].split('[--}{--]\n')

                        for i, split_verse in enumerate(force_verse):
                            # Feature #118 - Append preview of next verse's first line if applicable
                            preview_line = ""

                            if preview_enabled:
                                verse_type_lower = verse[0]['type'].lower()

                                # Determine if preview is allowed for this strophe type
                                preview_allowed = any([
                                    (verse_type_lower.startswith("i") and preview_intro),
                                    (verse_type_lower.startswith("v") and preview_verse),
                                    (verse_type_lower.startswith("c") and preview_chorus),
                                    (verse_type_lower.startswith("b") and preview_bridge),
                                    (verse_type_lower.startswith("p") and preview_pre_chorus),
                                    (verse_type_lower.startswith("e") and preview_ending),
                                    (verse_type_lower.startswith("o") and preview_other)
                                ])

                                if preview_allowed:
                                    if i < len(force_verse) - 1:
                                        # Case 1: preview next split of the same verse
                                        next_lines = force_verse[i + 1].splitlines()
                                        if next_lines:
                                            preview_line = "{preview}" + next_lines[0] + "{/preview}"

                                    if (
                                        not preview_line
                                        and i == len(force_verse) - 1
                                        and order_pos + 1 < len(order_list)
                                    ):
                                        # Case 2: preview first line of the next verse
                                        next_order = order_list[order_pos + 1]
                                        for next_verse in verse_list:
                                            if (
                                                next_verse[0]['type'][0].lower() == next_order[0]
                                                and (
                                                    next_verse[0]['label'].lower() == next_order[1:]
                                                    or not next_order[1:]
                                                    )
                                            ):
                                                next_verse_type = next_verse[0]['type'].lower()
                                                next_allowed = any([
                                                    (next_verse_type.startswith("i") and preview_intro),
                                                    (next_verse_type.startswith("v") and preview_verse),
                                                    (next_verse_type.startswith("c") and preview_chorus),
                                                    (next_verse_type.startswith("b") and preview_bridge),
                                                    (next_verse_type.startswith("p") and preview_pre_chorus),
                                                    (next_verse_type.startswith("e") and preview_ending),
                                                    (next_verse_type.startswith("o") and preview_other)
                                                ])
                                                if next_allowed:
                                                    next_verse_lines = next_verse[1].splitlines()
                                                    if next_verse_lines:
                                                        preview_line = "{preview}" + next_verse_lines[0] + "{/preview}"
                                                break

                            # Append preview line if present
                            if preview_line:
                                split_verse = split_verse.rstrip() + "\n" + preview_line
                            # Feature #2098 - uppercase
                            if uppercase:
                                split_verse = "{uc}" + split_verse + "{/uc}"

                            service_item.add_from_text(split_verse, verse_def)

        service_item.available_verses = self._get_available_verses(service_item, verse_list)
        service_item.data_string = {
            'title': song.search_title,
            'alternate_title': song.alternate_title,
            'authors': ', '.join(author_list),
            'ccli_number': song.ccli_number,
            'copyright': song.copyright,
            'version_name': song.version_name or '',
            'version_label': get_version_label(song) if song.version_name else '',
            'version_group': song.version_group or '',
            'song_id': song.id
        }
        service_item.xml_version = self.open_lyrics.song_to_xml(song)
        # Add the audio file to the service item.
        if song.media_files:
            if State().check_preconditions('media'):
                service_item.add_capability(ItemCapabilities.HasBackgroundAudio)
                total_length = 0
                # We could have stored multiple files but only the first one will be played.
                for m in song.media_files:
                    file_path = Path(m.file_path)
                    if file_path.is_file():
                        total_length += self.media_controller.media_length(file_path)
                        service_item.background_audio = [(file_path, m.file_hash)]
                    break
                service_item.set_media_length(total_length)
                service_item.metadata.append('<em>{label}:</em> {media}'.
                                             format(label=translate('SongsPlugin.MediaItem', 'Media'),
                                                    media=service_item.background_audio))
        return True

    def _get_available_verses(self, service_item, verse_list):
        """
        Get the slides of every verse of a song, also of the ones which its verse order does not use

        :param service_item: The service item of the song
        :param verse_list: The verses, as they are in the song
        """
        available_verses = {}
        for attributes, text in verse_list:
            verse_index = None
            if len(attributes['type']) > 1:
                verse_index = VerseType.from_translated_string(attributes['type'])
                if verse_index is None:
                    verse_index = VerseType.from_string(attributes['type'], None)
            if verse_index is None:
                verse_index = VerseType.from_tag(attributes['type'])
            verse_def = '{tag}{label}'.format(tag=VerseType.translated_tags[verse_index],
                                              label=attributes['label']).upper()
            for slide_text in text.split('[--}{--]\n'):
                if self.settings.value('songs/uppercase songs'):
                    slide_text = '{uc}' + slide_text + '{/uc}'
                available_verses.setdefault(verse_def, []).append(
                    service_item.create_slide_from_text(slide_text, verse_def))
        return available_verses

    def save_verse_order(self, song_id, verses):
        """
        Save the order of the verses in a song

        :param song_id: The id of the song
        :param verses: The verses as they are shown, e.g. ['V1', 'C1']
        :return: True if the order has been saved
        """
        if self.edit_song_form.is_editing(song_id):
            self.edit_song_form.bring_to_front()
            self.main_window.show_status_message(translate(
                'SongsPlugin.MediaItem', 'This song is open in the song editor, change it there.'))
            return False
        song = self.plugin.manager.get_object(Song, song_id)
        if song is None or not verses:
            return False
        song.verse_order = ' '.join(VerseType.tags[VerseType.from_translated_tag(verse[0])] + verse[1:].lower()
                                    for verse in verses)
        if not self.plugin.manager.save_object(song):
            return False
        Registry().execute('song_changed', song.id)
        return True

    def build_item_from_id(self, song_id):
        """
        Build the service item of a song

        :param song_id: The id of the song
        :return: The service item, or None if the song does not exist
        """
        if self.plugin.manager.get_object(Song, song_id) is None:
            return None
        self.remote_song, self.remote_triggered = song_id, True
        try:
            return self.build_service_item(remote=True)
        finally:
            self.remote_song, self.remote_triggered = -1, None

    def generate_footer(self, item, song, authors, songbooks, mako_vars):
        """
        Generates the song footer based on a song and adds details to a service item.

        :param item: The service item to be amended
        :param song: The song to be used to generate the footer
        :param authors: The authors of the song
        :return: List of all authors (only required for initial song generation)
        """
        item.audit = [
            song.title, authors.all, song.copyright, str(song.ccli_number)
        ]
        item.raw_footer = []
        item.raw_footer.append(song.title)
        if authors.none:
            item.raw_footer.append("{text}: {authors}".format(text=translate('OpenLP.Ui', 'Written by'),
                                                              authors=create_separated_list(authors.none)))
        if authors.words_music:
            item.raw_footer.append("{text}: {authors}".format(
                text=AuthorType.get_translated_type(AuthorType.WordsAndMusic),
                authors=create_separated_list(authors.words_music))
            )
        if authors.words:
            item.raw_footer.append("{text}: {authors}".format(text=AuthorType.get_translated_type(AuthorType.Words),
                                                              authors=create_separated_list(authors.words)))
        if authors.music:
            item.raw_footer.append("{text}: {authors}".format(text=AuthorType.get_translated_type(AuthorType.Music),
                                                              authors=create_separated_list(authors.music)))
        if authors.translation:
            item.raw_footer.append("{text}: {authors}".format(
                text=AuthorType.get_translated_type(AuthorType.Translation),
                authors=create_separated_list(authors.translation))
            )
        if song.copyright:
            item.raw_footer.append("{symbol} {song}".format(symbol=SongStrings().CopyrightSymbol,
                                                            song=song.copyright))
        if song.songbook_entries:
            item.raw_footer.append(", ".join(songbooks))
        if self.settings.value('core/ccli number'):
            item.raw_footer.append(translate('SongsPlugin.MediaItem', 'CCLI License: ') +
                                   self.settings.value('core/ccli number'))
        item.footer_html = self._generate_mako_footer(mako_vars)
        return authors.all

    def _get_music_authors(self, song):
        authors_tuple = namedtuple('AuthorsTuple', ['words', 'music', 'words_music', 'translation', 'none', 'all'])
        authors_words = []
        authors_music = []
        authors_words_music = []
        authors_translation = []
        authors_none = []
        for author_song in song.authors_songs:
            if not author_song.author.display_name.strip():
                # Old libraries have authors whose name is only a space
                continue
            if author_song.author_type == AuthorType.Words:
                authors_words.append(author_song.author.display_name)
            elif author_song.author_type == AuthorType.Music:
                authors_music.append(author_song.author.display_name)
            elif author_song.author_type == AuthorType.WordsAndMusic:
                authors_words_music.append(author_song.author.display_name)
            elif author_song.author_type == AuthorType.Translation:
                authors_translation.append(author_song.author.display_name)
            else:
                authors_none.append(author_song.author.display_name)
        authors_all = authors_words_music + authors_words + authors_music + authors_translation + authors_none
        return authors_tuple(authors_words, authors_music, authors_words_music, authors_translation, authors_none,
                             authors_all)

    def _get_mako_vars(self, song, authors, songbooks):
        # Keep this in sync with the list in songstab.py
        return {
            'title': song.title,
            'alternate_title': song.alternate_title,
            'authors_none_label': translate('OpenLP.Ui', 'Written by'),
            'authors_none': authors.none,
            'authors_words_label': AuthorType.get_translated_type(AuthorType.Words),
            'authors_words': authors.words,
            'authors_music_label': AuthorType.get_translated_type(AuthorType.Music),
            'authors_music': authors.music,
            'authors_words_music_label': AuthorType.get_translated_type(AuthorType.WordsAndMusic),
            'authors_words_music': authors.words_music,
            'authors_translation_label': AuthorType.get_translated_type(AuthorType.Translation),
            'authors_translation': authors.translation,
            'authors_words_all': authors.words + authors.words_music,
            'authors_music_all': authors.music + authors.words_music,
            'copyright': song.copyright,
            'songbook_entries': songbooks,
            'ccli_license': self.settings.value('core/ccli number'),
            'ccli_license_label': translate('SongsPlugin.MediaItem', 'CCLI License'),
            'ccli_number': song.ccli_number,
            'topics': [topic.name for topic in song.topics],
            'first_slide': False
        }

    def _generate_mako_footer(self, vars, show_error=True):
        footer_template = self.settings.value('songs/footer template')
        try:
            return mako.template.Template(footer_template).render_unicode(**vars).replace('\n', '')
        except (mako.exceptions.SyntaxException, mako.exceptions.CompileException):
            log.error('Failed to render Song footer html:\n' + mako.exceptions.text_error_template().render())
            if show_error:
                critical_error_message_box(message=translate('SongsPlugin.MediaItem',
                                                             'Failed to render Song footer html.\nSee log for details'))
        return None

    def service_load(self, item):
        """
        Triggered by a song being loaded by the service manager.
        """
        log.debug('service_load')
        if self.plugin.status != PluginStatus.Active or not item.data_string:
            return
        search_results = self.plugin.manager.get_all_objects(
            Song, Song.search_title == item.data_string['title'], Song.search_title.asc())
        edit_id = 0
        add_song = True
        matches = [song for song in search_results if self._authors_match(song, item.data_string['authors'])]
        song = find_version(self.plugin.manager, matches, item.data_string)
        if song:
            add_song = False
            edit_id = song.id
        if add_song and self.add_song_from_service:
            song = self.open_lyrics.xml_to_song(item.xml_version)
            # If there's any backing tracks, copy them over.
            if item.background_audio:
                self._update_background_audio(song, item)
            edit_id = song.id
            song.init_on_load()
            self.on_search_text_button_clicked()
        elif add_song and not self.add_song_from_service:
            # Make sure we temporary import formatting tags.
            song = self.open_lyrics.xml_to_song(item.xml_version, True)
            # If there's any backing tracks, copy them over.
            if item.background_audio:
                self._update_background_audio(song, item)
            edit_id = song.id
        # Update service with correct song id and return it to caller.
        authors = self._get_music_authors(song)
        songbooks_str = get_book_texts(song, get_repeated_numbers(self.plugin.manager.session))
        mako_vars = self._get_mako_vars(song, authors, songbooks_str)
        self.generate_footer(item, song, authors, songbooks_str, mako_vars)
        if len(item.slides):
            first_slide = item.slides[0]
            if 'metadata' in first_slide and 'songs_first_slide_type' in first_slide['metadata']:
                try:
                    slide_mode = SongFirstSlideMode(first_slide['metadata']['songs_first_slide_type'])
                    if slide_mode == SongFirstSlideMode.Footer:
                        # For now only the footer needs to be regenerated on import, as it's dependent on what
                        # user defined on each OpenLP instance settings.
                        self.generate_first_slide_and_footer(item, song, authors, songbooks_str, mako_vars, True)
                except ValueError:
                    # Maybe it's a new slide mode generated in a greater OpenLP version, better leave it as-is.
                    pass
        item.edit_id = edit_id
        item.available_verses = self._get_available_verses(item, SongXML().get_verses(song.lyrics))
        return item

    def generate_first_slide_and_footer(self, service_item, song, authors, songbooks_str, mako_vars, replace=False):
        song_first_slide = self.settings.value('songs/first slide mode')
        service_item.title = song.title
        author_list = self.generate_footer(service_item, song, authors, songbooks_str, mako_vars)
        slide_metadata = {'songs_first_slide_type': song_first_slide}
        if song_first_slide == SongFirstSlideMode.Songbook and song.songbook_entries:
            first_slide = '\n'
            repeated = get_repeated_numbers(self.plugin.manager.session)
            for songbook_entry in song.songbook_entries:
                if songbook_entry.entry and repeated.get(songbook_entry.songbook.name) != songbook_entry.entry:
                    first_slide += '{book} #{num}'.format(book=songbook_entry.songbook.name,
                                                          num=songbook_entry.entry)
                else:
                    first_slide += songbook_entry.songbook.name
                if songbook_entry.songbook.publisher:
                    first_slide += ' ({pub})'.format(pub=songbook_entry.songbook.publisher)
                first_slide += '\n\n'
            if replace:
                service_item.replace_slide_from_text(0, first_slide, 'O1', metadata=slide_metadata)
            else:
                service_item.add_from_text(first_slide, 'O1', metadata=slide_metadata)
        elif song_first_slide == SongFirstSlideMode.Footer:
            mako_vars['first_slide'] = True
            first_slide = self._generate_mako_footer(mako_vars, False)  # Avoiding show message error box twice
            first_slide = first_slide if first_slide is not None else '\n'.join(service_item.raw_footer)
            if replace:
                service_item.replace_slide_from_text(0, first_slide, 'O2', footer_html='', metadata=slide_metadata)
            else:
                service_item.add_from_text(first_slide, 'O2', footer_html='', metadata=slide_metadata)
            mako_vars['first_slide'] = False
        return author_list

    @staticmethod
    def _authors_match(song, authors):
        """
        Checks whether authors from a song in the database match the authors of the song to be imported.

        :param song: A list of authors from the song in the database
        :param authors: A string with authors from the song to be imported
        :return: True when Authors do match, else False.
        """
        author_list = authors.split(', ') if authors else []
        for author in song.authors:
            if author.display_name in author_list:
                author_list.remove(author.display_name)
            else:
                return False
        # List must be empty at the end
        return not author_list

    @QtCore.Slot(str, bool, result=list)
    def search(self, string: str, show_error: bool = True) -> list[list[Any]]:
        """
        Search for some songs
        :param string: The string to show
        :param show_error: Is this an error?
        :return: the results of the search
        """
        search_results = self.search_entire(string)
        return [[song.id, song.title if versions else song.full_title, song.alternate_title]
                for song, versions in self._collapse_versions(search_results)]
