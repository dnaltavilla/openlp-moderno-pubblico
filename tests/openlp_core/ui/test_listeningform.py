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
Test the window which listens
"""
from unittest.mock import MagicMock, patch

import pytest
from PySide6 import QtCore, QtWidgets

from openlp.core.common.registry import Registry
from openlp.core.common.settings import Settings
from openlp.core.lib import speech
from openlp.core.ui import listeningform
from openlp.core.ui.listeningform import Candidate, CandidateFinder, ListeningForm


class Finder(CandidateFinder):
    """Every word is a candidate, and the uncertain ones end with a question mark"""
    title = 'Test'

    def __init__(self):
        self.media_item = MagicMock()
        self.media_item.build_service_item.return_value.requires_media.return_value = False
        self.media_item.build_service_item.return_value.is_capable.return_value = False

    def find(self, text, previous_text):
        """Find the words"""
        return [Candidate(word, word, 'detail', word, 0.3 if word.endswith('?') else 1.0) for word in text.split()]

    def search(self, text):
        """Find the words, but not all"""
        return [] if text == 'nothing' else self.find(text, '')


@pytest.fixture(autouse=True)
def stop_watching_devices(qapp):
    """Do not leave windows behind which notice a new microphone during another test"""
    yield
    for widget in QtWidgets.QApplication.topLevelWidgets():
        if isinstance(widget, ListeningForm):
            widget.media_devices.audioInputsChanged.disconnect(widget.on_devices_changed)
            widget.deleteLater()
    QtWidgets.QApplication.sendPostedEvents(None, QtCore.QEvent.Type.DeferredDelete.value)


@pytest.fixture()
def form(settings: Settings):
    """The window, which is already listening"""
    for name in ('live_controller', 'service_manager', 'main_window', 'application'):
        if not Registry().get(name):
            Registry().register(name, MagicMock())
    form = ListeningForm(None, Finder())
    form.live_controller.add_hidden_service_item.return_value = True
    form.worker = MagicMock()
    form.microphone = MagicMock()
    with patch.object(form, 'is_current', return_value=True):
        yield form


def test_candidate_is_prepared_hidden(form: ListeningForm):
    """Test that a candidate goes to live only while it is hidden, and is never shown"""
    form.on_recognised('uno', 1.0)
    form.live_controller.add_hidden_service_item.assert_called_once()
    form.live_controller.add_service_manager_item.assert_not_called()
    form.finder.media_item.preview_controller.add_service_manager_item.assert_not_called()
    assert form.correction_edit.text() == 'uno'
    # The same again does not start everything again
    form.on_recognised('uno', 1.0)
    form.live_controller.add_hidden_service_item.assert_called_once()


def test_candidate_goes_to_preview_when_showing(form: ListeningForm):
    """Test that what is being shown is not replaced"""
    form.live_controller.add_hidden_service_item.return_value = False
    form.on_recognised('uno', 1.0)
    form.finder.media_item.preview_controller.add_service_manager_item.assert_called_once()
    form.live_controller.add_service_manager_item.assert_not_called()


def test_candidate_with_sound_goes_to_preview(form: ListeningForm):
    """Test that nothing which plays by itself goes to live"""
    form.finder.media_item.build_service_item.return_value.is_capable.return_value = True
    form.on_recognised('uno', 1.0)
    form.live_controller.add_hidden_service_item.assert_not_called()


@pytest.mark.parametrize('text, confidence', [('uno?', 1.0), ('uno', 0.4)])
def test_uncertain_candidate(form: ListeningForm, text: str, confidence: float):
    """Test that uncertain candidates are only listed"""
    form.on_recognised(text, confidence)
    assert form.candidate_list.count() == 1
    form.live_controller.add_hidden_service_item.assert_not_called()
    form.finder.media_item.preview_controller.add_service_manager_item.assert_not_called()


def test_prepare_disabled(form: ListeningForm):
    """Test that the user can switch it off"""
    form.prepare_check_box.setChecked(False)
    form.on_recognised('uno', 1.0)
    assert form.candidate_list.count() == 1
    form.live_controller.add_hidden_service_item.assert_not_called()


def test_send(form: ListeningForm):
    """Test the buttons with the selected candidate"""
    form.prepare_check_box.setChecked(False)
    form.on_recognised('uno', 1.0)
    form.on_recognised('due', 1.0)
    form.candidate_list.setCurrentRow(1)
    form.live_button.click()
    form.finder.media_item.create_item_from_id.assert_called_with('uno')
    form.live_controller.add_service_manager_item.assert_called_once()
    form.service_button.click()
    form.service_manager.add_service_item.assert_called_once()


def test_correction(form: ListeningForm):
    """Test correcting a candidate"""
    form.on_recognised('uno', 1.0)
    form.correction_edit.setText('nothing')
    form.on_correction()
    assert 'nothing' in form.status_label.text()
    form.correction_edit.setText('due')
    form.on_correction()
    assert form.get_selected().text == 'due'


def test_typing_is_not_disturbed(form: ListeningForm):
    """Test that a new candidate does not replace what the user is typing"""
    form.on_recognised('uno', 1.0)
    form.correction_edit.setText('du')
    form.correction_edit.setModified(True)
    with patch.object(form.correction_edit, 'hasFocus', return_value=True):
        form.on_recognised('tre', 1.0)
    assert form.correction_edit.text() == 'du'


def test_broken_finder(form: ListeningForm):
    """Test that an error does not stop the listening"""
    with patch.object(form.finder, 'find', side_effect=ValueError):
        form.on_recognised('uno', 1.0)
    assert form.is_running


def test_pause_and_stop(form: ListeningForm):
    """Test that the microphone is released"""
    microphone, worker = form.microphone, form.worker
    form.on_pause_clicked()
    microphone.stop.assert_called_once()
    worker.sounds.put_nowait.assert_called_once_with(speech.RecognitionWorker.PAUSE)
    form.close()
    assert microphone.stop.call_count == 2
    worker.stop.assert_called_once()
    assert not form.is_running


def test_removed_microphone(form: ListeningForm):
    """Test that the user is told when the device is removed"""
    form.on_microphone_failed('gone')
    assert not form.is_running
    assert form.status_label.text() == 'gone'


def test_states(settings: Settings):
    """Test what can be done without the recognition, the language or an audio input"""
    device = MagicMock(**{'description.return_value': 'Mic', 'maximumChannelCount.return_value': 1,
                          'preferredFormat.return_value.channelCount.return_value': 1})
    with patch.object(listeningform.QtMultimedia, 'QMediaDevices') as mocked_devices, \
            patch.object(speech, 'find_model', return_value=None) as mocked_find_model, \
            patch.object(speech, 'is_available', return_value=False) as mocked_is_available:
        mocked_devices.audioInputs.return_value = [device]
        mocked_devices.defaultAudioInput.return_value = device
        form = ListeningForm(None, Finder())
        assert not form.start_button.isEnabled() and form.download_button.isHidden()
        mocked_is_available.return_value = True
        form.update_state()
        assert not form.start_button.isEnabled() and not form.download_button.isHidden()
        mocked_find_model.return_value = 'model'
        form.update_state()
        assert form.start_button.isEnabled() and form.download_button.isHidden()
        mocked_devices.audioInputs.return_value = []
        form.load_devices()
        assert not form.start_button.isEnabled()


def test_languages(settings: Settings):
    """Test that only the languages are offered in which something can be found"""
    finder = Finder()
    assert ListeningForm(None, finder).language_combo_box.count() == len(speech.LANGUAGES)
    finder.languages = ('en', 'fr')
    settings.setValue('core/listening language', 'fr')
    form = ListeningForm(None, finder)
    assert form.language_combo_box.count() == 2
    assert finder.language == 'fr'
    form.language_combo_box.setCurrentIndex(0)
    assert finder.language == settings.value('core/listening language') == 'en'


def test_whole_chapter(form: ListeningForm):
    """Test that a verse is selected in its chapter, and that the chapter is not sent again for another verse"""
    finder, controller = form.finder, form.live_controller
    finder.has_context = True
    item = MagicMock(page_counts=[2, 1, 1])
    finder.create_item = MagicMock(return_value=(item, 2))
    finder.get_context_key = lambda candidate: 'John 3'
    form.prepare_check_box.setChecked(False)
    form.on_recognised('uno', 1.0)
    form.live_button.click()
    assert finder.create_item.call_args.args[1] is True
    controller.add_service_manager_item.assert_called_once_with(item, 3)
    controller.service_item = item
    finder.create_item.return_value = (MagicMock(page_counts=[2, 1, 1]), 1)
    form.live_button.click()
    controller.add_service_manager_item.assert_called_with(item, 2)
    form.service_button.click()
    form.service_manager.select_slide.assert_called_once()
    form.context_check_box.setChecked(False)
    form.live_button.click()
    assert finder.create_item.call_args.args[1] is False


def test_added_to_service_while_live(form: ListeningForm):
    """
    While the audience sees something, what is found also goes to the end of the service, but only once
    """
    form.live_controller.add_hidden_service_item.return_value = False
    form.service_manager.service_items = items = []

    def add(item, replace=-1):
        """What the service does"""
        if replace < 0:
            items.append({'service_item': item})
        else:
            items[replace] = {'service_item': item}

    form.service_manager.add_service_item = add
    build = form.finder.media_item.build_service_item
    build.side_effect = lambda item: MagicMock(requires_media=lambda: False, is_capable=lambda capability: False)
    form.on_recognised('first', 1.0)
    form.on_recognised('second', 1.0)
    form.on_recognised('first', 1.0)
    assert len(items) == 2
    # A candidate which completes another one takes its place, unless the audience sees it
    form.finder.replaces = lambda new, old: new.key == old.key or new.key == old.key + '+'
    form.on_recognised('second+', 1.0)
    assert len(items) == 2
    form.live_controller.service_item = items[0]['service_item']
    form.on_recognised('first+', 1.0)
    assert len(items) == 3
    # The user has removed it, so it can come again
    del items[:]
    form.on_recognised('second', 1.0)
    assert len(items) == 1
    form.add_check_box.setChecked(False)
    form.on_recognised('third', 1.0)
    assert len(items) == 1


def test_not_added_to_service_without_live(form: ListeningForm):
    """
    Nothing is added when nothing is live, or while it is prepared hidden
    """
    form.on_recognised('first', 1.0)
    form.live_controller.add_hidden_service_item.return_value = False
    form.live_controller.service_item = None
    form.on_recognised('second', 1.0)
    form.service_manager.add_service_item.assert_not_called()


def test_second_text(form: ListeningForm):
    """
    The finder decides which of the two texts is used
    """
    form.finder.choose_text = lambda text, second_text: second_text
    form.on_recognised('wrong', 1.0, 'right')
    form.on_recognised('alone', 1.0)
    assert [candidate.key for candidate in form.candidates] == ['alone', 'right']


def test_second_time_is_believed(form: ListeningForm):
    """The words which were wrong the first time do not make the right ones uncertain"""
    form.finder.choose_text = MagicMock(return_value='uno')
    form.on_recognised('altro', 0.5, 'uno')
    assert form.candidates[0].confidence >= 0.6


def test_singing(form: ListeningForm):
    """Test that songs are listened to with the engine for singing, when it is there"""
    form.finder.can_sing = True
    form.finder.find_sung = MagicMock(return_value=[Candidate(('song', 'V1'), 'Song', '', 'song')])
    with patch.object(listeningform.singing, 'is_available', return_value=True), \
            patch.object(listeningform.singing, 'find_model', return_value=None) as mocked_find, \
            patch.object(speech, 'is_available', return_value=False), patch.object(listeningform, 'run_thread'):
        form.worker = None
        form.update_state()
        assert not form.download_button.isHidden() and not form.start_button.isEnabled()
        assert str(listeningform.singing.MODEL_SIZE) in form.download_button.text()
        mocked_find.return_value = 'model'
        form.update_state()
        assert form.download_button.isHidden()
        form.start_worker('model', 16000)
        assert form.is_singing
        form.on_recognised('some words', 1.0)
        form.finder.find_sung.assert_called_once_with('some words')
        assert form.candidates[0].text == 'Song'


def test_echo_of_the_devices(form: ListeningForm):
    """Test that a removed device is noticed once, also when every look at the devices tells that they have changed"""
    form.devices_time = -100
    with patch.object(listeningform, 'QtMultimedia') as mocked_multimedia, \
            patch.object(listeningform, 'DEVICES_TIME', 1), patch.object(listeningform, 'ECHO_TIME', 0.05):
        looks = []

        def look():
            """Windows tells it again after every look"""
            looks.append(1)
            QtCore.QTimer.singleShot(0, form.on_devices_changed)
            return []

        mocked_multimedia.QMediaDevices.audioInputs.side_effect = look
        mocked_multimedia.QMediaDevices.defaultAudioInput.return_value.description.return_value = ''
        for _ in range(20):
            form.on_devices_changed()
        loop = QtCore.QEventLoop()
        QtCore.QTimer.singleShot(400, loop.quit)
        loop.exec()

    assert 1 <= len(looks) <= 2


def test_channels_of_a_mixer(form: ListeningForm, settings: Settings):
    """Test that every device keeps its channels, and that a microphone with a single one does not show them"""
    form.worker = None
    devices = []
    for name, count in (('Mixer', 32), ('Microphone', 1)):
        device = MagicMock()
        device.description.return_value = name
        device.preferredFormat.return_value.channelCount.return_value = count
        device.maximumChannelCount.return_value = count
        devices.append(device)
    with patch.object(listeningform.QtMultimedia, 'QMediaDevices') as mocked_devices:
        mocked_devices.audioInputs.return_value = devices
        mocked_devices.defaultAudioInput.return_value = devices[0]
        form.device_combo_box.clear()
        form.load_devices()
        first, second = form.channel_combo_boxes
        assert form.device_combo_box.currentText() == 'Mixer' and first.count() == second.count() == 33
        assert form.get_channels() == [] and not second.isEnabled() and not first.isHidden()

        first.setCurrentIndex(17)
        form.on_channel_activated()
        assert form.get_channels() == [16] and second.isEnabled()
        second.setCurrentIndex(18)
        form.on_channel_activated()
        assert form.get_channels() == [16, 17] and form.input_label.text().endswith('17 + 18')

        form.device_combo_box.setCurrentIndex(1)
        form.on_device_activated()
        assert form.get_channels() == [] and first.isHidden() and form.channel_labels[1].isHidden()
        form.device_combo_box.setCurrentIndex(0)
        form.on_device_activated()
        assert form.get_channels() == [16, 17]

        # What can not be read, or is not there any more, is not used
        for wrong in ({'Mixer': [40, '1']}, {'Mixer': 3}, 'text', {}):
            settings.setValue('core/listening channels', wrong)
            form.load_channels(devices[0])
            assert form.get_channels() == []
