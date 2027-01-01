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
The :mod:`~openlp.core.api` module provides the OpenLP API.
"""
import logging

from flask import Flask, jsonify, request
from flask_cors import CORS

from openlp.core.api.versions import v2
from openlp.core.api.lib import is_refused
from openlp.core.api.main import main_views

log = logging.getLogger(__name__)
app = Flask(__name__)
CORS(app)
# No command is as large as this. Where files are sent the login is checked first, and there are other limits.
MAX_REQUEST_SIZE = 2 * 1024 * 1024
# What is left for a device whose access was taken away: to find out about it, and to ask for it again
SUSPENDED_ENDPOINTS = ('core.system_information', 'core.language', 'core.ask_for_access', 'core.get_access_answer',
                       'core.cancel_access', 'core.forget_this_device', 'controller.controller_live_text')
FILE_ENDPOINTS = ('songs.read_photo', 'presenter.add_presentation')

app.register_blueprint(main_views)
v2.register_blueprints(app)


@app.before_request
def refuse_large_requests():
    """
    Refuse what is too large before it is read, because also who is not logged in can send it
    """
    if (request.content_length or 0) > MAX_REQUEST_SIZE and request.endpoint not in FILE_ENDPOINTS:
        return jsonify({'error': 'too-large'}), 413


@app.before_request
def refuse_suspended_devices():
    """
    A device whose access was taken away can only look, whether a login is needed or not
    """
    if request.path.startswith('/api/') and request.endpoint not in SUSPENDED_ENDPOINTS and is_refused():
        response = jsonify({'error': 'device-suspended'})
        # The pages offer to ask for the access, whatever they have tried
        response.headers['X-OpenLP-Access'] = 'suspended'
        return response, 403


@app.errorhandler(500)
def internal_server_error(error):
    """
    Logs an internal server error (HTTP 500).

    :return: The internal server error.
    :rtype: flask.Response
    """
    log.error('Unhandled HTTP error: %s', error)
    return 'Internal server error', 500
