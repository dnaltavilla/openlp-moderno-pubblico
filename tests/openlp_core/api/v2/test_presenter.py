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
Test the presentations from a tablet, with real files
"""
import io
import os
import time
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from flask.testing import FlaskClient
from PySide6 import QtCore, QtGui

from openlp.core.api import pairing
from openlp.core.common.registry import Registry
from openlp.core.common.settings import Settings
from openlp.core.lib import presenter
from openlp.core.ui import HideMode

URL = '/api/v2/presenter/'
AUTH = {'Authorization': 'secret-token'}


@pytest.fixture()
def live(registry: Registry, settings: Settings, tmp_path: Path):
    """The live controller, with nothing on the screen"""
    settings.setValue('api/password', 'not the default')
    registry.register('authentication_token', 'secret-token')
    controller = MagicMock(service_item=None, selected_row=0, is_frozen=False)
    controller.get_hide_mode.return_value = None
    controller.media_status = controller.step_status = None
    controller.is_interrupted = False
    controller.loading_title = ''
    controller.get_mute_state.return_value = None
    controller.zoom = MagicMock(area=None, **{'is_possible.return_value': False})
    registry.register('live_controller', controller)
    with patch.object(presenter.AppLocation, 'get_data_path', return_value=tmp_path), \
            patch.object(presenter, 'get_temporary_folder', return_value=tmp_path / 'presenter'), \
            patch.object(presenter, 'get_folder', return_value=tmp_path / 'old'), \
            patch('openlp.core.api.versions.v2.presenter.ScreenList') as mocked_screens:
        mocked_screens.return_value.current.display_geometry = QtCore.QRect(0, 0, 640, 360)
        yield controller


def make_pdf(colors: list, tmp_path: Path) -> bytes:
    """A PDF with a color on every page"""
    path = tmp_path / 'made.pdf'
    writer = QtGui.QPdfWriter(str(path))
    writer.setPageLayout(QtGui.QPageLayout(QtGui.QPageSize(QtCore.QSizeF(160, 90), QtGui.QPageSize.Unit.Millimeter),
                                           QtGui.QPageLayout.Orientation.Portrait, QtCore.QMarginsF()))
    painter = QtGui.QPainter(writer)
    for index, color in enumerate(colors):
        if index:
            writer.newPage()
        if color:
            painter.fillRect(0, 0, writer.width(), writer.height(), QtGui.QColor(color))
    painter.end()
    return path.read_bytes()


def make_picture(width: int, height: int, color: str, kind: str = 'PNG') -> bytes:
    """A picture with one color"""
    image = QtGui.QImage(width, height, QtGui.QImage.Format.Format_RGB32)
    image.fill(QtGui.QColor(color))
    data = QtCore.QBuffer()
    image.save(data, kind)
    return bytes(data.data())


def send(client: FlaskClient, *files, **values):
    """Send files as a browser does it"""
    data = {'files': [(io.BytesIO(content), name) for content, name in files], **values}
    return client.post(URL, headers=AUTH, data=data)


@pytest.mark.parametrize('method, path', [
    ('get', ''), ('post', ''), ('delete', '0' * 16), ('post', '0' * 16 + '/live'), ('post', 'hide'),
    ('get', '0' * 16 + '/slides/1')])
def test_login_is_always_required(method: str, path: str, flask_client: FlaskClient, live: MagicMock,
                                  settings: Settings):
    """Nobody can show or read something without a login, also when the authentication is off"""
    assert settings.value('api/authentication enabled') is False
    assert getattr(flask_client, method)(URL + path).status_code == 401
    settings.setValue('api/password', 'password')
    assert getattr(flask_client, method)(URL + path, headers=AUTH).status_code == 403
    assert live.method_calls == []


def test_pdf(flask_client: FlaskClient, live: MagicMock, tmp_path: Path):
    """The pages of a PDF become pictures, and are shown when the user wants it"""
    response = send(flask_client, (make_pdf(['#ff0000', None, '#0000ff'], tmp_path), '../../La mia  lezione.PDF'))
    assert response.status_code == 201
    data = response.json
    assert (data['title'], data['count']) == ('La mia lezione', 3)
    assert [path.name for path in (tmp_path / 'presenter').iterdir()] == [data['id']]
    live.add_service_item.assert_not_called()
    for number, color in ((1, '#ff0000'), (2, '#ffffff'), (3, '#0000ff')):
        content = flask_client.get(f'{URL}{data["id"]}/slides/{number}', headers=AUTH).data
        image = QtGui.QImage.fromData(content)
        # The size of the paper is not exact
        assert abs(image.width() - 640) <= 1 and abs(image.height() - 360) <= 1
        pixel, wanted = image.pixelColor(320, 180), QtGui.QColor(color)
        assert all(abs(a - b) < 6 for a, b in zip(pixel.getRgb(), wanted.getRgb()))
    small = QtGui.QImage.fromData(flask_client.get(f'{URL}{data["id"]}/slides/1?size=small', headers=AUTH).data)
    assert small.width() == presenter.SMALL_SIZE
    assert flask_client.get(f'{URL}{data["id"]}/slides/4', headers=AUTH).status_code == 404
    # Show it
    live.get_hide_mode.return_value = HideMode.Blank
    assert flask_client.post(f'{URL}{data["id"]}/live', headers=AUTH).status_code == 204
    item = live.add_service_item.call_args.args[0]
    assert item.title == 'La mia lezione' and len(item.slides) == 3 and item.is_valid
    live.set_hide_mode.assert_called_once_with(None)
    live.service_item, live.selected_row = item, 2
    state = flask_client.get(URL, headers=AUTH).json
    assert state['live'] == {'id': data['id'], 'title': 'La mia lezione', 'selected': 2, 'count': 3, 'hidden': True,
                             'interrupted': False, 'has_steps': False, 'is_screen': False, 'is_frozen': False,
                             'muted': None, 'media': None, 'steps': None, 'can_zoom': False, 'is_zoomed': False}
    assert state['has_office'] is False
    assert state['presentations'] == [data]
    # What is on the screen can not be deleted
    assert flask_client.delete(URL + data['id'], headers=AUTH).status_code == 409
    live.service_item = None
    assert flask_client.delete(URL + data['id'], headers=AUTH).status_code == 204
    assert flask_client.delete(URL + data['id'], headers=AUTH).status_code == 404
    assert flask_client.get(URL, headers=AUTH).json['presentations'] == []


def test_pictures(flask_client: FlaskClient, live: MagicMock):
    """Pictures stay in their order, and are not larger than the screen"""
    data = send(flask_client, (make_picture(2000, 1000, '#00ff00'), 'uno.png'),
                (make_picture(100, 50, '#ff0000', 'JPG'), 'due.jpg'), title='Foto').json
    assert (data['title'], data['count']) == ('Foto', 2)
    sizes = [QtGui.QImage.fromData(flask_client.get(f'{URL}{data["id"]}/slides/{number}', headers=AUTH).data).size()
             for number in (1, 2)]
    assert sizes == [QtCore.QSize(640, 320), QtCore.QSize(100, 50)]


@pytest.mark.parametrize('files, error', [
    ([], 'no-files'), ([(b'x', 'virus.exe')], 'wrong-type'), ([(b'x', 'a.pdf'), (b'x', 'b.pdf')], 'wrong-type'),
    ([(b'not a pdf', 'a.pdf')], 'damaged'), ([(b'not a picture', 'a.png')], 'damaged'),
    ([(b'<svg xmlns="http://www.w3.org/2000/svg" width="9" height="9"/>', 'a.png')], 'damaged')])
def test_wrong_files(files: list, error: str, flask_client: FlaskClient, live: MagicMock, tmp_path: Path):
    """What can not be shown is refused, and nothing is left"""
    response = send(flask_client, *files)
    assert (response.status_code, response.json) == (422, {'error': error})
    assert not (tmp_path / 'presenter').exists() or list((tmp_path / 'presenter').iterdir()) == []


@pytest.mark.parametrize('presentation_id', ['..', 'x', '0' * 15, '0' * 16, '%2e%2e%2fsongs', '0' * 16 + '%0a'])
def test_wrong_id(presentation_id: str, flask_client: FlaskClient, live: MagicMock):
    """Nothing outside of the folder can be reached"""
    assert flask_client.post(f'{URL}{presentation_id}/live', headers=AUTH).status_code in (404, 405)
    assert flask_client.delete(f'{URL}{presentation_id}', headers=AUTH).status_code in (404, 405)
    live.add_service_item.assert_not_called()


def test_hide(flask_client: FlaskClient, live: MagicMock):
    """The screen becomes black and comes back"""
    for is_hidden, mode in ((True, HideMode.Blank), (False, None)):
        assert flask_client.post(URL + 'hide', headers=AUTH, json={'hidden': is_hidden}).status_code == 204
        live.set_hide_mode.assert_called_with(mode)
    assert flask_client.post(URL + 'hide', headers=AUTH, json={}).status_code == 400


@pytest.fixture()
def office(registry: Registry, tmp_path: Path):
    """The presentations are switched on, with a program which works in the background"""
    pictures = []
    for number, color in enumerate(['#ff0000', '#00ff00'], 1):
        pictures.append(tmp_path / f'made{number}.png')
        pictures[-1].write_bytes(make_picture(320, 180, color))
    plugin = MagicMock()
    plugin.is_active.return_value = True
    media_item = plugin.media_item
    media_item.find_controller_by_type.return_value = 'Impress'
    media_item.controllers = {'Impress': MagicMock()}
    media_item.controllers['Impress'].load_in_background.return_value = (pictures, ['Perché?', ''])
    registry.register('plugin_manager', MagicMock(get_plugin_by_name=MagicMock(return_value=plugin)))
    return plugin


def test_powerpoint(flask_client: FlaskClient, live: MagicMock, office: MagicMock, tmp_path: Path):
    """The notes are only for the tablet, and the file itself is shown, with its animations"""
    data = send(flask_client, (b'the file', 'La mia: predica.PPTX')).json
    assert (data['title'], data['count'], data['notes']) == ('La mia: predica', 2, ['Perché?', ''])
    path = tmp_path / 'presenter' / data['id'] / data['file']
    assert path.name == 'La mia  predica.pptx' and path.read_bytes() == b'the file'

    def generate(item, file_path, **kwargs):
        """What the plugin does"""
        item.name = 'presentations'
        for number in (1, 2):
            item.add_from_command(str(file_path.parent), file_path.name, file_path.parent / f'slide{number:04d}.jpg')
        return True

    office.media_item.generate_slide_data.side_effect = generate
    office.icon = None
    assert flask_client.post(f'{URL}{data["id"]}/live', headers=AUTH).status_code == 204
    assert office.media_item.generate_slide_data.call_args.kwargs['file_path'] == path
    office.media_item.controllers['Impress'].warm_up.assert_called_once_with()
    live.service_item = live.add_service_item.call_args.args[0]
    state = flask_client.get(URL, headers=AUTH).json
    assert state['live']['id'] == data['id'] and state['live']['has_steps'] is True and state['has_office'] is True
    # An animation, and not the next item when it is over
    moves = []
    Registry().register_function('presentations_next', lambda message: moves.append(('next', message[1])))
    Registry().register_function('presentations_previous', lambda message: moves.append(('previous', message[1])))
    for forward in (True, False):
        assert flask_client.post(URL + 'step', headers=AUTH, json={'forward': forward}).status_code == 204
    assert moves == [('next', True), ('previous', True)]
    live.on_slide_selected_next.assert_not_called()
    assert flask_client.post(URL + 'step', json={'forward': True}).status_code == 401
    assert flask_client.post(URL + 'step', headers=AUTH, json={'forward': 'yes'}).status_code == 400


def test_zoom(flask_client: FlaskClient, live: MagicMock):
    """Only a presentation is made bigger, and only with a login and with values which make sense"""
    live.zoom.set.return_value = True
    values = {'factor': 2.5, 'x': 0.25, 'y': 1}
    assert flask_client.post(URL + 'zoom', json=values).status_code == 401
    assert flask_client.post(URL + 'zoom', headers=AUTH, json=values).status_code == 404
    with patch('openlp.core.api.versions.v2.presenter.presenter.get_presentation_id', return_value='an-id'):
        assert flask_client.post(URL + 'zoom', headers=AUTH, json=values).status_code == 204
        live.zoom.set.assert_called_once_with(2.5, 0.25, 1, is_on_slide=True)
        for wrong in ({'factor': 0.5}, {'factor': 9}, {'x': -0.1}, {'y': 1.1}, {'x': None}, {'x': True}, {'y': '1'}):
            assert flask_client.post(URL + 'zoom', headers=AUTH, json={**values, **wrong}).status_code == 400, wrong
        assert flask_client.post(URL + 'zoom', headers=AUTH, data='{"factor": 2, "x": NaN, "y": 1}',
                                 content_type='application/json').status_code == 400
        assert flask_client.post(URL + 'zoom', headers=AUTH, json=[1, 2]).status_code == 400
    live.zoom.set.assert_called_once()


def test_powerpoint_is_off(flask_client: FlaskClient, live: MagicMock, registry: Registry, tmp_path: Path):
    """Without the plugin the user is told what to do, and nothing is left"""
    registry.register('plugin_manager', MagicMock(get_plugin_by_name=MagicMock(return_value=None)))
    response = send(flask_client, (b'the file', 'a.pptx'))
    assert (response.status_code, response.json) == (422, {'error': 'no-office'})
    assert list((tmp_path / 'presenter').iterdir()) == []

    # A plugin which is only switched off is not a missing program
    plugin = MagicMock(**{'is_active.return_value': False})
    Registry().remove('plugin_manager')
    registry.register('plugin_manager', MagicMock(get_plugin_by_name=MagicMock(return_value=plugin)))
    assert send(flask_client, (b'the file', 'a.pptx')).json == {'error': 'plugin-off'}
    assert flask_client.get(URL, headers=AUTH).json['office_problem'] == 'plugin-off'


def test_step_of_pictures(flask_client: FlaskClient, live: MagicMock, tmp_path: Path):
    """Without animations a step is a page, and it stops at the ends"""
    data = send(flask_client, (make_pdf(['#ff0000', '#00ff00'], tmp_path), 'a.pdf')).json
    flask_client.post(f'{URL}{data["id"]}/live', headers=AUTH)
    live.service_item = live.add_service_item.call_args.args[0]
    for row, forward in ((0, True), (1, True), (0, False)):
        live.selected_row = row
        assert flask_client.post(URL + 'step', headers=AUTH, json={'forward': forward}).status_code == 204
    live.on_slide_selected_index.assert_called_once_with([1])
    live.service_item = None
    assert flask_client.post(URL + 'step', headers=AUTH, json={'forward': True}).status_code == 404


def test_share(flask_client: FlaskClient, live: MagicMock):
    """Only who has logged in gets a ticket to send the screen"""
    form = MagicMock()
    form.create_ticket.side_effect = [{'ticket': 'abc', 'port': 4318, 'fingerprint': 'ff'}, None]
    form.get_other_sharer.return_value = ''
    with patch('openlp.core.ui.screenshareform.get_screen_share_form', return_value=form):
        assert flask_client.post(URL + 'share').status_code == 401
        form.create_ticket.assert_not_called()
        assert flask_client.post(URL + 'share', headers=AUTH).json['ticket'] == 'abc'
        assert flask_client.post(URL + 'share', headers=AUTH).status_code == 503


def test_share_while_another_one_does(flask_client: FlaskClient, live: MagicMock):
    """What another device shares only ends when the user confirms it, and never because a device comes back"""
    form = MagicMock()
    form.create_ticket.return_value = {'ticket': 'abc', 'port': 4318, 'fingerprint': 'ff'}
    form.get_other_sharer.return_value = 'Tablet'
    with patch('openlp.core.ui.screenshareform.get_screen_share_form', return_value=form), \
            patch('openlp.core.api.versions.v2.presenter.resume_keys') as keys:
        keys.is_known.return_value = True
        answer = flask_client.post(URL + 'share', headers=AUTH)
        assert (answer.status_code, answer.json['error'], answer.json['name']) == (409, 'already-sharing', 'Tablet')
        answer = flask_client.post(URL + 'share/resume', json={'resume': 'key'})
        assert (answer.status_code, answer.json['by']) == (404, 'Tablet')
        form.create_ticket.assert_not_called()
        assert flask_client.post(URL + 'share', headers=AUTH, json={'replace': True}).json['ticket'] == 'abc'


def test_pair(flask_client: FlaskClient, live: MagicMock, settings: Settings):
    """A device with a code from the screen of the operator gets in, also with the default password"""
    # GIVEN: The default password, which everybody knows, and a code
    settings.setValue('api/password', settings.get_default_value('api/password'))
    settings.setValue('api/trusted devices', '')
    code = pairing.create_code(is_short=True)

    # WHEN: It is used twice
    with patch('openlp.core.api.versions.v2.core.is_login_blocked', return_value=False), \
            patch('openlp.core.api.versions.v2.core.login_failed') as mocked_failed:
        first = flask_client.post('/api/v2/core/pair', json={'code': f'{code[:3]} {code[3:]}'})
        second = flask_client.post('/api/v2/core/pair', json={'code': code})
        password = flask_client.post('/api/v2/core/login', json={
            'username': settings.value('api/user id'), 'password': settings.value('api/password'), 'remember': True})

    # THEN: Only the first one is let in, and nobody with the password
    assert first.status_code == 200 and second.status_code == 401
    mocked_failed.assert_called_once()
    assert flask_client.get(URL, headers={'Authorization': first.json['token']}).status_code == 200
    assert flask_client.get(URL, headers={'Authorization': password.json['token']}).json['error'] == 'default-password'


@pytest.mark.parametrize('body', [[], 'x', {'code': None}, {'code': 5}, {'code': ''}, {'code': 'è'},
                                  {'code': '\ud800'}, {}])
def test_pair_with_nonsense(flask_client: FlaskClient, live: MagicMock, body):
    """Nobody gets in without a code"""
    with patch('openlp.core.api.versions.v2.core.login_failed'), \
            patch('openlp.core.api.versions.v2.core.is_login_blocked', return_value=False):
        assert flask_client.post('/api/v2/core/pair', json=body).status_code in (400, 401)


def test_old_code():
    """A code does not work for ever"""
    code = pairing.create_code()
    with patch.object(pairing.time, 'monotonic', return_value=pairing.time.monotonic() + pairing.CODE_TIME + 1):
        assert not pairing.is_code_open(code) and not pairing.use_code(code)


def test_media(flask_client: FlaskClient, live: MagicMock):
    """Test the controls for the video of a slide"""
    live.media_status = {'is_playing': False, 'is_sound': False, 'position': 0, 'length': 9}
    assert flask_client.post(URL + 'media', json={'action': 'play'}).status_code == 401
    assert flask_client.post(URL + 'media', json={'action': 'play'}, headers=AUTH).json['media']['length'] == 9
    live.control_media.assert_called_once_with('play')
    assert flask_client.post(URL + 'media', json={'action': 'quit'}, headers=AUTH).status_code == 400


@pytest.mark.parametrize('body, status', [
    ({'interrupted': True}, 204), ({'interrupted': False}, 204), ({'interrupted': 'yes'}, 400), ({}, 400), ([], 400)])
def test_interrupt(flask_client: FlaskClient, live: MagicMock, body: dict, status: int):
    """What is live can be ended from the phone, also when somebody else has started it"""
    assert flask_client.post(f'{URL}interrupt', headers=AUTH, json=body).status_code == status
    assert live.set_interrupted.call_count == (status == 204)
    if status == 204:
        live.set_interrupted.assert_called_once_with(body['interrupted'])


def test_interrupt_nothing(flask_client: FlaskClient, live: MagicMock):
    """Without a password it is not possible, and without anything live there is nothing to end"""
    assert flask_client.post(f'{URL}interrupt', json={'interrupted': True}).status_code == 401
    live.set_interrupted.return_value = False
    assert flask_client.post(f'{URL}interrupt', headers=AUTH, json={'interrupted': True}).status_code == 404


def make_older(path: Path, seconds: int):
    """Change when something happened"""
    os.utime(path, (time.time() - seconds, time.time() - seconds))


def test_deleted_after_use(flask_client: FlaskClient, live: MagicMock, tmp_path: Path):
    """What was shown is deleted when nobody needs it any more, and what nobody has shown yet stays for some days"""
    shown, waiting = (send(flask_client, (make_picture(64, 36, 'red'), 'a.png')).json['id'] for _ in range(2))
    folder = tmp_path / 'presenter'
    assert flask_client.post(f'{URL}{shown}/live', headers=AUTH).status_code == 204
    make_older(folder / shown / 'used', 3600)

    # It is on the screen: this is its use
    presenter.clean_up({shown})
    assert time.time() - (folder / shown / 'used').stat().st_mtime < 60
    # Somebody may want to go back to it at once
    presenter.clean_up(set())
    assert (folder / shown).exists()
    make_older(folder / shown / 'used', 3600)
    presenter.clean_up(set())
    assert not (folder / shown).exists() and (folder / waiting).exists()
    presenter.clean_up(set(), True)
    assert (folder / waiting).exists()
    make_older(folder / waiting, 8 * 24 * 3600)
    presenter.clean_up(set())
    assert not (folder / waiting).exists()


def test_deleted_when_closed(flask_client: FlaskClient, live: MagicMock, tmp_path: Path):
    """Everything which was shown is deleted at the end, but never the files of the earlier versions"""
    shown = send(flask_client, (make_picture(64, 36, 'red'), 'a.png')).json['id']
    old = send(flask_client, (make_picture(64, 36, 'blue'), 'b.png')).json['id']
    (tmp_path / 'old').mkdir()
    (tmp_path / 'presenter' / old).rename(tmp_path / 'old' / old)
    for presentation_id in (shown, old):
        assert flask_client.post(f'{URL}{presentation_id}/live', headers=AUTH).status_code == 204
    states = {item['id']: item['is_temporary'] for item in flask_client.get(URL, headers=AUTH).json['presentations']}
    assert states == {shown: True, old: False}
    presenter.clean_up({shown}, True)
    assert [item['id'] for item in presenter.get_presentations()] == [old]


def test_library(flask_client: FlaskClient, live: MagicMock, office: MagicMock, tmp_path: Path):
    """A copy goes to the library, and it stays there"""
    office.name = 'presentations'
    first, second = (send(flask_client, (b'the file', 'Predica.pptx')).json['id'] for _ in range(2))
    assert flask_client.post(f'{URL}{first}/library').status_code == 401
    assert flask_client.post(f'{URL}{"0" * 16}/library', headers=AUTH).status_code == 404
    for presentation_id in (first, first, second):
        answer = flask_client.post(f'{URL}{presentation_id}/library', headers=AUTH)
        assert (answer.status_code, answer.json) == (200, {'plugin': 'presentations'})
    copies = [tmp_path / 'received' / name for name in ('Predica.pptx', 'Predica (2).pptx')]
    assert [call.args for call in office.media_item.add_received_files.call_args_list] == \
        [([copies[0]], None), ([copies[1]], None)]
    presenter.set_used(first)
    presenter.clean_up(set(), True)
    assert all(path.read_bytes() == b'the file' and presenter.is_received(path) for path in copies)
    assert presenter.get_presentation(first) is None and presenter.get_presentation(second)['saved'] == 'presentations'


def test_library_of_pictures(flask_client: FlaskClient, live: MagicMock, registry: Registry, tmp_path: Path):
    """Pictures go to the library of the images, in a folder of their own"""
    images = MagicMock()
    images.name = 'images'
    images.is_active.return_value = False
    registry.register('plugin_manager', MagicMock(get_plugin_by_name=lambda name: images if name == 'images' else None))
    data = send(flask_client, *[(make_picture(64, 36, 'red'), f'{n}.png') for n in range(2)], title='Foto: 1').json
    answer = flask_client.post(f'{URL}{data["id"]}/library', headers=AUTH)
    assert (answer.status_code, answer.json) == (422, {'error': 'images-off'})
    images.is_active.return_value = True
    assert flask_client.post(f'{URL}{data["id"]}/library', headers=AUTH).status_code == 200
    paths, name = images.media_item.add_received_files.call_args.args
    assert name == 'Foto  1' and [path.name for path in paths] == ['slide0001.jpg', 'slide0002.jpg']
    assert all(path.is_file() and path.parent == tmp_path / 'received' / name for path in paths)


def test_temporary_folder(settings: Settings, tmp_path: Path):
    """It is not with the data, and it is another one for every folder of data"""
    with patch.object(presenter.AppLocation, 'get_data_path') as mocked_data, \
            patch.object(presenter.AppLocation, 'get_directory', return_value=tmp_path / 'cache'):
        mocked_data.return_value = tmp_path / 'one'
        first = presenter.get_temporary_folder()
        mocked_data.return_value = tmp_path / 'two'
        assert first != presenter.get_temporary_folder()
        assert first.is_relative_to(tmp_path / 'cache')
        settings.setValue('advanced/is portable', True)
        assert presenter.get_temporary_folder().parent == tmp_path / 'two'


def test_another_program_opens_the_file(flask_client: FlaskClient, live: MagicMock, registry: Registry, tmp_path: Path):
    """When PowerPoint does not open the file another program does it, and if there is none the reason is told"""
    picture = tmp_path / 'page.png'
    image = QtGui.QImage(160, 90, QtGui.QImage.Format.Format_RGB32)
    image.fill(0xff0000)
    image.save(str(picture))

    def make(works):
        document = MagicMock(spec=['load_presentation', 'get_slide_count', 'get_titles_and_notes', 'close_presentation',
                                   'get_thumbnail_path', 'problem'], problem='Not allowed (-1743)')
        document.load_presentation.return_value = works
        document.get_slide_count.return_value = 1
        document.get_titles_and_notes.return_value = (['One'], ['A note'])
        document.get_thumbnail_path.return_value = picture
        controller = MagicMock(spec=['add_document', 'enabled', 'supports', 'also_supports'], supports=['pptx'],
                               also_supports=[])
        controller.add_document.return_value = document
        controller.enabled.return_value = True
        return controller
    controllers = {'PowerPointMac': make(False), 'Keynote': make(True)}
    plugin = MagicMock(**{'is_active.return_value': True,
                          'media_item.find_controller_by_type.return_value': 'PowerPointMac'})
    plugin.media_item.controllers = controllers
    registry.register('plugin_manager', MagicMock(get_plugin_by_name=MagicMock(return_value=plugin)))
    response = send(flask_client, (b'the file', 'a.pptx'))
    assert response.status_code == 201 and response.json['count'] == 1
    for controller in controllers.values():
        controller.add_document.return_value.close_presentation.assert_called_once_with()

    del controllers['Keynote']
    with patch('openlp.core.api.versions.v2.presenter.tell') as mocked_tell:
        response = send(flask_client, (b'the file', 'a.pptx'))
    assert (response.status_code, response.json) == (422, {'error': 'office-failed'})
    mocked_tell.assert_called_once_with('office-failed', reason='Not allowed (-1743)')
