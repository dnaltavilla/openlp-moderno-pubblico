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
Test the songs endpoints with a real database
"""
import io
from threading import Thread
from unittest.mock import MagicMock, patch

import pytest
from flask.testing import FlaskClient
from PIL import Image
from PySide6 import QtCore, QtGui

from openlp.core.api import lib
from openlp.core.common.registry import Registry
from openlp.core.common.settings import Settings
from openlp.core.db.manager import DBManager
from openlp.plugins.songs.lib import innari, ocr
from openlp.plugins.songs.lib.db import Author, AuthorType, Song, init_schema
from openlp.plugins.songs.lib.mediaitem import SongMediaItem
from openlp.plugins.songs.lib.songstore import save_song

URL = '/api/v2/songs/'
AUTH = {'Authorization': 'secret-token'}
SONG = {'title': 'Canto', 'authors': ['Anna Rossi'], 'verse_order': 'v1 c1',
        'verses': [{'type': 'v', 'number': '1', 'text': 'Uno'}, {'type': 'c', 'number': '1', 'text': 'Coro'}]}


@pytest.fixture()
def media_item(registry: Registry, settings: Settings, temp_folder: str):
    """The songs plugin, with a password of its own but without the authentication of the remotes"""
    settings.setValue('api/password', 'not the default')
    settings.setValue('api/authentication enabled', False)
    registry.register('authentication_token', 'secret-token')
    registry.register('service_manager', MagicMock(service_items=[]))
    registry.register('live_controller', MagicMock(service_item=None))
    registry.register('preview_controller', MagicMock(service_item=None))
    for name in ('service_list', 'main_window', 'media_controller'):
        registry.register(name, MagicMock())
    manager = DBManager('songs', init_schema, db_file_path=f'{temp_folder}/songs.sqlite')
    plugin = MagicMock(manager=manager)
    plugin.name = 'songs'
    with patch('openlp.core.lib.mediamanageritem.MediaManagerItem._setup'):
        item = SongMediaItem(None, plugin)
    item.edit_song_form = MagicMock(song=None, **{'are_tags_valid.return_value': True, 'isVisible.return_value': False})
    item.on_search_text_button_clicked = MagicMock()
    item.build_service_item = MagicMock()
    plugin.media_item = item
    registry.register('songs_plugin', plugin)
    lib._failed_logins.clear()
    yield item
    lib._failed_logins.clear()
    manager.session.close()
    manager.session.get_bind().dispose()


@pytest.mark.parametrize('method, path', [('get', ''), ('get', '1'), ('post', ''), ('put', '1'), ('post', 'parse'),
                                          ('post', 'photo'), ('get', 'live')])
@pytest.mark.parametrize('headers', [{}, {'Authorization': 'wrong'}, {'Authorization': 'sbagliàto'}])
def test_login_is_always_required(method: str, path: str, headers: dict, flask_client: FlaskClient,
                                  media_item: SongMediaItem):
    """Test that nothing can be read or changed without a login, although the authentication is disabled"""
    response = getattr(flask_client, method)(URL + path, headers=headers, json=None if method == 'get' else SONG)
    assert response.status_code == 401
    assert media_item.plugin.manager.get_all_objects(Song) == []


def test_default_password(flask_client: FlaskClient, media_item: SongMediaItem, settings: Settings):
    """Test that the default password is refused"""
    settings.setValue('api/password', 'password')
    response = flask_client.post(URL, headers=AUTH, json=SONG)
    assert (response.status_code, response.json) == (403, {'error': 'default-password'})


def test_plugin_disabled(flask_client: FlaskClient, media_item: SongMediaItem):
    """Test that nothing is done when the plugin is not active"""
    media_item.plugin.is_active.return_value = False
    assert flask_client.get(URL, headers=AUTH).status_code == 503


def test_create_find_and_change(flask_client: FlaskClient, media_item: SongMediaItem):
    """Test the whole life of a song"""
    # GIVEN: A listener for changed songs
    song_changed = MagicMock()
    Registry().register_function('song_changed', song_changed)

    # WHEN: A song is created
    response = flask_client.post(URL, headers=AUTH, json=SONG)

    # THEN: It is there, with everything the search and the list need
    assert response.status_code == 201
    created = response.json
    song = media_item.plugin.manager.get_object(Song, created['id'])
    assert (song.title, song.search_lyrics, song.verse_order) == ('Canto', 'uno coro', 'v1 c1')
    assert song.sort_key is not None
    assert [entry['id'] for entry in flask_client.get(f'{URL}?text=uno', headers=AUTH).json] == [song.id]
    assert flask_client.get(f'{URL}?text=niente', headers=AUTH).json == []

    # WHEN: It is changed starting from what was read
    data = flask_client.get(f'{URL}{song.id}', headers=AUTH).json
    data['verses'][0]['text'] = 'Uno nuovo'
    data['authors'] = ['Anna Rossi', 'Bruno Verdi']
    response = flask_client.put(f'{URL}{song.id}', headers=AUTH, json=data)

    # THEN: The song has changed and everybody knows
    assert response.status_code == 200
    assert response.json['revision'] != data['revision']
    media_item.plugin.manager.session.expire_all()
    assert 'Uno nuovo' in media_item.plugin.manager.get_object(Song, song.id).lyrics
    assert response.json['authors'] == ['Anna Rossi', 'Bruno Verdi']
    assert song_changed.call_count == 2

    # WHEN: Somebody saves again starting from the old song
    data['title'] = 'Vecchio'
    response = flask_client.put(f'{URL}{song.id}', headers=AUTH, json=data)

    # THEN: The newer changes are kept
    assert (response.status_code, response.json['error']) == (409, 'changed')
    assert media_item.plugin.manager.get_object(Song, song.id).title == 'Canto'


def test_author_types_and_other_fields_are_kept(flask_client: FlaskClient, media_item: SongMediaItem):
    """Test that a change does not lose what the remote does not show"""
    song_id = flask_client.post(URL, headers=AUTH, json=SONG).json['id']
    manager = media_item.plugin.manager
    song = manager.get_object(Song, song_id)
    song.theme_name = 'Blu'
    song.add_author(Author(display_name='Carlo', first_name='', last_name=''), AuthorType.Music)
    manager.save_object(song)
    data = flask_client.get(f'{URL}{song_id}', headers=AUTH).json
    data['title'] = 'Nuovo titolo'
    assert flask_client.put(f'{URL}{song_id}', headers=AUTH, json=data).status_code == 200
    manager.session.expire_all()
    song = manager.get_object(Song, song_id)
    assert (song.title, song.theme_name) == ('Nuovo titolo', 'Blu')
    assert ('Carlo', AuthorType.Music) in [(entry.author.display_name, entry.author_type)
                                           for entry in song.authors_songs]


def test_duplicate_title(flask_client: FlaskClient, media_item: SongMediaItem):
    """Test that a second song with the same title has to be confirmed"""
    song_id = flask_client.post(URL, headers=AUTH, json=SONG).json['id']
    response = flask_client.post(URL, headers=AUTH, json=SONG)
    assert (response.status_code, response.json) == (409, {'error': 'duplicate', 'id': song_id})
    assert flask_client.post(URL, headers=AUTH, json={**SONG, 'allow_duplicate': True}).status_code == 201


@pytest.mark.parametrize('change, field, code', [
    ({'title': ' '}, 'title', 'required'), ({'title': 'x' * 256}, 'title', 'too-long'),
    ({'title': 3}, 'title', 'invalid'),
    ({'verses': []}, 'verses', 'required'), ({'verses': 'v1'}, 'verses', 'required'),
    ({'verses': [{'type': 'x', 'number': 1, 'text': 'a'}]}, 'verses', 'invalid'),
    ({'verses': [{'type': 'v', 'number': 1, 'text': ' \n'}]}, 'verses', 'empty-verse'),
    ({'verses': [{'type': 'v', 'number': 1, 'text': 'a\x00'}]}, 'verses', 'invalid-characters'),
    ({'verses': [{'type': 'v', 'number': 1, 'text': 'a'}] * 2}, 'verses', 'duplicate-verse'),
    ({'verse_order': 'v1 b1'}, 'verse_order', 'unknown-verse'), ({'authors': 'Anna'}, 'authors', 'invalid')])
def test_validation(change: dict, field: str, code: str, flask_client: FlaskClient, media_item: SongMediaItem):
    """Test that a song which is not valid is refused with the reason"""
    response = flask_client.post(URL, headers=AUTH, json={**SONG, **change})
    assert (response.status_code, response.json) == (422, {'error': 'invalid', 'fields': {field: code}})
    assert media_item.plugin.manager.get_all_objects(Song) == []


def test_misplaced_tags(flask_client: FlaskClient, media_item: SongMediaItem):
    """Test that the formatting tags are checked"""
    media_item.edit_song_form.are_tags_valid.return_value = False
    assert flask_client.post(URL, headers=AUTH, json=SONG).json['fields'] == {'verses': 'misplaced-tags'}


@pytest.mark.parametrize('body', ['', '[]', '{'])
def test_not_json(body: str, flask_client: FlaskClient, media_item: SongMediaItem):
    """Test that anything which is not a song is refused"""
    assert flask_client.post(URL, headers=AUTH, data=body).status_code == 422


def test_missing_song(flask_client: FlaskClient, media_item: SongMediaItem):
    """Test the answers for a song which does not exist"""
    assert flask_client.get(f'{URL}99', headers=AUTH).status_code == 404
    assert flask_client.put(f'{URL}99', headers=AUTH, json=SONG).status_code == 404


def test_song_open_on_the_computer(flask_client: FlaskClient, media_item: SongMediaItem):
    """Test that a song which is open in the editor is not changed, because the editor would overwrite it"""
    data = flask_client.post(URL, headers=AUTH, json=SONG).json
    media_item.edit_song_form.isVisible.return_value = True
    media_item.edit_song_form.song = MagicMock(id=data['id'])
    assert flask_client.put(f'{URL}{data["id"]}', headers=AUTH, json=data).status_code == 423


def test_song_in_the_service(flask_client: FlaskClient, media_item: SongMediaItem):
    """Test that a song which is in use is updated where it is used"""
    data = flask_client.post(URL, headers=AUTH, json=SONG).json
    media_item.build_service_item.assert_not_called()
    live_controller = Registry().get('live_controller')
    live_controller.service_item = MagicMock(edit_id=data['id'])
    live_controller.service_item.name = 'songs'
    assert flask_client.get(f'{URL}{data["id"]}', headers=AUTH).json['is_live'] is True
    assert flask_client.put(f'{URL}{data["id"]}', headers=AUTH, json=data).status_code == 200
    live_controller.replace_edited_item.assert_called_once_with(media_item.build_service_item.return_value, True, True)


def test_live_song(flask_client: FlaskClient, media_item: SongMediaItem):
    """Test getting the song which is live, but nothing else which is live"""
    data = flask_client.post(URL, headers=AUTH, json=SONG).json
    assert flask_client.get(f'{URL}live', headers=AUTH).json == {'error': 'no-live-song'}
    item = Registry().get('live_controller').service_item = MagicMock(edit_id=data['id'])
    item.name = 'bibles'
    assert flask_client.get(f'{URL}live', headers=AUTH).status_code == 404
    item.name = 'songs'
    assert flask_client.get(f'{URL}live', headers=AUTH).json == {**data, 'is_live': True}


def test_parse(flask_client: FlaskClient, media_item: SongMediaItem):
    """Test that the verses of a text are recognised"""
    response = flask_client.post(f'{URL}parse', headers=AUTH, json={'text': 'Titolo\n\n1) Uno\n\nCoro:\nDue\n\nCoro'})
    assert response.json == {
        'title': 'Titolo', 'authors': [], 'verse_order': 'v1 c1 c1', 'warnings': [],
        'verses': [{'type': 'v', 'number': '1', 'text': 'Uno'}, {'type': 'c', 'number': '1', 'text': 'Due'}]}


def test_login_is_blocked(flask_client: FlaskClient, media_item: SongMediaItem):
    """Test that the password cannot be guessed by trying"""
    wrong = {'username': 'openlp', 'password': 'wrong'}
    for _ in range(lib.MAX_FAILED_LOGINS):
        assert flask_client.post('/api/v2/core/login', json=wrong).status_code == 401
    right = {'username': 'openlp', 'password': 'not the default'}
    assert flask_client.post('/api/v2/core/login', json=right).status_code == 429


def test_song_editor_page(flask_client: FlaskClient):
    """Test that the page is served"""
    response = flask_client.get('/song-editor')
    assert response.status_code == 200
    assert b'id="editor"' in response.data


def test_run_in_gui_thread(qapp):
    """Test that a function called from another thread runs in the main one, and that it gives its result or error"""
    from threading import current_thread
    results = []

    def request():
        results.append(lib.run_in_gui_thread(lambda: current_thread().name))
        try:
            lib.run_in_gui_thread(lambda: 1 / 0)
        except ZeroDivisionError:
            results.append('error')

    thread = Thread(target=request)
    thread.start()
    while thread.is_alive():
        QtCore.QCoreApplication.processEvents()
        thread.join(0.01)
    assert results == ['MainThread', 'error']


def test_run_in_gui_thread_timeout(qapp):
    """Test that a function which could not start in time does not run later"""
    function = MagicMock()
    errors = []

    def request():
        try:
            lib.run_in_gui_thread(function, timeout=0.05)
        except lib.GuiThreadTimeout as error:
            errors.append(error)

    thread = Thread(target=request)
    thread.start()
    thread.join()
    QtCore.QCoreApplication.processEvents()
    assert len(errors) == 1
    function.assert_not_called()


def test_translators_and_songbook(media_item: SongMediaItem):
    """A song of another source brings its translators and its place in a song book, which are not made twice"""
    data = {'verses': [{'type': 'v', 'number': '1', 'text': 'Prima'}], 'authors': ['Anna Prova'],
            'translators': ['Anna Prova', 'Ivo Prova'], 'songbook': {'name': 'Raccolta', 'number': '7'}}
    songs = [save_song(media_item.plugin.manager, {**data, 'title': title}) for title in ('Uno', 'Due')]
    for song in songs:
        assert sorted((link.author.display_name, link.author_type or '') for link in song.authors_songs) == \
            [('Anna Prova', ''), ('Anna Prova', 'translation'), ('Ivo Prova', 'translation')]
        assert [(entry.songbook.name, entry.entry) for entry in song.songbook_entries] == [('Raccolta', '7')]
    assert songs[0].songbook_entries[0].songbook_id == songs[1].songbook_entries[0].songbook_id


def test_innari(flask_client: FlaskClient, media_item: SongMediaItem):
    """The site is only read for who uses OpenLP in Italian and has logged in, and only with its own addresses"""
    with patch.object(innari, 'is_offered', return_value=True), \
            patch.object(innari, 'search', return_value=[{'id': 7, 'title': 'Canto'}]), \
            patch.object(innari, 'get_song', return_value={'title': 'Canto'}) as mocked_get:
        assert flask_client.get(f'{URL}innari?text=canto').status_code == 401
        assert flask_client.get(f'{URL}innari?text=canto', headers=AUTH).json['songs'][0]['id'] == 7
        for address, status in (('https://innari.it/innari/?iddoc=7', 200), ('https://example.com/?iddoc=7', 422),
                                (7, 422)):
            assert flask_client.post(f'{URL}innari', json={'address': address}, headers=AUTH).status_code == status
        assert mocked_get.call_count == 1
        mocked_get.side_effect = innari.InnariError('network')
        answer = flask_client.post(f'{URL}innari', json={'address': 'https://innari.it/?7'}, headers=AUTH)
        assert (answer.status_code, answer.json['error']) == (502, 'innari-network')
    with patch.object(innari, 'is_offered', return_value=False), patch.object(innari, 'search') as mocked_search:
        assert flask_client.get(f'{URL}innari?text=canto', headers=AUTH).json['is_offered'] is False
        mocked_search.assert_not_called()


def test_search_number(flask_client: FlaskClient, media_item: SongMediaItem):
    """A number finds the song which has it, and not the ones with its digits in another number or in the address"""
    for title, number, address in (('Giusto', '443', 1), ('Indirizzo', '195', 4431), ('Lungo', '1443', 2)):
        save_song(media_item.plugin.manager, {
            'title': title, 'authors': ['Anna'], 'verses': SONG['verses'],
            'songbook': {'name': 'Innario', 'number': number},
            'comments': f'https://innari.it/innari/?iddoc={address}'})
    for text in ('443', '443 innario', 'innario 443'):
        assert [song['title'] for song in flask_client.get(f'{URL}?text={text}', headers=AUTH).json] == ['Giusto']


def test_read_photo(flask_client: FlaskClient, media_item: SongMediaItem):
    """The text of a photo is read on this computer, and only for who has logged in"""
    data = QtCore.QByteArray()
    buffer = QtCore.QBuffer(data)
    buffer.open(QtCore.QIODevice.OpenModeFlag.WriteOnly)
    image = QtGui.QImage(40, 20, QtGui.QImage.Format.Format_RGB32)
    image.fill(QtCore.Qt.GlobalColor.white)
    image.save(buffer, 'JPG')
    headers = {**AUTH, 'Content-Type': 'image/jpeg'}
    with patch.object(ocr, 'is_available', return_value=True), \
            patch.object(ocr, 'read_image', return_value=('Uno\nDue', ['Due'])) as mocked_read:
        assert flask_client.post(f'{URL}photo', data=data.data()).status_code == 401
        assert flask_client.post(f'{URL}photo', data=b'no image', headers=headers).status_code == 422
        # The reason is told
        heic = b'\0\0\0\x18ftypheic' + bytes(99)
        for content, error in ((b'', 'photo-empty'), (heic, 'photo-heic'), (b'x', 'photo')):
            assert flask_client.post(f'{URL}photo', data=content, headers=headers).json == {'error': error}
        mocked_read.assert_not_called()
        # Pillow knows formats which Qt does not
        avif = io.BytesIO()
        Image.new('RGB', (60, 30)).save(avif, 'AVIF')
        assert flask_client.post(f'{URL}photo', data=avif.getvalue(), headers=headers).status_code == 200
        assert mocked_read.call_args.args[0].width() == 60
        answer = flask_client.post(f'{URL}photo', data=data.data(), headers=headers)
        assert answer.json == {'text': 'Uno\nDue', 'doubtful': ['Due']}
        assert mocked_read.call_args.args[0].width() == 40
        mocked_read.side_effect = ocr.OcrError('x')
        assert flask_client.post(f'{URL}photo', data=data.data(), headers=headers).status_code == 500
    with patch.object(ocr, 'is_available', return_value=False):
        answer = flask_client.post(f'{URL}photo', data=data.data(), headers=headers)
        assert (answer.status_code, answer.json) == (503, {'error': 'photo-not-available'})
