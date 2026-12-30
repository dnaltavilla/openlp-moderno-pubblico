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
"""
Test the logo over the projector and the livestream
"""
import json
from unittest.mock import patch

import pytest
from PySide6 import QtCore, QtGui

from openlp.core.lib import logo


def test_settings(settings, tmp_path):
    """The picture is copied, and what makes no sense is left out"""
    assert logo.get_logo(settings, logo.NDI) == logo.DEFAULT
    path = tmp_path / 'logo.png'
    path.write_bytes(b'x')
    (tmp_path / 'logos').mkdir()
    with patch('openlp.core.lib.logo.AppLocation.get_section_data_path', return_value=tmp_path / 'logos'):
        logo.save_logo(settings, logo.NDI, {**logo.DEFAULT, 'enabled': True, 'path': str(path), 'left': 10})
    path.unlink()
    saved = logo.get_logo(settings, logo.NDI)
    assert saved['enabled'] and saved['left'] == 10 and saved['path'].startswith(str(tmp_path / 'logos'))
    assert logo.get_logo(settings, logo.PROJECTOR) == logo.DEFAULT
    settings.setValue('core/ndi logo', json.dumps({'enabled': 1, 'left': 'x', 'top': 500, 'width': 0}))
    assert logo.get_logo(settings, logo.NDI) == {**logo.DEFAULT, 'top': 100, 'width': logo.LEAST_WIDTH}


@pytest.mark.parametrize('picture, wanted, expected', [
    ((400, 200), (10, 10, 20), [10, 10, 20, 17.78]), ((400, 200), (95, 95, 20), [80, 82.22, 20, 17.78]),
    ((100, 1000), (0, 50, 90), [0, 0, 5.62, 100])])
def test_place(picture, wanted, expected):
    """It keeps its shape and stays inside of the screen"""
    place = logo.check_place(*wanted, QtCore.QSize(*picture), QtCore.QSize(1920, 1080))
    assert place == pytest.approx(expected, abs=0.02)


def test_draw(tmp_path):
    """It is drawn at its place, and half transparent when the user wants it"""
    picture = QtGui.QImage(40, 20, QtGui.QImage.Format.Format_ARGB32)
    picture.fill(QtGui.QColor('red'))
    image = QtGui.QImage(200, 100, QtGui.QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(QtGui.QColor('black'))
    logo.draw_logo(image, {**logo.DEFAULT, 'left': 10, 'top': 10, 'width': 20, 'opacity': 50}, picture)
    assert 120 < image.pixelColor(30, 15).red() < 135 and image.pixelColor(100, 50).red() == 0
    assert logo.load_picture({**logo.DEFAULT, 'enabled': True, 'path': str(tmp_path / 'no.png')}).isNull()
