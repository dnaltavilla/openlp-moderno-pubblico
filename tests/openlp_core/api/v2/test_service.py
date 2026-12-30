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
from unittest.mock import MagicMock

from openlp.core.common.registry import Registry


def test_retrieve_service_items(flask_client, settings):
    mocked_live_controller = MagicMock()
    mocked_live_controller.service_item = MagicMock()
    fake_service_manager = MagicMock()
    Registry().register('service_manager', fake_service_manager)
    Registry().register('live_controller', mocked_live_controller)
    res = flask_client.get('/api/v2/service/items').get_json()
    assert len(res) == 0


def test_service_set_requires_login(flask_client, settings):
    settings.setValue('api/authentication enabled', True)
    Registry().register('authentication_token', 'test-token')
    res = flask_client.post('/api/v2/service/show', json=dict())
    settings.setValue('api/authentication enabled', False)
    assert res.status_code == 401


def test_service_set_does_not_accept_get(flask_client, settings):
    res = flask_client.get('/api/v2/service/show')
    assert res.status_code == 405


def test_service_set_calls_service_manager(flask_client, settings):
    fake_service_manager = MagicMock()
    Registry().register('service_manager', fake_service_manager)
    live_controller = MagicMock(items_shown=1, is_processing=False)
    Registry().register('live_controller', live_controller)
    fake_service_manager.servicemanager_set_item.emit.side_effect = lambda number: setattr(
        live_controller, 'items_shown', 2)
    res = flask_client.post('/api/v2/service/show', json=dict(id=400))
    assert res.status_code == 204
    fake_service_manager.servicemanager_set_item.emit.assert_called_once_with(400)


def test_service_direction_requires_login(flask_client, settings):
    settings.setValue('api/authentication enabled', True)
    Registry().register('authentication_token', 'test-token')
    res = flask_client.post('/api/v2/service/progress', json=dict())
    settings.setValue('api/authentication enabled', False)
    assert res.status_code == 401


def test_service_direction_does_not_accept_get(flask_client, settings):
    res = flask_client.get('/api/v2/service/progress')
    assert res.status_code == 405


def test_service_direction_does_fails_on_wrong_data(flask_client, settings):
    res = flask_client.post('/api/v2/service/progress', json=dict(action='foo'))
    assert res.status_code == 400


def test_service_direction_calls_service_manager(flask_client, settings):
    fake_service_manager = MagicMock()
    Registry().register('service_manager', fake_service_manager)
    res = flask_client.post('/api/v2/service/progress', json=dict(action='next'))
    assert res.status_code == 204
    fake_service_manager.servicemanager_next_item.emit.assert_called_once()


def test_delete_service_items(flask_client, settings):
    fake_service_manager = MagicMock()
    Registry().register('service_manager', fake_service_manager)
    res = flask_client.post('/api/v2/service/delete_item', json='')
    assert res.status_code == 204
    fake_service_manager.servicemanager_delete_item.emit.assert_called_once()


def test_service_set_tells_that_nothing_went_live(flask_client, settings):
    """
    Test that the remote is told when the item is not there any more
    """
    # GIVEN: A service without the item
    Registry().register('service_manager', MagicMock())
    Registry().register('live_controller', MagicMock(items_shown=1, is_processing=False))
    # WHEN: It is sent live
    res = flask_client.post('/api/v2/service/show', json=dict(id=400))
    # THEN: It is not said that it worked
    assert res.status_code == 409
    assert res.get_json() == {'error': 'not-live'}


def test_delete_one_item(flask_client, settings):
    """The item which was named is removed, and not the one which is selected on the computer"""
    service_manager = MagicMock()
    service_manager.remove_item.side_effect = lambda identifier: identifier == 'one'
    Registry().register('service_manager', service_manager)
    assert flask_client.post('/api/v2/service/delete_item', json={'id': 'one'}).status_code == 204
    assert flask_client.post('/api/v2/service/delete_item', json={'id': 'other'}).status_code == 404
    service_manager.servicemanager_delete_item.emit.assert_not_called()


def test_preview(flask_client, settings):
    """What is in an item of the service can be seen without sending it live"""
    # GIVEN: A service with some pictures
    item = MagicMock(unique_identifier='abc', is_creating_slides=False)
    item.title, item.name = 'Pictures', 'images'
    item.is_text.return_value = False
    item.to_dict.return_value = {'slides': [{'title': 'One', 'img': 'data:1'}, {'title': 'Pictures'}]}
    service_manager = MagicMock(service_items=[{'service_item': item}])
    Registry().register('service_manager', service_manager)

    # WHEN: The remote asks for its preview, and for the one of an item which is not there
    result = flask_client.get('/api/v2/service/preview/abc')
    missing = flask_client.get('/api/v2/service/preview/nothing')

    # THEN: The pictures are there, and nothing went live
    assert result.json == {'title': 'Pictures', 'plugin': 'images', 'count': 2, 'slides': [
        {'tag': '', 'lines': ['One'], 'translation': [], 'image': 'data:1'},
        {'tag': '', 'lines': [], 'translation': [], 'image': None}]}
    assert missing.status_code == 404
    service_manager.servicemanager_set_item_by_uuid.emit.assert_not_called()
