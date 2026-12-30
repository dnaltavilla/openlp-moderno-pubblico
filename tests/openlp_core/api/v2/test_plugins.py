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
from collections import namedtuple
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from PySide6 import QtCore

from openlp.core.common.registry import Registry
from openlp.core.common.enum import PluginStatus
from openlp.core.display.render import Renderer
from openlp.core.lib.serviceitem import ServiceItem
from openlp.core.state import State
from openlp.core.api.versions.v2.plugins import search
from tests.openlp_core.lib.test_serviceitem import TEST_PATH as SERVICEITEM_TEST_PATH
from tests.utils import convert_file_service_item


def test_search_threaded(registry, settings):
    """Test that the search function calls the search method correctly when threaded"""
    # GIVEN: A mocked plugin, and plugin manager
    mocked_songs_plugin = MagicMock()
    mocked_songs_plugin.status = PluginStatus.Active
    mocked_songs_plugin.media_item.has_search = True
    mocked_songs_plugin.media_item.search._slots = MagicMock()  # ensure that the method is identified as threaded
    mocked_songs_plugin.media_item.staticMetaObject.invokeMethod.return_value = [[1, 'Test', 'This is a test']]
    mocked_plugin_manager = MagicMock(**{'get_plugin_by_name.return_value': mocked_songs_plugin})
    Registry().register('plugin_manager', mocked_plugin_manager)

    # WHEN: the search function is called
    result = search('songs', 'test')

    # THEN: A song should be returned via the invokeMethod method
    assert result == [[1, 'Test', 'This is a test']]
    mocked_songs_plugin.media_item.staticMetaObject.invokeMethod.assert_called_once()
    invoke_call = mocked_songs_plugin.media_item.staticMetaObject.invokeMethod.call_args_list[0]
    assert invoke_call.args[0] is mocked_songs_plugin.media_item
    assert invoke_call.args[1] == 'search'
    assert invoke_call.args[2] == QtCore.Qt.ConnectionType.DirectConnection


def test_search_unthreaded(registry, settings):
    """Test that the search function calls the search method correctly when we don't care about threads"""
    # GIVEN: A mocked plugin, and plugin manager
    mocked_songs_plugin = MagicMock()
    mocked_songs_plugin.status = PluginStatus.Active
    mocked_songs_plugin.media_item.has_search = True
    mocked_songs_plugin.media_item.search.return_value = [[1, 'Test', 'This is a test']]
    del mocked_songs_plugin.media_item.search._slots  # ensure that the method is identified as unthreaded
    mocked_plugin_manager = MagicMock(**{'get_plugin_by_name.return_value': mocked_songs_plugin})
    Registry().register('plugin_manager', mocked_plugin_manager)

    # WHEN: the search function is called
    result = search('songs', 'test')

    # THEN: A song should be returned via the regular search method
    assert result == [[1, 'Test', 'This is a test']]
    mocked_songs_plugin.media_item.staticMetaObject.invokeMethod.assert_not_called()
    mocked_songs_plugin.media_item.search.assert_called_once_with('test', False)


def test_search_nothing(registry, settings):
    """Test that the search function returns None when there are no plugins by that name enabled"""
    # GIVEN: A mocked plugin, and plugin manager
    mocked_songs_plugin = MagicMock()
    mocked_songs_plugin.status = PluginStatus.Disabled
    mocked_plugin_manager = MagicMock(**{'get_plugin_by_name.return_value': mocked_songs_plugin})
    Registry().register('plugin_manager', mocked_plugin_manager)

    # WHEN: the search function is called
    result = search('songs', 'test')

    # THEN: None should be returned
    assert result is None


def test_bibles_search_options_returns_list(flask_client, settings):
    """
    Test a list is returned when a plugin's search options are requested.

    Returns an empty list here because the plugin is mocked so there are no options.
    """
    # GIVEN: A mocked plugin
    mock_plugin_manager = MagicMock()
    mock_plugin_manager.get_plugin_by_name.return_value = MagicMock()
    Registry().register('plugin_manager', mock_plugin_manager)

    # WHEN: Search options are requested
    res = flask_client.get('/api/v2/plugins/bibles/search-options').get_json()

    # THEN: A empty list should be returned
    assert res == []


