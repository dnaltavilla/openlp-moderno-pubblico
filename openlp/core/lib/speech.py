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
The :mod:`~openlp.core.lib.speech` module recognises speech on this computer with Vosk. The sound never leaves the
computer and is not saved: only the model of the language is downloaded, once.
"""
import array
import ctypes
import json
import logging
import queue
import re
import shutil
import tempfile
import zipfile
from pathlib import Path

from PySide6 import QtCore, QtMultimedia

from openlp.core.common.platform import is_macosx, is_win
from openlp.core.common.applocation import AppLocation
from openlp.core.common.httputils import download_file
from openlp.core.common.i18n import translate
from openlp.core.common.path import create_paths
from openlp.core.lib.audioinput import AudioReader
from openlp.core.threading import ThreadWorker

try:
    import vosk
except (ImportError, OSError):
    vosk = None

log = logging.getLogger(__name__)

MODEL_URL = 'https://alphacephei.com/vosk/models/{name}.zip'
# The name, the size of the download in MB, and its checksum. The licence is Apache 2.0, or MIT for
# the Czech one.
MODELS = {
    'it': ('vosk-model-small-it-0.22', 48,
           '9ec65e75861d1c6c2e457cccd932705340dcdf233f5b239f00733b4de0bf3267'),
    'en': ('vosk-model-small-en-us-0.15', 40,
           '30f26242c4eb449f948e42cb302dd7a686cb29a3423a8367f99ff41780942498'),
    'es': ('vosk-model-small-es-0.42', 38,
           '09b239888f633ef2f0b4e09736e3d9936acfd810bc65d53fad45261762c6511f'),
    'fr': ('vosk-model-small-fr-0.22', 40,
           'cabf6180e177eb9b3a9a9d43a437bd5e549f3a7d09525e5d69a3fed787be12ad'),
    'de': ('vosk-model-small-de-0.15', 44,
           'b7e53c90b1f0a38456f4cd62b366ecd58803cd97cd42b06438e2c131713d5e43'),
    'pt': ('vosk-model-small-pt-0.3', 31,
           '6e1ce909032e1afa7a88e68a3d628ecafff302bdf195befab308826c395e93b7'),
    'nl': ('vosk-model-small-nl-0.22', 39,
           '039811c3b829de64e4f123a9f684a53784005b212a346ac0b899dc7efce2ed0a'),
    'pl': ('vosk-model-small-pl-0.22', 51,
           'c4cd16498ea544f446f9e9a55cbd602b71cfe5a2b6f2b0834d81e1b6fce15f0d'),
    'ru': ('vosk-model-small-ru-0.22', 44,
           '961d5ff98a17f4aa6de69864d0aa71fa5bac682301d2b5d17a3f24c5c99a46d4'),
    'uk': ('vosk-model-small-uk-v3-small', 137,
           'ee05b6a8c796c53c61cd1c821d38e897e5bd67b4d691d8797ec8f9e5100d4247'),
    'cs': ('vosk-model-small-cs-0.4-rhasspy', 44,
           '287c3bbefc8ad67b4ab9636eecef3d62acc3719990777d03e226db5a7f19fbda'),
    'ca': ('vosk-model-small-ca-0.4', 41,
           '99f90bfff5c2b187c705ddbc20aaa2600eddc359466f404404f1db6029fba5d4')}
LANGUAGES = {'it': 'Italiano', 'en': 'English', 'es': 'Español', 'fr': 'Français', 'de': 'Deutsch', 'pt': 'Português',
             'nl': 'Nederlands', 'pl': 'Polski', 'ru': 'Русский', 'uk': 'Українська', 'cs': 'Čeština', 'ca': 'Català'}
SAMPLE_RATE = 16000
# How many blocks of sound can wait when the computer is too slow. There are about ten in a second.
MAX_WAITING = 100
# How much of a sentence can be heard a second time, in seconds
MAX_SENTENCE = 25


def is_available():
    """
    Check if the recognition is installed
    """
    return vosk is not None


def get_models_path():
    """
    The folder of the models. Bigger models, which recognise better, can be extracted here by the user.
    """
    return AppLocation.get_data_path() / 'speech'


def find_model(language):
    """
    Find the model of a language. A model added by the user is preferred to the small one.

    :param language: One of the languages in MODELS
    :return: The path or None
    """
    folder = get_models_path()
    if not folder.is_dir():
        return None
    models = [path for path in folder.glob('vosk-model*')
              # The language is a part of the name: "vosk-model-small-cs-0.4"
              if re.match(rf'vosk-model(?:-small)?-{language}\b', path.name) and
              ((path / 'am').is_dir() or (path / 'final.mdl').is_file())]
    return min(models, key=lambda path: (path.name == MODELS[language][0], path.name), default=None)


def get_native_path(path):
    """
    Get a path which Vosk can open. On Windows it does not support names with accents, so the short name is used.
    """
    text = str(path)
    if is_win() and not text.isascii():
        buffer = ctypes.create_unicode_buffer(1024)
        if ctypes.windll.kernel32.GetShortPathNameW(text, buffer, len(buffer)):
            text = buffer.value
    return text


def extract_model(archive_path, name):
    """
    Extract a model. It only appears in its place when it is complete.

    :param archive_path: The ZIP file
    :param name: The name of the only folder inside the file
    """
    folder = get_models_path()
    with tempfile.TemporaryDirectory(dir=folder) as temporary_folder, zipfile.ZipFile(archive_path) as archive:
        if any(Path(member).parts[:1] != (name,) or '..' in Path(member).parts for member in archive.namelist()):
            raise ValueError('Unexpected file in the model')
        archive.extractall(temporary_folder)
        if (folder / name).exists():
            shutil.rmtree(folder / name)
        shutil.move(Path(temporary_folder) / name, folder / name)


class ModelDownloadWorker(ThreadWorker):
    """
    Downloads the model of a language
    """
    progress = QtCore.Signal(int)
    finished = QtCore.Signal(bool)

    def __init__(self, language):
        """
        :param language: One of the languages in MODELS
        """
        super().__init__()
        self.name, self.size, self.checksum = MODELS[language]
        self.is_cancelled = False

    def start(self):
        """
        Download, check and extract
        """
        is_ready = False
        archive_path = get_models_path() / f'{self.name}.zip'
        try:
            create_paths(get_models_path())
            if download_file(self, MODEL_URL.format(name=self.name), archive_path, sha256=self.checksum) and \
                    not self.is_cancelled:
                extract_model(archive_path, self.name)
                is_ready = True
        except Exception:
            log.exception('Unable to get the model %s', self.name)
        finally:
            archive_path.unlink(missing_ok=True)
        self.finished.emit(is_ready)
        self.quit.emit()

    def update_progress(self, count, block_size):
        """
        Called while downloading
        """
        if count % 100 == 0:
            self.progress.emit(min(100, count * block_size * 100 // (self.size * 1024 * 1024)))

    def stop(self):
        """
        Cancel the download
        """
        self.is_cancelled = True


class RecognitionWorker(ThreadWorker):
    """
    Turns sound into text in its own thread. It is used by adding blocks of sound to ``sounds``.
    """
    ready = QtCore.Signal()
    # What was understood until now of the current sentence
    partial = QtCore.Signal(str)
    # A sentence, how certain it is, from 0 to 1, and what was understood the second time
    recognised = QtCore.Signal(str, float, str)
    failed = QtCore.Signal(str)
    # Marks a pause: what was said before does not continue after it
    PAUSE = object()

    def __init__(self, model_path, sample_rate, phrases=(), is_second_needed=None):
        """
        :param model_path: The folder of the model
        :param sample_rate: The samples per second of the sound
        :param phrases: The only phrases which are possible when a sentence is heard a second time
        :param is_second_needed: Tells from what was understood whether to listen again
        """
        super().__init__()
        self.model_path = model_path
        self.phrases = phrases
        self.is_second_needed = is_second_needed
        # The recogniser for the second time, and the sound of the current sentence. It is only in the memory.
        self.second = None
        self.sentence = bytearray()
        self.sample_rate = sample_rate
        self.is_stopped = False
        self.sounds = queue.Queue(MAX_WAITING)

    def start(self):
        """
        Recognise until it is stopped
        """
        try:
            vosk.SetLogLevel(-1)
            model = vosk.Model(get_native_path(self.model_path))
            recognizer = vosk.KaldiRecognizer(model, self.sample_rate)
            recognizer.SetWords(True)
            if self.phrases:
                # With an unknown word a phrase would never be recognised
                known = [phrase for phrase in self.phrases
                         if all(model.vosk_model_find_word(word) >= 0 for word in phrase.split())]
                # Vosk does not understand letters with an accent in any other way
                grammar = json.dumps([*known, '[unk]'], ensure_ascii=False)
                self.second = vosk.KaldiRecognizer(model, self.sample_rate, grammar)
            if not self.is_stopped:
                self.ready.emit()
            last_partial = ''
            while not self.is_stopped:
                try:
                    sound = self.sounds.get(timeout=0.2)
                except queue.Empty:
                    continue
                if self.second and sound is not self.PAUSE:
                    self.sentence += sound
                    # Without a pause for so long there is music, or a noise
                    del self.sentence[:-2 * MAX_SENTENCE * self.sample_rate]
                if sound is self.PAUSE:
                    self.send_result(recognizer.FinalResult())
                    last_partial = ''
                elif recognizer.AcceptWaveform(sound):
                    self.send_result(recognizer.Result())
                    last_partial = ''
                else:
                    text = json.loads(recognizer.PartialResult()).get('partial', '')
                    if text != last_partial:
                        last_partial = text
                        self.partial.emit(text)
        except Exception as error:
            log.exception('Unable to recognise speech')
            self.failed.emit(str(error))
        self.quit.emit()

    def send_result(self, result):
        """
        Send a sentence

        :param result: The JSON of Vosk
        """
        result = json.loads(result)
        words = result.get('result', [])
        if result.get('text'):
            confidence = sum(word['conf'] for word in words) / len(words) if words else 1.0
            self.recognised.emit(result['text'], confidence, self.listen_again(result['text']))
        self.sentence.clear()

    def listen_again(self, text):
        """
        Recognise the last sentence again, with only some phrases

        :param text: What was understood the first time
        :return: What was understood now, or nothing if it was not necessary
        """
        if not self.second or not self.is_second_needed(text):
            return ''
        # Some silence makes it finish the last word
        self.second.AcceptWaveform(bytes(self.sentence) + bytes(self.sample_rate))
        second_text = json.loads(self.second.FinalResult()).get('text', '')
        self.second.Reset()
        return second_text.replace('[unk]', '…')

    def stop(self):
        """
        Stop as soon as possible
        """
        self.is_stopped = True


def get_channel_count(device):
    """
    Get how many channels an audio input has

    :param device: The QAudioDevice
    """
    count = device.preferredFormat().channelCount()
    # Only there it is what the device has. Other systems tell what they could convert.
    return max(count, device.maximumChannelCount()) if is_macosx() else count


def mix_to_mono(data, channels, chosen=()):
    """
    Mix the channels of a sound with 16 bits per sample

    :param data: The sound
    :param channels: How many channels it has
    :param chosen: The channels which are mixed, from 0, or nothing for all
    :return: The new sound and its loudest sample, from 0 to 1
    """
    samples = array.array('h', data[:len(data) // (2 * channels) * 2 * channels])
    chosen = chosen or range(channels)
    if channels > 1 and len(chosen) == 1:
        samples = samples[chosen[0]::channels]
    elif channels > 1:
        samples = array.array('h', [sum(frame) // len(chosen) for frame in
                                    zip(*[samples[channel::channels] for channel in chosen])])
    return samples.tobytes(), max(max(samples), -min(samples)) / 32768 if samples else 0.0


class Microphone(QtCore.QObject):
    """
    Listens to an audio input. While it is stopped the device is released, so nothing can be heard.
    """
    sound = QtCore.Signal(bytes)
    level = QtCore.Signal(float)
    failed = QtCore.Signal(str)
    # What the thread of a reader tells, with its number: one which was stopped can still be on its way
    heard = QtCore.Signal(int, bytes)
    lost = QtCore.Signal(int)

    def __init__(self, device, parent=None, channels=()):
        """
        :param device: The QAudioDevice
        :param channels: The channels which are heard, from 0, or nothing to leave it to the system
        """
        super().__init__(parent)
        self.device_id = device.id()
        self.channels = tuple(channels)
        # The beginning of a frame whose end has not come yet
        self.rest = b''
        # What reads the device now, and its number
        self.input = None
        self.number = 0
        self.heard.connect(self.on_heard, QtCore.Qt.ConnectionType.QueuedConnection)
        self.lost.connect(self.on_lost, QtCore.Qt.ConnectionType.QueuedConnection)
        self.audio_format = QtMultimedia.QAudioFormat()
        self.audio_format.setSampleRate(SAMPLE_RATE)
        self.audio_format.setChannelCount(1)
        self.audio_format.setSampleFormat(QtMultimedia.QAudioFormat.SampleFormat.Int16)
        if self.channels:
            # The system would mix them, or only take the first one
            self.audio_format.setSampleRate(device.preferredFormat().sampleRate())
            self.audio_format.setChannelCount(get_channel_count(device))
        elif not device.isFormatSupported(self.audio_format):
            self.audio_format.setSampleRate(device.preferredFormat().sampleRate())
            self.audio_format.setChannelCount(device.preferredFormat().channelCount())

    @property
    def sample_rate(self):
        """The samples per second"""
        return self.audio_format.sampleRate()

    def start(self):
        """
        Start to listen
        """
        self.stop()
        self.number += 1
        number = self.number
        self.rest = b''
        self.input = AudioReader(self.device_id.data(), self.sample_rate, self.audio_format.channelCount(),
                                 lambda data: self.tell(self.heard, number, data),
                                 lambda: self.tell(self.lost, number))
        self.input.start()

    @staticmethod
    def tell(signal, *values):
        """
        Send a signal from the thread of the reader
        """
        try:
            signal.emit(*values)
        except RuntimeError:
            log.debug('Nobody listens any more')

    def stop(self):
        """
        Release the device. Nothing waits for it: when it was pulled out it may never answer.
        """
        reader, self.input = self.input, None
        if reader:
            reader.close()
        self.level.emit(0.0)

    def fail(self):
        """
        Stop because of an error
        """
        self.stop()
        self.failed.emit(translate('OpenLP.Speech', 'The audio device is not available. Check that it is connected and '
                                                    'that the system allows OpenLP to use the microphone.'))

    @QtCore.Slot(int, bytes)
    def on_heard(self, number, data):
        """
        Something was heard
        """
        if self.input and number == self.number:
            data = self.rest + data
            size = 2 * self.audio_format.channelCount()
            # Otherwise all the channels would be exchanged from there on
            self.rest = data[len(data) // size * size:]
            data, level = mix_to_mono(data, self.audio_format.channelCount(), self.channels)
            self.level.emit(level)
            self.sound.emit(data)

    @QtCore.Slot(int)
    def on_lost(self, number):
        """
        The device does not work
        """
        if self.input and number == self.number:
            self.fail()
