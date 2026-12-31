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
import threading
from pathlib import Path
from unittest.mock import MagicMock, PropertyMock, patch

import pytest
from flask.testing import FlaskClient
from PySide6 import QtCore, QtTest

from openlp.core.api.lib import service_item_to_dict
from openlp.core.common.registry import Registry
from openlp.core.common.settings import Settings


def test_retrieve_live_items(flask_client: FlaskClient, registry: Registry, settings: Settings):
    """
    Test the live-item endpoint with a mocked service item
    """
    # GIVEN: A mocked controller with a mocked service item
    fake_live_controller = MagicMock()
    fake_live_controller.service_item = MagicMock()
    fake_live_controller.selected_row = 0
    fake_live_controller.service_item.unique_identifier = 42
    fake_live_controller.service_item.to_dict.return_value = {'slides': [{'selected': False}]}
    Registry().register('live_controller', fake_live_controller)

    # WHEN: The live-item endpoint is called
    res = flask_client.get('/api/v2/controller/live-items').get_json()

    # THEN: The correct item data should be returned
    assert res == {'slides': [{'selected': True}], 'id': '42'}


def test_controller_set_requires_login(flask_client: FlaskClient, registry: Registry, settings: Settings):
    settings.setValue('api/authentication enabled', True)
    Registry().register('authentication_token', 'foobar')
    res = flask_client.post('/api/v2/controller/show', json=dict())
    settings.setValue('api/authentication enabled', False)
    assert res.status_code == 401


def test_controller_set_does_not_accept_get(flask_client: FlaskClient, registry: Registry, settings: Settings):
    res = flask_client.get('/api/v2/controller/show')
    assert res.status_code == 405


def test_controller_set_aborts_on_unspecified_controller(flask_client: FlaskClient, registry: Registry,
                                                         settings: Settings):
    res = flask_client.post('/api/v2/controller/show', json={})
    assert res.status_code == 400


def test_controller_set_calls_live_controller(flask_client: FlaskClient, registry: Registry, settings: Settings):
    fake_live_controller = MagicMock()
    Registry().register('live_controller', fake_live_controller)
    res = flask_client.post('/api/v2/controller/show', json={'id': 400})
    assert res.status_code == 204
    fake_live_controller.slidecontroller_live_set.emit.assert_called_once_with([400])


def test_controller_direction_requires_login(flask_client: FlaskClient, registry: Registry, settings: Settings):
    settings.setValue('api/authentication enabled', True)
    Registry().register('authentication_token', 'foobar')
    res = flask_client.post('/api/v2/controller/progress', json=dict())
    settings.setValue('api/authentication enabled', False)
    assert res.status_code == 401


def test_controller_direction_does_not_accept_get(flask_client: FlaskClient, registry: Registry, settings: Settings):
    res = flask_client.get('/api/v2/controller/progress')
    assert res.status_code == 405


def test_controller_direction_does_fails_on_wrong_data(flask_client: FlaskClient, registry: Registry,
                                                       settings: Settings):
    res = flask_client.post('/api/v2/controller/progress', json={'action': 'foo'})
    assert res.status_code == 400


def test_controller_direction_does_fails_on_missing_data(flask_client: FlaskClient, registry: Registry,
                                                         settings: Settings):
    res = flask_client.post('/api/v2/controller/progress', json={})
    assert res.status_code == 400


def test_controller_direction_calls_service_manager(flask_client: FlaskClient, registry: Registry, settings: Settings):
    fake_live_controller = MagicMock()
    Registry().register('live_controller', fake_live_controller)
    res = flask_client.post('/api/v2/controller/progress', json=dict(action='next'))
    assert res.status_code == 204
    fake_live_controller.slidecontroller_live_next.emit.assert_called_once()


# Themes tests
def test_controller_get_theme_level_returns_valid_theme_level_global(flask_client: FlaskClient, registry: Registry,
                                                                     settings: Settings):
    settings.setValue('themes/theme level', 1)
    res = flask_client.get('/api/v2/controller/theme-level').get_json()
    assert res == 'global'


