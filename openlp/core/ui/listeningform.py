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
The :mod:`~openlp.core.ui.listeningform` module contains the window which listens and suggests what to show. The plugins
decide what to look for with a :class:`CandidateFinder`.
"""
import logging
import queue
import time
from dataclasses import dataclass, replace
from typing import Any

from PySide6 import QtCore, QtMultimedia, QtWidgets

from openlp.core.common.i18n import LanguageManager, translate
from openlp.core.common.mixins import RegistryProperties
from openlp.core.common.registry import Registry
from openlp.core.lib import singing, speech
from openlp.core.lib.serviceitem import ItemCapabilities
from openlp.core.threading import is_thread_finished, run_thread
from openlp.core.ui.icons import UiIcons
from openlp.core.widgets.docks import DockTitle
from openlp.core.widgets.fitting import FittingButton, FittingLayout, WrappingCheckBox
from openlp.core.widgets.optionspanel import OptionsPanel
from openlp.core.widgets.wheelguard import WheelGuard

log = logging.getLogger(__name__)

# Candidates which are less certain are only listed
MIN_CONFIDENCE = 0.6
# How certain a sentence is which was only understood the second time
SECOND_CONFIDENCE = 0.85
MAX_CANDIDATES = 50
# A sentence can continue the previous one if there were not more than these seconds between them
MAX_SILENCE = 8
# How long to wait until no more devices are connected or removed, in milliseconds
DEVICES_TIME = 500
# To read the inputs makes Windows tell that they have changed. For this time, in seconds, it can be only an echo.
ECHO_TIME = 3


@dataclass(frozen=True)
class Candidate(object):
    """
    Something which could be shown
    """
    # What makes it different from the others
    key: Any
    # What the user reads and can correct
    text: str
    # The beginning of the content
    detail: str
    # What the library needs to create the item
    item_id: Any
    confidence: float = 1.0


class CandidateFinder(object):
    """
    Finds what to show. This is implemented by the plugins.
    """
    # The media item which creates the service items
    media_item = None
    title = ''
    # What to say when there is nothing to look for, e.g. because no Bible is installed
    unavailable_message = ''
    # The languages in which it can look for something, or None for all of them
    languages = None
    # The one which is spoken
    language = None
    # Whether what is found is a part of something larger, like a verse of a chapter
    has_context = False
    # Whether it also recognises what is read, and not only what is named, and whether the user wants it
    can_read = False
    is_reading = False
    # Whether what it finds can also be sung, see find_sung
    can_sing = False

    def prepare(self):
        """
        Called before listening

        :return: Whether there is something to look for
        """
        return True

    def get_phrases(self):
        """
        Get the only phrases to listen for when a sentence is heard a second time, or nothing to never do it
        """
        return ()

    def is_second_needed(self, text):
        """
        Decide whether to listen a second time to a sentence. This is called in the thread of the recognition.

        :param text: What was understood the first time
        """
        return False

    def choose_text(self, text, second_text):
        """
        Choose what to believe when a sentence was heard twice
        """
        return text

    def find(self, text, previous_text):
        """
        Find candidates in what was heard

        :param text: The last sentence
        :param previous_text: The sentence before, when it was just said
        :return: A list of Candidate, the best one first
        """
        raise NotImplementedError

    def find_sung(self, text):
        """
        Find candidates in what was heard in the last seconds, while somebody sings. The same words come more than once.

        :param text: The words. Some of them were understood badly.
        :return: A list of Candidate, the best one first
        """
        raise NotImplementedError

    def find_written(self, text):
        """
        Find candidates in a line which was read from a picture

        :param text: The line
        :return: A list of Candidate, the best one first
        """
        raise NotImplementedError

    def search(self, text):
        """
        Find candidates from the text corrected by the user
        """
        raise NotImplementedError

    def create_item(self, candidate, has_context=False):
        """
        Create the service item of a candidate

        :param candidate: The candidate
        :param has_context: Create everything the candidate is a part of
        :return: The service item or None, and the index of the slide which was found
        """
        item = self.media_item.create_item_from_id(candidate.item_id)
        return (self.media_item.build_service_item(item) if item else None), 0

    def get_context_key(self, candidate):
        """
        Get what tells whether two candidates are parts of the same thing
        """
        return None

    def replaces(self, new, old):
        """
        Check if a candidate completes an earlier one, which is then not needed any more
        """
        return new.key == old.key


class ListeningForm(QtWidgets.QWidget, RegistryProperties):
    """
    Listens and suggests. Nothing here changes what the audience sees, except the "Go Live" button.
    """
    def __init__(self, parent, finder):
        """
        :param parent: The parent widget
        :param CandidateFinder finder: Finds what to show
        """
        super().__init__(parent)
        self.finder = finder
        self.candidates = []
        self.microphone = None
        self.worker = None
        self.download_worker = None
        self.is_paused = False
        self.previous_text = ''
        self.previous_time = 0
        # What was sent to the controllers the last time
        self.shown_items = {}
        # The candidates which were added to the service without a click, with their items
        self.added_items = []
        self.setup_ui()
        self.media_devices = QtMultimedia.QMediaDevices(self)
        # A device which is pulled out is told many times, and every look at the devices takes a while
        self.devices_timer = QtCore.QTimer(self, singleShot=True)
        self.devices_timer.timeout.connect(self.load_devices)
        # When they were read, and whether that was to be sure after an echo
        self.devices_time = 0
        self.is_last_look = False
        self.media_devices.audioInputsChanged.connect(self.on_devices_changed)
        self.load_devices()
        self.update_state()

    def setup_ui(self):
        """
        Create the widgets
        """
        self.setObjectName('listening_form')
        self.setWindowTitle(self.finder.title)
        # The panel can be narrow and low. The controls take more lines then, what does not fit is scrolled, and the
        # buttons for what was found are always there.
        outer_layout = QtWidgets.QVBoxLayout(self)
        outer_layout.setContentsMargins(0, 0, 0, 0)
        outer_layout.setSpacing(0)
        self.scroll_area = QtWidgets.QScrollArea(self)
        self.scroll_area.setWidgetResizable(True)
        self.scroll_area.setFrameShape(QtWidgets.QFrame.Shape.NoFrame)
        self.scroll_area.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        content = QtWidgets.QWidget(self.scroll_area)
        self.scroll_area.setWidget(content)
        outer_layout.addWidget(self.scroll_area, 1)
        layout = QtWidgets.QVBoxLayout(content)
        self.device_combo_box = QtWidgets.QComboBox(self)
        self.device_combo_box.setSizeAdjustPolicy(
            QtWidgets.QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.device_combo_box.setMinimumContentsLength(8)
        # A mixer has many channels, and the voice is only on one or two of them
        self.channel_combo_boxes = [QtWidgets.QComboBox(self), QtWidgets.QComboBox(self)]
        self.channel_count = 0
        self.language_combo_box = QtWidgets.QComboBox(self)
        for code, name in speech.LANGUAGES.items():
            if self.finder.languages is None or code in self.finder.languages:
                self.language_combo_box.addItem(name, code)
        language = self.settings.value('core/listening language') or LanguageManager.get_language()
        index = self.language_combo_box.findData(language.lower()[:2])
        self.language_combo_box.setCurrentIndex(index if index >= 0 else self.language_combo_box.findData('en'))
        self.finder.language = self.language
        # The names of the devices are long, and they can be read in the open list
        for combo_box in (self.device_combo_box, self.language_combo_box, *self.channel_combo_boxes):
            combo_box.setMinimumWidth(80)
        button_layout = FittingLayout()
        self.start_button = FittingButton(UiIcons().play, translate('OpenLP.ListeningForm', '&Start'), self)
        self.pause_button = FittingButton(UiIcons().pause, translate('OpenLP.ListeningForm', '&Pause'), self)
        self.stop_button = FittingButton(UiIcons().stop, translate('OpenLP.ListeningForm', 'S&top'), self)
        self.download_button = FittingButton(UiIcons().download, '', self)
        # What is chosen once is not among what is used all the time
        self.options_button = FittingButton(UiIcons().settings, translate('OpenLP.ListeningForm', '&Options'), self)
        for button in (self.start_button, self.pause_button, self.stop_button, self.options_button):
            button_layout.addWidget(button)
        layout.addLayout(button_layout)
        layout.addWidget(self.download_button)
        self.status_label = QtWidgets.QLabel(self)
        self.status_label.setObjectName('status_label')
        self.status_label.setWordWrap(True)
        layout.addWidget(self.status_label)
        self.input_label = DockTitle('', self)
        self.input_label.setObjectName('input_label')
        self.input_label.setEnabled(False)
        layout.addWidget(self.input_label)
        self.level_bar = QtWidgets.QProgressBar(self)
        self.level_bar.setTextVisible(False)
        self.level_bar.setMaximumHeight(8)
        self.level_bar.setAccessibleName(translate('OpenLP.ListeningForm', 'Volume of the input'))
        layout.addWidget(self.level_bar)
        self.heard_label = QtWidgets.QLabel(self)
        self.heard_label.setWordWrap(True)
        self.heard_label.setMinimumHeight(24)
        self.heard_label.setAlignment(QtCore.Qt.AlignmentFlag.AlignTop)
        layout.addWidget(self.heard_label)
        self.candidate_list = QtWidgets.QListWidget(self)
        self.candidate_list.setWordWrap(True)
        self.candidate_list.setMinimumHeight(64)
        self.candidate_list.setAccessibleName(translate('OpenLP.ListeningForm', 'Found'))
        layout.addWidget(self.candidate_list, 1)
        self.correction_edit = QtWidgets.QLineEdit(self)
        self.correction_edit.setPlaceholderText(translate('OpenLP.ListeningForm', 'Correct or type, then press Enter'))
        self.correction_edit.setAccessibleName(translate('OpenLP.ListeningForm', 'Correction'))
        layout.addWidget(self.correction_edit)
        self.prepare_check_box = WrappingCheckBox(
            translate('OpenLP.ListeningForm', 'P&repare what is found automatically'), self)
        self.prepare_check_box.setToolTip(translate(
            'OpenLP.ListeningForm', 'The audience never sees it before you decide it. When the screen of the audience '
            'is hidden, it is made ready in Live. When it is showing something, it is made ready in the preview.'))
        self.prepare_check_box.setChecked(self.settings.value('core/listening prepare'))
        self.add_check_box = WrappingCheckBox(
            translate('OpenLP.ListeningForm', 'While Live is on, also add it to the &service'), self)
        self.add_check_box.setToolTip(translate(
            'OpenLP.ListeningForm', 'It is added at the end of the service. The same passage is not added twice.'))
        self.add_check_box.setChecked(self.settings.value('core/listening add to service'))
        self.add_check_box.setEnabled(self.prepare_check_box.isChecked())
        self.context_check_box = WrappingCheckBox(
            translate('OpenLP.ListeningForm', 'Open the &whole chapter'), self)
        self.context_check_box.setToolTip(translate(
            'OpenLP.ListeningForm', 'The chapter opens at the verse which was said, so you can go on to the next ones. '
            'Otherwise only the verses which were said are taken.'))
        self.context_check_box.setChecked(self.settings.value('core/listening whole chapter'))
        self.context_check_box.setVisible(self.finder.has_context)
        self.read_check_box = WrappingCheckBox(
            translate('OpenLP.ListeningForm', 'Recognise &verses by their text'), self)
        self.read_check_box.setToolTip(translate(
            'OpenLP.ListeningForm', 'Finds a verse which is read or quoted without its reference. It is searched in '
            'all the installed Bibles of the language which is spoken, and shown from the selected one.'))
        self.read_check_box.setChecked(self.settings.value('core/listening verse text'))
        self.read_check_box.setVisible(self.finder.can_read)
        self.finder.is_reading = self.finder.can_read and self.read_check_box.isChecked()
        self.options_button.setObjectName('options_button')
        self.options_panel = OptionsPanel(self.options_button, content)
        layout.insertWidget(1, self.options_panel)
        self.options_panel.add_row(translate('OpenLP.ListeningForm', '&Audio input:'), self.device_combo_box)
        self.channel_labels = [
            self.options_panel.add_row(translate('OpenLP.ListeningForm', 'Channel &1:'), self.channel_combo_boxes[0]),
            self.options_panel.add_row(translate('OpenLP.ListeningForm', 'Channel &2:'), self.channel_combo_boxes[1])]
        self.options_panel.add_row(translate('OpenLP.ListeningForm', '&Language:'), self.language_combo_box)
        for check_box in (self.prepare_check_box, self.add_check_box):
            self.options_panel.add_row(None, check_box)
        if self.finder.has_context:
            self.options_panel.add_row(None, self.context_check_box)
        if self.finder.can_read:
            self.options_panel.add_row(None, self.read_check_box)
        self.wheel_guard = WheelGuard(self)
        self.wheel_guard.protect(self.options_panel)
        action_widget = QtWidgets.QWidget(self)
        action_layout = QtWidgets.QVBoxLayout(action_widget)
        action_layout.setContentsMargins(9, 6, 9, 9)
        found_layout = FittingLayout()
        self.preview_button = FittingButton(UiIcons().preview,
                                            translate('OpenLP.ListeningForm', 'Pre&view'), self)
        self.service_button = FittingButton(UiIcons().add, translate('OpenLP.ListeningForm', 'Add to Ser&vice'), self)
        self.live_button = FittingButton(UiIcons().live, translate('OpenLP.ListeningForm', '&Go Live'), self)
        found_layout.addWidget(self.preview_button)
        found_layout.addWidget(self.service_button)
        action_layout.addLayout(found_layout)
        action_layout.addWidget(self.live_button)
        outer_layout.addWidget(action_widget)
        self.start_button.clicked.connect(self.on_start_clicked)
        self.pause_button.clicked.connect(self.on_pause_clicked)
        self.stop_button.clicked.connect(self.stop)
        self.download_button.clicked.connect(self.on_download_clicked)
        self.options_button.toggled.connect(self.on_options_toggled)
        self.language_combo_box.currentIndexChanged.connect(self.on_language_changed)
        self.device_combo_box.activated.connect(self.on_device_activated)
        for combo_box in self.channel_combo_boxes:
            combo_box.activated.connect(self.on_channel_activated)
        self.prepare_check_box.toggled.connect(
            lambda is_checked: self.settings.setValue('core/listening prepare', is_checked))
        self.prepare_check_box.toggled.connect(self.add_check_box.setEnabled)
        self.add_check_box.toggled.connect(
            lambda is_checked: self.settings.setValue('core/listening add to service', is_checked))
        self.context_check_box.toggled.connect(
            lambda is_checked: self.settings.setValue('core/listening whole chapter', is_checked))
        self.read_check_box.toggled.connect(self.on_read_toggled)
        self.candidate_list.currentRowChanged.connect(self.on_candidate_changed)
        self.correction_edit.returnPressed.connect(self.on_correction)
        self.preview_button.clicked.connect(lambda: self.send(self.finder.media_item.preview_controller))
        self.service_button.clicked.connect(self.on_service_clicked)
        self.live_button.clicked.connect(lambda: self.send(self.live_controller))

    def on_options_toggled(self, is_shown):
        """
        Show the options from their beginning, also when the panel is low
        """
        if is_shown:
            QtCore.QTimer.singleShot(0, self, lambda: self.scroll_area.verticalScrollBar().setValue(0))

    def on_read_toggled(self, is_checked):
        """
        Recognise what is read, or only what is named
        """
        self.settings.setValue('core/listening verse text', is_checked)
        self.finder.is_reading = is_checked
        if self.is_running:
            self.finder.prepare()

    @property
    def language(self):
        """The language which is spoken"""
        return self.language_combo_box.currentData()

    @property
    def is_running(self):
        """Whether it was started, even if it is paused"""
        return self.worker is not None

    @property
    def thread_name(self):
        """The name of the thread, which is different for each window"""
        return f'listening_{id(self)}'

    def on_devices_changed(self):
        """
        A device has been connected or removed. To answer to every echo would never end, and stop OpenLP.
        """
        is_echo = time.monotonic() - self.devices_time < ECHO_TIME
        if is_echo and self.is_last_look:
            return
        # It can also be another change, so after an echo they are read once more
        self.is_last_look = is_echo
        self.devices_timer.start(int(ECHO_TIME * 1000) if is_echo else DEVICES_TIME)

    def load_devices(self):
        """
        Show the audio inputs, and keep the selected one
        """
        name = self.device_combo_box.currentText() or self.settings.value('core/listening device')
        self.device_combo_box.clear()
        # They are read once, as the system may tell after every look that they have changed
        devices = {device.description(): device for device in reversed(QtMultimedia.QMediaDevices.audioInputs())}
        self.device_combo_box.addItems(list(reversed(devices)))
        index = self.device_combo_box.findText(name)
        if index < 0:
            index = self.device_combo_box.findText(QtMultimedia.QMediaDevices.defaultAudioInput().description())
        self.device_combo_box.setCurrentIndex(max(index, 0))
        self.load_channels(devices.get(self.device_combo_box.currentText()))
        self.devices_time = time.monotonic()
        if not self.is_running:
            self.update_state()

    def on_device_activated(self):
        """
        The user chose another device
        """
        self.settings.setValue('core/listening device', self.device_combo_box.currentText())
        self.load_channels(self.find_device())
        self.update_state()

    def find_device(self):
        """
        Get the selected audio input, or None if it is not there
        """
        return next((device for device in QtMultimedia.QMediaDevices.audioInputs()
                     if device.description() == self.device_combo_box.currentText()), None)

    def get_saved_channels(self):
        """
        Get the channels which were chosen for every device: a dictionary with the name and a list, from 0
        """
        saved = self.settings.value('core/listening channels')
        return saved if isinstance(saved, dict) else {}

    def load_channels(self, device):
        """
        Show the channels of the selected audio input, with the ones which were chosen for it

        :param device: The QAudioDevice, or None
        """
        self.channel_count = speech.get_channel_count(device) if device else 0
        saved = self.get_saved_channels().get(self.device_combo_box.currentText())
        saved = [channel for channel in saved if isinstance(channel, int) and 0 <= channel < self.channel_count] \
            if isinstance(saved, list) else []
        empty = (translate('OpenLP.ListeningForm', 'Automatic'), translate('OpenLP.ListeningForm', 'None'))
        for number, combo_box in enumerate(self.channel_combo_boxes):
            combo_box.clear()
            combo_box.addItem(empty[number], -1)
            for channel in range(self.channel_count):
                combo_box.addItem(translate('OpenLP.ListeningForm', 'Device channel {number}').format(
                    number=channel + 1), channel)
            combo_box.setCurrentIndex(saved[number] + 1 if number < len(saved) else 0)
            # There is nothing to choose when there is only one
            combo_box.setVisible(self.channel_count > 1)
            self.channel_labels[number].setVisible(self.channel_count > 1)
        self.update_channels()

    def get_channels(self):
        """
        Get the chosen channels, from 0, or an empty list to leave it to the system
        """
        first, second = (combo_box.currentData() for combo_box in self.channel_combo_boxes)
        if self.channel_count < 2 or first is None or first < 0:
            return []
        return [first] if second in (-1, None, first) else [first, second]

    def update_channels(self):
        """
        The second channel is only added to a first one
        """
        self.channel_combo_boxes[0].setEnabled(not self.is_running)
        self.channel_combo_boxes[1].setEnabled(not self.is_running and self.channel_combo_boxes[0].currentIndex() > 0)

    def on_channel_activated(self):
        """
        The user chose another channel. Every device keeps its own.
        """
        if self.channel_combo_boxes[0].currentIndex() <= 0:
            self.channel_combo_boxes[1].setCurrentIndex(0)
        saved = self.get_saved_channels()
        saved[self.device_combo_box.currentText()] = self.get_channels()
        self.settings.setValue('core/listening channels', saved)
        self.update_state()

    def on_language_changed(self):
        """
        The user chose another language
        """
        self.settings.setValue('core/listening language', self.language)
        self.finder.language = self.language
        self.update_state()

    def update_state(self, message=''):
        """
        Show what can be done now

        :param message: What happened
        """
        is_available = speech.is_available() or self.can_sing
        is_ready = self.find_model() is not None
        is_complete = is_ready and (not self.can_sing or singing.find_model() is not None)
        is_downloading = self.download_worker is not None
        has_device = self.device_combo_box.count() > 0
        if not message:
            if not is_available:
                message = translate('OpenLP.ListeningForm', 'The recognition is not installed. It needs the Python '
                                                            'package "vosk".')
            elif is_downloading:
                message = translate('OpenLP.ListeningForm', 'Downloading the language...')
            elif not is_complete and self.can_sing and not self.is_running:
                message = translate('OpenLP.ListeningForm', 'The recognition of singing has to be downloaded once. It '
                                                            'also understands songs with music. After that everything '
                                                            'works without internet, and the sound never leaves this '
                                                            'computer.')
            elif not is_ready:
                message = translate('OpenLP.ListeningForm', 'The language has to be downloaded once. After that '
                                                            'everything works without internet, and the sound never '
                                                            'leaves this computer.')
            elif not has_device:
                message = translate('OpenLP.ListeningForm', 'There is no audio input.')
            elif self.is_paused:
                message = translate('OpenLP.ListeningForm', 'Paused. The microphone is off.')
            elif self.is_running:
                message = translate('OpenLP.ListeningForm', 'Listening...')
            else:
                message = translate('OpenLP.ListeningForm', 'Stopped. The microphone is off.')
        self.status_label.setText(message)
        self.start_button.setEnabled(is_ready and has_device and (not self.is_running or self.is_paused))
        self.pause_button.setEnabled(self.is_running and not self.is_paused)
        self.stop_button.setEnabled(self.is_running)
        # Only what can be done now is there
        self.start_button.setVisible(not self.is_running or self.is_paused)
        self.start_button.setText(translate('OpenLP.ListeningForm', '&Continue') if self.is_paused else
                                  translate('OpenLP.ListeningForm', '&Start'))
        self.pause_button.setVisible(self.is_running and not self.is_paused)
        self.stop_button.setVisible(self.is_running)
        self.level_bar.setVisible(self.is_running)
        channels = ' + '.join(str(channel + 1) for channel in self.get_channels())
        self.input_label.setText(' \N{MIDDLE DOT} '.join(
            text for text in (self.language_combo_box.currentText(), self.device_combo_box.currentText(), channels)
            if text))
        self.input_label.setToolTip(self.input_label.text())
        self.device_combo_box.setEnabled(not self.is_running)
        self.update_channels()
        self.language_combo_box.setEnabled(not self.is_running and not is_downloading)
        self.download_button.setVisible(is_available and not self.is_running and (not is_complete or is_downloading))
        self.download_button.setText(
            translate('OpenLP.ListeningForm', 'Cancel') if is_downloading else
            translate('OpenLP.ListeningForm', '&Download ({size} MB)').format(
                size=singing.MODEL_SIZE if self.can_sing else speech.MODELS[self.language][1]))
        has_candidate = self.candidate_list.currentRow() >= 0
        for button in (self.preview_button, self.service_button, self.live_button):
            button.setEnabled(has_candidate)

    @property
    def can_sing(self):
        """Whether it can listen to songs with the engine for singing, when its model is there"""
        return self.finder.can_sing and singing.is_available()

    @property
    def is_singing(self):
        """Whether it listens to songs with the engine for singing now"""
        return isinstance(self.worker, singing.SingingWorker)

    def find_model(self):
        """
        Find the model to listen with. Until the one for singing is there, the one of the language can be used.
        """
        path = singing.find_model() if self.can_sing else None
        return path or (speech.find_model(self.language) if speech.is_available() else None)

    def on_download_clicked(self):
        """
        Download the model of the language, or cancel it
        """
        if self.download_worker:
            self.download_worker.stop()
            return
        if not is_thread_finished('speech_model'):
            return
        self.download_worker = singing.ModelDownloadWorker() if self.can_sing else \
            speech.ModelDownloadWorker(self.language)
        run_thread(self.download_worker, 'speech_model', queued_connections=[
            (self.download_worker.progress, self.on_download_progress),
            (self.download_worker.finished, self.on_download_finished)])
        self.update_state()

    @QtCore.Slot(int)
    def on_download_progress(self, percent):
        """
        Show the progress
        """
        self.status_label.setText('{text} {percent}%'.format(
            text=translate('OpenLP.ListeningForm', 'Downloading the language...'), percent=percent))

    @QtCore.Slot(bool)
    def on_download_finished(self, is_ready):
        """
        The download is over
        """
        is_cancelled = self.download_worker.is_cancelled
        self.download_worker = None
        self.update_state('' if is_ready or is_cancelled else translate(
            'OpenLP.ListeningForm', 'The language could not be downloaded. Check the internet connection and try '
            'again.'))

    def on_start_clicked(self):
        """
        Start, or continue after a pause
        """
        if self.is_running:
            self.is_paused = False
            self.microphone.start()
            if self.microphone and self.microphone.input is not None:
                self.update_state()
            return
        device = self.find_device()
        model_path = self.find_model()
        if device is None or model_path is None:
            self.update_state()
            return
        if not self.finder.prepare():
            self.update_state(self.finder.unavailable_message)
            return
        self.previous_text = ''
        self.microphone = speech.Microphone(device, self, self.get_channels())
        self.microphone.sound.connect(self.on_sound)
        self.microphone.level.connect(self.on_level)
        self.microphone.failed.connect(self.on_microphone_failed)
        self.start_worker(model_path, self.microphone.sample_rate)
        self.update_state(translate('OpenLP.ListeningForm', 'Getting ready...'))

    def start_worker(self, model_path, sample_rate):
        """
        Start the recognition
        """
        if self.can_sing and model_path == singing.find_model():
            self.worker = singing.SingingWorker(model_path, sample_rate, self.language)
        else:
            self.worker = speech.RecognitionWorker(model_path, sample_rate, self.finder.get_phrases(),
                                                   self.finder.is_second_needed)
        # The thread of the last time may not be over yet
        self.worker_count = getattr(self, 'worker_count', 0) + 1
        run_thread(self.worker, f'{self.thread_name}_{self.worker_count}', queued_connections=[
            (self.worker.ready, self.on_ready), (self.worker.partial, self.on_partial),
            (self.worker.recognised, self.on_recognised), (self.worker.failed, self.on_worker_failed)])

    def on_pause_clicked(self):
        """
        Release the microphone, but stay ready
        """
        if not self.is_running:
            return
        self.is_paused = True
        if self.microphone:
            self.microphone.stop()
        self.add_to_queue(speech.RecognitionWorker.PAUSE)
        self.update_state()

    def stop(self):
        """
        Stop listening
        """
        if self.microphone:
            self.microphone.stop()
            self.microphone.deleteLater()
            self.microphone = None
        if self.worker:
            self.worker.stop()
            self.worker = None
        self.is_paused = False
        self.heard_label.clear()
        self.update_state()

    def is_current(self):
        """
        Check that a signal does not come from a recognition which was already stopped
        """
        return self.worker is not None and self.sender() in (self.worker, None)

    @QtCore.Slot()
    def on_ready(self):
        """
        The model is loaded, so now the microphone can be used
        """
        if self.is_current() and self.microphone and not self.is_paused:
            self.update_state()
            self.microphone.start()

    @QtCore.Slot(str)
    def on_worker_failed(self, message):
        """
        The recognition does not work
        """
        if self.is_current():
            self.stop()
            self.update_state(translate('OpenLP.ListeningForm', 'The recognition does not work: {error}').format(
                error=message))

    def on_microphone_failed(self, message):
        """
        The device was removed or is not available. The user decides when to listen again.
        """
        self.stop()
        self.update_state(message)

    def on_level(self, level):
        """
        Show how loud it is
        """
        self.level_bar.setValue(round(level * 100))

    def add_to_queue(self, sound):
        """
        Give a sound to the recognition
        """
        try:
            self.worker.sounds.put_nowait(sound)
        except queue.Full:
            self.status_label.setText(translate('OpenLP.ListeningForm', 'This computer is too slow: some words are '
                                                                        'being lost.'))

    def on_sound(self, sound):
        """
        Something was heard
        """
        if self.worker:
            self.add_to_queue(sound)

    @QtCore.Slot(str)
    def on_partial(self, text):
        """
        Show what is being said
        """
        if self.is_current():
            self.heard_label.setText(text)

    @QtCore.Slot(str, float, str)
    def on_recognised(self, text, confidence, second_text=''):
        """
        Look for candidates in a sentence

        :param text: The sentence
        :param confidence: How certain it is
        :param second_text: What was understood the second time, when only some phrases were possible
        """
        if not self.is_current():
            return
        if second_text:
            chosen_text = self.finder.choose_text(text, second_text)
            if chosen_text != text:
                # The numbers were the same both times. The words which were wrong the first time do not count any more.
                text, confidence = chosen_text, max(confidence, SECOND_CONFIDENCE)
        self.heard_label.setText(text)
        now = time.monotonic()
        previous_text = self.previous_text if now - self.previous_time < MAX_SILENCE else ''
        self.previous_text, self.previous_time = text, now
        try:
            candidates = self.finder.find_sung(text) if self.is_singing else self.finder.find(text, previous_text)
        except Exception:
            # Whatever happens to one sentence, keep listening
            log.exception('Unable to look for candidates')
            return
        best = None
        for candidate in reversed(candidates):
            candidate = replace(candidate, confidence=round(candidate.confidence * confidence, 2))
            if self.add_candidate(candidate) and candidate.confidence >= MIN_CONFIDENCE:
                best = candidate
        if best:
            self.select(best)
            if self.prepare_check_box.isChecked():
                self.prepare(best)

    def add_candidate(self, candidate):
        """
        Add a candidate at the top

        :return: Whether it is new
        """
        if self.candidates and self.candidates[0].key == candidate.key:
            return False
        selected = self.get_selected()
        self.candidates = [candidate] + [old for old in self.candidates if not self.finder.replaces(candidate, old)]
        del self.candidates[MAX_CANDIDATES:]
        self.candidate_list.blockSignals(True)
        self.candidate_list.clear()
        for item in self.candidates:
            text = item.text if item.confidence >= MIN_CONFIDENCE else \
                translate('OpenLP.ListeningForm', '{text} (uncertain)').format(text=item.text)
            widget = QtWidgets.QListWidgetItem(f'{text}\n{item.detail}')
            widget.setToolTip(translate('OpenLP.ListeningForm', 'Confidence: {percent}%').format(
                percent=round(item.confidence * 100)))
            self.candidate_list.addItem(widget)
        self.candidate_list.blockSignals(False)
        # What the user is working on stays selected
        self.select(selected if selected in self.candidates else candidate)
        return True

    def get_selected(self):
        """
        Get the selected candidate or None
        """
        row = self.candidate_list.currentRow()
        return self.candidates[row] if 0 <= row < len(self.candidates) else None

    def select(self, candidate):
        """
        Select a candidate, but do not disturb the user who is typing
        """
        if candidate in self.candidates and not (self.correction_edit.hasFocus() and
                                                 self.correction_edit.isModified()):
            self.candidate_list.setCurrentRow(self.candidates.index(candidate))
            self.on_candidate_changed()

    def on_candidate_changed(self):
        """
        Another candidate was selected
        """
        candidate = self.get_selected()
        if candidate:
            self.correction_edit.setText(candidate.text)
        for button in (self.preview_button, self.service_button, self.live_button):
            button.setEnabled(candidate is not None)

    def on_correction(self):
        """
        Look for what the user typed
        """
        text = self.correction_edit.text().strip()
        if not text:
            return
        candidates = self.finder.search(text) if self.finder.prepare() else []
        if not candidates:
            self.status_label.setText(translate('OpenLP.ListeningForm', '"{text}" was not found.').format(text=text))
            return
        self.correction_edit.setModified(False)
        for candidate in reversed(candidates):
            self.add_candidate(candidate)
        self.select(candidates[0] if candidates[0] in self.candidates else self.candidates[0])
        if not self.is_running:
            self.update_state()

    def build_item(self, candidate):
        """
        Create the service item of a candidate

        :return: The service item or None, and the row of the slide which was found
        """
        has_context = self.finder.has_context and self.context_check_box.isChecked()
        service_item, slide = self.finder.create_item(candidate, has_context)
        return service_item, sum(service_item.page_counts[:slide]) if service_item and slide else 0

    def get_context_key(self, candidate):
        """
        Get what the candidate is a part of, or None when it is shown alone
        """
        is_alone = self.finder.has_context and not self.context_check_box.isChecked()
        return None if is_alone else self.finder.get_context_key(candidate)

    def show_in(self, controller, candidate, service_item, row):
        """
        Show an item in a controller. If the chapter is already there, only the slide changes.
        """
        key = self.get_context_key(candidate)
        old_key, old_item = self.shown_items.get(controller, (None, None))
        if key and key == old_key and controller.service_item == old_item:
            controller.add_service_manager_item(old_item, row)
        else:
            self.shown_items[controller] = key, service_item
            controller.add_service_manager_item(service_item, row)

    def prepare(self, candidate):
        """
        Get a candidate ready without changing what the audience sees
        """
        service_item, row = self.build_item(candidate)
        if not service_item:
            return
        # Sound and video would start by themselves
        is_silent = not service_item.requires_media() and \
            not service_item.is_capable(ItemCapabilities.HasBackgroundAudio)
        if is_silent and self.live_controller.add_hidden_service_item(service_item, row):
            message = translate('OpenLP.ListeningForm', '{text} is ready in Live, hidden.')
        else:
            self.show_in(self.finder.media_item.preview_controller, candidate, service_item, row)
            message = translate('OpenLP.ListeningForm', '{text} is ready in the preview.')
            if self.add_check_box.isChecked() and self.live_controller.service_item:
                self.add_to_service(candidate)
                message = translate('OpenLP.ListeningForm', '{text} is ready in the preview and in the service.')
        self.status_label.setText(message.format(text=candidate.text))

    def add_to_service(self, candidate):
        """
        Add a candidate to the end of the service, only once. What is selected there does not change, as the user could
        be working with it.
        """
        key = self.get_context_key(candidate)
        items = [entry['service_item'] for entry in self.service_manager.service_items]
        # The user could have removed some of them, or opened another service
        self.added_items = [added for added in self.added_items if any(added[2] is item for item in items)]
        replaced = -1
        for added in self.added_items:
            old_candidate, old_key, old_item = added
            if key and key == old_key or old_candidate.key == candidate.key:
                return
            if not key and not old_key and self.finder.replaces(candidate, old_candidate) and \
                    old_item != self.live_controller.service_item:
                # First only the chapter was understood, and then the verses
                replaced = next(index for index, item in enumerate(items) if item is old_item)
        service_item, _ = self.build_item(candidate)
        if not service_item:
            return
        service_item.from_plugin = False
        if replaced >= 0:
            self.added_items = [added for added in self.added_items if added[2] is not items[replaced]]
            self.service_manager.add_service_item(service_item, replace=replaced)
        else:
            self.service_manager.add_service_item(service_item)
        self.added_items.append((candidate, key, service_item))

    def send(self, controller):
        """
        Send the selected candidate to a controller
        """
        candidate = self.get_selected()
        service_item, row = self.build_item(candidate) if candidate else (None, 0)
        if service_item:
            self.show_in(controller, candidate, service_item, row)

    def on_service_clicked(self):
        """
        Add the selected candidate to the service
        """
        candidate = self.get_selected()
        service_item, row = self.build_item(candidate) if candidate else (None, 0)
        if service_item:
            service_item.from_plugin = False
            self.service_manager.add_service_item(service_item)
            if row:
                self.service_manager.select_slide(service_item, row)

    def closeEvent(self, event):
        """
        Never keep listening when the panel is closed
        """
        self.stop()
        if self.download_worker:
            self.download_worker.stop()
        super().closeEvent(event)


def is_listening_offered(name):
    """
    Has the user kept the recognition of a library? It can be taken away in the list of plugins.

    :param name: The name of the library, 'songs' or 'bibles'
    """
    return bool(Registry().get('settings').value(f'{name}/listening offered'))


def update_listening(name, media_item):
    """
    Show or hide everything of the recognition of a library

    :param name: The name of the library
    :param media_item: The library
    """
    is_offered = is_listening_offered(name)
    media_item.toolbar.actions_map['listen_action'].setVisible(is_offered)
    dock = Registry().get('main_window').listening_docks.get(name)
    if dock and not is_offered and not dock.isHidden():
        dock.close()


def show_listening_form(name, finder_class, media_item):
    """
    Show the panel of a library. There is only one for each of them, and it is where the user has left it.

    :param name: The name of the library
    :param finder_class: The CandidateFinder to use
    :param media_item: The library
    """
    dock = Registry().get('main_window').listening_docks[name]
    form = getattr(media_item, 'listening_form', None)
    if form is None:
        form = media_item.listening_form = ListeningForm(dock, finder_class(media_item))
        form.setObjectName(f'{name}_listening_form')
        dock.setWindowTitle(form.windowTitle())
        dock.setWidget(form)
        dock.closed.connect(form.close)
    form.show()
    dock.show()
    dock.raise_()
    if dock.isFloating():
        dock.activateWindow()
    return form
