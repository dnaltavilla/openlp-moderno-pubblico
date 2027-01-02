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
The :mod:`~openlp.core.display.window` module contains the display window
"""
import json
import logging
import os
import copy
import re

from PySide6 import QtCore, QtWebChannel, QtWidgets

from openlp.core.common.enum import ServiceItemType
from openlp.core.common.i18n import translate
from openlp.core.common.mixins import LogMixin, RegistryProperties
from openlp.core.common.path import path_to_str
from openlp.core.common.platform import is_win, is_macosx
from openlp.core.common.registry import Registry
from openlp.core.common.utils import wait_for
from openlp.core.display.screens import ScreenList, has_audience_screen
from openlp.core.lib.fonts import get_available_font
from openlp.core.lib.textblocks import get_screen_blocks
from openlp.core.lib.videostill import get_video_still, request_video_still
from openlp.core.lib.logo import PROJECTOR
from openlp.core.ui import HideMode


FONT_FOUNDRY = re.compile(r'(.*?) \[(.*?)\]')
TRANSITION_END_EVENT_NAME = 'transparent_transition_end'
log = logging.getLogger(__name__)
# From AppKit: one more than NSStatusWindowLevel, where the icons of the menu bar are
ABOVE_MENU_BAR = 26
# CanJoinAllSpaces, Stationary and FullScreenAuxiliary: the audience sees the window whatever the operator does with the
# other ones
IN_EVERY_SPACE = 1 | 16 | 256


def raise_above_menu_bar(widget):
    """
    Let a window of macOS cover the whole screen without the full screen mode of the system

    :param widget: The window, which is already visible
    """
    try:
        import objc
        window = objc.objc_object(c_void_p=int(widget.winId())).window()
        window.setLevel_(ABOVE_MENU_BAR)
        window.setCollectionBehavior_(IN_EVERY_SPACE)
    except Exception:
        log.exception('The menu bar stays visible')


class DisplayWatcher(QtCore.QObject):
    """
    This facilitates communication from the Display object in the browser back to the Python
    """
    initialised = QtCore.Signal(bool)

    def __init__(self, parent, window_title=None):
        super().__init__()
        self._display_window = parent
        self._transient_dispatch_events = {}
        self._permanent_dispatch_events = {}
        self._event_counter = 0
        self._window_title = window_title

    @QtCore.Slot(result=str)
    def getWindowTitle(self):
        return self._window_title

    @QtCore.Slot(bool)
    def setInitialised(self, is_initialised):
        """
        This method is called from the JS in the browser to set the _is_initialised attribute
        """
        log.info('Display is initialised: {init}'.format(init=is_initialised))
        self.initialised.emit(is_initialised)

    @QtCore.Slot()
    def pleaseRepaint(self):
        """
        Called from the js in the webengine view when it's requesting a repaint by Qt
        """
        self._display_window.webview.update()

    @QtCore.Slot(str, QtCore.QJsonValue)
    def dispatchEvent(self, event_name: str, event_data: QtCore.QJsonValue):
        """
        Called from the js in the webengine view for event dispatches
        """
        transient_dispatch_events = self._transient_dispatch_events
        permanent_dispatch_events = self._permanent_dispatch_events
        if event_name in transient_dispatch_events:
            event = transient_dispatch_events[event_name]
            del transient_dispatch_events[event_name]
            event(event_data)
        if event_name in permanent_dispatch_events:
            permanent_dispatch_events[event_name](event_data)

    def register_event_listener(self, event_name, callback, transient=True):
        """
        Register an event listener from webengine view
        :param event_name: Event name
        :param callback: Callback listener when event happens
        :param transient: If the event listener should be unregistered after being run
        """
        if transient:
            events = self._transient_dispatch_events
        else:
            events = self._permanent_dispatch_events

        events[event_name] = callback

    def unregister_event_listener(self, event_name, transient=True):
        """
        Unregisters an event listener from webengine view
        :param event_name: Event name
        :param transient: If the event listener was registered as transient
        """
        if transient:
            events = self._transient_dispatch_events
        else:
            events = self._permanent_dispatch_events

        if event_name in events:
            del events[event_name]

    def get_unique_event_name(self):
        """
        Generates an unique event name
        :returns: Unique event name
        """
        event_count = self._event_counter
        self._event_counter += 1
        return 'event_' + str(event_count)


class DisplayWindow(QtWidgets.QWidget, RegistryProperties, LogMixin):
    """
    This is a window to show the output
    """
    # Whether the text is divided in the parts which the user has chosen for the screen
    has_text_parts = True

    def __init__(self, parent=None, screen=None, can_show_startup_screen=True, start_hidden=False,
                 after_loaded_callback=None, window_title=None):
        """
        Create the display window
        """
        super(DisplayWindow, self).__init__(parent)
        self.after_loaded_callback = after_loaded_callback
        # Gather all flags for the display window
        flags = QtCore.Qt.WindowType.FramelessWindowHint | QtCore.Qt.WindowType.Tool |\
            QtCore.Qt.WindowType.WindowStaysOnTopHint
        if self.settings.value('advanced/x11 bypass wm'):
            flags |= QtCore.Qt.WindowType.X11BypassWindowManagerHint
        else:
            # This helps the window not being hidden by KDE's "Hide utility windows for inactive applications" option
            self.setAttribute(QtCore.Qt.WidgetAttribute.WA_X11NetWmWindowTypeDialog)
        if is_macosx():
            self.setAttribute(QtCore.Qt.WidgetAttribute.WA_MacAlwaysShowToolWindow, True)
        self._is_initialised = False
        # Whether the page was asked to get ready, and what depends on it was not done yet
        self._is_loading = False
        # What was asked before the page was ready. It is None as soon as the page can be asked at once.
        self._waiting_scripts = []
        self._is_manual_close = False
        self._can_show_startup_screen = can_show_startup_screen
        self._fbo = None
        self.window_title = window_title
        self.setWindowTitle(translate('OpenLP.DisplayWindow', 'Display Window'))
        self.setWindowFlags(flags)
        self.setAttribute(QtCore.Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAutoFillBackground(True)
        self.setAttribute(QtCore.Qt.WidgetAttribute.WA_DeleteOnClose)
        self.layout = QtWidgets.QVBoxLayout(self)
        self.layout.setContentsMargins(0, 0, 0, 0)
        self.webview = self.init_webengine()
        self.webview.setAttribute(QtCore.Qt.WidgetAttribute.WA_TranslucentBackground)
        self.webview.page().setBackgroundColor(QtCore.Qt.GlobalColor.transparent)
        self.webview.display_clicked = self.disable_display
        self.layout.addWidget(self.webview)
        self.webview.loadFinished.connect(self.after_loaded)
        self.channel = QtWebChannel.QWebChannel(self)
        if not window_title and screen and screen.is_display:
            window_title = 'Display Window'
        self.display_watcher = DisplayWatcher(self, window_title)
        self.channel.registerObject('displayWatcher', self.display_watcher)
        self.webview.page().setWebChannel(self.channel)
        self.display_watcher.initialised.connect(self.on_initialised)
        self.display_watcher.register_event_listener("runJavascriptCallback", self.handle_javascript_result, False)
        self.openlp_splash_screen_path = 'openlp://display/openlp-splash-screen.png'
        # Using custom display if provided
        if Registry().has('display_custom_url') and Registry().get('display_custom_url') is not None:
            display_custom_url = Registry().get('display_custom_url')
            self.display_path = display_custom_url + '/display.html'
            self.checkerboard_path = display_custom_url + '/checkerboard.png'
            qUrl = QtCore.QUrl(display_custom_url)
        else:
            self.display_path = 'openlp://display/display.html'
            self.checkerboard_path = 'openlp://display/checkerboard.png'
            qUrl = QtCore.QUrl(self.display_path)
        self.set_url(qUrl)
        self.is_display = False
        self.current_theme = None
        # Whether it is sent somewhere without being on a screen
        self.is_output = False
        # Whether it is only drawn for the page which shows it to another computer
        self.is_unseen = False
        self.scale = 1
        self.hide_mode = None
        self.logo = None
        self.__script_done = True
        self.__script_result = []
        if screen and screen.is_display:
            # use log_debug to set up function wrapping before registering functions
            self.log_debug('registering live display show/hide functions')
            Registry().register_function('live_display_hide', self.hide_display)
            Registry().register_function('live_display_show', self.show_display)
            self.update_from_screen(screen)
            self.is_display = True
            self.add_logo(PROJECTOR)
            # Only make visible on single monitor setup if setting enabled.
            if not start_hidden and self.can_be_on_screen():
                self.auto_show(screen.custom_geometry is not None)

    def closeEvent(self, event):
        """
        Override the closeEvent method to prevent the window from being closed by the user
        """
        if not self._is_manual_close:
            event.ignore()

    def add_logo(self, name):
        """
        Show the logo which the user has chosen over the page, and over the video below the page

        :param name: Whose logo it is
        """
        # The widgets need the settings, which need the displays
        from openlp.core.widgets.logo import LogoOverlay
        self.logo = LogoOverlay(self, name)
        self.logo.follow()

    def resizeEvent(self, event):
        """
        The place of the logo depends on the size
        """
        super().resizeEvent(event)
        if getattr(self, 'logo', None):
            self.logo.update_place()

    def init_webengine(self):
        # Need to import this inline to get around a QtWebEngine issue
        from openlp.core.display.webengine import WebEngineView, WebViewSchemes, OpenLPScheme, OpenLPLibraryScheme
        webview = WebEngineView(self)
        profile = webview.page().profile()
        WebViewSchemes().get_scheme(OpenLPScheme.scheme_name).init_handler(profile)
        WebViewSchemes().get_scheme(OpenLPLibraryScheme.scheme_name).init_handler(profile)

        return webview

    def _fix_font_name(self, font_name):
        """
        Do some font machinations to see if we can fix the font name
        """
        # Some fonts on Windows that end in "Bold" are made into a base font that is bold
        if is_win() and font_name.endswith(' Bold'):
            font_name = font_name.split(' Bold')[0]
        # Some fonts may have the Foundry name in their name. Remove the foundry name
        match = FONT_FOUNDRY.match(font_name)
        if match:
            font_name = match.group(1)
        return get_available_font(font_name)

    def deregister_display(self):
        """
        De-register this displays callbacks in the registry to be able to remove it
        """
        if self.logo:
            self.logo.stop_following()
        if self.is_display:
            Registry().remove_function('live_display_hide', self.hide_display)
            Registry().remove_function('live_display_show', self.show_display)
        self._is_manual_close = True

    @property
    def is_initialised(self):
        return self._is_initialised

    def on_initialised(self, is_initialised):
        """
        Update the initialised status
        """
        self._is_initialised = is_initialised
        # Not at once: the browser is still telling it, and nobody may ask it something and wait for the answer now
        QtCore.QTimer.singleShot(0, self, self.after_initialised)

    def update_from_screen(self, screen):
        """
        Update the number and the geometry from the screen.

        :param Screen screen: A `~openlp.core.display.screens.Screen` instance
        """
        self.setGeometry(screen.display_geometry)
        self.screen_number = screen.number

    def auto_show(self, has_custom_geometry: bool):
        """
        Displays the window using the fullscreen function if using the whole screen (allows drawing over system UI)

        :param bool has_custom_geometry: Whether the display a custom geometry
        """

        if has_custom_geometry or is_macosx():
            # On macOS a window in full screen mode has a space of its own, which stays there, black, when the window is
            # hidden. The window covers the screen without it, see showEvent.
            self.show()
        else:
            self.showFullScreen()

    def showEvent(self, event):
        """
        On macOS the window has to be above the menu bar and the Dock, as the geometry alone leaves them visible
        """
        super().showEvent(event)
        if self.is_display and is_macosx() and not self.is_unseen:
            raise_above_menu_bar(self)

    def set_background_image(self, image_path):
        image_uri = image_path.as_uri()
        self.run_in_display('setBackgroundImage', image_uri)

    def set_single_image(self, bg_color, image_path):
        """
        :param str bg_color: Background color
        :param Path image_path: Path to the image
        """
        image_uri = image_path.as_uri()
        self.run_in_display('setFullscreenImage', bg_color, image_uri)

    def set_single_image_data(self, bg_color, image_data):
        self.run_in_display('setFullscreenImageFromData', bg_color, image_data)

    def set_startup_screen(self):
        bg_color = self.settings.value('core/logo background color')
        image = self.settings.value('core/logo file')
        if path_to_str(image).startswith(':'):
            image_uri = self.openlp_splash_screen_path
        else:
            try:
                image_uri = image.as_uri().replace('file://', 'openlp-library://local-file/')
            except Exception:
                image_uri = ''
        # if set to hide logo on startup, do not send the logo
        if self.settings.value('core/logo hide on startup'):
            image_uri = ''
        self.run_in_display('setStartupSplashScreen', bg_color, image_uri)

    def set_url(self, url):
        """
        Set the URL of the webview

        :param QtCore.QUrl | str url: The URL to set
        """
        if not isinstance(url, QtCore.QUrl):
            url = QtCore.QUrl(url)
        self.webview.setUrl(url)

    def set_html(self, html):
        """
        Set the html
        """
        self.webview.setHtml(html)

    def after_loaded(self):
        """
        Initialise the page, which has been loaded. The answer must not be waited for here: the browser is still busy
        with telling that the page is loaded, and on a Mac the answer only comes after that.
        """
        item_transitions = self.settings.value('themes/item transitions')
        hide_mouse = (self.settings.value('advanced/hide mouse') and self.is_display)
        slide_numbers_in_footer = self.settings.value('advanced/slide numbers in footer')
        self._is_loading = True
        self.run_in_display('init', {
                            'isDisplay': self.is_display or self.is_output,
                            'doItemTransitions': item_transitions,
                            'slideNumbersInFooter': slide_numbers_in_footer,
                            'hideMouse': hide_mouse,
                            'displayTitle': self.window_title
                            })

    def after_initialised(self):
        """
        Do what had to wait for the page. The page can tell more than once that it is ready, and the logo of the start
        must not cover what is shown in the meantime.
        """
        if not self._is_loading:
            return
        self._is_loading = False
        waiting_scripts, self._waiting_scripts = self._waiting_scripts or [], None
        if self.scale != 1:
            self.set_scale(self.scale)
        if self._can_show_startup_screen:
            self.set_startup_screen()
        # After the logo of the start, which would cover them
        for script in waiting_scripts:
            self._run_javascript(script)
        if self.after_loaded_callback:
            self.after_loaded_callback()

    def run_in_display(self, action, *parameters, raw_parameters=None, is_sync=False, return_event_name=None):
        """
        Ask the page to do something. A page which is still loading would lose it, so that it is done when it is ready.

        :param action: The function of the page
        :param parameters: Its parameters
        :param raw_parameters: Its parameters, when they are JavaScript already
        :param is_sync: Wait for the answer
        :param return_event_name: The event which tells that it is done
        :return: The answer, only with is_sync
        """
        if parameters:
            raw_parameters = ', '.join(json.dumps(parameter) for parameter in parameters)
        script = f"requestActionAsync('{action}', '{return_event_name}'" if return_event_name else \
            f"{'requestActionNow' if is_sync else 'requestAction'}('{action}'"
        script = f'{script}, {raw_parameters})' if raw_parameters else f'{script})'
        if self._waiting_scripts is not None and action != 'init':
            if not is_sync:
                self._waiting_scripts.append(script)
                return None
            wait_for(lambda: self._waiting_scripts is None)
        return self._run_javascript(script, is_sync)

    def _run_javascript(self, script, is_sync=False):
        """
        Run some Javascript in the WebView

        :param script: The script to run, a string
        :param is_sync: Run the script synchronously. Defaults to False
        """
        log.debug((script[:80] + '..') if len(script) > 80 else script)
        # Wait for previous scripts to finish
        wait_for(lambda: self.__script_done)
        if is_sync:
            self.__script_done = False
            # Something else may ask the page while this waits, so everybody has a place for the own answer
            self.__script_result = result = []
            self.webview.page().runJavaScript(
                "window.displayWatcher.dispatchEvent(\"runJavascriptCallback\", " + script + ")")
            # Wait for script to finish
            if not wait_for(lambda: self.__script_done):
                self.__script_done = True
            return result[0] if result else None
        else:
            self.webview.page().runJavaScript(script)
        self.raise_()

    @QtCore.Slot()
    def handle_javascript_result(self, result):
        """
        Handle the result from the asynchronous call
        """
        # PySide6 wraps the result, and the wrapper is always true: a text which does not fit would seem to fit
        self.__script_result.append(result.toVariant() if isinstance(result, QtCore.QJsonValue) else result)
        self.__script_done = True

    def go_to_slide(self, verse):
        """
        Go to a particular slide.

        :param str verse: The verse to go to, e.g. "V1" for songs, or just "0" for other types
        """
        self.run_in_display('goToSlide', verse)

    def set_zoom(self, area):
        """
        Show a part of the pictures bigger

        :param area: The left and the top edge from 0 to 1, and how much bigger, or None for the normal size
        """
        self.run_in_display('setZoom', area)

    def load_verses(self, verses, is_sync=False):
        """
        Set verses in the display
        """
        self.run_in_display('setTextSlides', verses, is_sync=is_sync)

    def load_images(self, images):
        """
        Set images in the display
        """
        imagesr = copy.deepcopy(images)
        for image in imagesr:
            image['path'] = image['path'].as_uri()
            # Not all images has a dedicated thumbnail (such as images loaded from old or local servicefiles),
            # in that case reuse the image
            if image.get('thumbnail', None):
                image['thumbnail'] = image['thumbnail'].as_uri()
            else:
                image['thumbnail'] = image['path']
        self.run_in_display('setImageSlides', imagesr)

    def save_screenshot(self, fname=None):
        """
        Save a screenshot, either returning it or saving it to file
        """
        pixmap = self.grab()
        if fname:
            ext = os.path.splitext(fname)[-1][1:]
            pixmap.save(fname, ext)
        else:
            return pixmap

    def _add_text_parts(self, theme):
        """
        Tell the page how to divide the text, if the user wants it

        :param theme: The copy of the theme for the page
        """
        text_blocks = get_screen_blocks(self.settings) if self.has_text_parts else None
        if text_blocks:
            theme.text_blocks = text_blocks

    def set_theme(self, theme, is_sync=False, service_item_type=False):
        """
        Set the theme of the display
        """
        theme_copy = copy.deepcopy(theme)
        if self.is_display:
            if service_item_type == ServiceItemType.Text:
                if theme.background_type == 'video' or theme.background_type == 'stream':
                    theme_copy.background_type = 'transparent'
        else:
            # If preview Display with media background we just show the background color, no media
            if theme.background_type == 'stream' or theme.background_type == 'video':
                theme_copy.background_type = 'solid'
                theme_copy.background_start_color = theme.background_border_color
                theme_copy.background_end_color = theme.background_border_color
                theme_copy.background_main_color = theme.background_border_color
                theme_copy.background_footer_color = theme.background_border_color
                theme_copy.background_color = theme.background_border_color
                still_path = get_video_still(theme.background_filename) if theme.background_type == 'video' else None
                if still_path:
                    theme_copy.background_type = 'image'
                    theme_copy.background_filename = still_path
                elif theme.background_type == 'video':
                    request_video_still(theme.background_filename,
                                        lambda: self._on_video_still(theme, service_item_type))
            # If preview Display for media so we need to display black box.
            elif service_item_type == ServiceItemType.Command or theme.background_type == 'live':
                theme_copy.background_type = 'solid'
                theme_copy.background_start_color = '#590909'
                theme_copy.background_end_color = '#590909'
                theme_copy.background_main_color = '#090909'
                theme_copy.background_footer_color = '#090909'
        # Do some font-checking, see https://gitlab.com/openlp/openlp/-/issues/39
        theme_copy.font_main_name = self._fix_font_name(theme.font_main_name)
        theme_copy.font_footer_name = self._fix_font_name(theme.font_footer_name)
        if service_item_type in (False, ServiceItemType.Text):
            self._add_text_parts(theme_copy)
        exported_theme = theme_copy.export_theme(is_js=True)
        self.exported_theme = exported_theme
        self.current_theme = theme
        self.run_in_display('setTheme', raw_parameters=exported_theme, is_sync=is_sync)

    def _on_video_still(self, theme, service_item_type):
        """
        There is a picture of the video of a theme now

        :param theme: The theme
        :param service_item_type: The type of the item it was set for
        """
        if self.current_theme is theme:
            self.set_theme(theme, service_item_type=service_item_type)
            self.reload_theme()

    def reload_theme(self):
        """
        Applies the set theme
        DO NOT use this when changing slides. Only use this if you need to force an update
        to the current visible slides.
        """
        self.run_in_display('resetTheme')

    def get_video_types(self):
        """
        Get the types of videos playable by the embedded media player
        """
        return self.run_in_display('getVideoTypes', is_sync=True)

    def can_be_on_screen(self):
        """
        With only one monitor it would cover OpenLP, so the user has to want it
        """
        return has_audience_screen(self.settings)

    def update_output(self):
        """
        The user has switched the output to the projector on or off. The page goes on with what is live, so that it only
        has to be shown.
        """
        self.display_watcher.unregister_event_listener(TRANSITION_END_EVENT_NAME)
        if not self.can_be_on_screen():
            if not self.is_unseen:
                self.hide()
            return
        self.set_unseen(False)
        if self.isHidden() and self.hide_mode != HideMode.Screen:
            self.auto_show(ScreenList().current.custom_geometry is not None)

    def set_unseen(self, is_unseen, hide_mode=None):
        """
        Draw what the audience would see, although there is no screen for it. A page which is not visible is not drawn
        by the browser, so nobody could look at it from another computer.

        :param is_unseen: Whether somebody wants to see it
        :param hide_mode: How it is hidden now
        """
        if is_unseen == self.is_unseen or is_unseen and (self.can_be_on_screen() or not self.isHidden()):
            return
        if is_unseen:
            self.is_unseen = True
            self.setAttribute(QtCore.Qt.WidgetAttribute.WA_DontShowOnScreen, True)
            self.setAttribute(QtCore.Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
            self.show()
            if hide_mode is not None:
                self.hide_display(hide_mode)
            elif self.hide_mode is not None:
                self.show_display()
        else:
            self.hide()
            self.is_unseen = False
            self.setAttribute(QtCore.Qt.WidgetAttribute.WA_DontShowOnScreen, False)
            self.setAttribute(QtCore.Qt.WidgetAttribute.WA_ShowWithoutActivating, False)

    def show_display(self):
        """
        Show the display
        """
        if self.logo:
            self.logo.on_show()
        if self.is_display:
            # Only make visible on single monitor setup if setting enabled.
            if not self.can_be_on_screen() and not self.is_unseen:
                if not self.settings.value('core/projector output'):
                    # It is ready when the output is switched on again
                    self.run_in_display('show')
                    self.hide_mode = None
                return
        # Aborting setVisible(False) call in case the display modes are changed quickly
        self.display_watcher.unregister_event_listener(TRANSITION_END_EVENT_NAME)
        if self.isHidden():
            self.setVisible(True)
        self.run_in_display('show')
        self.hide_mode = None

    def hide_display(self, mode=HideMode.Screen):
        """
        Hide the display by making all layers transparent Store the images so they can be replaced when required

        :param mode: How the screen is to be hidden
        """
        log.debug('hide_display mode = {mode:d}'.format(mode=mode))
        if self.logo:
            self.logo.on_hide(mode)
        if self.is_display:
            # Only make visible on single monitor setup if setting enabled.
            if not self.can_be_on_screen() and not self.is_unseen:
                if not self.settings.value('core/projector output'):
                    self.run_in_display({HideMode.Blank: 'toBlack', HideMode.Theme: 'toTheme'}.get(
                        mode, 'toTransparent'))
                    self.hide_mode = mode
                return
        # Aborting setVisible(False) call in case the display modes are changed quickly
        self.display_watcher.unregister_event_listener(TRANSITION_END_EVENT_NAME)
        # Update display to the selected mode
        if mode != HideMode.Screen:
            if self.isHidden():
                self.setVisible(True)
        if mode == HideMode.Screen:
            if self.settings.value('advanced/disable transparent display') and not self.is_unseen:
                # Hide window only after all webview CSS ransitions are done
                self.display_watcher.register_event_listener(TRANSITION_END_EVENT_NAME,
                                                             lambda _: self.setVisible(False))
                self.run_in_display('toTransparent', return_event_name=TRANSITION_END_EVENT_NAME)
            else:
                self.run_in_display('toTransparent')
        elif mode == HideMode.Blank:
            self.run_in_display('toBlack')
        elif mode == HideMode.Theme:
            self.run_in_display('toTheme')
        self.hide_mode = mode

    def disable_display(self):
        """
        Removes the display if showing desktop
        This allows users to click though the screen even if the screen is only transparent
        """
        if self.is_display and self.hide_mode == HideMode.Screen and not self.is_unseen:
            self.setVisible(False)

    def finish_with_current_item(self):
        """
        This is called whenever the song/image display is followed by eg a presentation or video which
        has its own display.
        This function ensures that the current item won't flash momentarily when the webengineview
        is displayed for a subsequent song or image.
        """
        self.run_in_display('finishWithCurrentItem', is_sync=True)
        self.webview.update()

    def set_scale(self, scale):
        """
        Set the HTML scale
        """
        self.scale = scale
        # Only scale if initialised (scale run again once initialised)
        if self._is_initialised:
            self.run_in_display('setScale', scale * 100)

    def alert(self, text, settings):
        """
        Set an alert
        """
        self.run_in_display('alert', raw_parameters=f'"{text}", {settings}')

    @QtCore.Slot(result='QPixmap')
    def _grab_screenshot_safe_signal(self):
        return self.save_screenshot()

    def grab_screenshot_safe(self):
        # Using internal Qt's messaging/event system to invoke the function.
        return QtCore.QMetaObject.invokeMethod(self, '_grab_screenshot_safe_signal',
                                               QtCore.Qt.ConnectionType.AutoConnection,
                                               QtCore.Q_RETURN_ARG('QPixmap'))
