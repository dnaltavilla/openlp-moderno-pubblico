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
The :mod:`~openlp.plugins.songs.forms.innarisyncform` module contains the form which shares the live songs on Innari.it
"""
from PySide6 import QtCore, QtWidgets

from openlp.core.common.i18n import translate
from openlp.core.common.mixins import RegistryProperties
from openlp.core.lib.ui import create_button_box
from openlp.core.ui.icons import UiIcons
from openlp.core.ui.webbrowserform import INNARI_URL, open_web_browser


def get_status(sync):
    """
    Tell how the sharing is going

    :param sync: The :class:`~openlp.plugins.songs.lib.innarisync.InnariSync`
    """
    code, error = sync.state['code'], sync.state['error']
    group = dict(sync.state['groups']).get(sync.settings.value('songs/innari sync group'), '')
    if code == 'off':
        return translate('SongsPlugin.InnariSyncForm', 'Nothing is shared.')
    if code == 'login':
        return translate('SongsPlugin.InnariSyncForm', 'Log in to Innari.it in the web browser of OpenLP. This is only '
                         'needed the first time.')
    if code == 'offline':
        return translate('SongsPlugin.InnariSyncForm', 'Innari.it can not be reached. OpenLP keeps trying.')
    if code == 'refused':
        return translate('SongsPlugin.InnariSyncForm', 'Innari.it does not let you lead this group: {error}').format(
            error=error or translate('SongsPlugin.InnariSyncForm', 'only its collaborators can.'))
    if code == 'replaced':
        return translate('SongsPlugin.InnariSyncForm', '{user} leads the group now.').format(user=error)
    if code == 'waiting' and not group:
        return translate('SongsPlugin.InnariSyncForm', 'Choose the group.')
    if code == 'waiting':
        return translate('SongsPlugin.InnariSyncForm', 'Ready. It begins when a song of Innari.it goes live.')
    if code == 'master' and sync.song:
        text = translate('SongsPlugin.InnariSyncForm', 'The group {group} sees: {title}').format(
            group=group, title=sync.song[1])
        if sync.is_other_live:
            text += '\n' + translate('SongsPlugin.InnariSyncForm', 'What is live now does not come from Innari.it, so '
                                     'they stay on this song.')
        return text
    return translate('SongsPlugin.InnariSyncForm', 'Connecting...')


class InnariSyncForm(QtWidgets.QDialog, RegistryProperties):
    """
    Switches the sharing on and off, and chooses the group
    """
    def __init__(self, sync, parent=None):
        """
        :param sync: The :class:`~openlp.plugins.songs.lib.innarisync.InnariSync`
        """
        super().__init__(parent)
        self.sync = sync
        self.setObjectName('innari_sync_form')
        self.setWindowTitle(translate('SongsPlugin.InnariSyncForm', 'Share the live songs on Innari.it'))
        self.setMinimumWidth(460)
        layout = QtWidgets.QVBoxLayout(self)
        description = QtWidgets.QLabel(translate(
            'SongsPlugin.InnariSyncForm', 'You become the master of a group on Innari.it: whoever follows it there '
            'sees the song which is live in OpenLP. It works with the songs which were imported from Innari.it, or '
            'which have its address in their comments.'), self)
        description.setWordWrap(True)
        layout.addWidget(description)
        self.on_check_box = QtWidgets.QCheckBox(
            translate('SongsPlugin.InnariSyncForm', '&Share the songs which go live'), self)
        layout.addWidget(self.on_check_box)
        group_layout = QtWidgets.QHBoxLayout()
        group_label = QtWidgets.QLabel(translate('SongsPlugin.InnariSyncForm', '&Group:'), self)
        group_layout.addWidget(group_label)
        self.group_combo_box = QtWidgets.QComboBox(self)
        group_label.setBuddy(self.group_combo_box)
        group_layout.addWidget(self.group_combo_box, 1)
        layout.addLayout(group_layout)
        self.start_check_box = QtWidgets.QCheckBox(
            translate('SongsPlugin.InnariSyncForm', '&Begin by itself when OpenLP starts'), self)
        layout.addWidget(self.start_check_box)
        self.status_label = QtWidgets.QLabel(self)
        self.status_label.setObjectName('innari_sync_status')
        self.status_label.setWordWrap(True)
        self.status_label.setMinimumHeight(self.fontMetrics().height() * 3)
        layout.addWidget(self.status_label)
        self.button_box = create_button_box(self, 'button_box', ['close'])
        role = QtWidgets.QDialogButtonBox.ButtonRole.ActionRole
        self.login_button = self.button_box.addButton(
            translate('SongsPlugin.InnariSyncForm', '&Log in to Innari.it'), role)
        self.login_button.setIcon(UiIcons().address)
        self.again_button = self.button_box.addButton(
            translate('SongsPlugin.InnariSyncForm', 'Lead the group &again'), role)
        layout.addWidget(self.button_box)
        self.start_check_box.setChecked(self.settings.value('songs/innari sync at start'))
        self.on_check_box.toggled.connect(lambda is_on: self.sync.start() if is_on else self.sync.stop())
        self.start_check_box.toggled.connect(
            lambda is_on: self.settings.setValue('songs/innari sync at start', is_on))
        self.group_combo_box.activated.connect(
            lambda: self.sync.set_group(self.group_combo_box.currentData() or ''))
        self.login_button.clicked.connect(lambda: open_web_browser(INNARI_URL))
        self.again_button.clicked.connect(self.sync.take_back)
        self.sync.changed.connect(self.update_form)
        self.update_form()

    def update_form(self):
        """
        Show how it is going
        """
        code = self.sync.state['code']
        with QtCore.QSignalBlocker(self.on_check_box):
            self.on_check_box.setChecked(self.sync.is_on)
        groups = self.sync.state['groups']
        if [(self.group_combo_box.itemData(index), self.group_combo_box.itemText(index))
                for index in range(1, self.group_combo_box.count())] != groups:
            self.group_combo_box.clear()
            self.group_combo_box.addItem('', '')
            for group_id, title in groups:
                self.group_combo_box.addItem(title, group_id)
        self.group_combo_box.setCurrentIndex(
            max(0, self.group_combo_box.findData(self.settings.value('songs/innari sync group'))))
        self.group_combo_box.setEnabled(bool(groups))
        self.login_button.setVisible(code == 'login')
        self.again_button.setVisible(code in ('replaced', 'refused'))
        self.status_label.setText(get_status(self.sync))
