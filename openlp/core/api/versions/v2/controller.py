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
The :mod:`~openlp.core.api.versions.v2.controller` module provides the
API v2 endpoints for the controller.
"""

import json
import logging

from flask import jsonify, request, abort, Blueprint, Response

from openlp.core.api.lib import GuiThreadTimeout, get_live_text, get_ndi_state, get_request_data, \
    login_required, run_in_gui_thread, service_item_to_dict
from openlp.core.api.mainpicture import main_picture
from openlp.core.common import ThemeLevel
from openlp.core.common.json import OpenLPJSONEncoder
from openlp.core.common.registry import Registry
from openlp.core.lib import image_to_data_uri
from openlp.core.lib.slidelines import MOST_LINES
from openlp.core.ui import HideMode

controller_views = Blueprint('controller', __name__)
log = logging.getLogger(__name__)


@controller_views.route('/live-items')
def controller_live_items():
    """
    This endpoint returns the current live service item with all slides,
    marking the currently selected slide.

    :return: JSON representation of the current live service item.
    :rtype: flask.Response
    """
    log.debug('controller-v2-live-items')
    live_item, selected_row = service_item_to_dict(Registry().get('live_controller'))
    if live_item:
        live_item['slides'][selected_row]['selected'] = True
    json_live_item = json.dumps(live_item, cls=OpenLPJSONEncoder)
    return Response(json_live_item, mimetype='application/json')


@controller_views.route('/live-item')
def controller_live_item():
    """
    This endpoint returns the current live service item with the currently
    selected slide only.

    :return: JSON representation of the current live service item.
    :rtype: flask.Response
    """
    log.debug('controller-v2-live-item')
    live_item, _ = service_item_to_dict(Registry().get('live_controller'), is_only_selected=True)
    json_live_item = json.dumps(live_item, cls=OpenLPJSONEncoder)
    return Response(json_live_item, mimetype='application/json')


@controller_views.route('/live-text')
def controller_live_text():
    """
    This endpoint returns only the words of the whole live item, and which slide is selected. It is much smaller than
    the live items, so that a whole choir can ask for it.

    :return: JSON representation of the words.
    :rtype: flask.Response
    """
    response = jsonify(get_live_text(Registry().get('live_controller')))
    response.headers['Cache-Control'] = 'no-store'
    return response


@controller_views.route('/state')
def controller_state():
    """
    This endpoint returns what is live, in a few words, and whether the screen is hidden

    :return: JSON representation of the state.
    :rtype: flask.Response
    """
    controller = Registry().get('live_controller')

    def get_state():
        item = controller.service_item
        return {'title': item.title if item else '', 'is_song': bool(item) and item.name == 'songs',
                'is_hidden': controller.current_hide_mode is not None, 'is_frozen': controller.is_frozen,
                'display': {HideMode.Blank: 'blank', HideMode.Theme: 'theme', HideMode.Screen: 'desktop'}.get(
                    controller.current_hide_mode, 'show'),
                'ndi': get_ndi_state(), 'projector_output': bool(controller.settings.value('core/projector output'))}
    try:
        return jsonify(run_in_gui_thread(get_state))
    except GuiThreadTimeout:
        abort(503)


@controller_views.route('/translation', methods=['GET'])
@login_required
def get_translation():
    """
    Get the languages into which the live item can be translated, and what is shown now.

    :return: JSON representation of the translation.
    :rtype: flask.Response
    """
    try:
        return jsonify(run_in_gui_thread(Registry().get('live_controller').get_translation_state))
    except GuiThreadTimeout:
        abort(503)


@controller_views.route('/translation', methods=['POST'])
@login_required
def set_translation():
    """
    Show or hide the translation of the live item. With "visible" it can be translated into another "language".
    "for_all" says if it is for all the songs, or only for this one.

    :return: JSON representation of the translation. It is made in the background, so it can still be "busy".
    :rtype: flask.Response
    """
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or not isinstance(data.get('visible'), bool) or \
            not isinstance(data.get('language', ''), str) or \
            not isinstance(data.get('for_all'), (bool, type(None))):
        abort(400)
    live_controller = Registry().get('live_controller')
    try:
        problem, state = run_in_gui_thread(lambda: (
            live_controller.change_translation(data['visible'], data.get('language'), data.get('for_all')),
            live_controller.get_translation_state()))
    except GuiThreadTimeout:
        abort(503)
    if problem:
        return jsonify({**state, 'error': problem}), 409
    return jsonify(state)


@controller_views.route('/show', methods=['POST'])
@login_required
def controller_set():
    """
    Sets the current slide in the live controller.

    :return: HTTP return code.
    :rtype: flask.Response
    """
    log.debug('controller-v2-show-post')
    data = get_request_data()
    try:
        num = int(data.get('id'))
    except (TypeError, ValueError):
        abort(400)
    if num < 0:
        abort(400)
    main_picture.wake()
    Registry().get('live_controller').slidecontroller_live_set.emit([num])
    return '', 204


@controller_views.route('/interrupt', methods=['POST'])
@login_required
def interrupt():
    """
    End what is live, like a presentation of PowerPoint or a shared screen, or go on with it at the same slide.
    """
    is_interrupted = get_request_data().get('interrupted')
    if not isinstance(is_interrupted, bool):
        abort(400)
    try:
        if not run_in_gui_thread(lambda: Registry().get('live_controller').set_interrupted(is_interrupted)):
            abort(404)
    except GuiThreadTimeout:
        abort(503)
    return '', 204


@controller_views.route('/freeze', methods=['POST'])
@login_required
def freeze():
    """
    Keep the last picture of the shared screen which is live, without its sound, or go on with it.
    """
    is_frozen = get_request_data().get('frozen')
    if not isinstance(is_frozen, bool):
        abort(400)

    def set_frozen():
        """Only the window which receives the screens can do it"""
        form = Registry().get('screen_share_form') if Registry().has('screen_share_form') else None
        return bool(form) and form.set_paused(is_frozen)

    try:
        if not run_in_gui_thread(set_frozen):
            abort(404)
    except GuiThreadTimeout:
        abort(503)
    return '', 204


@controller_views.route('/mute', methods=['POST'])
@login_required
def mute():
    """
    Switch the sound of the presentation of another program off, or on again.
    """
    is_muted = get_request_data().get('muted')
    if not isinstance(is_muted, bool):
        abort(400)
    try:
        if not run_in_gui_thread(lambda: Registry().get('live_controller').set_show_muted(is_muted)):
            abort(404)
    except GuiThreadTimeout:
        abort(503)
    return '', 204


@controller_views.route('/close', methods=['POST'])
@login_required
def close():
    """
    End the presentation which is live and close its file. Nothing is live afterwards.
    """
    try:
        if not run_in_gui_thread(Registry().get('live_controller').close_presentation):
            abort(404)
    except GuiThreadTimeout:
        abort(503)
    return '', 204


@controller_views.route('/paused', methods=['POST'])
@login_required
def change_paused():
    """
    Go on with the presentation which has given its place to something else, or forget it. The action is "resume" or
    "forget".

    :return: HTTP return code.
    :rtype: flask.Response
    """
    live_controller = Registry().get('live_controller')
    action = {'resume': live_controller.resume_presentation, 'forget': live_controller.forget_paused}.get(
        str(get_request_data().get('action')))
    if not action:
        abort(400)
    try:
        if not run_in_gui_thread(action):
            abort(404)
    except GuiThreadTimeout:
        abort(503)
    return '', 204


@controller_views.route('/progress', methods=['POST'])
@login_required
def controller_direction():
    """
    Moves the current slide in the live controller forward or backward.

    :return: HTTP return code.
    :rtype: flask.Response
    """
    log.debug('controller-v2-progress-post')
    data = get_request_data()
    action = str(data.get('action', '')).lower()
    if action not in ['next', 'previous']:
        log.error('Invalid action passed %s', action)
        abort(400)
    getattr(Registry().get('live_controller'), f'slidecontroller_live_{action}').emit()
    return '', 204


@controller_views.route('/theme-level', methods=['GET'])
@login_required
def get_theme_level():
    """
    Get the current theme level.

    :return: The current theme level.
    :rtype: flask.Response
    """
    log.debug('controller-v2-theme-level-get')
    theme_level = Registry().get('settings').value('themes/theme level')
    if theme_level == ThemeLevel.Global:
        theme_level = 'global'
    elif theme_level == ThemeLevel.Service:
        theme_level = 'service'
    elif theme_level == ThemeLevel.Song:
        theme_level = 'song'
    return jsonify(theme_level)


@controller_views.route('/theme-level', methods=['POST'])
@login_required
def set_theme_level():
    """
    Set the current theme level.

    :return: HTTP return code.
    :rtype: flask.Response
    """
    log.debug('controller-v2-theme-level-post')
    data = get_request_data()
    theme_level = ''
    try:
        theme_level = str(data.get("level"))
    except ValueError:
        log.error('Invalid data passed %s', theme_level)
        abort(400)
    if theme_level == 'global':
        Registry().get('settings').setValue('themes/theme level', 1)
    elif theme_level == 'service':
        Registry().get('settings').setValue('themes/theme level', 2)
    elif theme_level == 'song':
        Registry().get('settings').setValue('themes/theme level', 3)
    else:
        log.error('Unsupported data passed %s', theme_level)
        abort(400)
    Registry().get('theme_manager').theme_level_updated.emit()
    return '', 204


@controller_views.route('/themes', methods=['GET'])
def get_themes():
    """
    Gets a list of all existing themes.

    :return: A list of all existing themes.
    :rtype: flask.Response
    """
    log.debug('controller-v2-themes-get')
    theme_level = Registry().get('settings').value('themes/theme level')
    theme_list = []
    current_theme = ''
    if theme_level == ThemeLevel.Global:
        current_theme = Registry().get('theme_manager').global_theme
    if theme_level == ThemeLevel.Service:
        current_theme = Registry().get('service_manager').service_theme
    # Gets and appends theme list
    themes = Registry().execute('get_theme_names')
    try:
        for theme in themes[0]:
            # Gets the background path, get the thumbnail from it, and encode it to a base64 data uri
            theme_path = Registry().get('theme_manager').theme_path
            encoded_thumb = image_to_data_uri(theme_path / 'thumbnails' / f'{theme}.png')
            # Append the theme to the list
            theme_list.append({
                'name': theme,
                'selected': False,
                'thumbnail': encoded_thumb
            })
        for i in theme_list:
            if i["name"] == current_theme:
                i["selected"] = True
    except IndexError:
        log.error('Missing theme passed %s', themes)
    return jsonify(theme_list)


@controller_views.route('/themes/<theme_name>', methods=['GET'])
def get_theme_data(theme_name):
    """
    Get a theme's data.

    :param theme_name: The name of the theme to get.
    :type theme_name: str
    :return: The theme's data.
    :rtype: flask.Response
    """
    log.debug('controller-v2-theme-data-get %s', theme_name)
    themes = Registry().execute('get_theme_names')[0]
    if theme_name not in themes:
        log.error('Requested non-existent theme')
        abort(404)
    theme_data = Registry().get('theme_manager').get_theme_data(theme_name).export_theme_self_contained(True)
    return Response(theme_data, mimetype='application/json')


@controller_views.route('/live-theme', methods=['GET'])
def get_live_theme_data():
    """
    Get the live theme's data.

    :return: The live theme's data.
    :rtype: flask.Response
    """
    log.debug('controller-v2-live-theme-data-get')
    live_service_item = Registry().get('live_controller').service_item
    if live_service_item:
        theme_data = live_service_item.get_theme_data()
    else:
        theme_data = Registry().get('theme_manager').get_theme_data(None)
    self_contained_theme = theme_data.export_theme_self_contained(True)
    return Response(self_contained_theme, mimetype='application/json')


@controller_views.route('/theme', methods=['GET'])
def get_theme():
    """
    Get the current theme name.

    :return: The current theme name.
    :rtype: flask.Response
    """
    log.debug('controller-v2-theme-get')
    theme_level = Registry().get('settings').value('themes/theme level')
    if theme_level == ThemeLevel.Service:
        theme = Registry().get('settings').value('servicemanager/service theme')
    else:
        theme = Registry().get('settings').value('themes/global theme')
    return jsonify(theme)


@controller_views.route('/theme', methods=['POST'])
@login_required
def set_theme():
    """
    Set the current theme.

    :return: HTTP return code.
    :rtype: flask.Response
    """
    log.debug('controller-v2-themes-post')
    theme = get_request_data().get('theme')
    theme_level = Registry().get('settings').value('themes/theme level')
    if not theme or not isinstance(theme, str):
        log.error('Invalid data passed %s', theme)
        abort(400)
    if Registry().has_function('get_theme_names') and theme not in Registry().execute('get_theme_names')[0]:
        log.error('There is no theme %s', theme)
        abort(404)
    if theme_level == ThemeLevel.Global:
        Registry().get('settings').setValue('themes/global theme', theme)
        Registry().get('theme_manager').theme_update_global.emit()
    elif theme_level == ThemeLevel.Service:
        Registry().get('settings').setValue('servicemanager/service theme', theme)
        Registry().get('service_manager').theme_update_service.emit()
    elif theme_level == ThemeLevel.Song:
        log.error('Unimplemented method')
        return '', 501
    return '', 204


def _get_theme_choice(state):
    """
    Add the pictures of the themes to the state of the theme

    :param state: From the live controller
    """
    folder = Registry().get('theme_manager').theme_path / 'thumbnails'
    themes = []
    for name in state.pop('names'):
        path = folder / f'{name}.png'
        themes.append({'name': name, 'thumbnail': image_to_data_uri(path) if path.is_file() else ''})
    return {**state, 'themes': themes}


@controller_views.route('/theme-choice', methods=['GET'])
@login_required
def get_theme_choice():
    """
    Get the themes and the one of the live item, whatever the theme level is.

    :return: JSON representation of the themes. "is_own" says that the live item has got a theme just for itself.
    :rtype: flask.Response
    """
    try:
        return jsonify(_get_theme_choice(run_in_gui_thread(Registry().get('live_controller').get_theme_state)))
    except GuiThreadTimeout:
        abort(503)


@controller_views.route('/theme-choice', methods=['POST'])
@login_required
def set_theme_choice():
    """
    Change the theme of the live item at once, or with "for_all" the one of everything. Without a theme the live item
    gets the usual one again.

    :return: JSON representation of the themes.
    :rtype: flask.Response
    """
    data = get_request_data()
    theme, is_for_all = data.get('theme'), data.get('for_all', False)
    if 'theme' not in data or not isinstance(theme, (str, type(None))) or not isinstance(is_for_all, bool) or \
            is_for_all and not theme:
        abort(400)
    live_controller = Registry().get('live_controller')
    try:
        problem, state = run_in_gui_thread(lambda: (
            live_controller.change_theme(theme, is_for_all), live_controller.get_theme_state()))
    except GuiThreadTimeout:
        abort(503)
    if problem:
        return jsonify({'error': problem}), 404 if problem == 'no-theme' else 409
    return jsonify(_get_theme_choice(state))


@controller_views.route('/projector-output', methods=['POST'])
@login_required
def set_projector_output():
    """
    Use the screen of the audience, or leave it alone while the livestream and the web pages go on.
    """
    is_on = get_request_data().get('on')
    if not isinstance(is_on, bool):
        abort(400)
    try:
        run_in_gui_thread(lambda: Registry().get('live_controller').set_projector_output(is_on))
    except GuiThreadTimeout:
        abort(503)
    return '', 204


@controller_views.route('/lines-per-slide', methods=['GET'])
@login_required
def get_lines_per_slide():
    """
    Get how many lines of a verse are shown at once

    :return: The number of "lines", or 0 for the whole verse, and the "most" which are possible.
    :rtype: flask.Response
    """
    return jsonify({'lines': Registry().get('settings_thread').value('themes/lines per slide'), 'most': MOST_LINES})


@controller_views.route('/lines-per-slide', methods=['POST'])
@login_required
def set_lines_per_slide():
    """
    Change how many lines of a verse are shown at once. The live song is divided again at once.
    """
    lines = get_request_data().get('lines')
    if not isinstance(lines, int) or isinstance(lines, bool) or not 0 <= lines <= MOST_LINES:
        abort(400)
    try:
        run_in_gui_thread(lambda: Registry().get('live_controller').set_text_parts('themes/lines per slide', lines))
    except GuiThreadTimeout:
        abort(503)
    return '', 204


@controller_views.route('/clear/<controller>', methods=['POST'])
@login_required
def controller_clear(controller):
    """
    Clears the slide controller display.

    :param controller: The Live or Preview controller.
    :type controller: str
    :return: HTTP return code.
    :rtype: flask.Response
    """
    log.debug('controller-v2-clear-get %s', controller)
    if controller in ['live', 'preview']:
        getattr(Registry().get(f'{controller}_controller'), f'slidecontroller_{controller}_clear').emit()
        return '', 204
    return '', 404
