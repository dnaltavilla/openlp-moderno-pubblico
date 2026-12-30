##########################################################################
# OpenLP - Open Source Lyrics Projection                                 #
# ---------------------------------------------------------------------- #
# Copyright (c) 2025 OpenLP Developers                                   #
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
The :mod:`~openlp.plugins.obs_studio.lib.message_listener` module contains
the MessageListener class for the OBS Studio plugin.
"""
import logging
import queue
import threading

from openlp.core.common.registry import Registry
from openlp.plugins.obs_studio.lib.obs_studio_api import ObsStudioAPI

log = logging.getLogger(__name__)


class MessageListener():
    """
    This is the OBS Studio message listener that acts on events from the slide controller and
    passes the messages.

    OBS Studio is only contacted from a thread. When it is not running, Windows needs about four seconds to find out,
    and the slide on the screen must never wait for that.
    """
    log.info('MessageListener loaded')

    def __init__(self, host: str, port: int, password: str):
        self.client = None
        self.is_connected = False
        self.is_active = False
        self.__host = host
        self.__port = port
        self.__password = password
        self.__messages = queue.SimpleQueue()
        self.__thread = None
        self.__has_warned = False
        self.__setup()

    def __setup(self):
        """
        Setup the message listener.
        """
        # Messages are sent from core.ui.slidecontroller
        Registry().register_function('slidecontroller_slide_selected', self.slide_selected)

    def connect(self):
        """
        Connect to the OBS Studio WebSocket server. This can take a while, so do not call it from the GUI thread.
        """
        try:
            self.client = ObsStudioAPI(self.__host, self.__port, self.__password)
            self.is_connected = True
            self.__has_warned = False
            log.info("Connected successfully to OBS Studio.")
        except Exception as exception:
            # This is tried again with every slide, the log needs it only once
            log.log(logging.DEBUG if self.__has_warned else logging.WARNING,
                    "Failed to make a connection to OBS Studio: %s", exception)
            self.__has_warned = True

    def slide_selected(self, message):
        """
        Handle a message when a slide is selected for the live output.

        :param message: The message to handle.
        """
        if not self.is_active or not message[1]:
            return
        slide = message[0]
        self.__messages.put(f"type: {slide.name}, title: {slide.title}, slide: {message[2] + 1}, notes: {slide.notes}")
        if self.__thread is None:
            self.__thread = threading.Thread(target=self.__run, name='obs_studio', daemon=True)
            self.__thread.start()

    def __run(self):
        """
        Send the messages, until there is a None
        """
        while (message := self.__messages.get()) is not None:
            if not self.is_connected:
                self.connect()
                # Only the slide which is live now is interesting, not the ones shown while waiting for OBS Studio
                while not self.__messages.empty():
                    message = self.__messages.get()
                    if message is None:
                        break
                if message is None:
                    break
            if self.is_connected:
                self.__send(message)
        if self.is_connected:
            self.is_connected = False
            self.client.disconnect()
            log.info("Disconnected from OBS Studio.")

    def __send(self, message):
        """
        Send one message. OBS Studio may have been started again in the meantime, so a new connection is tried once.
        """
        for _ in range(2):
            try:
                self.client.send_advanced_scene_switcher_message(message)
                return
            except Exception as exception:
                log.error("Message could not be processed by OBS Studio: %s", exception)
                self.is_connected = False
                self.connect()
                if not self.is_connected:
                    return

    def finalise(self):
        """
        Finalise the message listener. The thread ends on its own, closing OpenLP does not wait for OBS Studio.
        """
        if self.__thread:
            self.__messages.put(None)
            self.__thread = None
