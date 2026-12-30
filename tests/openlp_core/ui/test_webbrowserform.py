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
Test the parts of the web browser which do not need a web page
"""
import json
from unittest.mock import MagicMock, patch

import pytest
from PySide6 import QtCore

from openlp.core.common.registry import Registry
from openlp.core.ui import webbrowserform
from openlp.core.ui.webbrowserform import PageBridge, WebBrowserForm, get_image_search_url


@pytest.fixture()
def form(registry: Registry):
    """The browser without its web view, which needs the whole Chromium"""
    form = MagicMock()
    for name in ('on_image_requested', 'on_image_saved', 'on_image_failed', 'on_text_received', 'on_address_entered'):
        setattr(form, name, getattr(WebBrowserForm, name).__get__(form))
    return form


def get_status(form):
    """The last message for the user"""
    return form.status_label.setText.call_args.args[0]


def test_get_image_search_url():
    """Test that any text can be searched"""
    url = get_image_search_url('è pane & vino + 100%', False)
    assert url.toString(QtCore.QUrl.ComponentFormattingOption.FullyEncoded) == \
        'https://www.google.com/search?udm=2&q=%C3%A8%20pane%20%26%20vino%20%2B%20100%25'
    assert get_image_search_url('a', True).toString().endswith('&tbs=il:cl')


@pytest.mark.parametrize('sources, expected', [('["a", 3, "b"]', [['a', 'b']]), ('{', []), ('"a"', [])])
def test_page_bridge(sources: str, expected: list):
    """Test that only lists of addresses are accepted from the page"""
    bridge = PageBridge()
    received = []
    bridge.image_requested.connect(lambda urls, name: received.append(urls))
    bridge.import_image(sources, 'name')
    assert received == expected


@pytest.mark.parametrize('text, url', [('innari.it/innari', 'https://innari.it/innari'),
                                       ('http://192.168.1.2/', 'http://192.168.1.2/'), ('file:///c:/a.txt', None)])
def test_address(text: str, url: str, form: MagicMock):
    """Test that addresses are secure unless the user wants otherwise, and that files are not opened"""
    form.address_edit.text.return_value = text
    form.on_address_entered()
    assert [call.args[0].toString() for call in form.web_view.load.call_args_list] == ([url] if url else [])


def test_image_messages(form: MagicMock, registry: Registry):
    """Test that the user knows what happened to the image"""
    form.on_image_requested(['a'], 'b')
    assert 'disabled' in get_status(form)
    images = MagicMock(**{'add_web_image.side_effect': [True, True, False]})
    registry.register('images', images)
    for width, message in ((1920, '"Web" folder'), (300, 'only 300 pixels'), (1920, 'already')):
        form.on_image_saved('image.png', width)
        assert message in get_status(form)
    form.on_image_failed('network')
    assert 'did not give' in get_status(form)


@patch.object(webbrowserform, 'run_thread')
def test_one_image_at_a_time(mocked_run_thread: MagicMock, form: MagicMock, registry: Registry, tmp_path):
    """Test that a second image waits for the first one"""
    registry.register('images', MagicMock())
    form.web_view.url.return_value = QtCore.QUrl('https://site.test/')
    form.profile.httpUserAgent.return_value = 'Agent'
    with patch.object(webbrowserform, 'is_thread_finished', side_effect=[True, False]), \
            patch.object(webbrowserform.AppLocation, 'get_section_data_path', return_value=tmp_path):
        form.on_image_requested(['a'], 'b')
        form.on_image_requested(['a'], 'b')
    mocked_run_thread.assert_called_once()
    assert mocked_run_thread.call_args.args[0].args == (['a'], 'b', tmp_path / 'web', 'https://site.test/', 'Agent')


def test_text(form: MagicMock, registry: Registry):
    """Test that the text of the page goes to the form of the songs"""
    form.on_text_received(json.dumps({'text': 'a', 'title': 'b'}))
    assert 'disabled' in get_status(form)
    songs = MagicMock()
    registry.register('songs', songs)
    for nothing in ('', None, '[]', json.dumps({'text': '', 'title': ''})):
        form.on_text_received(nothing)
        assert 'Select the text' in get_status(form)
    songs.import_text.assert_not_called()
    form.on_text_received(json.dumps({'text': 'a', 'title': 'b'}))
    songs.import_text.assert_called_once_with('a', 'b', form, form.web_view.url().toString())
    assert 'saved' in get_status(form)
