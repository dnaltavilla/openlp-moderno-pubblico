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
The :mod:`~openlp.core.ui.dark` module looks for and loads a dark theme
"""
from subprocess import Popen, PIPE
from enum import Enum
from PySide6 import QtCore, QtGui, QtWidgets

from openlp.core.common.applocation import AppLocation
from openlp.core.common.platform import is_macosx, is_win
from openlp.core.common.registry import Registry

try:
    import qdarkstyle
    HAS_DARK_THEME = True
except ImportError:
    HAS_DARK_THEME = False

# The colours of OpenLP. The blue is the one of the logo. The soft green
# always means "the audience sees this", and nothing else.
LIGHT_COLORS = {
    'window': '#ECEFF5', 'base': '#FFFFFF', 'alternate': '#F6F8FB', 'button': '#FFFFFF', 'hover': '#DFE7F5',
    'border': '#CBD3E0', 'strong_border': '#A3AFC2', 'text': '#1A2233', 'muted': '#59657A', 'disabled': '#99A3B4',
    'accent': '#2456A8', 'accent_hover': '#1E468C', 'accent_text': '#FFFFFF', 'live': '#C4EBCF', 'live_text': '#12492A',
    'error': '#B3261E',
    'scroll': '#B4BECE', 'notice': '#FFF3D6', 'icon': '#2C374B', 'link': '#2456A8',
    'name': 'light'}
DARK_COLORS = {
    'window': '#1C212B', 'base': '#12161E', 'alternate': '#181D27', 'button': '#2A313E', 'hover': '#36415A',
    'border': '#3A4454', 'strong_border': '#67748A', 'text': '#E9EDF4', 'muted': '#A3AEC0', 'disabled': '#6B7789',
    'accent': '#3E73D6', 'accent_hover': '#5587E4', 'accent_text': '#FFFFFF', 'live': '#2C6B46', 'live_text': '#EAFBF0',
    'error': '#FF9A8F',
    'scroll': '#4C586B', 'notice': '#4A3D1C', 'icon': '#DDE4EF', 'link': '#7DA5F0',
    'name': 'dark'}

MEDIA_MANAGER_STYLE = """
::tab#media_tool_box {
    background-color: palette(button);
    border: 1px solid palette(mid);
    border-radius: 6px;
    margin: 1px 0;
    padding-left: 6px;
    text-align: left;
}
::tab#media_tool_box:hover {
    border: 1px solid palette(highlight);
}
/* The rule for the selected tab is also needed for the Breeze theme of KDE */
::tab#media_tool_box:selected {
    font-weight: bold;
}
"""

# The verses above the slides look like labels, with every theme
VERSE_BAR_STYLE = """
QListWidget#verse_list {
    background: transparent;
    border: none;
    padding: 0;
}
QListWidget#verse_list::item {
    border: 1px solid palette(mid);
    border-radius: 6px;
    background-color: palette(button);
    color: palette(button-text);
    padding: 3px 7px;
    margin: 2px;
}
QListWidget#verse_list::item:hover {
    border: 1px solid palette(highlight);
}
QListWidget#verse_list::item:selected {
    background-color: palette(highlight);
    color: palette(highlighted-text);
    font-weight: bold;
}
"""

# After the others, as it has to win
LIVE_STYLE = """
QWidget#live_panel QTableView::item:selected, QWidget#live_panel QListWidget#verse_list::item:selected
{
  background-color: {live};
  color: {live_text};
}
QWidget#live_panel QListWidget#verse_list::item:hover { border-color: {live}; }
"""

CONTROLLER_TOOLBAR_STYLE = """
QWidget#slide_controller_toolbar QToolButton::checked {
    background-color: palette(highlight);
    color: palette(highlighted-text);
}
"""

# One look for everything, on every system. {name} is a colour of the tables above.
MODERN_STYLE = """
QMainWindow::separator { background: transparent; width: 6px; height: 6px; }
QSplitter::handle { background: transparent; }
QSplitter::handle:hover, QMainWindow::separator:hover { background: {hover}; }
QDockWidget { font-weight: 600; }
QLabel#dock_title { font-weight: 600; }
/* Every panel begins with its own bar. The names of the panels which share a place are tabs on top of it. */
QWidget#dock_title_bar { background-color: {base}; border: 1px solid {border}; border-radius: 6px; }
QMainWindow > QTabBar::tab
{
  background-color: transparent;
  border: 1px solid transparent;
  border-bottom: none;
  border-top-left-radius: 6px;
  border-top-right-radius: 6px;
  margin-top: 8px;
  padding: 5px 10px;
}
QMainWindow > QTabBar::tab:selected { background-color: {hover}; font-weight: 600; }
QToolButton#dock_button { border: none; border-radius: 6px; padding: 0; }
QToolButton#dock_button:hover { background-color: {hover}; }
QToolButton#dock_button:pressed { background-color: {border}; }
QToolButton#dock_button:focus { border: 1px solid {accent}; }
QPushButton#options_button:checked { background-color: {hover}; border-color: {accent}; color: {text}; }
QFrame#options_panel { border: 1px solid {border}; border-radius: 6px; }
QToolBar { border: none; margin: 0; padding: 1px; spacing: 1px; }
/* The buttons for which there is no room */
QToolButton#qt_toolbar_ext_button
{
  border: 1px solid {border};
  border-radius: 4px;
  background-color: {button};
  padding: 0;
  qproperty-icon: url("{images}/more-{name}.svg");
}
QToolButton#qt_toolbar_ext_button:hover { background-color: {hover}; }
QStatusBar::item { border: none; }
QToolTip { background-color: {base}; color: {text}; border: 1px solid {strong_border}; padding: 4px; }