def test_controller_get_theme_level_returns_valid_theme_level_service(flask_client: FlaskClient, registry: Registry,
                                                                      settings: Settings):
    settings.setValue('themes/theme level', 2)
    res = flask_client.get('/api/v2/controller/theme-level').get_json()
    assert res == 'service'


def test_controller_get_theme_level_returns_valid_theme_level_song(flask_client: FlaskClient, registry: Registry,
                                                                   settings: Settings):
    settings.setValue('themes/theme level', 3)
    res = flask_client.get('/api/v2/controller/theme-level').get_json()
    assert res == 'song'


def test_controller_set_theme_level_aborts_if_no_theme_level(flask_client: FlaskClient, registry: Registry,
                                                             settings: Settings):
    res = flask_client.post('/api/v2/controller/theme-level', json={})
    assert res.status_code == 400


def test_controller_set_theme_level_aborts_if_invalid_theme_level(flask_client: FlaskClient, registry: Registry,
                                                                  settings: Settings):
    fake_theme_manager = MagicMock()
    Registry().register('theme_manager', fake_theme_manager)
    res = flask_client.post('/api/v2/controller/theme-level', json=dict(level='foo'))
    assert res.status_code == 400
    fake_theme_manager.theme_level_updated.emit.assert_not_called()


def test_controller_set_theme_level_sets_theme_level_global(flask_client: FlaskClient, registry: Registry,
                                                            settings: Settings):
    fake_theme_manager = MagicMock()
    Registry().register('theme_manager', fake_theme_manager)
    res = flask_client.post('/api/v2/controller/theme-level', json=dict(level='global'))
    assert res.status_code == 204
    assert Registry().get('settings').value('themes/theme level') == 1
    fake_theme_manager.theme_level_updated.emit.assert_called_once()


def test_controller_set_theme_level_sets_theme_level_service(flask_client: FlaskClient, registry: Registry,
                                                             settings: Settings):
    fake_theme_manager = MagicMock()
    Registry().register('theme_manager', fake_theme_manager)
    res = flask_client.post('/api/v2/controller/theme-level', json=dict(level='service'))
    assert res.status_code == 204
    assert Registry().get('settings').value('themes/theme level') == 2
    fake_theme_manager.theme_level_updated.emit.assert_called_once()


def test_controller_set_theme_level_sets_theme_level_song(flask_client: FlaskClient, registry: Registry,
                                                          settings: Settings):
    fake_theme_manager = MagicMock()
    Registry().register('theme_manager', fake_theme_manager)
    res = flask_client.post('/api/v2/controller/theme-level', json=dict(level='song'))
    assert res.status_code == 204
    assert Registry().get('settings').value('themes/theme level') == 3
    fake_theme_manager.theme_level_updated.emit.assert_called_once()


def test_controller_get_themes_retrieves_themes_list(flask_client: FlaskClient, registry: Registry, settings: Settings):
    Registry().register('theme_manager', MagicMock())
    Registry().register('service_manager', MagicMock())
    res = flask_client.get('api/v2/controller/themes').get_json()
    assert type(res) is list


@patch('openlp.core.api.versions.v2.controller.image_to_data_uri')
def test_controller_get_themes_retrieves_themes_list_service(mocked_image_to_data_uri: MagicMock,
                                                             flask_client: FlaskClient, registry: Registry,
                                                             settings: Settings):
    settings.setValue('themes/theme level', 2)
    mocked_theme_manager = MagicMock()
    mocked_theme_manager.theme_path = Path()
    mocked_service_manager = MagicMock()
    mocked_service_manager.service_theme = 'test_theme'
    Registry().register('theme_manager', mocked_theme_manager)
    Registry().register('service_manager', mocked_service_manager)
    Registry().register_function('get_theme_names', MagicMock(side_effect=[['theme1', 'test_theme', 'theme2']]))
    mocked_image_to_data_uri.return_value = ''
    res = flask_client.get('api/v2/controller/themes').get_json()
    assert res == [{'thumbnail': '', 'name': 'theme1', 'selected': False},
                   {'thumbnail': '', 'name': 'test_theme', 'selected': True},
                   {'thumbnail': '', 'name': 'theme2', 'selected': False}]


