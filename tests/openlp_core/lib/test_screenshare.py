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
Test receiving the screens of other computers, with a real server
"""
import json
import socket
import ssl
import time
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
import requests
import urllib3
from PySide6 import QtCore

from openlp.core.lib import screenshare
from openlp.core.lib.screenshare import ShareServer, get_certificate, is_local_address, use_real_addresses


@pytest.fixture()
def data_path(tmp_path: Path):
    """A folder for the certificate"""
    with patch.object(screenshare.AppLocation, 'get_data_path', return_value=tmp_path):
        yield tmp_path


@pytest.fixture()
def server(data_path: Path, registry, qapp):
    """A server on a free port, which remembers its signals"""
    server = ShareServer(0, host='127.0.0.1')
    server.events = []
    server.requested.connect(lambda *args: server.events.append(('requested', *args)))
    server.offered.connect(lambda *args: server.events.append(('offered', *args)))
    server.stopped.connect(lambda *args: server.events.append(('stopped', *args)))
    with patch.object(screenshare, 'get_addresses', return_value=['192.168.1.5']):
        yield server


def handle(server, action, address='192.168.1.9', **data):
    """Send a message without the network"""
    return server.handle(action, data, address, '192.168.1.5')


@pytest.mark.parametrize('address, is_local', [
    ('192.168.1.2', True), ('10.0.0.1', True), ('127.0.0.1', True), ('fe80::1%5', True), ('::ffff:192.168.1.2', True),
    ('8.8.8.8', False), ('::ffff:8.8.8.8', False), ('2001:4860:4860::8888', False), ('x', False)])
def test_is_local_address(address: str, is_local: bool):
    """Test that the internet is refused"""
    assert is_local_address(address) is is_local


def test_certificate(data_path: Path):
    """Test that the certificate is kept until the addresses change, or it is damaged"""
    path, fingerprint = get_certificate(['192.168.1.5'])
    assert get_certificate(['192.168.1.5']) == (path, fingerprint)
    assert get_certificate([])[1] == fingerprint
    new_fingerprint = get_certificate(['192.168.1.6'])[1]
    assert new_fingerprint != fingerprint
    path.write_text('damaged')
    assert get_certificate(['192.168.1.6'])[1] != new_fingerprint


def test_use_real_addresses():
    """Test that the hidden address is replaced by all the ones of this computer"""
    sdp = 'v=0\r\na=candidate:1 1 udp 2113937151 ab-c.local 5000 typ host generation 0\r\n' \
          'a=candidate:2 1 udp 1 10.0.0.2 6000 typ host\r\na=end\r\n'
    assert use_real_addresses(sdp, ['192.168.1.5', '10.0.0.1']) == (
        'v=0\r\na=candidate:10 1 udp 2113937151 192.168.1.5 5000 typ host generation 0\r\n'
        'a=candidate:11 1 udp 2113937151 10.0.0.1 5000 typ host generation 0\r\n'
        'a=candidate:2 1 udp 1 10.0.0.2 6000 typ host\r\na=end\r\n')


def test_accepted(server: ShareServer):
    """Test the whole conversation"""
    status, result = handle(server, 'request', code=server.code, name=' Anna \n<b> ')
    token = result['token']
    assert server.events == [('requested', token, 'Anna <b>', '192.168.1.9')]
    # Nothing can be sent before it is accepted
    assert handle(server, 'offer', token=token, sdp='v=0')[0] == 403
    assert handle(server, 'status', token=token)[1] == {'state': 'waiting'}
    server.decide(token, True)
    assert handle(server, 'offer', token=token, sdp='<script>')[0] == 403
    assert handle(server, 'offer', token=token, sdp='v=0 1')[1]['id'] == 1
    assert handle(server, 'offer', token=token, sdp='v=0 2')[1]['id'] == 2
    assert server.events[-1] == ('offered', token, 2, 'v=0 2')
    # The answer to the first offer is late
    server.set_answer(token, 1, 'v=0')
    assert handle(server, 'status', token=token)[1]['answer'] is None
    server.set_answer(token, 2, 'v=0')
    assert handle(server, 'status', token=token)[1]['answer'] == {'id': 2, 'sdp': 'v=0\r\n'}
    assert handle(server, 'stop', token=token)[1] == {'state': 'stopped'}
    assert server.events[-1] == ('stopped', token)
    assert handle(server, 'status', token=token)[0] == 404


def test_rejected(server: ShareServer):
    """Test that a rejected request cannot do anything"""
    token = handle(server, 'request', code=server.code)[1]['token']
    server.decide(token, False)
    server.decide(token, True)
    assert handle(server, 'offer', token=token, sdp='v=0')[0] == 403
    assert handle(server, 'status', token=token)[1] == {'state': 'rejected'}
    assert handle(server, 'status', token=token)[0] == 404


def test_token_of_somebody_else(server: ShareServer):
    """Test that a token only works from the computer which received it"""
    token = handle(server, 'request', code=server.code)[1]['token']
    server.decide(token, True)
    assert handle(server, 'offer', address='192.168.1.66', token=token, sdp='v=0')[0] == 404


def test_wrong_codes(server: ShareServer):
    """Test that the code cannot be guessed"""
    for _ in range(screenshare.MAX_ERRORS):
        assert handle(server, 'request', code='x')[0] == 403
    assert handle(server, 'request', code=server.code)[0] == 429
    assert server.events == []


def test_too_many_requests(server: ShareServer):
    """Test that the list cannot be filled"""
    results = [handle(server, 'request', f'10.0.0.{index}', code=server.code)[0]
               for index in range(screenshare.MAX_WAITING + 1)]
    assert results == [200] * screenshare.MAX_WAITING + [429]


def test_asked_again(server: ShareServer):
    """Test that a page which is opened again does not appear twice"""
    first = handle(server, 'request', code=server.code)[1]['token']
    second = handle(server, 'request', code=server.code)[1]['token']
    assert list(server.sharers) == [second]
    assert ('stopped', first) in server.events


def test_closed_page(server: ShareServer):
    """Test that who disappears is removed"""
    token = handle(server, 'request', code=server.code)[1]['token']
    server.remove_old_sharers()
    assert token in server.sharers
    server.sharers[token].last_time -= screenshare.TIMEOUT + 1
    server.remove_old_sharers()
    assert token not in server.sharers
    assert server.events[-1] == ('stopped', token)


def test_ended_app(server: ShareServer):
    """Test that a device which has closed its video and tells nothing more is removed soon"""
    token = handle(server, 'request', code=server.code)[1]['token']
    sharer = server.sharers[token]
    sharer.stream = stream = MagicMock()
    # An older video does not count
    server.end_stream(token, MagicMock())
    assert sharer.closed_time is None
    server.end_stream(token, stream)
    sharer.closed_time -= screenshare.ENDED_TIME + 1
    server.remove_old_sharers()
    assert token in server.sharers, 'It still asks, so it is only beginning again'
    sharer.last_time -= screenshare.ENDED_TIME + 1
    assert not server.is_silent(token)
    server.remove_old_sharers()
    assert server.events[-1] == ('stopped', token)


def test_silent_device(server: ShareServer):
    """Test that it is noticed when a device does not ask any more"""
    token = handle(server, 'request', code=server.code)[1]['token']
    assert not server.is_silent(token) and not server.is_silent('somebody else')
    server.sharers[token].last_time -= screenshare.SILENT_TIME + 1
    assert server.is_silent(token)
    handle(server, 'status', token=token)
    assert not server.is_silent(token)


def test_real_server(server: ShareServer):
    """Test the server with HTTPS, also while another connection does nothing"""
    server.start()
    url = f'https://127.0.0.1:{server.port}'
    session = requests.Session()
    session.trust_env = False
    session.verify = str(get_certificate([])[0])
    # The antivirus of some computers resets local connections
    session.mount('https://', requests.adapters.HTTPAdapter(
        max_retries=urllib3.Retry(5, allowed_methods=None, backoff_factor=0.1)))
    try:
        with socket.create_connection(('127.0.0.1', server.port)):
            page = session.get(url, timeout=5)
            assert page.status_code == 200 and 'getDisplayMedia' in page.text
            assert "frame-ancestors 'none'" in page.headers['Content-Security-Policy']
            assert session.get(f'{url}/../certificate.pem', timeout=5).status_code == 404
            assert session.post(f'{url}/request', json={'code': server.code}, timeout=5).json()['state'] == 'waiting'
            # Another site can only send plain text
            assert session.post(f'{url}/request', data=json.dumps({'code': server.code}),
                                headers={'Content-Type': 'text/plain'}, timeout=5).status_code == 400
            assert session.post(f'{url}/request', json=['x'], timeout=5).status_code == 400
            assert session.post(f'{url}/request', data='{', headers={'Content-Type': 'application/json'},
                                timeout=5).status_code == 400
        other = ShareServer(server.port, host='127.0.0.1')
        with pytest.raises(OSError):
            other.start()
    finally:
        server.stop()
    with pytest.raises(OSError):
        socket.create_connection(('127.0.0.1', server.port), timeout=1)


def test_no_plain_http(server: ShareServer):
    """Test that nothing is said without encryption"""
    server.start()
    try:
        with socket.create_connection(('127.0.0.1', server.port), timeout=3) as connection:
            connection.sendall(b'GET / HTTP/1.1\r\nHost: x\r\n\r\n')
            time.sleep(0.2)
            try:
                assert b'getDisplayMedia' not in connection.recv(65536)
            except (OSError, ssl.SSLError):
                pass
    finally:
        server.stop()


def test_page_is_complete():
    """Test that the page has its texts inside, so it needs only one connection"""
    handler = MagicMock(path='/')
    screenshare.ShareHandler.do_GET(handler)
    status, page, _ = handler.answer.call_args.args
    assert status == 200
    assert b'window.openlpTexts' in page and b'<script src=' not in page


def test_stream(server: ShareServer):
    """Test that a video arrives at the player as it was sent, after the wait which the user wants"""
    # GIVEN: Somebody with a ticket, on the real server
    server.streamed.connect(lambda *args: server.events.append(('streamed', *args)))
    server.start()
    server.delay = 0.3
    try:
        ticket = server.create_ticket()
        token = handle(server, 'request', address='127.0.0.1', ticket=ticket, kind='video')[1]['token']
        assert server.get_kind(token) == 'video'
        context = ssl.create_default_context()
        context.check_hostname, context.verify_mode = False, ssl.CERT_NONE

        def connect(value):
            """Open the connection as the app does"""
            connection = context.wrap_socket(socket.create_connection(('127.0.0.1', server.port), 5))
            connection.sendall(f'POST /stream HTTP/1.1\r\nHost: x\r\nX-OpenLP-Token: {value}\r\n\r\n'.encode())
            return connection, connection.recv(4096)

        # WHEN: Somebody else tries it, and then the right one sends something
        wrong, answer = connect('wrong')
        assert b' 403 ' in answer
        wrong.close()
        video, answer = connect(token)
        assert answer.startswith(b'HTTP/1.1 200 ') or answer.startswith(b'HTTP/1.0 200 ')
        # The signal comes from another thread
        QtCore.QCoreApplication.processEvents()
        event = server.events[-1]
        assert event[:2] == ('streamed', token)
        stream = event[2]
        begin = time.monotonic()
        video.sendall(b'first ')
        player = requests.get(stream.url, stream=True, timeout=5)
        first = next(player.iter_content(6))
        waited = time.monotonic() - begin
        content = bytes(range(256)) * 4000
        video.sendall(content)
        received = b''.join(next(player.iter_content(256000)) for _ in range(4))

        # THEN: It is the same, it was late as wanted, and nobody else can have it
        assert first == b'first ' and 0.25 < waited < 2
        assert received == content
        assert requests.get(stream.url, timeout=5).status_code == 404
        numbers = {'pictures': 60, 'lost': 0, 'name': '<b>', 'bitrate': 'x'}
        handle(server, 'status', address='127.0.0.1', token=token, numbers=numbers)
        assert server.get_numbers(token) == {'pictures': 60, 'lost': 0}

        # The operator ends it
        server.disconnect_sharer(token)
        assert stream.is_closed and not stream.feed(b'x')
        video.close()
    finally:
        server.stop()


def test_paused(server: ShareServer):
    """Test that the device can pause and go on, and is told when it was done in OpenLP"""
    # GIVEN: Somebody who is accepted
    server.paused.connect(lambda *values: server.events.append(('paused', *values)))
    token = handle(server, 'request', code=server.code, name='Anna')[1]['token']
    handle(server, 'status', token=token, paused=True)
    assert server.events[-1][0] == 'requested', 'Nobody can pause before it is accepted'
    server.decide(token, True)

    # WHEN: The device pauses, and asks again
    assert handle(server, 'status', token=token)[1]['paused'] is False
    assert handle(server, 'status', token=token, paused=True)[1]['paused'] is True
    assert handle(server, 'status', token=token, paused=True)[1]['paused'] is True
    assert handle(server, 'status', token=token, paused='no')[1]['paused'] is True

    # THEN: It is told once
    assert [event for event in server.events if event[0] == 'paused'] == [('paused', token, True)]

    # WHEN: It goes on in OpenLP
    server.set_paused(token, False)

    # THEN: The device should know it
    assert handle(server, 'status', token=token)[1]['paused'] is False


def test_resume(server: ShareServer, data_path: Path):
    """Test that a device can come back after OpenLP was closed, but not after somebody has ended the sharing"""
    # GIVEN: A device which shares, and an older one which can not come back
    first = handle(server, 'request', ticket=server.create_ticket(), resume='')[1]
    assert 'resume' not in handle(server, 'request', ticket=server.create_ticket())[1]

    # WHEN: OpenLP is closed, and the device comes back
    server.stop(is_closing=True)
    assert screenshare.resume_keys.is_known(first['resume'])
    second = handle(server, 'request', ticket=server.create_ticket(), resume=first['resume'])[1]

    # THEN: Only the new key works, and the file does not have it as it is
    assert not screenshare.resume_keys.is_known(first['resume'])
    assert screenshare.resume_keys.is_known(second['resume'])
    assert second['resume'] not in (data_path / 'screenshare' / 'resume.json').read_text()

    # WHEN: The operator ends it
    server.disconnect_sharer(second['token'])

    # THEN: It can not come back
    assert not screenshare.resume_keys.is_known(second['resume'])
    assert not screenshare.resume_keys.is_known(None)


def test_name_of_ticket(server: ShareServer):
    """Test that a page without a name has the one of its device, and that the name which it tells is preferred"""
    names = []
    server.trusted.connect(lambda token, name: names.append(name))
    handle(server, 'request', ticket=server.create_ticket('Windows - Chrome'), name='')
    handle(server, 'request', ticket=server.create_ticket('Android'), name='Pixel')
    assert names == ['Windows - Chrome', 'Pixel']


def test_replaced(server: ShareServer, data_path: Path):
    """Test that who is interrupted hears who shares now, and does not come back by itself"""
    first = handle(server, 'request', ticket=server.create_ticket(), resume='')[1]
    server.disconnect_sharer(first['token'], 'Tablet')
    assert handle(server, 'status', token=first['token'])[1] == {'state': 'stopped', 'by': 'Tablet'}
    assert not screenshare.resume_keys.is_known(first['resume'])


@pytest.mark.parametrize('content', ['', '[]', '{"a": "b"}', '{"a": 99999999999}'])
def test_resume_damaged_file(data_path: Path, content: str):
    """Test that a damaged file lets nobody in"""
    (data_path / 'screenshare').mkdir()
    (data_path / 'screenshare' / 'resume.json').write_text(content)
    assert screenshare.ResumeKeys()._load() == {}
