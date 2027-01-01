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
Package to test the openlp.core.display.webengine package.
"""
import time
from unittest.mock import MagicMock, patch

import pytest
from PySide6 import QtCore

from openlp.core.display import webengine


class Request(QtCore.QObject):
    """
    What the page asks for
    """
    def __init__(self, path):
        super().__init__()
        self.path = path
        self.answer = None

    def requestUrl(self):
        return QtCore.QUrl(f'openlp-library://local-file/{self.path.as_posix()}')

    def reply(self, mime_type, buffer):
        buffer.open(QtCore.QIODevice.OpenModeFlag.ReadOnly)
        self.answer = (mime_type, buffer.readAll().data())

    def fail(self, error):
        self.answer = error


@pytest.fixture
def handler(qapp):
    handler = webengine.OpenLPLibrarySchemeHandler(None)
    handler.RETRY_TIMES = (0.01, 0.01)
    return handler


def wait_for_answer(request):
    end = time.monotonic() + 5
    while request.answer is None and time.monotonic() < end:
        QtCore.QCoreApplication.processEvents()
    return request.answer


def test_file_is_read(handler, tmp_path):
    """Test that a page gets a file, and that nothing is left afterwards"""
    path = tmp_path / 'picture.png'
    path.write_bytes(b'picture')
    request = Request(path)
    handler.requestStarted(request)
    assert wait_for_answer(request) == (b'image/png', b'picture')
    assert handler.requests == {}


def test_slow_file_does_not_stop_the_program(handler, tmp_path):
    """Test that nothing waits for a file which is not there yet"""
    path = tmp_path / 'picture.png'
    path.write_bytes(b'picture')
    request = Request(path)

    def slow_open(*args):
        time.sleep(0.5)
        return open(*args)

    with patch.object(webengine, 'open', slow_open, create=True):
        start = time.monotonic()
        handler.requestStarted(request)
        assert time.monotonic() - start < 0.3
        assert wait_for_answer(request)[1] == b'picture'


def test_file_which_is_busy_is_tried_again(handler, tmp_path):
    """Test that a picture is not lost when it can not be read the first time"""
    path = tmp_path / 'picture.png'
    path.write_bytes(b'picture')
    request = Request(path)
    results = [PermissionError('busy'), open(path, 'rb')]
    with patch.object(webengine, 'open', MagicMock(side_effect=results), create=True):
        handler.requestStarted(request)
        assert wait_for_answer(request)[1] == b'picture'


def test_failures_are_answered(handler, tmp_path):
    """Test that the page is told when there is no file, or when it can not be read"""
    errors = webengine.QtWebEngineCore.QWebEngineUrlRequestJob.Error
    request = Request(tmp_path / 'missing.png')
    handler.requestStarted(request)
    assert wait_for_answer(request) == errors.UrlNotFound
    # A folder can not be read as a file
    request = Request(tmp_path)
    handler.requestStarted(request)
    assert wait_for_answer(request) == errors.RequestFailed
