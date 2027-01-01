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
Core API v2 endpoints.
"""

import logging
import time
from threading import Lock

from flask import jsonify, request, abort, Blueprint
from PySide6 import QtCore

from openlp.core.api.lib import GuiThreadTimeout, get_request_data, is_logged_in, is_login_blocked, login_failed, \
    login_required, run_in_gui_thread
from openlp.core.api import access, pairing
from openlp.core.api.devices import allow_everything, find_device, forget_device, get_device_name, get_name, \
    set_suspended, trust_device
from openlp.core.common.i18n import LanguageManager
from openlp.core.common.registry import Registry
from openlp.core.lib.plugin import PluginStatus, StringContent
from openlp.core.lib.screenshare import is_local_address
from openlp.core.state import State
from openlp.core.ui.notices import tell

core = Blueprint('core', __name__)
log = logging.getLogger(__name__)
# How long a request waits for the picture of the live output, in seconds
IMAGE_TIMEOUT = 10
_image_lock = Lock()


@core.route('/display', methods=['POST'])
@login_required
def toggle_display():
    """
    Toggle the display state of the main display.

    returns: Empty response with status code 204.
    rtype: flask.Response
    """
    data = get_request_data()
    display = data.get('display', '').lower()
    if display not in ['hide', 'show', 'blank', 'theme', 'desktop']:
        abort(400)
    Registry().get('live_controller').slidecontroller_toggle_display.emit(display)
    return '', 204


@core.route('/plugins')
def plugin_list():
    """
    Get a list of active plugins that support searching.

    returns: JSON response containing the list of plugins.
    rtype: flask.Response
    """
    searches = []
    for plugin in State().list_plugins():
        if plugin.status == PluginStatus.Active and plugin.media_item and plugin.media_item.has_search:
            searches.append({'key': plugin.name, 'name': str(plugin.text_strings[StringContent.Name]['plural'])})
    return jsonify(searches)


@core.route('/shortcuts')
def shortcuts():
    """
    Get a list of all keyboard shortcuts.

    returns: JSON response containing the list of shortcuts.
    rtype: flask.Response
    """
    data = []
    settings = Registry().get('settings_thread')
    shortcut_prefix = 'shortcuts/'
    for key in settings.allKeys():
        if key.startswith(shortcut_prefix):
            data.append(
                {
                    'action': key.removeprefix(shortcut_prefix),
                    'shortcut': settings.value(key)
                }
            )
    return jsonify(data)


@core.route('/system')
def system_information():
    """
    Get system information.

    returns: JSON response containing system information.
    rtype: flask.Response
    """
    data = {}
    data['websocket_port'] = Registry().get('settings_thread').value('api/websocket port')
    # A device which is already logged in does not have to be asked again
    data['login_required'] = Registry().get('settings_thread').value('api/authentication enabled') and \
        not is_logged_in()
    data['api_version'] = 2
    data['api_revision'] = 8
    return jsonify(data)


@core.route('/language')
def language():
    """
    Get the current language.

    returns: JSON response containing the current language.
    rtype: flask.Response
    """
    current_language = LanguageManager.get_language()
    return jsonify({'language': current_language})


def _remember(is_paired):
    """
    Remember the device of this request. One which is remembered keeps its key and its name, and for a new one the
    computer asks for a name.

    :param is_paired: It was let in with a code, not with the password
    :return: The key of the device
    """
    token = request.headers.get('Authorization', '')
    device_id = find_device(token)
    if device_id:
        if not is_paired:
            allow_everything(device_id)
        return token
    token = trust_device(get_device_name(request.headers.get('User-Agent', '')), is_paired)
    if Registry().get('settings_thread').value('api/ask device name'):
        device_id = find_device(token)
        tell('new-device', device=device_id, name=get_name(device_id))
    return token


@core.route('/login', methods=['POST'])
def login():
    """
    Login to the API and get an authentication token. With "remember" the token is only for this device, and is still
    valid when OpenLP has been restarted.

    returns: JSON response containing the authentication token.
    rtype: flask.Response
    """
    data = get_request_data()
    if is_login_blocked():
        return '', 429
    username = data.get('username', '')
    password = data.get('password', '')
    if username == Registry().get('settings_thread').value('api/user id') and \
            password == Registry().get('settings_thread').value('api/password'):
        if data.get('remember') is True:
            return jsonify({'token': _remember(is_paired=False)})
        return jsonify({'token': Registry().get('authentication_token')})
    login_failed()
    log.error('Unauthorised Request for %s', username)
    return '', 401


@core.route('/pair', methods=['POST'])
def pair():
    """
    Trust a device which has a code from the screen of the operator, so that nobody has to type a password.

    returns: JSON response containing the authentication token of the device.
    rtype: flask.Response
    """
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        abort(400)
    if is_login_blocked():
        return '', 429
    if pairing.use_code(data.get('code')):
        return jsonify({'token': _remember(is_paired=True)})
    login_failed()
    return '', 401


@core.route('/access', methods=['POST'])
def ask_for_access():
    """
    A device asks the user of the computer to be let in, without a code or a password.

    returns: JSON response containing the secret for reading the answer, and the number which both sides show.
    rtype: flask.Response
    """
    address = request.remote_addr or ''
    if not is_local_address(address) or not Registry().get('settings_thread').value('api/access requests'):
        return jsonify({'error': 'access-off'}), 403
    result = access.ask(get_device_name(request.headers.get('User-Agent', '')), address)
    if result is None:
        return jsonify({'error': 'access-blocked'}), 429
    secret, access_request = result
    tell('access-request', request=access_request.id)
    return jsonify({'request': secret, 'number': access_request.number})


@core.route('/access/answer', methods=['POST'])
def get_access_answer():
    """
    A device asks if the user of the computer has decided. The secret is in the data, as addresses can be logged.

    returns: JSON response containing the state, and the authentication token when the device was let in.
    rtype: flask.Response
    """
    state, access_request = access.take_answer(get_request_data().get('request'))
    if state != access.ALLOWED or access_request.address != request.remote_addr:
        return jsonify({'state': access.EXPIRED if state == access.ALLOWED else state})
    token = request.headers.get('Authorization', '')
    device_id = find_device(token)
    if device_id:
        # The user has just decided it
        set_suspended(device_id, False)
    else:
        # The user has just seen its name, so it is not asked again
        token = trust_device(access_request.name, is_paired=True)
    return jsonify({'state': state, 'token': token})


@core.route('/access', methods=['DELETE'])
def cancel_access():
    """
    A device does not want to wait any more.

    returns: Empty response with status code 204.
    rtype: flask.Response
    """
    access.cancel(get_request_data().get('request'))
    return '', 204


@core.route('/device', methods=['POST'])
def remember_device():
    """
    Trust the device of this request, which has already logged in.

    returns: JSON response containing its own authentication token.
    rtype: flask.Response
    """
    if not is_logged_in():
        return '', 401
    if find_device(request.headers['Authorization']):
        return jsonify({'token': request.headers['Authorization']})
    return jsonify({'token': _remember(is_paired=False)})


@core.route('/device', methods=['DELETE'])
def forget_this_device():
    """
    The device of this request has to log in the next time.

    returns: Empty response with status code 204.
    rtype: flask.Response
    """
    device_id = find_device(request.headers.get('Authorization', ''))
    if device_id:
        forget_device(device_id)
    return '', 204


@core.route('/live-image')
def main_image():
    """
    Get a base64 encoded image of the current main display.

    returns: JSON response containing the base64 encoded image.
    rtype: flask.Response
    """
    live_controller = Registry().get('live_controller')
    end_time = time.monotonic() + IMAGE_TIMEOUT
    # Waiting in the thread of the user interface, one request inside of another, would stop the clicks and the keys.
    # So the requests wait for each other and for the end of the transition here.
    if not _image_lock.acquire(timeout=IMAGE_TIMEOUT):
        abort(503)
    try:
        while not run_in_gui_thread(live_controller.is_slide_loaded) and time.monotonic() < end_time:
            time.sleep(0.05)
        # Widgets can only be used in this thread
        img_data = run_in_gui_thread(lambda: live_controller.staticMetaObject.invokeMethod(
            live_controller, 'grab_maindisplay', QtCore.Qt.ConnectionType.DirectConnection, QtCore.Q_RETURN_ARG(str)))
    except GuiThreadTimeout:
        abort(503)
    finally:
        _image_lock.release()
    img = f'data:image/jpeg;base64,{img_data}'
    return jsonify({'binary_image': img})