def test_bibles_set_search_options_sets_bible_version(flask_client, settings):
    """
    Test that a search option post request sends the correct values to the plugin,
    and returns the correct status code.
    """
    # GIVEN: A mocked bible plugin
    mock_plugin_manager = MagicMock()
    mock_bible_plugin = MagicMock()
    mock_bible_plugin.status = PluginStatus.Active
    mock_bible_plugin.media_item = MagicMock(set_search_option=MagicMock(return_value=True))
    mock_plugin_manager.get_plugin_by_name.return_value = mock_bible_plugin
    Registry().register('plugin_manager', mock_plugin_manager)

    # WHEN: The primary bible is requested to change via the api
    res = flask_client.post('/api/v2/plugins/bibles/search-options', json=dict(option='primary bible', value='foo'))

    # THEN: Returns correct status code and sends correct values to plugin.
    assert res.status_code == 204
    mock_bible_plugin.media_item.set_search_option.assert_called_once_with('primary bible', 'foo')


def test_plugin_set_search_option_aborts_if_no_option(flask_client, settings):
    Registry().register('plugin_manager', MagicMock())
    res = flask_client.post('/api/v2/plugins/songs/search-options', json={})
    assert res.status_code == 400


def test_plugin_set_search_option_aborts_if_invalid_option(flask_client, settings):
    Registry().register('plugin_manager', MagicMock())
    res1 = flask_client.post('/api/v2/plugins/songs/search-options', json=dict(option=['']))
    res2 = flask_client.post('/api/v2/plugins/songs/search-options', json=dict(option={1: '', 2: ''}))
    assert res1.status_code == 400
    assert res2.status_code == 400


def test_plugin_search_options_returns_no_search_options(flask_client, settings):
    Registry().register('plugin_manager', MagicMock())
    res = flask_client.get('/api/v2/plugins/songs/search-options')
    assert res.status_code == 200


def test_plugin_set_search_option_returns_plugin_exception(flask_client, settings):
    Registry().register('plugin_manager', MagicMock())
    res = flask_client.post('/api/v2/plugins/songs/search-options', json=dict(option=''))
    assert res.status_code == 400


def test_plugin_songs_transpose_returns_plugin_exception(flask_client, settings):
    Registry().register('plugin_manager', MagicMock())
    res = flask_client.get('/api/v2/plugins/songs/transpose-live-item/test')
    assert res.status_code == 400


TransposeMockReturn = namedtuple('TransposeMockReturn', ['renderer_mock_any_attr', 'live_controller_mock'])


def _init_transpose_mocks():
    # GIVEN: A mocked plugin_manager, live_controller, renderer and a real service item with the internal slide cache
    # filled
    Registry().register('plugin_manager', MagicMock())
    renderer_mock = MagicMock()
    # Mocking every Renderer attribute with a shared mock so we can know whether any property of it was called
    renderer_mock_any_attr = MagicMock(name='Renderer attribute/call')
    for name in dir(Renderer):
        # Mocking every Renderer property
        # skipping dunder/hide methods
        if not name.startswith('_'):
            setattr(renderer_mock, name, renderer_mock_any_attr)
    # Mocking format_slides to return the correct data to ServiceItem
    renderer_mock.format_slide.side_effect = lambda text, item: text
    Registry().register('renderer', renderer_mock)
    service_item = ServiceItem()
    live_controller_mock = MagicMock()
    live_controller_mock.service_item = service_item
    Registry().register('live_controller', live_controller_mock)
    # Using a real item to test this
    line = convert_file_service_item(SERVICEITEM_TEST_PATH, 'serviceitem-song-linked-audio.osj')
    State().load_settings()  # needed to make the below method not fail
    service_item.set_from_service(line, Path('/test/'))
    # Trying to retrive the slides to trigger the cache prime process (as it's primed when using the service item first
    # time in OpenLP)
    service_item.rendered_slides
    # Resetting the mocks to correctly compute illegal calls
    renderer_mock_any_attr.reset_mock()
    renderer_mock.format_slides.reset_mock()

    return TransposeMockReturn(renderer_mock_any_attr=renderer_mock_any_attr,
                               live_controller_mock=live_controller_mock)


