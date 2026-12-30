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

from unittest.mock import patch

import pytest

from openlp.core.api.deploy import BUNDLED_VERSION
from openlp.core.api.main import get_mime_type
from openlp.plugins.songs.lib import VerseType


def test_get_mime_type():
    assert get_mime_type('index.html') == 'text/html'
    assert get_mime_type('stage.js') == 'application/javascript'
    assert get_mime_type('stage.css') == 'text/css'


@pytest.fixture()
def remotes_path(tmp_path, settings, registry):
    """An empty folder for the web remote"""
    with patch('openlp.core.api.main.AppLocation.get_section_data_path', return_value=tmp_path):
        yield tmp_path


def test_index_has_extras(flask_client, remotes_path):
    """The menu of OpenLP is added when the page is sent, and the downloaded file does not change"""
    page = '<!doctype html><html><head><title>Remote</title></head><body>è</body></html>'
    (remotes_path / 'index.html').write_text(page, encoding='utf-8')
    for path in ('/service', '/slides'):
        text = flask_client.get(path).text
        assert text.index('/remote-extras.js') < text.index('<title>') and 'è' in text
    assert (remotes_path / 'index.html').read_text(encoding='utf-8') == page


def test_remote(flask_client, remotes_path):
    """The web remote of OpenLP is the first page, whatever was downloaded"""
    for has_download in (False, True):
        if has_download:
            (remotes_path / 'index.html').write_text('<html><head></head></html>', encoding='utf-8')
        response = flask_client.get('/')
        assert response.status_code == 200 and f'Remote {BUNDLED_VERSION}' in response.text
        # A phone must not keep an old one
        assert response.headers['Cache-Control'] == 'no-cache'


def test_index_without_remote(flask_client, remotes_path):
    """Without the downloaded web remote its addresses do not exist"""
    assert flask_client.get('/slides').status_code == 404


@pytest.mark.parametrize('path, text', [
    ('/singers', 'id="follow"'), ('/stage', 'id="following"'), ('/chords', 'id="transpose"'),
    ('/remote-extras.js', 'attachShadow')])
def test_own_pages(path, text, flask_client, remotes_path):
    """The other pages are part of OpenLP"""
    assert text in flask_client.get(path).text


def test_texts_know_the_letters_of_the_verses(flask_client):
    """
    Test that the pages know the letters of the verses in the language of OpenLP: "S" is a verse in Italian
    """
    # GIVEN: OpenLP in Italian
    with patch.object(VerseType, 'translated_tags', ['s', 'c', 'b', 'p', 'i', 'f', 'a']):

        # WHEN: The languages of the pages are asked for
        response = flask_client.get('/openlp-texts.js')

    # THEN: The letters lead to the ones which the pages use
    text = response.get_data(as_text=True)
    assert response.mimetype == 'text/javascript'
    assert text.rstrip().endswith('openlpTexts.tags = '
                                  '{"s": "v", "c": "c", "b": "b", "p": "p", "i": "i", "f": "e", "a": "o"};')
