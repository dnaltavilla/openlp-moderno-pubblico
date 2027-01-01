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
The OpenLP API library.
"""

import logging
import secrets
import time
from collections import deque
from functools import wraps
from threading import Event, Lock

from flask import abort, jsonify, request
from PySide6 import QtCore

from openlp.core.api.devices import find_device, is_paired_device, is_suspended
from openlp.core.common.registry import Registry
from openlp.core.common.settings import Settings
from openlp.core.ui.notices import tell

log = logging.getLogger(__name__)
# How long a request waits for the user interface, in seconds
GUI_THREAD_TIMEOUT = 15
# A preview is only there to recognize an item. A whole chapter or a long presentation would be too much for a phone.
MAX_PREVIEW_SLIDES = 60
# How long the number of the live song on Innari.it is kept, in seconds
INNARI_TIME = 5
_innari_cache = {}
# After this many wrong passwords in a minute nobody can log in for the rest of that minute
MAX_FAILED_LOGINS = 10
_failed_logins = deque(maxlen=MAX_FAILED_LOGINS)
# These do something although they are only asked for
CHANGING_ENDPOINTS = ('service.new_service', 'v2-plugins.transpose', 'songs.search_innari')


class GuiThreadTimeout(Exception):
    """
    The user interface did not answer in time
    """


class _GuiThreadRunner(QtCore.QObject):
    """
    Runs functions in the thread of the user interface
    """
    run_requested = QtCore.Signal(object)

    def __init__(self):
        super().__init__()
        self.moveToThread(QtCore.QCoreApplication.instance().thread())
        self.run_requested.connect(self.run, QtCore.Qt.ConnectionType.QueuedConnection)

    @QtCore.Slot(object)
    def run(self, function):
        function()


_runner = None
_runner_lock = Lock()
_go_live_lock = Lock()
_last_request = 0


def is_gui_thread():
    """
    Check if this is the thread of the user interface
    """
    return QtCore.QThread.currentThread() == QtCore.QCoreApplication.instance().thread()


def get_runner():
    """
    Get the object which runs functions in the thread of the user interface
    """
    global _runner
    with _runner_lock:
        if _runner is None:
            _runner = _GuiThreadRunner()
        return _runner


def run_in_gui_thread(function, timeout=GUI_THREAD_TIMEOUT, end_timeout=None):
    """
    Run a function in the thread of the user interface and wait for its result. The API runs in other threads, while the
    databases and the widgets can only be used in that one.

    :param function: The function, without parameters
    :param timeout: How long to wait, in seconds
    :param end_timeout: How long to wait for the end once it is running. It is needed when a question on the computer
        could keep it from finishing.
    :raises GuiThreadTimeout: The function did not start in time, and will not run any more. Or it is still running
        after the end_timeout.
    :return: The result of the function. Its exceptions are raised here.
    """
    if is_gui_thread():
        return function()
    state = {'started': False, 'cancelled': False}
    state_lock = Lock()
    finished = Event()

    def run():
        with state_lock:
            if state['cancelled']:
                return
            state['started'] = True
        try:
            state['result'] = function()
        except Exception as error:
            state['error'] = error
        finally:
            finished.set()

    get_runner().run_requested.emit(run)
    if not finished.wait(timeout):
        with state_lock:
            state['cancelled'] = not state['started']
        if state['cancelled']:
            raise GuiThreadTimeout()
        # It is already running, so its outcome is needed to tell the truth to the user
        if not finished.wait(end_timeout):
            raise GuiThreadTimeout()
    if 'error' in state:
        raise state['error']
    return state['result']


def get_request_data():
    """
    Get the data of this request. The request ends with the status 400 if there is none, or if it has no names.
    """
    data = request.get_json(silent=True)
    if not data or not isinstance(data, dict):
        log.error('Missing request data')
        abort(400)
    return data


def service_item_to_dict(controller, is_only_selected=False):
    """
    Get the item of a controller as plain data. This may create its slides, which are measured with a hidden page, and
    using that from another thread closes OpenLP.

    :param controller: The slide controller
    :param is_only_selected: Only add the selected slide
    :return: The data and the selected row. The data is empty when there is no item. The request ends with the status
        503 when the slides are not ready in time.
    """
    def convert():
        item = controller.service_item
        if not item:
            return {}, 0
        if item.is_creating_slides is True:
            return None
        row = controller.selected_row
        data = item.to_dict(True, row) if is_only_selected else item.to_dict()
        data['id'] = str(item.unique_identifier)
        return data, row

    return _wait_for_item(convert)


def get_ndi_state():
    """
    Get which lines of the live slide are in the livestream, when it does not show all of them at once

    :return: See StreamManager._get_shown, or None
    """
    manager = Registry().get('stream_manager')
    return manager.shown if manager else None


def _get_innari_id(item):
    """
    Get the number which the live song has on Innari.it, for the app for the singers. A whole choir asks for it all the
    time, so it is only looked for again after some seconds: the user could have linked the song in the meantime.

    :param item: The live item
    :return: The number as text, which is empty if the song is not there, or None if OpenLP does not offer the site
    """
    from openlp.plugins.songs.lib import innari
    if not innari.is_offered():
        return None
    plugin = Registry().get('songs_plugin')
    if item.name != 'songs' or not item.edit_id or not plugin:
        return ''
    key = item.unique_identifier, item.edit_id
    if _innari_cache.get('key') != key or time.monotonic() - _innari_cache['time'] > INNARI_TIME:
        from openlp.plugins.songs.lib.db import Song
        from openlp.plugins.songs.lib.versions import get_innari_source
        song = plugin.manager.get_object(Song, item.edit_id)
        source = get_innari_source(plugin.manager, song) if song else None
        _innari_cache.update(key=key, time=time.monotonic(), number=str(source[0]) if source else '')
    return _innari_cache['number']


def get_live_text(controller):
    """
    Get the words of the whole live item, in the order in which they are shown, for whoever sings from a phone.

    :param controller: The live controller
    :return: The data, with the lines of every slide and their translation. The request ends with the status 503 when
        the slides are not ready in time.
    """
    from openlp.plugins.songs.lib import VerseType

    def convert():
        item = controller.service_item
        if not item:
            return {'id': '', 'title': '', 'is_text': False, 'selected': 0, 'slides': []}
        if item.is_creating_slides is True:
            return None
        slides = _get_text_slides(item) if item.is_text() else []
        # The app for the singers finds the sheet of the song by these names
        names = item.data_string if item.name == 'songs' and isinstance(item.data_string, dict) else {}
        innari_id = _get_innari_id(item)
        return {**({} if innari_id is None else {'innari': innari_id}),
                'id': str(item.unique_identifier), 'title': item.title, 'is_text': item.is_text(),
                'alternate_title': names.get('alternate_title') or '', 'version': names.get('version_name') or '',
                'plugin': item.name, 'selected': controller.selected_row or 0, 'slides': slides,
                # A PDF or some pictures can come from the page of the presenter too
                'is_presentation': controller.is_presentation(item) is True,
                'chorus': VerseType.translated_tags[VerseType.Chorus].upper()}

    return _wait_for_item(convert)


def _get_text_slides(item):
    """
    Get the words of an item, slide by slide
    """
    return [{'tag': str(slide['verse'] or ''),
             'lines': [line.strip() for line in slide['text'].split('\n') if line.strip()],
             'translation': [line for line in (slide.get('translation') or '').split('\n') if line],
             # Which part of its verse it is, when the verse needs more slides than one
             **{name: slide[name] for name in ('part', 'parts', 'progress') if name in slide}}
            for slide in item.display_slides]


def get_preview(get_item):
    """
    Get what an item would show, without changing what is live or what is selected on the computer.

    :param get_item: Returns the service item, or None. It runs once, in the thread of the user interface.
    :return: The data with the first slides and how many there are, or None when there is no item. The request ends with
        the status 503 when the slides are not ready in time.
    """
    found = []

    def convert():
        if not found:
            found.append(get_item())
        item = found[0]
        if not item:
            return {}
        if item.is_creating_slides is True:
            return None
        if item.is_text():
            slides = _get_text_slides(item)
        else:
            slides = [{'tag': '', 'lines': [line for line in [str(slide['title'])] if line != item.title],
                       'translation': [], 'image': slide.get('img')} for slide in item.to_dict()['slides']]
        return {'title': item.title, 'plugin': item.name, 'count': len(slides), 'slides': slides[:MAX_PREVIEW_SLIDES]}

    return _wait_for_item(convert) or None


def go_live(send):
    """
    Send something live, and wait until the audience can see it. One request is done after the other. When more of them
    are waiting only the last one is done, as the others would be replaced at once.

    :param send: The function which asks the user interface for it
    :return: The answer for the remote: the status 204, or 409 when nothing went live. The request ends with the status
        503 when it takes too long.
    """
    global _last_request
    controller = Registry().get('live_controller')
    with _runner_lock:
        _last_request += 1
        number = _last_request
    with _go_live_lock:
        if number != _last_request:
            return '', 204
        state = {'finished': False}

        def run():
            state['count'] = controller.items_shown
            try:
                send()
            finally:
                state['finished'] = True

        # It is not waited for here, because a question on the computer can keep it from finishing
        if is_gui_thread():
            run()
        else:
            get_runner().run_requested.emit(run)
        items_shown = _wait_for_item(lambda: (controller.items_shown,) if state['finished'] and
                                     controller.is_processing is not True else None)
        if items_shown == (state['count'],):
            log.error('Nothing went live')
            tell('not-live')
            return jsonify({'error': 'not-live'}), 409
        return '', 204


def _wait_for_item(convert):
    """
    Get something from an item when its slides are ready

    :param convert: Returns the data, or None while the slides are not ready
    """
    end_time = time.monotonic() + GUI_THREAD_TIMEOUT
    try:
        while (result := run_in_gui_thread(convert)) is None:
            if time.monotonic() > end_time:
                raise GuiThreadTimeout()
            time.sleep(0.05)
    except GuiThreadTimeout:
        abort(503)
    return result


def is_refused():
    """
    Is this request from a device whose access was taken away, and would it do more than to look?
    """
    token = request.headers.get('Authorization', '')
    is_looking = request.method in ('GET', 'HEAD', 'OPTIONS') and request.endpoint not in CHANGING_ENDPOINTS
    return bool(token) and not is_looking and is_suspended(token)


def get_login_problem():
    """
    Find out why this request is not allowed to change songs or to show files. It does not depend on the setting of the
    authentication, and the password has to be another one than the one which everybody knows.

    :return: The code of the error and the HTTP status, or None if it is allowed
    """
    token = request.headers.get('Authorization', '')
    if is_refused():
        return 'device-suspended', 403
    if is_paired_device(token):
        # The operator has shown it the code, so it does not matter who knows the password
        return None
    password = Registry().get('settings_thread').value('api/password')
    if not password or password == Settings.__default_settings__['api/password']:
        tell('default-password')
        return 'default-password', 403
    if not is_logged_in():
        return 'login-required', 401
    return None


def is_logged_in():
    """
    Check if this request has the key of the current session, or the one of a trusted device
    """
    token = request.headers.get('Authorization', '')
    return bool(token) and not is_refused() and (
        secrets.compare_digest(token.encode(), str(Registry().get('authentication_token')).encode()) or
        find_device(token) is not None)


def create_password():
    """
    Make a password which is easy to type on a phone, without the characters which look like others
    """
    return ''.join(secrets.choice('abcdefghjkmnpqrstuvwxyz23456789') for _ in range(8))


def login_failed():
    """
    Remember that somebody used a wrong password
    """
    _failed_logins.append(time.monotonic())


def is_login_blocked():
    """
    Check if there were too many wrong passwords in the last minute, to make guessing the password impractical
    """
    return len(_failed_logins) == MAX_FAILED_LOGINS and time.monotonic() - _failed_logins[0] < 60


def login_required(f):
    """
    Checks if a login is required.

    :param: f: The function to call.
    :type f: function
    :return: The decorated function.
    :rtype: function
    """
    @wraps(f)
    def decorated(*args, **kwargs):
        if not Registry().get('settings_thread').value('api/authentication enabled'):
            return f(*args, **kwargs)
        if is_logged_in():
            return f(*args, **kwargs)
        return '', 401
    return decorated