def test_controller_get_theme_data(flask_client: FlaskClient, registry: Registry, settings: Settings):
    Registry().register_function('get_theme_names', MagicMock(side_effect=[['theme1', 'theme2']]))
    Registry().register('theme_manager', MagicMock())
    res = flask_client.get('api/v2/controller/themes/theme1')
    assert res.status_code == 200


def test_controller_get_theme_data_invalid_theme(flask_client: FlaskClient, registry: Registry, settings: Settings):
    Registry().register_function('get_theme_names', MagicMock(side_effect=[['theme1', 'theme2']]))
    Registry().register('theme_manager', MagicMock())
    res = flask_client.get('api/v2/controller/themes/imaginarytheme')
    assert res.status_code == 404


def test_controller_get_live_theme_data(flask_client: FlaskClient, registry: Registry, settings: Settings):
    fake_live_controller = MagicMock()
    theme = MagicMock()
    theme.export_theme_self_contained.return_value = '[[], []]'
    fake_live_controller.service_item.get_theme_data.return_value = theme
    Registry().register('live_controller', fake_live_controller)
    res = flask_client.get('api/v2/controller/live-theme')
    assert res.status_code == 200
    assert res.get_json() == [[], []]


def test_controller_get_live_theme_data_no_service_item(flask_client: FlaskClient, registry: Registry,
                                                        settings: Settings):
    fake_theme_manager = MagicMock()
    fake_live_controller = MagicMock()
    theme = MagicMock()
    theme.export_theme_self_contained.return_value = '[[], [], []]'
    fake_theme_manager.get_theme_data.return_value = theme
    fake_live_controller.service_item = None
    Registry().register('theme_manager', fake_theme_manager)
    Registry().register('live_controller', fake_live_controller)
    res = flask_client.get('api/v2/controller/live-theme')
    assert res.status_code == 200
    assert res.get_json() == [[], [], []]


def test_controller_get_theme_returns_current_theme_global(flask_client: FlaskClient, registry: Registry,
                                                           settings: Settings):
    settings.setValue('themes/theme level', 1)
    settings.setValue('themes/global theme', 'Default')
    res = flask_client.get('/api/v2/controller/theme')
    assert res.status_code == 200
    assert res.get_json() == 'Default'


def test_controller_get_theme_returns_current_theme_service(flask_client: FlaskClient, registry: Registry,
                                                            settings: Settings):
    settings.setValue('themes/theme level', 2)
    settings.setValue('servicemanager/service theme', 'Service')
    res = flask_client.get('/api/v2/controller/theme')
    assert res.status_code == 200
    assert res.get_json() == 'Service'


def test_controller_set_theme_aborts_if_no_theme(flask_client: FlaskClient, registry: Registry, settings: Settings):
    res = flask_client.post('/api/v2/controller/theme', json={})
    assert res.status_code == 400


def test_controller_set_theme_sets_global_theme(flask_client: FlaskClient, registry: Registry, settings: Settings):
    fake_theme_manager = MagicMock()
    Registry().register('theme_manager', fake_theme_manager)
    settings.setValue('themes/theme level', 1)
    res = flask_client.post('/api/v2/controller/theme', json=dict(theme='test'))
    assert res.status_code == 204


def test_controller_set_theme_sets_service_theme(flask_client: FlaskClient, registry: Registry, settings: Settings):
    fake_service_manager = MagicMock()
    Registry().register('service_manager', fake_service_manager)
    settings.setValue('themes/theme level', 2)
    res = flask_client.post('/api/v2/controller/theme', json=dict(theme='test'))
    assert res.status_code == 204


def test_controller_set_theme_returns_song_exception(flask_client: FlaskClient, registry: Registry, settings: Settings):
    settings.setValue('themes/theme level', 3)
    res = flask_client.post('/api/v2/controller/theme', json=dict(theme='test'))
    assert res.status_code == 501


