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
Test the conversation with LibreOffice, with a real process which answers like it
"""
import hashlib
import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from openlp.core.common.platform import is_win
from openlp.plugins.presentations.lib import officeclient
from openlp.plugins.presentations.lib.officeclient import OfficeClient, OfficeDocument, OfficeDownloadWorker, \
    OfficeError

FAKE_BRIDGE = '''
import json, sys, time
state = {'is_running': False, 'slide': 0, 'is_paused': False, 'is_at_end': False}
for line in sys.stdin:
    data = json.loads(line)
    method, arguments, answer = data['method'], data['arguments'], {'id': data['id']}
    if method == 'hang':
        time.sleep(30)
    elif method == 'crash':
        sys.exit(1)
    elif method == 'tell_window':
        import ctypes
        result = ctypes.c_size_t()
        answer['result'] = ctypes.windll.user32.SendMessageTimeoutW(
            ctypes.c_void_p(arguments['window']), 0, 0, 0, 0, 5000, ctypes.byref(result))
    elif method == 'open':
        if 'bad' in arguments['path']:
            answer['error'] = 'damaged'
        else:
            answer['result'] = {'document': 7, 'count': 2, 'titles': ['One\\nline', 'Two'], 'texts': ['a', 'b'],
                                'notes': ['perché', '']}
    elif method == 'start':
        state.update(is_running=True, slide=1)
        answer['result'] = dict(state)
    elif method == 'goto':
        state['slide'] = arguments['slide']
        answer['result'] = dict(state)
    elif method in ('blank', 'resume'):
        state['is_paused'] = method == 'blank'
        answer['result'] = dict(state)
    elif method == 'stop':
        state.update(is_running=False, slide=0)
        answer['result'] = dict(state)
    else:
        answer['result'] = dict(state)
    print(json.dumps(answer), flush=True)
'''


@pytest.fixture()
def client(settings, tmp_path: Path):
    """A client which talks with a program that answers like the bridge"""
    bridge = tmp_path / 'bridge.py'
    bridge.write_text(FAKE_BRIDGE, encoding='utf-8')
    with patch.object(officeclient, 'BRIDGE_PATH', bridge), \
            patch.object(officeclient, 'find_office', return_value=(tmp_path, Path(sys.executable))), \
            patch.object(officeclient.AppLocation, 'get_data_path', return_value=tmp_path):
        office_client = OfficeClient()
        yield office_client
        office_client.stop()


@pytest.fixture()
def document(client: OfficeClient, tmp_path: Path):
    """A document which is open"""
    office_document = OfficeDocument(MagicMock(client=client), tmp_path / 'a.pptx')
    office_document.save_titles_and_notes = MagicMock()
    with patch.object(OfficeDocument, 'check_thumbnails', return_value=True):
        assert office_document.load_presentation() is True
        yield office_document


def test_errors(client: OfficeClient):
    """An error of the program is told, and the conversation goes on"""
    with pytest.raises(OfficeError, match='damaged'):
        client.request('open', path='bad.pptx')
    assert client.request('open', path='good.pptx')['count'] == 2


@pytest.mark.parametrize('method', ['hang', 'crash'])
def test_starts_again(client: OfficeClient, method: str):
    """A program which hangs or crashes does not block OpenLP, and the next request starts it again"""
    client.request('get_state')
    process = client.process
    with pytest.raises(OfficeError):
        client.request(method, timeout=1)
    assert process.wait(5) is not None
    assert client.request('get_state')['slide'] == 0


@pytest.mark.skipif(not is_win(), reason='Only Windows waits for the other windows')
def test_no_deadlock(client: OfficeClient):
    """LibreOffice waits for all the windows when it starts to present, also for the ones of who is waiting for it"""
    import win32gui
    window = win32gui.CreateWindow('STATIC', 'test', 0, 0, 0, 10, 10, 0, 0, 0, None)
    try:
        assert client.request('tell_window', timeout=10, window=window) != 0
    finally:
        win32gui.DestroyWindow(window)


def test_not_installed(settings):
    """Without LibreOffice there is a clear error"""
    with patch.object(officeclient, 'find_office', return_value=None), pytest.raises(OfficeError, match='not found'):
        OfficeClient().request('connect')


def test_document(document: OfficeDocument):
    """What the user does arrives, and the notes are kept"""
    document.save_titles_and_notes.assert_called_once_with(['One line', 'Two'], ['perché', ''])
    assert document.get_slide_count() == 2 and not document.is_active()
    document.start_presentation()
    assert document.is_active() and document.get_slide_number() == 1
    document.goto_slide(2)
    assert document.get_slide_number() == 2
    document.blank_screen()
    assert document.is_blank()
    document.unblank_screen()
    assert not document.is_blank()
    document.stop_presentation()
    assert not document.is_active()


def test_document_after_a_crash(document: OfficeDocument):
    """The numbers of a program which has closed are not used for another one"""
    with pytest.raises(OfficeError):
        document.client.request('crash')
    assert not document.is_loaded() and document.get_slide_number() == 0


def test_download_with_wrong_content(settings, tmp_path: Path):
    """What is not the official file is neither run nor kept"""
    def download(update_object, url, path, sha256=None):
        """Get something else"""
        path.write_bytes(b'something else')
        return hashlib.sha256(b'something else').hexdigest() == sha256

    worker = OfficeDownloadWorker()
    finished = []
    worker.finished.connect(finished.append)
    with patch.object(officeclient.AppLocation, 'get_data_path', return_value=tmp_path), \
            patch.object(officeclient, 'download_file', side_effect=download), \
            patch.object(officeclient.subprocess, 'run') as mocked_run:
        worker.start()
    assert finished == [False]
    mocked_run.assert_not_called()
    assert not (tmp_path / 'office').exists()
