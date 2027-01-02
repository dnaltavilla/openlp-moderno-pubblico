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
Test the recognition of speech
"""
import array
import hashlib
import json
import zipfile
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from openlp.core.lib import speech

NAME = speech.MODELS['it'][0]


@pytest.fixture()
def models_path(tmp_path: Path):
    """A folder for the models"""
    with patch.object(speech, 'get_models_path', return_value=tmp_path / 'speech'):
        (tmp_path / 'speech').mkdir()
        yield tmp_path / 'speech'


def make_archive(path, *members):
    """Create a ZIP file"""
    with zipfile.ZipFile(path, 'w') as archive:
        for member in members:
            archive.writestr(member, 'x')


def test_find_model(models_path: Path):
    """Test that a model of the user is preferred, and unfinished ones are not used"""
    assert speech.find_model('it') is None
    (models_path / NAME / 'am').mkdir(parents=True)
    (models_path / 'vosk-model-it-9').mkdir()
    assert speech.find_model('it').name == NAME
    assert speech.find_model('en') is None
    (models_path / 'vosk-model-it-9' / 'am').mkdir()
    assert speech.find_model('it').name == 'vosk-model-it-9'


def test_extract_model(models_path: Path, tmp_path: Path):
    """Test extracting a model over an old one"""
    (models_path / NAME).mkdir()
    (models_path / NAME / 'old').touch()
    make_archive(tmp_path / 'a.zip', f'{NAME}/am/final.mdl')
    speech.extract_model(tmp_path / 'a.zip', NAME)
    assert [path.name for path in models_path.iterdir()] == [NAME]
    assert (models_path / NAME / 'am' / 'final.mdl').is_file()
    assert not (models_path / NAME / 'old').exists()


@pytest.mark.parametrize('member', ['../evil', 'other/file', f'{NAME}/../../evil'])
def test_extract_dangerous_model(member: str, models_path: Path, tmp_path: Path):
    """Test that nothing is written outside the folder"""
    make_archive(tmp_path / 'a.zip', member)
    with pytest.raises(ValueError):
        speech.extract_model(tmp_path / 'a.zip', NAME)
    assert list(models_path.iterdir()) == []


@pytest.mark.parametrize('is_correct', [True, False])
def test_download(is_correct: bool, models_path: Path, tmp_path: Path):
    """Test that only the expected file is used, and nothing else is left"""
    make_archive(tmp_path / 'a.zip', f'{NAME}/am/final.mdl')
    content = (tmp_path / 'a.zip').read_bytes()
    checksum = hashlib.sha256(content).hexdigest() if is_correct else 'no'
    results = []
    with patch.dict(speech.MODELS, {'it': (NAME, 1, checksum)}), \
            patch('openlp.core.common.httputils.get_proxy_settings', return_value={}), \
            patch('openlp.core.common.httputils.requests') as mocked_requests:
        mocked_requests.get.return_value.iter_content.return_value = [content]
        worker = speech.ModelDownloadWorker('it')
        worker.finished.connect(results.append)
        worker.start()
    assert results == [is_correct]
    assert [path.name for path in models_path.iterdir()] == ([NAME] if is_correct else [])


def test_mix_to_mono():
    """Test mixing the channels"""
    data = array.array('h', [100, 300, -16384, -16384, 5]).tobytes()
    assert speech.mix_to_mono(data, 2) == (array.array('h', [200, -16384]).tobytes(), 0.5)
    assert speech.mix_to_mono(b'', 1) == (b'', 0.0)
    # Only what was chosen is heard, and the silent channels do not make it softer
    data = array.array('h', [1, 2, 3000, 4, 5, 6, 1000, 8]).tobytes()
    assert speech.mix_to_mono(data, 4, (2,))[0] == array.array('h', [3000, 1000]).tobytes()
    assert speech.mix_to_mono(data, 4, (2, 3))[0] == array.array('h', [1502, 504]).tobytes()


def test_recognition_worker():
    """Test what is sent while recognising, and that a pause ends the sentence"""
    worker = speech.RecognitionWorker(Path('model'), 16000)
    texts = []
    worker.ready.connect(lambda: texts.append('ready'))
    worker.partial.connect(texts.append)
    worker.recognised.connect(lambda text, confidence, second: (texts.append((text, confidence)), worker.stop()))
    recognizer = MagicMock()
    recognizer.AcceptWaveform.return_value = False
    recognizer.PartialResult.return_value = json.dumps({'partial': 'gio'})
    recognizer.FinalResult.return_value = json.dumps({'text': 'giovanni tre',
                                                      'result': [{'conf': 1.0}, {'conf': 0.5}]})
    for sound in (b'1', b'2', worker.PAUSE):
        worker.sounds.put(sound)
    with patch.object(speech, 'vosk') as mocked_vosk:
        mocked_vosk.KaldiRecognizer.return_value = recognizer
        worker.start()
    assert texts == ['ready', 'gio', ('giovanni tre', 0.75)]


def test_sentence_is_heard_twice():
    """Test that only the sentences which need it are recognised again, with only the known phrases"""
    worker = speech.RecognitionWorker(Path('model'), 16000, ('primo re', 'unknown'), lambda text: 'capitolo' in text)
    texts = []
    worker.recognised.connect(lambda text, confidence, second: texts.append((text, second)))
    first, second = MagicMock(), MagicMock()
    first.AcceptWaveform.return_value = True
    first.Result.side_effect = [json.dumps({'text': text}) for text in ('buongiorno', 'primo capitolo tre')]
    first.FinalResult.side_effect = lambda: worker.stop() or '{}'
    second.FinalResult.return_value = json.dumps({'text': '[unk] primo re capitolo tre'})
    for sound in (b'11', b'22', worker.PAUSE):
        worker.sounds.put(sound)
    with patch.object(speech, 'vosk') as mocked_vosk:
        mocked_vosk.Model.return_value.vosk_model_find_word.side_effect = lambda word: -1 if word == 'unknown' else 1
        mocked_vosk.KaldiRecognizer.side_effect = [first, second]
        worker.start()
        assert json.loads(mocked_vosk.KaldiRecognizer.call_args.args[2]) == ['primo re', '[unk]']
    assert texts == [('buongiorno', ''), ('primo capitolo tre', '… primo re capitolo tre')]
    # Only the sound of its own sentence
    assert second.AcceptWaveform.call_args.args[0] == b'22' + bytes(16000)
    assert second.AcceptWaveform.call_count == 1


def test_recognition_worker_failure():
    """Test a damaged model"""
    worker = speech.RecognitionWorker(Path('model'), 16000)
    errors = []
    worker.failed.connect(errors.append)
    with patch.object(speech, 'vosk') as mocked_vosk:
        mocked_vosk.Model.side_effect = Exception('Failed to create a model')
        worker.start()
    assert errors == ['Failed to create a model']


def test_every_language_has_its_model(tmp_path):
    """The model of a language is found by its name, and not the one of another language"""
    assert set(speech.MODELS) == set(speech.LANGUAGES)
    with patch.object(speech, 'get_models_path', return_value=tmp_path):
        for language, (name, _, checksum) in speech.MODELS.items():
            assert len(checksum) == 64
            assert speech.find_model(language) is None, language
            (tmp_path / name / 'am').mkdir(parents=True)
        for language, (name, _, _) in speech.MODELS.items():
            assert speech.find_model(language) == tmp_path / name
