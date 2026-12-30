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
The :mod:`~openlp.core.lib.guests` module shows the live verse and its translation on the phones of the guests.

It has a small server of its own, on another port than the web remote: it only sends the words, and there is nothing in
it which can control or change OpenLP. The page and its messages use the same port and nothing outside of the local
network.
"""
import asyncio
import http
import json
import logging
import urllib.parse
from collections import Counter
from pathlib import Path

from PySide6 import QtCore

from openlp.core.lib.screenshare import is_local_address
from openlp.core.lib.translation import get_words
from openlp.core.threading import ThreadWorker

log = logging.getLogger(__name__)

PAGE_PATH = Path(__file__).parent.parent / 'api' / 'pages' / 'guests.html'
MAX_GUESTS = 500
# The user wants a translation of the text, and not the Bible in this language
NO_BIBLE = '-'
# Browsers do not need more to choose a language
MAX_MESSAGE = 200


def get_row_words(item):
    """
    Find out which words are on every slide of an item

    :param item: The service item
    :return: For every slide, the lines it shows, all the lines of its verse and the number of the first line it shows.
             A verse has more slides than one when it does not fit.
    """
    result = []
    for slide, count in zip(item.slides, item.page_counts):
        lines = get_words(slide['text'])
        is_title = 'songs_first_slide_type' in (slide.get('metadata') or {})
        first = 0
        for page in item.display_slides[len(result):len(result) + count]:
            words = get_words(page['text'])
            is_known = not is_title and lines[first:first + len(words)] == words
            result.append((words, lines if is_known else [], first))
            first += len(words)
    return result


class GuestWorker(ThreadWorker):
    """
    The server of the guests. One thread is enough for all of them, as it only has something to do when the slide
    changes.
    """
    # How many guests there are for every language
    guests_changed = QtCore.Signal(object)
    # The port can not be used
    failed = QtCore.Signal(str)
    started = QtCore.Signal()

    def __init__(self, port, message, host='0.0.0.0'):
        """
        :param port: The port of the server
        :param message: What the guests see at first, as text
        :param host: The address where it listens
        """
        super().__init__()
        self.port = port
        self.host = host
        self.message = message
        self.guests = {}
        self.loop = None
        self.stop_event = None
        self.is_stopped = False
        self.is_telling = False

    def start(self):
        """
        Run the server until it is stopped
        """
        try:
            asyncio.run(self._serve())
        except OSError as error:
            log.exception('Unable to start the server of the guests')
            self.failed.emit(str(error))
        except Exception as error:
            log.exception('The server of the guests has stopped')
            self.failed.emit(str(error) or type(error).__name__)
        self.quit.emit()

    async def _serve(self):
        """
        The server
        """
        from websockets.asyncio.server import ServerConnection, serve

        class Connection(ServerConnection):
            """
            After an answer which is not a connection for messages, websockets closes at once, and then the answer can
            get lost. Here the guest closes the connection when everything has arrived.
            """
            def connection_made(self, transport):
                self.page_received = asyncio.get_running_loop().create_future()
                super().connection_made(transport)

            def eof_received(self):
                if not self.is_page:
                    return super().eof_received()
                if not self.page_received.done():
                    self.page_received.set_result(None)
                # The connection stays open until websockets closes it, or it would be closed twice
                return True

            def connection_lost(self, exc):
                if not self.page_received.done():
                    self.page_received.set_result(None)
                super().connection_lost(exc)

            @property
            def is_page(self):
                return self.response is not None and self.response.status_code != 101

            def send_data(self):
                if not self.is_page:
                    super().send_data()
                    return
                for data in self.protocol.data_to_send():
                    # What is empty would close the connection
                    if data:
                        self.transport.write(data)

            async def handshake(self, *args, **kwargs):
                await super().handshake(*args, **kwargs)
                if self.is_page:
                    await asyncio.wait([self.page_received], timeout=3)

        self.page = PAGE_PATH.read_bytes()
        self.stop_event = asyncio.Event()
        self.loop = asyncio.get_running_loop()
        self.loop.set_exception_handler(self._on_loop_error)
        if self.is_stopped:
            return
        async with serve(self._handle, self.host, self.port, create_connection=Connection,
                         process_request=self._process_request, compression=None,
                         max_size=MAX_MESSAGE, max_queue=4, open_timeout=10, ping_interval=30, ping_timeout=30,
                         close_timeout=1, server_header=None, logger=logging.getLogger('websockets')):
            self.started.emit()
            await self.stop_event.wait()

    @staticmethod
    def _on_loop_error(loop, context):
        """
        Programs which filter the network, like AdGuard, take connections away while they are being closed. This happens
        for every page and harms nobody, so it must not fill the log.
        """
        if isinstance(context.get('exception'), (OSError, asyncio.InvalidStateError)):
            log.debug('A guest has gone: %s', context['exception'])
        else:
            loop.default_exception_handler(context)

    def stop(self):
        """
        Stop the server, from any thread
        """
        self.is_stopped = True
        self._call(lambda: self.stop_event.set())

    def publish(self, message):
        """
        Send something new to every guest, from any thread

        :param message: The text
        """
        self.message = message
        self._call(self._broadcast)

    def _call(self, function):
        """
        Call a function in the thread of the server
        """
        try:
            if self.loop:
                self.loop.call_soon_threadsafe(function)
        except RuntimeError:
            # It has just been stopped
            pass

    def _broadcast(self):
        """
        Send the message without waiting for the slow ones
        """
        from websockets.asyncio.server import broadcast
        broadcast(self.guests, self.message)

    def _process_request(self, connection, request):
        """
        Answer with the page, or go on with the connection for the messages
        """
        address = (connection.remote_address or ('',))[0]
        path = request.path.split('?')[0]
        if not is_local_address(address):
            return self._answer(http.HTTPStatus.FORBIDDEN)
        if path == '/':
            return self._answer(http.HTTPStatus.OK, self.page)
        if path != '/live':
            return self._answer(http.HTTPStatus.NOT_FOUND)
        origin = request.headers.get('Origin')
        if origin and urllib.parse.urlsplit(origin).netloc != request.headers.get('Host'):
            return self._answer(http.HTTPStatus.FORBIDDEN)
        if len(self.guests) >= MAX_GUESTS:
            return self._answer(http.HTTPStatus.SERVICE_UNAVAILABLE)

    @staticmethod
    def _answer(status, content=b''):
        """
        Make an answer of the web server
        """
        from websockets.datastructures import Headers
        from websockets.http11 import Response
        return Response(status.value, status.phrase, Headers({
            'Content-Type': 'text/html; charset=utf-8', 'Content-Length': str(len(content)), 'Connection': 'close',
            'Cache-Control': 'no-store', 'X-Content-Type-Options': 'nosniff', 'Referrer-Policy': 'no-referrer',
            'X-Frame-Options': 'DENY',
            'Content-Security-Policy': "default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; "
                                       "connect-src 'self' ws:"}), content)

    async def _handle(self, connection):
        """
        A guest is there. The only thing which can arrive is the language.
        """
        from websockets.exceptions import ConnectionClosed
        self.guests[connection] = ''
        self._tell_guests()
        try:
            await connection.send(self.message)
            async for message in connection:
                if isinstance(message, str) and len(message) <= 10:
                    self.guests[connection] = message
                    self._tell_guests()
        except ConnectionClosed:
            pass
        finally:
            del self.guests[connection]
            self._tell_guests()

    def _tell_guests(self):
        """
        Tell how many guests there are, but not every time when many come at once
        """
        def tell():
            """Tell it now"""
            self.is_telling = False
            self.guests_changed.emit(Counter(self.guests.values()))

        if not self.is_telling:
            self.is_telling = True
            self.loop.call_later(0.3, tell)


def make_message(title, languages, lines=(), translations=None, source='', notes=None):
    """
    Make the text which is sent to the guests

    :param title: The title of the item
    :param languages: The codes and the names of the languages they can choose
    :param lines: The lines of the slide
    :param translations: The lines in every language, by the code of the language
    :param source: The language of the text
    :param notes: Where the words come from, by the code of the language. An empty text is a translation of a Bible.
    """
    return json.dumps({'title': title, 'languages': languages, 'lines': list(lines), 'source': source,
                       'translations': translations or {}, 'notes': notes or {}}, ensure_ascii=False)
