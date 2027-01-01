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
The :mod:`~openlp.core.display.ndidisplay` module contains the output for the livestream: it follows what is live, but
with its own look, and it is sent over the network instead of being shown on a screen.
"""
import copy
import logging
import re

from PySide6 import QtCore, QtGui

from openlp.core.common.enum import ServiceItemType
from openlp.core.common.registry import Registry
from openlp.core.display.screens import ScreenList
from openlp.core.display.window import DisplayWindow
from openlp.core.lib import ndi
from openlp.core.lib.logo import NDI
from openlp.core.lib.theme import VerticalType
from openlp.core.ui import HideMode

log = logging.getLogger(__name__)

ACTIVE_INTERVAL = 40
# When nothing moves the same picture is sent again, for the programs which connect later
IDLE_INTERVAL = 500
# How long after a change something can still move, in milliseconds
ACTIVE_TIME = 3000
MAX_WIDTH = 1920
LINE_HEIGHT = 1.35


class Layout(object):
    """
    Where the text is
    """
    Theme = 'theme'
    LowerThird = 'lower third'


def count_lines(slides):
    """
    Count the lines of the longest slide

    :param slides: The slides as they are given to the display
    """
    return max([len(re.split(r'<br\s*/?>|\n', slide.get('text', '').strip())) for slide in slides], default=1)


def set_lower_third(theme, width, height, lines):
    """
    Move the text to the lower part of the picture, so that it does not cover the people

    :param theme: The theme to change
    :param width: The width of the picture
    :param height: The height of the picture
    :param lines: How many lines the longest slide has
    """
    theme.font_main_override = theme.font_footer_override = True
    theme.font_main_x = theme.font_footer_x = round(width * 0.05)
    theme.font_main_width = theme.font_footer_width = round(width * 0.9)
    theme.font_main_y = round(height * 0.66)
    theme.font_main_height = round(height * 0.24)
    theme.font_footer_y = round(height * 0.91)
    theme.font_footer_height = round(height * 0.06)
    # The size is in points, and a point is 4/3 of a pixel
    theme.font_main_size = min(theme.font_main_size, int(theme.font_main_height / max(lines, 1) / LINE_HEIGHT * 0.75))
    theme.font_footer_size = min(theme.font_footer_size, int(theme.font_footer_height / 2 / LINE_HEIGHT * 0.75))
    theme.display_vertical_align = VerticalType.Middle


class NdiDisplay(DisplayWindow):
    """
    A display which is never shown on this computer
    """
    def __init__(self, config, parent=None, after_loaded_callback=None):
        """
        Create the display with the size of the main screen, as the themes are made for it

        :param config: The settings of this output, from get_outputs
        """
        self.config = config
        super().__init__(parent, can_show_startup_screen=False, after_loaded_callback=after_loaded_callback,
                         window_title='NDI')
        self.is_output = True
        self.error = ''
        self.theme = None
        self.service_item_type = False
        self.lines = 1
        self.image = None
        self.sender = ndi.NdiSender(config['name'])
        self.setAttribute(QtCore.Qt.WidgetAttribute.WA_DontShowOnScreen, True)
        self.setAttribute(QtCore.Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.resize(ScreenList().current.display_geometry.size())
        self.last_change = QtCore.QElapsedTimer()
        self.timer = QtCore.QTimer(self)
        self.timer.timeout.connect(self.send_picture)
        # use log_debug to set up function wrapping before registering functions
        self.log_debug('registering NDI display show/hide functions')
        Registry().register_function('live_display_hide', self.hide_display)
        Registry().register_function('live_display_show', self.show_display)
        self.add_logo(NDI)
        if not config['hide']:
            self.logo.stop_following()
        Registry().register_function('logo_changed', self.on_logo_changed)
        self.show()
        self.has_changed()

    def deregister_display(self):
        """
        Stop sending
        """
        Registry().remove_function('live_display_hide', self.hide_display)
        Registry().remove_function('live_display_show', self.show_display)
        Registry().remove_function('logo_changed', self.on_logo_changed)
        self.timer.stop()
        try:
            self.sender.close()
        except Exception:
            self.log_exception('Unable to close the NDI output')
        super().deregister_display()

    def on_logo_changed(self):
        """
        Send the other logo
        """
        self.logo.load()
        self.has_changed()

    def has_changed(self):
        """
        Something will move for a while
        """
        self.last_change.start()
        self.timer.start(ACTIVE_INTERVAL)

    def run_in_display(self, action, *args, **kwargs):
        """
        Every change of the page passes here
        """
        self.has_changed()
        return super().run_in_display(action, *args, **kwargs)

    def send_picture(self):
        """
        Send what is in the page
        """
        is_active = self.last_change.elapsed() < ACTIVE_TIME
        if not is_active:
            self.timer.setInterval(IDLE_INTERVAL)
        try:
            if is_active or self.image is None:
                self.image = self.grab_picture()
            self.sender.send(self.image)
            self.error = ''
        except Exception as error:
            if not self.error:
                self.log_exception('Unable to send the NDI output')
            self.error = str(error)

    def grab_picture(self):
        """
        Get the picture with its transparency
        """
        size = self.size()
        # The slides are made for the screen, so they are only made larger or smaller, and nothing is cut
        wanted = QtCore.QSize(*map(int, self.config['size'].split('x'))) if self.config.get('size') else None
        if wanted:
            size.scale(wanted, QtCore.Qt.AspectRatioMode.KeepAspectRatio)
        elif size.width() > MAX_WIDTH:
            size.scale(MAX_WIDTH, MAX_WIDTH, QtCore.Qt.AspectRatioMode.KeepAspectRatio)
        # NDI needs an even size
        size = QtCore.QSize(size.width() // 2 * 2, size.height() // 2 * 2)
        pixmap = QtGui.QPixmap(self.size() * self.devicePixelRatio())
        pixmap.setDevicePixelRatio(self.devicePixelRatio())
        pixmap.fill(QtCore.Qt.GlobalColor.transparent)
        self.render(pixmap, QtCore.QPoint(), QtGui.QRegion(), self.RenderFlag.DrawChildren)
        image = pixmap.toImage()
        image.setDevicePixelRatio(1)
        if image.size() != size:
            image = image.scaled(size, QtCore.Qt.AspectRatioMode.IgnoreAspectRatio,
                                 QtCore.Qt.TransformationMode.SmoothTransformation)
        if wanted and size != wanted:
            whole = QtGui.QImage(wanted, QtGui.QImage.Format.Format_ARGB32_Premultiplied)
            whole.fill(QtCore.Qt.GlobalColor.transparent if self.config['transparent'] else QtCore.Qt.GlobalColor.black)
            painter = QtGui.QPainter(whole)
            painter.drawImage((wanted.width() - size.width()) // 2, (wanted.height() - size.height()) // 2, image)
            painter.end()
            image = whole
        return image

    def set_theme(self, theme, is_sync=False, service_item_type=False):
        """
        Use the look of the livestream instead of the one of the screen
        """
        self.theme = theme
        self.service_item_type = service_item_type
        self.apply_theme(is_sync)

    def apply_theme(self, is_sync=False):
        """
        Send the theme to the page
        """
        theme = self.theme
        name = self.config['theme']
        # An output has no Bible theme when it was not made from the settings
        if self.config.get('has_bible_style') and \
                getattr(Registry().get('live_controller').service_item, 'name', None) == 'bibles':
            name = self.config['bible_theme']
        theme_manager = Registry().get('theme_manager')
        if name and theme_manager and name in theme_manager.get_theme_names():
            theme = theme_manager.get_theme_data(name)
        theme = copy.deepcopy(theme)
        # Moving backgrounds are played by another window, which is not here
        if self.config['transparent'] or theme.background_type in ('video', 'stream', 'live'):
            theme.background_type = 'transparent'
        if self.config['kind'] == Layout.LowerThird and \
                self.service_item_type == ServiceItemType.Text:
            set_lower_third(theme, self.width(), self.height(), self.lines)
        elif self.config['kind'] != Layout.LowerThird:
            # The slides are made for a text which is divided like on the screen
            self._add_text_parts(theme)
        if self.config.get('shadow') is False:
            theme.font_main_shadow = False
        theme.font_main_name = self._fix_font_name(theme.font_main_name)
        theme.font_footer_name = self._fix_font_name(theme.font_footer_name)
        self.run_in_display('setTheme', raw_parameters=theme.export_theme(is_js=True), is_sync=is_sync)

    def load_verses(self, verses, is_sync=False):
        """
        Set the text. The size of the lower third depends on it.
        """
        self.lines = count_lines(verses)
        if self.theme and self.config['kind'] == Layout.LowerThird:
            self.apply_theme()
            # The sizes of the slides are the ones for the whole screen
            verses = [{key: value for key, value in verse.items() if key != 'size'} for verse in verses]
        super().load_verses(verses, is_sync)

    def show_display(self):
        """
        Show the text again
        """
        self.run_in_display('show')
        self.hide_mode = None

    def hide_display(self, mode=HideMode.Screen):
        """
        Hide the text together with the screen, if the user wants it. The camera stays visible behind it.
        """
        if not self.config['hide']:
            return
        if mode == HideMode.Theme:
            self.run_in_display('toTheme')
        elif self.config['transparent'] or mode == HideMode.Screen:
            self.run_in_display('toTransparent')
        else:
            self.run_in_display('toBlack')
        self.hide_mode = mode

    def raise_(self):
        """
        This is never in front of anything
        """