QMenuBar { background: transparent; padding: 1px 4px; }
QMenuBar::item { background: transparent; color: {text}; border-radius: 4px; padding: 4px 9px; }
QMenuBar::item:selected, QMenuBar::item:pressed { background-color: {hover}; }
QMenu { background-color: {base}; color: {text}; border: 1px solid {strong_border}; padding: 4px; }
QMenu::item { border-radius: 4px; padding: 5px 24px 5px 8px; }
QMenu::item:selected { background-color: {hover}; }
QMenu::item:disabled { color: {disabled}; }
QMenu::separator { height: 1px; background: {border}; margin: 4px 6px; }
QMenu::icon { padding-left: 6px; }

QLineEdit, QComboBox, QAbstractSpinBox, QPlainTextEdit, QTextEdit
{
  border: 1px solid {border};
  border-radius: 6px;
  background-color: {base};
  color: {text};
  selection-background-color: {accent};
  selection-color: {accent_text};
}
QLineEdit { padding: 3px 6px; }
QComboBox { padding: 3px 4px 3px 7px; }
QAbstractSpinBox { padding: 3px 4px; }
QLineEdit:hover, QComboBox:hover, QAbstractSpinBox:hover { border-color: {strong_border}; }
QLineEdit:focus, QComboBox:focus, QAbstractSpinBox:focus, QPlainTextEdit:focus, QTextEdit:focus
{
  border-color: {accent};
}
QLineEdit:disabled, QComboBox:disabled, QAbstractSpinBox:disabled, QPlainTextEdit:disabled, QTextEdit:disabled
{
  background-color: {window};
  color: {disabled};
}
QAbstractSpinBox QLineEdit, QComboBox QLineEdit, QAbstractItemView QLineEdit
{
  border: none;
  border-radius: 0;
  padding: 0;
  background: transparent;
}
/* The text which is changed is still painted below the editor */
QAbstractItemView QLineEdit { background-color: {base}; color: {text}; }
QComboBox::drop-down { border: none; width: 22px; }
QComboBox::down-arrow { image: url("{images}/down-{name}.svg"); width: 12px; height: 12px; }
QComboBox QAbstractItemView
{
  background-color: {base};
  border: 1px solid {strong_border};
  selection-background-color: {accent};
  selection-color: {accent_text};
  outline: none;
}
QAbstractSpinBox::up-button, QAbstractSpinBox::down-button { border: none; background: transparent; width: 18px; }
QAbstractSpinBox::up-button:hover, QAbstractSpinBox::down-button:hover { background-color: {hover}; }
QAbstractSpinBox::up-button { subcontrol-origin: border; subcontrol-position: top right; margin: 1px 1px 0 0; }
QAbstractSpinBox::down-button { subcontrol-origin: border; subcontrol-position: bottom right; margin: 0 1px 1px 0; }
QAbstractSpinBox::up-arrow { image: url("{images}/up-{name}.svg"); width: 9px; height: 9px; }
QAbstractSpinBox::down-arrow, QDateTimeEdit::drop-down
{
  image: url("{images}/down-{name}.svg");
  width: 9px;
  height: 9px;
}

