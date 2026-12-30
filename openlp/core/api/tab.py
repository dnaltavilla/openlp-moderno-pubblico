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
The :mod:`~openlp.core.api.tab` module contains the settings tab for the API
"""

import qrcode
from qrcode.image.svg import SvgPathFillImage

from secrets import token_hex
from time import sleep

from PySide6 import QtCore, QtGui, QtWidgets

from openlp.core.api.deploy import download_and_install, download_version_info, get_installed_version, is_newer
from openlp.core.api.devices import forget_all_devices, forget_device, get_devices, rename_device
from openlp.core.api.presence import presence
from openlp.core.api.lib import create_password
from openlp.core.common import get_network_interfaces
from openlp.core.common.i18n import translate
from openlp.core.common.registry import Registry
from openlp.core.lib.settingstab import SettingsTab
from openlp.core.threading import is_thread_finished
from openlp.core.ui.icons import UiIcons
from openlp.core.widgets.dialogs import DownloadProgressDialog


ZERO_URL = '0.0.0.0'


class ApiTab(SettingsTab):
    """
    RemoteTab is the Remotes settings tab in the settings dialog.
    """
    def __init__(self, parent):
        self.icon_path = UiIcons().remote
        advanced_translated = translate('OpenLP.APITab', 'API')
        self._available_version = None
        self._installed_version = None
        super(ApiTab, self).__init__(parent, 'api', advanced_translated)

    def setup_ui(self):
        self.setObjectName('ApiTab')
        super(ApiTab, self).setup_ui()
        self.server_settings_group_box = QtWidgets.QGroupBox(self.left_column)
        self.server_settings_group_box.setObjectName('server_settings_group_box')
        self.server_settings_layout = QtWidgets.QFormLayout(self.server_settings_group_box)
        self.server_settings_layout.setObjectName('server_settings_layout')
        self.address_label = QtWidgets.QLabel(self.server_settings_group_box)
        self.address_label.setObjectName('address_label')
        self.server_settings_layout.addRow(self.address_label)
        self.address_edit = QtWidgets.QLineEdit(self.server_settings_group_box)
        self.address_edit.setSizePolicy(QtWidgets.QSizePolicy.Policy.Preferred, QtWidgets.QSizePolicy.Policy.Fixed)
        self.address_edit.setValidator(QtGui.QRegularExpressionValidator(QtCore.QRegularExpression(
                                       r'\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}'), self))
        self.address_edit.setObjectName('address_edit')
        self.address_revert_button = QtWidgets.QToolButton(self.server_settings_group_box)
        self.address_revert_button.setObjectName('address_revert_button')
        self.address_revert_button.setIcon(UiIcons().undo)
        self.address_button_layout = QtWidgets.QHBoxLayout()
        self.address_button_layout.setObjectName('address_button_layout')
        self.address_button_layout.addWidget(self.address_edit)
        self.address_button_layout.addWidget(self.address_revert_button)
        self.server_settings_layout.addRow(self.address_button_layout)
        self.twelve_hour_check_box = QtWidgets.QCheckBox(self.server_settings_group_box)
        self.twelve_hour_check_box.setObjectName('twelve_hour_check_box')
        self.server_settings_layout.addRow(self.twelve_hour_check_box)
        self.thumbnails_check_box = QtWidgets.QCheckBox(self.server_settings_group_box)
        self.thumbnails_check_box.setObjectName('thumbnails_check_box')
        self.server_settings_layout.addRow(self.thumbnails_check_box)
        self.left_layout.addWidget(self.server_settings_group_box)
        self.http_settings_group_box = QtWidgets.QGroupBox(self.left_column)
        self.http_settings_group_box.setObjectName('http_settings_group_box')
        self.http_setting_layout = QtWidgets.QFormLayout(self.http_settings_group_box)
        self.http_setting_layout.setObjectName('http_setting_layout')
        self.port_label = QtWidgets.QLabel(self.http_settings_group_box)
        self.port_label.setObjectName('port_label')
        self.port_spin_box = QtWidgets.QLabel(self.http_settings_group_box)
        self.port_spin_box.setObjectName('port_spin_box')
        self.http_setting_layout.addRow(self.port_label, self.port_spin_box)
        self.remote_url_label = QtWidgets.QLabel(self.http_settings_group_box)
        self.remote_url_label.setObjectName('remote_url_label')
        self.remote_url = QtWidgets.QLabel(self.http_settings_group_box)
        self.remote_url.setObjectName('remote_url')
        self.remote_url.setOpenExternalLinks(True)
        self.http_setting_layout.addRow(self.remote_url_label, self.remote_url)
        self.stage_url_label = QtWidgets.QLabel(self.http_settings_group_box)
        self.stage_url_label.setObjectName('stage_url_label')
        self.stage_url = QtWidgets.QLabel(self.http_settings_group_box)
        self.stage_url.setObjectName('stage_url')
        self.stage_url.setOpenExternalLinks(True)
        self.http_setting_layout.addRow(self.stage_url_label, self.stage_url)
        self.chords_url_label = QtWidgets.QLabel(self.http_settings_group_box)
        self.chords_url_label.setObjectName('chords_url_label')
        self.chords_url = QtWidgets.QLabel(self.http_settings_group_box)
        self.chords_url.setObjectName('chords_url')
        self.chords_url.setOpenExternalLinks(True)
        self.http_setting_layout.addRow(self.chords_url_label, self.chords_url)
        self.song_editor_url_label = QtWidgets.QLabel(self.http_settings_group_box)
        self.song_editor_url_label.setObjectName('song_editor_url_label')
        self.song_editor_url = QtWidgets.QLabel(self.http_settings_group_box)
        self.song_editor_url.setObjectName('song_editor_url')
        self.song_editor_url.setOpenExternalLinks(True)
        self.http_setting_layout.addRow(self.song_editor_url_label, self.song_editor_url)
        self.singers_url_label = QtWidgets.QLabel(self.http_settings_group_box)
        self.singers_url_label.setObjectName('singers_url_label')
        self.singers_url = QtWidgets.QLabel(self.http_settings_group_box)
        self.singers_url.setObjectName('singers_url')
        self.singers_url.setOpenExternalLinks(True)
        self.http_setting_layout.addRow(self.singers_url_label, self.singers_url)
        self.live_url_label = QtWidgets.QLabel(self.http_settings_group_box)
        self.live_url_label.setObjectName('live_url_label')
        self.live_url = QtWidgets.QLabel(self.http_settings_group_box)
        self.live_url.setObjectName('live_url')
        self.live_url.setOpenExternalLinks(True)
        self.http_setting_layout.addRow(self.live_url_label, self.live_url)
        self.left_layout.addWidget(self.http_settings_group_box)
        self.user_login_group_box = QtWidgets.QGroupBox(self.left_column)
        self.user_login_group_box.setCheckable(True)
        self.user_login_group_box.setChecked(False)
        self.user_login_group_box.setObjectName('user_login_group_box')
        self.user_login_layout = QtWidgets.QFormLayout(self.user_login_group_box)
        self.user_login_layout.setObjectName('user_login_layout')
        self.user_id_label = QtWidgets.QLabel(self.user_login_group_box)
        self.user_id_label.setObjectName('user_id_label')
        self.user_id = QtWidgets.QLineEdit(self.user_login_group_box)
        self.user_id.setObjectName('user_id')
        self.user_login_layout.addRow(self.user_id_label, self.user_id)
        self.password_label = QtWidgets.QLabel(self.user_login_group_box)
        self.password_label.setObjectName('password_label')
        self.password = QtWidgets.QLineEdit(self.user_login_group_box)
        self.password.setObjectName('password')
        self.password_button = QtWidgets.QPushButton(self.user_login_group_box)
        self.password_button.setObjectName('password_button')
        self.password_layout = QtWidgets.QHBoxLayout()
        self.password_layout.addWidget(self.password)
        self.password_layout.addWidget(self.password_button)
        self.user_login_layout.addRow(self.password_label, self.password_layout)
        self.left_layout.addWidget(self.user_login_group_box)
        self.devices_group_box = QtWidgets.QGroupBox(self.left_column)
        self.devices_group_box.setObjectName('devices_group_box')
        self.devices_layout = QtWidgets.QVBoxLayout(self.devices_group_box)
        self.devices_label = QtWidgets.QLabel(self.devices_group_box)
        self.devices_label.setWordWrap(True)
        self.devices_layout.addWidget(self.devices_label)
        self.devices_list = QtWidgets.QTreeWidget(self.devices_group_box)
        self.devices_list.setObjectName('devices_list')
        self.devices_list.setRootIsDecorated(False)
        self.devices_list.setColumnCount(3)
        self.devices_list.setMaximumHeight(150)
        self.devices_list.setSelectionMode(QtWidgets.QAbstractItemView.SelectionMode.ExtendedSelection)
        self.devices_list.setEditTriggers(QtWidgets.QAbstractItemView.EditTrigger.NoEditTriggers)
        self.devices_layout.addWidget(self.devices_list)
        self.online_label = QtWidgets.QLabel(self.devices_group_box)
        self.online_label.setObjectName('online_label')
        self.online_label.setTextFormat(QtCore.Qt.TextFormat.PlainText)
        self.online_label.setWordWrap(True)
        self.devices_layout.addWidget(self.online_label)
        self.online_timer = QtCore.QTimer(self)
        self.online_timer.setInterval(1000)
        self.online_timer.timeout.connect(self.show_online)
        self.devices_buttons_layout = QtWidgets.QHBoxLayout()
        self.rename_device_button = QtWidgets.QPushButton(self.devices_group_box)
        self.remove_device_button = QtWidgets.QPushButton(self.devices_group_box)
        self.devices_buttons_layout.addWidget(self.rename_device_button)
        self.devices_buttons_layout.addWidget(self.remove_device_button)
        self.devices_buttons_layout.addStretch()
        self.devices_layout.addLayout(self.devices_buttons_layout)
        self.ask_name_check_box = QtWidgets.QCheckBox(self.devices_group_box)
        self.devices_layout.addWidget(self.ask_name_check_box)
        self.access_check_box = QtWidgets.QCheckBox(self.devices_group_box)
        self.devices_layout.addWidget(self.access_check_box)
        self.left_layout.addWidget(self.devices_group_box)
        self.login_warning_label = QtWidgets.QLabel(self.left_column)
        self.login_warning_label.setObjectName('login_warning_label')
        self.login_warning_label.setWordWrap(True)
        self.left_layout.addWidget(self.login_warning_label)
        self.web_remote_group_box = QtWidgets.QGroupBox(self.left_column)
        self.web_remote_group_box.setObjectName('web_remote_group_box')
        self.web_remote_layout = QtWidgets.QGridLayout(self.web_remote_group_box)
        self.web_remote_layout.setObjectName('web_remote_layout')
        self.installed_version_label = QtWidgets.QLabel(self.web_remote_group_box)
        self.web_remote_layout.addWidget(self.installed_version_label, 0, 0)
        self.installed_version_label.setObjectName('installed_version_label')
        self.installed_version_value = QtWidgets.QLabel(self.web_remote_group_box)
        self.installed_version_value.setObjectName('installed_version_value')
        self.web_remote_layout.addWidget(self.installed_version_value, 0, 1)
        self.check_for_updates_button = QtWidgets.QPushButton(self.web_remote_group_box)
        self.check_for_updates_button.setObjectName('check_for_updates_button')
        self.web_remote_layout.addWidget(self.check_for_updates_button, 0, 2)
        self.available_version_label = QtWidgets.QLabel(self.web_remote_group_box)
        self.available_version_label.setObjectName('available_version_label')
        self.web_remote_layout.addWidget(self.available_version_label, 1, 0)
        self.available_version_value = QtWidgets.QLabel(self.web_remote_group_box)
        self.available_version_value.setObjectName('available_version_value')
        self.web_remote_layout.addWidget(self.available_version_value, 1, 1)
        self.install_button = QtWidgets.QPushButton(self.web_remote_group_box)
        self.install_button.setEnabled(False)
        self.install_button.setObjectName('install_button')
        self.web_remote_layout.addWidget(self.install_button, 1, 2)
        self.left_layout.addWidget(self.web_remote_group_box)
        self.app_group_box = QtWidgets.QGroupBox(self.right_column)
        self.app_group_box.setObjectName('app_group_box')
        self.right_layout.addWidget(self.app_group_box)
        self.app_qr_layout = QtWidgets.QVBoxLayout(self.app_group_box)
        self.app_qr_layout.setObjectName('app_qr_layout')
        self.app_qr_code_label = QtWidgets.QLabel(self.app_group_box)
        self.app_qr_code_label.setPixmap(QtGui.QPixmap(':/remotes/app_qr.svg'))
        self.app_qr_code_label.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        self.app_qr_code_label.setObjectName('app_qr_code_label')
        self.app_qr_layout.addWidget(self.app_qr_code_label)
        self.app_qr_description_label = QtWidgets.QLabel(self.app_group_box)
        self.app_qr_description_label.setObjectName('app_qr_description_label')
        self.app_qr_description_label.setOpenExternalLinks(True)
        self.app_qr_description_label.setWordWrap(True)
        self.app_qr_layout.addWidget(self.app_qr_description_label)
        self.server_state_group_box = QtWidgets.QGroupBox(self.right_column)
        self.server_state_group_box.setObjectName('server_state_group_box')
        self.right_layout.addWidget(self.server_state_group_box)
        self.server_state_layout = QtWidgets.QFormLayout(self.server_state_group_box)
        self.server_http_state_title = QtWidgets.QLabel(self.server_state_group_box)
        self.server_http_state_title.setObjectName('server_http_state_title')
        self.server_http_state = QtWidgets.QLabel(self.server_state_group_box)
        self.server_http_state.setObjectName('server_http_state')
        self.server_state_layout.addRow(self.server_http_state_title, self.server_http_state)
        self.server_websocket_state_title = QtWidgets.QLabel(self.server_state_group_box)
        self.server_websocket_state_title.setObjectName('server_websocket_state_title')
        self.server_websocket_state = QtWidgets.QLabel(self.server_state_group_box)
        self.server_websocket_state.setObjectName('server_websocket_state')
        self.server_state_layout.addRow(self.server_websocket_state_title, self.server_websocket_state)
        self.left_layout.addStretch()
        self.right_layout.addStretch()

        self.address_revert_button.clicked.connect(self.address_revert_button_clicked)
        self.twelve_hour_check_box.stateChanged.connect(self.on_twelve_hour_check_box_changed)
        self.thumbnails_check_box.stateChanged.connect(self.on_thumbnails_check_box_changed)
        self.address_edit.textChanged.connect(self.set_urls)
        self.password_button.clicked.connect(lambda: self.password.setText(create_password()))
        self.password.textChanged.connect(self.update_login_warning)
        self.user_login_group_box.toggled.connect(self.update_login_warning)
        self.devices_list.itemSelectionChanged.connect(self.update_device_buttons)
        self.devices_list.itemChanged.connect(self.on_device_renamed)
        self.rename_device_button.clicked.connect(
            lambda: self.devices_list.editItem(self.devices_list.selectedItems()[0], 0))
        self.remove_device_button.clicked.connect(self.on_remove_device_clicked)
        self.install_button.clicked.connect(self.on_install_button_clicked)
        self.check_for_updates_button.clicked.connect(self.on_check_for_updates_button_clicked)

    def retranslate_ui(self):
        self.tab_title_visible = translate('RemotePlugin.RemoteTab', 'Remote Interface')
        self.server_settings_group_box.setTitle(translate('RemotePlugin.RemoteTab', 'Server Settings'))
        self.address_label.setText(translate('RemotePlugin.RemoteTab',
                                             'Listen IP address (0.0.0.0 matches all addresses):'))
        self.address_revert_button.setToolTip(translate('OpenLP.ServiceTab', 'Revert to default IP address.'))
        self.port_label.setText(translate('RemotePlugin.RemoteTab', 'Port number:'))
        self.remote_url_label.setText(translate('RemotePlugin.RemoteTab', 'Remote URL:'))
        self.stage_url_label.setText(translate('RemotePlugin.RemoteTab', 'Stage view URL:'))
        self.live_url_label.setText(translate('RemotePlugin.RemoteTab', 'Live view URL:'))
        self.chords_url_label.setText(translate('RemotePlugin.RemoteTab', 'Chords view URL:'))
        self.song_editor_url_label.setText(translate('OpenLP.APITab', 'Song editor URL:'))
        self.song_editor_url.setToolTip(translate('OpenLP.APITab', 'Songs can only be changed from here after the '
                                                  'default password has been changed.'))
        self.singers_url_label.setText(translate('OpenLP.APITab', 'Words for the singers URL:'))
        self.singers_url.setToolTip(translate('OpenLP.APITab', 'The whole live song, which can follow the slides. '
                                              'It needs no login.'))
        self.password_button.setText(translate('OpenLP.APITab', 'Create a new one'))
        self.twelve_hour_check_box.setText(translate('RemotePlugin.RemoteTab', 'Display stage time in 12h format'))
        self.thumbnails_check_box.setText(translate('RemotePlugin.RemoteTab',
                                                    'Show thumbnails of non-text slides in remote and stage view.'))
        self.app_group_box.setTitle(translate('RemotePlugin.RemoteTab', 'Remote App'))
        self.app_qr_description_label.setText(
            translate('RemotePlugin.RemoteTab', 'Scan the QR code to open the remote view on your mobile device'))
        self.user_login_group_box.setTitle(translate('RemotePlugin.RemoteTab', 'User Authentication'))
        self.devices_group_box.setTitle(translate('OpenLP.APITab', 'Remembered Devices'))
        self.ask_name_check_box.setText(translate('OpenLP.DeviceNameForm', '&Ask for the name of every new device'))
        self.access_check_box.setText(translate('OpenLP.APITab', 'Let devices ask for access'))
        self.access_check_box.setToolTip(translate(
            'OpenLP.APITab', 'Who has neither the code nor the password can ask for access. Nobody gets in before you '
            'have allowed it on this computer.'))
        self.devices_list.setHeaderLabels([translate('OpenLP.APITab', 'Device'),
                                           translate('OpenLP.APITab', 'Last used'),
                                           translate('OpenLP.APITab', 'Now')])
        self.rename_device_button.setText(translate('OpenLP.APITab', 'Rename'))
        self.remove_device_button.setText(translate('OpenLP.APITab', 'Remove'))
        self.remove_device_button.setToolTip(translate('OpenLP.APITab', 'The device has to log in again.'))
        self.web_remote_group_box.setTitle(translate('RemotePlugin.RemoteTab', 'Web Remote'))
        self.check_for_updates_button.setText(translate('RemotePlugin.RemoteTab', 'Check for Updates'))
        self.install_button.setText(translate('RemotePlugin.RemoteTab', 'Install'))
        self.user_id_label.setText(translate('RemotePlugin.RemoteTab', 'User id:'))
        self.password_label.setText(translate('RemotePlugin.RemoteTab', 'Password:'))
        self.installed_version_label.setText(translate('RemotePlugin.RemoteTab', 'Installed version:'))
        self._not_installed_version = translate('RemotePlugin.RemoteTab', '(not installed)')
        self.available_version_label.setText(translate('RemotePlugin.RemoteTab', 'Latest version:'))
        self._unknown_version = translate('RemotePlugin.RemoteTab', '(unknown)')
        self.server_state_group_box.setTitle(translate('RemotePlugin.RemoteTab', 'Server Status'))
        self.server_http_state_title.setText(translate('RemotePlugin.RemoteTab', 'HTTP Server:'))
        self.server_websocket_state_title.setText(translate('RemotePlugin.RemoteTab', 'Websocket Server:'))
        self._server_up = translate('RemotePlugin.RemoteTab', 'Active', 'Server is active')
        self._server_down = translate('RemotePlugin.RemoteTab', 'Failed', 'Server failed')
        self._server_disabled = translate('RemotePlugin.RemoteTab', 'Disabled', 'Server is disabled')

    @property
    def available_version(self):
        """
        Property getter for the available version
        """
        return self._available_version

    @available_version.setter
    def available_version(self, value):
        """
        Property setter for the available version
        """
        self._available_version = value
        self.available_version_value.setText(self._available_version or self._unknown_version)
        self.install_button.setEnabled(self.can_enable_install_button())

    @property
    def installed_version(self):
        """
        Property getter for the installed version
        """
        return self._installed_version

    @installed_version.setter
    def installed_version(self, value):
        """
        Property setter for the installed version
        """
        self._installed_version = value
        self.installed_version_value.setText(self._installed_version or self._not_installed_version)

    def can_enable_install_button(self):
        """
        Do a couple checks to set the install button state
        """
        return self.available_version_value.text() != self._unknown_version and \
            is_newer(self.available_version, self.installed_version)

    def validate_available_version(self):
        """
        Check if the master version is not set, and set it to None to invoke the "unknown version" label
        """
        if not self._available_version:
            self.available_version = None

    def set_urls(self):
        """
        Update the display based on the data input on the screen
        """
        ip_address = self.get_ip_address(self.address_edit.text())
        http_url = f'http://{ip_address}:{self.port_spin_box.text()}/'
        self.remote_url.setText(f'<a href="{http_url}">{http_url}</a>')
        self.stage_url.setText(f'<a href="{http_url}stage">{http_url}stage</a>')
        self.chords_url.setText(f'<a href="{http_url}chords">{http_url}chords</a>')
        self.song_editor_url.setText(f'<a href="{http_url}song-editor">{http_url}song-editor</a>')
        self.singers_url.setText(f'<a href="{http_url}singers">{http_url}singers</a>')
        self.live_url.setText(f'<a href="{http_url}main">{http_url}main</a>')
        # create a QR code SVG, size will be about 300x300
        qr = qrcode.QRCode(box_size=24)
        qr.add_data(http_url)
        img = qr.make_image(image_factory=SvgPathFillImage)
        qimg = QtGui.QImage.fromData(img.to_string())
        self.app_qr_code_label.setPixmap(QtGui.QPixmap.fromImage(qimg))

    def update_login_warning(self, *args):
        """
        Tell if everybody in the network could control OpenLP
        """
        text = ''
        if not self.user_login_group_box.isChecked():
            text = translate('OpenLP.APITab', 'Without authentication everybody in the network can change the slides.')
        elif self.password.text() in ('', self.settings.get_default_value('api/password')):
            text = translate('OpenLP.APITab', 'Everybody knows this password. Until you change it, songs can not be '
                             'changed from the web remote.')
        self.login_warning_label.setText(text)
        self.login_warning_label.setVisible(bool(text))

    def load_devices(self):
        """
        Show the devices which do not have to log in
        """
        self.devices_list.blockSignals(True)
        self.devices_list.clear()
        for device in get_devices():
            used = QtCore.QDateTime.fromSecsSinceEpoch(device['used'])
            item = QtWidgets.QTreeWidgetItem([device['name'], QtCore.QLocale().toString(
                used, QtCore.QLocale.FormatType.ShortFormat)])
            item.setData(0, QtCore.Qt.ItemDataRole.UserRole, device['id'])
            item.setFlags(item.flags() | QtCore.Qt.ItemFlag.ItemIsEditable)
            self.devices_list.addTopLevelItem(item)
        self.devices_list.resizeColumnToContents(0)
        self.devices_list.resizeColumnToContents(1)
        self.devices_list.blockSignals(False)
        has_devices = self.devices_list.topLevelItemCount() > 0
        self.devices_list.setVisible(has_devices)
        self.rename_device_button.setVisible(has_devices)
        self.remove_device_button.setVisible(has_devices)
        self.devices_label.setText(
            translate('OpenLP.APITab', 'They open the web remote without a password. Changing the password removes '
                      'them all.') if has_devices else
            translate('OpenLP.APITab', 'None. Choose "Remember this device" when you log in on a phone or a tablet.'))
        self.update_device_buttons()
        self.show_online()

    def show_online(self):
        """
        Show who is connected now
        """
        visitors = presence.get_visitors()
        online = {visitor.device_id for visitor in visitors if visitor.device_id}
        known = set()
        self.devices_list.blockSignals(True)
        for row in range(self.devices_list.topLevelItemCount()):
            item = self.devices_list.topLevelItem(row)
            device_id = item.data(0, QtCore.Qt.ItemDataRole.UserRole)
            known.add(device_id)
            text = '\u25cf ' + translate('OpenLP.APITab', 'Connected') if device_id in online else ''
            if item.text(2) != text:
                item.setText(2, text)
                item.setForeground(2, QtGui.QBrush(QtGui.QColor('#1f8a4c')))
        self.devices_list.blockSignals(False)
        others = [visitor.name for visitor in visitors if visitor.device_id not in known]
        text = translate('OpenLP.APITab', 'Connected now: {count}').format(count=len(visitors))
        if others:
            text += '\n' + translate('OpenLP.APITab', 'Not in the list: {names}').format(names=', '.join(others))
        self.online_label.setText(text)

    def showEvent(self, event):
        """
        Follow who comes and goes, only while the user can see it
        """
        super().showEvent(event)
        self.show_online()
        self.online_timer.start()

    def hideEvent(self, event):
        """
        Nobody looks at it
        """
        super().hideEvent(event)
        self.online_timer.stop()

    def update_device_buttons(self):
        """
        Only what is possible can be clicked
        """
        count = len(self.devices_list.selectedItems())
        self.rename_device_button.setEnabled(count == 1)
        self.remove_device_button.setEnabled(count > 0)

    def on_device_renamed(self, item, column):
        """
        The user has typed another name for a device
        """
        rename_device(item.data(0, QtCore.Qt.ItemDataRole.UserRole), item.text(0))
        self.load_devices()

    def on_remove_device_clicked(self):
        """
        The selected devices have to log in again. This is done at once, as it is urgent when a phone has been lost.
        """
        for item in self.devices_list.selectedItems():
            forget_device(item.data(0, QtCore.Qt.ItemDataRole.UserRole))
        self.load_devices()

    def set_server_states(self):
        """
        Update the display with the current state of the servers
        """
        if not is_thread_finished('http_server'):
            self.server_http_state.setText(self._server_up)
        elif Registry().get_flag('no_web_server'):
            self.server_http_state.setText(self._server_disabled)
        else:
            self.server_http_state.setText(self._server_down)

        if not is_thread_finished('websocket_server'):
            self.server_websocket_state.setText(self._server_up)
        elif Registry().get_flag('no_web_server'):
            self.server_websocket_state.setText(self._server_disabled)
        else:
            self.server_websocket_state.setText(self._server_down)

    def get_ip_address(self, ip_address):
        """
        returns the IP address in dependency of the passed address
        ip_address == 0.0.0.0: return the IP address of the first valid interface
        else: return ip_address
        """
        if ip_address == ZERO_URL:
            # In case we have more than one interface
            for _, interface in get_network_interfaces().items():
                ip_address = interface['ip']
                # We only want the first interface returned
                break
        return ip_address

    def load(self):
        """
        Load the configuration and update the server configuration if necessary
        """
        self.port_spin_box.setText(str(self.settings.value('api/port')))
        self.address_edit.setText(self.settings.value('api/ip address'))
        self.twelve_hour = self.settings.value('api/twelve hour')
        self.twelve_hour_check_box.setChecked(self.twelve_hour)
        self.thumbnails = self.settings.value('api/thumbnails')
        self.thumbnails_check_box.setChecked(self.thumbnails)
        self.user_login_group_box.setChecked(self.settings.value('api/authentication enabled'))
        self.ask_name_check_box.setChecked(self.settings.value('api/ask device name'))
        self.access_check_box.setChecked(self.settings.value('api/access requests'))
        self.user_id.setText(self.settings.value('api/user id'))
        self.password.setText(self.settings.value('api/password'))
        self.installed_version = get_installed_version()
        # TODO: Left in for backwards compatibilty, remove eventually
        if not self.installed_version:
            self.installed_version = self.settings.value('api/download version')
        self.validate_available_version()
        self.set_urls()
        self.set_server_states()
        self.update_login_warning()
        self.load_devices()

    def save(self):
        """
        Save the configuration and update the server configuration if necessary
        """
        if self.settings.value('api/ip address') != self.address_edit.text():
            QtWidgets.QMessageBox.information(self, translate('OpenLP.RemoteTab', 'Restart Required'),
                                              translate('OpenLP.RemoteTab',
                                                        'This change will only take effect once OpenLP '
                                                        'has been restarted.'))
            self.settings_form.register_post_process('remotes_config_updated')
        self.settings.setValue('api/ip address', self.address_edit.text())
        self.settings.setValue('api/twelve hour', self.twelve_hour)
        self.settings.setValue('api/thumbnails', self.thumbnails)
        self.settings.setValue('api/authentication enabled', self.user_login_group_box.isChecked())
        self.settings.setValue('api/ask device name', self.ask_name_check_box.isChecked())
        self.settings.setValue('api/access requests', self.access_check_box.isChecked())
        if (self.user_id.text(), self.password.text()) != (self.settings.value('api/user id'),
                                                           self.settings.value('api/password')):
            # Who only knew the old password must not get in any more
            forget_all_devices()
            Registry().remove('authentication_token')
            Registry().register('authentication_token', token_hex())
        self.settings.setValue('api/user id', self.user_id.text())
        self.settings.setValue('api/password', self.password.text())

    def address_revert_button_clicked(self):
        self.address_edit.setText(self.settings.get_default_value('api/ip address'))

    def on_twelve_hour_check_box_changed(self, check_state):
        """
        Toggle the 12 hour check box.
        """
        self.twelve_hour = False
        # we have a set value convert to True/False
        if check_state == QtCore.Qt.CheckState.Checked:
            self.twelve_hour = True

    def on_thumbnails_check_box_changed(self, check_state):
        """
        Toggle the thumbnail check box.
        """
        self.thumbnails = False
        # we have a set value convert to True/False
        if check_state == QtCore.Qt.CheckState.Checked:
            self.thumbnails = True

    def on_check_for_updates_button_clicked(self):
        """
        Check for the latest version on the server
        """
        app = Registry().get('application')
        app.set_busy_cursor()
        app.process_events()
        version_info = download_version_info()
        app.process_events()
        if not version_info:
            Registry().get('main_window').error_message(
                translate('OpenLP.APITab', 'Error fetching version'),
                translate('OpenLP.APITab', 'There was a problem fetching the latest version of the remote')
            )
        else:
            self.available_version = version_info['latest']['version']
        app.process_events()
        app.set_normal_cursor()
        app.process_events()
        if self.can_enable_install_button():
            Registry().get('main_window').information_message(
                translate('OpenLP.APITab', 'New version available!'),
                translate('OpenLP.APITab', 'There\'s a new version of the web remote available.')
            )

    def on_install_button_clicked(self):
        """
        Download/install the web remote
        """
        app = Registry().get('application')
        progress = DownloadProgressDialog(self, app)
        progress.show()
        app.process_events()
        sleep(0.5)
        downloaded_version = download_and_install(progress)
        app.process_events()
        sleep(0.5)
        progress.close()
        app.process_events()
        self.installed_version = downloaded_version
        # TODO: Left in for backwards compatibilty for versions of the remote prior to 0.9.8, and versions
        #       of OpenLP prior to 2.9.5. We need to remove this eventually.
        self.settings.setValue('api/download version', downloaded_version)
