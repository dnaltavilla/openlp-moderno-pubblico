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
Test the devices which do not have to log in again
"""
from unittest.mock import MagicMock, patch

import pytest

from openlp.core.api.devicelist import DeviceList
from openlp.core.api.devices import MOST_DEVICES, find_device, forget_all_devices, forget_device, get_device_name, \
    get_devices, get_name, is_paired_device, is_suspended, rename_device, set_suspended, trust_device
from openlp.core.common.registry import Registry
from openlp.core.common.settings import Settings
from openlp.core.state import State


def test_trust_and_forget(settings: Settings):
    """
    Test that a device is known until it is removed, and that its key can not be read from the settings
    """
    # GIVEN: Two devices
    first, second = trust_device('Phone'), trust_device('Tablet')
    # THEN: Both are known, and only the hashes are saved
    assert find_device(first) and find_device(second) and find_device(first) != find_device(second)
    saved = settings.value('api/trusted devices')
    assert first.split('.')[1] not in saved and second.split('.')[1] not in saved
    # WHEN: One is removed
    forget_device(find_device(first))
    # THEN: The other one still works
    assert find_device(first) is None
    assert [device['name'] for device in get_devices()] == ['Tablet']
    # WHEN: All of them are removed
    forget_all_devices()
    # THEN: Nobody gets in
    assert find_device(second) is None


@pytest.mark.parametrize('token', ['', '.', 'abc', 'abc.', '.abc', 'è.ù'])
def test_wrong_key(settings: Settings, token: str):
    """
    Test that a wrong key is refused, also with the right id
    """
    device_id = trust_device('Phone').split('.')[0]
    assert find_device(token) is None
    assert find_device(device_id) is None
    assert find_device(f'{device_id}.{token}') is None


def test_rename_and_limit(settings: Settings):
    """
    Test the names, and that there can not be more and more devices
    """
    for number in range(MOST_DEVICES + 5):
        token = trust_device(f'Phone {number}')
    assert len(get_devices()) == MOST_DEVICES
    rename_device(find_device(token), '  Anna  ')
    rename_device(find_device(token), ' ')
    assert 'Anna' in [device['name'] for device in get_devices()]


@pytest.mark.parametrize('user_agent, name', [
    ('Mozilla/5.0 (Linux; Android 10; K) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/134.0.0.0 Mobile Safari/537.36',
     'Android - Chrome'),
    ('Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 Version/17.0 Safari/604.1',
     'iPhone - Safari'),
    ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/134.0.0.0 Safari/537.36 Edg/134.0.0.0',
     'Windows - Edge'), ('', '?'),
    ('Mozilla/5.0 (Linux; Android 14; wv) Chrome/134 OpenLPDevice/Tel%20di%20Anna%3Cb%3E%0A', 'Tel di Annab'),
    ('Mozilla/5.0 (Linux; Android 14; wv) Chrome/134 OpenLPDevice/%20', 'Android - OpenLP')])
def test_get_device_name(user_agent: str, name: str):
    """
    Test the names which the devices get
    """
    assert get_device_name(user_agent) == name


def test_login_and_remember(flask_client, settings: Settings):
    """
    Test the login which is still valid after a restart, and its end
    """
    # GIVEN: A login of a device which has to be remembered
    settings.setValue('api/authentication enabled', True)
    Registry().register('authentication_token', 'first-start')
    login = {'username': 'openlp', 'password': 'password'}
    session = flask_client.post('/api/v2/core/login', json=login).get_json()['token']
    device = flask_client.post('/api/v2/core/login', json={**login, 'remember': True}).get_json()['token']
    assert session == 'first-start' and device != session

    def progress(token):
        return flask_client.post('/api/v2/service/progress', json={'action': 'next'},
                                 headers={'Authorization': token}).status_code

    # WHEN: OpenLP is started again
    Registry().remove('authentication_token')
    Registry().register('authentication_token', 'second-start')
    Registry().register('service_manager', MagicMock())
    # THEN: Only the device can go on, and it is not asked to log in
    assert [progress(session), progress(device), progress('')] == [401, 204, 401]
    system = flask_client.get('/api/v2/core/system', headers={'Authorization': device}).get_json()
    assert system['login_required'] is False
    assert flask_client.get('/api/v2/core/system').get_json()['login_required'] is True
    # A device which is not logged in can not become a trusted one, and one which is keeps its key
    assert flask_client.post('/api/v2/core/device').status_code == 401
    again = flask_client.post('/api/v2/core/device', headers={'Authorization': device}).get_json()['token']
    assert again == device and len(get_devices()) == 1
    # WHEN: It logs out
    assert flask_client.delete('/api/v2/core/device', headers={'Authorization': device}).status_code == 204
    # THEN: It has to log in again
    assert progress(device) == 401


def test_new_device_is_told_once(flask_client, settings: Settings):
    """
    Test that the computer asks for the name of a new device only, and that a known one keeps its key
    """
    # GIVEN: A device which logs in for the first time
    settings.setValue('api/authentication enabled', True)
    Registry().register('authentication_token', 'token')
    login = {'username': 'openlp', 'password': 'password', 'remember': True}
    with patch('openlp.core.api.versions.v2.core.tell') as mocked_tell, \
            patch('openlp.core.api.versions.v2.core.pairing.use_code', return_value=True):
        token = flask_client.post('/api/v2/core/pair', json={'code': '1'}).get_json()['token']
        device_id = find_device(token)
        mocked_tell.assert_called_once_with('new-device', device=device_id, name=get_name(device_id))
        assert is_paired_device(token)
        # WHEN: It comes again, now with the password
        rename_device(device_id, 'Anna')
        again = flask_client.post('/api/v2/core/login', json=login, headers={'Authorization': token})
        # THEN: It is the same one, with the rights of the password
        assert again.get_json()['token'] == token and mocked_tell.call_count == 1
        assert get_name(device_id) == 'Anna' and not is_paired_device(token)
        # WHEN: The user does not want to be asked
        settings.setValue('api/ask device name', False)
        flask_client.post('/api/v2/core/login', json=login)
        # THEN: The new device is only remembered
        assert mocked_tell.call_count == 1 and len(get_devices()) == 2


def test_suspended_device(flask_client, settings: Settings):
    """
    Test that a suspended device can only look, also where no login is needed, until it is allowed again
    """
    # GIVEN: Two devices, and no password
    settings.setValue('api/authentication enabled', False)
    token, other = trust_device('Phone'), trust_device('Tablet')
    device_id = find_device(token)
    url = '/api/v2/core/plugins'
    State().load_settings()
    assert flask_client.get(url, headers={'Authorization': token}).status_code == 200
    # WHEN: One is suspended
    set_suspended(device_id, True)
    # THEN: Only that one is refused, and its page is told why
    for method, path in (('post', 'controller/progress'), ('post', 'service/show'), ('delete', 'presenter/abc'),
                         ('put', 'songs/1'), ('post', 'presenter/share'), ('post', 'core/login'),
                         ('get', 'service/new'), ('get', 'plugins/songs/transpose-live-item/1'),
                         ('get', 'songs/innari?text=a')):
        answer = getattr(flask_client, method)('/api/v2/' + path, headers={'Authorization': token}, json={})
        assert answer.status_code == 403 and answer.headers['X-OpenLP-Access'] == 'suspended', path
    assert flask_client.get(url, headers={'Authorization': token}).status_code == 200
    assert is_suspended(token) and not is_suspended(other)
    assert flask_client.get(url, headers={'Authorization': other}).status_code == 200
    assert flask_client.get('/api/v2/core/system', headers={'Authorization': token}).status_code == 200
    assert [device.get('suspended', False) for device in sorted(get_devices(), key=lambda device: device['name'])] == \
        [True, False]
    # WHEN: It is allowed again
    set_suspended(device_id, False)
    # THEN: It goes on with the same key
    assert not is_suspended(token)
    assert flask_client.get(url, headers={'Authorization': token}).status_code == 200


def test_device_list(settings: Settings, registry: Registry):
    """
    Test the buttons below the list of the devices
    """
    # GIVEN: The list with two devices
    told = MagicMock()
    registry.register_function('device_suspended', told)
    tokens = [trust_device('Phone'), trust_device('Tablet')]
    widget = DeviceList()
    widget.load()
    assert not widget.suspend_button.isEnabled()
    # WHEN: One is suspended
    line = next(item for item in widget.get_items() if item.text(0) == 'Phone')
    line.setSelected(True)
    assert widget.suspend_button.text() == 'Suspend'
    widget.suspend_button.click()
    # THEN: The list tells it, what the device shares is ended, and the button gives the access back
    line = next(item for item in widget.get_items() if item.text(0) == 'Phone')
    assert line.isSelected() and 'Suspended' in line.text(2)
    told.assert_called_once_with(find_device(tokens[0]))
    assert widget.suspend_button.text() == 'Allow Again' and is_suspended(tokens[0])
    widget.suspend_button.click()
    assert not is_suspended(tokens[0]) and told.call_count == 1
    # WHEN: Both are selected and only one of them is suspended
    set_suspended(find_device(tokens[1]), True)
    widget.load()
    widget.tree.selectAll()
    # THEN: Both are suspended
    widget.suspend_button.click()
    assert all(is_suspended(token) for token in tokens)
    # WHEN: A new device is let in while the window is open
    trust_device('Laptop')
    widget.show_online()
    # THEN: It is in the list
    assert widget.tree.topLevelItemCount() == 3