@pytest.fixture()
def theme_controller(registry: Registry, settings: Settings, tmp_path: Path):
    """A live controller which knows two themes"""
    (tmp_path / 'thumbnails').mkdir()
    (tmp_path / 'thumbnails' / 'Blue.png').write_bytes(b'png')
    registry.register('theme_manager', MagicMock(theme_path=tmp_path))
    controller = MagicMock()
    controller.get_theme_state.side_effect = lambda: {'possible': True, 'title': 'T', 'theme': 'Blue', 'is_own': False,
                                                      'names': ['Blue', 'Red']}
    controller.change_theme.return_value = None
    registry.register('live_controller', controller)
    with patch('openlp.core.api.versions.v2.controller.run_in_gui_thread', side_effect=lambda function: function()):
        yield controller


def test_get_theme_choice(flask_client: FlaskClient, theme_controller: MagicMock):
    """The remote gets the themes with their pictures, if there are any"""
    data = flask_client.get('/api/v2/controller/theme-choice').get_json()
    assert data['theme'] == 'Blue' and data['possible']
    assert [theme['name'] for theme in data['themes']] == ['Blue', 'Red']
    assert data['themes'][0]['thumbnail'].startswith('data:') and data['themes'][1]['thumbnail'] == ''


@pytest.mark.parametrize('body, problem, status, call', [
    ({'theme': 'Red'}, None, 200, ('Red', False)), ({'theme': 'Red', 'for_all': True}, None, 200, ('Red', True)),
    ({'theme': None}, None, 200, (None, False)), ({'theme': 'No'}, 'no-theme', 404, ('No', False)),
    ({'theme': 'Red'}, 'nothing-live', 409, ('Red', False)), ({'theme': None, 'for_all': True}, None, 400, None),
    ({'theme': 5}, None, 400, None), ({'for_all': False}, None, 400, None),
    ({'theme': 'Red', 'for_all': 1}, None, 400, None)])
def test_set_theme_choice(body, problem, status, call, flask_client: FlaskClient, theme_controller: MagicMock):
    """The theme can be changed with every theme level, and wrong requests change nothing"""
    theme_controller.change_theme.return_value = problem
    assert flask_client.post('/api/v2/controller/theme-choice', json=body).status_code == status
    assert [one.args for one in theme_controller.change_theme.call_args_list] == ([call] if call else [])


def test_progress_checks_the_action(flask_client: FlaskClient, registry: Registry, settings: Settings):
    """An action which is not a text is a bad request, and not an error of OpenLP"""
    assert flask_client.post('/api/v2/controller/progress', json={'action': 5}).status_code == 400


def test_controller_clear_live(flask_client: FlaskClient, registry: Registry, settings: Settings):
    Registry().register('live_controller', MagicMock())
    res = flask_client.post('/api/v2/controller/clear/live')
    assert res.status_code == 204


def test_controller_clear_invalid(flask_client: FlaskClient, registry: Registry, settings: Settings):
    res = flask_client.post('/api/v2/controller/clear/my_screen')
    assert res.status_code == 404


def test_live_items_in_gui_thread(registry: Registry, settings: Settings):
    """Test that the slides are created in the thread of the user interface, and only when nobody is creating them"""
    controller = MagicMock(selected_row=1)
    item = controller.service_item
    type(item).is_creating_slides = PropertyMock(side_effect=[True, True, False])
    threads = []
    item.to_dict.side_effect = lambda *args: threads.append(threading.current_thread()) or {'args': args}
    results = []
    worker = threading.Thread(target=lambda: results.append(service_item_to_dict(controller, is_only_selected=True)))
    worker.start()
    deadline = QtCore.QDeadlineTimer(5000)
    while worker.is_alive() and not deadline.hasExpired():
        QtTest.QTest.qWait(5)
    assert threads == [threading.main_thread()]
    assert results == [({'args': (True, 1), 'id': str(item.unique_identifier)}, 1)]


