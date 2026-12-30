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
The :mod:`~openlp.core.lib.videostream` module takes the video which another device sends, and gives it to the player of
this computer a little later. Nothing is thrown away: what the network delays arrives while the player still has enough.
"""
import http.server
import logging
import secrets
import threading
import time
from collections import deque

log = logging.getLogger(__name__)

# More than a minute of video. When the player does not take it for so long, something is wrong.
MAX_WAITING = 200 * 1024 * 1024


class VideoStream(object):
    """
    A video on its way from the network to the player. The player opens it as an address of this computer, which works
    once and only from here.
    """
    def __init__(self, delay=0):
        """
        :param delay: How long the player waits before it begins, in seconds
        """
        self.delay = delay
        # When the first part arrived
        self.start_time = None
        self.received = 0
        self.is_closed = False
        self._parts = deque()
        self._waiting = 0
        self._is_taken = False
        self._condition = threading.Condition()
        self._path = f'/{secrets.token_urlsafe(16)}.mkv'
        stream = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                stream._serve(self)

            def log_message(self, format, *args):
                log.debug(format, *args)

        class Server(http.server.ThreadingHTTPServer):
            daemon_threads = True

            def handle_error(self, request, client_address):
                # The player closes it whenever it wants
                log.debug('The player has closed the video', exc_info=True)

        self._server = Server(('127.0.0.1', 0), Handler)
        threading.Thread(target=self._server.serve_forever, name='videostream', daemon=True).start()

    @property
    def url(self):
        """
        Where the player finds it
        """
        return f'http://127.0.0.1:{self._server.server_address[1]}{self._path}'

    def feed(self, data):
        """
        Something has arrived

        :return: Whether more can come
        """
        with self._condition:
            if self.is_closed or self._waiting > MAX_WAITING:
                return False
            if self.start_time is None:
                self.start_time = time.monotonic()
            self._parts.append(data)
            self._waiting += len(data)
            self.received += len(data)
            self._condition.notify_all()
        return True

    def close(self):
        """
        Nothing comes any more, or nobody wants it any more
        """
        with self._condition:
            if self.is_closed:
                return
            self.is_closed = True
            self._parts.clear()
            self._condition.notify_all()
        threading.Thread(target=self._stop_server, daemon=True).start()

    def _stop_server(self):
        self._server.shutdown()
        self._server.server_close()

    def _serve(self, handler):
        """
        Give it to the player
        """
        with self._condition:
            is_allowed = handler.path == self._path and not self._is_taken
            self._is_taken = self._is_taken or is_allowed
        if not is_allowed:
            handler.send_response(404)
            handler.send_header('Content-Length', '0')
            handler.send_header('Connection', 'close')
            # In one piece, as a connection which is closed between two parts loses the second one
            handler.end_headers()
            self._end(handler.connection)
            return
        handler.send_response(200)
        handler.send_header('Content-Type', 'video/x-matroska')
        handler.send_header('Connection', 'close')
        handler.end_headers()
        while True:
            with self._condition:
                # The first part waits. From then on the player is always so much behind.
                while not self.is_closed and (not self._parts or self._get_wait() > 0):
                    self._condition.wait(self._get_wait() if self._parts else None)
                if self.is_closed:
                    return
                data = b''.join(self._parts)
                self._parts.clear()
                self._waiting = 0
            handler.wfile.write(data)

    @staticmethod
    def _end(connection):
        """
        Let the other side close the connection, as it knows how long the answer is. To close it here at once can
        throw away what is still on its way.
        """
        try:
            connection.settimeout(1)
            while connection.recv(4096):
                pass
        except OSError:
            # The other side was faster
            pass

    def _get_wait(self):
        """
        How long the player still has to wait for the begin
        """
        return self.start_time + self.delay - time.monotonic()
