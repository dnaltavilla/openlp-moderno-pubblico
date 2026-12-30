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
The :mod:`~openlp.core.lib.singing` module understands words which are sung, also with music. It uses Whisper on this
computer: the sound never leaves it and is not saved, only the model is downloaded, once.
"""
import logging
import math
import os
import queue
import re
import shutil
import time

from PySide6 import QtCore

from openlp.core.common.httputils import download_file
from openlp.core.common.path import create_paths
from openlp.core.lib import speech, translation
from openlp.core.threading import ThreadWorker

log = logging.getLogger(__name__)

# Whisper small, made for this engine by Systran. Its licence is MIT.
MODEL_NAME = 'whisper-small'
MODEL_URL = 'https://huggingface.co/Systran/faster-whisper-small/resolve/536b0662742c02347bc0e980a01041f333bce120/'
# The large one comes last
MODEL_FILES = {
    'config.json': 'b55496ac7940a7ae47d2c01eab40edfd8701feec1229d9cce3b40014383fb828',
    'vocabulary.txt': '34ce3fe1c5041027b3f8d42912270993f986dbc4bb34cf27f951e34a1e453913',
    'model.bin': '3e305921506d8872816023e4c273e75d2419fb89b24da97b4fe7bce14170d671'}
# The size of the download in MB
MODEL_SIZE = 462
SAMPLE_RATE = 16000
# What Whisper expects: 30 seconds, as 80 bands of 3000 short pieces
FFT_SIZE, HOP_SIZE, BANDS, PIECES = 400, 160, 80, 3000
# How many seconds are listened to together. A verse is longer, but the next one must not be mixed with it for long.
WINDOW = 12
# How many seconds of new sound there have to be before it listens again
STEP = 4
# The computer also shows videos, so it rests for at least as long as it has worked
REST = 2
# What is softer is silence
MIN_VOLUME = 0.003
# Below this there are no words, but only music or noise
MIN_CERTAINTY = 0.1
MAX_TOKENS = 96
THREADS = max(1, min(4, (os.cpu_count() or 2) // 2))
# How many blocks of sound can wait. There are about ten in a second.
MAX_WAITING = 400


def is_available():
    """
    Check if the engine is installed, which is the one of the translations
    """
    return translation.is_local_available()


def get_model_path():
    """
    The folder of the model
    """
    return speech.get_models_path() / MODEL_NAME


def find_model():
    """
    Find the model

    :return: The path or None
    """
    path = get_model_path()
    return path if all((path / name).is_file() for name in MODEL_FILES) else None


class ModelDownloadWorker(ThreadWorker):
    """
    Downloads the model
    """
    progress = QtCore.Signal(int)
    finished = QtCore.Signal(bool)

    def __init__(self):
        """
        Nothing is downloaded yet
        """
        super().__init__()
        self.is_cancelled = False

    def start(self):
        """
        Download and check the files. The model only appears in its place when it is complete.
        """
        is_ready = False
        folder = get_model_path().with_name(f'{MODEL_NAME}.part')
        try:
            create_paths(folder)
            is_ready = all(download_file(self, MODEL_URL + name, folder / name, sha256=checksum) and
                           not self.is_cancelled for name, checksum in MODEL_FILES.items())
            if is_ready:
                shutil.rmtree(get_model_path(), ignore_errors=True)
                folder.rename(get_model_path())
        except Exception:
            is_ready = False
            log.exception('Unable to get the model for singing')
        finally:
            shutil.rmtree(folder, ignore_errors=True)
        self.finished.emit(is_ready)
        self.quit.emit()

    def update_progress(self, count, block_size):
        """
        Called while downloading
        """
        if count % 1000 == 0:
            self.progress.emit(min(100, count * block_size * 100 // (MODEL_SIZE * 1024 * 1024)))

    def stop(self):
        """
        Cancel the download
        """
        self.is_cancelled = True


def get_bands():
    """
    Get how much each frequency belongs to each band. The bands are the ones of Slaney, with which Whisper was trained:
    the same distance up to 1000 Hz, and then always wider.
    """
    import numpy
    step = 200 / 3
    top = 1000 / step + math.log(SAMPLE_RATE / 2 / 1000) / (math.log(6.4) / 27)
    marks = numpy.linspace(0, top, BANDS + 2)
    marks = numpy.where(marks < 1000 / step, marks * step,
                        1000 * numpy.exp((marks - 1000 / step) * (math.log(6.4) / 27)))
    frequencies = numpy.linspace(0, SAMPLE_RATE / 2, FFT_SIZE // 2 + 1)
    rising = (frequencies - marks[:-2, None]) / (marks[1:-1] - marks[:-2])[:, None]
    falling = (marks[2:, None] - frequencies) / (marks[2:] - marks[1:-1])[:, None]
    return numpy.maximum(0, numpy.minimum(rising, falling)) * (2 / (marks[2:] - marks[:-2]))[:, None]


def get_features(samples):
    """
    Turn sound into what Whisper listens to

    :param samples: The samples from -1 to 1 at 16000 Hz. Only the first 30 seconds are used.
    """
    import numpy
    sound = numpy.zeros(PIECES * HOP_SIZE + FFT_SIZE, dtype=numpy.float32)
    samples = samples[:PIECES * HOP_SIZE]
    sound[FFT_SIZE // 2:FFT_SIZE // 2 + len(samples)] = samples
    pieces = numpy.lib.stride_tricks.sliding_window_view(sound, FFT_SIZE)[::HOP_SIZE][:PIECES]
    window = numpy.hanning(FFT_SIZE + 1)[:-1]
    power = numpy.abs(numpy.fft.rfft(pieces * window, axis=1)) ** 2
    loudness = numpy.log10(numpy.maximum(get_bands() @ power.T, 1e-10))
    loudness = (numpy.maximum(loudness, loudness.max() - 8) + 4) / 4
    return numpy.ascontiguousarray(loudness[None], dtype=numpy.float32)


def get_letter_bytes():
    """
    Get the byte which each letter of the vocabulary stands for. Those which cannot be printed have other letters.
    """
    printed = [*range(33, 127), *range(161, 173), *range(174, 256)]
    others = [byte for byte in range(256) if byte not in printed]
    return {**{chr(byte): byte for byte in printed}, **{chr(256 + number): byte for number, byte in enumerate(others)}}


class Listener(object):
    """
    Understands the words in a sound
    """
    def __init__(self, path):
        """
        Load the model

        :param path: Its folder
        """
        # As for the translation. It is read when the library is loaded.
        os.environ.setdefault('CT2_USE_MKL', '0')
        import ctranslate2
        self.ctranslate2 = ctranslate2
        self.words = (path / 'vocabulary.txt').read_text(encoding='utf-8').split('\n')
        self.letter_bytes = get_letter_bytes()
        self.model = ctranslate2.models.Whisper(speech.get_native_path(path), compute_type='int8', inter_threads=1,
                                                intra_threads=THREADS)

    def hear(self, samples, language):
        """
        Get the words

        :param samples: The samples from -1 to 1 at 16000 Hz
        :param language: The language, like "it"
        :return: The words, and how probable it is that there are any, from 0 to 1
        """
        features = self.ctranslate2.StorageView.from_array(get_features(samples))
        result = self.model.generate(
            features, [['<|startoftranscript|>', f'<|{language}|>', '<|transcribe|>', '<|notimestamps|>']],
            beam_size=1, max_length=MAX_TOKENS, return_no_speech_prob=True)[0]
        return self.decode(result.sequences_ids[0]), 1 - result.no_speech_prob

    def decode(self, tokens):
        """
        Turn the numbers of the tokens into text
        """
        words = ''.join(self.words[token] for token in tokens if token < len(self.words))
        words = re.sub(r'<\|[^|]*\|>', '', words)
        return bytes(self.letter_bytes[letter] for letter in words if letter in self.letter_bytes).decode(
            'utf-8', errors='ignore').strip()

    def close(self):
        """
        Give the memory back
        """
        self.model.unload_model()


class SingingWorker(ThreadWorker):
    """
    Listens to the last seconds again and again, in its own thread. It is used like the RecognitionWorker, by adding
    blocks of sound to ``sounds``.
    """
    ready = QtCore.Signal()
    partial = QtCore.Signal(str)
    # The words of the last seconds, how certain they are, and an empty text
    recognised = QtCore.Signal(str, float, str)
    failed = QtCore.Signal(str)
    PAUSE = speech.RecognitionWorker.PAUSE

    def __init__(self, model_path, sample_rate, language):
        """
        :param model_path: The folder of the model
        :param sample_rate: The samples per second of the sound
        :param language: The language, like "it"
        """
        super().__init__()
        self.model_path = model_path
        self.sample_rate = sample_rate
        self.language = language
        self.is_stopped = False
        self.sounds = queue.Queue(MAX_WAITING)
        # The last seconds, which are only in the memory, and how many bytes of them were not listened to yet
        self.window = bytearray()
        self.new_size = 0
        self.rest_until = 0

    def start(self):
        """
        Listen until it is stopped
        """
        listener = None
        try:
            listener = Listener(self.model_path)
            if not self.is_stopped:
                self.ready.emit()
            while not self.is_stopped:
                try:
                    sound = self.sounds.get(timeout=0.2)
                except queue.Empty:
                    sound = b''
                if sound is self.PAUSE:
                    self.window.clear()
                    self.new_size = 0
                    continue
                self.add(sound)
                if self.sounds.empty() and self.new_size >= STEP * 2 * self.sample_rate and \
                        time.monotonic() >= self.rest_until:
                    self.listen(listener)
        except Exception as error:
            log.exception('Unable to recognise singing')
            self.failed.emit(str(error))
        finally:
            if listener:
                listener.close()
        self.quit.emit()

    def add(self, sound):
        """
        Add a block of sound, and forget what is too old
        """
        self.window += sound
        self.new_size += len(sound)
        del self.window[:max(0, len(self.window) - WINDOW * 2 * self.sample_rate)]

    def listen(self, listener):
        """
        Listen to the last seconds

        :param listener: The Listener
        """
        self.new_size = 0
        samples = get_samples(self.window, self.sample_rate)
        if get_volume(samples[-STEP * SAMPLE_RATE:]) < MIN_VOLUME:
            # It is over. What comes next is something else.
            self.window.clear()
            return
        start = time.monotonic()
        text, certainty = listener.hear(samples, self.language)
        now = time.monotonic()
        self.rest_until = now + (now - start) * (REST - 1)
        log.debug('%d words in %.1f seconds, certainty %.2f', len(text.split()), now - start, certainty)
        if text and certainty >= MIN_CERTAINTY and not self.is_stopped:
            # With music it is never certain that there are words, also when they are right
            self.recognised.emit(text, 1.0, '')

    def stop(self):
        """
        Stop as soon as possible
        """
        self.is_stopped = True


def get_samples(data, sample_rate):
    """
    Get the samples from -1 to 1 at 16000 Hz

    :param data: The sound with 16 bits per sample and one channel
    :param sample_rate: The samples per second
    """
    import numpy
    samples = numpy.frombuffer(bytes(data[:len(data) // 2 * 2]), dtype=numpy.int16).astype(numpy.float32) / 32768
    if sample_rate == SAMPLE_RATE or not len(samples):
        return samples
    if sample_rate > SAMPLE_RATE:
        # Tones which are too high would become others
        width = round(sample_rate / SAMPLE_RATE)
        samples = numpy.convolve(samples, numpy.ones(width) / width, 'same')
    positions = numpy.arange(int(len(samples) * SAMPLE_RATE / sample_rate)) * sample_rate / SAMPLE_RATE
    return numpy.interp(positions, numpy.arange(len(samples)), samples).astype(numpy.float32)


def get_volume(samples):
    """
    Get how loud a sound is
    """
    import numpy
    return float(numpy.sqrt(numpy.mean(samples ** 2))) if len(samples) else 0.0
