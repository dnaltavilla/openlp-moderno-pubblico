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
The settings of the translation
"""
from PySide6 import QtCore, QtWidgets

from openlp.core.common.i18n import translate
from openlp.core.common.registry import Registry
from openlp.core.lib import hebrew, translation
from openlp.core.lib.settingstab import SettingsTab
from openlp.core.ui.icons import UiIcons

SERVICES = ('local', 'mymemory', 'deepl')


class TranslationTab(SettingsTab):
    """
    Choose who translates and the languages, and download the packages
    """
    def __init__(self, parent):
        """
        Constructor
        """
        self.icon_path = UiIcons().translate
        super().__init__(parent, 'Translation', translate('OpenLP.TranslationTab', 'Translation'))

    def setup_ui(self):
        """
        Set up the UI
        """
        self.setObjectName('TranslationTab')
        self.is_connected = False
        layout = QtWidgets.QVBoxLayout(self)
        form_layout = QtWidgets.QFormLayout()
        self.service_label = QtWidgets.QLabel(self)
        self.service_combo_box = QtWidgets.QComboBox(self)
        self.service_combo_box.addItems([''] * len(SERVICES))
        form_layout.addRow(self.service_label, self.service_combo_box)
        self.service_info_label = QtWidgets.QLabel(self)
        self.service_info_label.setWordWrap(True)
        self.key_label = QtWidgets.QLabel(self)
        self.key_edit = QtWidgets.QLineEdit(self)
        self.key_edit.setEchoMode(QtWidgets.QLineEdit.EchoMode.Password)
        form_layout.addRow(self.key_label, self.key_edit)
        self.source_label = QtWidgets.QLabel(self)
        self.source_combo_box = QtWidgets.QComboBox(self)
        form_layout.addRow(self.source_label, self.source_combo_box)
        layout.addLayout(form_layout)
        layout.addWidget(self.service_info_label)
        self.languages_label = QtWidgets.QLabel(self)
        self.languages_label.setWordWrap(True)
        layout.addWidget(self.languages_label)
        self.language_list = QtWidgets.QTreeWidget(self)
        self.language_list.setRootIsDecorated(False)
        self.language_list.setColumnCount(2)
        self.language_list.header().setSectionResizeMode(QtWidgets.QHeaderView.ResizeMode.ResizeToContents)
        self.language_list.itemSelectionChanged.connect(self.update_buttons)
        layout.addWidget(self.language_list)
        button_layout = QtWidgets.QHBoxLayout()
        self.download_button = QtWidgets.QPushButton(self)
        self.download_button.clicked.connect(self.on_download_clicked)
        button_layout.addWidget(self.download_button)
        self.remove_button = QtWidgets.QPushButton(self)
        self.remove_button.clicked.connect(self.on_remove_clicked)
        button_layout.addWidget(self.remove_button)
        button_layout.addStretch()
        layout.addLayout(button_layout)
        self.source_combo_box.addItem('', '')
        for code in translation.get_languages():
            self.source_combo_box.addItem(translation.get_language_name(code), code)
            item = QtWidgets.QTreeWidgetItem([translation.get_language_name(code)])
            item.setData(0, QtCore.Qt.ItemDataRole.UserRole, code)
            item.setCheckState(0, QtCore.Qt.CheckState.Unchecked)
            self.language_list.addTopLevelItem(item)
        self.source_combo_box.addItem(translation.get_language_name(hebrew.CODE), hebrew.CODE)
        self.language_list.sortItems(0, QtCore.Qt.SortOrder.AscendingOrder)
        self.service_combo_box.currentIndexChanged.connect(self.update_service)
        self.source_combo_box.currentIndexChanged.connect(self.update_packages)

    def retranslate_ui(self):
        """
        Translate the UI
        """
        self.tab_title_visible = translate('OpenLP.TranslationTab', 'Translation')
        self.service_label.setText(translate('OpenLP.TranslationTab', 'Translate:'))
        for index, text in enumerate((
                translate('OpenLP.TranslationTab', 'On this computer, without a connection'),
                translate('OpenLP.TranslationTab', 'On the internet, without an account (MyMemory)'),
                translate('OpenLP.TranslationTab', 'On the internet, with your DeepL key'))):
            self.service_combo_box.setItemText(index, text)
        self.key_label.setText(translate('OpenLP.TranslationTab', 'DeepL key:'))
        self.source_label.setText(translate('OpenLP.TranslationTab', 'Usual language of the songs:'))
        self.source_combo_box.setItemText(0, translate('OpenLP.TranslationTab', 'The one of OpenLP'))
        self.languages_label.setText(translate('OpenLP.TranslationTab', 'Tick the languages you want in the menu and '
                                               'on the page of the guests. A package is needed only to translate on '
                                               'this computer.'))
        self.language_list.setHeaderLabels([translate('OpenLP.TranslationTab', 'Language'),
                                            translate('OpenLP.TranslationTab', 'Package')])
        self.download_button.setText(translate('OpenLP.TranslationTab', 'Download package'))
        self.remove_button.setText(translate('OpenLP.TranslationTab', 'Remove package'))

    def resizeEvent(self, event=None):
        """
        There are no columns in this tab
        """
        QtWidgets.QWidget.resizeEvent(self, event)

    def _items(self):
        """
        The items of the list
        """
        return [self.language_list.topLevelItem(row) for row in range(self.language_list.topLevelItemCount())]

    def _get_source(self):
        """
        The language of the songs
        """
        manager = Registry().get('translation_manager')
        return self.source_combo_box.currentData() or (manager.get_source_language([]) if manager else 'en')

    def load(self):
        """
        Load the settings
        """
        manager = Registry().get('translation_manager')
        service = self.settings.value('translation/service')
        self.service_combo_box.setCurrentIndex(SERVICES.index(service) if service in SERVICES else 0)
        self.source_combo_box.setCurrentIndex(
            max(0, self.source_combo_box.findData(self.settings.value('translation/source'))))
        self.key_edit.setText(manager.get_deepl_key() if manager else '')
        languages = self.settings.value('translation/languages')
        for item in self._items():
            is_used = item.data(0, QtCore.Qt.ItemDataRole.UserRole) in languages
            item.setCheckState(0, QtCore.Qt.CheckState.Checked if is_used else QtCore.Qt.CheckState.Unchecked)
        if manager and not self.is_connected:
            manager.packages_changed.connect(self.update_packages)
            self.is_connected = True
        self.update_service()
        self.update_packages()

    def save(self):
        """
        Save the settings
        """
        self.settings.setValue('translation/service', SERVICES[self.service_combo_box.currentIndex()])
        self.settings.setValue('translation/source', self.source_combo_box.currentData())
        self.settings.setValue('translation/languages', [
            item.data(0, QtCore.Qt.ItemDataRole.UserRole) for item in self._items()
            if item.checkState(0) == QtCore.Qt.CheckState.Checked])
        manager = Registry().get('translation_manager')
        if manager and self.key_edit.text().strip() != manager.get_deepl_key():
            manager.set_deepl_key(self.key_edit.text().strip())
        self.settings_form.register_post_process('translation_config_updated')

    def update_service(self):
        """
        Tell what the service means for the user
        """
        service = SERVICES[self.service_combo_box.currentIndex()]
        self.key_label.setVisible(service == 'deepl')
        self.key_edit.setVisible(service == 'deepl')
        self.service_info_label.setText({
            'local': translate('OpenLP.TranslationTab', 'Nothing is sent. The first time, a package has to be '
                               'downloaded for every language.'),
            'mymemory': translate('OpenLP.TranslationTab', 'The words are sent to MyMemory. It is free up to 5000 '
                                  'characters a day, which are about 8 songs.'),
            'deepl': translate('OpenLP.TranslationTab', 'The words are sent to DeepL. You need an account, the free '
                               'one is enough.')}[service])

    def update_packages(self):
        """
        Show which packages have been downloaded
        """
        source = self._get_source()
        for item in self._items():
            code = item.data(0, QtCore.Qt.ItemDataRole.UserRole)
            size = translation.get_download_size(translation.get_package_route(source, code))
            if size and code == source:
                text = translate('OpenLP.TranslationTab', '{size} MB to download, for songs in other languages').format(
                    size=size // 1000000)
            elif size:
                text = translate('OpenLP.TranslationTab', '{size} MB to download').format(size=size // 1000000)
            else:
                text = translate('OpenLP.TranslationTab', 'Ready')
            item.setText(1, text)
        self.update_buttons()

    def update_buttons(self):
        """
        A package can be downloaded or removed
        """
        pairs = self._get_selected_pairs()
        self.download_button.setEnabled(translation.is_local_available() and
                                        bool(translation.get_download_size(pairs)))
        self.remove_button.setEnabled(bool(pairs) and translation.is_installed(pairs[-1]))

    def _get_selected_pairs(self):
        """
        The packages of the selected language
        """
        items = self.language_list.selectedItems()
        if not items:
            return []
        return translation.get_package_route(self._get_source(), items[0].data(0, QtCore.Qt.ItemDataRole.UserRole))

    def on_download_clicked(self):
        """
        Download the package of the selected language
        """
        self.language_list.selectedItems()[0].setCheckState(0, QtCore.Qt.CheckState.Checked)
        Registry().get('translation_manager').download(self._get_selected_pairs())

    def on_remove_clicked(self):
        """
        Remove the package of the selected language, but not the one into English which the others need too
        """
        translation.remove_package(self._get_selected_pairs()[-1])
        self.update_packages()
