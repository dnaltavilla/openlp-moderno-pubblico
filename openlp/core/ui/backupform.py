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
The window with the backups
"""
from pathlib import Path

from PySide6 import QtCore, QtGui, QtWidgets

from openlp.core.common.i18n import translate
from openlp.core.common.mixins import RegistryProperties
from openlp.core.lib import backup
from openlp.core.ui.icons import UiIcons
from openlp.core.widgets.dialogs import fit_to_screen


class BackupForm(QtWidgets.QDialog, RegistryProperties):
    """
    Make a backup, restore one, and choose how the automatic ones are made
    """
    def __init__(self, parent=None):
        super().__init__(parent, QtCore.Qt.WindowType.WindowSystemMenuHint | QtCore.Qt.WindowType.WindowTitleHint |
                         QtCore.Qt.WindowType.WindowCloseButtonHint)
        self.setObjectName('backup_form')
        self.setWindowTitle(translate('OpenLP.BackupForm', 'Backups'))
        self.setWindowIcon(UiIcons().main_icon)
        fit_to_screen(self, QtCore.QSize(560, 460))
        layout = QtWidgets.QVBoxLayout(self)
        self.auto_check_box = QtWidgets.QCheckBox(translate(
            'OpenLP.BackupForm', 'Automatic backup, once a day'), self)
        self.auto_check_box.setToolTip(translate('OpenLP.BackupForm', 'It is made when OpenLP is closed.'))
        layout.addWidget(self.auto_check_box)
        count_layout = QtWidgets.QHBoxLayout()
        self.count_spin_box = QtWidgets.QSpinBox(self)
        self.count_spin_box.setRange(1, 100)
        count_label = QtWidgets.QLabel(translate('OpenLP.BackupForm', 'Automatic backups to keep:'), self)
        count_label.setBuddy(self.count_spin_box)
        count_layout.addWidget(count_label)
        count_layout.addWidget(self.count_spin_box)
        count_layout.addStretch()
        layout.addLayout(count_layout)
        folder_layout = QtWidgets.QHBoxLayout()
        self.folder_label = QtWidgets.QLabel(self)
        self.folder_label.setWordWrap(True)
        self.folder_label.setTextInteractionFlags(QtCore.Qt.TextInteractionFlag.TextSelectableByMouse)
        folder_layout.addWidget(self.folder_label, stretch=1)
        self.folder_button = QtWidgets.QPushButton(translate('OpenLP.BackupForm', 'Change folder...'), self)
        folder_layout.addWidget(self.folder_button)
        self.open_button = QtWidgets.QPushButton(translate('OpenLP.BackupForm', 'Open folder'), self)
        folder_layout.addWidget(self.open_button)
        layout.addLayout(folder_layout)
        self.backup_list = QtWidgets.QTreeWidget(self)
        self.backup_list.setRootIsDecorated(False)
        self.backup_list.setHeaderLabels([translate('OpenLP.BackupForm', 'Date'),
                                          translate('OpenLP.BackupForm', 'Type'),
                                          translate('OpenLP.BackupForm', 'Size')])
        self.backup_list.header().setSectionResizeMode(QtWidgets.QHeaderView.ResizeMode.ResizeToContents)
        layout.addWidget(self.backup_list)
        self.info_label = QtWidgets.QLabel(self)
        self.info_label.setWordWrap(True)
        layout.addWidget(self.info_label)
        self.settings_check_box = QtWidgets.QCheckBox(translate(
            'OpenLP.BackupForm', 'Restore the settings of OpenLP too'), self)
        layout.addWidget(self.settings_check_box)
        self.button_box = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.StandardButton.Close, self)
        self.create_button = self.button_box.addButton(translate('OpenLP.BackupForm', 'Back up now'),
                                                       QtWidgets.QDialogButtonBox.ButtonRole.ActionRole)
        self.restore_button = self.button_box.addButton(translate('OpenLP.BackupForm', 'Restore...'),
                                                        QtWidgets.QDialogButtonBox.ButtonRole.ActionRole)
        layout.addWidget(self.button_box)
        self.auto_check_box.toggled.connect(lambda checked: self.settings.setValue('core/auto backup', checked))
        self.count_spin_box.valueChanged.connect(lambda count: self.settings.setValue('core/auto backup count', count))
        self.folder_button.clicked.connect(self.on_folder_clicked)
        self.open_button.clicked.connect(self.on_open_clicked)
        self.create_button.clicked.connect(self.on_create_clicked)
        self.restore_button.clicked.connect(self.on_restore_clicked)
        self.backup_list.itemSelectionChanged.connect(self.update_buttons)
        self.button_box.rejected.connect(self.reject)

    def exec(self):
        """
        Show the window
        """
        self.load()
        return super().exec()

    def load(self):
        """
        Show the settings and the backups
        """
        self.auto_check_box.setChecked(self.settings.value('core/auto backup'))
        self.count_spin_box.setValue(self.settings.value('core/auto backup count'))
        folder = backup.get_backup_folder(self.settings)
        self.folder_label.setText(str(folder))
        self.open_button.setEnabled(folder.is_dir())
        kinds = {'auto': translate('OpenLP.BackupForm', 'Automatic'),
                 'manual': translate('OpenLP.BackupForm', 'Made by you'),
                 'restore': translate('OpenLP.BackupForm', 'Before a restore')}
        self.backup_list.clear()
        for entry in backup.list_backups(folder):
            item = QtWidgets.QTreeWidgetItem([
                self.locale().toString(QtCore.QDateTime(entry.created), QtCore.QLocale.FormatType.ShortFormat),
                kinds.get(entry.kind, entry.kind), self.locale().formattedDataSize(entry.size)])
            item.setData(0, QtCore.Qt.ItemDataRole.UserRole, str(entry.path))
            self.backup_list.addTopLevelItem(item)
        text = translate('OpenLP.BackupForm', 'A backup has the songs, the Bibles, the custom slides, the themes, the '
                         'images, the services in the data folder and the settings without the passwords. Files which '
                         'are elsewhere, like videos, are not in it.')
        if self.settings.value('songs/db type') not in ('', 'sqlite', None):
            text += ' ' + translate('OpenLP.BackupForm', 'The songs are on a database server, which has to be backed '
                                    'up on its own.')
        self.info_label.setText(text)
        self.update_buttons()

    def update_buttons(self):
        """
        A backup has to be selected to restore it
        """
        self.restore_button.setEnabled(bool(self.backup_list.selectedItems()))

    def on_folder_clicked(self):
        """
        Choose where the backups are saved
        """
        folder = QtWidgets.QFileDialog.getExistingDirectory(
            self, translate('OpenLP.BackupForm', 'Folder of the backups'),
            str(backup.get_backup_folder(self.settings)))
        if folder:
            self.settings.setValue('core/backup folder', str(Path(folder)))
            self.load()

    def on_open_clicked(self):
        """
        Show the folder
        """
        QtGui.QDesktopServices.openUrl(QtCore.QUrl.fromLocalFile(str(backup.get_backup_folder(self.settings))))

    def on_create_clicked(self):
        """
        Make a backup now
        """
        self.application.set_busy_cursor()
        error = None
        try:
            backup.create_backup(self.settings)
        except backup.BackupError as backup_error:
            error = backup_error
        finally:
            self.application.set_normal_cursor()
        if error:
            QtWidgets.QMessageBox.warning(self, self.windowTitle(), translate(
                'OpenLP.BackupForm', 'The backup could not be made:\n{error}').format(error=error))
        self.load()

    def on_restore_clicked(self):
        """
        Restore a backup. The databases are in use, so this happens when OpenLP starts again.
        """
        item = self.backup_list.selectedItems()[0]
        buttons = QtWidgets.QMessageBox.StandardButton
        answer = QtWidgets.QMessageBox.question(self, self.windowTitle(), translate(
            'OpenLP.BackupForm', 'Go back to the data of {date}?\n\nWhat you have changed since then in the songs and '
            'in the other lists will be replaced. The current data is saved in another backup first.\n\nOpenLP closes '
            'now, and restores the backup when you start it again.').format(date=item.text(0)),
            buttons.Yes | buttons.No, buttons.No)
        if answer != buttons.Yes:
            return
        self.settings.setValue('core/restore backup', item.data(0, QtCore.Qt.ItemDataRole.UserRole))
        self.settings.setValue('core/restore backup settings', self.settings_check_box.isChecked())
        self.accept()
        if not self.main_window.close():
            # The user has decided to go on
            self.settings.setValue('core/restore backup', '')
