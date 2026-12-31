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
Package to test the openlp.plugins.planningcenter.lib.planningcenter_api package.
"""
import datetime
import http.server
import os
import ssl
import threading
from email.message import EmailMessage
from pathlib import Path
from urllib.error import HTTPError, URLError
from unittest.mock import MagicMock, patch

import pytest

from openlp.plugins.planningcenter.lib.planningcenter_api import PlanningCenterAPI

TEST_PATH = os.path.abspath(
    os.path.join(os.path.dirname(__file__), '..', '..', '..', '..', 'resources', 'planningcenter'))


@pytest.fixture
def api() -> PlanningCenterAPI:
    yield PlanningCenterAPI('application_id', 'secret')


def test_init():
    """
    Test that the api class can be instantiated with an application_id and secret
    """
    # GIVEN: A PlanningCenterAPI Class
    # WHEN:  __init__ is called with an application id and secret
    api = PlanningCenterAPI('application_id', 'secret')
    # THEN: airplane mode should be false
    assert api.airplane_mode is False, 'Class init without airplane mode'


@patch('openlp.plugins.planningcenter.lib.planningcenter_api.os.path.isdir')
def test_init_with_airplane_mode(mocked_isdir: MagicMock):
    """
    Test that the api class can be instantiated with an application_id and secret
    """
    # GIVEN: A PlanningCenterAPI Class
    mocked_isdir.return_value = True
    # WHEN:  __init__ is called with an application id and secret and airplane_dir mocked
    api = PlanningCenterAPI('application_id', 'secret')
    # THEN: airplane mode should be true
    assert api.airplane_mode is True, 'Class init with airplane mode'


@patch('openlp.plugins.planningcenter.lib.planningcenter_api.os.path.isdir')
@patch('openlp.plugins.planningcenter.lib.planningcenter_api.urllib.request.build_opener')
@patch('openlp.plugins.planningcenter.lib.planningcenter_api.open')
def test_get_from_services_api(mocked_open: MagicMock, mocked_opener: MagicMock, mocked_isdir: MagicMock,
                               api: PlanningCenterAPI):
    """
    Test that the get_from_services_api can be called in airplane mode
    """
    # GIVEN: A PlanningCenterAPI Class
    mocked_isdir.return_value = True
    mocked_opener.return_value.open.return_value.read.return_value = '{"foo" : "bar"}'.encode(encoding='utf8')
    # WHEN:  get_from_services_api is called with empty string as input ('') and airplane mode enabled
    result = api.get_from_services_api('test')
    # THEN: we should get back the return value we mocked
    assert result['foo'] == 'bar', 'get_from_services_api returns correct value'


def test_check_credentials_returns_empty_string_for_bad_credentials(api: PlanningCenterAPI):
    """
    Test that check_credentials returns an empty string if authentication fails
    """
    # GIVEN: A PlanningCenterAPI Class with mocked out get_from_services_api that returns a 401 (http auth) error
    with patch.object(api, 'get_from_services_api') as mocked_get_services:
        mocked_get_services.side_effect = HTTPError(None, 401, None, None, None)
        # WHEN: check_credentials is called
        result = api.check_credentials()
    # THEN: we have an empty string returns
    assert result == '', 'return string is empty for bad authentication'


def test_check_credentials_raises_other_exceptions(api: PlanningCenterAPI):
    # GIVEN: A PlanningCenterAPI Class with mocked out get_from_services_api that returns a 400 error
    with patch.object(api, 'get_from_services_api') as mocked_get_services:
        mocked_get_services.side_effect = HTTPError(None, 300, None, None, None)
        # WHEN: check_credentials is called in a try block
        with pytest.raises(HTTPError) as exc:
            api.check_credentials()
    # THEN: we received an exception with code of 300
    assert exc.value.code == 300, 'correct exception is raised from check_credentials'


@patch('openlp.plugins.planningcenter.lib.planningcenter_api.os.path.isdir')
@patch('openlp.plugins.planningcenter.lib.planningcenter_api.urllib.request.build_opener')
@patch('openlp.plugins.planningcenter.lib.planningcenter_api.open')
def test_check_credentials_pass(mocked_open: MagicMock, mocked_opener: MagicMock, mocked_isdir: MagicMock,
                                api: PlanningCenterAPI):
    """
    Test that check_credentials can be called in airplane mode
    """
    # GIVEN: A PlanningCenterAPI Class
    mocked_isdir.return_value = True
    mocked_opener.return_value.open.return_value.read.return_value = \
        '{"data": {"attributes": {"name": "jpk"}}}'.encode(encoding='utf8')
    # WHEN:  get_from_services_api is called with empty string as input ('') and airplane mode enabled
    result = api.check_credentials()
    # THEN: Check credentials returns our mocked value
    assert result == 'jpk', 'check_credentials returns correct value for pass'


@patch('openlp.plugins.planningcenter.lib.planningcenter_api.urllib.request.build_opener')
def test_get_from_services_api_uses_default_auth_path(mocked_build_opener: MagicMock, api: PlanningCenterAPI):
    """
    Test that get_from_services_api uses the default opener auth path on success.
    """
    # GIVEN: opener auth succeeds directly
    mocked_build_opener.return_value.open.return_value.read.return_value = '{"foo": "bar"}'.encode('utf8')
    with patch.object(api, '_open_with_preemptive_basic_auth') as mocked_fallback:
        # WHEN: get_from_services_api is called
        result = api.get_from_services_api('test')
    # THEN: fallback auth should not be used
    assert result['foo'] == 'bar', 'default opener auth should return decoded payload'
    mocked_fallback.assert_not_called()


@patch('openlp.plugins.planningcenter.lib.planningcenter_api.urllib.request.build_opener')
def test_get_from_services_api_falls_back_without_basic_challenge(mocked_build_opener: MagicMock,
                                                                  api: PlanningCenterAPI):
    """
    Test that get_from_services_api falls back to preemptive auth when 401 has no Basic challenge.
    """
    # GIVEN: opener auth returns HTTP 401 without a Basic challenge header
    headers = EmailMessage()
    headers.add_header('WWW-Authenticate', 'Bearer realm="PlanningCenter"')
    http_error = HTTPError(api.api_url + 'test', 401, 'Unauthorized', headers, None)
    mocked_build_opener.return_value.open.side_effect = http_error
    fallback_response = MagicMock()
    fallback_response.read.return_value = '{"foo": "bar"}'.encode('utf8')
    with patch.object(api, '_open_with_preemptive_basic_auth', return_value=fallback_response) as mocked_fallback:
        # WHEN: get_from_services_api is called
        result = api.get_from_services_api('test')
    # THEN: fallback auth should be used once
    assert result['foo'] == 'bar', 'fallback auth should return decoded payload'
    mocked_fallback.assert_called_once_with(api.api_url + 'test')


@patch('openlp.plugins.planningcenter.lib.planningcenter_api.urllib.request.build_opener')
def test_get_from_services_api_raises_with_basic_challenge(mocked_build_opener: MagicMock, api: PlanningCenterAPI):
    """
    Test that get_from_services_api does not fallback when 401 includes Basic challenge.
    """
    # GIVEN: opener auth returns HTTP 401 with a Basic challenge header
    headers = EmailMessage()
    headers.add_header('WWW-Authenticate', 'Basic realm="PlanningCenter"')
    http_error = HTTPError(api.api_url + 'test', 401, 'Unauthorized', headers, None)
    mocked_build_opener.return_value.open.side_effect = http_error
    with patch.object(api, '_open_with_preemptive_basic_auth') as mocked_fallback:
        # WHEN: get_from_services_api is called
        with pytest.raises(HTTPError) as exc:
            api.get_from_services_api('test')
    # THEN: original HTTP 401 should be raised and fallback should not be used
    assert exc.value.code == 401, 'HTTP 401 should be re-raised for Basic auth challenge'
    mocked_fallback.assert_not_called()


@pytest.fixture
def false_server(tmp_path: Path):
    """
    A server which says to be Planning Center, with a certificate which nobody has confirmed
    """
    x509 = pytest.importorskip('cryptography.x509')
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, 'localhost')])
    now = datetime.datetime.now(datetime.timezone.utc)
    certificate = x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key()) \
        .serial_number(1).not_valid_before(now).not_valid_after(now + datetime.timedelta(days=1)) \
        .sign(key, hashes.SHA256())
    path = tmp_path / 'server.pem'
    path.write_bytes(certificate.public_bytes(serialization.Encoding.PEM) + key.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
    received = []

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            received.append(self.headers.get('Authorization'))
            self.send_response(200 if received[-1] else 401)
            self.end_headers()
            self.wfile.write(b'{}')

        def log_message(self, *args):
            pass

    server = http.server.HTTPServer(('127.0.0.1', 0), Handler)
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(path)
    server.socket = context.wrap_socket(server.socket, server_side=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f'https://127.0.0.1:{server.server_port}/', received
    server.shutdown()
    server.server_close()


@pytest.mark.parametrize('is_second_way', [False, True])
def test_false_server_gets_nothing(is_second_way: bool, false_server, api: PlanningCenterAPI):
    """
    Test that the key is not given to somebody who only says to be Planning Center
    """
    api.api_url, received = false_server
    # WHEN: Planning Center is asked, in both ways
    with pytest.raises(URLError) as error:
        api._open_with_preemptive_basic_auth(api.api_url) if is_second_way else api.get_from_services_api('')
    # THEN: The connection is refused before something is sent, and the rest of the program still checks who answers
    assert isinstance(error.value.reason, ssl.SSLCertVerificationError)
    assert received == []
    assert ssl._create_default_https_context is ssl.create_default_context
