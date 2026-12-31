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
from flask import Response

from openlp.core.api import app
from openlp.core.api.http import check_auth, authenticate


@pytest.mark.parametrize('auth,result', [((None, 'b3BlbmxwOnBhc3N3b3Jk'), True),
                                         ((None, 'b3BlbmxwMTpwYXNzd29yZDE='), False)])
def test_check_auth(auth: str, result: bool, mock_settings):
    """Test the check_auth() method"""
    mock_settings.value.side_effect = ['openlp', 'password']
    assert check_auth(auth) == result


def test_authenticate():
    """Test the authenticate() method"""
    result = authenticate()
    assert isinstance(result, Response)
    assert result.status_code == 401
    assert result.www_authenticate.realm == 'OpenLP Login Required'


@pytest.mark.parametrize('path, size, status', [
    ('/api/v2/core/login', 3 * 1024 * 1024, 413), ('/api/v2/core/pair', 3 * 1024 * 1024, 413),
    ('/api/v2/controller/progress', 3 * 1024 * 1024, 413), ('/api/v2/songs/photo', 3 * 1024 * 1024, 403),
    ('/api/v2/presenter/', 3 * 1024 * 1024, 403)])
def test_too_large_requests(path: str, size: int, status: int, registry, settings):
    """What is far too large is refused before it is read, except where files are sent, which need a login"""
    client = app.test_client()
    with patch('werkzeug.wrappers.request.Request.get_data') as mocked_get_data:
        response = client.post(path, data=b'x' * size, content_type='application/json')
    assert response.status_code == status
    mocked_get_data.assert_not_called()