QPushButton
{
  border: 1px solid {border};
  border-radius: 6px;
  background-color: {button};
  color: {text};
  padding: 4px 12px;
}
QPushButton:hover { background-color: {hover}; border-color: {strong_border}; }
QPushButton:focus { border-color: {accent}; }
QPushButton:default { background-color: {accent}; border-color: {accent}; color: {accent_text}; }
QPushButton:default:hover { background-color: {accent_hover}; }
QPushButton:pressed, QPushButton:checked
{
  background-color: {accent};
  border-color: {accent};
  color: {accent_text};
}
QPushButton:disabled { background-color: {window}; border-color: {border}; color: {disabled}; }

QToolButton { border: 1px solid transparent; border-radius: 5px; background: transparent; padding: 2px; }
QToolButton:hover { background-color: {hover}; }
QToolButton:focus { border-color: {accent}; }
QToolButton:pressed, QToolButton:checked { background-color: {hover}; border-color: {accent}; }
QToolButton[popupMode="1"], QToolButton[popupMode="2"] { padding-right: 15px; }
QToolButton::menu-button { border: none; width: 14px; }
QToolButton::menu-arrow { image: url("{images}/down-{name}.svg"); width: 9px; height: 9px; }
QToolButton::menu-indicator
{
  image: url("{images}/down-{name}.svg");
  width: 8px;
  height: 8px;
  subcontrol-position: right center;
}

QAbstractItemView
{
  background-color: {base};
  alternate-background-color: {alternate};
  border: 1px solid {border};
  border-radius: 6px;
  outline: none;
}
QTableView { gridline-color: {border}; }
QListView, QTreeView { padding: 2px; }
/* The pages of the library */
QToolBox QScrollArea, QToolBox QScrollArea > QWidget, QToolBox QScrollArea > QWidget > QWidget
{
  background: transparent;
  border: none;
}
QTableView::item:selected, QListView::item:selected, QTreeView::item:selected
{
  background-color: {accent};
  color: {accent_text};
}
/* The fields in the rows keep the colour of their text */
QTableView#duplicates_table::item:selected, QTableView#picture_table::item:selected
{
  background-color: {hover};
  color: {text};
}
QListView#songs_list_widget::item, QTreeView#bibles_tree_widget::item { min-height: 24px; }
/* Where the keyboard is, in the lists where only the check boxes count */
QListView#songs_list_widget::item:focus, QTreeView#bibles_tree_widget::item:focus
{
  background-color: {alternate};
  color: {text};
  border: 1px solid {accent};
  border-radius: 4px;
}
QHeaderView { background: transparent; border: none; border-radius: 0; }
QHeaderView::section
{
  background-color: {alternate};
  color: {muted};
  border: none;
  border-right: 1px solid {border};
  border-bottom: 1px solid {border};
  padding: 2px 5px;
}

