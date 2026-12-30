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
The form which adds an NDI source of the local network
"""
from PySide6 import QtCore, QtWidgets

from openlp.core.common.i18n import translate
from openlp.core.lib import ndi
from openlp.core.threading import is_thread_finished, run_thread
from openlp.core.ui.icons import UiIcons


class NdiStreamForm(QtWidgets.QDialog):
    """
    Lists the sources and saves the selected one
    """
    def __init__(self, parent, callback):
        """
        :param parent: The parent widget
        :param callback: The function which receives the stream
        """
        super().__init__(parent, QtCore.Qt.WindowType.WindowSystemMenuHint | QtCore.Qt.WindowType.WindowTitleHint |
                         QtCore.Qt.WindowType.WindowCloseButtonHint)
        self.callback = callback
        self.worker = None
        self.setup_ui()
        self.search()

    def setup_ui(self):
        """
        Create the widgets
        """
        self.setObjectName('ndi_stream_form')
        self.setWindowTitle(translate('MediaPlugin.NdiStreamForm', 'NDI Source'))
        self.setMinimumSize(480, 340)
        layout = QtWidgets.QVBoxLayout(self)
        self.source_list = QtWidgets.QListWidget(self)
        self.source_list.setAccessibleName(translate('MediaPlugin.NdiStreamForm', 'Sources'))
        layout.addWidget(self.source_list)
        self.status_label = QtWidgets.QLabel(self)
        self.status_label.setWordWrap(True)
        layout.addWidget(self.status_label)
        form_layout = QtWidgets.QFormLayout()
        self.name_edit = QtWidgets.QLineEdit(self)
        form_layout.addRow(translate('MediaPlugin.NdiStreamForm', '&Name:'), self.name_edit)
        layout.addLayout(form_layout)
        self.button_box = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.StandardButton.Save |
                                                     QtWidgets.QDialogButtonBox.StandardButton.Close, self)
        self.save_button = self.button_box.button(QtWidgets.QDialogButtonBox.StandardButton.Save)
        self.search_button = self.button_box.addButton(translate('MediaPlugin.NdiStreamForm', 'Search &Again'),
                                                       QtWidgets.QDialogButtonBox.ButtonRole.ActionRole)
        self.search_button.setIcon(UiIcons().search)
        layout.addWidget(self.button_box)
        self.search_button.clicked.connect(self.search)
        self.source_list.currentTextChanged.connect(self.on_source_changed)
        self.source_list.itemDoubleClicked.connect(self.accept)
        self.button_box.accepted.connect(self.accept)
        self.button_box.rejected.connect(self.reject)
        self.on_source_changed('')

    def search(self):
        """
        Look for the sources
        """
        if self.worker or not is_thread_finished('ndi_finder'):
            return
        if not ndi.load_library():
            self.search_button.setEnabled(False)
            self.status_label.setText(translate(
                'MediaPlugin.NdiStreamForm', 'NDI cannot be used on this computer: {error}').format(
                    error=ndi.get_error()))
            return
        self.search_button.setEnabled(False)
        self.status_label.setText(translate('MediaPlugin.NdiStreamForm', 'Searching the network...'))
        self.worker = ndi.FindSourcesWorker()
        run_thread(self.worker, 'ndi_finder', queued_connections=[(self.worker.found, self.on_found)])

    @QtCore.Slot(list)
    def on_found(self, names):
        """
        Show the sources
        """
        self.worker = None
        self.search_button.setEnabled(True)
        selected = self.source_list.currentItem().text() if self.source_list.currentItem() else ''
        self.source_list.clear()
        self.source_list.addItems(names)
        if names:
            self.source_list.setCurrentRow(names.index(selected) if selected in names else 0)
        self.status_label.setText('' if names else translate(
            'MediaPlugin.NdiStreamForm', 'There are no sources. OBS needs the DistroAV plugin to send NDI. The '
            'computers have to be in the same network, and the firewall has to allow OpenLP.'))

    def on_source_changed(self, name):
        """
        Another source was selected
        """
        self.save_button.setEnabled(bool(name))
        self.name_edit.setText(name)

    def accept(self):
        """
        Save the source
        """
        item = self.source_list.currentItem()
        if not item:
            return
        name = self.name_edit.text().strip().replace('&&', '&') or item.text()
        self.callback(f'networkstream:{name}&&{ndi.create_url(item.text())}&&')
        super().accept()
