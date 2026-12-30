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
The form which adds the program of OBS Studio, with video and audio, as a network stream.
"""
from PySide6 import QtCore, QtWidgets
from PySide6.QtMultimedia import QMediaPlayer
from PySide6.QtMultimediaWidgets import QVideoWidget

from openlp.core.common import get_network_interfaces
from openlp.core.common.i18n import translate
from openlp.core.lib.ui import critical_error_message_box
from openlp.core.ui.media.streams import prepare_network_url

DEFAULT_PORT = 5004
# OBS has to send a key frame before the picture can be shown, so this takes a few seconds
TEST_DURATION = 15000


class ObsStreamForm(QtWidgets.QDialog):
    """
    Explains how to set up OBS, tests the stream and saves it.

    The virtual camera of OBS is not used because on Windows it is made with DirectShow, which Qt does not support, and
    because it has no sound. The FFmpeg output of OBS works everywhere and keeps video and audio together.
    """
    def __init__(self, parent, callback):
        """
        :param parent: The parent widget
        :param callback: The function which receives the stream
        """
        super().__init__(parent, QtCore.Qt.WindowType.WindowSystemMenuHint | QtCore.Qt.WindowType.WindowTitleHint |
                         QtCore.Qt.WindowType.WindowCloseButtonHint)
        self.callback = callback
        self.player = None
        self.test_timer = QtCore.QTimer(self)
        self.test_timer.setSingleShot(True)
        self.test_timer.setInterval(TEST_DURATION)
        self.test_timer.timeout.connect(self.on_test_timeout)
        self.setup_ui()
        self.update_addresses()

    def setup_ui(self):
        """
        Create the widgets
        """
        self.setObjectName('obs_stream_form')
        self.setWindowTitle(translate('MediaPlugin.ObsStreamForm', 'Video and audio from OBS Studio'))
        self.setMinimumWidth(620)
        layout = QtWidgets.QVBoxLayout(self)
        form_layout = QtWidgets.QFormLayout()
        self.name_edit = QtWidgets.QLineEdit('OBS Studio', self)
        form_layout.addRow(translate('MediaPlugin.ObsStreamForm', '&Name:'), self.name_edit)
        self.source_combo_box = QtWidgets.QComboBox(self)
        self.source_combo_box.addItem(translate('MediaPlugin.ObsStreamForm', 'On this computer'), '127.0.0.1')
        self.source_combo_box.addItem(translate('MediaPlugin.ObsStreamForm', 'On another computer of this network'),
                                      '0.0.0.0')
        form_layout.addRow(translate('MediaPlugin.ObsStreamForm', '&OBS is:'), self.source_combo_box)
        self.port_spin_box = QtWidgets.QSpinBox(self)
        self.port_spin_box.setRange(1024, 65535)
        self.port_spin_box.setValue(DEFAULT_PORT)
        form_layout.addRow(translate('MediaPlugin.ObsStreamForm', '&Port:'), self.port_spin_box)
        address_layout = QtWidgets.QHBoxLayout()
        self.address_edit = QtWidgets.QLineEdit(self)
        self.address_edit.setReadOnly(True)
        self.copy_button = QtWidgets.QPushButton(translate('MediaPlugin.ObsStreamForm', '&Copy'), self)
        address_layout.addWidget(self.address_edit)
        address_layout.addWidget(self.copy_button)
        form_layout.addRow(translate('MediaPlugin.ObsStreamForm', 'Address for OBS:'), address_layout)
        layout.addLayout(form_layout)
        self.help_label = QtWidgets.QLabel(translate(
            'MediaPlugin.ObsStreamForm',
            '<b>In OBS, only the first time:</b><ol>'
            '<li>Settings &gt; Output, then set the output mode to Advanced.</li>'
            '<li>Recording tab: set the type to Custom Output (FFmpeg) and the output type to Output to URL.</li>'
            '<li>Paste the address, and set the container format to mpegts.</li>'
            '<li>Set the video encoder to libx264 with keyframe interval 30, and the audio encoder to aac.</li>'
            '<li>Video encoder settings: tune=zerolatency preset=veryfast</li></ol>'
            '<b>Every time:</b> press Start Recording in OBS. If words and lips do not match, change the Sync Offset '
            'in the Advanced Audio Properties of OBS.'), self)
        self.help_label.setWordWrap(True)
        layout.addWidget(self.help_label)
        self.video_widget = QVideoWidget(self)
        self.video_widget.setMinimumHeight(200)
        self.video_widget.hide()
        layout.addWidget(self.video_widget, 1)
        self.status_label = QtWidgets.QLabel(self)
        self.status_label.setWordWrap(True)
        layout.addWidget(self.status_label)
        self.button_box = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.StandardButton.Save |
                                                     QtWidgets.QDialogButtonBox.StandardButton.Close, self)
        self.test_button = self.button_box.addButton(translate('MediaPlugin.ObsStreamForm', '&Test'),
                                                     QtWidgets.QDialogButtonBox.ButtonRole.ActionRole)
        layout.addWidget(self.button_box)
        self.source_combo_box.currentIndexChanged.connect(self.update_addresses)
        self.port_spin_box.valueChanged.connect(self.update_addresses)
        self.copy_button.clicked.connect(self.on_copy_clicked)
        self.test_button.clicked.connect(self.on_test_clicked)
        self.button_box.accepted.connect(self.accept)
        self.button_box.rejected.connect(self.reject)

    @property
    def stream_url(self):
        """The address OpenLP listens to"""
        return f'udp://{self.source_combo_box.currentData()}:{self.port_spin_box.value()}'

    def update_addresses(self):
        """
        Show the address to use in OBS
        """
        host = '127.0.0.1'
        if self.source_combo_box.currentData() != host:
            host = next((interface['ip'] for interface in get_network_interfaces().values()
                         if not interface['ip'].startswith('127.')), host)
        self.address_edit.setText(f'udp://{host}:{self.port_spin_box.value()}?pkt_size=1316')
        self.stop_test()
        self.status_label.clear()

    def on_copy_clicked(self):
        """
        Copy the address for OBS
        """
        QtWidgets.QApplication.clipboard().setText(self.address_edit.text())
        self.status_label.setText(translate('MediaPlugin.ObsStreamForm', 'Address copied.'))

    def on_test_clicked(self):
        """
        Receive the stream without sound, to see if it is there
        """
        self.stop_test()
        self.player = QMediaPlayer(self)
        self.player.setVideoOutput(self.video_widget)
        self.player.mediaStatusChanged.connect(self.on_status_changed)
        self.player.errorOccurred.connect(self.on_error)
        self.player.setSource(prepare_network_url(self.stream_url))
        self.player.play()
        self.test_timer.start()
        self.status_label.setText(translate('MediaPlugin.ObsStreamForm', 'Waiting for OBS...'))

    def on_status_changed(self, status):
        """
        The stream has been recognised
        """
        # Closing the player changes its status too
        if not self.player or status not in (QMediaPlayer.MediaStatus.LoadedMedia,
                                             QMediaPlayer.MediaStatus.BufferedMedia):
            return
        self.test_timer.stop()
        if not self.player.hasVideo():
            message = translate('MediaPlugin.ObsStreamForm', 'Only audio is arriving. Check the video encoder in OBS.')
        elif not self.player.hasAudio():
            message = translate('MediaPlugin.ObsStreamForm', 'Only video is arriving. Check the audio encoder in OBS.')
        else:
            message = translate('MediaPlugin.ObsStreamForm', 'Video and audio are arriving.')
        self.video_widget.setVisible(self.player.hasVideo())
        self.status_label.setText(message)

    def on_error(self, error, message):
        """
        Nothing arrived yet: keep trying until the time is over
        """
        if self.test_timer.isActive():
            QtCore.QTimer.singleShot(500, self, self.on_try_again)
        elif self.player:
            self.stop_test()
            self.status_label.setText(translate('MediaPlugin.ObsStreamForm', 'OBS has stopped sending.'))

    def on_try_again(self):
        """
        Open the address again
        """
        if self.player and self.test_timer.isActive():
            self.player.setSource(QtCore.QUrl())
            self.player.setSource(prepare_network_url(self.stream_url))
            self.player.play()

    def on_test_timeout(self):
        """
        Nothing has arrived
        """
        self.stop_test()
        self.status_label.setText(translate(
            'MediaPlugin.ObsStreamForm', 'Nothing is arriving. Check that OBS is recording and that the address is the '
            'same. With another computer, also check the firewall of this one.'))

    def stop_test(self):
        """
        Close the stream, as only one program at a time can use the port
        """
        self.test_timer.stop()
        self.video_widget.hide()
        if self.player:
            player, self.player = self.player, None
            player.stop()
            player.setVideoOutput(None)
            player.setSource(QtCore.QUrl())
            player.deleteLater()

    def accept(self):
        """
        Save the stream
        """
        name = self.name_edit.text().strip().replace('&&', '&')
        if not name:
            critical_error_message_box(message=translate('MediaPlugin.StreamSelector', 'A Stream name is needed.'),
                                       parent=self)
            return
        self.stop_test()
        self.callback(f'networkstream:{name}&&{self.stream_url}&&')
        super().accept()

    def reject(self):
        """
        Close the form
        """
        self.stop_test()
        super().reject()
