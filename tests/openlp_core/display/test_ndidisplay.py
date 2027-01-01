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
Test the output for the livestream
"""
import json
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from PySide6 import QtCore

from openlp.core.common.enum import ServiceItemType
from openlp.core.common.registry import Registry
from openlp.core.common.settings import Settings
from openlp.core.display.ndidisplay import Layout, NdiDisplay, count_lines, set_lower_third
from openlp.core.lib import ndi
from openlp.core.lib.theme import Theme
from openlp.core.ui import HideMode


@pytest.fixture(autouse=True)
def screen():
    """The themes need to know the size of the screen"""
    with patch('openlp.core.lib.theme.ScreenList') as mocked_screens:
        mocked_screens.return_value.current.display_geometry = QtCore.QRect(0, 0, 1920, 1080)
        yield


def test_count_lines():
    """Test counting the lines of the longest slide"""
    assert count_lines([{'text': 'a<br>b<br/>c'}, {'text': 'a\nb'}]) == 3
    assert count_lines([{'text': 'a'}, {}]) == 1
    assert count_lines([]) == 1


@pytest.mark.parametrize('lines', [1, 2, 4, 8])
def test_lower_third(lines: int):
    """Test that all the lines fit in the lower part"""
    theme = Theme()
    theme.font_main_size = 60
    set_lower_third(theme, 1920, 1080, lines)
    assert theme.font_main_y >= 1080 * 0.6
    assert theme.font_main_y + theme.font_main_height <= theme.font_footer_y
    assert theme.font_footer_y + theme.font_footer_height <= 1080
    assert theme.font_main_size * 4 / 3 * 1.2 * lines <= theme.font_main_height


@pytest.fixture()
def display(settings: Settings):
    """The display without its page and without the network"""
    display = NdiDisplay.__new__(NdiDisplay)
    with patch.object(NdiDisplay, 'width', return_value=1920), patch.object(NdiDisplay, 'height', return_value=1080), \
            patch.object(NdiDisplay, 'run_in_display') as mocked_run:
        display.config = {'name': 'OpenLP', 'theme': '', 'kind': 'lower third', 'transparent': True, 'hide': True}
        display.lines = 1
        display.hide_mode = None
        display.sent = lambda: [call.args[0] for call in mocked_run.call_args_list]
        display.sent_theme = lambda: json.loads(
            [call for call in mocked_run.call_args_list if call.args[0] == 'setTheme'][-1].kwargs['raw_parameters'])
        yield display


def test_theme_of_the_livestream(display: NdiDisplay, settings: Settings):
    """Test that the livestream has another theme, and the one of the screen is not changed"""
    hall_theme, stream_theme = Theme(), Theme()
    hall_theme.font_main_color, stream_theme.font_main_color = '#111111', '#222222'
    hall_theme.background_type = 'solid'
    theme_manager = MagicMock(**{'get_theme_names.return_value': ['Stream'],
                                 'get_theme_data.return_value': stream_theme})
    if Registry().get('theme_manager'):
        Registry().remove('theme_manager')
    Registry().register('theme_manager', theme_manager)
    display.config.__setitem__('theme', 'Stream')
    display.set_theme(hall_theme, service_item_type=ServiceItemType.Text)
    assert display.sent_theme()['font_main_color'] == '#222222'
    assert display.sent_theme()['background_type'] == 'transparent'
    assert display.sent_theme()['font_main_y'] > 600
    assert stream_theme.font_main_y < 600 and hall_theme.background_type == 'solid'
    # A theme which was deleted
    display.config.__setitem__('theme', 'Gone')
    display.config.__setitem__('transparent', False)
    display.config.__setitem__('kind', Layout.Theme)
    display.set_theme(hall_theme, service_item_type=ServiceItemType.Text)
    assert display.sent_theme()['font_main_color'] == '#111111'
    assert display.sent_theme()['background_type'] == 'solid'
    assert display.sent_theme()['font_main_y'] < 600


@pytest.mark.parametrize('kind', [Layout.Theme, Layout.LowerThird])
def test_without_shadow(display: NdiDisplay, settings: Settings, kind):
    """Test that an output can leave out the shadow of the theme, which stays on the screen"""
    theme = Theme()
    theme.font_main_shadow = True
    display.config['kind'] = kind
    display.set_theme(theme, service_item_type=ServiceItemType.Text)
    assert display.sent_theme()['font_main_shadow'] is True
    display.config['shadow'] = False
    display.set_theme(theme, service_item_type=ServiceItemType.Text)
    assert display.sent_theme()['font_main_shadow'] is False
    assert theme.font_main_shadow is True


def test_hide(display: NdiDisplay, settings: Settings):
    """Test that hiding never puts black over the camera, and that it can be independent"""
    display.hide_display(HideMode.Blank)
    assert display.sent() == ['toTransparent']
    display.config.__setitem__('transparent', False)
    display.hide_display(HideMode.Blank)
    assert display.sent()[-1] == 'toBlack'
    display.config.__setitem__('hide', False)
    display.show_display()
    display.hide_display(HideMode.Blank)
    assert display.sent()[-1] == 'show'
    assert display.hide_mode is None


def test_library_beside_its_licence(tmp_path: Path):
    """
    Test that the file with the licence is not taken for the library, as in the program for Linux
    """
    # GIVEN: The licence in the folder of the package, and the library in the one of the program
    package = tmp_path / 'cyndilib'
    package.mkdir()
    (package / 'libndi_licenses.txt').write_text('Licence')
    library = tmp_path / 'libndi-1a2b.so.6'
    library.write_text('')

    # WHEN: The library is loaded
    with patch.object(ndi.sys, 'platform', 'linux'), patch.object(ndi.sys, '_MEIPASS', str(tmp_path), create=True), \
            patch.object(ndi.ctypes, 'CDLL') as mocked_load:
        ndi._get_functions(package)

    # THEN: It is the right file
    mocked_load.assert_called_once_with(str(library))
