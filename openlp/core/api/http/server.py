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
The :mod:`http` module contains the API web server. This is a lightweight web server used by remotes to interact
with OpenLP. It uses JSON to communicate with the remotes.
"""
import logging
from secrets import token_hex

from waitress.channel import HTTPChannel
from waitress.server import create_server
from waitress.task import WSGITask

from openlp.core.common.applocation import AppLocation
from openlp.core.common.mixins import LogMixin, RegistryProperties
from openlp.core.common.path import create_paths
from openlp.core.common.registry import Registry, RegistryBase
from openlp.core.lib.presenter import PresentationCleaner
from openlp.core.threading import ThreadWorker, run_thread

from openlp.core.api import app as application
from openlp.core.api.deploy import install_bundled_remote
from openlp.core.api.discovery import start_discovery

log = logging.getLogger(__name__)
# A presentation is the largest file which is sent. What is even larger is not received at all.
MAX_BODY_SIZE = 210 * 1024 * 1024


class KeepAliveTask(WSGITask):
    """
    Keeps the connection after an answer without content. Waitress closes it, and on Windows the client then often gets
    an error instead of the answer, although the command has been carried out.
    """
    def set_close_on_finish(self):
        """
        Close the connection after the answer, unless there is no reason to do it
        """
        is_empty = self.status.startswith(('204', '304')) and self.version == '1.1'
        if not is_empty or self.request.headers.get('CONNECTION', '').lower() == 'close':
            super().set_close_on_finish()


class HttpWorker(ThreadWorker):
    """
    A special Qt thread class to allow the HTTP server to run at the same time as the UI.
    """
    def __init__(self):
        """
        Initialize the HttpWorker.
        """
        super().__init__()
        self.server = None
        self.is_stopping = False

    def start(self):
        """
        Run the thread.
        """
        address = Registry().get('settings_thread').value('api/ip address')
        port = Registry().get('settings_thread').value('api/port')
        try:
            application.static_folder = str(AppLocation.get_section_data_path('remotes') / 'static')
            HTTPChannel.task_class = KeepAliveTask
            self.server = create_server(application, host=address, port=port, max_request_body_size=MAX_BODY_SIZE)
            self.server.run()
        except OSError:
            # The sockets are closed by another thread, which can happen while the server is about to wait for them
            if not self.is_stopping:
                log.exception('An error occurred when serving the application.')
        self.quit.emit()

    def stop(self):
        """
        A method to stop the worker.
        """
        self.is_stopping = True
        if hasattr(self, 'server'):
            # Loop through all the channels and close them to stop the server
            if hasattr(self.server, 'map'):
                channels = list(self.server.map.values())
            elif hasattr(self.server, '_map'):
                channels = list(self.server._map.values())
            else:
                channels = []
            for channel in channels:
                if hasattr(channel, 'close'):
                    channel.close()


class HttpServer(RegistryBase, RegistryProperties, LogMixin):
    """
    Wrapper round a http server instance.
    """
    def __init__(self, parent=None):
        """
        Initialize the http server.

        :param parent: The parent object.
        :type parent: openlp.core.mainwindow.MainWindow | None
        """
        super(HttpServer, self).__init__(parent)
        Registry().register('authentication_token', token_hex())

    def bootstrap_post_set_up(self):
        """
        Start the http server.
        """
        create_paths(AppLocation.get_section_data_path('remotes'))
        install_bundled_remote()
        self.presentation_cleaner = PresentationCleaner()
        if not Registry().get_flag('no_web_server'):
            worker = HttpWorker()
            run_thread(worker, 'http_server')
            start_discovery()
