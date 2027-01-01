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
The :mod:`~openlp.core.api.devicelist` module contains the list of the devices which are remembered, where the user
renames them, takes their access away and gives it back, or removes them.
"""
from PySide6 import QtCore, QtGui, QtWidgets

from openlp.core.api.devices import forget_device, get_devices, rename_device, set_suspended
from openlp.core.api.presence import presence
from openlp.core.common.i18n import translate
from openlp.core.common.registry import Registry

ID = QtCore.Qt.ItemDataRole.UserRole


class DeviceList(QtWidgets.QWidget):
    """
    The devices, who is connected now, and what can be done with them
    """
    def __init__(self, parent=None):
        """
        Create the widgets
        """
        super().__init__(parent)
        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.label = QtWidgets.QLabel(self)
        self.label.setWordWrap(True)
        layout.addWidget(self.label)
        self.tree = QtWidgets.QTreeWidget(self)
        self.tree.setObjectName('devices_list')
        self.tree.setRootIsDecorated(False)
        self.tree.setColumnCount(3)
        self.tree.setMinimumHeight(110)
        self.tree.setSelectionMode(QtWidgets.QAbstractItemView.SelectionMode.ExtendedSelection)
        self.tree.setEditTriggers(QtWidgets.QAbstractItemView.EditTrigger.NoEditTriggers)
        layout.addWidget(self.tree, 1)
        self.online_label = QtWidgets.QLabel(self)
        self.online_label.setObjectName('online_label')
        self.online_label.setTextFormat(QtCore.Qt.TextFormat.PlainText)
        self.online_label.setWordWrap(True)
        layout.addWidget(self.online_label)
        button_layout = QtWidgets.QHBoxLayout()
        self.rename_button = QtWidgets.QPushButton(self)
        self.suspend_button = QtWidgets.QPushButton(self)
        self.remove_button = QtWidgets.QPushButton(self)
        for button in (self.rename_button, self.suspend_button, self.remove_button):
            button.setAutoDefault(False)
            button_layout.addWidget(button)
        button_layout.addStretch()
        layout.addLayout(button_layout)
        self.online_timer = QtCore.QTimer(self)
        self.online_timer.setInterval(1000)
        self.online_timer.timeout.connect(self.show_online)
        self.tree.itemSelectionChanged.connect(self.update_buttons)
        self.tree.itemChanged.connect(self.on_renamed)
        self.rename_button.clicked.connect(lambda: self.tree.editItem(self.tree.selectedItems()[0], 0))
        self.suspend_button.clicked.connect(self.on_suspend_clicked)
        self.remove_button.clicked.connect(self.on_remove_clicked)
        self.retranslate_ui()

    def retranslate_ui(self):
        """
        Set the texts
        """
        self.tree.setHeaderLabels([translate('OpenLP.APITab', 'Device'), translate('OpenLP.APITab', 'Last used'),
                                   translate('OpenLP.APITab', 'Now')])
        self.rename_button.setText(translate('OpenLP.APITab', 'Rename'))
        self.remove_button.setText(translate('OpenLP.APITab', 'Remove'))
        self.remove_button.setToolTip(translate('OpenLP.APITab', 'The device has to log in again.'))
        self.suspend_button.setToolTip(translate(
            'OpenLP.APITab', 'A suspended device stays in the list, but it can control nothing until you allow it '
            'again. Whoever knows the password could log in from another browser: change it, too, if that matters.'))
        self.update_buttons()

    def load(self):
        """
        Show the devices which do not have to log in
        """
        selected = set(self.get_selected())
        self.tree.blockSignals(True)
        self.tree.clear()
        for device in get_devices():
            used = QtCore.QDateTime.fromSecsSinceEpoch(device['used'])
            item = QtWidgets.QTreeWidgetItem([device['name'], QtCore.QLocale().toString(
                used, QtCore.QLocale.FormatType.ShortFormat)])
            item.setData(0, ID, device['id'])
            item.setData(2, ID, device.get('suspended') is True)
            item.setFlags(item.flags() | QtCore.Qt.ItemFlag.ItemIsEditable)
            self.tree.addTopLevelItem(item)
            item.setSelected(device['id'] in selected)
        self.tree.resizeColumnToContents(0)
        self.tree.resizeColumnToContents(1)
        self.tree.blockSignals(False)
        has_devices = self.tree.topLevelItemCount() > 0
        for widget in (self.tree, self.rename_button, self.suspend_button, self.remove_button):
            widget.setVisible(has_devices)
        self.label.setText(
            translate('OpenLP.APITab', 'They open the web remote without a password. Changing the password removes '
                      'them all.') if has_devices else
            translate('OpenLP.APITab', 'None. Choose "Remember this device" when you log in on a phone or a tablet.'))
        self.update_buttons()
        self.show_online()

    def get_items(self):
        """
        Get all the lines
        """
        return [self.tree.topLevelItem(row) for row in range(self.tree.topLevelItemCount())]

    def get_selected(self):
        """
        Get the ids of the selected devices
        """
        return [item.data(0, ID) for item in self.tree.selectedItems()]

    def show_online(self):
        """
        Show who is connected now. While the window is open somebody new could have been let in, or a suspended device
        which has asked for it.
        """
        if self.tree.state() != QtWidgets.QAbstractItemView.State.EditingState and \
                {(device['id'], device.get('suspended') is True) for device in get_devices()} != \
                {(item.data(0, ID), item.data(2, ID)) for item in self.get_items()}:
            self.load()
            return
        visitors = presence.get_visitors()
        online = {visitor.device_id for visitor in visitors if visitor.device_id}
        known = set()
        self.tree.blockSignals(True)
        for item in self.get_items():
            known.add(item.data(0, ID))
            is_suspended = item.data(2, ID)
            text = '\u25cf ' + translate('OpenLP.APITab', 'Connected') if item.data(0, ID) in online else ''
            if is_suspended:
                text = '\u25cf ' + translate('OpenLP.APITab', 'Suspended')
            if item.text(2) != text:
                item.setText(2, text)
                item.setForeground(2, QtGui.QBrush(QtGui.QColor('#c2410c' if is_suspended else '#1f8a4c')))
        self.tree.blockSignals(False)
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

    def update_buttons(self):
        """
        Only what is possible can be clicked
        """
        items = self.tree.selectedItems()
        self.rename_button.setEnabled(len(items) == 1)
        self.remove_button.setEnabled(bool(items))
        self.suspend_button.setEnabled(bool(items))
        self.suspend_button.setText(translate('OpenLP.APITab', 'Allow Again') if self.are_suspended() else
                                    translate('OpenLP.APITab', 'Suspend'))

    def are_suspended(self):
        """
        Have all the selected devices lost their access?
        """
        items = self.tree.selectedItems()
        return bool(items) and all(item.data(2, ID) for item in items)

    def on_renamed(self, item, column):
        """
        The user has typed another name for a device
        """
        if column == 0:
            rename_device(item.data(0, ID), item.text(0))
            # The editor is still open now
            QtCore.QTimer.singleShot(0, self.load)

    def on_suspend_clicked(self):
        """
        Take the access from the selected devices, or give it back. This is done at once.
        """
        is_suspended = not self.are_suspended()
        for device_id in self.get_selected():
            set_suspended(device_id, is_suspended)
            if is_suspended:
                Registry().execute('device_suspended', device_id)
        self.load()

    def on_remove_clicked(self):
        """
        The selected devices have to log in again. This is done at once, as it is urgent when a phone has been lost.
        """
        for device_id in self.get_selected():
            forget_device(device_id)
            Registry().execute('device_suspended', device_id)
        self.load()


class DevicesForm(QtWidgets.QDialog):
    """
    The same list in a window of its own, for who is presenting from a device
    """
    def __init__(self, parent=None):
        """
        Create the window
        """
        super().__init__(parent, QtCore.Qt.WindowType.WindowSystemMenuHint | QtCore.Qt.WindowType.WindowTitleHint |
                         QtCore.Qt.WindowType.WindowCloseButtonHint)
        self.setWindowTitle(translate('OpenLP.APITab', 'Devices and Access'))
        layout = QtWidgets.QVBoxLayout(self)
        self.device_list = DeviceList(self)
        layout.addWidget(self.device_list)
        self.button_box = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.StandardButton.Close, self)
        self.button_box.rejected.connect(self.reject)
        layout.addWidget(self.button_box)
        self.resize(560, 360)
        self.device_list.load()