def test_plugin_songs_transpose_wont_call_renderer(flask_client, settings):
    """
    Tests whether the transpose endpoint won't tries to use any Renderer method; the endpoint needs to operate using
    already-primed caches (as that's what the /live-item endpoint does); also using Renderer from outside the Qt loop
    causes it to crash.

    See https://gitlab.com/openlp/openlp/-/merge_requests/516 for some background on this.
    """
    # GIVEN: The default mocks for Transpose API
    mocks = _init_transpose_mocks()

    # WHEN: The endpoint is called
    flask_client.get('/api/v2/plugins/songs/transpose-live-item/-1')

    # THEN: The renderer should not be called
    mocks.renderer_mock_any_attr.assert_not_called()


def test_plugin_songs_transpose_accepts_response_format_service_item(flask_client, settings):
    """
    Tests whether the transpose's return_service_item parameter works
    """

    # GIVEN: The default mocks for Transpose API and the default response
    _init_transpose_mocks()

    # WHEN: The transpose action returning service_item is called
    service_item_res = flask_client.get('/api/v2/plugins/songs/transpose-live-item/-1?response_format=service_item')

    # THEN: The service item response shouldn't match normal response and should be a service_item response
    response = service_item_res.json
    assert 'capabilities' in response


def test_plugin_songs_transpose_keeps_remarks(flask_client, settings):
    """
    Something between brackets which is not a chord stays as it is, and the chords are still transposed
    """
    # GIVEN: A song with a remark
    mocks = _init_transpose_mocks()
    mocks.live_controller_mock.selected_row = 0
    mocks.live_controller_mock.service_item.rendered_slides[0]['chords'] = '[D]Uno [x2] [A/C#]due [piano]'

    # WHEN: It is transposed
    response = flask_client.get('/api/v2/plugins/songs/transpose-live-item/2?response_format=service_item')

    # THEN: Only the chords are different
    assert response.json['slides'][0]['chords'] == '[E]Uno [x2] [B/D#]due [piano]'


def test_plugin_songs_transpose_marks_selected_slide(flask_client, settings):
    """
    Tests whether the transpose's endpoint marks the active slide
    """

    # GIVEN: The default mocks for Transpose API and the default response
    mocks = _init_transpose_mocks()
    mocks.live_controller_mock.selected_row = 1

    # WHEN: The transpose action returning service_item is called
    service_item_res = flask_client.get('/api/v2/plugins/songs/transpose-live-item/-1?response_format=service_item')

    # THEN: The service item response shouldn't match normal response and should be a service_item response
    response = service_item_res.json
    assert response['slides'][1]['selected'] is True


def test_find_songs_view(flask_client, settings, registry):
    """The web remote gets the songs, but only after the login"""
    plugin = MagicMock()
    plugin.media_item.find_quickly.return_value = [{'id': 1}]
    Registry().register('songs_plugin', plugin)
    assert flask_client.get('/api/v2/plugins/songs/find?text=abc').get_json() == [{'id': 1}]
    plugin.media_item.find_quickly.assert_called_once_with('abc')
    plugin.is_active.return_value = False
    assert flask_client.get('/api/v2/plugins/songs/find').get_json() == []
    settings.setValue('api/authentication enabled', True)
    Registry().register('authentication_token', 'token')
    assert flask_client.get('/api/v2/plugins/songs/find').status_code == 401


def test_song_titles_view(flask_client, settings, registry):
    """The singers get the names of the songs without a login, but only in the local network"""
    settings.setValue('api/authentication enabled', True)
    Registry().register('authentication_token', 'token')
    plugin = MagicMock()
    titles = plugin.media_item.get_titles.return_value = [{'title': 'One', 'alternate_title': '', 'version': ''}]
    Registry().register('songs_plugin', plugin)
    url = '/api/v2/plugins/songs/titles'
    assert flask_client.get(url).get_json() == titles
    assert flask_client.get(url, environ_base={'REMOTE_ADDR': '8.8.8.8'}).status_code == 403
    plugin.is_active.return_value = False
    assert flask_client.get(url).get_json() == []


@pytest.fixture
def songs_media_item(registry, settings):
    """The songs plugin, and a service where it adds its items"""
    service_items = []
    media_item = MagicMock(**{'add_to_service_remote.side_effect': service_items.append})
    plugin = MagicMock(status=PluginStatus.Active, media_item=media_item)
    Registry().register('plugin_manager', MagicMock(**{
        'get_plugin_by_name.side_effect': lambda name: plugin if name == 'songs' else None}))
    Registry().register('service_manager', MagicMock(service_items=service_items))
    return media_item


