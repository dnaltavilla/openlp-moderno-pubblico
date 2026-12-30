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
Test the answers without content with a real server
"""
from threading import Thread
from unittest.mock import MagicMock, patch

import pytest
import requests
from flask import Flask
from waitress.channel import HTTPChannel
from waitress.server import create_server

from openlp.core.api.http.server import KeepAliveTask


@pytest.mark.parametrize('status', [204, 304])
def test_empty_answers_keep_the_connection(status: int):
    """Test that no answer is lost because the connection is closed too early"""
    app = Flask('test')
    app.add_url_rule('/empty', view_func=lambda: ('', status), methods=['POST'])
    with patch.object(HTTPChannel, 'task_class', KeepAliveTask):
        server = create_server(app, host='127.0.0.1', port=0)
        thread = Thread(target=server.run, daemon=True)
        thread.start()
        url = f'http://127.0.0.1:{server.effective_port}/empty'
        try:
            for _ in range(60):
                response = requests.post(url, json={}, timeout=5)
                assert response.status_code == status and 'Connection' not in response.headers
        finally:
            for channel in list(server._map.values()):
                channel.close()
            thread.join(5)


@pytest.mark.parametrize('status, version, connection, is_closed', [
    ('204 NO CONTENT', '1.1', '', False), ('204 NO CONTENT', '1.1', 'Close', True),
    ('304 NOT MODIFIED', '1.1', '', False), ('204 NO CONTENT', '1.0', '', True), ('200 OK', '1.1', '', True)])
def test_close_on_finish(status: str, version: str, connection: str, is_closed: bool):
    """Test that a connection is still closed when there is a reason"""
    request = MagicMock(version=version, headers={'CONNECTION': connection} if connection else {})
    task = KeepAliveTask(MagicMock(), request)
    task.status = status
    task.set_close_on_finish()
    assert task.close_on_finish is is_closed
