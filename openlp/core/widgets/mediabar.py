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
The bar with the controls for the videos which are inside of a presentation. They are played by the other program.
"""
from PySide6 import QtCore, QtWidgets

from openlp.core.common.i18n import translate
from openlp.core.ui.icons import UiIcons


def format_time(milliseconds):
    """
    Get a text such as 1:05

    :param milliseconds: The time
    """
    minutes, seconds = divmod(int(milliseconds) // 1000, 60)
    hours, minutes = divmod(minutes, 60)
    return f'{hours}:{minutes:02d}:{seconds:02d}' if hours else f'{minutes}:{seconds:02d}'


class MediaBar(QtWidgets.QWidget):
    """
    Controls the video of the slide which is live. It is hidden when there is none.
    """
    # "play", "pause", "stop", "back" or "forward"
    requested = QtCore.Signal(str)

    def __init__(self, parent=None):
        """
        Create the bar
        """
        super().__init__(parent)
        self.setObjectName('media_bar')
        self.is_playing = False
        self.setSizePolicy(QtWidgets.QSizePolicy.Policy.Preferred, QtWidgets.QSizePolicy.Policy.Maximum)
        layout = QtWidgets.QHBoxLayout(self)
        layout.setContentsMargins(4, 2, 4, 2)
        layout.setSpacing(4)
        self.play_button = self._add_button(UiIcons().play, '', lambda: 'pause' if self.is_playing else 'play')
        self._add_button(UiIcons().stop, translate('OpenLP.MediaBar', 'Stop the video, and go back to its start'),
                         lambda: 'stop')
        self._add_button(UiIcons().skip_back, translate('OpenLP.MediaBar', '10 seconds back'), lambda: 'back')
        self._add_button(UiIcons().skip_forward, translate('OpenLP.MediaBar', '10 seconds forward'), lambda: 'forward')
        self.progress = QtWidgets.QProgressBar(self)
        self.progress.setTextVisible(False)
        self.progress.setMaximumHeight(8)
        self.progress.setAccessibleName(translate('OpenLP.MediaBar', 'Position in the video'))
        layout.addWidget(self.progress, 1)
        self.time_label = QtWidgets.QLabel(self)
        layout.addWidget(self.time_label)
        self.hide()

    def _add_button(self, icon, text, get_action):
        """
        Add a button

        :param icon: The icon
        :param text: What it does
        :param get_action: A function which tells the action
        """
        button = QtWidgets.QToolButton(self)
        button.setIcon(icon)
        button.setIconSize(QtCore.QSize(24, 24))
        button.setAutoRaise(True)
        button.setToolTip(text)
        button.setAccessibleName(text)
        # The keys keep changing the slides
        button.setFocusPolicy(QtCore.Qt.FocusPolicy.NoFocus)
        button.clicked.connect(lambda: self.requested.emit(get_action()))
        self.layout().addWidget(button)
        return button

    def set_status(self, status):
        """
        Show what the video does

        :param status: A dictionary with is_playing, is_sound, position and length, or None if there is no video
        """
        self.setVisible(status is not None)
        if status is None:
            return
        self.is_playing = status['is_playing']
        self.play_button.setIcon(UiIcons().pause if self.is_playing else UiIcons().play)
        text = translate('OpenLP.MediaBar', 'Pause the video') if self.is_playing else \
            translate('OpenLP.MediaBar', 'Play the video')
        self.play_button.setToolTip(text)
        self.play_button.setAccessibleName(text)
        self.progress.setRange(0, max(1, status['length']))
        self.progress.setValue(status['position'])
        self.time_label.setText(f'{format_time(status["position"])} / {format_time(status["length"])}')
