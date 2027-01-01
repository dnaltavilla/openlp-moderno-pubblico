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
"""
Who is connected now. Every page of OpenLP, also inside of the apps, keeps one connection open for this: the computer
knows who is there, and the page knows at once when OpenLP is closed or cannot be reached any more.
"""
import asyncio
import json
import logging
import time
from dataclasses import dataclass
from threading import Lock

from websockets.exceptions import ConnectionClosed

from openlp.core.api.devices import find_device, get_device_name, get_name, is_suspended

log = logging.getLogger(__name__)

PATH = '/presence'
# What a page hears when OpenLP is closed. It is a message, as the end of a connection can arrive much later.
CLOSING = 'closed'
CLOSING_CODE = 1001
# What a page hears while the access of its device is taken away
SUSPENDED = 'suspended'
# How long the pages can keep OpenLP from closing, in seconds
CLOSING_TIME = .5
# Who only goes from one page to another does not leave. In seconds.
GRACE_TIME = 3
# The page says something every five seconds. A phone which sleeps is quiet, and it is not there.
SILENCE_TIME = 20


@dataclass
class Visitor:
    """
    A phone, a tablet or a browser
    """
    key: str
    device_id: str | None
    name: str
    connections: int = 0
    left: float = 0


class Presence:
    """
    Keeps the devices which are connected. The connections are in another thread than the one which asks for them.
    """
    def __init__(self):
        self.visitors = {}
        self.sockets = set()
        self.is_closing = False
        self._lock = Lock()

    def _enter(self, token, address, user_agent):
        """
        Somebody has opened a page

        :param token: The key of the page. It can be empty, as some pages do not need a login.
        :param address: The address in the network
        :param user_agent: How the browser presents itself
        """
        device_id = find_device(token) if token else None
        name = get_name(device_id) if device_id else get_device_name(user_agent)
        key = device_id or f'{address} {user_agent}'
        with self._lock:
            visitor = self.visitors.setdefault(key, Visitor(key, device_id, name))
            visitor.connections += 1
        return visitor

    def _leave(self, visitor):
        """
        A page was closed
        """
        with self._lock:
            visitor.connections -= 1
            visitor.left = time.monotonic()

    def get_visitors(self):
        """
        Get who is connected now
        """
        with self._lock:
            now = time.monotonic()
            for key, visitor in list(self.visitors.items()):
                if not visitor.connections and now - visitor.left > GRACE_TIME:
                    del self.visitors[key]
            return list(self.visitors.values())

    async def handle(self, websocket):
        """
        Stay connected to a page

        :param websocket: The connection. The first message has the key of the page, which is never in an address.
        """
        if self.is_closing:
            await self._say_goodbye(websocket)
            return
        self.sockets.add(websocket)
        visitor = None
        try:
            hello = json.loads(await asyncio.wait_for(websocket.recv(), SILENCE_TIME))
            token = hello.get('token') if isinstance(hello, dict) else None
            token = token if isinstance(token, str) else ''
            visitor = self._enter(token, websocket.remote_address[0],
                                  websocket.request.headers.get('User-Agent', ''))
            while True:
                await websocket.send(SUSPENDED if token and is_suspended(token) else '1')
                await asyncio.wait_for(websocket.recv(), SILENCE_TIME)
        except (ConnectionClosed, asyncio.TimeoutError, ValueError):
            log.debug('A page has left')
        finally:
            self.sockets.discard(websocket)
            if visitor:
                self._leave(visitor)

    @staticmethod
    async def _say_goodbye(websocket):
        """
        Tell a page that OpenLP is closed
        """
        try:
            await websocket.send(CLOSING)
            await websocket.close(CLOSING_CODE)
        except ConnectionClosed:
            log.debug('A page has left before OpenLP')

    async def close(self):
        """
        Tell every page that OpenLP is closed. Who comes back in the meantime hears the same.
        """
        self.is_closing = True
        if self.sockets:
            await asyncio.wait([asyncio.create_task(self._say_goodbye(websocket)) for websocket in self.sockets],
                               timeout=CLOSING_TIME)


presence = Presence()
