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
The :mod:`~openlp.plugins.songs.songsplugin` module contains the Plugin class
for the Songs plugin.
"""

import logging
import sqlite3
from pathlib import Path
from tempfile import gettempdir

from PySide6 import QtCore, QtWidgets

from openlp.core.state import State
from openlp.core.common.actions import ActionList
from openlp.core.common.applocation import AppLocation
from openlp.core.common.i18n import UiStrings, translate
from openlp.core.common.registry import Registry
from openlp.core.lib import build_icon
from openlp.core.db.manager import DBManager
from openlp.core.lib.plugin import Plugin, StringContent
from openlp.core.lib.ui import create_action
from openlp.core.ui.icons import UiIcons
from openlp.core.ui.webbrowserform import INNARI_URL, open_web_browser
from openlp.plugins.songs import reporting
from openlp.plugins.songs.forms.duplicatesform import show_duplicates
from openlp.plugins.songs.forms.innariform import InnariForm
from openlp.plugins.songs.forms.innarisyncform import InnariSyncForm, get_status
from openlp.plugins.songs.forms.songselectform import SongSelectForm
from openlp.plugins.songs.lib import clean_song, innari, upgrade
from openlp.plugins.songs.lib.db import Song, init_schema
from openlp.plugins.songs.lib.importer import SongFormat
from openlp.plugins.songs.lib.importers.openlp import OpenLPSongImport
from openlp.plugins.songs.lib.mediaitem import SongMediaItem
from openlp.plugins.songs.lib.songhistory import SongHistory
from openlp.plugins.songs.lib.songstab import SongsTab


log = logging.getLogger(__name__)
song_footer = {
    'songs/footer template': """\
${title}<br/>

%if authors_none:
  <%
    authors = ", ".join(authors_none)
  %>
  ${authors_none_label}:&nbsp;${authors}<br/>
%endif

%if authors_words_music:
  <%
    authors = ", ".join(authors_words_music)
  %>
  ${authors_words_music_label}:&nbsp;${authors}<br/>
%endif

%if authors_words:
  <%
    authors = ", ".join(authors_words)
  %>
  ${authors_words_label}:&nbsp;${authors}<br/>
%endif

%if authors_music:
  <%
    authors = ", ".join(authors_music)
  %>
  ${authors_music_label}:&nbsp;${authors}<br/>
%endif

%if authors_translation:
  <%
    authors = ", ".join(authors_translation)
  %>
  ${authors_translation_label}:&nbsp;${authors}<br/>
%endif

%if copyright:
  &copy;&nbsp;${copyright}<br/>
%endif

%if songbook_entries:
  <%
    entries = ", ".join(songbook_entries)
  %>
  ${entries}<br/>
%endif

%if ccli_license:
  ${ccli_license_label}&nbsp;${ccli_license}<br/>