def test_add_in_gui_thread(flask_client, songs_media_item):
    """The item is made in the thread of the user interface. From another thread it would be deleted too early."""
    # GIVEN: A user interface which writes down what runs in its thread
    is_inside = []
    songs_media_item.create_item_from_id.side_effect = lambda item_id: (item_id, list(is_inside))

    def run(function, **kwargs):
        is_inside.append(True)
        return function()

    # WHEN: A song is added
    with patch('openlp.core.api.versions.v2.plugins.run_in_gui_thread', side_effect=run):
        response = flask_client.post('/api/v2/plugins/songs/add', json={'id': 7})

    # THEN: Everything was done there
    assert response.status_code == 204
    songs_media_item.add_to_service_remote.assert_called_once_with([(7, [True]), True])


@pytest.mark.parametrize('data', [None, {}, [1], {'id': None}, {'id': 0}, {'id': [1]}, {'id': True}, {'other': 1}])
@pytest.mark.parametrize('action', ['add', 'live', 'preview'])
def test_without_id(action, data, flask_client, songs_media_item):
    """Without an id nothing happens. The item which is selected on the computer must not be used instead."""
    assert flask_client.post(f'/api/v2/plugins/songs/{action}', json=data).status_code == 400
    songs_media_item.create_item_from_id.assert_not_called()
    songs_media_item.songs_go_live.emit.assert_not_called()


@pytest.mark.parametrize('action', ['add', 'live', 'preview'])
def test_unknown_plugin(action, flask_client, songs_media_item):
    """A plugin which does not exist"""
    assert flask_client.post(f'/api/v2/plugins/nothing/{action}', json={'id': 1}).status_code == 404


@pytest.mark.parametrize('item, is_refused', [(None, False), ([], False), ('item', True)])
def test_add_nothing(item, is_refused, flask_client, songs_media_item):
    """The remote is told when nothing was added: the item was deleted, or OpenLP could not use it"""
    songs_media_item.create_item_from_id.return_value = item
    songs_media_item.add_to_service_remote.side_effect = None
    assert flask_client.post('/api/v2/plugins/songs/add', json={'id': 7}).status_code == 404
    assert songs_media_item.add_to_service_remote.called is is_refused


def make_text_item(slides):
    """An item with only words, whose slides are ready"""
    item = MagicMock(is_creating_slides=False, display_slides=slides)
    item.title, item.name = 'Amazing Grace', 'songs'
    item.is_text.return_value = True
    return item


def test_preview(flask_client, songs_media_item):
    """The words of a song can be read before it goes live, and nothing else changes"""
    # GIVEN: A song with more slides than a preview shows
    slides = [{'verse': 'V1', 'text': 'Amazing grace \n\n how sweet', 'translation': 'Grazia'}] + \
        [{'verse': 'C1', 'text': 'la'}] * 99
    songs_media_item.build_service_item.return_value = make_text_item(slides)

    # WHEN: The remote asks for its preview
    result = flask_client.post('/api/v2/plugins/songs/preview', json={'id': 7})

    # THEN: The first slides are there, and it did not go anywhere
    assert result.status_code == 200
    assert (result.json['title'], result.json['count'], len(result.json['slides'])) == ('Amazing Grace', 100, 60)
    assert result.json['slides'][0] == {'tag': 'V1', 'lines': ['Amazing grace', 'how sweet'],
                                        'translation': ['Grazia']}
    songs_media_item.create_item_from_id.assert_called_once_with(7)
    songs_media_item.songs_go_live.emit.assert_not_called()
    songs_media_item.add_to_service_remote.assert_not_called()


@pytest.mark.parametrize('item, built', [(None, 'item'), ([], 'item'), ('item', None)])
def test_preview_nothing(item, built, flask_client, songs_media_item):
    """An item which is not there any more has no preview"""
    songs_media_item.create_item_from_id.return_value = item
    songs_media_item.build_service_item.return_value = built
    assert flask_client.post('/api/v2/plugins/songs/preview', json={'id': 7}).status_code == 404


def test_preview_login(flask_client, songs_media_item, settings):
    """Who has not logged in can not look through the songs"""
    settings.setValue('api/authentication enabled', True)
    Registry().register('authentication_token', 'foobar')
    assert flask_client.post('/api/v2/plugins/songs/preview', json={'id': 7}).status_code == 401
    songs_media_item.build_service_item.assert_not_called()