# The number on Innari.it is only there when OpenLP is in Italian, as it can be on the computer with the tests
@patch('openlp.plugins.songs.lib.innari.is_offered', MagicMock(return_value=False))
def test_live_text(flask_client: FlaskClient, registry: Registry, settings: Settings):
    """Test that the words of the whole live item are there for everybody, with the translation"""
    settings.setValue('api/authentication enabled', True)
    Registry().register('authentication_token', 'foobar')
    controller = MagicMock(selected_row=1)
    item = controller.service_item = MagicMock(title='Song', unique_identifier=42, is_creating_slides=False,
                                               **{'is_text.return_value': True})
    item.name = 'songs'
    item.data_string = {'alternate_title': 'Canto', 'version_name': 'Choir'}
    item.display_slides = [{'verse': 'v1', 'text': 'One\n\nTwo', 'translation': 'Uno\nDue'},
                           {'verse': 'c1', 'text': 'Chorus', 'translation': ''}]
    Registry().register('live_controller', controller)
    assert flask_client.get('/api/v2/controller/live-text').json == {
        'id': '42', 'title': 'Song', 'alternate_title': 'Canto', 'version': 'Choir', 'is_text': True,
        'plugin': 'songs', 'selected': 1, 'chorus': 'C', 'is_presentation': False,
        'slides': [{'tag': 'v1', 'lines': ['One', 'Two'], 'translation': ['Uno', 'Due']},
                   {'tag': 'c1', 'lines': ['Chorus'], 'translation': []}]}
    item.is_text.return_value = False
    assert flask_client.get('/api/v2/controller/live-text').json['slides'] == []
    controller.service_item = None
    assert flask_client.get('/api/v2/controller/live-text').json['id'] == ''


def test_live_text_innari(flask_client: FlaskClient, registry: Registry, settings: Settings):
    """Test that the app for the singers gets the number of the song on Innari.it, only when OpenLP offers the site"""
    controller = MagicMock(selected_row=0)
    item = controller.service_item = MagicMock(title='Song', unique_identifier='innari', edit_id=7, display_slides=[],
                                               is_creating_slides=False, **{'is_text.return_value': True})
    item.name = 'songs'
    Registry().register('live_controller', controller)
    Registry().register('songs_plugin', MagicMock())

    def get():
        return flask_client.get('/api/v2/controller/live-text').json

    with patch('openlp.plugins.songs.lib.innari.is_offered', return_value=False):
        assert 'innari' not in get()
    with patch('openlp.plugins.songs.lib.innari.is_offered', return_value=True), \
            patch('openlp.plugins.songs.lib.versions.get_innari_source') as mocked_source, \
            patch('openlp.core.api.lib.time.monotonic', return_value=1000) as mocked_time:
        mocked_source.return_value = (123, MagicMock())
        assert get()['innari'] == '123'
        # A whole choir asks for it
        assert get()['innari'] == '123'
        assert mocked_source.call_count == 1
        # The user has changed the link
        mocked_source.return_value = None
        mocked_time.return_value = 1010
        assert get()['innari'] == ''
        # Something else is live
        mocked_source.return_value = (5, MagicMock())
        item.unique_identifier = 'other'
        assert get()['innari'] == '5'
        item.name = 'bibles'
        assert get()['innari'] == ''


@pytest.mark.parametrize('method', ['get', 'post'])
def test_translation_requires_login(method: str, flask_client: FlaskClient, registry: Registry, settings: Settings):
    """Test that nobody can change the translation without a login"""
    settings.setValue('api/authentication enabled', True)
    Registry().register('authentication_token', 'foobar')
    controller = MagicMock()
    Registry().register('live_controller', controller)
    assert getattr(flask_client, method)('/api/v2/controller/translation', json={'visible': True}).status_code == 401
    controller.change_translation.assert_not_called()


def test_translation(flask_client: FlaskClient, registry: Registry, settings: Settings):
    """Test showing the translation, and what is told when it is not possible"""
    Registry().register('authentication_token', 'foobar')
    controller = MagicMock()
    controller.get_translation_state.return_value = {'visible': True}
    controller.change_translation.return_value = None
    Registry().register('live_controller', controller)
    url, headers = '/api/v2/controller/translation', {'Authorization': 'foobar'}
    assert flask_client.get(url, headers=headers).json == {'visible': True}
    assert flask_client.post(url, headers=headers, json={'visible': True, 'language': 'it'}).json == {'visible': True}
    controller.change_translation.assert_called_once_with(True, 'it', None)
    controller.change_translation.return_value = 'package-missing'
    response = flask_client.post(url, headers=headers, json={'visible': True, 'language': 'fr'})
    assert response.status_code == 409 and response.json['error'] == 'package-missing'
    for wrong in ({}, {'visible': 'yes'}, {'visible': True, 'language': 3}, []):
        assert flask_client.post(url, headers=headers, json=wrong).status_code == 400