%endif
""",
}


class SongsPlugin(Plugin):
    """
    This plugin enables the user to create, edit and display songs. Songs are divided into verses, and the verse order
    can be specified. Authors, topics and song books can be assigned to songs as well.
    """
    log.info('Song Plugin loaded')

    def __init__(self):
        """
        Create and set up the Songs plugin.
        """
        super(SongsPlugin, self).__init__('songs', SongMediaItem, SongsTab)
        self.manager = DBManager('songs', init_schema, upgrade_mod=upgrade)
        Registry().register('songs_manager', self.manager)
        self.history = SongHistory(self.manager, AppLocation.get_section_data_path('songs'))
        self.weight = -10
        self.icon_path = UiIcons().music
        self.icon = build_icon(self.icon_path)
        self.songselect_form = None
        self.innari_sync = self.innari_sync_form = self.innari_button = None
        self.innari_form = self.innari_import_button = None
        self.settings.extend_default_settings(song_footer)
        State().add_service(self.name, self.weight, is_plugin=True)
        State().update_pre_conditions(self.name, self.check_pre_conditions())
        if not self.settings.value('songs/last import type'):
            self.settings.setValue('songs/last import type', SongFormat.OpenLyrics)

    def check_pre_conditions(self):
        """
        Check the plugin can run.
        """
        return self.manager.session is not None

    def initialise(self):
        """
        Initialise the plugin
        """
        log.info('Songs Initialising')
        super(SongsPlugin, self).initialise()
        self.songselect_form = SongSelectForm(Registry().get('main_window'), self, self.manager)
        self.songselect_form.initialise()
        self.show_import_items(True)
        self.song_export_item.setVisible(True)
        self.song_tools_menu.menuAction().setVisible(True)
        action_list = ActionList.get_instance()
        action_list.add_action(self.song_import_item, UiStrings().Import)
        action_list.add_action(self.song_export_item, UiStrings().Export)
        action_list.add_action(self.tools_reindex_item, UiStrings().Tools)
        action_list.add_action(self.tools_find_duplicates, UiStrings().Tools)
        action_list.add_action(self.tools_report_song_list, UiStrings().Tools)

    def app_startup(self):
        """
        Offer what was being written when OpenLP was interrupted, once the main window is ready
        """
        super().app_startup()
        QtCore.QTimer.singleShot(0, self.media_item.recover_draft)
        if innari.is_offered() and self.settings.value('songs/innari sync at start'):
            QtCore.QTimer.singleShot(0, lambda: self.get_innari_sync().start())

    def get_innari_sync(self):
        """
        Get what shares the live songs on Innari.it, together with its button in the status bar
        """
        if self.innari_sync is None:
            # The web engine takes some time, and not everybody needs this
            from openlp.plugins.songs.lib.innarisync import InnariSync
            self.innari_sync = InnariSync(self.manager)
            self.innari_button = QtWidgets.QToolButton(self.main_window.status_bar)
            self.innari_button.setObjectName('innari_sync_button')
            self.innari_button.setAutoRaise(True)
            self.innari_button.setToolButtonStyle(QtCore.Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
            self.innari_button.clicked.connect(self.on_innari_sync_item_triggered)
            self.main_window.status_bar.addPermanentWidget(self.innari_button)
            self.innari_sync.changed.connect(self.update_innari_button)
            self.update_innari_button()
        return self.innari_sync

    def update_innari_button(self):
        """
        Show in the main window if the songs are shared
        """
        code = self.innari_sync.state['code']
        self.innari_button.setVisible(self.innari_sync.is_on)
        self.innari_button.setIcon(UiIcons().network_stream if code == 'master' else UiIcons().exception
                                   if code in ('login', 'offline', 'refused', 'replaced') else UiIcons().clock)
        self.innari_button.setText('Innari.it')
        self.innari_button.setToolTip(get_status(self.innari_sync))

    def on_innari_sync_item_triggered(self):
        """
        Show the form which shares the live songs on Innari.it. The live controls can be used beside it.
        """
        if self.innari_sync_form is None:
            self.innari_sync_form = InnariSyncForm(self.get_innari_sync(), self.main_window)
        self.innari_sync_form.show()
        self.innari_sync_form.raise_()
        self.innari_sync_form.activateWindow()

    def add_import_menu_item(self, import_menu):
        """
        Give the Songs plugin the opportunity to add items to the **Import** menu.

        :param import_menu: The actual **Import** menu item, so that your actions can use it as their parent.
        """
        # Main song import menu item - will eventually be the only one
        self.song_import_item = create_action(
            import_menu, 'songImportItem',
            text=translate('SongsPlugin', '&Song'),
            tooltip=translate('SongsPlugin', 'Import songs using the import wizard.'),
            triggers=self.on_song_import_item_clicked)
        import_menu.addAction(self.song_import_item)
        self.import_songselect_item = create_action(
            import_menu, 'import_songselect_item', text=translate('SongsPlugin', 'CCLI SongSelect'),
            statustip=translate('SongsPlugin', 'Import songs from CCLI\'s SongSelect service.'),
            triggers=self.on_import_songselect_item_triggered
        )
        import_menu.addAction(self.import_songselect_item)
        self.import_song_text_item = create_action(
            import_menu, 'importSongTextItem', text=translate('SongsPlugin', 'Song from &Text or Image...'),
            icon=UiIcons().music,
            statustip=translate('SongsPlugin', 'Create a song from a text or from a picture of a text.'),
            triggers=self.on_import_song_text_item_triggered
        )
        import_menu.addAction(self.import_song_text_item)
        self.import_innari_item = create_action(
            import_menu, 'importInnariItem', text=translate('SongsPlugin', 'Song from &Innari.it...'),
            icon=UiIcons().music,
            statustip=translate('SongsPlugin', 'Open Innari.it and create songs from its texts.'),
            triggers=self.on_import_innari_item_triggered
        )
        import_menu.addAction(self.import_innari_item)
        self.import_innari_collection_item = create_action(
            import_menu, 'importInnariCollectionItem',
            text=translate('SongsPlugin', '&Collection from Innari.it...'), icon=UiIcons().download,
            statustip=translate('SongsPlugin', 'Import all the songs of a collection of Innari.it, with the chords.'),
            triggers=self.on_import_innari_collection_item_triggered
        )
        import_menu.addAction(self.import_innari_collection_item)
        # They need the library of the songs, which is only there when the plugin is on
        self.show_import_items(False)

    def show_import_items(self, is_visible):
        """
        Show or hide what imports songs, as it can not work while the plugin is off

        :param is_visible: Whether the plugin is on
        """
        for item in (self.song_import_item, self.import_songselect_item, self.import_song_text_item):
            item.setVisible(is_visible)
        for item in (self.import_innari_item, self.import_innari_collection_item):
            item.setVisible(is_visible and innari.is_offered())

    def add_export_menu_item(self, export_menu):
        """
        Give the Songs plugin the opportunity to add items to the **Export** menu.

        :param export_menu: The actual **Export** menu item, so that your actions can use it as their parent.
        """
        # Main song import menu item - will eventually be the only one
        self.song_export_item = create_action(
            export_menu, 'songExportItem',
            text=translate('SongsPlugin', '&Song'),
            tooltip=translate('SongsPlugin', 'Exports songs using the export wizard.'),
            triggers=self.on_song_export_item_clicked)
        export_menu.addAction(self.song_export_item)

    def add_tools_menu_item(self, tools_menu):
        """
        Give the Songs plugin the opportunity to add items to the **Tools** menu.

        :param tools_menu: The actual **Tools** menu item, so that your actions can use it as their parent.
        """
        log.info('add tools menu')
        self.tools_menu = tools_menu
        self.song_tools_menu = QtWidgets.QMenu(tools_menu)
        self.song_tools_menu.setObjectName('song_tools_menu')
        self.song_tools_menu.setTitle(translate('SongsPlugin', 'Songs'))
        self.tools_reindex_item = create_action(
            tools_menu, 'toolsReindexItem',
            text=translate('SongsPlugin', '&Re-index Songs'),
            icon=UiIcons().music,
            statustip=translate('SongsPlugin', 'Re-index the songs database to improve searching and ordering.'),
            triggers=self.on_tools_reindex_item_triggered)
        self.tools_find_duplicates = create_action(
            tools_menu, 'toolsFindDuplicates',
            text=translate('SongsPlugin', 'Manage &Duplicates...'),
            statustip=translate('SongsPlugin', 'Compare similar songs, and merge them as versions or keep only one.'),
            triggers=self.on_tools_find_duplicates_triggered, can_shortcuts=True)
        self.tools_report_song_list = create_action(
            tools_menu, 'toolsSongListReport',
            text=translate('SongsPlugin', 'Song List Report'),
            statustip=translate('SongsPlugin', 'Produce a CSV file of all the songs in the database.'),
            triggers=self.on_tools_report_song_list_triggered)

        self.tools_menu.addAction(self.song_tools_menu.menuAction())
        self.song_tools_menu.addAction(self.tools_reindex_item)
        self.song_tools_menu.addAction(self.tools_find_duplicates)
        self.song_tools_menu.addAction(self.tools_report_song_list)
        self.innari_sync_item = create_action(
            tools_menu, 'toolsInnariSyncItem', text=translate('SongsPlugin', 'Share the Live Songs on &Innari.it...'),
            icon=UiIcons().network_stream,
            statustip=translate('SongsPlugin', 'Whoever follows your group on Innari.it sees the song which is live.'),
            triggers=self.on_innari_sync_item_triggered)
        self.song_tools_menu.addAction(self.innari_sync_item)
        self.innari_sync_item.setVisible(innari.is_offered())

        self.song_tools_menu.menuAction().setVisible(False)

    @staticmethod
    def on_tools_report_song_list_triggered():
        reporting.report_song_list()

    def on_tools_reindex_item_triggered(self):
        """
        Rebuild each song.
        """
        max_songs = self.manager.get_object_count(Song)
        if max_songs == 0:
            return
        progress_dialog = QtWidgets.QProgressDialog(
            translate('SongsPlugin', 'Reindexing songs...'), UiStrings().Cancel, 0, max_songs, self.main_window)
        progress_dialog.setWindowTitle(translate('SongsPlugin', 'Reindexing songs'))
        progress_dialog.setWindowModality(QtCore.Qt.WindowModality.WindowModal)
        songs = self.manager.get_all_objects(Song)
        for number, song in enumerate(songs):
            clean_song(self.manager, song)
            progress_dialog.setValue(number + 1)
        self.manager.save_objects(songs)
        self.media_item.on_search_text_button_clicked()

    def on_tools_find_duplicates_triggered(self):
        """
        Search for duplicates in the song database.
        """
        show_duplicates(self.media_item)

    def on_import_song_text_item_triggered(self):
        """
        Create a song from a text or an image
        """
        if self.media_item:
            self.media_item.import_text()

    @staticmethod
    def on_import_innari_item_triggered():
        """
        Open innari.it in the web browser of OpenLP
        """
        open_web_browser(INNARI_URL)

    def on_import_innari_collection_item_triggered(self):
        """
        Import a collection of innari.it
        """
        if self.media_item:
            if self.innari_form is None:
                self.innari_form = InnariForm(self.main_window, self.manager,
                                              self.media_item.edit_song_form.are_tags_valid)
                # An import goes on when its window is closed, and this button is the way back
                self.innari_import_button = QtWidgets.QToolButton(self.main_window.status_bar)
                self.innari_import_button.setObjectName('innari_import_button')
                self.innari_import_button.setAutoRaise(True)
                self.innari_import_button.setIcon(UiIcons().download)
                self.innari_import_button.setToolButtonStyle(QtCore.Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
                self.innari_import_button.setToolTip(translate('SongsPlugin', 'Import from Innari.it'))
                self.innari_import_button.clicked.connect(self.innari_form.show_form)
                self.main_window.status_bar.addPermanentWidget(self.innari_import_button)
                self.innari_form.changed.connect(self.update_innari_import_button)
                self.update_innari_import_button()
            self.innari_form.show_form()

    def update_innari_import_button(self):
        """
        Show how far the import is
        """
        progress_bar = self.innari_form.progress_bar
        self.innari_import_button.setVisible(self.innari_form.is_importing)
        self.innari_import_button.setText(f'Innari.it {progress_bar.value()}/{progress_bar.maximum()}'
                                          if progress_bar.maximum() else 'Innari.it...')

    def on_import_songselect_item_triggered(self):
        """
        Run the SongSelect importer.
        """
        self.songselect_form.exec()
        self.media_item.on_search_text_button_clicked()

    def on_song_import_item_clicked(self):
        """
        Run the song import wizard.
        """
        if self.media_item:
            self.media_item.on_import_click()

    def on_song_export_item_clicked(self):
        """
        Run the song export wizard.
        """
        if self.media_item:
            self.media_item.on_export_click()

    def get_features(self):
        """
        The recognition of what is heard can be hidden
        """
        return [('listening', translate('SongsPlugin', 'Song Listening'))]

    @staticmethod
    def about():
        """
        Provides information for the plugin manager to display.

        :return: A translatable string with some basic information about the Songs plugin
        """
        return translate('SongsPlugin', '<strong>Songs Plugin</strong>'
                                        '<br />The songs plugin provides the ability to display and manage songs.')

    def uses_theme(self, theme):
        """
        Called to find out if the song plugin is currently using a theme.

        :param theme: The theme to check for usage
        :return: count of the number of times the theme is used.
        """
        return len(self.manager.get_all_objects(Song, Song.theme_name == theme))

    def rename_theme(self, old_theme, new_theme):
        """
        Renames a theme the song plugin is using making the plugin use the new name.

        :param old_theme: The name of the theme the plugin should stop using.
        :param new_theme: The new name the plugin should now use.
        """
        songs_using_theme = self.manager.get_all_objects(Song, Song.theme_name == old_theme)
        for song in songs_using_theme:
            song.theme_name = new_theme
            self.manager.save_object(song)

    def import_songs(self, import_format, **kwargs):
        """
        Add the correct importer class

        :param import_format: The import_format to be used
        :param kwargs: The arguments
        :return: the correct importer
        """
        class_ = SongFormat.get(import_format, 'class')
        importer = class_(self.manager, **kwargs)
        importer.register(self.media_item.import_wizard)
        return importer

    def set_plugin_text_strings(self):
        """
        Called to define all translatable texts of the plugin
        """
        # Name PluginList
        self.text_strings[StringContent.Name] = {
            'singular': translate('SongsPlugin', 'Song', 'name singular'),
            'plural': translate('SongsPlugin', 'Songs', 'name plural')
        }
        # Name for MediaDockManager, SettingsManager
        self.text_strings[StringContent.VisibleName] = {
            'title': translate('SongsPlugin', 'Songs', 'container title')
        }
        # Middle Header Bar
        tooltips = {
            'load': '',
            'import': '',
            'new': translate('SongsPlugin', 'Add a new song.'),
            'edit': translate('SongsPlugin', 'Edit the selected song.'),
            'delete': translate('SongsPlugin', 'Delete the selected song.'),
            'preview': translate('SongsPlugin', 'Preview the selected song.'),
            'live': translate('SongsPlugin', 'Send the selected song live.'),
            'service': translate('SongsPlugin', 'Add the selected song to the service.')
        }
        self.set_plugin_ui_text_strings(tooltips)

    def first_time(self):
        """
        If the first time wizard has run, this function is run to import all the new songs into the database.
        """
        self.application.process_events()
        db_dir_path = Path(gettempdir(), 'openlp')
        if not db_dir_path.exists():
            return
        song_db_paths = []
        song_count = 0
        for db_file_path in db_dir_path.glob('songs_*.sqlite'):
            self.application.process_events()
            song_db_paths.append(db_file_path)
            song_count += SongsPlugin._count_songs(db_file_path)
        if not song_db_paths:
            return
        self.application.process_events()
        progress = QtWidgets.QProgressDialog(self.main_window)
        progress.setWindowModality(QtCore.Qt.WindowModality.WindowModal)
        progress.setWindowTitle(translate('SongsPlugin', 'Importing Songs'))
        progress.setLabelText(UiStrings().StartingImport)
        progress.setCancelButton(None)
        progress.setRange(0, song_count)
        progress.setMinimumDuration(0)
        progress.forceShow()
        self.application.process_events()
        for db_path in song_db_paths:
            importer = OpenLPSongImport(self.manager, file_path=db_path)
            importer.do_import(progress)
            self.application.process_events()
        progress.setValue(song_count)
        self.application.process_events()
        self.on_tools_reindex_item_triggered()
        self.application.process_events()
        self.media_item.on_search_text_button_clicked()

    def finalise(self):
        """
        Time to tidy up on exit
        """
        log.info('Songs Finalising')
        self.new_service_created()
        if self.innari_form:
            self.innari_form.finalise()
        if self.innari_sync:
            self.innari_sync.finalise()
        # Clean up files and connections
        self.manager.finalise()
        self.show_import_items(False)
        self.song_export_item.setVisible(False)
        action_list = ActionList.get_instance()
        action_list.remove_action(self.song_import_item, UiStrings().Import)
        action_list.remove_action(self.song_export_item, UiStrings().Export)
        action_list.remove_action(self.tools_reindex_item, UiStrings().Tools)
        action_list.remove_action(self.tools_find_duplicates, UiStrings().Tools)
        action_list.add_action(self.tools_report_song_list, UiStrings().Tools)
        self.song_tools_menu.menuAction().setVisible(False)
        super(SongsPlugin, self).finalise()

    def new_service_created(self):
        """
        Remove temporary songs from the database
        """
        songs = self.manager.get_all_objects(Song, Song.temporary == True)  # noqa: E712
        for song in songs:
            self.manager.delete_object(Song, song.id)

    @staticmethod
    def _count_songs(db_path):
        """
        Provide a count of the songs in the database

        :param Path db_path: The database to use
        :return: The number of songs in the db.
        :rtype: int
        """
        connection = sqlite3.connect(str(db_path))
        cursor = connection.cursor()
        cursor.execute('SELECT COUNT(id) AS song_count FROM songs')
        song_count = cursor.fetchone()[0]
        connection.close()
        try:
            song_count = int(song_count)
        except (TypeError, ValueError):
            song_count = 0
        return song_count
