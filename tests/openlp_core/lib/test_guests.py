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
Test the page of the guests
"""
import json
import socket
import threading
import urllib.error
import urllib.request
from collections import Counter
from http import HTTPStatus
from unittest.mock import MagicMock, patch

import pytest
from PySide6 import QtCore

from openlp.core.common.registry import Registry
from openlp.core.common.settings import Settings
from openlp.core.lib import translation
from openlp.core.lib.guests import GuestWorker, get_row_words, make_message
from openlp.core.ui import HideMode
from openlp.core.ui.guestform import GuestForm, make_qr_code
from openlp.core.ui.guestmanager import GuestManager


def _get_item(slides, counts, pages):
    """A service item"""
    item = MagicMock(slides=slides, page_counts=counts, display_slides=[{'text': page} for page in pages], title='T')
    item.name = 'songs'
    item.is_text.return_value = True
    return item


@pytest.fixture()
def song(settings: Settings):
    slides = [{'text': 'Titolo', 'metadata': {'songs_first_slide_type': 1}}, {'text': '{y}Uno{/y}\n3\ndue\ntre'},
              {'text': 'Coro'}]
    return _get_item(slides, [1, 2, 1], ['Titolo', 'Uno\n3', 'due\ntre', 'Coro'])


def test_row_words(song: MagicMock):
    """A slide which only shows a part of the verse knows which one"""
    verse = ['Uno', 'due', 'tre']
    assert get_row_words(song) == [(['Titolo'], [], 0), (['Uno'], verse, 0), (['due', 'tre'], verse, 1),
                                   (['Coro'], ['Coro'], 0)]


def test_row_words_unknown(settings: Settings):
    """If the words are not the ones of the verse, there is no translation rather than a wrong one"""
    item = _get_item([{'text': 'Uno due'}], [2], ['Uno', 'due'])
    assert get_row_words(item) == [(['Uno'], [], 0), (['due'], [], 1)]


# The server

@pytest.fixture()
def server():
    with socket.socket() as free:
        free.bind(('127.0.0.1', 0))
        port = free.getsockname()[1]
    worker = GuestWorker(port, make_message('Titolo', [['en', 'English']], ['Uno']), '127.0.0.1')
    is_started = threading.Event()
    worker.started.connect(is_started.set, QtCore.Qt.ConnectionType.DirectConnection)
    thread = threading.Thread(target=worker.start)
    thread.start()
    assert is_started.wait(10)
    yield worker
    worker.stop()
    thread.join(10)
    assert not thread.is_alive()


def _get(server, path, headers=None):
    """Get something from the server"""
    try:
        with urllib.request.urlopen(urllib.request.Request(f'http://127.0.0.1:{server.port}{path}',
                                                           headers=headers or {}), timeout=10) as answer:
            return answer.status, answer.headers, answer.read()
    except urllib.error.HTTPError as error:
        return error.code, error.headers, b''


def test_page(server: GuestWorker):
    """There is only the page, and it can not load anything from elsewhere"""
    status, _, content = _get(server, '/?x')
    assert status == 200
    assert b'id="language"' in content
    # Some programs on this computer can change what arrives, so this is checked before it leaves
    assert "default-src 'none'" in server._answer(HTTPStatus.OK).headers['Content-Security-Policy']
    assert b'http://' not in content and b'https://' not in content
    for path in ('/api/v2/core/system', '/song-editor', '/index.html', '/..%2f..%2fopenlp.sqlite', '//etc/passwd'):
        assert _get(server, path)[0] == 404


def test_messages(server: GuestWorker):
    """A guest gets the slide at once, and then every new one"""
    from websockets.sync.client import connect
    with connect(f'ws://127.0.0.1:{server.port}/live', proxy=None) as guest:
        assert json.loads(guest.recv(5)) == {'title': 'Titolo', 'languages': [['en', 'English']], 'lines': ['Uno'],
                                             'source': '', 'translations': {}, 'notes': {}}
        guest.send('en')
        guest.send('something much longer than a language')
        server.publish('new')
        assert guest.recv(5) == 'new'
        assert list(server.guests.values()) == ['en']
    assert server.message == 'new'


@pytest.mark.parametrize('origin, is_allowed', [('http://127.0.0.1:{port}', True), ('https://example.com', False)])
def test_origin(origin: str, is_allowed: bool, server: GuestWorker):
    """Other web sites can not read it through the browser of a guest"""
    from websockets.exceptions import InvalidStatus
    from websockets.sync.client import connect
    address = f'ws://127.0.0.1:{server.port}/live'
    if is_allowed:
        with connect(address, origin=origin.format(port=server.port), proxy=None) as guest:
            assert guest.recv(5)
    else:
        with pytest.raises(InvalidStatus):
            connect(address, origin=origin, proxy=None)


def test_limits(server: GuestWorker):
    """Only the local network, and not more guests than it can handle"""
    with patch('openlp.core.lib.guests.is_local_address', return_value=False):
        assert _get(server, '/')[0] == 403
    with patch('openlp.core.lib.guests.MAX_GUESTS', 0):
        assert _get(server, '/live')[0] == 503


def test_port_in_use(server: GuestWorker):
    """The user is told that the port can not be used"""
    worker = GuestWorker(server.port, '', '127.0.0.1')
    failed, finished = MagicMock(), MagicMock()
    worker.failed.connect(failed)
    worker.quit.connect(finished)
    worker.start()
    failed.assert_called_once()
    finished.assert_called_once()


def test_stop_early():
    """It can be stopped before it has started, and after it has stopped"""
    worker = GuestWorker(0, '')
    worker.stop()
    worker.start()
    worker.publish('x')
    assert worker.message == 'x'


# The manager and the window

@pytest.fixture()
def manager(registry: Registry, settings: Settings, song: MagicMock):
    translations = MagicMock()
    translations.get_source_language.return_value = 'it'
    translations.get_installed_languages.return_value = ['en', 'es']
    translations.get_languages.return_value = ['de', 'en', 'es']
    translations.get_translations.side_effect = lambda slides, code: \
        {translation.get_key(lines): [f'{code} {line}' for line in lines] for lines in slides} if code == 'en' else {}
    registry.register('translation_manager', translations)
    live = MagicMock(service_item=song, selected_row=2)
    live.get_hide_mode.return_value = None
    registry.register('live_controller', live)
    registry.register('service_manager', MagicMock(service_items=[{'service_item': song}]))
    registry.register('main_window', MagicMock())
    settings.setValue('translation/languages', ['de', 'en', 'es'])
    guest_manager = GuestManager()
    guest_manager.languages = guest_manager.get_languages()
    yield guest_manager
    for timer in (guest_manager.publish_timer, guest_manager.prepare_timer, guest_manager.start_timer):
        timer.stop()


def test_languages(manager: GuestManager, settings: Settings):
    """Without a connection only the languages with a package can be chosen"""
    assert manager.get_languages() == ['en', 'es']
    settings.setValue('translation/service', 'mymemory')
    assert manager.get_languages() == ['de', 'en', 'es']


def test_message(manager: GuestManager):
    """The guests get the lines of the slide, and the translations which are ready"""
    message = json.loads(manager.get_message())
    assert message['lines'] == ['due', 'tre']
    assert message['translations'] == {'en': ['en due', 'en tre']}
    assert message['source'] == 'it'
    assert [code for code, _ in message['languages']] == ['en', 'es']


@pytest.mark.parametrize('change', ['hidden', 'picture', 'nothing', 'row'])
def test_message_without_words(change: str, manager: GuestManager):
    """What is not on the screen is not sent"""
    live = manager.live_controller
    if change == 'hidden':
        live.get_hide_mode.return_value = HideMode.Blank
    elif change == 'picture':
        live.service_item.is_text.return_value = False
    elif change == 'nothing':
        live.service_item = None
    else:
        live.selected_row = 9
    assert json.loads(manager.get_message())['lines'] == []


def test_prepare(manager: GuestManager, settings: Settings):
    """On this computer everything is prepared, on the internet only what somebody reads"""
    prepare = Registry().get('translation_manager').prepare
    manager.prepare()
    prepare.assert_not_called()
    manager.worker = MagicMock()
    manager.prepare()
    assert all(call.args[1] == ['en', 'es'] for call in prepare.call_args_list)
    settings.setValue('translation/service', 'mymemory')
    manager.prepare()
    assert prepare.call_args.args[1] == []
    manager.on_guests_changed(Counter({'es': 2, '': 1}))
    assert prepare.call_args.args[1] == ['es']


def test_publish(manager: GuestManager):
    """The same slide is not sent twice"""
    manager.worker = MagicMock(message='')
    manager.publish()
    manager.worker.publish.assert_called_once()
    manager.worker.message = manager.worker.publish.call_args.args[0]
    manager.publish()
    manager.worker.publish.assert_called_once()


def test_start_and_stop(manager: GuestManager, settings: Settings):
    """It is off until the user switches it on"""
    assert settings.value('guests/enabled') is False
    manager.application.worker_threads = {}
    with patch('openlp.core.ui.guestmanager.run_thread') as run_thread:
        manager.set_enabled(True)
        manager.start()
        run_thread.assert_called_once()
        worker = run_thread.call_args.args[0]
        manager.on_started()
        assert manager.is_running is True
        assert settings.value('guests/enabled') is True
        with patch.object(worker, 'stop') as stop:
            manager.set_enabled(False)
        stop.assert_called_once()
        manager.on_started()
        assert manager.is_running is False
        # The last one is still stopping
        manager.application.worker_threads['guest_server'] = {}
        manager.start()
        run_thread.assert_called_once()
        assert manager.start_timer.isActive()


def test_form(manager: GuestManager):
    """The link is only there while it works"""
    with patch('openlp.core.ui.guestform.get_addresses', return_value=['192.168.1.5']):
        form = GuestForm()
        form.show()
    assert form.link_widget.isHidden() is True
    manager.is_running = True
    manager.guests = Counter({'en': 2, '': 1})
    manager.state_changed.emit()
    assert form.link_widget.isHidden() is False
    assert form.address_combo_box.currentText() == 'http://192.168.1.5:4319/'
    assert form.state_label.text() == 'Guests connected: 3 (English 2)'
    manager.is_running = False
    manager.on_failed('port in use')
    assert 'port in use' in form.state_label.text()
    form.close()


def test_qr_code():
    """The picture is sharp and has a white border"""
    image = make_qr_code('http://192.168.1.5:4319/', 260)
    assert image.width() == image.height()
    assert 200 <= image.width() <= 260
    assert image.pixelColor(3, 3).name() == '#ffffff'


# The Bibles

@pytest.fixture()
def bible_manager(registry: Registry, settings: Settings):
    """A verse is live, and there is a Bible in English and one in Italian"""
    item = _get_item([{'text': 'Perché Dio'}], [1], ['Perché Dio'])
    item.name = 'bibles'
    item.data_string = {'language': 'it', 'verses': [[[43, 3, 16, 9]]]}
    registry.register('live_controller', MagicMock(
        service_item=item, selected_row=0, get_hide_mode=MagicMock(return_value=None)))
    registry.register('service_manager', MagicMock(service_items=[]))
    translations = MagicMock()
    translations.get_languages.return_value = ['de']
    translations.get_installed_languages.return_value = ['de']
    translations.get_source_language.return_value = 'it'
    translations.get_translations.side_effect = lambda slides, code: {translation.get_key(slides[0]): ['Denn Gott']}
    registry.register('translation_manager', translations)
    plugin = MagicMock()
    bibles = plugin.other_bibles
    bibles.get_choices.return_value = {'en': ['King'], 'it': ['Diodati']}
    bibles.get_bible_name.side_effect = {'en': 'King', 'it': 'Diodati'}.get
    bibles.get_text.side_effect = lambda item, row, code: \
        {'en': (['16 For God'], 'John 3:16'), 'it': (['16 Perché'], 'Giovanni 3:16')}.get(code)
    registry.register('bible_plugin', plugin)
    manager = GuestManager()
    manager.languages = manager.get_languages()
    return manager


def test_bible_in_the_language_of_the_guest(bible_manager: GuestManager):
    """The Bible of a language is used, and only without one the text is translated, which is told"""
    message = json.loads(bible_manager.get_message())
    assert [code for code, _ in message['languages']] == ['de', 'en'] and message['source'] == 'it'
    assert message['translations'] == {'en': ['16 For God'], 'de': ['Denn Gott']}
    assert message['notes'] == {'en': 'John 3:16', 'de': ''}


def test_bible_in_another_language_than_usual(bible_manager: GuestManager):
    """When the Bible is English, whoever speaks the usual language can read along too"""
    bible_manager.live_controller.service_item.data_string['language'] = 'en'
    message = json.loads(bible_manager.get_message())
    assert [code for code, _ in message['languages']] == ['de', 'en', 'it']
    assert message['translations']['it'] == ['16 Perché'] and 'en' not in message['translations']


def test_prepare_bible(bible_manager: GuestManager):
    """Only what is in no Bible is translated, and the internet is only used for somebody who is there"""
    bibles, item = bible_manager.get_bibles(), bible_manager.live_controller.service_item
    prepare = Registry().get('translation_manager').prepare
    bibles.prepare.side_effect = lambda item, code: code == 'en'
    bibles.is_online.return_value = False
    bible_manager._prepare_item(item)
    prepare.assert_called_with(item, ['de'])
    bibles.prepare.reset_mock()
    bibles.is_online.return_value = True
    bible_manager._prepare_item(item)
    bibles.prepare.assert_not_called()
    bible_manager.guests = Counter({'en': 1, '': 3})
    bible_manager._prepare_item(item)
    bibles.prepare.assert_called_once_with(item, 'en')
