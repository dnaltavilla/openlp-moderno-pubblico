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
The OpenLP plugins.
"""

import logging
import json
import re

from flask import abort, request, Blueprint, jsonify, Response
from PySide6 import QtCore

from openlp.core.api.lib import GUI_THREAD_TIMEOUT, GuiThreadTimeout, get_preview, get_request_data, go_live, \
    login_required, run_in_gui_thread, service_item_to_dict
from openlp.core.lib.plugin import PluginStatus
from openlp.core.common.json import OpenLPJSONEncoder
from openlp.core.common.registry import Registry
from openlp.core.lib.screenshare import is_local_address
from openlp.core.display.render import has_note
from openlp.core.ui.notices import tell
from openlp.plugins.songs.lib import transpose_lyrics

log = logging.getLogger(__name__)


plugins = Blueprint('v2-plugins', __name__)
# Their items are only words. The others would open files or other programs to show what is in them.
TEXT_PLUGINS = ('songs', 'bibles', 'custom')


def search(plugin_name, text):
    """
    Searches the given plugin for the given text.

    :param plugin_name: The name of the plugin to search.
    :type plugin_name: str
    :param text: The text to search for.
    :type text: str
    :return: The search results.
    :rtype: list
    """
    plugin = Registry().get('plugin_manager').get_plugin_by_name(plugin_name)
    if plugin and plugin.status == PluginStatus.Active and plugin.media_item and plugin.media_item.has_search:
        if hasattr(plugin.media_item.search, '_slots'):
            # If this method has a _slots attribute, it means that it should be called from the parent thread
            results = plugin.media_item.staticMetaObject.invokeMethod(
                plugin.media_item, 'search', QtCore.Qt.ConnectionType.DirectConnection,
                QtCore.Q_RETURN_ARG('QVariantList'), QtCore.Q_ARG(str, text), QtCore.Q_ARG(bool, False))
        else:
            # Fall back to original behaviour
            results = plugin.media_item.search(text, False)
        return results
    return None


def get_media_item(plugin_name):
    """
    Get the part of a plugin which makes the items. The request ends with the status 404 if there is no such plugin, or
    if it is switched off.

    :param plugin_name: The name of the plugin.
    :type plugin_name: str
    """
    plugin = Registry().get('plugin_manager').get_plugin_by_name(plugin_name)
    if not plugin or plugin.status != PluginStatus.Active or not plugin.media_item:
        abort(404)
    return plugin.media_item


def get_item_id():
    """
    Get the id of the item from the request. Without one the item which is selected on the computer would be used, so
    the request ends with the status 400.
    """
    item_id = get_request_data().get('id')
    if not item_id or isinstance(item_id, (bool, list, dict)):
        abort(400)
    return item_id


def add(media_item, item_id):
    """
    Adds the given item to the service. This has to run in the thread of the user interface: an item which is made in
    another thread is deleted before the user interface can use it.

    :param media_item: The part of the plugin which makes the items.
    :param item_id: The ID of the item to add to the service.
    :type item_id: int | str
    :return: Was it added?
    :rtype: bool
    """
    service_items = Registry().get('service_manager').service_items
    old_items = list(service_items)
    item = media_item.create_item_from_id(item_id)
    if item is None or item == []:
        return False
    media_item.add_to_service_remote([item, True])
    return len(Registry().get('service_manager').service_items) > len(old_items)


def get_options(plugin_name):
    """
    Gets the plugin's search options.

    :param plugin_name: The name of the plugin.
    :type plugin_name: str
    :return: The search options.
    :rtype: list
    """
    plugin = Registry().get('plugin_manager').get_plugin_by_name(plugin_name)
    if plugin and plugin.status == PluginStatus.Active and plugin.media_item:
        options = plugin.media_item.search_options()
        return options
    return []


def set_option(plugin_name, search_option, value):
    """
    Sets the plugin's search option.

    :param plugin_name: The name of the plugin.
    :type plugin_name: str
    :param search_option: The search option to set.
    :type search_option: str
    :param value: The value to set the search option to.
    :type value: any
    :return: True if the search option was set successfully, False otherwise.
    :rtype: bool
    """
    plugin = Registry().get('plugin_manager').get_plugin_by_name(plugin_name)
    success = False
    if plugin and plugin.status == PluginStatus.Active and plugin.media_item:
        success = plugin.media_item.set_search_option(search_option, value)
    return success


@plugins.route('/<plugin>/search')
@login_required
def search_view(plugin):
    """
    Searches the given plugin for the given text.

    :param plugin: The name of the plugin to search.
    :type plugin: str
    :return: The search results.
    :rtype: flask.Response
    """
    log.debug('%s/search called', plugin)
    text = request.args.get('text', '')
    try:
        return jsonify(run_in_gui_thread(lambda: search(plugin, text)))
    except GuiThreadTimeout:
        abort(503)


@plugins.route('/songs/find')
@login_required
def find_songs_view():
    """
    Finds songs for the web remote, the ones which fit best first. Without a "text" the favourites come first.

    :return: The songs, with the line of the words which was found.
    :rtype: flask.Response
    """
    plugin = Registry().get('songs_plugin')
    if not plugin or not plugin.is_active():
        return jsonify([])
    text = request.args.get('text', '')[:200]
    try:
        return jsonify(run_in_gui_thread(lambda: plugin.media_item.find_quickly(text)))
    except GuiThreadTimeout:
        abort(503)


@plugins.route('/songs/titles')
def song_titles_view():
    """
    Get the names of all the songs, for the singers who prepare their own sheets. Like their page it needs no login, but
    it is only for the local network, and it tells nothing more than the names.

    :return: The names of the songs, in the order of the alphabet.
    :rtype: flask.Response
    """
    if not is_local_address(request.remote_addr or ''):
        abort(403)
    plugin = Registry().get('songs_plugin')
    if not plugin or not plugin.is_active():
        return jsonify([])
    try:
        return jsonify(run_in_gui_thread(plugin.media_item.get_titles))
    except GuiThreadTimeout:
        abort(503)


@plugins.route('/<plugin>/add', methods=['POST'])
@login_required
def add_view(plugin):
    """
    Adds the given item to the service.

    :param plugin: The name of the plugin.
    :type plugin: str
    :return: The HTTP code.
    :rtype: flask.Response
    """
    log.debug('%s/add called', plugin)
    item_id = get_item_id()
    media_item = get_media_item(plugin)
    try:
        is_added = run_in_gui_thread(lambda: add(media_item, item_id), end_timeout=GUI_THREAD_TIMEOUT)
    except GuiThreadTimeout:
        abort(503)
    return ('', 204) if is_added else ('', 404)


@plugins.route('/<plugin>/preview', methods=['POST'])
@login_required
def preview_view(plugin):
    """
    Shows what is in the given item, without sending it live or adding it to the service.

    :param plugin: The name of the plugin.
    :type plugin: str
    :return: The slides. There are none for a plugin whose items are not words.
    :rtype: flask.Response
    """
    log.debug('%s/preview called', plugin)
    item_id = get_item_id()
    media_item = get_media_item(plugin)
    if plugin not in TEXT_PLUGINS:
        return jsonify({'title': '', 'plugin': plugin, 'count': 0, 'slides': []})

    def make():
        item = media_item.create_item_from_id(item_id)
        return None if item is None or item == [] else media_item.build_service_item(item, remote=True)

    preview = get_preview(make)
    return jsonify(preview) if preview else ('', 404)


@plugins.route('/<plugin>/live', methods=['POST'])
@login_required
def live_view(plugin):
    """
    Sends the given item to live.

    :param plugin: The name of the plugin.
    :type plugin: str
    :return: The HTTP code.
    :rtype: flask.Response
    """
    log.debug('%s/live called', plugin)
    item_id = get_item_id()
    media_item = get_media_item(plugin)
    return go_live(lambda: getattr(media_item, f'{plugin}_go_live').emit([item_id, True]))


@plugins.route('/<plugin>/search-options', methods=['GET'])
def search_options(plugin):
    """
    Gets the plugin's search options

    :param plugin: The name of the plugin.
    :type plugin: str
    :return: The search options.
    :rtype: flask.Response
    """
    log.debug('%s/search-options called', plugin)
    try:
        return jsonify(run_in_gui_thread(lambda: get_options(plugin)))
    except GuiThreadTimeout:
        abort(503)


@plugins.route('/<plugin>/search-options', methods=['POST'])
@login_required
def set_search_option(plugin):
    """
    Sets the plugin's search options.

    :param plugin: The name of the plugin.
    :type plugin: str
    :return: The HTTP code.
    :rtype: flask.Response
    """
    log.debug('%s/search-options-set called', plugin)
    data = get_request_data()
    option = data.get('option', None)
    value = data.get('value', None)
    if value is None:
        log.error('Invalid data passed in value')
        abort(400)

    try:
        # This also changes what the user sees
        is_set = run_in_gui_thread(lambda: set_option(plugin, option, value))
    except GuiThreadTimeout:
        abort(503)
    if is_set:
        return '', 204
    log.error('Invalid option or value')
    return '', 400


@plugins.route('/songs/transpose-live-item/<transpose_value>', methods=['GET'])
def transpose(transpose_value):
    """
    Transposes the live song by the given value.

    :param transpose_value: The value to transpose the song by.
    :type transpose_value: str
    :return: The transposed song.
    :rtype: flask.Response
    """
    log.debug('songs/transpose-live-item called')
    response_format = request.args.get('response_format', None, type=str)
    return_service_item = response_format == 'service_item'
    if transpose_value:
        try:
            transpose_value = int(transpose_value)
        except ValueError:
            abort(400)
        # Get lyrics from the live serviceitem in the live-controller and transpose it
        live_controller = Registry().get('live_controller')
        current_item = live_controller.service_item
        # make sure an service item is currently displayed and that it is a song
        if not current_item or current_item.name != 'songs':
            abort(400)
        live_item, _ = service_item_to_dict(live_controller)
        chord_song_text = ''
        verse_index = 1
        remarks = []

        def hide_remark(match):
            """Something like [x2] is not a chord, and it can not be transposed"""
            if has_note(match.group()):
                return match.group()
            remarks.append(match.group())
            return f'\ue000{len(remarks) - 1}\ue001'

        for item in live_item['slides']:
            chord_song_text += (f'---[Verse:{verse_index}]---') + '\n'
            chord_song_text += re.sub(r'\[[^\[\]]*\]', hide_remark, item['chords']) + '\n'
            verse_index += 1
        # transpose
        transposed_lyrics = re.sub('\ue000(\\d+)\ue001', lambda match: remarks[int(match.group(1))],
                                   transpose_lyrics(chord_song_text, transpose_value))
        # re-split into verses
        chord_slides = []
        verse_list = re.split(r'---\[Verse:(.+?)\]---', transposed_lyrics)
        # remove first blank entry
        verse_list = verse_list[1:]
        j = 0
        for i in range(0, len(verse_list), 2):
            if return_service_item:
                live_item['slides'][j]['chords'] = verse_list[i + 1].strip()
                j += 1
            else:
                chord_slides.append({'chords': verse_list[i + 1].strip(), 'verse': verse_list[i]})
        if return_service_item:
            live_item['chords_transposed'] = True
            live_item['slides'][live_controller.selected_row]['selected'] = True
            json_live_item = json.dumps(live_item, cls=OpenLPJSONEncoder)
            return Response(json_live_item, mimetype='application/json')
        return jsonify(chord_slides), 200
    abort(400)


@plugins.route('/alerts', methods=['POST'])
@login_required
def alert():
    """
    Sends an alert to be displayed.

    :param plugin: The name of the plugin.
    :type plugin: str
    :return: The HTTP code.
    :rtype: flask.Response
    """
    data = get_request_data()
    alert_text = data.get('text', '')
    if alert_text:
        alerts_plugin = Registry().get('plugin_manager').get_plugin_by_name('alerts')
        if alerts_plugin and alerts_plugin.status == PluginStatus.Active:
            Registry().get('alerts_manager').alerts_text.emit([alert_text])
            return '', 204
        tell('plugin-off', plugin='alerts')
    abort(400)