QCheckBox, QRadioButton { spacing: 7px; }
QCheckBox::indicator, QRadioButton::indicator, QGroupBox::indicator, QAbstractItemView::indicator
{
  width: 14px;
  height: 14px;
  border: 1px solid {strong_border};
  border-radius: 4px;
  background-color: {base};
}
QRadioButton::indicator { border-radius: 7px; }
QCheckBox::indicator:hover, QRadioButton::indicator:hover, QGroupBox::indicator:hover { border-color: {accent}; }
QCheckBox::indicator:checked, QGroupBox::indicator:checked, QAbstractItemView::indicator:checked
{
  background-color: {accent};
  border-color: {accent};
  image: url("{images}/check.svg");
}
QCheckBox::indicator:indeterminate, QAbstractItemView::indicator:indeterminate { background-color: {scroll}; }
QRadioButton::indicator:checked
{
  background-color: {accent_text};
  border: 5px solid {accent};
  border-radius: 7px;
  width: 6px;
  height: 6px;
}
QCheckBox:focus, QRadioButton:focus { color: {link}; }
QCheckBox::indicator:disabled, QRadioButton::indicator:disabled, QGroupBox::indicator:disabled
{
  background-color: {window};
  border-color: {border};
}
QCheckBox::indicator:checked:disabled, QGroupBox::indicator:checked:disabled { background-color: {scroll}; }

QGroupBox
{
  background-color: {alternate};
  border: 1px solid {border};
  border-radius: 8px;
  margin-top: 22px;
  padding-top: 4px;
}
QGroupBox::title
{
  subcontrol-origin: margin;
  subcontrol-position: top left;
  left: 2px;
  padding: 2px 0;
  color: {text};
  font-weight: 600;
}
QTabWidget::pane { border: 1px solid {border}; border-radius: 6px; background-color: {alternate}; top: -1px; }
QTabBar::tab
{
  background: transparent;
  color: {muted};
  border: none;
  border-bottom: 2px solid transparent;
  padding: 6px 12px;
}
QTabBar::tab:hover { color: {text}; }
QTabBar::tab:selected { color: {text}; border-bottom-color: {accent}; }

QScrollBar { background: transparent; border: none; margin: 0; }
QScrollBar:vertical { width: 11px; }
QScrollBar:horizontal { height: 11px; }
QScrollBar::handle { background-color: {scroll}; border-radius: 3px; margin: 2px; }
QScrollBar::handle:vertical { min-height: 28px; }
QScrollBar::handle:horizontal { min-width: 28px; }
QScrollBar::handle:hover { background-color: {strong_border}; }
QScrollBar::add-line, QScrollBar::sub-line { width: 0; height: 0; }
QScrollBar::add-page, QScrollBar::sub-page { background: transparent; }
QAbstractScrollArea::corner { background: transparent; border: none; }
QProgressBar
{
  border: none;
  border-radius: 4px;
  background-color: {border};
  text-align: center;
}
QProgressBar::chunk { background-color: {accent}; border-radius: 4px; }

/* The preview is blue, and what the audience sees is green */
QWidget#preview_panel QLabel#panel_badge, QWidget#live_panel QLabel#panel_badge
{
  border-radius: 5px;
  padding: 3px 10px;
  font-weight: bold;
}
QWidget#preview_panel QLabel#panel_badge { background-color: {accent}; color: {accent_text}; }
QWidget#live_panel QLabel#panel_badge { background-color: {live}; color: {live_text}; }
QLabel#panel_title { font-weight: 600; }
/* Yellow is for what the audience does not see as the user may expect. Everything else is neutral. */
QFrame#edited_bar, QFrame#output_bar, QFrame#hidden_bar { background-color: {notice}; border-radius: 6px; }
QFrame#fit_bar, QFrame#pause_bar, QFrame#show_bar
{ background-color: {base}; border: 1px solid {border}; border-radius: 6px; }
QFrame#toast { background-color: {base}; border: 1px solid {strong_border}; border-radius: 8px; }

