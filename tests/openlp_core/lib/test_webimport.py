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
Test saving the images of web pages, with a real web server on this computer
"""
import base64
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from threading import Thread
from unittest.mock import MagicMock, patch

import pytest
import requests
from PySide6 import QtCore, QtGui

from openlp.core.lib import webimport
from openlp.core.lib.webimport import WebImportError, save_web_image


def make_image(width=1200, height=20, image_format='PNG'):
    """The content of an image file"""
    image = QtGui.QImage(width, height, QtGui.QImage.Format.Format_RGB32)
    image.fill(QtCore.Qt.GlobalColor.red)
    data = QtCore.QByteArray()
    buffer = QtCore.QBuffer(data)
    buffer.open(QtCore.QIODevice.OpenModeFlag.WriteOnly)
    image.save(buffer, image_format)
    return data.data()


@pytest.fixture()
def web_server():
    """A web site which only gives its images to its own pages"""
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            pages = {'/image.php': make_image(), '/page': b'<html>Not an image</html>', '/svg': b'<svg/>'}
            is_found = self.path in pages and self.headers.get('Referer') == 'http://site.test/'
            self.send_response(200 if is_found else 403)
            content = pages[self.path] if is_found else b''
            self.send_header('Content-Length', str(len(content)))
            self.end_headers()
            self.wfile.write(content)

        def log_message(self, *args):
            pass
    server = HTTPServer(('127.0.0.1', 0), Handler)
    Thread(target=server.serve_forever, daemon=True).start()
    yield f'http://127.0.0.1:{server.server_port}'
    server.shutdown()
    server.server_close()


def test_save_web_image(web_server: str, tmp_path: Path):
    """Test that the image is saved with a safe name and the right extension"""
    path, width = save_web_image([f'{web_server}/image.php'], '../Tramonto: "sul mare"?', tmp_path / 'web',
                                 'http://site.test/a/page?private=1')
    assert (path.parent, width) == (tmp_path / 'web', 1200)
    assert path.name.startswith('Tramonto sul mare ')
    assert path.suffix == '.png'
    assert path.read_bytes() == make_image()


def test_dropped_connection(tmp_path: Path):
    """Test that the image is asked for again when the connection is dropped in the middle, but not for ever"""
    dropped, complete = MagicMock(), MagicMock()
    dropped.__enter__.return_value.iter_content.side_effect = requests.exceptions.ChunkedEncodingError
    complete.__enter__.return_value.iter_content.return_value = [make_image()]
    with patch('openlp.core.lib.webimport.requests.Session.get', side_effect=[dropped, complete]):
        assert save_web_image(['http://site.test/a.png'], '', tmp_path, 'http://site.test/')[1] == 1200
    with patch('openlp.core.lib.webimport.requests.Session.get', return_value=dropped) as mocked_get, \
            pytest.raises(WebImportError):
        save_web_image(['http://site.test/a.png'], '', tmp_path, 'http://site.test/')
    assert mocked_get.call_count == 2


def test_second_address_is_used(web_server: str, tmp_path: Path):
    """Test that the smaller image is used when the site refuses the original"""
    small = 'data:image/jpeg;base64,' + base64.b64encode(make_image(200, 20, 'JPG')).decode()
    path, width = save_web_image(['notanaddress', 'http://[broken', f'{web_server}/missing', small], '', tmp_path,
                                 'http://site.test/')
    assert (path.suffix, width) == ('.jpg', 200)
    assert path.name.startswith('image ')


@pytest.mark.parametrize('url, reason', [
    ('{server}/page', 'format'), ('{server}/svg', 'format'), ('{server}/missing', 'network'),
    ('file:///C:/Windows/win.ini', 'address'), ('blob:abc', 'address'), ('data:image/png;base64,!!', 'format'),
    ('data:image/png;base64,aaaa', 'format')])
def test_bad_images(url: str, reason: str, web_server: str, tmp_path: Path):
    """Test that nothing which is not an image from the web is saved"""
    with pytest.raises(WebImportError) as error:
        save_web_image([url.format(server=web_server)], 'x', tmp_path, 'http://site.test/')
    assert error.value.reason == reason
    assert list(tmp_path.iterdir()) == []


def test_large_image(web_server: str, tmp_path: Path, monkeypatch):
    """Test that a huge file is refused"""
    monkeypatch.setattr(webimport, 'MAX_IMAGE_SIZE', 50)
    with pytest.raises(WebImportError) as error:
        save_web_image([f'{web_server}/image.php'], 'x', tmp_path, 'http://site.test/')
    assert error.value.reason == 'size'
