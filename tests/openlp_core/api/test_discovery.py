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
Package to test the openlp.core.api.discovery package.
"""
import json
import socket
from threading import Thread
from time import sleep
from unittest.mock import MagicMock, patch

import pytest

from openlp.core.api import discovery
from openlp.core.api.discovery import DiscoveryWorker, start_discovery


@pytest.fixture
def ports():
    """Ports which are free here, as an OpenLP can be open on this computer"""
    sockets = [socket.socket(socket.AF_INET, socket.SOCK_DGRAM) for _ in range(2)]
    for connection in sockets:
        connection.bind(('127.0.0.1', 0))
    numbers = tuple(connection.getsockname()[1] for connection in sockets)
    for connection in sockets:
        connection.close()
    with patch.object(discovery, 'PORTS', numbers):
        yield numbers


def ask(port, question=discovery.QUESTION):
    """Ask more than once, as the app does, and get the answer or None. The first question can be lost by the system."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as connection:
        connection.settimeout(0.5)
        for _ in range(4):
            connection.sendto(question, ('127.0.0.1', port))
            try:
                return json.loads(connection.recv(1024))
            except OSError:
                continue
        return None


@pytest.fixture
def workers(ports):
    """Two OpenLP which are open on the same computer"""
    result = [DiscoveryWorker('127.0.0.1', 4316), DiscoveryWorker('127.0.0.1', 4326)]
    threads = []
    for worker in result:
        worker.quit = MagicMock()
        ready = worker.open_socket()
        with patch.object(worker, 'open_socket', return_value=ready):
            thread = Thread(target=worker.start)
            thread.start()
            while worker.socket is None:
                sleep(0.01)
        threads.append(thread)
    yield result
    for worker, thread in zip(result, threads):
        worker.stop()
        thread.join(5)
        assert not thread.is_alive(), 'It should end when OpenLP is closed'
        worker.quit.emit.assert_called_once_with()


def test_two_openlp(workers, ports):
    """Test that both OpenLP on the same computer are found, each with its port"""
    # WHEN: The app asks all the ports
    answers = [ask(port) for port in ports]

    # THEN: Both should have answered
    assert [answer['port'] for answer in answers] == [4316, 4326]
    assert answers[0]['id'] != answers[1]['id']
    assert answers[0]['openlp'] == 'OpenLP'
    assert answers[0]['computer'] == socket.gethostname()


def test_other_question(workers, ports):
    """Test that there is no answer to something else"""
    assert ask(ports[0]) is not None
    assert ask(ports[0], b'hello') is None


def test_other_network(workers, ports):
    """Test that nobody outside of the local network gets an answer"""
    assert ask(ports[0]) is not None
    with patch.object(discovery, 'is_local_address', return_value=False):
        assert ask(ports[0]) is None


def test_name_of_separate(ports):
    """Test that the OpenLP which is beside another one can be recognized"""
    with patch.object(discovery, 'get_separate_name', return_value='OpenLP Separato'):
        assert json.loads(DiscoveryWorker('0.0.0.0', 4326).get_answer())['openlp'] == 'OpenLP Separato'


def test_no_port():
    """Test that OpenLP works when all the ports are in use"""
    # GIVEN: No port can be used
    worker = DiscoveryWorker('127.0.0.1', 4316)
    worker.quit = MagicMock()

    # WHEN: It is started
    with patch.object(worker, 'open_socket', return_value=None):
        worker.start()

    # THEN: The thread should end
    worker.quit.emit.assert_called_once_with()


@patch('openlp.core.api.discovery.run_thread')
def test_start(mocked_run_thread, settings):
    """Test that the port of the remote is told"""
    # GIVEN: Another port
    settings.setValue('api/port', 4999)

    # WHEN: It is started
    start_discovery()

    # THEN: It should be in the answer
    assert json.loads(mocked_run_thread.call_args[0][0].get_answer())['port'] == 4999