QFrame#slide_editor { background-color: {base}; border: none; }
QLabel#slide_editor_hint { color: {muted}; }
QLabel#slide_editor_hint[error="true"] { color: {error}; font-weight: 600; }
"""

PROGRESSBAR_STYLE = """
QProgressBar{
    height: 10px;
}
"""


class UiThemes(Enum):
    """
    An enumeration for themes.
    """
    Automatic = 'automatic'
    DefaultLight = 'light:default'
    DefaultDark = 'dark:default'
    QDarkStyle = 'dark:qdarkstyle'


def is_ui_theme_dark():
    ui_theme_name = Registry().get('settings').value('advanced/ui_theme_name')

    if ui_theme_name is None or ui_theme_name == UiThemes.Automatic:
        return is_system_darkmode()
    else:
        return ui_theme_name.value.startswith('dark:')


def is_ui_theme(ui_theme: UiThemes):
    ui_theme_name = Registry().get('settings').value('advanced/ui_theme_name')
    return ui_theme_name == ui_theme


def init_ui_theme_if_needed(ui_theme_name):
    return not isinstance(ui_theme_name, UiThemes)


def has_ui_theme(ui_theme: UiThemes):
    if ui_theme == UiThemes.QDarkStyle:
        return HAS_DARK_THEME
    return True


IS_SYSTEM_DARKMODE = None


def is_system_darkmode():
    global IS_SYSTEM_DARKMODE

    if IS_SYSTEM_DARKMODE is None:
        try:
            if is_win():
                IS_SYSTEM_DARKMODE = is_windows_darkmode()
            elif is_macosx():
                IS_SYSTEM_DARKMODE = is_macosx_darkmode()
            else:
                IS_SYSTEM_DARKMODE = False
        except Exception:
            IS_SYSTEM_DARKMODE = False

    return IS_SYSTEM_DARKMODE


def is_windows_darkmode():
    """
    Detects if Windows is using dark mode system theme.

    Source: https://github.com/olivierkes/manuskript/blob/731e017e9e0dd7e4062f1af419705c11b2825515/manuskript/main.py
    (GPL3)

    Changes:
        * Allowed palette to be set on any operating system;
        * Split Windows Dark Mode detection to another function.
    """
    theme_settings = QtCore.QSettings('HKEY_CURRENT_USER\\Software\\Microsoft\\Windows\\CurrentVersion\\Themes'
                                      '\\Personalize',
                                      QtCore.QSettings.Format.NativeFormat)
    return theme_settings.value('AppsUseLightTheme') == 0


def is_macosx_darkmode():
    """
    Detects if Mac OS X is using dark mode system theme.

    Source: https://stackoverflow.com/a/65357166 (CC BY-SA 4.0)

    Changes:
        * Using OpenLP formatting rules
        * Handling exceptions
    """
    try:
        command = 'defaults read -g AppleInterfaceStyle'
        process = Popen(command, stdout=PIPE, stderr=PIPE, shell=True)
        stdin = process.communicate()[0]
        return bool(stdin)
    except Exception:
        return False


def set_default_theme(app):
    """
    Setup theme
    """
    if is_ui_theme(UiThemes.QDarkStyle) or is_high_contrast():
        return
    if is_ui_theme_dark():
        set_default_darkmode(app)
    else:
        set_default_lightmode(app)


def is_high_contrast():
    """
    Does the user need the colours of the system, because the contrast is set to high there? The theme can still be
    chosen in the settings.
    """
    if not is_ui_theme(UiThemes.Automatic):
        return False
    try:
        # The hints are deleted when nothing refers to them
        style_hints = QtGui.QGuiApplication.styleHints()
        accessibility_hints = style_hints.accessibility()
        return accessibility_hints.contrastPreference() == QtCore.Qt.ContrastPreference.HighContrast
    except AttributeError:
        # This is new in Qt 6.10
        return False


def get_colors():
    """
    Get the colours of the current theme
    """
    return DARK_COLORS if is_ui_theme_dark() else LIGHT_COLORS


def _set_palette(app, colors):
    """
    Use the same controls on every system, and give them the colours of OpenLP

    :param app: The application
    :param colors: The colours of the theme
    """
    app.setStyle('Fusion')
    palette = QtGui.QPalette()
    roles = QtGui.QPalette.ColorRole
    for role, name in ((roles.Window, 'window'), (roles.WindowText, 'text'), (roles.Base, 'base'),
                       (roles.AlternateBase, 'alternate'), (roles.ToolTipBase, 'base'), (roles.ToolTipText, 'text'),
                       (roles.Text, 'text'), (roles.Button, 'button'), (roles.ButtonText, 'text'),
                       (roles.BrightText, 'accent'), (roles.Link, 'link'), (roles.LinkVisited, 'link'),
                       (roles.Highlight, 'accent'), (roles.HighlightedText, 'accent_text'), (roles.Accent, 'accent'),
                       (roles.PlaceholderText, 'muted'), (roles.Light, 'alternate'), (roles.Midlight, 'hover'),
                       (roles.Mid, 'border'), (roles.Dark, 'strong_border')):
        palette.setColor(role, QtGui.QColor(colors[name]))
    for role in (roles.WindowText, roles.Text, roles.ButtonText, roles.HighlightedText):
        palette.setColor(QtGui.QPalette.ColorGroup.Disabled, role, QtGui.QColor(colors['disabled']))
    # Otherwise the disabled entries of a menu have a shadow, which makes them hard to read
    # Source: https://bugreports.qt.io/browse/QTBUG-10322?focusedCommentId=371060#comment-371060
    palette.setColor(QtGui.QPalette.ColorGroup.Disabled, roles.Light, QtCore.Qt.GlobalColor.transparent)
    app.setPalette(palette)


def set_default_lightmode(app):
    """
    Set up the light theme of OpenLP
    """
    _set_palette(app, LIGHT_COLORS)


def set_default_darkmode(app):
    """
    Set up the dark theme of OpenLP
    """
    _set_palette(app, DARK_COLORS)


def get_alternate_rows_repair_stylesheet(base_color_name):
    return 'QTableWidget, QListWidget, QTreeWidget {alternate-background-color: ' + base_color_name + ';}\n'


def get_application_stylesheet():
    """
    Return the correct application stylesheet based on the current style and operating system

    :return str: The correct stylesheet as a string
    """
    stylesheet = VERSE_BAR_STYLE + CONTROLLER_TOOLBAR_STYLE
    if is_ui_theme(UiThemes.QDarkStyle):
        stylesheet = qdarkstyle.load_stylesheet_pyqt() + stylesheet
    elif not is_high_contrast():
        stylesheet = MODERN_STYLE + stylesheet + LIVE_STYLE
        images_path = AppLocation.get_directory(AppLocation.AppDir) / 'core' / 'ui' / 'images'
        for name, color in {**get_colors(), 'images': images_path.as_posix()}.items():
            stylesheet = stylesheet.replace('{' + name + '}', color)
    if not is_ui_theme(UiThemes.QDarkStyle) and not Registry().get('settings').value('advanced/alternate rows'):
        base_color = QtWidgets.QApplication.palette().color(QtGui.QPalette.ColorGroup.Active,
                                                            QtGui.QPalette.ColorRole.Base)
        stylesheet += get_alternate_rows_repair_stylesheet(base_color.name())
    return stylesheet


def get_library_stylesheet():
    """
    Return the correct stylesheet for the main window

    :return str: The correct stylesheet as a string
    """
    if not is_ui_theme(UiThemes.QDarkStyle):
        return MEDIA_MANAGER_STYLE
    else:
        return ''
