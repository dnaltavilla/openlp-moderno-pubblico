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
The bar of the presentation which is live: where it is, and the button which ends it.
"""
from PySide6 import QtCore, QtWidgets

from openlp.core.common.i18n import translate
from openlp.core.ui.icons import UiIcons


class ShowBar(QtWidgets.QFrame):
    """
    Tells which slide and which animation the audience sees, and ends the presentation or goes on with it. It is hidden
    when no presentation is live.
    """
    stop_requested = QtCore.Signal()
    resume_requested = QtCore.Signal()
    restart_requested = QtCore.Signal()
    close_requested = QtCore.Signal()
    mute_requested = QtCore.Signal(bool)

    def __init__(self, parent=None):
        """
        Create the bar
        """
        super().__init__(parent)
        self.setObjectName('show_bar')
        self.setSizePolicy(QtWidgets.QSizePolicy.Policy.Preferred, QtWidgets.QSizePolicy.Policy.Preferred)
        layout = QtWidgets.QGridLayout(self)
        layout.setContentsMargins(8, 4, 8, 4)
        self.label = QtWidgets.QLabel(self)
        self.label.setWordWrap(True)
        layout.addWidget(self.label, 0, 0)
        self.progress_bar = QtWidgets.QProgressBar(self)
        self.progress_bar.setRange(0, 0)
        self.progress_bar.setTextVisible(False)
        self.progress_bar.setMaximumHeight(8)
        layout.addWidget(self.progress_bar, 1, 0)
        self.mute_button = self._add_button(
            UiIcons().sound_off, translate('OpenLP.ShowBar', 'Mute'),
            translate('OpenLP.ShowBar', 'Switch off the sound of the presentation, which goes on'), None)
        self.mute_button.setCheckable(True)
        self.mute_button.clicked.connect(self.mute_requested)
        self.stop_button = self._add_button(
            UiIcons().stop, translate('OpenLP.ShowBar', 'Stop'),
            translate('OpenLP.ShowBar', 'End the presentation. It stays here and can be started again.'),
            self.stop_requested)
        self.resume_button = self._add_button(
            UiIcons().play, translate('OpenLP.ShowBar', 'Resume'),
            translate('OpenLP.ShowBar', 'Go on at the slide where it was stopped'), self.resume_requested)
        self.restart_button = self._add_button(
            UiIcons().loop, translate('OpenLP.ShowBar', 'From the start'),
            translate('OpenLP.ShowBar', 'Start again with the first slide'), self.restart_requested)
        self.close_button = self._add_button(
            UiIcons().close, translate('OpenLP.ShowBar', 'Close'),
            translate('OpenLP.ShowBar', 'End the presentation and close its file'), self.close_requested)
        button_layout = QtWidgets.QHBoxLayout()
        button_layout.setSpacing(4)
        self.buttons = (self.mute_button, self.stop_button, self.resume_button, self.restart_button, self.close_button)
        for button in self.buttons:
            button_layout.addWidget(button)
        layout.addLayout(button_layout, 2, 0)
        self.hide()

    def _add_button(self, icon, text, tooltip, signal):
        """
        Add a button

        :param icon: The icon
        :param text: The text
        :param tooltip: What it does
        :param signal: The signal which it sends, or None
        """
        button = QtWidgets.QPushButton(icon, text, self)
        button.setToolTip(tooltip)
        # The keys keep changing the slides
        button.setFocusPolicy(QtCore.Qt.FocusPolicy.NoFocus)
        if signal:
            button.clicked.connect(lambda: signal.emit())
        return button

    def set_loading(self, title):
        """
        The other program is still opening the file

        :param title: The title of the presentation
        """
        self.label.setText(translate('OpenLP.ShowBar', 'Loading {title}...').format(title=title))
        for button in self.buttons:
            button.hide()
        self.progress_bar.show()
        self.show()

    def set_state(self, slide, count, steps=None, is_stopped=False, is_muted=None):
        """
        Show where the presentation is

        :param slide: The number of the slide, starting at 1
        :param count: How many slides there are. Without any there is no presentation.
        :param steps: A dictionary with done and total for the animations of the slide, or None
        :param is_stopped: It has been ended, and can go on
        :param is_muted: Whether it is not heard, or None if this can not be changed
        """
        self.setVisible(count > 0)
        if count < 1:
            return
        if is_stopped:
            text = translate('OpenLP.ShowBar', 'Stopped at slide {number} of {count}')
        elif steps:
            text = translate('OpenLP.ShowBar', 'Slide {number} of {count} \u2013 animation {done} of {total}')
        else:
            text = translate('OpenLP.ShowBar', 'Slide {number} of {count}')
        self.label.setText(text.format(number=slide, count=count, **(steps or {'done': 0, 'total': 0})))
        self.progress_bar.hide()
        self.mute_button.setVisible(is_muted is not None)
        self.mute_button.setChecked(bool(is_muted))
        self.close_button.show()
        self.stop_button.setVisible(not is_stopped)
        self.resume_button.setVisible(is_stopped)
        self.restart_button.setVisible(is_stopped)
