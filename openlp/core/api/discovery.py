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
Lets the app for Android find every OpenLP which is open in the local network, so that nobody has to write an address.

The app sends a question to a few fixed ports of the computers of its network, and each OpenLP answers with the name of
the computer and the port of its remote. The answer has nothing which the page of the remote does not show to everybody.
"""
import json
import logging
import socket
from secrets import token_hex

from openlp.core.common.applocation import get_separate_name
from openlp.core.common.registry import Registry
from openlp.core.lib.screenshare import is_local_address
from openlp.core.threading import ThreadWorker, run_thread
from openlp.core.version import get_version

log = logging.getLogger(__name__)

# More than one OpenLP can be open on a computer, and each of them needs a port of its own. The app asks all of them:
# they are the same in Discovery.java
PORTS = (4320, 4321, 4322)
QUESTION = b'OPENLP-WHO-IS-THERE 1'
THREAD_NAME = 'discovery'


class DiscoveryWorker(ThreadWorker):
    """
    Answers the apps which look for OpenLP
    """
    def __init__(self, address, port):
        """
        :param address: The address on which the remote can be reached, 0.0.0.0 for all of them
        :param port: The port of the remote
        """
        super().__init__()
        self.address = address
        self.port = port
        self.socket = None
        self.is_stopping = False
        # The same OpenLP can be found on more than one address, and the app shows it once
        self.id = token_hex(8)

    def get_answer(self):
        """
        Get what the app shows in its list

        :rtype: bytes
        """
        return json.dumps({'openlp': get_separate_name() or 'OpenLP', 'computer': socket.gethostname(),
                           'version': get_version()['version'], 'port': self.port, 'id': self.id}).encode('utf-8')

    def open_socket(self):
        """
        Take the first port which no other OpenLP uses

        :return: The socket, or None if there is none
        """
        host = self.address if self.address.startswith('127.') else ''
        for port in PORTS:
            connection = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            try:
                if hasattr(socket, 'SO_EXCLUSIVEADDRUSE'):
                    connection.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
                connection.bind((host, port))
                # The thread looks from time to time if it has to stop
                connection.settimeout(0.5)
                return connection
            except OSError:
                connection.close()
        return None

    def start(self):
        """
        Answer until OpenLP is closed
        """
        # It can take a second to find out the version, and nobody should wait for that
        answer = self.get_answer()
        self.socket = self.open_socket()
        if self.socket is None:
            log.warning('The app can not find this OpenLP by itself, as the ports %s are in use', PORTS)
        else:
            while not self.is_stopping:
                try:
                    question, sender = self.socket.recvfrom(256)
                    if question == QUESTION and is_local_address(sender[0]):
                        self.socket.sendto(answer, sender)
                except OSError:
                    # Nobody has asked, or who has asked is no longer there
                    continue
            self.socket.close()
        self.quit.emit()

    def stop(self):
        """
        Stop to answer
        """
        self.is_stopping = True


def start_discovery():
    """
    Answer the apps which look for OpenLP, in a thread
    """
    settings = Registry().get('settings')
    run_thread(DiscoveryWorker(settings.value('api/ip address'), settings.value('api/port')), THREAD_NAME)
