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
Test understanding words which are sung
"""
from unittest.mock import MagicMock, patch

import numpy
import pytest

from openlp.core.common.settings import Settings
from openlp.core.lib import singing, speech


def get_sound(seconds, rate=singing.SAMPLE_RATE, volume=0.3):
    """A tone with 440 Hz"""
    times = numpy.arange(int(seconds * rate)) / rate
    return (numpy.sin(2 * numpy.pi * 440 * times) * volume * 32767).astype(numpy.int16).tobytes()


def test_features():
    """Test that a tone is in its band, and that everything has the size which the model expects"""
    features = singing.get_features(singing.get_samples(get_sound(2), singing.SAMPLE_RATE))
    assert features.shape == (1, 80, 3000) and features.dtype == numpy.float32
    frequencies = numpy.linspace(0, 8000, 201)
    band = singing.get_bands()[features[0, :, 100].argmax()]
    assert abs(frequencies[band.argmax()] - 440) <= 40
    # After the end there is silence
    assert features[0, :, 2000].max() == features.min()


@pytest.mark.parametrize('rate', [16000, 44100, 48000])
def test_sample_rates(rate: int):
    """Test that every microphone gives the same sound"""
    samples = singing.get_samples(get_sound(1, rate), rate)
    assert abs(len(samples) - 16000) <= 1
    assert numpy.abs(numpy.fft.rfft(samples)).argmax() == pytest.approx(440, abs=1)
    assert singing.get_volume(samples) == pytest.approx(0.3 / 2 ** 0.5, abs=0.02)


def test_letters():
    """Test that letters with accents are put together from their bytes"""
    listener = singing.Listener.__new__(singing.Listener)
    listener.letter_bytes = singing.get_letter_bytes()
    letters = {byte: letter for letter, byte in listener.letter_bytes.items()}
    assert len(letters) == 256
    listener.words = [''.join(letters[byte] for byte in text.encode()) for text in (' perch\u00e9', ' s\u00ec')] + \
        ['<|endoftext|>']
    assert listener.decode([0, 1, 2]) == 'perch\u00e9 s\u00ec'


def test_worker_listens_to_the_last_seconds():
    """Test that the sound is limited, that silence is not listened to, and that noise gives nothing"""
    worker = singing.SingingWorker(None, 16000, 'it')
    slot = MagicMock()
    worker.recognised.connect(slot)
    listener = MagicMock()
    listener.hear.return_value = ('some words', 0.4)
    worker.add(get_sound(30))
    worker.listen(listener)
    assert len(listener.hear.call_args[0][0]) == singing.WINDOW * 16000
    slot.assert_called_once_with('some words', 1.0, '')
    listener.hear.return_value = ('some words', 0.01)
    worker.listen(listener)
    assert slot.call_count == 1
    worker.add(bytes(2 * 16000 * singing.STEP))
    worker.listen(listener)
    assert listener.hear.call_count == 2 and not worker.window


def test_worker_fails():
    """Test that a broken model is told"""
    worker = singing.SingingWorker(None, 16000, 'it')
    slot = MagicMock()
    worker.failed.connect(slot)
    with patch.object(singing, 'Listener', side_effect=RuntimeError('broken')):
        worker.start()
    slot.assert_called_once_with('broken')


@pytest.mark.parametrize('is_ok', [True, False])
def test_download(settings: Settings, tmp_path, is_ok: bool):
    """Test that the model is only there when all of it was downloaded"""
    def download(worker, url, path, sha256):
        path.write_bytes(b'x')
        return is_ok or path.name != 'model.bin'
    slot = MagicMock()
    with patch.object(speech, 'get_models_path', return_value=tmp_path), \
            patch.object(singing, 'download_file', side_effect=download):
        worker = singing.ModelDownloadWorker()
        worker.finished.connect(slot)
        worker.start()
        assert (singing.find_model() is not None) is is_ok
    slot.assert_called_once_with(is_ok)
    assert [path.name for path in tmp_path.iterdir()] == ([singing.MODEL_NAME] if is_ok else [])
