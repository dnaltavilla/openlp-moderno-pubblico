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
Package to test the :mod:`~openlp.core.ui.style` module.
"""
import re
from pathlib import Path
from unittest.mock import MagicMock, patch, call

import pytest
from PySide6 import QtCore, QtGui

from openlp.core.ui.style import DARK_COLORS, LIGHT_COLORS, MEDIA_MANAGER_STYLE, UiThemes, \
    get_alternate_rows_repair_stylesheet, get_application_stylesheet, get_library_stylesheet, has_ui_theme, \
    is_ui_theme_dark, set_default_theme
import openlp.core.ui.style


@pytest.mark.skipif(not hasattr(openlp.core.ui.style, 'qdarkstyle'), reason='qdarkstyle is not installed')
@patch('openlp.core.ui.style.HAS_DARK_THEME', True)
@patch('openlp.core.ui.style.qdarkstyle')
def test_get_application_stylesheet_qdarkstyle(mocked_qdarkstyle, mock_settings):
    """Test that the QDarkStyle stylesheet is returned when available and enabled"""
    # GIVEN: Theme is QDarkStyle
    mock_settings.value.return_value = UiThemes.QDarkStyle
    mocked_qdarkstyle.load_stylesheet_pyqt.return_value = '//dark_style//'

    # WHEN: get_application_stylesheet() is called
    result = get_application_stylesheet()

    # THEN: the result should be QDarkStyle stylesheet
    assert '//dark_style//' in result


@pytest.mark.skipif(not hasattr(openlp.core.ui.style, 'qdarkstyle'), reason='qdarkstyle is not installed')
@patch('openlp.core.ui.style.HAS_DARK_THEME', True)
def test_has_ui_theme_qdarkstyle_true_when_available(mock_settings):
    """Test that the QDarkStyle UI theme exists when qdarkstyle is available """
    # GIVEN: Theme is QDarkStyle
    mock_settings.value.return_value = UiThemes.QDarkStyle

    # WHEN: has_ui_theme() is called
    result = has_ui_theme(UiThemes.QDarkStyle)

    # THEN: the result should be true
    assert result is True


@patch('openlp.core.ui.style.HAS_DARK_THEME', False)
def test_has_ui_theme_qdarkstyle_false_when_unavailable(mock_settings):
    """Test that the QDarkStyle UI theme not exists when qdarkstyle is not available """
    # GIVEN: Theme is QDarkStyle
    mock_settings.value.return_value = UiThemes.QDarkStyle

    # WHEN: has_ui_theme() is called
    result = has_ui_theme(UiThemes.QDarkStyle)

    # THEN: the result should be false
    assert result is False


@patch('openlp.core.ui.style.HAS_DARK_THEME', False)
@patch('openlp.core.app.QtWidgets.QApplication.palette')
def test_get_application_stylesheet_not_alternate_rows(mocked_palette, mock_settings):
    """Test that the alternate rows stylesheet is returned when enabled in settings"""
    def settings_values(key):
        if key == 'advanced/ui_theme_name':
            return UiThemes.DefaultLight
        else:
            return False

    # GIVEN: UI theme is not QDarkStyle
    mock_settings.value = MagicMock(side_effect=settings_values)
    mocked_palette.return_value.color.return_value.name.return_value = 'color'

    # WHEN: get_application_stylesheet() is called
    result = get_application_stylesheet()

    # THEN: result should match non-alternate-rows
    mock_settings.value.assert_has_calls([call('advanced/ui_theme_name'), call('advanced/alternate rows')])
    assert get_alternate_rows_repair_stylesheet('color') in result


@patch('openlp.core.ui.style.HAS_DARK_THEME', False)
def test_get_library_stylesheet_automatic_ui_theme(mock_settings):
    """Test that the media manager stylesheet is returned for Automatic UI theme"""
    # GIVEN: UI theme is Automatic
    mock_settings.value.return_value = UiThemes.Automatic

    # WHEN: get_library_stylesheet() is called
    result = get_library_stylesheet()

    # THEN: the correct stylesheet should be returned
    assert result == MEDIA_MANAGER_STYLE


@patch('openlp.core.ui.style.HAS_DARK_THEME', False)
def test_get_library_stylesheet_defaultlight_ui_theme(mock_settings):
    """Test that the media manager stylesheet is returned for Default Light UI theme"""
    # GIVEN: UI theme is DefaultLight
    mock_settings.value.return_value = UiThemes.DefaultLight

    # WHEN: get_library_stylesheet() is called
    result = get_library_stylesheet()

    # THEN: the correct stylesheet should be returned
    assert result == MEDIA_MANAGER_STYLE


@patch('openlp.core.ui.style.HAS_DARK_THEME', False)
def test_get_library_stylesheet_defaultdark_ui_theme(mock_settings):
    """Test that the media manager stylesheet is returned for Default Dark UI theme"""
    # GIVEN: UI theme is DefaultDark
    mock_settings.value.return_value = UiThemes.DefaultDark

    # WHEN: get_library_stylesheet() is called
    result = get_library_stylesheet()

    # THEN: the correct stylesheet should be returned
    assert result == MEDIA_MANAGER_STYLE


@pytest.mark.skipif(not hasattr(openlp.core.ui.style, 'qdarkstyle'), reason='qdarkstyle is not installed')
@patch('openlp.core.ui.style.HAS_DARK_THEME', True)
def test_get_library_stylesheet_qdarktheme_ui_theme(mock_settings):
    """Test that the media manager stylesheet is not returned for QDarkStyle UI theme"""
    # GIVEN: UI theme is QDarkStyle
    mock_settings.value.return_value = UiThemes.QDarkStyle

    # WHEN: get_library_stylesheet() is called
    result = get_library_stylesheet()

    # THEN: The correct stylesheet should be returned
    assert result == ''


@patch('openlp.core.ui.style.HAS_DARK_THEME', False)
@patch('openlp.core.ui.style.is_system_darkmode')
def test_is_ui_theme_automatic_dark_when_system_dark(mocked_is_system_darkmode, mock_settings):
    """Test that the Automatic UI Theme is Dark on System Dark Theme"""
    # GIVEN: UI theme is Automatic and System Theme is Dark
    mock_settings.value.return_value = UiThemes.Automatic
    mocked_is_system_darkmode.return_value = True

    # WHEN: is_ui_theme_dark() is called
    result = is_ui_theme_dark()

    # THEN: the result should be true
    assert result is True


@patch('openlp.core.ui.style.HAS_DARK_THEME', False)
@patch('openlp.core.ui.style.is_system_darkmode')
def test_is_ui_theme_dark_automatic_light_when_system_light(mocked_is_system_darkmode, mock_settings):
    """Test that the Automatic UI Theme is not Dark on System Light Theme"""
    # GIVEN: UI theme is Automatic and System Theme is Light
    mocked_is_system_darkmode.return_value = False
    mock_settings.value.return_value = UiThemes.Automatic

    # WHEN: is_ui_theme_dark() is called
    result = is_ui_theme_dark()

    # THEN: the result should be false
    assert result is False


@patch('openlp.core.ui.style.HAS_DARK_THEME', False)
def test_is_ui_theme_dark_defaultlight_not_dark(mock_settings):
    """Test that the DefaultLight UI Theme is not Dark"""
    # GIVEN: UI theme is DefaultLight
    mock_settings.value.return_value = UiThemes.DefaultLight

    # WHEN: is_ui_theme_dark() is called
    result = is_ui_theme_dark()

    # THEN: the result should be false
    assert result is False


@patch('openlp.core.ui.style.HAS_DARK_THEME', False)
def test_is_ui_theme_dark_defaultdark_dark(mock_settings):
    """Test that the DefaultDark UI Theme is Dark"""
    # GIVEN: UI theme is DefaultDark
    mock_settings.value.return_value = UiThemes.DefaultDark

    # WHEN: is_ui_theme_dark() is called
    result = is_ui_theme_dark()

    # THEN: the result should be true
    assert result is True


@pytest.mark.skipif(not hasattr(openlp.core.ui.style, 'qdarkstyle'), reason='qdarkstyle is not installed')
@patch('openlp.core.ui.style.HAS_DARK_THEME', True)
def test_is_ui_theme_dark_qdarkstyle_dark(mock_settings):
    """Test that the QDarkStyle UI Theme is Dark"""
    # GIVEN: UI theme is DefaultDark
    mock_settings.value.return_value = UiThemes.QDarkStyle

    # WHEN: is_ui_theme_dark() is called
    result = is_ui_theme_dark()

    # THEN: the result should be true
    assert result is True


@patch('openlp.core.ui.style.HAS_DARK_THEME', False)
def test_set_default_theme_defaultdark_theme_sets_palette(mock_settings):
    """Test that the set_default_theme sets App Palette for DefaultDark UI theme"""
    # GIVEN: UI theme is DefaultDark
    mock_settings.value.return_value = UiThemes.DefaultDark
    mock_app = MagicMock()

    # WHEN: set_default_theme() is called
    set_default_theme(mock_app)

    # THEN: app palette should be changed
    mock_app.setPalette.assert_called_once()


@patch('openlp.core.ui.style.HAS_DARK_THEME', False)
@patch('openlp.core.ui.style.is_system_darkmode')
def test_set_default_theme_automatic_theme_system_dark_sets_palette(mocked_is_system_darkmode, mock_settings):
    """Test that the set_default_theme sets App Palette for Automatic UI theme on System with Dark Theme"""
    # GIVEN: UI theme is Automatic on System with Dark Theme
    mock_settings.value.return_value = UiThemes.Automatic
    mocked_is_system_darkmode.return_value = True
    mock_app = MagicMock()

    # WHEN: set_default_theme() is called
    set_default_theme(mock_app)

    # THEN: app palette should be changed
    mock_app.setPalette.assert_called_once()


@patch('openlp.core.ui.style.HAS_DARK_THEME', False)
@patch('openlp.core.ui.style.set_default_darkmode')
def test_set_default_theme_defaultdark_theme_calls_set_default_darkmode(mock_set_default_darkmode, mock_settings):
    """Test that the set_default_theme calls set_default_darkmode for DefaultDark UI theme"""
    # GIVEN: UI theme is DefaultDark
    mock_settings.value.return_value = UiThemes.DefaultDark
    mock_app = MagicMock()

    # WHEN: set_default_theme() is called
    set_default_theme(mock_app)

    # THEN: set_default_darkmode should be changed
    mock_set_default_darkmode.assert_called_once()


@patch('openlp.core.ui.style.HAS_DARK_THEME', False)
@patch('openlp.core.ui.style.set_default_darkmode')
@patch('openlp.core.ui.style.is_system_darkmode')
def test_set_default_theme_automatic_theme_calls_set_default_darkmode(mock_is_system_darkmode,
                                                                      mock_set_default_darkmode, mock_settings):
    """Test that the set_default_theme calls set_default_darkmode for Automatic UI theme on system dark theme"""
    # GIVEN: UI theme is Automatic and System is using Dark Theme
    mock_settings.value.return_value = UiThemes.Automatic
    mock_app = MagicMock()
    mock_is_system_darkmode.return_value = True

    # WHEN: set_default_theme() is called
    set_default_theme(mock_app)

    # THEN: set_default_darkmode should be changed
    mock_set_default_darkmode.assert_called_once()


@patch('openlp.core.ui.style.HAS_DARK_THEME', False)
@patch('openlp.core.ui.style.is_system_darkmode')
def test_set_default_theme_automatic_theme_system_light(mocked_is_system_darkmode, mock_settings):
    """Test that the light theme of OpenLP is used for the Automatic UI theme on a system with a light theme"""
    # GIVEN: UI theme is Automatic with System Light Theme
    mock_settings.value.return_value = UiThemes.Automatic
    mocked_is_system_darkmode.return_value = False
    mock_app = MagicMock()

    # WHEN: set_default_theme() is called
    set_default_theme(mock_app)

    # THEN: The same controls are used as with the dark theme, with light colours
    mock_app.setStyle.assert_called_once_with('Fusion')
    palette = mock_app.setPalette.call_args.args[0]
    assert palette.color(QtGui.QPalette.ColorRole.Window).name().upper() == LIGHT_COLORS['window']


@patch('openlp.core.ui.style.HAS_DARK_THEME', False)
@patch('openlp.core.ui.style.set_default_lightmode')
def test_set_default_theme_defaultlight_theme_calls_set_default_lightmode(mock_set_default_lightmode, mock_settings):
    """Test that the set_default_theme calls set_default_darkmode for DefaultLight UI theme"""
    # GIVEN: UI theme is DefaultLight
    mock_settings.value.return_value = UiThemes.DefaultLight
    mock_app = MagicMock()

    # WHEN: set_default_theme() is called
    set_default_theme(mock_app)

    # THEN: set_default_darkmode should be changed
    mock_set_default_lightmode.assert_called_once()


@pytest.mark.parametrize('theme, colors', [(UiThemes.DefaultLight, LIGHT_COLORS), (UiThemes.DefaultDark, DARK_COLORS)])
def test_get_application_stylesheet_colors(theme, colors, settings):
    """Test that every colour and picture of the stylesheet is filled in, and that the pictures exist"""
    settings.setValue('advanced/ui_theme_name', theme)
    result = get_application_stylesheet()
    assert colors['accent'] in result and colors['live'] in result
    assert re.findall(r'\{\w+\}', result) == []
    images = set(re.findall(r'url\("(.*?)"\)', result))
    assert len(images) == 4
    for image in images:
        assert Path(image).is_file(), image


@pytest.mark.parametrize('colors', [LIGHT_COLORS, DARK_COLORS])
def test_colors_are_readable(colors):
    """Test that all texts have the contrast which WCAG 2.1 asks for (AA, 4.5 : 1)"""
    def luminance(name):
        parts = [part / 255 for part in QtGui.QColor(colors[name]).getRgb()[:3]]
        red, green, blue = [part / 12.92 if part <= 0.03928 else ((part + 0.055) / 1.055) ** 2.4 for part in parts]
        return 0.2126 * red + 0.7152 * green + 0.0722 * blue

    for text, background in (('text', 'window'), ('text', 'base'), ('text', 'alternate'), ('text', 'button'),
                             ('text', 'hover'), ('text', 'notice'), ('muted', 'window'), ('muted', 'base'),
                             ('muted', 'alternate'), ('accent_text', 'accent'), ('live_text', 'live'),
                             ('link', 'alternate'), ('link', 'window')):
        low, high = sorted((luminance(text), luminance(background)))
        assert (high + 0.05) / (low + 0.05) >= 4.5, f'{text} on {background}'


def test_high_contrast_is_respected(settings):
    """Test that the colours of the system are kept for users who need a high contrast"""
    settings.setValue('advanced/ui_theme_name', UiThemes.Automatic)
    mocked_app = MagicMock()
    with patch('openlp.core.ui.style.QtGui.QGuiApplication.styleHints') as mocked_hints:
        mocked_hints.return_value.accessibility.return_value.contrastPreference.return_value = \
            QtCore.Qt.ContrastPreference.HighContrast
        set_default_theme(mocked_app)
        assert LIGHT_COLORS['window'] not in get_application_stylesheet()
        # Unless a theme has been chosen
        settings.setValue('advanced/ui_theme_name', UiThemes.DefaultLight)
        assert LIGHT_COLORS['window'] in get_application_stylesheet()
    mocked_app.setPalette.assert_not_called()


def test_set_default_darkmode_placeholder_is_readable():
    """Test that placeholder texts and borders can be told apart from the background in dark mode"""
    # GIVEN / WHEN: The dark palette is set
    mocked_app = MagicMock()
    openlp.core.ui.style.set_default_darkmode(mocked_app)

    # THEN: They should be clearly lighter than the background
    palette = mocked_app.setPalette.call_args.args[0]
    roles = QtGui.QPalette.ColorRole
    assert palette.color(roles.PlaceholderText).lightness() - palette.color(roles.Base).lightness() > 120
    assert palette.color(roles.Dark).lightness() - palette.color(roles.Window).lightness() > 60