@pytest.mark.parametrize('item_id', ['a', None, -1, [1], {}])
def test_controller_set_wrong_slide(item_id, flask_client: FlaskClient, registry: Registry, settings: Settings):
    """A slide which is not a number is refused, and the user interface does not get it"""
    fake_live_controller = MagicMock()
    Registry().register('live_controller', fake_live_controller)
    assert flask_client.post('/api/v2/controller/show', json={'id': item_id}).status_code == 400
    fake_live_controller.slidecontroller_live_set.emit.assert_not_called()


@pytest.mark.parametrize('path', ['controller/show', 'controller/progress', 'controller/theme', 'core/display',
                                  'core/login', 'plugins/alerts', 'service/progress'])
def test_data_without_names(path, flask_client: FlaskClient, registry: Registry, settings: Settings):
    """A list instead of names and values is an error of the caller, not of the server"""
    assert flask_client.post(f'/api/v2/{path}', json=[1]).status_code == 400


@pytest.mark.parametrize('theme, status', [(None, 400), ('', 400), (5, 400), ('nothing', 404), ('Blue', 204)])
def test_controller_set_theme_checks_theme(theme, status, flask_client: FlaskClient, registry: Registry,
                                           settings: Settings):
    """Only a theme which exists becomes the theme of everything"""
    settings.setValue('themes/theme level', 1)
    settings.setValue('themes/global theme', 'Old')
    Registry().register('theme_manager', MagicMock())
    Registry().register_function('get_theme_names', MagicMock(return_value=['Blue', 'Old']))
    assert flask_client.post('/api/v2/controller/theme', json={'theme': theme, 'other': 1}).status_code == status
    assert settings.value('themes/global theme') == ('Blue' if status == 204 else 'Old')


@pytest.mark.parametrize('body, is_there, status', [
    ({'interrupted': True}, True, 204), ({'interrupted': True}, False, 404), ({'interrupted': 1}, True, 400)])
def test_interrupt(flask_client: FlaskClient, registry: Registry, settings: Settings, body: dict, is_there: bool,
                   status: int):
    """Test that a remote can end the presentation"""
    controller = MagicMock()
    controller.set_interrupted.return_value = is_there
    Registry().register('live_controller', controller)
    assert flask_client.post('/api/v2/controller/interrupt', json=body).status_code == status


def test_interrupt_needs_login(flask_client: FlaskClient, registry: Registry, settings: Settings):
    """Test that nobody else can end it"""
    settings.setValue('api/authentication enabled', True)
    Registry().register('authentication_token', 'foobar')
    controller = MagicMock()
    Registry().register('live_controller', controller)
    assert flask_client.post('/api/v2/controller/interrupt', json={'interrupted': True}).status_code == 401
    controller.set_interrupted.assert_not_called()


def test_get_themes_without_pictures(flask_client: FlaskClient, registry: Registry, settings: Settings, tmp_path: Path):
    """The themes are listed also when the picture of one of them is missing"""
    (tmp_path / 'thumbnails').mkdir()
    (tmp_path / 'thumbnails' / 'Blu.png').write_bytes(b'x')
    registry.register('theme_manager', MagicMock(theme_path=tmp_path, global_theme='Rosso'))
    registry.register_function('get_theme_names', lambda: ['Blu', 'Rosso'])
    response = flask_client.get('/api/v2/controller/themes')
    assert response.status_code == 200
    assert response.get_json() == [{'name': 'Blu', 'selected': False, 'thumbnail': 'data:image/png;base64,eA=='},
                                   {'name': 'Rosso', 'selected': True, 'thumbnail': ''}]
