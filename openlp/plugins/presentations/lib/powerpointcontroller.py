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
This module is for controlling powerpoint. PPT API documentation:
`http://msdn.microsoft.com/en-us/library/aa269321(office.10).aspx`_
2010: https://msdn.microsoft.com/en-us/library/office/ff743835%28v=office.14%29.aspx
2013: https://msdn.microsoft.com/en-us/library/office/ff743835.aspx
"""
import json
import logging
import os
import re
import threading
import time
import zipfile

from PySide6 import QtCore

from openlp.core.common import trace_error_handler
from openlp.core.common.i18n import UiStrings
from openlp.core.common.platform import is_win
from openlp.core.common.registry import Registry
from openlp.core.display.screens import ScreenList, get_control_screen, has_audience_screen
from openlp.core.lib import presenter
from openlp.core.lib.ui import show_error_beside, translate
from openlp.core.lib.windowpicture import get_window_picture
from openlp.plugins.presentations.lib.presentationcontroller import PresentationController, PresentationDocument


if is_win():
    from win32com.client import Dispatch
    import win32con
    import win32gui
    import win32api
    import pythoncom
    import pywintypes
    import winreg
    import ctypes
    from openlp.plugins.presentations.lib import comfilter

log = logging.getLogger(__name__)


def forget_origin(record):
    """
    Python wants to write "Did you mean ...?" after an AttributeError, and asks for all the names of the object. When
    PowerPoint is busy it waits for every one of them, which can take many seconds. Without the name it does not ask.

    :param record: What is logged
    """
    error = record.exc_info[1] if record.exc_info else None
    while error is not None:
        if isinstance(error, AttributeError):
            error.name = error.obj = None
        error = error.__cause__ or error.__context__
    return True


log.addFilter(forget_origin)


# msoAutomationSecurityForceDisable
MACROS_OFF = 3
# The codes for something which is not there any more, for example because the slide show was closed with Esc
GONE_ERRORS = (-2147188160, -2147188720)
# What Windows calls the window of a slide show which fills the screen. It is the same in every language.
SHOW_CLASS = 'screenClass'
# The window when it does not fill the screen, and the part of it where the slide is
FRAME_CLASS = 'PPTFrameClass'
SLIDE_CLASS = 'MDIClient'
# msoMedia and msoPlaceholder
SHAPE_MEDIA = 16
SHAPE_PLACEHOLDER = 14
# ppMediaTypeSound
MEDIA_SOUND = 2
# PpPlayerState
PLAYER_PLAYING = 0
PLAYER_PAUSED = 1
# The states of a slide show
RUNNING = 1
PAUSED = 2
# How large its window is with only one screen, as a part of the screen
SMALL_WINDOW = .45
# How long it takes until the window of the slide show is searched again, in seconds
SEARCH_TIME = 1
# How long the number of the slide is known without asking for it, in seconds
NUMBER_TIME = 5
# What PowerPoint says instead of a number after the last animation (msoClickStateAfterAllAnimations)
AFTER_ALL_CLICKS = -2
# How far a video jumps, in milliseconds
SKIP_TIME = 10000


def is_busy(error):
    """
    Is PowerPoint only busy, for example because it starts a video?
    """
    return is_win() and comfilter.is_busy(error)


def is_only_screen():
    """
    Are the slide show and the windows of the user on the same screen? This is also so without the projector.
    """
    settings = Registry().get('settings')
    return len(ScreenList()) == 1 or bool(settings) and not settings.value('core/projector output')


def is_gone(error):
    """
    Has the slide show been closed?
    """
    info = getattr(error, 'excepinfo', None)
    return bool(info) and len(info) > 5 and info[5] in GONE_ERRORS


def may_have_media(path):
    """
    Find out quickly if there could be videos or sounds in a file. Old files can not be read, so they could have some.
    """
    try:
        with zipfile.ZipFile(path) as file:
            return any(re.search(rb'relationships/(video|audio|media)"', file.read(name))
                       for name in file.namelist()
                       if name.startswith('ppt/slides/_rels/'))
    except (OSError, zipfile.BadZipFile):
        return True


def is_program_installed(name):
    """
    Find out if a program which other programs can control is on this computer, without starting it

    :param str name: The name by which it is known, for example "PowerPoint.Application"
    """
    try:
        class_id = str(pywintypes.IID(name))
        # A program of 32 bits is registered in another place
        for view in (winreg.KEY_WOW64_64KEY, winreg.KEY_WOW64_32KEY):
            for server in ('LocalServer32', 'LocalServer'):
                try:
                    with winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, f'CLSID\\{class_id}\\{server}', 0,
                                        winreg.KEY_READ | view) as key:
                        command = winreg.QueryValueEx(key, '')[0].strip()
                except OSError:
                    continue
                # What is left behind when it was removed does not count
                command = os.path.expandvars(command)
                path = command[1:].split('"')[0] if command.startswith('"') else \
                    re.split(r'(?<=\.exe)\b', command, maxsplit=1, flags=re.IGNORECASE)[0]
                if path and os.path.exists(path):
                    return True
    except pywintypes.com_error:
        log.debug('%s is not installed', name)
    return False


def _get_position(view):
    """
    Get where a slide show is

    :param view: The view of the slide show
    :return: The slide and how many of its animations were started, or None when it is not on a slide
    """
    try:
        return view.Slide.SlideIndex, view.GetClickIndex()
    except (AttributeError, pywintypes.com_error):
        return None


def press(view, move):
    """
    Go on or back by one step. While a transition or an animation runs, PowerPoint only finishes it. The user has
    pressed the key to see the next step, so it is told once more.

    :param view: The view of the slide show
    :param move: Its function "Next" or "Previous"
    """
    position = _get_position(view)
    move()
    if position is not None and _get_position(view) == position:
        move()


class PowerpointController(PresentationController):
    """
    Class to control interactions with PowerPoint Presentations. It creates the runtime Environment , Loads the and
    Closes the Presentation. As well as triggering the correct activities based on the users input.
    """
    log.info('PowerpointController loaded')

    def __init__(self, plugin):
        """
        Initialise the class
        """
        log.debug('Initialising')
        super(PowerpointController, self).__init__(plugin, 'Powerpoint', PowerpointDocument)
        self.supports = ['ppt', 'pps', 'pptx', 'ppsx', 'pptm']
        # MS Office has since version 12 (2007) or above supported odp
        self.also_supports = ['odp']
        self.process = None
        self.com_obj_name = None
        self.warm_thread = None
        self.released = threading.Event()

    def check_available(self):
        """
        PowerPoint is able to run on this machine. It is only looked up, because starting it takes several seconds.
        """
        log.debug('check_available')
        if is_win():
            # Entry postfixes are for versions 16=2016-2021, 15=2013, 14=2010, 12=2007, 17=future?
            for entry in ['', '.16', '.17', '.15', '.14', '.12']:
                name = 'PowerPoint.Application' + entry
                if is_program_installed(name):
                    self.com_obj_name = name
                    return True
        return False

    if is_win():
        def start_process(self):
            """
            Nothing happens yet: PowerPoint starts when the first presentation is opened, so that nobody has to wait for
            it who does not use it.
            """
            log.debug('start_process')

        def connect(self):
            """
            Loads PowerPoint process.
            """
            log.debug('connect')
            comfilter.install()
            if self.process:
                try:
                    # Somebody may have closed it
                    self.process.Version
                except (AttributeError, pywintypes.com_error):
                    self.process = None
            if not self.process and self.com_obj_name:
                self.process = Dispatch(self.com_obj_name)

        def warm_up(self):
            """
            Start PowerPoint in the background, before it is needed, because this takes several seconds
            """
            if self.process or self.warm_thread or not self.com_obj_name:
                return
            self.released.clear()
            self.warm_thread = threading.Thread(target=self._warm_up, name='powerpoint-start', daemon=True)
            self.warm_thread.start()

        def _warm_up(self):
            """
            PowerPoint closes when the first one who used it goes away, so this thread stays until OpenLP does not need
            it any more. An object only works in its own thread: the other ones get theirs from the same PowerPoint.
            """
            pythoncom.CoInitialize()
            try:
                process = Dispatch(self.com_obj_name)
                log.info('PowerPoint %s has started', process.Version)
                self.released.wait()
                del process
            except pywintypes.com_error:
                log.exception('PowerPoint does not start')
            finally:
                pythoncom.CoUninitialize()

        def kill(self):
            """
            Called at system exit to clean up any running presentations.
            """
            log.debug('Kill powerpoint')
            while self.docs:
                self.docs[0].close_presentation()
            self.released.set()
            self.warm_thread = None
            if self.process is None:
                return
            try:
                if self.process.Presentations.Count > 0:
                    return
                self.process.Quit()
            except (AttributeError, pywintypes.com_error):
                log.exception('Exception caught while killing powerpoint process')
                trace_error_handler(log)
            self.process = None


class PowerpointDocument(PresentationDocument):
    """
    Class which holds information and controls a single presentation.
    """
    keeps_slide = True

    @property
    def is_in_cloud(self):
        """Determine if the document is a cloud document."""
        return str(self.presentation.FullName).startswith('https://') \
            if self.presentation else False

    @property
    def presentation_file(self):
        """The file name of the presentation, normalised in case of a cloud document."""
        return str(self.presentation.Name) if self.is_in_cloud else str(self.presentation.FullName)

    @property
    def presentation_controller_file(self):
        """The file name of the presentation in the Slide Controller, normalised in case of
            a cloud document."""
        return str(self.file_path.name) if self.is_in_cloud else str(self.file_path)

    def __init__(self, controller, document_path):
        """
        Constructor, store information about the file and initialise.

        :param controller:
        :param pathlib.Path document_path: Path to the document to load
        :rtype: None
        """
        log.debug('Init Presentation Powerpoint')
        super().__init__(controller, document_path)
        self.presentation = None
        self.index_map = {}
        self.slide_count = 0
        self.blank_slide = 1
        self.blank_click = None
        self.presentation_hwnd = None
        # When its window was searched for the last time
        self.search_time = None
        # The videos and the sounds of every slide: their number in PowerPoint and how long they are
        self.media = None
        self.forget_show()

    def forget_show(self):
        """
        The slide show is another one, or there is none any more
        """
        # Every question waits for the next picture of a video, and this one for some of them. So it is only asked once.
        self.show_window = None
        self.view = None
        self.last_number = None
        self.players = None
        self.click_count = None
        self.steps = None

    def get_view(self):
        """
        Get the running slide show, or None. There is an error if it was closed.
        """
        if self.view is None:
            try:
                window = self.presentation.SlideShowWindow
            except AttributeError as error:
                error.name = error.obj = None
                # pywin32 also says this when PowerPoint does not answer. Ask in a way which tells the reason.
                self.presentation._oleobj_.GetIDsOfNames(0, 'SlideShowWindow')
                window = self.presentation.SlideShowWindow
            view = window.View if window is not None else None
            if view is not None:
                self.show_window, self.view = window, view
        return self.view

    def load_presentation(self):
        """
        Called when a presentation is added to the SlideController. Opens the PowerPoint file using the process created
        earlier.
        """
        log.debug('load_presentation')
        self.forget_show()
        try:
            self.controller.connect()
            process = self.controller.process
            # Whoever sent a file from a tablet must not be able to run something on this computer
            is_received = presenter.is_received(self.file_path)
            security = process.AutomationSecurity if is_received else None
            if is_received:
                process.AutomationSecurity = MACROS_OFF
            try:
                self.presentation = process.Presentations.Open(str(self.file_path), False, False, False)
            finally:
                if is_received:
                    process.AutomationSecurity = security
            log.debug('Loaded presentation %s', self.presentation.FullName)
            self.export_presentation_data()
            # Make sure powerpoint doesn't steal focus, unless we're on a single screen setup
            if len(ScreenList()) > 1:
                Registry().get('main_window').activateWindow()
            return True
        except (AttributeError, pywintypes.com_error):
            log.exception('Exception caught while loading Powerpoint presentation')
            trace_error_handler(log)
            return False

    def export_presentation_data(self):
        """
        Creates the following data for each slide:
        slide[x].png      - Thumbnail images of the slides
        slideNotes[x].txt - Notes for each slide
        titles.txt        - Titles of all slides
        index_map.txt     - Index map of slides and animations
        """
        if self.check_exported_presentation_data_exists():
            return
        try:
            key = 1
            titles = []
            notes = []
            thumbnail_folder = super().get_thumbnail_folder()
            image_width = round(self.presentation.PageSetup.SlideWidth / self.presentation.PageSetup.SlideHeight * 360)
            for num in range(self.presentation.Slides.Count):
                slide = self.presentation.Slides(num + 1)
                if not slide.SlideShowTransition.Hidden:
                    self.index_map[key] = num + 1
                    slide.Export(str(thumbnail_folder / f'slide{key:d}.png'),
                                 'png', image_width, 360)
                    try:
                        text = slide.Shapes.Title.TextFrame.TextRange.Text
                    except Exception:
                        log.exception('Exception raised when getting title text')
                        text = ''
                    slide_title = text.replace('\r\n', ' ').replace('\n', ' ').replace('\x0b', ' ').strip()
                    titles.append(slide_title)
                    note = _get_text_from_shapes(slide.NotesPage.Shapes)
                    if len(note) == 0:
                        note = ' '
                    notes.append(note)
                    key += 1
            self.slide_count = key - 1
            self.save_titles_and_notes(titles, notes)
            with open(thumbnail_folder / 'index_map.txt', 'w', encoding='utf-8') as file:
                json.dump(self.index_map, file)
        except Exception:
            log.exception('Caught exception while creating thumbnails')
            trace_error_handler(log)

    def export_pages(self, folder, width):
        """
        Make bigger pictures than the ones for the lists

        :param pathlib.Path folder: Where to put them
        :param int width: The width in pixels
        :return: Their paths
        """
        setup = self.presentation.PageSetup
        height = round(width * setup.SlideHeight / setup.SlideWidth)
        paths = []
        for key, number in self.index_map.items():
            paths.append(folder / f'page{key:04d}.png')
            self.presentation.Slides(number).Export(str(paths[-1]), 'png', width, height)
        return paths

    def check_exported_presentation_data_exists(self):
        """
        Checks if there is already exported data that can be used.
        This is the case when:
        1. self.index_map is not empty, since it is only created here or in export_presentation_data.
        2. if index_map.txt exists and is not empty.

        We don't need to check if the content of the PowerPoint file has changed, since get_thumbnail_folder() is
        hash-dependent and would change if the PowerPoint content changes.
        """
        if self.index_map and self.slide_count != 0:
            return True
        thumbnail_folder = super().get_thumbnail_folder()
        index_map_path = thumbnail_folder / 'index_map.txt'
        if not index_map_path.is_file():
            return False
        try:
            with open(index_map_path, 'r', encoding='utf-8') as file:
                self.index_map = json.load(file)
            if not isinstance(self.index_map, dict):
                log.error('Invalid index_map format: Expected a dictionary, got %s', type(self.index_map))
                self.index_map = {}
                self.slide_count = 0
                return False
            # JSON only has text as keys, but the numbers are compared and looked up
            self.index_map = {int(key): number for key, number in self.index_map.items()}
            self.slide_count = len(self.index_map)
            return True
        except Exception:
            log.exception('Caught exception while trying to import index_map')
            trace_error_handler(log)
            return False

    def close_presentation(self):
        """
        Close presentation and clean up objects. This is triggered by a new object being added to SlideController or
        OpenLP being shut down.
        """
        log.debug('close_presentation')
        self.forget_show()
        if self.presentation:
            try:
                check_for_ghost_window = self.presentation.SlideShowSettings.ShowType == 2
                if check_for_ghost_window:
                    current_window_position = self._get_QRect_from_current_powerpoint_window_position()
                self.presentation.Close()
                if check_for_ghost_window and isinstance(current_window_position, QtCore.QRect):
                    self.close_powerpoint_ghost_window(current_window_position)
            except (AttributeError, pywintypes.com_error):
                log.exception('Caught exception while closing powerpoint presentation')
                trace_error_handler(log)
        self.presentation = None
        self.controller.remove_doc(self)
        # Make sure powerpoint doesn't steal focus, unless we're on a single screen setup
        if len(ScreenList()) > 1:
            Registry().get('main_window').activateWindow()

    def is_saved(self):
        """
        Is there nothing in the presentation which the user could want to save?
        """
        try:
            return bool(self.presentation.Saved)
        except (AttributeError, pywintypes.com_error):
            return False

    def forget_changes(self):
        """
        The settings of the show are not a change of the file. Without this PowerPoint asks if it should be saved when
        somebody clicks after the last slide, and does not answer until somebody replies.
        """
        try:
            self.presentation.Saved = True
        except (AttributeError, pywintypes.com_error):
            log.debug('PowerPoint may ask to save the presentation')

    def is_loaded(self):
        """
        Returns ``True`` if a presentation is loaded.
        """
        log.debug('is_loaded')
        try:
            if self.presentation is None:
                return False
            name = str(self.presentation.FullName)
            if name.startswith('https://'):
                return str(self.presentation.Name) == str(self.file_path.name)
            return name == str(self.file_path)
        except (AttributeError, pywintypes.com_error) as error:
            if is_busy(error):
                return True
            # Somebody closed it. It is loaded again when it is needed.
            self.forget_show()
            self.presentation = None
            if not is_gone(error):
                log.exception('Caught exception while in is_loaded')
                trace_error_handler(log)
            return False

    def is_active(self):
        """
        Returns ``True`` if a presentation is currently active.
        """
        log.debug('is_active')
        was_known = self.view is not None
        if not was_known and not self.is_loaded():
            return False
        try:
            view = self.get_view()
            if view is None:
                return False
            # If a fullscreen PowerPoint window had focus and then lost it,
            # all animations and slide advancements are paused.
            # is_active() is indirectly triggered by poll() in messagelistener.py every 0.5 seconds.
            # If the PowerPoint presentation was paused, it is resumed here.
            if view.State == PAUSED and not is_only_screen():
                # With only one screen the user has gone to another window, and has to be able to use it
                self.show_window.Activate()
                if self.presentation_hwnd:
                    win32gui.FlashWindowEx(self.presentation_hwnd, win32con.FLASHW_STOP, 0, 0)
        except (AttributeError, pywintypes.com_error) as e:
            if is_busy(e):
                # It is there, but has something else to do
                return True
            self.forget_show()
            if was_known:
                # It could have been started again from PowerPoint
                return self.is_active()
            # PowerPoint COM error 2147188160: occurs in windowed mode with no SlideShowWindow. (e.g. ShowDesktop)
            if not is_gone(e):
                log.exception('Caught exception while in is_active')
                trace_error_handler(log)
            return False
        return True

    def unblank_screen(self):
        """
        Unblanks (restores) the presentation.
        """
        log.debug('unblank_screen')
        try:
            view = self.get_view()
            if not self.is_in_small_window():
                self.show_window.Activate()
            view.State = RUNNING
            # Unblanking is broken in PowerPoint 2010 (14.0), need to redisplay
            if 15.0 > float(self.presentation.Application.Version) >= 14.0:
                view.GotoSlide(self.index_map[self.blank_slide], False)
                if self.blank_click:
                    view.GotoClick(self.blank_click)
        except (AttributeError, pywintypes.com_error) as error:
            self.on_error(error, 'unblank_screen')
        # Stop powerpoint from flashing in the taskbar
        if self.presentation_hwnd:
            win32gui.FlashWindowEx(self.presentation_hwnd, win32con.FLASHW_STOP, 0, 0)
        # Make sure powerpoint doesn't steal focus, unless we're on a single screen setup
        if len(ScreenList()) > 1:
            Registry().get('main_window').activateWindow()

    def blank_screen(self):
        """
        Blanks the screen.
        """
        log.debug('blank_screen')
        try:
            # Unblanking is broken in PowerPoint 2010 (14.0), need to save info for later
            if 15.0 > float(self.presentation.Application.Version) >= 14.0:
                self.blank_slide = self.get_slide_number()
                self.blank_click = self.get_view().GetClickIndex()
            # ppSlideShowBlackScreen = 3
            self.get_view().State = 3
        except (AttributeError, pywintypes.com_error) as error:
            self.on_error(error, 'blank_screen')

    def is_blank(self):
        """
        Returns ``True`` if screen is blank.
        """
        log.debug('is_blank')
        if self.is_active():
            try:
                # ppSlideShowBlackScreen = 3
                return self.get_view().State == 3
            except (AttributeError, pywintypes.com_error) as error:
                self.on_error(error, 'is_blank')
        return False

    def stop_presentation(self):
        """
        Stops the current presentation and hides the output. Used when blanking to desktop.
        """
        log.debug('stop_presentation')
        try:
            check_for_ghost_window = (self.presentation.SlideShowSettings.ShowType == 2)
            if check_for_ghost_window:
                current_window_position = self._get_QRect_from_current_powerpoint_window_position()
            self.presentation.SlideShowSettings.ShowType = 4
            self.get_view().Exit()
            self.forget_show()
            if check_for_ghost_window and isinstance(current_window_position, QtCore.QRect):
                if self.close_powerpoint_ghost_window(current_window_position):
                    # The closure of the ghost window causes the presentation to be closed.
                    # It is therefore reloaded immediately.
                    self.load_presentation()
        except (AttributeError, pywintypes.com_error) as error:
            self.on_error(error, 'stop_presentation')

    @staticmethod
    def is_in_small_window():
        """
        With only one screen, and when nothing else is shown there either, the slide show must not cover OpenLP. The
        same when the user does not want to use the projector.
        """
        settings = Registry().get('settings')
        return not has_audience_screen(settings) and \
            settings.value('presentations/powerpoint control window') == QtCore.Qt.CheckState.Unchecked

    def _place_small_window(self, ppt_window):
        """
        Put the window of the slide show in the corner at the bottom right. The user can move it.

        :param ppt_window: The window
        """
        screen = get_control_screen()
        # PowerPoint counts in points
        scale = 72 / screen.raw_screen.logicalDotsPerInch()
        size = screen.raw_screen.availableGeometry()
        width, height = size.width() * SMALL_WINDOW, size.height() * SMALL_WINDOW
        ppt_window.Width, ppt_window.Height = width * scale, height * scale
        ppt_window.Left = (size.x() + size.width() - width) * scale
        ppt_window.Top = (size.y() + size.height() - height) * scale

    def _find_frame(self):
        """
        Find the window in which the slide show runs when it does not fill the screen

        :return: Its handle, or None
        """
        found = []

        def look(window, _):
            """Is it this one? The one in front comes first."""
            if win32gui.IsWindowVisible(window) and win32gui.GetClassName(window) == FRAME_CLASS and \
                    self.file_path.stem in win32gui.GetWindowText(window):
                found.append(window)

        win32gui.EnumWindows(look, None)
        return found[0] if found else None

    @staticmethod
    def _get_show_windows():
        """
        Get the windows in which there can be a slide show, whatever their title is

        :return: A list with the handle and the class of each window. The one in front comes first.
        """
        found = []

        def look(window, _):
            """Is it one of them? A window can be closed while it is looked at."""
            try:
                kind = win32gui.GetClassName(window)
                if kind in (SHOW_CLASS, FRAME_CLASS) and win32gui.IsWindowVisible(window):
                    found.append((window, kind))
            except pywintypes.error:
                log.debug('A window has been closed')
            return True

        try:
            win32gui.EnumWindows(look, None)
        except pywintypes.error:
            log.debug('The windows are not known')
        return found

    def _find_other_show(self):
        """
        Find the slide show without its title. PowerPoint does not always write the name of the file there, for example
        when the file is in OneDrive.

        :return: The handle, or None
        """
        shows = self._get_show_windows()
        full = [window for window, kind in shows if kind == SHOW_CLASS]
        # Somebody can also edit a file in a window of this class, and then nobody knows which one is the slide show
        frames = [window for window, kind in shows if kind == FRAME_CLASS]
        return full[0] if full else frames[0] if len(frames) == 1 else None

    def _look_again(self):
        """
        The window of the slide show was not there yet, or PowerPoint has made another one
        """
        if not self.view or self.search_time and time.monotonic() - self.search_time < SEARCH_TIME:
            return
        self.search_time = time.monotonic()
        self.presentation_hwnd = (self._find_frame() if self.is_in_small_window() else None) or \
            self._find_other_show()

    def _get_slide_window(self):
        """
        Get what is only the slide, without the title bar of a window
        """
        if not self.presentation_hwnd or not win32gui.IsWindow(self.presentation_hwnd):
            self._look_again()
        if self.presentation_hwnd and self.is_in_small_window():
            return win32gui.FindWindowEx(self.presentation_hwnd, 0, SLIDE_CLASS, None) or self.presentation_hwnd
        return self.presentation_hwnd

    if is_win():
        def start_presentation(self):
            """
            Starts a presentation from the beginning.
            """
            log.debug('start_presentation')
            ppt_window = None
            change_powerpoint_display_monitor = (Registry().get('settings')
                                                 .value('presentations/powerpoint control window')
                                                 == QtCore.Qt.CheckState.Unchecked)
            is_small = self.is_in_small_window()
            is_fullscreen = ScreenList().current.custom_geometry is None and not is_small
            original_powerpoint_display_monitor = None
            was_saved = self.is_saved()
            # Configure and run PowerPoint
            try:
                if change_powerpoint_display_monitor:
                    if is_fullscreen:
                        self.presentation.SlideShowSettings.ShowType = 1
                        win_displayname = self.get_win_display_name_by_geometry(ScreenList().current.display_geometry)
                        if win_displayname:
                            # An empty text is the same as nothing: PowerPoint chooses the monitor
                            original_powerpoint_display_monitor = self.modify_powerpoint_display_monitor(
                                win_displayname) or ''
                    else:
                        self.presentation.SlideShowSettings.ShowType = 2
                        self.presentation.SlideShowSettings.ShowScrollbar = 0
                self.presentation.SlideShowSettings.ShowPresenterView = 0
                self.forget_show()
                if self.media is None:
                    # Before anything plays, because then every question takes much longer
                    self.media = self.find_media()
                ppt_window = self.presentation.SlideShowSettings.Run()
                if is_small:
                    self._place_small_window(ppt_window)
                elif change_powerpoint_display_monitor and not is_fullscreen:
                    self.adjust_powerpoint_window_position(ppt_window, hwnd_to_scale=None)
            except (AttributeError, pywintypes.com_error) as error:
                self.on_error(error, 'start_presentation')
            finally:
                # The choice of the user comes back, also when the presentation has not started
                if original_powerpoint_display_monitor is not None:
                    self.modify_powerpoint_display_monitor(original_powerpoint_display_monitor)
                if was_saved:
                    self.forget_changes()
            # Find the presentation window and save the handle for later
            self.presentation_hwnd = None
            if ppt_window:
                # The title of the window depends on the language of PowerPoint, so it is only the second choice
                try:
                    hwnd = ppt_window.HWND
                    # Python does not know its type before, and then it is a function
                    hwnd = hwnd() if callable(hwnd) else hwnd
                except (AttributeError, pywintypes.com_error):
                    hwnd = None
                if isinstance(hwnd, int) and hwnd:
                    self.presentation_hwnd = hwnd
                    try:
                        # Stop PowerPoint from flashing in the taskbar
                        win32gui.FlashWindowEx(hwnd, win32con.FLASHW_STOP, 0, 0)
                    except pywintypes.error:
                        log.debug('The window of the presentation is gone')
                size = ScreenList().current.display_geometry
                log.debug('main display size:  y={y:d}, height={height:d}, '
                          'x={x:d}, width={width:d}'.format(y=int(size.y()), height=int(size.height()),
                                                            x=int(size.x()), width=int(size.width())))
                if is_small and not self.presentation_hwnd:
                    self.presentation_hwnd = self._find_frame()
                try:
                    if not self.presentation_hwnd:
                        win32gui.EnumWindows(lambda hwnd,
                                             _: self._window_enum_callback(hwnd, size, search_presentation_window=True),
                                             None)
                except pywintypes.error:
                    # When _window_enum_callback returns False to stop the enumeration (looping over open windows)
                    # it causes an exception that is ignored here
                    pass
                if not self.presentation_hwnd:
                    self.presentation_hwnd = self._find_other_show()
                # Move PowerPoint window slightly so caption and border are outside the geometry used by OpenLP
                if not is_fullscreen and not is_small:
                    self.adjust_powerpoint_window_position(ppt_window, self.presentation_hwnd)
                # It is a known bug that BringWindowToTop and SetForegroundWindow don't work properly in some cases.
                # A widely accepted workaround is pressing a key before calling the API,
                # but even that does not guarantee success. Here, BringWindowToTop is used without any workarounds,
                # just to increase the chances of it showing up on top, in case there are other programs running
                # on the monitor which ideally shouldn't be the case in a multi screen setup anyway.
                try:
                    if self.presentation_hwnd:
                        win32gui.BringWindowToTop(self.presentation_hwnd)
                    else:
                        log.warning('The window of the slide show was not found')
                except Exception as e:
                    log.exception('Caught exception while running BringWindowToTop in start_presentation. %s', e)
            # Make sure powerpoint doesn't steal focus, unless we're on a single screen setup
            if len(ScreenList()) > 1:
                Registry().get('main_window').activateWindow()

        def close_powerpoint_ghost_window(self, size):
            """
            Closes a 'ghost' PowerPoint window that appears when PowerPoint is in windowed mode and
            SlideShowWindow.View.Exit() or presentation.Close() is called.
            Ideally this function shouldn't exist but it seems there is no way
            to prevent the creation of this new window.
            """
            log.debug('close_powerpoint_ghost_window')
            # Since the presentation window got closed, presentation_hwnd can be reused for this 'ghost window'
            self.presentation_hwnd = None
            try:
                win32gui.EnumWindows(lambda hwnd,
                                     _: self._window_enum_callback(hwnd, size, search_presentation_window=False),
                                     None)
            except pywintypes.error:
                # When _window_enum_callback returns False to stop the enumeration (looping over open windows),
                # it causes an exception that is ignored here
                pass
            if self.presentation_hwnd is not None:
                try:
                    WM_CLOSE = 0x0010
                    ctypes.windll.user32.PostMessageW(self.presentation_hwnd, WM_CLOSE, 0, 0)
                    return True
                except Exception:
                    log.warning('Caught exception while trying to close possible PowerPoint ghost window')
                    trace_error_handler(log)
                finally:
                    self.presentation_hwnd = None

        def get_win_display_name_by_geometry(self, qt_geometry):
            try:
                qt_tuple = (qt_geometry.x(),
                            qt_geometry.y(),
                            qt_geometry.x() + qt_geometry.width(),
                            qt_geometry.y() + qt_geometry.height())
                for hMonitor, hdcMonitor, win_rect in win32api.EnumDisplayMonitors():
                    if qt_tuple == win_rect:
                        info = win32api.GetMonitorInfo(hMonitor)
                        return info['Device']
                # When Windows makes everything larger, Qt divides the size of a screen, but not its position
                monitor = win32api.MonitorFromPoint(qt_tuple[:2], win32con.MONITOR_DEFAULTTONULL)
                if monitor:
                    return win32api.GetMonitorInfo(monitor)['Device']
            except Exception:
                log.warning('Caught exception while in get_win_display_name_by_geometry')
                trace_error_handler(log)
            return None

        def modify_powerpoint_display_monitor(self, new_value):
            """
            Changes the registry key used by PowerPoint to control which monitor is used when in fullscreen.
            The state of the registry key before the change is cached and rolled back immediately after
            the presentation is started.
            """
            if not isinstance(new_value, str):
                log.warning('modify_powerpoint_display_monitor called with a new value that is not a string.')
                return
            pp_version = 'Failed to find PowerPoint version'
            try:
                pp_version = self.presentation.Parent.Application.Version
                reg_path = rf'SOFTWARE\Microsoft\Office\{pp_version}\PowerPoint\Options'
                reg_key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, reg_path, 0,
                                         winreg.KEY_ALL_ACCESS | winreg.KEY_WOW64_32KEY)
                try:
                    original_value = winreg.QueryValueEx(reg_key, 'DisplayMonitor')[0]
                except FileNotFoundError:
                    original_value = None
                if original_value != new_value:
                    winreg.SetValueEx(reg_key, 'DisplayMonitor', 0, winreg.REG_SZ, new_value)
                winreg.CloseKey(reg_key)
                return original_value
            except OSError:
                log.warning(
                    'Unable to change PowerPoint setting for selecting the presentation monitor. '
                    'PowerPoint version used for registry access: %s', pp_version)

        def adjust_powerpoint_window_position(self, ppt_window, hwnd_to_scale=None):
            """
            Move PowerPoint window to geometry used by OpenLP or move PowerPoint window
            so that the part of the window used fot the presentation it the same as the geometry used by OpenLP.
            This function is only used when PowerPoint is run in windowed mode
            """
            # Calculate Border and Caption
            caption_hight = 0
            border_width = 0
            if hwnd_to_scale is not None:
                try:
                    window_rect = ctypes.wintypes.RECT()
                    usable_rect = ctypes.wintypes.RECT()
                    ctypes.windll.user32.GetWindowRect(self.presentation_hwnd, ctypes.byref(window_rect))
                    ctypes.windll.user32.GetClientRect(self.presentation_hwnd, ctypes.byref(usable_rect))
                    window_width = window_rect.right - window_rect.left
                    window_height = window_rect.bottom - window_rect.top
                    client_width = usable_rect.right - usable_rect.left
                    client_height = usable_rect.bottom - usable_rect.top
                    border_width = (window_width - client_width) // 2
                    caption_hight = window_height - client_height - border_width
                except Exception:
                    log.exception('Unable to calculate border and titlebar size.')
                    trace_error_handler(log)
            try:
                dpi = ScreenList().current.raw_screen.logicalDotsPerInch()
                size = ScreenList().current.display_geometry
                ppt_window.Top = (size.y() - caption_hight) * 72 / dpi
                ppt_window.Height = (size.height() + caption_hight + border_width) * 72 / dpi
                ppt_window.Left = (size.x() - border_width) * 72 / dpi
                ppt_window.Width = (size.width() + 2 * border_width) * 72 / dpi
            except AttributeError:
                log.exception('AttributeError while in adjust_powerpoint_window_position')
                trace_error_handler(log)

    def _window_enum_callback(self, hwnd, size, search_presentation_window=True):
        """
        Method for callback from win32gui.EnumWindows.
        Used to find the PowerPoint presentation window and stop it flashing in the taskbar.
        """
        # Get the size of the current window and if it greater than or equal to the size of our main display we assume
        # it is the PowerPoint presentation window.
        (left, top, right, bottom) = win32gui.GetWindowRect(hwnd)
        window_title = win32gui.GetWindowText(hwnd)
        powerpoint_height = bottom - top
        powerpoint_width = right - left
        log.debug('window size: left=%d, top=%d, right=%d, bottom=%d', left, top, right, bottom)
        log.debug('compare size: %d and %d, %d and %d, %d and %d, %d and %d',
                  size.y(), top, size.height(), powerpoint_height, size.x(), left, size.width(),
                  powerpoint_width)
        log.debug('window title: %s', window_title)
        handle_is_found = size.y() == top and \
            size.height() <= powerpoint_height and \
            size.x() == left and \
            size.width() <= powerpoint_width and \
            'PowerPoint' in window_title
        if search_presentation_window and win32gui.GetClassName(hwnd) == SHOW_CLASS:
            # Its size does not matter, as PowerPoint can have chosen another screen
            handle_is_found = True
        if search_presentation_window:
            handle_is_found = handle_is_found and self.file_path.stem in window_title
        if handle_is_found:
            log.debug('Found a match and will save the handle')
            self.presentation_hwnd = hwnd
            if search_presentation_window:
                # Stop PowerPoint from flashing in the taskbar.
                win32gui.FlashWindowEx(self.presentation_hwnd, win32con.FLASHW_STOP, 0, 0)
        # Returning false stops the enumeration (looping over open windows).
        return not handle_is_found

    def _get_QRect_from_current_powerpoint_window_position(self):
        if not self.presentation:
            return False
        try:
            hwnd = self.presentation_hwnd
            if isinstance(hwnd, int) and win32gui.GetClassName(hwnd) == FRAME_CLASS:
                # The user can have moved it, and it is larger than the show in it
                left, top, right, bottom = win32gui.GetWindowRect(hwnd)
                return QtCore.QRect(left, top, right - left, bottom - top)
            dpi = ScreenList().current.raw_screen.logicalDotsPerInch()
            return QtCore.QRect(self.presentation.SlideShowWindow.Left * dpi / 72,
                                self.presentation.SlideShowWindow.Top * dpi / 72,
                                self.presentation.SlideShowWindow.Width * dpi / 72,
                                self.presentation.SlideShowWindow.Height * dpi / 72)
        except Exception:
            log.exception('Caught exception while calculating powerpoint position')
            trace_error_handler(log)
            return False

    def get_slide_number(self):
        """
        Returns the current slide number, or 0 if it is not one of the list.
        """
        log.debug('get_slide_number')
        try:
            view = self.get_view()
            # We need 2 approaches to getting the current slide number, because
            # SlideShowWindow.View.Slide.SlideIndex wont work on the end-slide where Slide isn't available, and
            # SlideShowWindow.View.CurrentShowPosition returns 0 when called when a transition is executing (in 2013)
            # So we use SlideShowWindow.View.Slide.SlideIndex unless the state is done (ppSlideShowDone = 5)
            position = view.CurrentShowPosition
            if view.State == 5:
                return position
            # The slide takes ten times as long as the position while a video plays
            if self.last_number and self.last_number[0] == position and \
                    time.monotonic() - self.last_number[2] < NUMBER_TIME:
                return self.last_number[1]
            index = view.Slide.SlideIndex
            # Do reverse lookup in the index_map to find the slide number to return
            number = next((key for key, slidenum in self.index_map.items() if slidenum == index), 0)
            self.last_number = (position, number, time.monotonic()) if position and number else None
            return number
        except (AttributeError, pywintypes.com_error) as error:
            if is_busy(error):
                return self.last_number[1] if self.last_number else 0
            self.on_error(error, 'get_slide_number')
        return 0

    def get_slide_count(self):
        """
        Returns total number of slides that are not hidden.
        """
        log.debug('get_slide_count')
        if (self.slide_count == 0 or bool(self.index_map) is False) and self.is_loaded():
            # If this function gets run before export_presentation_data() we haven't calculated the slide_count yet
            self.export_presentation_data()
        return self.slide_count

    def goto_slide(self, slide_no: int) -> None:
        """
        Moves to a specific slide in the presentation.

        :param slide_no: The slide number to be moved to, starting at 1
        """
        log.debug('goto_slide')
        try:
            if Registry().get('settings').value('presentations/powerpoint slide click advance') \
                    and self.get_slide_number() == slide_no:
                click_index = self.get_view().GetClickIndex()
                click_count = self.get_view().GetClickCount()
                log.debug('We are already on this slide - go to next effect if any left, index: '
                          '%d, count: %d', click_index, click_count)
                if click_index < click_count:
                    self.next_step()
            else:
                slide_index = self.index_map.get(slide_no)
                if slide_index is None:
                    slide_index = self.index_map.get(str(slide_no))
                if slide_index is not None:
                    self.last_number = self.players = None
                    view = self.get_view()
                    if is_only_screen():
                        self._wake_up(view)
                    view.GotoSlide(slide_index)
        except (AttributeError, pywintypes.com_error) as error:
            self.on_error(error, 'goto_slide')

    def get_place(self):
        """
        Get the slide, how many clicks there have been on it, and where its videos are
        """
        try:
            view = self.get_view()
            slide = self.get_slide_number()
            if view.State == 5 or not slide:
                return None
            place = {'slide': slide, 'click': view.GetClickIndex(), 'media': []}
        except (AttributeError, pywintypes.com_error):
            log.debug('The place in the show is not known')
            return None
        try:
            for player, _, _ in self.get_players() if self.media else []:
                state = player.State
                is_started = state in (PLAYER_PLAYING, PLAYER_PAUSED)
                place['media'].append((state, player.CurrentPosition if is_started else 0))
        except (AttributeError, pywintypes.com_error):
            log.debug('The place in the video is not known')
        return place

    def goto_place(self, place):
        """
        Go back to the same animation and to the same place in the videos

        :param place: What get_place has given
        """
        log.debug('goto_place')
        try:
            view = self.get_view()
            if 0 < place['click'] <= view.GetClickCount():
                view.GotoClick(place['click'])
            self.players = None
            players = self.get_players() if place['media'] else []
            for (state, position), (player, length, _) in zip(place['media'], players):
                if state not in (PLAYER_PLAYING, PLAYER_PAUSED):
                    continue
                if player.State != PLAYER_PLAYING:
                    player.Play()
                player.CurrentPosition = max(0, min(position, length - 500))
                if state == PLAYER_PAUSED:
                    player.Pause()
        except (AttributeError, pywintypes.com_error) as error:
            self.on_error(error, 'goto_place', is_important=False)

    def _wake_up(self, view):
        """
        PowerPoint pauses a slide show when the user goes to another window

        :param view: The slide show
        """
        if not is_only_screen():
            self.show_window.Activate()
        elif view.State == PAUSED:
            # It goes on where it is, without coming in front of the window of the user
            view.State = RUNNING

    def next_step(self):
        """
        Triggers the next effect of slide on the running presentation.
        """
        log.debug('next_step')
        past_end = False
        try:
            view = self.get_view()
            # if we are at the presentations end don't go further, just return True
            if self.get_slide_number() == self.get_slide_count() and view.GetClickCount() == view.GetClickIndex():
                return True
            self._wake_up(view)
            self.players = None
            press(view, view.Next)
        except (AttributeError, pywintypes.com_error) as error:
            self.on_error(error, 'next_step')
            return past_end
        # If for some reason the presentation end was not detected above, this will catch it.
        if self.get_slide_number() > self.get_slide_count():
            log.debug('past end, stepping back to previous')
            self.previous_step()
            past_end = True
        # Stop powerpoint from flashing in the taskbar
        if self.presentation_hwnd:
            win32gui.FlashWindowEx(self.presentation_hwnd, win32con.FLASHW_STOP, 0, 0)
        # Make sure powerpoint doesn't steal focus, unless we're on a single screen setup
        if len(ScreenList()) > 1:
            Registry().get('main_window').activateWindow()
        return past_end

    def previous_step(self):
        """
        Triggers the previous slide on the running presentation.
        """
        log.debug('previous_step')
        try:
            view = self.get_view()
            # if we are at the presentations start we can't go further back, just return True
            if self.get_slide_number() == 1 and view.GetClickIndex() == 0:
                return True
            self.players = None
            press(view, view.Previous)
        except (AttributeError, pywintypes.com_error) as error:
            self.on_error(error, 'previous_step')
        return False

    def poll_slidenumber(self, is_live, hide_mode):
        """
        Check the current slide number, unless PowerPoint is busy: it is asked again soon
        """
        with comfilter.no_patience():
            super().poll_slidenumber(is_live, hide_mode)

    def is_still_active(self):
        """
        The same as is_active, without waiting
        """
        with comfilter.no_patience():
            return self.is_active()

    def find_media(self):
        """
        Find the videos and the sounds of all slides

        :return: A dictionary with a list for the index of a slide: the number of the shape, how long it is in
                 milliseconds, and whether it is only a sound
        """
        result = {}
        try:
            if not may_have_media(self.file_path):
                return result
            for slide in self.presentation.Slides:
                for shape in slide.Shapes:
                    kind = shape.Type
                    if kind == SHAPE_PLACEHOLDER:
                        kind = shape.PlaceholderFormat.ContainedType
                    if kind == SHAPE_MEDIA:
                        result.setdefault(slide.SlideIndex, []).append(
                            (shape.Id, shape.MediaFormat.Length, shape.MediaType == MEDIA_SOUND))
        except Exception:
            # Without them the presentation works as well
            log.warning('Unable to find the videos of the presentation', exc_info=True)
        return result

    def get_players(self):
        """
        Get what plays the videos of this slide

        :return: A list with the player, how long the video is and whether it is only a sound
        """
        index = self.index_map.get(self.get_slide_number()) if self.media else None
        if self.players is None or self.players[0] != index:
            view = self.get_view()
            self.players = (index, [(view.Player(number), length, is_sound)
                                    for number, length, is_sound in (self.media or {}).get(index, [])])
        return self.players[1]

    def get_steps(self):
        """
        Find out how many of the animations of this slide the audience has seen, which need a click

        :return: A dictionary with done and total, or None if there are none
        """
        try:
            with comfilter.no_patience():
                view, number = self.get_view(), self.get_slide_number()
                if not number:
                    return None
                # The questions take time while a video plays, and the number of the animations does not change
                if self.click_count is None or self.click_count[0] != number:
                    self.click_count = (number, view.GetClickCount())
                total = self.click_count[1]
                if total < 1:
                    self.steps = None
                else:
                    done = view.GetClickIndex()
                    self.steps = {'done': total if done == AFTER_ALL_CLICKS else max(0, min(done, total)),
                                  'total': total}
        except (AttributeError, pywintypes.com_error):
            # It is asked again soon
            log.debug('The animations are not known')
        return self.steps

    def get_media_status(self):
        """
        Find out what the video of this slide does

        :return: A dictionary, or None if there is no video
        """
        if not self.media:
            return None
        try:
            with comfilter.no_patience():
                states = [(player.State, player, length, is_sound) for player, length, is_sound in self.get_players()]
                if not states:
                    return None
                # What plays comes before what is paused
                state, player, length, is_sound = min(states, key=lambda values: values[0])
                return {'is_playing': state == PLAYER_PLAYING, 'is_sound': is_sound, 'length': length,
                        'position': min(player.CurrentPosition, length) if state in (PLAYER_PLAYING, PLAYER_PAUSED)
                        else 0}
        except (AttributeError, pywintypes.com_error):
            # It is asked again soon
            log.debug('The state of the video is not known')
            self.players = None
            return None

    def control_media(self, action):
        """
        Control the video of this slide

        :param action: "play", "pause", "stop", "back" or "forward"
        """
        log.debug('control_media')
        try:
            players = [(player.State, player, length) for player, length, _ in self.get_players()]
            if not players:
                return
            if action in ('pause', 'stop'):
                for state, player, _ in players:
                    if action == 'stop' and state in (PLAYER_PLAYING, PLAYER_PAUSED):
                        player.Stop()
                    elif state == PLAYER_PLAYING:
                        player.Pause()
                return
            _, player, length = min(players, key=lambda values: values[0])
            if action == 'play':
                player.Play()
            else:
                position = player.CurrentPosition + (SKIP_TIME if action == 'forward' else -SKIP_TIME)
                player.CurrentPosition = max(0, min(position, length - 500))
        except (AttributeError, pywintypes.com_error) as error:
            self.on_error(error, 'control_media', is_important=False)

    def attempt_screenshot(self, index):
        """
        Get a picture of the slide show. Other windows can be in front of it, for example OpenLP with only one screen.

        :param index: The number of the slide
        :return: Whether it worked, and the picture
        """
        picture = get_window_picture(self._get_slide_window())
        return picture is not None, picture

    def get_slide_text(self, slide_no):
        """
        Returns the text on the slide.

        :param slide_no: The slide the text is required for, starting at 1
        """
        return _get_text_from_shapes(self.presentation.Slides(self.index_map[slide_no]).Shapes)

    def get_slide_notes(self, slide_no):
        """
        Returns the text on the slide.

        :param slide_no: The slide the text is required for, starting at 1
        """
        return _get_text_from_shapes(self.presentation.Slides(self.index_map[slide_no]).NotesPage.Shapes)

    def is_refusing(self):
        """
        Does PowerPoint refuse to answer now? When a value can not be set, pywin32 does not tell the reason.
        """
        try:
            with comfilter.no_patience():
                self.presentation._oleobj_.GetIDsOfNames(0, 'FullName')
        except pywintypes.com_error as error:
            return is_busy(error)
        except AttributeError:
            # There is no presentation
            pass
        return False

    def on_error(self, error, name, is_important=True):
        """
        A command did not work

        :param error: The error
        :param name: The command
        :param is_important: Tell the user
        """
        if is_busy(error) or isinstance(error, AttributeError) and self.is_refusing():
            log.warning('PowerPoint is too busy for %s', name)
            return
        # Next time the slide show is looked up again, or started if it was closed
        self.forget_show()
        if is_gone(error):
            log.warning('The slide show was closed before %s', name)
            return
        log.exception(f'Caught exception while in {name}')
        trace_error_handler(log)
        if is_important:
            self.show_error_msg()

    def show_error_msg(self):
        """
        Display an error message. It could be behind the slide show, so OpenLP does not wait for an answer.
        """
        show_error_beside(UiStrings().Error, translate(
            'PresentationPlugin.PowerpointDocument', 'PowerPoint did not do what OpenLP asked. Choose the slide '
            'again, and if this does not help send the presentation to live again.'))


def _get_text_from_shapes(shapes):
    """
    Returns any text extracted from the shapes on a presentation slide.

    :param shapes: A set of shapes to search for text.
    """
    text = ''
    try:
        for shape in shapes:
            if shape.PlaceholderFormat.Type == 2:  # 2 from is enum PpPlaceholderType.ppPlaceholderBody
                if shape.HasTextFrame and shape.TextFrame.HasText:
                    text += shape.TextFrame.TextRange.Text + '\n'
    except pywintypes.com_error:
        log.exception('Failed to extract text from powerpoint slide')
    return text
