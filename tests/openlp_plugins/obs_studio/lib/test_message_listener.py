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
Test that OBS Studio gets the slides, and that nothing ever waits for it.
"""
import json
import socket
import threading
import time
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest
from websockets.sync.server import serve

from openlp.core.common.registry import Registry
from openlp.plugins.obs_studio.lib.message_listener import MessageListener
from openlp.plugins.obs_studio.lib.obs_studio_api import ObsStudioAPI

API = 'openlp.plugins.obs_studio.lib.message_listener.ObsStudioAPI'


def select(listener, number, is_live=True):
    """A slide goes live"""
    listener.slide_selected([SimpleNamespace(name='songs', title='Canto', notes=''), is_live, number])


def wait_for(condition):
    """Wait until something is true"""
    end = time.monotonic() + 5
    while not condition() and time.monotonic() < end:
        time.sleep(0.01)
    assert condition()


@pytest.fixture
def listener(registry: Registry):
    """A listener which is in use"""
    message_listener = MessageListener('localhost', 4455, 'secret')
    message_listener.is_active = True
    yield message_listener
    message_listener.finalise()


def test_slide_does_not_wait(listener: MessageListener):
    """OBS Studio is not running, which takes seconds to find out. The slides go on, and only the last one matters."""
    release = threading.Event()
    client = MagicMock()

    def connect(*args):
        release.wait(5)
        return client
    with patch(API, side_effect=connect):
        start = time.monotonic()
        for number in range(5):
            select(listener, number)
        assert time.monotonic() - start < 0.5
        client.send_advanced_scene_switcher_message.assert_not_called()
        release.set()
        wait_for(lambda: client.send_advanced_scene_switcher_message.called)
        wait_for(lambda: 'slide: 5,' in client.send_advanced_scene_switcher_message.call_args.args[0])
        assert client.send_advanced_scene_switcher_message.call_count == 1

        # Once it is connected every slide is sent
        select(listener, 0)
        select(listener, 1)
        wait_for(lambda: client.send_advanced_scene_switcher_message.call_count == 3)


@pytest.mark.parametrize('is_active, is_live', [(False, True), (True, False)])
def test_not_used(is_active: bool, is_live: bool, listener: MessageListener):
    """Nothing is sent for the preview, or when the plugin is not active"""
    listener.is_active = is_active
    with patch(API) as mocked_api:
        select(listener, 0, is_live)
        time.sleep(0.05)
    mocked_api.assert_not_called()


def test_connects_again(listener: MessageListener):
    """OBS Studio has been started again: the slide is sent with a new connection"""
    old, new = MagicMock(), MagicMock()
    old.send_advanced_scene_switcher_message.side_effect = [None, OSError('closed')]
    with patch(API, side_effect=[old, new]):
        select(listener, 0)
        wait_for(lambda: old.send_advanced_scene_switcher_message.call_count == 1)
        select(listener, 1)
        wait_for(lambda: new.send_advanced_scene_switcher_message.called)
    assert 'slide: 2,' in new.send_advanced_scene_switcher_message.call_args.args[0]


def test_finalise(listener: MessageListener):
    """The connection is closed at the end"""
    client = MagicMock()
    with patch(API, return_value=client):
        select(listener, 0)
        wait_for(lambda: client.send_advanced_scene_switcher_message.called)
        listener.finalise()
        wait_for(lambda: client.disconnect.called)


@pytest.mark.parametrize('has_password', [True, False])
def test_api(has_password: bool):
    """The messages reach a real server, with or without a password in OBS Studio"""
    received = []

    def handle(connection):
        hello = {'obsWebSocketVersion': '5.0'}
        if has_password:
            hello['authentication'] = {'salt': 'salt', 'challenge': 'challenge'}
        connection.send(json.dumps({'op': 0, 'd': hello}))
        received.append(json.loads(connection.recv()))
        connection.send(json.dumps({'op': 2, 'd': {}}))
        received.append(json.loads(connection.recv()))
    with socket.socket() as probe:
        probe.bind(('127.0.0.1', 0))
        port = probe.getsockname()[1]
    with serve(handle, '127.0.0.1', port) as server:
        threading.Thread(target=server.serve_forever, daemon=True).start()
        api = ObsStudioAPI('127.0.0.1', port, 'secret')
        api.send_advanced_scene_switcher_message('Hello')
        wait_for(lambda: len(received) == 2)
        api.disconnect()
        server.shutdown()
    assert ('authentication' in received[0]['d']) is has_password
    assert received[1]['d']['requestData']['requestData'] == {'message': 'Hello'}
