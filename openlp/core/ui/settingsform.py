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
The :mod:`settingsform` provides a user interface for the OpenLP settings
"""
import logging

from PySide6 import QtCore, QtWidgets, QtGui

from openlp.core.state import State
from openlp.core.api.tab import ApiTab
from openlp.core.common.i18n import translate
from openlp.core.common.mixins import RegistryProperties
from openlp.core.common.registry import Registry
from openlp.core.lib import build_icon
from openlp.core.projectors.tab import ProjectorTab
from openlp.core.ui.advancedtab import AdvancedTab
from openlp.core.ui.generaltab import GeneralTab
from openlp.core.ui.servicetab import ServiceTab
from openlp.core.ui.screenstab import ScreensTab
from openlp.core.ui.themestab import ThemesTab
from openlp.core.ui.streamtab import StreamTab
from openlp.core.ui.translationtab import TranslationTab
from openlp.core.ui.media.mediatab import MediaTab
from openlp.core.ui.settingsdialog import Ui_SettingsDialog
from openlp.core.widgets.dialogs import fit_to_screen
from openlp.core.widgets.wheelguard import WheelGuard


log = logging.getLogger(__name__)
# The size of the window, when the screen is large enough
SIZE = QtCore.QSize(1200, 760)


class SettingsForm(QtWidgets.QDialog, Ui_SettingsDialog, RegistryProperties):
    """
    Provide the form to manipulate the settings for OpenLP
    """
    def __init__(self, parent=None):
        """
        Initialise the settings form
        """
        Registry().register('settings_form', self)
        Registry().register_function('bootstrap_post_set_up', self.bootstrap_post_set_up)
        super(SettingsForm, self).__init__(parent,
                                           QtCore.Qt.WindowType.WindowSystemMenuHint |
                                           QtCore.Qt.WindowType.WindowTitleHint |
                                           QtCore.Qt.WindowType.WindowCloseButtonHint)
        self.processes = []
        # Every tab scrolls, so that the buttons below are always visible
        self.tab_areas = {}
        self.wheel_guard = WheelGuard(self)
        self.setup_ui(self)
        self.setting_list_widget.currentRowChanged.connect(self.list_item_changed)
        self.apply_button.clicked.connect(self.on_apply_clicked)
        self.applied_timer = QtCore.QTimer(self, interval=2000, singleShot=True)
        self.applied_timer.timeout.connect(self.on_applied_shown)
        self.general_tab = None
        self.service_tab = None
        self.themes_tab = None
        self.stream_tab = None
        self.translation_tab = None
        self.player_tab = None
        self.projector_tab = None
        self.advanced_tab = None
        self.api_tab = None

    def exec(self, starting_tab_name=None):
        """
        Execute the form
        """
        # load all the widgets
        self.setting_list_widget.blockSignals(True)
        self.setting_list_widget.clear()
        while self.stacked_layout.count():
            # take at 0 and the rest shuffle up.
            self.stacked_layout.takeAt(0)
        self.insert_tab(self.general_tab)
        self.insert_tab(self.service_tab)
        self.insert_tab(self.advanced_tab)
        self.insert_tab(self.screens_tab)
        self.insert_tab(self.themes_tab)
        self.insert_tab(self.stream_tab)
        self.insert_tab(self.translation_tab)
        self.insert_tab(self.player_tab)
        self.insert_tab(self.projector_tab)
        self.insert_tab(self.api_tab)
        for plugin in State().list_plugins():
            if plugin.settings_tab:
                self.insert_tab(plugin.settings_tab, plugin.is_active())
        self.setting_list_widget.blockSignals(False)
        starting_tab_row = 0
        for index in range(self.setting_list_widget.count()):
            item = self.setting_list_widget.item(index)
            if item.text() == starting_tab_name:
                starting_tab_row = index
                break
        self.setting_list_widget.setCurrentRow(starting_tab_row)
        self.setting_list_widget.setFixedWidth(min(max(
            self.setting_list_widget.sizeHintForColumn(0) + 2 * self.setting_list_widget.frameWidth() + 24, 150), 260))
        fit_to_screen(self, SIZE)
        return QtWidgets.QDialog.exec(self)

    def insert_tab(self, tab_widget, is_visible=True):
        """
        Add a tab to the form at a specific location

        :param tab_widget: The widget to add
        :param is_visible: If this tab should be visible
        """
        log.debug('Inserting {text} tab'.format(text=tab_widget.tab_title))
        # add the tab to get it to display in the correct part of the screen
        area = self.tab_areas.get(tab_widget)
        if area is None:
            area = self.tab_areas[tab_widget] = QtWidgets.QScrollArea(self)
            area.setFrameShape(QtWidgets.QFrame.Shape.NoFrame)
            area.setWidgetResizable(True)
            area.setWidget(tab_widget)
        self.wheel_guard.protect(tab_widget)
        self.stacked_layout.addWidget(area)
        if is_visible:
            list_item = QtWidgets.QListWidgetItem(build_icon(tab_widget.icon_path), tab_widget.tab_title_visible)
            list_item.setData(QtCore.Qt.ItemDataRole.UserRole, tab_widget.tab_title)
            self.setting_list_widget.addItem(list_item)
            tab_widget.load()

    def get_visible_tabs(self):
        """
        Get the tabs which are in the list. The ones of plugins which are not active are only in the layout.
        """
        tabs = [self.stacked_layout.widget(index).widget() for index in range(self.stacked_layout.count())]
        titles = [self.setting_list_widget.item(index).data(QtCore.Qt.ItemDataRole.UserRole)
                  for index in range(self.setting_list_widget.count())]
        return [tab for title in titles for tab in tabs if tab.tab_title == title]

    def save_tabs(self):
        """
        Save all the settings, and let the rest of OpenLP use them
        """
        for tab_widget in self.get_visible_tabs():
            tab_widget.save()
        # Now lets process all the post save handlers
        while self.processes:
            Registry().execute(self.processes.pop(0))

    def on_apply_clicked(self):
        """
        Save the settings, but keep the window open
        """
        log.debug('Applying settings')
        self.apply_button.setEnabled(False)
        try:
            self.save_tabs()
            # Now this is what was there before the next changes
            for tab_widget in self.get_visible_tabs():
                tab_widget.load()
            if self.stacked_layout.currentWidget():
                self.stacked_layout.currentWidget().widget().tab_visited = True
        finally:
            self.apply_button.setEnabled(True)
        # The screens may have changed, and other windows with them
        self.raise_()
        self.activateWindow()
        self.apply_button.setText(translate('OpenLP.SettingsForm', 'Applied'))
        self.applied_timer.start()

    def on_applied_shown(self):
        """
        The user has seen that it is saved
        """
        self.apply_button.setText(translate('OpenLP.SettingsForm', 'Apply'))

    def accept(self):
        """
        Process the form saving the settings
        """
        log.debug('Processing settings exit')
        self.save_tabs()
        return QtWidgets.QDialog.accept(self)

    def reject(self):
        """
        Close the form without saving the settings
        """
        self.processes = []
        for tab_widget in self.get_visible_tabs():
            tab_widget.cancel()
        return QtWidgets.QDialog.reject(self)

    def bootstrap_post_set_up(self):
        """
        Run any post-setup code for the tabs on the form
        """
        try:
            self.general_tab = GeneralTab(self)
            self.service_tab = ServiceTab(self)
            self.themes_tab = ThemesTab(self)
            self.projector_tab = ProjectorTab(self)
            self.advanced_tab = AdvancedTab(self)
            self.player_tab = MediaTab(self)
            self.api_tab = ApiTab(self)
            self.screens_tab = ScreensTab(self)
            self.stream_tab = StreamTab(self)
            self.translation_tab = TranslationTab(self)
        except Exception as e:
            print(e)
        self.general_tab.post_set_up()
        self.themes_tab.post_set_up()
        self.advanced_tab.post_set_up()
        self.player_tab.post_set_up()
        self.api_tab.post_set_up()
        for plugin in State().list_plugins():
            if plugin.settings_tab:
                plugin.settings_tab.post_set_up()

    def list_item_changed(self, item_index):
        """
        A different settings tab is selected

        :param item_index: The index of the item that was selected
        """
        # Get the item we clicked on
        list_item = self.setting_list_widget.item(item_index)
        # Quick exit to the left if the item doesn't exist (maybe -1?)
        if not list_item:
            return
        # Loop through the list of tabs in the stacked layout
        for tab_index in range(self.stacked_layout.count()):
            # Get the widget
            tab_widget = self.stacked_layout.widget(tab_index).widget()
            # Check that the title of the tab (i.e. plugin name) is the same as the data in the list item
            if tab_widget.tab_title == list_item.data(QtCore.Qt.ItemDataRole.UserRole):
                # Make the matching tab visible
                tab_widget.tab_visited = True
                self.stacked_layout.setCurrentIndex(tab_index)
                tab_widget.tab_visible()

    def register_post_process(self, function):
        """
        Register for updates to be done on save removing duplicate functions

        :param function:  The function to be called
        """
        if function not in self.processes:
            self.processes.append(function)

    def provide_help(self):
        """
        Provide help within the form by opening the appropriate page of the openlp manual in the user's browser
        """
        QtGui.QDesktopServices.openUrl(QtCore.QUrl("https://manual.openlp.org/configure.html"))
