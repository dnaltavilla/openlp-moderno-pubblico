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
Tests for the devices which ask to be let in
"""
from unittest.mock import patch

import pytest
from flask.testing import FlaskClient

from openlp.core.api import access
from openlp.core.api.devices import get_devices, is_paired_device
from openlp.core.common.registry import Registry
from openlp.core.common.settings import Settings
from openlp.core.ui.notices import AccessRequestForm

URL = '/api/v2/core/access'


@pytest.fixture(autouse=True)
def no_requests():
    """Every test begins and ends without requests"""
    access.clear()
    yield
    access.clear()


@pytest.fixture
def told():
    """The notices for the user of the computer"""
    with patch('openlp.core.api.versions.v2.core.tell') as mocked_tell:
        yield mocked_tell


def answer(client, secret):
    """Ask for the answer as the page does"""
    return client.post(f'{URL}/answer', json={'request': secret}).get_json()


def test_allowed(flask_client: FlaskClient, settings: Settings, told):
    """A device gets its own key once, after the user has allowed it"""
    data = flask_client.post(URL).get_json()
    request_id = told.call_args.kwargs['request']
    assert access.find_waiting(request_id).number == data['number']
    assert answer(flask_client, data['request']) == {'state': 'waiting'}
    assert get_devices() == []
    assert access.decide(request_id, True, 'Tablet of the choir')
    result = answer(flask_client, data['request'])
    assert result['state'] == 'allowed'
    assert is_paired_device(result['token'])
    assert [device['name'] for device in get_devices()] == ['Tablet of the choir']
    assert answer(flask_client, data['request']) == {'state': 'expired'}


def test_refused(flask_client: FlaskClient, settings: Settings, told):
    """Who was sent away gets no key, and can not ask again at once"""
    data = flask_client.post(URL).get_json()
    access.decide(told.call_args.kwargs['request'], False)
    assert answer(flask_client, data['request']) == {'state': 'denied'}
    assert get_devices() == []
    assert flask_client.post(URL).status_code == 429


def test_only_the_secret_reads_the_answer(flask_client: FlaskClient, settings: Settings, told):
    """The id and the number, which others could see, are not enough"""
    data = flask_client.post(URL).get_json()
    request_id = told.call_args.kwargs['request']
    access.decide(request_id, True)
    for wrong in (request_id, data['number'], '', None, 7, ['x']):
        assert answer(flask_client, wrong) == {'state': 'expired'}
    assert get_devices() == []


def test_answer_only_for_the_same_address(flask_client: FlaskClient, settings: Settings, told):
    """The secret does not help somebody else"""
    data = flask_client.post(URL).get_json()
    access.decide(told.call_args.kwargs['request'], True)
    result = flask_client.post(f'{URL}/answer', json={'request': data['request']},
                               environ_base={'REMOTE_ADDR': '192.168.1.77'}).get_json()
    assert result == {'state': 'expired'}
    assert get_devices() == []


def test_cancelled(flask_client: FlaskClient, settings: Settings, told):
    """The device does not want it any more, so nothing can be allowed"""
    data = flask_client.post(URL).get_json()
    assert flask_client.delete(URL, json={'request': data['request']}).status_code == 204
    assert access.decide(told.call_args.kwargs['request'], True) is False


def test_off_and_from_outside(flask_client: FlaskClient, settings: Settings, told):
    """The user can switch it off, and it is only for the local network"""
    assert flask_client.post(URL, environ_base={'REMOTE_ADDR': '8.8.8.8'}).status_code == 403
    Registry().get('settings_thread').setValue('api/access requests', False)
    assert flask_client.post(URL).status_code == 403
    told.assert_not_called()


def test_limits():
    """There is one request for every address and never many of them, and they end"""
    first = access.ask('a', '10.0.0.1')[1]
    second = access.ask('a', '10.0.0.1')[1]
    assert access.find_waiting(first.id) is None
    assert access.find_waiting(second.id) is second
    assert access.ask('b', '10.0.0.2') and access.ask('c', '10.0.0.3')
    assert access.ask('d', '10.0.0.4') is None
    with patch('openlp.core.api.access.time.monotonic', return_value=second.created + access.SILENCE_TIME + 1):
        assert access.find_waiting(second.id) is None
        assert access.decide(second.id, True) is False


def test_refused_too_often():
    """After some times the device can not ask any more"""
    now = 1000
    with patch('openlp.core.api.access.time.monotonic', side_effect=lambda: now):
        for _ in range(access.MOST_REFUSALS):
            access.decide(access.ask('a', '10.0.0.1')[1].id, False)
            assert access.is_blocked('10.0.0.1')
            now += access.BLOCK_TIME + 1
        assert access.ask('a', '10.0.0.1') is None
        assert access.ask('b', '10.0.0.2') is not None


@pytest.mark.parametrize('button, state', [('allow_button', access.ALLOWED), ('refuse_button', access.DENIED)])
def test_form(settings: Settings, button, state):
    """The window tells the number, and only one of its buttons lets the device in"""
    secret, request = access.ask('Phone', '10.0.0.1')
    form = AccessRequestForm(None, request)
    assert form.number_label.text() == request.number
    assert form.refuse_button.isDefault() and not form.allow_button.autoDefault()
    form.name_edit.setText('Anna')
    getattr(form, button).click()
    result, answered = access.take_answer(secret)
    assert result == state
    assert answered.name == ('Anna' if state == access.ALLOWED else 'Phone')


def test_form_closed(settings: Settings):
    """Closing the window lets nobody in"""
    secret, request = access.ask('Phone', '10.0.0.1')
    AccessRequestForm(None, request).close()
    AccessRequestForm(None, request).reject()
    assert access.take_answer(secret)[0] == access.DENIED
