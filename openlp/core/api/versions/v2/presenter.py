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
The presenter API v2 endpoints, to show a presentation from a tablet or a phone. They always need a login.
"""
import logging
import math
import tempfile
from functools import wraps
from pathlib import Path

from flask import Blueprint, jsonify, request, send_file

from openlp.core.api import pairing
from openlp.core.api.devices import find_device, get_device_name, get_name
from openlp.core.api.lib import GuiThreadTimeout, get_login_problem, run_in_gui_thread
from openlp.core.api.mainpicture import main_picture
from openlp.core.common.registry import Registry
from openlp.core.display.screens import ScreenList
from openlp.core.lib import presenter
from openlp.core.lib.screenshare import is_local_address, resume_keys
from openlp.core.ui import HideMode
from openlp.core.ui.notices import tell
from openlp.core.ui.slidezoom import MAX_ZOOM

presenter_views = Blueprint('presenter', __name__)
log = logging.getLogger(__name__)
# The app for Android is not there when OpenLP is started from its source code without building it
APP_PATH = Path(__file__).parents[2] / 'pages' / 'openlp-presenter.apk'

MAX_REQUEST_SIZE = 200 * 1024 * 1024


def presenter_required(f):
    """
    Only allow users who are logged in with a password of their own
    """
    @wraps(f)
    def decorated(*args, **kwargs):
        problem = get_login_problem()
        if problem:
            return jsonify({'error': problem[0]}), problem[1]
        try:
            return f(*args, **kwargs)
        except GuiThreadTimeout:
            return jsonify({'error': 'busy'}), 503
    return decorated


@presenter_views.route('/', methods=['GET'])
@presenter_required
def get_state():
    """
    Get the presentations, and which one is live
    """
    def get_live():
        """What is on the screen"""
        live = Registry().get('live_controller')
        item = live.service_item
        is_screen = bool(item) and item.name == 'screenshare'
        if is_screen and not (Registry().has('screen_share_form') and Registry().get('screen_share_form').live_item):
            # It has ended. The live panel still has its name, but there is nothing to pause or to stop.
            item, is_screen = None, False
        return {'id': presenter.get_presentation_id(item), 'title': item.title if item else '',
                # The next step can be an animation, and only the other program knows how many are left
                'has_steps': bool(item and item.is_command()), 'is_screen': is_screen,
                'is_frozen': live.is_frozen, 'muted': live.get_mute_state(),
                'selected': live.selected_row or 0, 'count': len(item.slides) if item else 0,
                'hidden': live.get_hide_mode() is not None, 'interrupted': live.is_interrupted,
                'can_zoom': live.zoom.is_possible(), 'is_zoomed': live.zoom.area is not None,
                'media': live.media_status, 'steps': live.step_status}

    def get_paused():
        """What has given its place to something else, like a verse, and goes on afterwards"""
        live = Registry().get('live_controller')
        state = live.get_paused_state()
        return {'id': presenter.get_presentation_id(live.paused_item), **state} if state else None

    # The name which the operator has given says more than the one of the browser
    pairing.device_seen(get_name(find_device(request.headers.get('Authorization', '')))
                        or get_device_name(request.headers.get('User-Agent', '')))
    loading_title = Registry().get('live_controller').loading_title
    if loading_title:
        # The user interface waits for the other program, and could not answer
        return jsonify({'loading': loading_title})
    live_state, paused_state = run_in_gui_thread(lambda: (get_live(), get_paused()))
    return jsonify({'live': live_state, 'paused': paused_state, 'presentations': presenter.get_presentations(),
                    'has_office': presenter.get_office_plugin() is not None,
                    'office_problem': presenter.get_office_problem(),
                    'has_app': APP_PATH.is_file()})


@presenter_views.route('/', methods=['POST'])
@presenter_required
def add_presentation():
    """
    Receive one PDF or PowerPoint file, or one or more pictures. Nothing is shown yet.
    """
    if (request.content_length or 0) > MAX_REQUEST_SIZE:
        return jsonify({'error': 'too-large'}), 413
    size = run_in_gui_thread(lambda: ScreenList().current.display_geometry.size())
    with tempfile.TemporaryDirectory(prefix='openlp-presenter-') as folder:
        files = []
        for index, file in enumerate(request.files.getlist('files')):
            # The name of the other side is never used as a path
            path = Path(folder) / str(index)
            file.save(path)
            files.append((path, file.filename or ''))
        try:
            return jsonify(presenter.add_presentation(files, request.form.get('title', ''), size)), 201
        except presenter.PresentationError as error:
            if str(error) in ('plugin-off', 'no-office'):
                tell(str(error), plugin='presentations')
            elif str(error) == 'office-failed':
                tell(str(error), reason=error.reason)
            return jsonify({'error': str(error)}), 422


@presenter_views.route('/<presentation_id>', methods=['DELETE'])
@presenter_required
def delete_presentation(presentation_id):
    """
    Delete a presentation, unless it is on the screen
    """
    def is_live():
        """Is it on the screen?"""
        return presenter.get_presentation_id(Registry().get('live_controller').service_item) == presentation_id

    def forget():
        """It can not go on without its files, and the other program has to close them"""
        live = Registry().get('live_controller')
        if presenter.get_presentation_id(live.paused_item) == presentation_id:
            live.forget_paused()

    if run_in_gui_thread(is_live):
        return jsonify({'error': 'is-live'}), 409
    run_in_gui_thread(forget)
    return ('', 204) if presenter.delete_presentation(presentation_id) else (jsonify({'error': 'not-found'}), 404)


@presenter_views.route('/<presentation_id>/live', methods=['POST'])
@presenter_required
def show_presentation(presentation_id):
    """
    Show a presentation to the audience
    """
    def go_live():
        """Send it to the screen"""
        item = presenter.build_service_item(presentation_id)
        if item is None:
            return False
        live = Registry().get('live_controller')
        live.add_service_item(item)
        # Whoever presses the button wants to see it
        if live.get_hide_mode() is not None:
            live.set_hide_mode(None)
        presenter.set_used(presentation_id)
        return True

    presenter.prepare(presentation_id)
    if not run_in_gui_thread(go_live):
        return jsonify({'error': 'not-found'}), 404
    return '', 204


@presenter_views.route('/<presentation_id>/library', methods=['POST'])
@presenter_required
def save_presentation(presentation_id):
    """
    Keep a presentation in the library of OpenLP, as the copy which was sent is deleted after its use
    """
    try:
        # The pictures of a long presentation take a while
        plugin = run_in_gui_thread(lambda: presenter.save_to_library(presentation_id), 120)
    except presenter.PresentationError as error:
        return jsonify({'error': str(error)}), 422
    return jsonify({'plugin': plugin}) if plugin else (jsonify({'error': 'not-found'}), 404)


def get_requester_name():
    """
    Get the name of the device which asks, as the list of the devices has it
    """
    return get_name(find_device(request.headers.get('Authorization', ''))) or \
        get_device_name(request.headers.get('User-Agent', ''))


def create_share_ticket(address='', is_replacing=True, name='', device_id=None):
    """
    Let in a device which wants to share. The window which receives the screens is made the first time.

    :param address: The address of the device
    :param is_replacing: It may end what another device is sharing
    :param name: The name of the device
    :param device_id: Its id, if it is remembered
    :return: See ScreenShareForm.create_ticket. When another device is sharing it is only its name.
    """
    from openlp.core.ui.screenshareform import get_screen_share_form
    form = get_screen_share_form()
    other = '' if is_replacing else form.get_other_sharer(address)
    if other:
        return {'sharer': other}
    if device_id:
        form.device_addresses[device_id] = address
    return form.create_ticket(name)


@presenter_views.route('/share', methods=['POST'])
@presenter_required
def share_screen():
    """
    Get what is needed to send the screen of this device. It goes live as soon as it is connected. While another device
    is sharing the user has to confirm it, and then the request comes again with "replace".
    """
    data = request.get_json(silent=True)
    is_replacing = isinstance(data, dict) and data.get('replace') is True
    address = request.remote_addr or ''
    name = get_requester_name()
    device_id = find_device(request.headers.get('Authorization', ''))
    ticket = run_in_gui_thread(lambda: create_share_ticket(address, is_replacing, name, device_id))
    if ticket and 'sharer' in ticket:
        return jsonify({'error': 'already-sharing', 'name': ticket['sharer']}), 409
    if not ticket:
        tell('screen-share')
        return jsonify({'error': 'not-possible'}), 503
    # The app does not know the login of the browser
    return jsonify({**ticket, 'pair': pairing.create_code()})


@presenter_views.route('/share/resume', methods=['POST'])
def resume_share():
    """
    Let a device go on which was sharing when OpenLP was closed. It has no login, only the key which it got then.
    """
    if not is_local_address(request.remote_addr or ''):
        return jsonify({'error': 'not-local'}), 403
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or not resume_keys.is_known(data.get('resume')):
        return jsonify({'error': 'not-found'}), 404
    address = request.remote_addr or ''
    ticket = run_in_gui_thread(lambda: create_share_ticket(address, False))
    if ticket and 'sharer' in ticket:
        # Another one has begun in the meantime, and nobody has asked to interrupt it
        return jsonify({'error': 'already-sharing', 'by': ticket['sharer']}), 404
    return jsonify(ticket) if ticket else (jsonify({'error': 'not-possible'}), 503)


@presenter_views.route('/pair', methods=['POST'])
@presenter_required
def create_pair():
    """
    Get a code for the app on the same device, which does not know the login of the browser
    """
    return jsonify({'pair': pairing.create_code()})


@presenter_views.route('/step', methods=['POST'])
@presenter_required
def step():
    """
    Go on or back by one animation or slide. It never leaves the presentation.
    """
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or not isinstance(data.get('forward'), bool):
        return jsonify({'error': 'invalid'}), 400

    def move():
        """Move what is live"""
        live = Registry().get('live_controller')
        item = live.service_item
        if presenter.get_presentation_id(item) is None:
            return False
        if item.is_command():
            Registry().execute(f'{item.name}_{"next" if data["forward"] else "previous"}', [item, True])
            live.update_preview()
        else:
            row = (live.selected_row or 0) + (1 if data['forward'] else -1)
            if 0 <= row < len(item.slides):
                live.on_slide_selected_index([row])
        return True

    # The presenter sees the change as soon as the audience does
    main_picture.wake()
    if not run_in_gui_thread(move):
        return jsonify({'error': 'not-found'}), 404
    return '', 204


@presenter_views.route('/zoom', methods=['POST'])
@presenter_required
def zoom():
    """
    Show a part of the live slide bigger. The factor 1 is the normal size, and the next slide always begins with it.
    """
    data = request.get_json(silent=True)
    values = [data.get(name) for name in ('factor', 'x', 'y')] if isinstance(data, dict) else []
    if not values or not all(isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)
                             for value in values) or not 1 <= values[0] <= MAX_ZOOM or \
            not all(0 <= value <= 1 for value in values[1:]):
        return jsonify({'error': 'invalid'}), 400

    def change():
        """Only a presentation from this page, like with the other commands"""
        live = Registry().get('live_controller')
        return presenter.get_presentation_id(live.service_item) is not None and \
            live.zoom.set(*values, is_on_slide=data.get('on') != 'screen')

    if not run_in_gui_thread(change):
        return jsonify({'error': 'not-found'}), 404
    return '', 204


@presenter_views.route('/media', methods=['POST'])
@presenter_required
def control_media():
    """
    Control the video of the slide which is live
    """
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or data.get('action') not in ('play', 'pause', 'stop', 'back', 'forward'):
        return jsonify({'error': 'invalid'}), 400

    def control():
        """Do it, and get what the video does now"""
        live = Registry().get('live_controller')
        live.control_media(data['action'])
        return live.media_status

    return jsonify({'media': run_in_gui_thread(control)})


@presenter_views.route('/hide', methods=['POST'])
@presenter_required
def hide():
    """
    Make the screen black, or show it again
    """
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or not isinstance(data.get('hidden'), bool):
        return jsonify({'error': 'invalid'}), 400
    run_in_gui_thread(lambda: Registry().get('live_controller').set_hide_mode(
        HideMode.Blank if data['hidden'] else None))
    return '', 204


@presenter_views.route('/paused', methods=['POST'])
@presenter_required
def change_paused():
    """
    Something else, like a verse, has taken the place of the presentation: "resume" goes on with it, and "go" only looks
    at another "slide" in the meantime, from which it goes on
    """
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or data.get('action') not in ('resume', 'go') or \
            data['action'] == 'go' and (not isinstance(data.get('slide'), int) or isinstance(data['slide'], bool)):
        return jsonify({'error': 'invalid'}), 400
    live = Registry().get('live_controller')
    if not run_in_gui_thread(live.resume_presentation if data['action'] == 'resume' else
                             lambda: live.move_paused(data['slide'])):
        return jsonify({'error': 'not-found'}), 404
    return '', 204


@presenter_views.route('/interrupt', methods=['POST'])
@presenter_required
def interrupt():
    """
    End what is live, like a presentation of PowerPoint or a shared screen, or go on with it at the same slide
    """
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or not isinstance(data.get('interrupted'), bool):
        return jsonify({'error': 'invalid'}), 400

    if not run_in_gui_thread(lambda: Registry().get('live_controller').set_interrupted(data['interrupted'])):
        return jsonify({'error': 'not-found'}), 404
    return '', 204


@presenter_views.route('/<presentation_id>/slides/<int:number>', methods=['GET'])
@presenter_required
def get_slide(presentation_id, number):
    """
    Get the picture of a page
    """
    path = presenter.get_slide_path(presentation_id, number, request.args.get('size') == 'small')
    if path is None:
        return jsonify({'error': 'not-found'}), 404
    response = send_file(path, mimetype='image/jpeg')
    # A page never changes
    response.headers['Cache-Control'] = 'private, max-age=86400'
    return response
