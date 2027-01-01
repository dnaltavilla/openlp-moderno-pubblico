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
The :mod:`slidecontroller` module contains the most important part of OpenLP - the slide controller
"""
import copy
import datetime
from collections import deque
from contextlib import contextmanager
from pathlib import Path, PurePath
from threading import Lock

from PySide6 import QtCore, QtGui, QtWidgets

from openlp.core.common import SlideLimits, ThemeLevel
from openlp.core.common.actions import ActionList, CategoryOrder
from openlp.core.common.i18n import UiStrings, get_natural_key, translate
from openlp.core.common.mixins import LogMixin, RegistryProperties
from openlp.core.common.platform import is_wayland_compositor, is_win
from openlp.core.common.registry import Registry, RegistryBase
from openlp.core.common.utils import wait_for
from openlp.core.display.screens import ScreenList
from openlp.core.display.ndidisplay import NdiDisplay
from openlp.core.display.window import DisplayWindow
from openlp.core.lib import ServiceItemAction, image_to_byte, ndi
from openlp.core.lib.presenter import get_presentation_id
from openlp.core.lib.serviceitem import ItemCapabilities
from openlp.core.lib.theme import BackgroundType
from openlp.core.lib.logo import PROJECTOR
from openlp.core.lib.slidelines import MOST_LINES
from openlp.core.lib.hebrew import CODE as HEBREW_LATIN
from openlp.core.lib.translation import can_translate, get_key, get_language_name, get_languages, get_slides
from openlp.core.lib.ui import create_action
from openlp.core.lib.verseorder import copy_with_order, get_first_row, get_part_at, get_parts, get_replacement, \
    get_same_row, has_verse_order, match_sources
from openlp.core.state import State
from openlp.core.ui import DisplayControllerType, HideMode
from openlp.core.ui.icons import UiIcons
from openlp.core.ui.notices import tell
from openlp.core.ui.showpicture import ShowPicture
from openlp.core.ui.slidezoom import SlideZoom
from openlp.core.ui.streammanager import get_outputs
from openlp.core.ui.themestab import get_lines_name
from openlp.core.ui.translationform import GlossaryForm, TranslationForm
from openlp.core.ui.media import MediaPlayItem, media_empty_song
from openlp.core.widgets.layouts import AspectRatioLayout
from openlp.core.widgets.toolbar import MediaToolbar, OpenLPToolbar
from openlp.core.widgets.livedot import LiveDot
from openlp.core.widgets.mediabar import MediaBar
from openlp.core.widgets.showbar import ShowBar
from openlp.core.widgets.versebar import VerseOrderBar
from openlp.core.widgets.views import ListPreviewWidget

# Threshold which has to be trespassed to toggle.
HIDE_MENU_THRESHOLD = 80

# How much of the name of a version is in the toolbar
MAX_VERSION_NAME = 18
NARROW_MENU = [
    'hide_menu'
]
LOOP_LIST = [
    'play_slides_menu',
    'loop_separator',
    'delay_spin_box'
]
WIDE_MENU = [
    'show_screen_button',
    'blank_screen_button',
    'theme_screen_button',
    'desktop_screen_button'
]

NON_TEXT_MENU = [
    'show_screen_button',
    'blank_screen_button',
    'desktop_screen_button'
]


class InfoLabel(QtWidgets.QLabel):
    """
    InfoLabel is a subclassed QLabel. Created to provide the ability to add a ellipsis if the text is cut off. Original
    source: https://stackoverflow.com/questions/11446478/pyside-pyqt-truncate-text-in-qlabel-based-on-minimumsize
    """

    def minimumSizeHint(self):
        """
        Reimplemented so that a long title does not decide how narrow the window can be
        """
        return QtCore.QSize(20, super().minimumSizeHint().height())

    def paintEvent(self, event):
        """
        Reimplemented to allow the drawing of elided text if the text is longer than the width of the label
        """
        painter = QtGui.QPainter(self)
        metrics = QtGui.QFontMetrics(self.font())
        elided = metrics.elidedText(self.text(), QtCore.Qt.TextElideMode.ElideRight, self.width())
        painter.drawText(self.rect(), QtCore.Qt.AlignmentFlag.AlignLeft | QtCore.Qt.AlignmentFlag.AlignVCenter, elided)

    def setText(self, text):
        """
        Reimplemented to set the tool tip text.
        """
        self.setToolTip(text)
        super().setText(text)


class SlideController(QtWidgets.QWidget, LogMixin, RegistryProperties):
    """
    SlideController is the slide controller widget. This widget is what the
    user uses to control the displaying of verses/slides/etc on the screen.
    """
    # Whether an item is being loaded, and how many of them there were until now
    is_processing = False
    items_shown = 0
    # The user has interrupted what is live. It does not start again by itself, but only when the user wants it.
    is_interrupted = False
    # The screen is black only because what was live has ended, so the next item is shown
    is_black_until_next = False
    # The sound of the presentation of another program is switched off
    is_show_muted = False
    # The title of the presentation which another program is still opening
    loading_title = ''
    # Only the live panel has these: where the presentation is, and what takes its pictures
    show_bar = None
    show_picture_taker = None
    zoom = None
    # The presentation which has given its place to something else, like a verse of the Bible, and its slide
    paused_item = None
    paused_row = 0
    # What arrived in the meantime
    _waiting_item = None
    capture_timer = None
    _has_new_slide = False

    slidecontroller_changed = QtCore.Signal()

    def __init__(self, *args, **kwargs):
        """
        Set up the Slide Controller.
        """
        super().__init__(*args, **kwargs)
        self.is_live = False
        self.output_bar = None
        # The new version of the live item, which waits for the user
        self.edited_item = None
        self.verse_bar = None
        self.fit_bar = None
        # The title of the last item for which the user does not want to know which verses are too long
        self.closed_fit_item = None
        self.translate_button = None
        self.controller_type = None
        self.displays = []
        self.screens = ScreenList()
        self.media_player = None
        self.audio_player = None
        self.media_play_item = MediaPlayItem()
        Registry().set_flag('has doubleclick added item to service', True)
        Registry().set_flag('replace service manager item', False)

    def initialise(self):
        """
        Call by bootstrap functions
        """
        self.setup_ui()
        self.setup_displays()
        self.screen_size_changed()

    def post_set_up(self):
        # Update the theme whenever the theme is changed (hot reload)
        Registry().register_function('theme_update_list', self.on_theme_changed)
        Registry().register_function('theme_level_changed', self.on_theme_changed)
        Registry().register_function('text_parts_changed', self.on_text_parts_changed)
        Registry().register_function('theme_change_global', self.on_theme_changed)
        Registry().register_function('theme_change_service', self.on_theme_changed)

    def setup_displays(self):
        """
        Set up the display
        """
        if not self.is_live:
            return
        # Delete any existing displays
        self.close_displays()
        for screen in self.screens:
            if screen.is_display:
                will_start_hidden = self._current_hide_mode == HideMode.Screen
                display = DisplayWindow(self, screen, start_hidden=will_start_hidden,
                                        after_loaded_callback=self._display_after_loaded_callback,
                                        window_title='Live Screen' if self.is_live else 'Preview Screen')
                self.displays.append(display)
                self._reset_blank(False)
        if self.display:
            self.__add_actions_to_widget(self.display)
        self.setup_ndi_displays()

    def setup_ndi_displays(self):
        """
        Set up the outputs for the livestream which show the slides. The screens are not touched.
        """
        old_displays = self.ndi_displays
        self.displays = [display for display in self.displays if display not in old_displays]
        self._close_displays(old_displays)
        configs = [config for config in get_outputs(self.settings) if config['enabled'] and config['kind'] != 'text']
        if configs and ndi.load_library():
            # They are after the screens, as the first display is the main one
            self.displays.extend(NdiDisplay(config, self, after_loaded_callback=self._display_after_loaded_callback)
                                 for config in configs)

    def _display_after_loaded_callback(self):
        if self.service_item and self.service_item.is_creating_slides is True:
            # This was called while the slides are created, and the item is processed when they are ready
            QtCore.QTimer.singleShot(50, self._display_after_loaded_callback)
            return
        # As the display was reloaded, we'll need to process current item again
        if self.service_item:
            self._process_item(self.service_item, self.selected_row, is_reloading=True)
        # Restoring last hide mode
        if self._current_hide_mode:
            for display in self.displays:
                display.hide_display(self._current_hide_mode)

    def set_projector_output(self, is_on):
        """
        Use the screen of the audience or leave it alone. What is live goes on in the livestream and in the web pages.

        :param is_on: Use it
        """
        if is_on != self.settings.value('core/projector output'):
            self.settings.setValue('core/projector output', is_on)
            Registry().execute('projector_output_changed')
        self.update_output_bar()

    def on_projector_output_changed(self):
        """
        Show what is live on the screen of the audience, or take it away
        """
        item = self.service_item
        is_running = bool(item) and self.is_office_show(item) and self._current_hide_mode is None and \
            not self.is_show_lost
        if is_running:
            # The other program only chooses its window when it starts
            self.tell_plugin(item, 'interrupt')
        for display in self.displays:
            if display.is_display:
                display.update_output()
        if is_running or item and item.name == 'screenshare' and self._current_hide_mode is None:
            self.set_hide_mode(None)
        self._raise_displays()
        # Each time it is turned off the user is told again
        self.is_output_bar_closed = False
        self.update_output_bar()
        self.update_live_dot()
        self.slidecontroller_changed.emit()

    def update_output_bar(self):
        """
        Tell the user when nothing goes to the projector
        """
        if not self.output_bar:
            return
        is_on = bool(self.settings.value('core/projector output'))
        self.projector_action.setChecked(is_on)
        self.projector_action.setToolTip(
            translate('OpenLP.SlideController', 'The projector output is on') if is_on else
            translate('OpenLP.SlideController', 'The projector output is off'))
        text = translate('OpenLP.SlideController',
                         'Projector output off. NDI, web pages and previews are still active.')
        item = self.service_item
        if item and self.is_office_show(item) and not (is_win() and item.processor == 'Powerpoint'):
            text = translate('OpenLP.SlideController', 'Projector output off, but this presentation is shown by a '
                             'program which always uses the whole screen.')
        self.output_label.setText(text)
        self.output_bar.setVisible(not is_on and not self.is_output_bar_closed)

    def on_close_output_bar(self):
        """
        The user knows that nothing goes to the projector
        """
        self.is_output_bar_closed = True
        self.update_output_bar()

    def update_hidden_bar(self):
        """
        Tell the user how the screen of another device comes back. Its picture is gone, but it is still being received.
        """
        if not self.hidden_bar:
            return
        # When the other device has ended it there is nothing which could come back
        is_hidden = self._current_hide_mode is not None and bool(self.service_item) and \
            self.service_item.name == 'screenshare' and Registry().has('screen_share_form') and \
            Registry().get('screen_share_form').is_still_live()
        if is_hidden:
            action = {HideMode.Blank: self.blank_screen, HideMode.Theme: self.theme_screen,
                      HideMode.Screen: self.desktop_screen}[self._current_hide_mode]
            keys = action.shortcuts()
            escape = QtGui.QKeySequence(QtCore.Qt.Key.Key_Escape)
            key = escape if escape in keys else keys[0] if keys else None
            text = translate('OpenLP.SlideController', 'The shared screen is hidden.')
            if key:
                name = key.toString(QtGui.QKeySequence.SequenceFormat.NativeText)
                text = translate('OpenLP.SlideController',
                                 'The shared screen is hidden. Press {key} again to show it.').format(key=name)
            self.hidden_label.setText(text)
        self.hidden_bar.setVisible(is_hidden)

    def close_displays(self):
        """
        Close all open displays
        """
        self._close_displays(self.displays)
        self.displays = []

    @staticmethod
    def _close_displays(displays):
        """
        Close some displays
        """
        for display in displays:
            display.deregister_display()
            display.setParent(None)
            display.close()

    @property
    def display(self):
        return self.displays[0] if self.displays else None

    @property
    def ndi_displays(self):
        """The outputs for the livestream which show the slides"""
        return [display for display in self.displays if isinstance(display, NdiDisplay)]

    @property
    def current_hide_mode(self):
        return self._current_hide_mode

    def setup_ui(self):
        """
        Initialise the UI elements of the controller
        """
        try:
            self.ratio = self.screens.current.display_geometry.width() / self.screens.current.display_geometry.height()
        except ZeroDivisionError:
            self.ratio = 1
        self.process_queue_lock = Lock()
        self.slide_selected_lock = Lock()
        self.timer_id = 0
        self.song_edit = False
        self.selected_row = 0
        self.service_item = None
        self.slide_limits = None
        self.update_slide_limits()
        self.panel = QtWidgets.QWidget(self.main_window.control_splitter)
        self.panel.setObjectName('live_panel' if self.is_live else 'preview_panel')
        self.slide_list = {}
        self.slide_count = 0
        self.ignore_toolbar_resize_events = False
        # Layout for holding panel
        self.panel_layout = QtWidgets.QVBoxLayout(self.panel)
        self.panel_layout.setSpacing(0)
        self.panel_layout.setContentsMargins(0, 0, 0, 0)
        # Type label at the top of the slide controller with icon
        self.top_label_horizontal = QtWidgets.QHBoxLayout()
        self.panel_layout.addLayout(self.top_label_horizontal)
        self.top_label_horizontal.setContentsMargins(4, 4, 4, 4)
        self.top_label_horizontal.setSpacing(10)
        self.type_label = QtWidgets.QLabel(self.panel)
        self.type_label.setObjectName('panel_badge')
        if self.is_live:
            self.type_label.setText(UiStrings().Live)
        else:
            self.type_label.setText(UiStrings().Preview)
        # Info label for the title of the current item, at the top of the slide controller
        self.info_label = InfoLabel(self.panel)
        self.info_label.setObjectName('panel_title')
        self.info_label.setSizePolicy(QtWidgets.QSizePolicy.Policy.Ignored, QtWidgets.QSizePolicy.Policy.Preferred)
        # Does the audience see the item, or a black screen, or the desktop?
        self.live_dot = None
        # The other program has closed the show by itself
        self.is_show_lost = False
        if self.is_live:
            self.live_dot = LiveDot(self.panel)
            self.top_label_horizontal.addWidget(self.live_dot)
        self.top_label_horizontal.addWidget(self.type_label)
        self.top_label_horizontal.addWidget(self.info_label, stretch=1)
        self.output_button = None
        self.output_bar = None
        self.hidden_bar = None
        if self.is_live:
            self.projector_action = create_action(self, 'projectorOutput',
                                                  text=translate('OpenLP.SlideController', 'Projector Output'),
                                                  icon=UiIcons().projector, checked=True, can_shortcuts=True,
                                                  category=self.category, triggers=self.set_projector_output)
            self.output_button = QtWidgets.QToolButton(self.panel)
            self.output_button.setObjectName('output_button')
            self.output_button.setAutoRaise(True)
            self.output_button.setDefaultAction(self.projector_action)
            self.top_label_horizontal.addWidget(self.output_button)
            self.output_bar = QtWidgets.QFrame(self.panel)
            self.output_bar.setObjectName('output_bar')
            output_layout = QtWidgets.QHBoxLayout(self.output_bar)
            output_layout.setContentsMargins(8, 4, 8, 4)
            self.output_label = QtWidgets.QLabel(self.output_bar)
            self.output_label.setWordWrap(True)
            self.output_on_button = QtWidgets.QPushButton(translate('OpenLP.SlideController', 'Turn on'),
                                                          self.output_bar)
            self.output_on_button.setMinimumWidth(60)
            self.output_on_button.clicked.connect(lambda: self.set_projector_output(True))
            output_layout.addWidget(self.output_label, stretch=1)
            output_layout.addWidget(self.output_on_button)
            self.is_output_bar_closed = False
            self.close_output_button = QtWidgets.QToolButton(self.output_bar)
            self.close_output_button.setObjectName('close_output_button')
            self.close_output_button.setIcon(UiIcons().close)
            self.close_output_button.setAutoRaise(True)
            self.close_output_button.setToolTip(translate('OpenLP.SlideController', 'Hide this message. It comes back '
                                                          'when the output is turned off again.'))
            self.close_output_button.clicked.connect(self.on_close_output_bar)
            output_layout.addWidget(self.close_output_button)
            self.hidden_bar = QtWidgets.QFrame(self.panel)
            self.hidden_bar.setObjectName('hidden_bar')
            hidden_layout = QtWidgets.QHBoxLayout(self.hidden_bar)
            hidden_layout.setContentsMargins(8, 4, 8, 4)
            self.hidden_label = QtWidgets.QLabel(self.hidden_bar)
            self.hidden_label.setWordWrap(True)
            self.show_again_button = QtWidgets.QPushButton(translate('OpenLP.SlideController', 'Show it again'),
                                                           self.hidden_bar)
            self.show_again_button.setMinimumWidth(60)
            self.show_again_button.clicked.connect(lambda: self.set_hide_mode(None))
            hidden_layout.addWidget(self.hidden_label, stretch=1)
            hidden_layout.addWidget(self.show_again_button)
            self.hidden_bar.hide()
            Registry().register_function('projector_output_changed', self.on_projector_output_changed)
        self.edited_bar = QtWidgets.QFrame(self.panel)
        self.edited_bar.setObjectName('edited_bar')
        edited_layout = QtWidgets.QHBoxLayout(self.edited_bar)
        edited_layout.setContentsMargins(8, 4, 8, 4)
        edited_label = QtWidgets.QLabel(translate('OpenLP.SlideController', 'This item has been changed. What the '
                                                  'audience sees is still the previous version.'), self.edited_bar)
        edited_label.setWordWrap(True)
        self.update_live_button = QtWidgets.QPushButton(translate('OpenLP.SlideController', 'Update live'),
                                                        self.edited_bar)
        self.update_live_button.clicked.connect(self.on_update_live)
        edited_layout.addWidget(edited_label, stretch=1)
        edited_layout.addWidget(self.update_live_button)
        self.update_live_button.setMinimumWidth(60)
        self.edited_bar.hide()
        self.pause_bar = QtWidgets.QFrame(self.panel)
        self.pause_bar.setObjectName('pause_bar')
        pause_layout = QtWidgets.QHBoxLayout(self.pause_bar)
        pause_layout.setContentsMargins(8, 4, 8, 4)
        self.pause_label = QtWidgets.QLabel(self.pause_bar)
        self.pause_label.setWordWrap(True)
        self.resume_button = QtWidgets.QPushButton(UiIcons().play, translate('OpenLP.SlideController', 'Resume'),
                                                   self.pause_bar)
        self.resume_button.setToolTip(translate('OpenLP.SlideController', 'Go on with the presentation at the slide '
                                                'where it was'))
        self.resume_button.clicked.connect(self.resume_presentation)
        self.close_pause_button = QtWidgets.QToolButton(self.pause_bar)
        self.close_pause_button.setIcon(UiIcons().close)
        self.close_pause_button.setAutoRaise(True)
        self.close_pause_button.setToolTip(translate('OpenLP.SlideController', 'The presentation is over'))
        self.close_pause_button.clicked.connect(self.forget_paused)
        pause_layout.addWidget(self.pause_label, stretch=1)
        pause_layout.addWidget(self.resume_button)
        pause_layout.addWidget(self.close_pause_button)
        self.pause_bar.hide()
        self.fit_bar = QtWidgets.QFrame(self.panel)
        self.fit_bar.setObjectName('fit_bar')
        fit_layout = QtWidgets.QGridLayout(self.fit_bar)
        fit_layout.setContentsMargins(8, 4, 8, 4)
        self.fit_label = QtWidgets.QLabel(self.fit_bar)
        self.fit_label.setWordWrap(True)
        self.use_size_button = QtWidgets.QPushButton(self.fit_bar)
        self.use_size_button.clicked.connect(self.on_use_recommended_size)
        self.autosize_button = QtWidgets.QPushButton(translate('OpenLP.SlideController', 'Adapt automatically'),
                                                     self.fit_bar)
        self.autosize_button.setToolTip(translate('OpenLP.SlideController', 'The theme makes the text smaller only for '
                                                  'the verses which need it'))
        self.autosize_button.clicked.connect(self.on_use_autosize)
        self.close_fit_button = QtWidgets.QToolButton(self.fit_bar)
        self.close_fit_button.setIcon(UiIcons().close)
        self.close_fit_button.setAutoRaise(True)
        self.close_fit_button.setToolTip(translate('OpenLP.SlideController', 'Leave it as it is'))
        self.close_fit_button.clicked.connect(self.on_close_fit_bar)
        fit_layout.addWidget(self.fit_label, 0, 0, 1, 3)
        fit_layout.addWidget(self.close_fit_button, 0, 3, QtCore.Qt.AlignmentFlag.AlignTop)
        fit_layout.addWidget(self.use_size_button, 1, 0)
        fit_layout.addWidget(self.autosize_button, 1, 1)
        fit_layout.setColumnStretch(2, 1)
        # They can be cut off, and then the tooltip has the whole text
        self.use_size_button.setMinimumWidth(60)
        self.autosize_button.setMinimumWidth(60)
        self.fit_bar.hide()
        self.fit_timer = QtCore.QTimer(self)
        self.fit_timer.setSingleShot(True)
        # The slide which was chosen goes first
        self.fit_timer.setInterval(400)
        self.fit_timer.timeout.connect(self.check_sizes)
        self.verse_bar = VerseOrderBar(self.panel)
        self.verse_bar.hide()
        self.verse_bar.verse_clicked.connect(self.on_verse_clicked)
        self.verse_bar.order_changed.connect(self.on_verse_order_changed)
        self.verse_bar.save_requested.connect(self.on_save_verse_order)
        self.verse_bar.reset_requested.connect(self.on_reset_verse_order)
        Registry().register_function('songs_config_updated', self.update_verse_bar)
        # The pictures of what another program shows are taken once it has done its transition
        self.capture_timer = QtCore.QTimer(self)
        self.capture_timer.setSingleShot(True)
        self.capture_timer.timeout.connect(self.on_capture_timer)
        # What the video in the slide of another program does, or None
        self.media_status = None
        # How many of the animations of the slide have been seen
        self.step_status = None
        self.media_bar = None
        self.told_time = QtCore.QElapsedTimer()
        if self.is_live:
            self.media_bar = MediaBar(self.panel)
            self.media_bar.requested.connect(self.control_media)
            self.show_bar = ShowBar(self.panel)
            self.show_bar.stop_requested.connect(self.interrupt)
            self.show_bar.resume_requested.connect(lambda: self.set_interrupted(False))
            self.show_bar.restart_requested.connect(self.restart_presentation)
            self.show_bar.mute_requested.connect(self.set_show_muted)
            self.show_bar.close_requested.connect(self.close_presentation)
            self.zoom = SlideZoom(self)
            self.show_picture_taker = ShowPicture(self)
            self.show_picture_taker.taken.connect(self.zoom.set_picture)
            self.show_picture_taker.changed.connect(self.on_show_picture)
            self.slidecontroller_changed.connect(self.update_live_dot)
            Registry().register_function('slidecontroller_live_running', self.on_show_running)
            Registry().register_function('slidecontroller_live_media', self.set_media_status)
            Registry().register_function('slidecontroller_live_steps', self.set_step_status)
        # Splitter
        self.splitter = QtWidgets.QSplitter(self.panel)
        self.splitter.setOrientation(QtCore.Qt.Orientation.Vertical)
        self.panel_layout.addWidget(self.splitter)
        # Actual controller section
        self.controller = QtWidgets.QWidget(self.splitter)
        self.controller.setGeometry(QtCore.QRect(0, 0, 100, 536))
        self.controller.setSizePolicy(QtWidgets.QSizePolicy(QtWidgets.QSizePolicy.Policy.Preferred,
                                                            QtWidgets.QSizePolicy.Policy.Expanding))
        self.controller_layout = QtWidgets.QVBoxLayout(self.controller)
        self.controller_layout.setSpacing(0)
        self.controller_layout.setContentsMargins(0, 0, 0, 0)
        # These bars come and go with the items. The list gives them the room, so that the picture below never changes
        # its size, which could be seen.
        self.notices_layout = QtWidgets.QVBoxLayout()
        # Every notice stands alone. A margin would stay without any of them.
        self.notices_layout.setSpacing(6)
        self.notices_layout.setContentsMargins(0, 0, 0, 0)
        self.controller_layout.addLayout(self.notices_layout)
        for bar in (self.output_bar, self.hidden_bar, self.show_bar, self.edited_bar, self.pause_bar, self.fit_bar):
            if bar is not None:
                self.notices_layout.addWidget(bar)
        for bar in (self.verse_bar, self.media_bar):
            if bar is not None:
                self.controller_layout.addWidget(bar)
        # Controller list view
        self.preview_widget = ListPreviewWidget(self, self.ratio)
        self.controller_layout.addWidget(self.preview_widget)
        # Build the full toolbar
        self.toolbar = OpenLPToolbar(self)
        self.toolbar.setObjectName('slide_controller_toolbar')
        # When it does not fit, Qt puts the last buttons in a menu
        size_toolbar_policy = QtWidgets.QSizePolicy(QtWidgets.QSizePolicy.Policy.Maximum,
                                                    QtWidgets.QSizePolicy.Policy.Fixed)
        size_toolbar_policy.setHorizontalStretch(0)
        size_toolbar_policy.setVerticalStretch(0)
        size_toolbar_policy.setHeightForWidth(self.toolbar.sizePolicy().hasHeightForWidth())
        self.toolbar.setSizePolicy(size_toolbar_policy)
        self.previous_item = create_action(self, 'previousItem_' + self.type_prefix,
                                           text=translate('OpenLP.SlideController', 'Previous Slide'),
                                           icon=UiIcons().arrow_up,
                                           tooltip=translate('OpenLP.SlideController', 'Move to previous.'),
                                           can_shortcuts=True,
                                           context=QtCore.Qt.ShortcutContext.WidgetWithChildrenShortcut,
                                           category=self.category, triggers=self.on_previous_lines)
        self.toolbar.addAction(self.previous_item)
        self.next_item = create_action(self, 'nextItem_' + self.type_prefix,
                                       text=translate('OpenLP.SlideController', 'Next Slide'),
                                       icon=UiIcons().arrow_down,
                                       tooltip=translate('OpenLP.SlideController', 'Move to next.'),
                                       can_shortcuts=True, context=QtCore.Qt.ShortcutContext.WidgetWithChildrenShortcut,
                                       category=self.category, triggers=self.on_slide_selected_next_action)
        self.toolbar.addAction(self.next_item)
        self.toolbar.addSeparator()
        self.controller_type = DisplayControllerType.Preview
        self._current_hide_mode = None
        self.update_live_dot()
        if self.is_live:
            self.controller_type = DisplayControllerType.Live
            self.slide_changed_time = datetime.datetime.now()
            self.fetching_screenshot = False
            self.screen_capture = None
            # Hide Menu
            self.hide_menu = QtWidgets.QToolButton(self.toolbar)
            self.hide_menu.setObjectName('hide_menu')
            self.hide_menu.setText(translate('OpenLP.SlideController', 'Hide'))
            self.hide_menu.setPopupMode(QtWidgets.QToolButton.ToolButtonPopupMode.MenuButtonPopup)
            self.hide_menu.setMenu(QtWidgets.QMenu(translate('OpenLP.SlideController', 'Hide'), self.toolbar))
            self.toolbar.add_toolbar_widget(self.hide_menu)
            # The order of the blank to modes in Shortcuts list comes from here.
            self.show_screen = create_action(self, 'showScreen',
                                             text=translate('OpenLP.SlideController', 'Show Presentation'),
                                             icon=UiIcons().get_icon_variant_selected('live_presentation'),
                                             checked=False, can_shortcuts=True, category=self.category,
                                             triggers=self.on_show_display)
            self.theme_screen = create_action(self, 'themeScreen',
                                              text=translate('OpenLP.SlideController', 'Show Theme'),
                                              icon=UiIcons().get_icon_variant_selected('live_theme'),
                                              checked=False, can_shortcuts=True, category=self.category,
                                              triggers=self.on_toggle_theme)
            self.blank_screen = create_action(self, 'blankScreen',
                                              text=translate('OpenLP.SlideController', 'Show Black'),
                                              icon=UiIcons().get_icon_variant_selected('live_black'),
                                              checked=False, can_shortcuts=True, category=self.category,
                                              triggers=self.on_toggle_blank)
            self.desktop_screen = create_action(self, 'desktopScreen',
                                                text=translate('OpenLP.SlideController', 'Show Desktop'),
                                                icon=UiIcons().get_icon_variant_selected('live_desktop'),
                                                checked=False, can_shortcuts=True, category=self.category,
                                                triggers=self.on_toggle_desktop)
            self.hide_menu.setDefaultAction(self.show_screen)
            self.hide_menu.menu().addAction(self.show_screen)
            self.hide_menu.menu().addAction(self.theme_screen)
            self.hide_menu.menu().addAction(self.blank_screen)
            self.hide_menu.menu().addAction(self.desktop_screen)
            # Wide menu of display control buttons.
            self.show_screen_button = QtWidgets.QToolButton(self.toolbar)
            self.show_screen_button.setObjectName('show_screen_button')
            self.toolbar.add_toolbar_widget(self.show_screen_button)
            self.show_screen_button.setDefaultAction(self.show_screen)
            self.theme_screen_button = QtWidgets.QToolButton(self.toolbar)
            self.theme_screen_button.setObjectName('theme_screen_button')
            self.toolbar.add_toolbar_widget(self.theme_screen_button)
            self.theme_screen_button.setDefaultAction(self.theme_screen)
            self.blank_screen_button = QtWidgets.QToolButton(self.toolbar)
            self.blank_screen_button.setObjectName('blank_screen_button')
            self.toolbar.add_toolbar_widget(self.blank_screen_button)
            self.blank_screen_button.setDefaultAction(self.blank_screen)
            self.desktop_screen_button = QtWidgets.QToolButton(self.toolbar)
            self.desktop_screen_button.setObjectName('desktop_screen_button')
            self.toolbar.add_toolbar_widget(self.desktop_screen_button)
            self.desktop_screen_button.setDefaultAction(self.desktop_screen)
            self.toolbar.add_toolbar_action('loop_separator', separator=True)
            # Play Slides Menu
            self.play_slides_menu = QtWidgets.QToolButton(self.toolbar)
            self.play_slides_menu.setObjectName('play_slides_menu')
            self.play_slides_menu.setText(translate('OpenLP.SlideController', 'Play Slides'))
            self.play_slides_menu.setPopupMode(QtWidgets.QToolButton.ToolButtonPopupMode.MenuButtonPopup)
            self.play_slides_menu.setMenu(QtWidgets.QMenu(translate('OpenLP.SlideController', 'Play Slides'),
                                                          self.toolbar))
            self.toolbar.add_toolbar_widget(self.play_slides_menu)
            self.play_slides_loop = create_action(self, 'playSlidesLoop', text=UiStrings().PlaySlidesInLoop,
                                                  icon=UiIcons().get_icon_variant_selected('loop'), checked=False,
                                                  can_shortcuts=True, category=self.category,
                                                  triggers=self.on_play_slides_loop)
            self.play_slides_once = create_action(self, 'playSlidesOnce', text=UiStrings().PlaySlidesToEnd,
                                                  icon=UiIcons().get_icon_variant_selected('play_slides'),
                                                  checked=False, can_shortcuts=True, category=self.category,
                                                  triggers=self.on_play_slides_once)
            if self.settings.value('advanced/slide limits') == SlideLimits.Wrap:
                self.play_slides_menu.setDefaultAction(self.play_slides_loop)
            else:
                self.play_slides_menu.setDefaultAction(self.play_slides_once)
            self.play_slides_menu.menu().addAction(self.play_slides_loop)
            self.play_slides_menu.menu().addAction(self.play_slides_once)
            # Loop Delay Spinbox
            self.delay_spin_box = QtWidgets.QSpinBox()
            self.delay_spin_box.setObjectName('delay_spin_box')
            self.delay_spin_box.setRange(1, 180)
            self.delay_spin_box.setSuffix(' {unit}'.format(unit=UiStrings().Seconds))
            self.delay_spin_box.setToolTip(translate('OpenLP.SlideController', 'Delay between slides in seconds.'))
            self.receive_spin_delay()
            self.toolbar.add_toolbar_widget(self.delay_spin_box)
            self.freeze_action = self.toolbar.add_toolbar_action(
                'freezeScreen', icon=UiIcons().pause, checked=False,
                text=translate('OpenLP.SlideController', 'Pause the shared screen'),
                tooltip=translate('OpenLP.SlideController', 'Pause the shared screen: the audience keeps seeing the '
                                  'last picture, without sound.'), triggers=self.on_freeze)
            self.toolbar.set_widget_visible('freezeScreen', False)
        else:
            self.toolbar.add_toolbar_action('goLive', icon=UiIcons().live,
                                            text=translate('OpenLP.SlideController', 'Go Live'),
                                            tooltip=translate('OpenLP.SlideController', 'Move to live.'),
                                            triggers=self.on_go_live)
            self.toolbar.add_toolbar_action('addToService', icon=UiIcons().add,
                                            text=translate('OpenLP.SlideController', 'Add to Service'),
                                            tooltip=translate('OpenLP.SlideController', 'Add to Service.'),
                                            triggers=self.on_preview_add_to_service)
            self.toolbar.addSeparator()
            self.version_button = QtWidgets.QToolButton(self.toolbar)
            self.version_button.setObjectName('version_button')
            self.version_button.setIcon(UiIcons().clone)
            self.version_button.setToolButtonStyle(QtCore.Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
            self.version_button.setToolTip(translate('OpenLP.SlideController', 'Choose the version of the song which '
                                                     'you want to edit or to show'))
            self.version_button.setPopupMode(QtWidgets.QToolButton.ToolButtonPopupMode.InstantPopup)
            self.version_button.setMenu(QtWidgets.QMenu(self.version_button))
            self.version_button.menu().aboutToShow.connect(self.fill_version_menu)
            self.toolbar.add_toolbar_widget(self.version_button)
            self.toolbar.set_widget_visible('version_button', False)
            self.toolbar.add_toolbar_action('editSong', icon=UiIcons().edit,
                                            text=translate('OpenLP.SlideController', 'Edit Song'),
                                            tooltip=translate('OpenLP.SlideController',
                                                              'Edit and reload song preview.'),
                                            triggers=self.on_edit_song)
            self.edit_verse_action = self.toolbar.add_toolbar_action(
                'editPreviewVerse', icon=UiIcons().text, text=translate('OpenLP.SlideController', 'Quick Edit'),
                tooltip=translate('OpenLP.SlideController', 'Edit just the selected verse.'), can_shortcuts=True,
                context=QtCore.Qt.ShortcutContext.WidgetShortcut, category=self.category,
                triggers=self.on_edit_verse)
            self.toolbar.add_toolbar_action('clear', icon=UiIcons().delete,
                                            text=translate('OpenLP.SlideController', 'Clear the preview'),
                                            tooltip=translate('OpenLP.SlideController',
                                                              'Clear'),
                                            triggers=self.on_clear)
        self.translate_button = QtWidgets.QToolButton(self.toolbar)
        self.translate_button.setObjectName('translate_button')
        self.translate_button.setIcon(UiIcons().translate)
        self.translate_button.setText(translate('OpenLP.SlideController', 'Translation'))
        self.translate_button.setAccessibleName(translate('OpenLP.SlideController', 'Show Translation'))
        self.translate_button.setCheckable(True)
        self.translate_button.setPopupMode(QtWidgets.QToolButton.ToolButtonPopupMode.MenuButtonPopup)
        self.translate_button.setMenu(QtWidgets.QMenu(self.translate_button))
        self.translate_button.menu().aboutToShow.connect(self.fill_translate_menu)
        self.translate_button.clicked.connect(self.on_translate_clicked)
        self.toolbar.add_toolbar_widget(self.translate_button)
        self.toolbar.set_widget_visible('translate_button', False)
        self.split_button = QtWidgets.QToolButton(self.toolbar)
        self.split_button.setObjectName('split_button')
        self.split_button.setIcon(UiIcons().split_text)
        self.split_button.setText(translate('OpenLP.SlideController', 'Lines per slide'))
        self.split_button.setToolTip(translate('OpenLP.SlideController', 'Lines per slide'))
        self.split_button.setPopupMode(QtWidgets.QToolButton.ToolButtonPopupMode.InstantPopup)
        self.split_button.setMenu(QtWidgets.QMenu(self.split_button))
        self.split_button.menu().aboutToShow.connect(self.fill_split_menu)
        self.toolbar.add_toolbar_widget(self.split_button)
        self.toolbar.set_widget_visible('split_button', False)
        self.controller_layout.addWidget(self.toolbar)
        # Build a Media ToolBar
        self.mediabar = MediaToolbar(self)
        self.mediabar.identification_label.setText(translate('OpenLP.SlideController', 'Media'))
        self.mediabar.on_action = lambda *args: self.send_to_plugins(*args)
        self.controller_layout.addWidget(self.mediabar)
        self.mediabar.setVisible(False)
        if self.is_live:
            self.show_translation_action = create_action(
                self, 'showTranslation', icon=UiIcons().translate,
                text=translate('OpenLP.SlideController', 'Show Translation'),
                tooltip=translate('OpenLP.SlideController', 'Show or hide the translation.'), can_shortcuts=True,
                context=QtCore.Qt.ShortcutContext.WindowShortcut, category=self.category,
                triggers=self.on_translate_clicked)
            self.controller.addAction(self.show_translation_action)
            self.new_song_menu()
            self.toolbar.add_toolbar_widget(self.song_menu)
            self.toolbar.set_widget_visible('song_menu', False)
        # Screen preview area
        self.preview_frame = QtWidgets.QFrame(self.splitter)
        self.preview_frame.setGeometry(QtCore.QRect(0, 0, 300, int(300 * self.ratio)))
        self.preview_frame.setMinimumHeight(60)
        self.preview_frame.setSizePolicy(QtWidgets.QSizePolicy(QtWidgets.QSizePolicy.Policy.Ignored,
                                                               QtWidgets.QSizePolicy.Policy.Ignored,
                                                               QtWidgets.QSizePolicy.ControlType.Label))
        self.preview_frame.setFrameShape(QtWidgets.QFrame.Shape.StyledPanel)
        self.preview_frame.setFrameShadow(QtWidgets.QFrame.Shadow.Sunken)
        self.preview_frame.setObjectName('preview_frame')
        self.slide_layout = AspectRatioLayout(self.preview_frame, self.ratio)
        self.slide_layout.margin = 8
        self.slide_layout.setSpacing(0)
        self.slide_layout.setObjectName('SlideLayout')
        # Set up the preview display
        self.preview_display = DisplayWindow(self, window_title='Live' if self.is_live else 'Preview')
        if self.is_live:
            self.preview_display.add_logo(PROJECTOR)
        self.slide_layout.addWidget(self.preview_display)
        self.slide_layout.resize.connect(self.on_preview_resize)
        # Over the preview display, for a video which comes from somewhere else. See show_video.
        self.preview_video = None
        # Actual preview screen
        if self.is_live:
            self.current_shortcut = ''
            self.previous_lines, self.next_lines = [
                create_action(self, name, text=text, can_shortcuts=True, category=self.category, triggers=trigger,
                              context=QtCore.Qt.ShortcutContext.WidgetWithChildrenShortcut)
                for name, text, trigger in (
                    ('previousLines', translate('OpenLP.SlideController', 'Previous Lines of the Livestream'),
                     self.on_previous_lines),
                    ('nextLines', translate('OpenLP.SlideController', 'Next Lines of the Livestream'),
                     self.on_next_lines))]
            self.controller.addActions([self.previous_lines, self.next_lines])
            self.shortcut_timer = QtCore.QTimer()
            self.shortcut_timer.setObjectName('shortcut_timer')
            self.shortcut_timer.setSingleShot(True)
            shortcuts = [
                {'key': 'V', 'configurable': True, 'text': translate('OpenLP.SlideController', 'Go to "Verse"')},
                {'key': 'C', 'configurable': True, 'text': translate('OpenLP.SlideController', 'Go to "Chorus"')},
                {'key': 'B', 'configurable': True, 'text': translate('OpenLP.SlideController', 'Go to "Bridge"')},
                {'key': 'P', 'configurable': True,
                 'text': translate('OpenLP.SlideController', 'Go to "Pre-Chorus"')},
                {'key': 'I', 'configurable': True, 'text': translate('OpenLP.SlideController', 'Go to "Intro"')},
                {'key': 'E', 'configurable': True, 'text': translate('OpenLP.SlideController', 'Go to "Ending"')},
                {'key': 'O', 'configurable': True, 'text': translate('OpenLP.SlideController', 'Go to "Other"')}
            ]
            shortcuts.extend([{'key': str(number)} for number in range(10)])
            self.controller.addActions([create_action(self, 'shortcutAction_{key}'.format(key=s['key']),
                                                      text=s.get('text'),
                                                      can_shortcuts=True,
                                                      context=QtCore.Qt.ShortcutContext.WidgetWithChildrenShortcut,
                                                      category=self.category if s.get('configurable') else None,
                                                      triggers=self._slide_shortcut_activated) for s in shortcuts])
            self.shortcut_timer.timeout.connect(self._slide_shortcut_activated)
        # Signals
        self.preview_widget.clicked.connect(self.on_slide_selected)
        self.preview_widget.verticalHeader().sectionClicked.connect(self.on_slide_selected)
        if self.is_live:
            self.preview_widget.resize_event.connect(self.on_controller_size_changed)
            # Need to use event as called across threads and UI is updated
            self.slidecontroller_toggle_display.connect(self.toggle_display)
            Registry().register_function('slidecontroller_live_spin_delay', self.receive_spin_delay)
            self.toolbar.set_widget_visible(LOOP_LIST, False)
            self.toolbar.set_widget_visible(WIDE_MENU, False)
            self.set_live_hot_keys(self)
            self.__add_actions_to_widget(self.controller)
            self.edit_verse_action = create_action(self, 'editLiveVerse',
                                                   text=translate('OpenLP.SlideController', 'Quick Edit'),
                                                   icon=UiIcons().edit,
                                                   can_shortcuts=True,
                                                   context=QtCore.Qt.ShortcutContext.WidgetShortcut,
                                                   category=self.category, triggers=self.on_edit_verse)
            self.preview_widget.addAction(self.edit_verse_action)
            self.preview_widget.setContextMenuPolicy(QtCore.Qt.ContextMenuPolicy.CustomContextMenu)
            self.preview_widget.customContextMenuRequested.connect(self.on_slide_menu)
            self.preview_widget.doubleClicked.connect(self.on_edit_verse)
        else:
            self.preview_widget.doubleClicked.connect(self.on_preview_double_click)
            self.preview_widget.addAction(self.edit_verse_action)
            self.preview_widget.setContextMenuPolicy(QtCore.Qt.ContextMenuPolicy.CustomContextMenu)
            self.preview_widget.customContextMenuRequested.connect(self.on_slide_menu)
            self.toolbar.set_widget_visible('editSong', False)
            self.toolbar.set_widget_visible('editPreviewVerse', False)
            self.toolbar.set_widget_visible('clear', False)
            self.controller.addActions([self.next_item, self.previous_item])
        Registry().register_function('slidecontroller_{text}_stop_loop'.format(text=self.type_prefix),
                                     self.on_stop_loop)
        Registry().register_function('slidecontroller_{text}_change'.format(text=self.type_prefix),
                                     self.on_slide_change)
        Registry().register_function('slidecontroller_{text}_blank'.format(text=self.type_prefix),
                                     self.on_blank_display)
        Registry().register_function('slidecontroller_{text}_unblank'.format(text=self.type_prefix),
                                     self.on_slide_unblank)
        Registry().register_function('slidecontroller_update_slide_limits', self.update_slide_limits)
        Registry().register_function('slidecontroller_preview_display_show_display', self.preview_display.show_display)
        getattr(self, 'slidecontroller_{text}_set'.format(text=self.type_prefix)).connect(self.on_slide_selected_index)
        getattr(self, 'slidecontroller_{text}_next'.format(text=self.type_prefix)).connect(self.on_next_lines)
        # NOTE: {} used to keep line length < maxline
        getattr(self,
                'slidecontroller_{}_previous'.format(self.type_prefix)).connect(self.on_previous_lines)
        if self.is_live:
            getattr(self, 'slidecontroller_live_clear').connect(self.on_clear)
            self.mediacontroller_live_play.connect(self.media_controller.on_media_play)
            self.mediacontroller_live_pause.connect(self.media_controller.on_media_pause)
            self.mediacontroller_live_stop.connect(self.media_controller.on_media_stop)
        else:
            getattr(self, 'slidecontroller_preview_clear').connect(self.on_clear)

    def new_song_menu(self):
        """
        Rebuild the song menu object from scratch.
        """
        # Build the Song Toolbar
        self.song_menu = QtWidgets.QToolButton(self.toolbar)
        self.song_menu.setObjectName('song_menu')
        self.song_menu.setText(translate('OpenLP.SlideController', 'Go To'))
        self.song_menu.setPopupMode(QtWidgets.QToolButton.ToolButtonPopupMode.InstantPopup)
        self.song_menu.setMenu(QtWidgets.QMenu(translate('OpenLP.SlideController', 'Go To'), self.toolbar))

    def _raise_displays(self):
        for display in self.displays:
            display.raise_()

    def _slide_shortcut_activated(self):
        """
        Called, when a shortcut has been activated to jump to a chorus, verse, etc.

        **Note**: This implementation is based on shortcuts. But it rather works like "key sequences". You have to
        press one key after the other and **not** at the same time.
        For example to jump to "V3" you have to press "V" and afterwards but within a time frame of 350ms
        you have to press "3".
        """
        try:
            from openlp.plugins.songs.lib import VerseType
            is_songs_plugin_available = True
        except ImportError:
            class VerseType(object):
                """
                This empty class is mostly just to satisfy Python, PEP8 and PyCharm
                """
                pass

            is_songs_plugin_available = False
        sender_name = self.sender().objectName()
        verse_type = sender_name[15:] if sender_name[:15] == 'shortcutAction_' else ''
        if is_songs_plugin_available:
            if verse_type == 'V':
                self.current_shortcut = VerseType.translated_tags[VerseType.Verse]
            elif verse_type == 'C':
                self.current_shortcut = VerseType.translated_tags[VerseType.Chorus]
            elif verse_type == 'B':
                self.current_shortcut = VerseType.translated_tags[VerseType.Bridge]
            elif verse_type == 'P':
                self.current_shortcut = VerseType.translated_tags[VerseType.PreChorus]
            elif verse_type == 'I':
                self.current_shortcut = VerseType.translated_tags[VerseType.Intro]
            elif verse_type == 'E':
                self.current_shortcut = VerseType.translated_tags[VerseType.Ending]
            elif verse_type == 'O':
                self.current_shortcut = VerseType.translated_tags[VerseType.Other]
            elif verse_type.isnumeric():
                self.current_shortcut += verse_type
            self.current_shortcut = self.current_shortcut.upper()
        elif verse_type.isnumeric():
            self.current_shortcut += verse_type
        elif verse_type:
            self.current_shortcut = verse_type
        keys = list(self.slide_list.keys())
        matches = [match for match in keys if match.startswith(self.current_shortcut)]
        if len(matches) == 1:
            self.shortcut_timer.stop()
            self.current_shortcut = ''
            self.preview_widget.change_slide(self.slide_list[matches[0]])
            self.slide_selected()
        elif sender_name != 'shortcut_timer':
            # Start the time as we did not have any match.
            self.shortcut_timer.start(350)
        else:
            # The timer timed out.
            if self.current_shortcut in keys:
                # We had more than one match for example "V1" and "V10", but
                # "V1" was the slide we wanted to go.
                self.preview_widget.change_slide(self.slide_list[self.current_shortcut])
                self.slide_selected()
            # Reset the shortcut.
            self.current_shortcut = ''

    def send_to_plugins(self, *args):
        """
        This is the generic function to send signal for control widgets, created from within other plugins
        This function is needed to catch the current controller

        :param args: Arguments to send to the plugins
        """
        sender = self.sender().objectName() if self.sender().objectName() else self.sender().text()
        controller = self
        Registry().execute('{text}'.format(text=sender), [controller, args])

    def set_live_hot_keys(self, parent=None):
        """
        Set the live hotkeys

        :param parent: The parent UI object for actions to be added to.
        """
        self.previous_service = create_action(parent, 'previousService',
                                              text=translate('OpenLP.SlideController', 'Previous Service'),
                                              can_shortcuts=True,
                                              context=QtCore.Qt.ShortcutContext.WidgetWithChildrenShortcut,
                                              category=self.category,
                                              triggers=self.service_previous)
        self.next_service = create_action(parent, 'nextService',
                                          text=translate('OpenLP.SlideController', 'Next Service'),
                                          can_shortcuts=True,
                                          context=QtCore.Qt.ShortcutContext.WidgetWithChildrenShortcut,
                                          category=self.category,
                                          triggers=self.service_next)

    def toggle_display(self, action):
        """
        Toggle the display settings triggered from remote messages.

        :param action: The blank action to be processed.
        """
        if action == 'blank' or action == 'hide':
            self.set_hide_mode(HideMode.Blank)
        elif action == 'theme':
            self.set_hide_mode(HideMode.Theme)
        elif action == 'desktop':
            self.set_hide_mode(HideMode.Screen)
        elif action == 'show':
            self.set_hide_mode(None)

    def service_previous(self):
        """
        Live event to select the previous service item from the service manager.
        """
        self.keypress_queue.append(ServiceItemAction.Previous)
        self._process_queue()

    def service_next(self):
        """
        Live event to select the next service item from the service manager.
        """
        self.keypress_queue.append(ServiceItemAction.Next)
        self._process_queue()

    def _process_queue(self):
        """
        Process the service item request queue.  The key presses can arrive
        faster than the processing so implement a FIFO queue.
        """
        # Make sure only one thread get in here. Just return if already locked.
        if self.keypress_queue and self.process_queue_lock.acquire(False):
            while len(self.keypress_queue):
                keypress_command = self.keypress_queue.popleft()
                if keypress_command == ServiceItemAction.Previous:
                    self.service_manager.previous_item()
                elif keypress_command == ServiceItemAction.PreviousLastSlide:
                    # Go to the last slide of the previous item
                    self.service_manager.previous_item(last_slide=True)
                else:
                    self.service_manager.next_item()
            self.process_queue_lock.release()

    def screen_size_changed(self):
        """
        Settings dialog has changed the screen size of adjust output and screen previews.
        """
        size = self.screens.current.display_geometry.size()
        if self.is_live and self.displays:
            for display in self.displays:
                display.resize(size)
        old_preview_width = self.preview_display.size().width()
        scale = old_preview_width / size.width()
        new_preview_size = size * scale
        self.ratio = self.screens.current.display_geometry.width() / self.screens.current.display_geometry.height()
        self.preview_display.resize(new_preview_size)
        self.slide_layout.set_aspect_ratio(self.ratio)
        self.on_controller_size_changed()

    def __add_actions_to_widget(self, widget):
        """
        Add actions to the widget specified by `widget`
        This defines the controls available when Live display has stolen focus.
        Examples of this happening: Clicking anything in the live window or certain single screen mode scenarios.
        Needles to say, blank to modes should not be removed from here.
        For some reason this required a test. It may be found in test_slidecontroller.py as
        "live_stolen_focus_shortcuts_test. If you want to modify things here, you must also modify them there. (Duh)

        :param widget: The UI widget for the actions
        """
        widget.addActions([
            self.previous_item, self.next_item,
            self.previous_lines, self.next_lines,
            self.previous_service, self.next_service,
            self.show_screen,
            self.desktop_screen,
            self.theme_screen,
            self.blank_screen])

    def on_controller_size_changed(self, event=None):
        """
        Change layout of display control buttons when the controller size changes
        """
        self.log_debug('on_controller_size_changed is_event:{}'.format(event is not None))
        if self.is_live and self.ignore_toolbar_resize_events is False:
            spare_space = self.controller.width() - self.toolbar.size().width()
            if spare_space <= 0 and not self.hide_menu.isVisible():
                self.set_hide_mode_menu(narrow=True)
            # Add threshold to prevent flickering.
            elif spare_space > HIDE_MENU_THRESHOLD and self.hide_menu.isVisible() \
                    or spare_space > 0 and not self.hide_menu.isVisible():
                self.set_hide_mode_menu(narrow=False)

    def set_hide_mode_menu(self, narrow):
        """
        Set the wide or narrow hide mode menu

        :param compact: Use the narrow menu?
        """
        self.toolbar.set_widget_visible(NARROW_MENU, narrow)
        self.toolbar.set_widget_visible(WIDE_MENU, False)
        if self.service_item and self.service_item.is_text():
            self.toolbar.set_widget_visible(WIDE_MENU, not narrow)
        else:
            self.toolbar.set_widget_visible(NON_TEXT_MENU, not narrow)

    def receive_spin_delay(self):
        """
        Adjusts the value of the ``delay_spin_box`` to the given one.
        """
        self.delay_spin_box.setValue(self.settings.value('core/loop delay'))

    def update_slide_limits(self):
        """
        Updates the Slide Limits variable from the settings.
        """
        self.slide_limits = self.settings.value('advanced/slide limits')

    def enable_tool_bar(self, item):
        """
        Allows the toolbars to be reconfigured based on Controller Type and ServiceItem Type

        :param item: current service item being processed
        """
        if self.is_live:
            self.enable_live_tool_bar(item)
        else:
            self.enable_preview_tool_bar(item)

    def enable_live_tool_bar(self, item):
        """
        Allows the live toolbar to be customised

        :param item: The current service item
        """
        # Work-around for OS X, hide and then show the toolbar
        # See bug #791050
        self.toolbar.hide()
        self.mediabar.hide()
        self.song_menu.hide()
        self.toolbar.set_widget_visible(LOOP_LIST, False)
        self.toolbar.set_widget_visible('song_menu', False)
        # Set to narrow menu so we don't push the panel wider than it needs to be when adding new buttons
        self.set_hide_mode_menu(narrow=True)
        # Reset the button
        self.play_slides_once.setChecked(False)
        self.play_slides_once.setIcon(UiIcons().play_slides)
        self.play_slides_once.setText(UiStrings().PlaySlidesToEnd)
        self.play_slides_loop.setChecked(False)
        self.play_slides_loop.setIcon(UiIcons().loop)
        self.play_slides_loop.setText(UiStrings().PlaySlidesInLoop)
        if item.is_text():
            if self.settings.value('songs/display songbar') and not self.song_menu.menu().isEmpty():
                self.toolbar.set_widget_visible('song_menu', True)
        if item.is_capable(ItemCapabilities.CanLoop) and len(item.slides) > 1:
            self.toolbar.set_widget_visible(LOOP_LIST)
        self.toolbar.set_widget_visible('freezeScreen', item.name == 'screenshare')
        if item.is_media() or item.is_capable(ItemCapabilities.HasBackgroundAudio):
            self.mediabar.show()
        self.previous_item.setVisible(not item.is_media())
        self.next_item.setVisible(not item.is_media())
        # Work-around for OS X, hide and then show the toolbar
        # See bug #791050
        self.toolbar.show()

    def enable_preview_tool_bar(self, item):
        """
        Allows the Preview toolbar to be customised

        :param item: The current service item
        """
        # Work-around for OS X, hide and then show the toolbar
        # See bug #791050
        self.toolbar.hide()
        self.mediabar.hide()
        self.toolbar.set_widget_visible('editSong', False)
        self.toolbar.set_widget_visible('editPreviewVerse', self.can_edit_verse(item))
        self.toolbar.set_widget_visible('clear', True)
        self.update_version_button(item)
        if item.is_capable(ItemCapabilities.CanEdit) and item.from_plugin:
            self.toolbar.set_widget_visible('editSong')
        elif item.is_media():
            self.mediabar.show()
        self.previous_item.setVisible(not item.is_media())
        self.next_item.setVisible(not item.is_media())
        # Work-around for OS X, hide and then show the toolbar
        # See bug #791050
        self.toolbar.show()

    def refresh_service_item(self, service_item=None):
        """
        Method to update the current service item
        """
        selected_row = self.selected_row
        if not service_item:
            service_item = self.service_item
        self._process_item(service_item, selected_row, True)
        self.slide_selected()

    def add_service_item(self, item):
        """
        Method to install the service item into the controller
        Called by plugins

        :param item: The current service item
        """
        slide_no = 0
        if self.song_edit:
            slide_no = self.selected_row
        self.song_edit = False
        self._process_item(item, slide_no)

    def add_hidden_service_item(self, item, slide_no=0):
        """
        Get an item ready while the output is hidden. It stays hidden until the user shows it.

        :param item: The service item
        :param slide_no: The slide to select
        :return: False when the output is not hidden. Nothing is done in this case, as the audience would see it.
        """
        if not self.is_live or self._current_hide_mode is None:
            return False
        self.preview_widget.setFocus()
        self._process_item(item, slide_no, is_reloading=True)
        return True

    def replace_service_manager_item(self, item):
        """
        Replacement item following a remote edit.
        This action  also takes place when a song that is sent to live from Service Manager is edited.

        :param item: The current service item
        """
        if self._waiting_item and self._waiting_item[0] == item:
            # It is not shown yet, so the new version just takes its place
            self._waiting_item = (item, *self._waiting_item[1:])
        elif item == self.service_item:
            Registry().set_flag('replace service manager item', True)
            slide_no = self.preview_widget.current_slide_number()
            slide_count = len(item.display_slides) if item.is_text() else 0
            if slide_count:
                # The new version of the item may have fewer slides
                slide_no = min(get_same_row(self.service_item, item, slide_no), slide_count - 1)
            self._process_item(item, slide_no)
            Registry().set_flag('replace service manager item', False)

    def add_service_manager_item(self, item, slide_no):
        """
        Method to install the service item into the controller and request the correct toolbar for the plugin. Called by
        :class:`~openlp.core.ui.servicemanager.ServiceManager`

        :param item: The current service item
        :param slide_no: The slide number to select
        """
        # If no valid slide number is specified we take the first one, but we remember the initial value to see if we
        # should reload the song or not
        slide_num = slide_no
        if slide_no == -1:
            slide_num = self.paused_row if self.paused_item and item == self.paused_item else 0
        # If service item is the same as the current one, only change slide
        if slide_no >= 0 and item == self.service_item and not self.is_processing:
            self.preview_widget.change_slide(slide_num)
            self.slide_selected()
            self.items_shown += 1
        else:
            has_to_wait = self.is_processing
            self._process_item(item, slide_num)
            if not has_to_wait:
                self._play_slides(item)

    def _play_slides(self, item):
        """
        Start to change the slides of an item which has just been loaded, when it has to do so by itself
        """
        if not self.is_live or item != self.service_item or item.timed_slide_interval <= 0:
            return
        if item.auto_play_slides_loop:
            self.play_slides_loop.setChecked(item.auto_play_slides_loop)
            self.delay_spin_box.setValue(int(item.timed_slide_interval))
            self.on_play_slides_loop()
        elif item.auto_play_slides_once:
            self.play_slides_once.setChecked(item.auto_play_slides_once)
            self.delay_spin_box.setValue(int(item.timed_slide_interval))
            self.on_play_slides_once()

    def set_background_image(self, image_path):
        """
        Reload the theme on displays.
        """
        # Set theme for preview
        self.preview_display.set_background_image(image_path)
        # Set theme for displays
        for display in self.displays:
            display.set_background_image(image_path)

    def on_theme_changed(self, var=None):
        """
        Reloads the service item

        :param var: Unused but needed to catch the theme_update_list event
        """
        if self.service_item and self.settings.value('themes/hot reload'):
            self.render_again()

    def render_again(self):
        """
        Make the slides of the current item again because the theme is different, and stay on the same one
        """
        old_item, row = self.service_item, self.preview_widget.current_slide_number()
        new_item = copy.copy(old_item)
        if new_item.is_text():
            new_item.clear_rendered_slides()
            row = get_same_row(old_item, new_item, row)
        self._process_item(new_item, row)

    def on_text_parts_changed(self):
        """
        The text on the screen is divided in another way
        """
        if self.service_item and self.service_item.is_text():
            self.render_again()

    def fill_split_menu(self):
        """
        Show how many lines of a song a slide can have. The parts of the screen are in the settings of the themes.
        """
        menu = self.split_button.menu()
        menu.clear()
        menu.addSection(translate('OpenLP.SlideController', 'Lines per slide'))
        self._add_choices(menu, 'themes/lines per slide', [
            (count, get_lines_name(count)) for count in range(MOST_LINES + 1)])

    def _add_choices(self, menu, setting, choices):
        """
        Add the values of a setting to a menu

        :param menu: The menu
        :param setting: The name of the setting
        :param choices: Pairs with the values and their names
        """
        group = QtGui.QActionGroup(menu)
        for value, text in choices:
            action = menu.addAction(text, lambda value=value: self.set_text_parts(setting, value))
            action.setCheckable(True)
            action.setChecked(self.settings.value(setting) == value)
            group.addAction(action)
        return group.actions()

    def set_text_parts(self, setting, value):
        """
        Divide the text on the screen in another way, at once

        :param setting: The setting to change
        :param value: Its new value
        """
        if self.settings.value(setting) != value:
            self.settings.setValue(setting, value)
            Registry().execute('text_parts_changed')

    def update_fit_bar(self):
        """
        Hide what was said about the item before, and look at the new one a little later
        """
        if self.fit_bar is None:
            return
        self.fit_bar.hide()
        self.fit_timer.stop()
        item = self.service_item
        if item and item.is_text() and item.split_verses and item.title != self.closed_fit_item:
            self.fit_timer.start()
        if self.is_live:
            # The preview may have left it to this one
            self.preview_controller.update_fit_bar()

    def has_fit_bar_in_live(self):
        """
        Does the live panel tell the same about the same item? Once is enough, also when the user has closed it there.
        """
        if self.is_live:
            return False
        item, live_item = self.service_item, self.live_controller.service_item
        return bool(live_item) and live_item.is_text() and bool(live_item.split_verses) and \
            (live_item.name, live_item.title) == (item.name, item.title) and \
            live_item.get_theme_data().theme_name == item.get_theme_data().theme_name

    def check_sizes(self):
        """
        Tell which verses do not fit on one slide, and the size which would be right for all of them
        """
        item = self.service_item
        if not item or not item.is_text() or not item.split_verses:
            return
        if item.is_creating_slides or self.live_controller.service_item and \
                self.live_controller.service_item.is_creating_slides:
            self.fit_timer.start()
            return
        if self.has_fit_bar_in_live():
            return
        theme = item.get_theme_data()
        split_verses = list(item.split_verses)
        size = self.renderer.get_recommended_size(item, [text for _, text in split_verses])
        if item != self.service_item or getattr(theme, 'font_main_autosize', False) or \
                getattr(theme, 'font_main_keep_lines', False) is True:
            return
        verses = ', '.join(dict.fromkeys(verse for verse, _ in split_verses))
        self.recommended_size = size
        self.fit_theme_name = theme.theme_name
        if size:
            text = translate('OpenLP.SlideController', 'With {size} pt these verses do not fit on one slide: {verses}. '
                             'With {recommended} pt they all do.')
        else:
            text = translate('OpenLP.SlideController', 'With {size} pt these verses do not fit on one slide: {verses}. '
                             'They are too long for any readable size: it is better to split them.')
        self.fit_label.setText(text.format(size=theme.font_main_size, verses=verses, recommended=size))
        self.use_size_button.setText(translate('OpenLP.SlideController', 'Use {size} pt').format(size=size))
        self.use_size_button.setToolTip(translate('OpenLP.SlideController', 'Changes the theme "{name}", and '
                                                  'everything which uses it').format(name=theme.theme_name))
        # Without any theme there is nothing to change
        has_theme = theme.theme_name in self.theme_manager.get_theme_names()
        self.use_size_button.setVisible(bool(size) and has_theme)
        self.autosize_button.setVisible(has_theme)
        self.fit_bar.show()

    def on_close_fit_bar(self):
        """
        The slides are fine for the user
        """
        self.closed_fit_item = self.service_item.title if self.service_item else None
        self.fit_bar.hide()

    def on_use_recommended_size(self):
        """
        Make the text of the theme smaller
        """
        self.fit_bar.hide()
        self.theme_manager.change_theme(self.fit_theme_name, font_main_size=self.recommended_size)

    def on_use_autosize(self):
        """
        Let the theme adapt the text to every verse
        """
        self.fit_bar.hide()
        self.theme_manager.change_theme(self.fit_theme_name, font_main_autosize=True)

    def reload_theme(self):
        """
        Reload the theme on displays.
        """
        # Set theme for preview
        self.preview_display.reload_theme()
        # Set theme for displays
        for display in self.displays:
            display.reload_theme()

    def _set_theme(self, service_item):
        """
        Set up the theme from the service item.

        :param service_item: The current service item
        """
        # Get theme
        theme_data = service_item.get_theme_data()
        # Set theme for preview
        self.preview_display.set_theme(theme_data, service_item_type=service_item.service_item_type)
        # Set theme for displays
        for display in self.displays:
            display.set_theme(theme_data, service_item_type=service_item.service_item_type)

    def _process_item(self, service_item, slide_no, is_reloading=False):
        """
        Loads a ServiceItem into the system from ServiceManager. Display the slide number passed.

        :param service_item: The current service item
        :param slide_no: The slide number to select
        :param is_reloading: If the controller is reloading the current item, due to a display update (for example).
        """
        is_replacing = Registry().get_flag('replace service manager item')
        if self.is_processing:
            # While the slides are made the user interface goes on, so another item can arrive. Doing both of them at
            # the same time would mix them: the last one waits, and the ones before it are not needed any more.
            is_same = (is_reloading or is_replacing) and service_item == self.service_item
            if not (is_same and self._waiting_item and self._waiting_item[0] != service_item):
                # A new version of the item which is about to go away must not take the place of the one which comes
                self._waiting_item = (service_item, slide_no, is_reloading, is_replacing)
            return
        self.is_processing = True
        try:
            self._load_item(service_item, slide_no, is_reloading)
            self.items_shown += 1
        finally:
            self.is_processing = False
            waiting_item, self._waiting_item = self._waiting_item, None
        if waiting_item:
            service_item, slide_no, is_reloading, is_replacing = waiting_item
            was_replacing = Registry().get_flag('replace service manager item')
            Registry().set_flag('replace service manager item', is_replacing)
            try:
                self._process_item(service_item, slide_no, is_reloading)
                if not is_reloading and not is_replacing:
                    self._play_slides(service_item)
            finally:
                Registry().set_flag('replace service manager item', was_replacing)

    def _load_item(self, service_item, slide_no, is_reloading):
        """
        Show an item. Only _process_item calls this, one item at a time.
        """
        self.log_debug('_process_item start')
        self.on_stop_loop()
        self.ignore_toolbar_resize_events = True
        old_item = self.service_item
        if self.edited_item and old_item != service_item:
            self.show_edited_bar(None)
        is_resuming = self.is_live and not is_reloading and self._update_paused(old_item, service_item)
        # rest to allow the remote pick up verse 1 if large imaged
        self.selected_row = 0
        # take a copy not a link to the servicemanager copy.
        self.service_item = copy.copy(service_item)
        self.is_show_lost = False
        # The user wanted the desktop instead of the presentation, not instead of what comes after it
        is_desktop_over = self.is_live and self._current_hide_mode == HideMode.Screen and bool(old_item) and \
            old_item.is_command() and not old_item.is_media() and not self.service_item.is_command()
        is_shown_again = not is_reloading and (self.is_interrupted or self.is_black_until_next or is_desktop_over)
        if is_shown_again:
            # Only the item before was interrupted. What the user chooses now is shown.
            self._set_hide_mode_state(None)
        self._apply_translation_to_all()
        if self.is_live:
            # Reset screen capture before any api call can arrive
            self.screen_capture = None
            # If item transitions are on, make sure the delay is longer than the animation
            self.slide_changed_time = datetime.datetime.now()
            if self.settings.value('themes/item transitions') and self.service_item.get_transition_delay() < 1:
                self.slide_changed_time += datetime.timedelta(seconds=0.5)
        # Prevent that the same presentation is started multiple times.
        is_same_file = bool(old_item and old_item.is_command() and not old_item.is_media() and
                            old_item.name == self.service_item.name and self.service_item.sha256_file_hash and
                            old_item.sha256_file_hash == self.service_item.sha256_file_hash)
        is_same_show = is_same_file and old_item.unique_identifier == self.service_item.unique_identifier
        if self.capture_timer:
            self.capture_timer.stop()
        if self.service_item.is_command() and not self.service_item.is_media():
            if is_same_show:
                # It is running already, so it only goes to the slide
                if not self._current_hide_mode:
                    self.tell_plugin(self.service_item, 'slide', max(slide_no, 0))
            else:
                if is_same_file:
                    # The other program has every file only once: closing the old one would close the new one too
                    self.tell_plugin(old_item, 'stop')
                self.is_show_muted = False
                is_show = self.is_office_show(self.service_item)
                with self.show_loading(self.service_item.title if is_show else ''):
                    self.tell_plugin(self.service_item, 'resume' if is_resuming and is_show else 'start',
                                     self._current_hide_mode, slide_no)
            if self.service_item.is_capable(ItemCapabilities.ProvidesOwnTheme):
                self._set_theme(self.service_item)
        else:
            self._set_theme(self.service_item)
        self.info_label.setText(self.service_item.get_display_title() if self.service_item.is_text()
                                else self.service_item.title)
        self.slide_list = {}
        # if the old item was text or images (ie doesn't provide its own display) and the new item provides its own
        # display then clear out the old item so that it doesn't flash momentarily when next showing text/image
        # An item provides its own display if the capability ProvidesOwnDisplay is set or if it's a media item
        old_item_provides_own_display = old_item and (old_item.is_capable(ItemCapabilities.ProvidesOwnDisplay) or
                                                      old_item.is_media())
        new_item_provides_own_display = (self.service_item.is_capable(ItemCapabilities.ProvidesOwnDisplay) or
                                         self.service_item.is_media())
        if self.is_live and not old_item_provides_own_display and new_item_provides_own_display:
            for display in self.displays:
                display.finish_with_current_item()
        # Prepare the new slides for text / image items
        row = 0
        width = self.main_window.control_splitter.sizes()[self.split]
        if self.service_item.is_text():
            self.preview_display.load_verses(self.service_item.rendered_slides)
            self.preview_display.show()
            for display in self.displays:
                display.load_verses(self.service_item.rendered_slides)
            # Replace the song menu so the verses match the song and are not cumulative
            if self.is_live:
                self.toolbar.remove_widget('song_menu')
                self.new_song_menu()
                self.toolbar.add_toolbar_widget(self.song_menu)
            for slide_index, slide in enumerate(self.service_item.display_slides):
                if not slide['verse'].isdigit():
                    # These tags are already translated.
                    verse_def = slide['verse']
                    verse_def = '{def1}{def2}'.format(def1=verse_def[0], def2=verse_def[1:])
                    two_line_def = '{def1}\n{def2}'.format(def1=verse_def[0], def2=verse_def[1:])
                    row = two_line_def
                    if verse_def not in self.slide_list:
                        self.slide_list[verse_def] = slide_index
                        if self.is_live:
                            self.song_menu.menu().addAction(verse_def, self.on_song_bar_handler)
                else:
                    row += 1
                    self.slide_list[str(row)] = row - 1
        else:
            if self.service_item.is_image():
                self.preview_display.load_images(self.service_item.slides)
                for display in self.displays:
                    display.load_images(self.service_item.slides)
            for _, _ in enumerate(self.service_item.slides):
                row += 1
                self.slide_list[str(row)] = row - 1
        self.preview_widget.replace_service_item(self.service_item, width, slide_no)
        self.update_verse_bar()
        self.update_fit_bar()
        self.update_translation()
        # Tidy up aspects associated with the old item
        if old_item:
            new_item_has_background_video = self.service_item.is_capable(ItemCapabilities.HasBackgroundVideo) or \
                self.service_item.is_capable(ItemCapabilities.HasBackgroundStream)
            # Media Manager cannot play background videos on preview pane yet
            is_unsupported_preview_background = not self.is_live and new_item_has_background_video
            # Close the old item if it's not to be used by the new service item
            if not self.service_item.is_media() and (not self.service_item.requires_media() or
                                                     is_unsupported_preview_background):
                self.on_media_close()
            if old_item.is_command() and not old_item.is_media() and not is_same_file:
                self.tell_plugin(old_item, 'pause' if old_item is self.paused_item and self.is_office_show(old_item)
                                 else 'stop')
            # if the old item was media which hid the main display then need to reset it if new service item uses it
            if self.is_live and self._current_hide_mode is None and old_item.is_media() and not \
                    old_item.requires_media() and not self.service_item.is_capable(ItemCapabilities.ProvidesOwnDisplay):
                for display in self.displays:
                    display.show_display()
        self.enable_tool_bar(self.service_item)
        # Reset blanking if needed
        # There is no old item when the presentation was closed, but the screen is still hidden
        if self.is_live and (is_shown_again or old_item and (
                old_item.is_capable(ItemCapabilities.ProvidesOwnDisplay) or
                self.service_item.is_capable(ItemCapabilities.ProvidesOwnDisplay))):
            self._reset_blank(self.service_item.is_capable(ItemCapabilities.ProvidesOwnDisplay))
        if self.service_item.is_media() or self.service_item.requires_media():
            self._set_theme(self.service_item)
            if self.service_item.is_command():
                self.preview_display.load_verses(media_empty_song, True)
            self.on_media_start(self.service_item)
            # Try to get display back on top of media window asap. If the media window
            # is not loaded by the time _raise_displays is run, lyrics (web display)
            # will be under the media window (not good).
            self._raise_displays()
            QtCore.QTimer.singleShot(100, self._raise_displays)
            QtCore.QTimer.singleShot(500, self._raise_displays)
            QtCore.QTimer.singleShot(1000, self._raise_displays)
        self.slide_selected(True)
        if self.service_item.from_service:
            self.preview_widget.setFocus()
        if self.is_live:
            Registry().execute('slidecontroller_{item}_started'.format(item=self.type_prefix), [self.service_item])
            # Need to process events four times to get correct controller width
            for _ in range(4):
                self.application.process_events()
            self.ignore_toolbar_resize_events = False
            self.on_controller_size_changed()
            # Editing the item which is already live must not unblank the display
            if not is_reloading and not Registry().get_flag('replace service manager item') and \
                    self.settings.value('core/auto unblank'):
                self.set_hide_mode(None)
        self.log_debug('_process_item end')

    def on_slide_selected_index(self, message):
        """
        Go to the requested slide

        :param message: remote message to be processed.
        """
        index = int(message[0])
        if not self.service_item:
            return
        if not 0 <= index < self.preview_widget.slide_count():
            # Another item has gone live since the remote has got its slides
            return
        if self.service_item.is_command():
            # The other program can refuse it, for example while it is busy. Then it tells where it really is.
            self.selected_row = index
            Registry().execute('{name}_slide'.format(name=self.service_item.name.lower()),
                               [self.service_item, self.is_live, index])
            self.update_preview()
        else:
            self.preview_widget.change_slide(index)
            self.slide_selected()

    def on_song_bar_handler(self):
        """
        Some song handler
        """
        request = self.sender().text()
        slide_no = self.slide_list[request]
        width = self.main_window.control_splitter.sizes()[self.split]
        self.preview_widget.replace_service_item(self.service_item, width, slide_no)
        self.slide_selected()

    def on_preview_resize(self, size):
        """
        Set the preview display's zoom factor based on the size relative to the display size
        """
        display_with = 0
        for screen in self.screens:
            if screen.is_display:
                display_with = screen.display_geometry.width()
        if display_with == 0:
            ratio = 0.25
        else:
            ratio = float(size.width()) / display_with
        self.preview_display.set_scale(ratio)
        if self.preview_video:
            self.preview_video.setGeometry(self.preview_display.geometry())

    def on_slide_unblank(self):
        """
        Handle the slidecontroller unblank event.
        """
        if self.is_interrupted or Registry().get_flag('replace service manager item') is True:
            return
        if self._current_hide_mode == HideMode.Screen and len(ScreenList()) == 1 and self.service_item and \
                self.service_item.is_command():
            # The user wanted to see the desktop, and another program would cover it again
            return
        self.set_hide_mode(None)

    def on_show_display(self, checked=None):
        """
        Handle the blank screen button actions

        :param checked: the new state of the widget
        """
        self.set_hide_mode(None)

    def on_toggle_blank(self, checked=None):
        """
        Toggle the blank screen
        """
        if self._current_hide_mode == HideMode.Blank:
            self.set_hide_mode(None)
        else:
            self.set_hide_mode(HideMode.Blank)

    def on_blank_display(self, checked=None):
        """
        Handle the blank screen button actions

        :param checked: the new state of the of the widget
        """
        self.set_hide_mode(HideMode.Blank)

    def on_toggle_theme(self, checked=None):
        """
        Toggle the Theme screen
        """
        if self._current_hide_mode == HideMode.Theme:
            self.set_hide_mode(None)
        else:
            self.set_hide_mode(HideMode.Theme)

    def on_theme_display(self, checked=None):
        """
        Handle the Theme screen button

        :param checked: the new state of the of the widget
        """
        self.set_hide_mode(HideMode.Theme)

    def on_toggle_desktop(self, checked=None):
        """
        Toggle the desktop
        """
        if self._current_hide_mode == HideMode.Screen:
            self.set_hide_mode(None)
        else:
            self.set_hide_mode(HideMode.Screen)

    def on_hide_display(self, checked=None):
        """
        Handle the Hide screen button
        This enables the desktop screen.

        :param checked: the new state of the of the widget
        """
        self.set_hide_mode(HideMode.Screen)

    def _set_hide_mode_state(self, hide_mode):
        """
        Remember how the screen is hidden, and show it in the buttons

        :param hide_mode: The hide mode, or None
        """
        self._current_hide_mode = hide_mode
        self.is_interrupted = self.is_black_until_next = False
        # Update ui buttons
        if hide_mode is None:
            self.hide_menu.setDefaultAction(self.blank_screen)
            self.settings.setValue('core/screen blank', False)
        else:
            self.hide_menu.setDefaultAction(self.show_screen)
            self.settings.setValue('core/screen blank', True)
        self.show_screen.setChecked(hide_mode is None)
        self.blank_screen.setChecked(hide_mode == HideMode.Blank)
        self.theme_screen.setChecked(hide_mode == HideMode.Theme)
        self.desktop_screen.setChecked(hide_mode == HideMode.Screen)
        self.update_hidden_bar()

    def set_interrupted(self, is_interrupted):
        """
        End what is being shown, or go on with it

        :param is_interrupted: End it
        :return: False when nothing is live
        """
        if is_interrupted:
            return self.interrupt()
        if self.service_item:
            self.set_hide_mode(None)
        return bool(self.service_item)

    def interrupt(self):
        """
        End what is being shown, for example a presentation of PowerPoint. It stays in the live panel, and starts again
        at the same slide when the user shows it.

        :return: False when nothing is live
        """
        if not self.is_live or not self.service_item:
            return False
        # With only one screen the user wants to use the computer again. In front of an audience there is no desktop.
        hide_mode = HideMode.Screen if len(ScreenList()) == 1 else HideMode.Blank
        if self.service_item.is_command() and not self.service_item.is_media():
            self.tell_plugin(self.service_item, 'interrupt')
        self._on_interrupted(hide_mode)
        return True

    def restart_presentation(self):
        """
        Start the presentation which was ended again, with its first slide

        :return: False when nothing is live
        """
        if not self.service_item:
            return False
        if self.is_office_show(self.service_item):
            self.tell_plugin(self.service_item, 'first')
        else:
            self.on_slide_selected_index([0])
        return self.set_interrupted(False)

    def close_presentation(self):
        """
        End the presentation and close its file. Nothing is live afterwards.

        :return: False when no presentation is live
        """
        item = self.service_item
        if not self.is_live or not item or not self.is_presentation(item):
            return False
        if item.name == 'screenshare':
            # The other side is told by the window which receives it
            return self.interrupt()
        self._on_interrupted(HideMode.Screen if len(ScreenList()) == 1 else HideMode.Blank)
        if item.is_command():
            self.tell_plugin(item, 'stop')
        for display in self.displays:
            display.finish_with_current_item()
        self.is_show_muted = False
        self.media_status = self.step_status = None
        self.on_clear()
        self.info_label.setText('')
        self.preview_display.set_single_image_data('#000', image_to_byte(self._get_empty_picture()))
        self.output_has_changed()
        return True

    @staticmethod
    def _get_empty_picture():
        """
        Get a small black picture
        """
        picture = QtGui.QPixmap(16, 9)
        picture.fill(QtCore.Qt.GlobalColor.black)
        return picture

    def get_mute_state(self):
        """
        Is the presentation heard? Only Windows can switch off the sound of another program.

        :return: Whether it is muted, or None if this can not be changed
        """
        if not self.is_live or not is_win() or self.is_interrupted or not self.service_item or \
                not self.is_office_show(self.service_item):
            return None
        return self.is_show_muted

    def set_show_muted(self, is_muted):
        """
        Switch the sound of the presentation off or on again

        :param is_muted: Nothing is heard
        :return: False when this is not possible
        """
        if self.get_mute_state() is None:
            return False
        self.is_show_muted = is_muted
        self.tell_plugin(self.service_item, 'mute', is_muted)
        self.output_has_changed()
        return True

    @contextmanager
    def show_loading(self, title):
        """
        Tell the user that another program opens a presentation, which can take some seconds

        :param title: The title of the presentation, or an empty text to do nothing
        """
        if not title or not self.is_live or self.loading_title:
            yield
            return
        self.loading_title = title
        self.show_bar.set_loading(title)
        self.slidecontroller_changed.emit()
        # The bar has to be seen before OpenLP waits for the other program. Clicks wait until it is ready.
        QtCore.QCoreApplication.processEvents(QtCore.QEventLoop.ProcessEventsFlag.ExcludeUserInputEvents, 50)
        try:
            yield
        finally:
            self.loading_title = ''
            self.update_show_bar()

    def update_show_bar(self):
        """
        Tell where the presentation is
        """
        if not self.show_bar or self.loading_title:
            return
        item = self.service_item
        count = len(item.slides) if item and item.name != 'screenshare' and self.is_presentation(item) else 0
        self.show_bar.set_state((self.selected_row or 0) + 1, count, self.step_status, self.is_interrupted,
                                self.get_mute_state())

    @staticmethod
    def is_office_show(item):
        """
        Is it shown by another program, like PowerPoint?
        """
        return item.name == 'presentations' and item.is_command()

    @staticmethod
    def is_presentation(item):
        """
        Is it something which somebody presents, and which has a place that could be lost?
        """
        # Pictures only belong to a presentation when they came from the page of the presenter
        return item.name in ('presentations', 'screenshare') or get_presentation_id(item) is not None

    def _update_paused(self, old_item, new_item):
        """
        Another item goes live. A presentation is only paused by something which is not one.

        :param old_item: What has been live until now, or None
        :param new_item: What comes now
        :return: Whether it is the presentation which was paused
        """
        if self.paused_item and new_item == self.paused_item:
            self.paused_item = None
            self.update_pause_bar()
            return True
        if self.is_presentation(new_item):
            self.forget_paused()
        elif old_item and old_item != new_item and self.is_presentation(old_item):
            self.paused_item = old_item
            self.paused_row = max(0, self.preview_widget.current_slide_number())
            self.update_pause_bar()
        return False

    def update_pause_bar(self):
        """
        Tell the user that a presentation is waiting
        """
        if self.paused_item:
            count = len(self.paused_item.slides)
            text = translate('OpenLP.SlideController', 'Paused: {title}').format(title=self.paused_item.title)
            if count > 1:
                text = translate('OpenLP.SlideController', 'Paused: {title}, slide {number} of {count}').format(
                    title=self.paused_item.title, number=self.paused_row + 1, count=count)
            self.pause_label.setText(text)
        self.pause_bar.setVisible(self.paused_item is not None)

    def on_freeze(self, is_frozen):
        """
        Pause the shared screen, or go on with it

        :param is_frozen: The state of the button
        """
        form = Registry().get('screen_share_form') if Registry().has('screen_share_form') else None
        if not form or not form.set_paused(is_frozen):
            self.set_frozen(False)

    def set_frozen(self, is_frozen):
        """
        Show whether the shared screen is paused. The window which receives it tells it.
        """
        self.is_frozen = is_frozen
        self.freeze_action.setChecked(is_frozen)
        self.slidecontroller_changed.emit()

    def get_paused_state(self):
        """
        Get the presentation which is paused for the web pages, or None
        """
        item = self.paused_item
        return {'title': item.title, 'selected': self.paused_row, 'count': len(item.slides)} if item else None

    def resume_presentation(self):
        """
        Go on with the presentation which is paused, at the slide where it was

        :return: False when there is none
        """
        if not self.paused_item:
            return False
        self._process_item(self.paused_item, self.paused_row)
        # Whoever goes on with it wants to see it
        if self._current_hide_mode is not None:
            self.set_hide_mode(None)
        return True

    def move_paused(self, row):
        """
        The presenter looks at another slide while the presentation is paused. The audience does not see anything of it.

        :param row: The slide where it goes on
        :return: False when there is no such slide
        """
        if not self.paused_item or not 0 <= row < len(self.paused_item.slides):
            return False
        self.paused_row = row
        self.update_pause_bar()
        self.slidecontroller_changed.emit()
        return True

    def forget_paused(self):
        """
        The presentation which is paused is over

        :return: False when there is none
        """
        item, self.paused_item = self.paused_item, None
        if not item:
            return False
        if self.is_office_show(item):
            self.tell_plugin(item, 'stop')
        self.update_pause_bar()
        self.slidecontroller_changed.emit()
        return True

    def _on_interrupted(self, hide_mode):
        """
        What is live is not shown any more, until the user wants it

        :param hide_mode: What there is instead
        """
        if self.service_item.is_media():
            self.set_hide_mode(hide_mode)
        else:
            self._set_hide_mode_state(hide_mode)
            Registry().execute('live_display_hide', hide_mode)
        self.is_interrupted = True
        self.is_show_lost = False
        self.on_stop_loop()
        self.update_preview()
        self.update_live_dot()

    def set_hide_mode(self, hide_mode):
        """
        Blank/Hide the display screen (within a plugin if required).
        """
        self.log_debug('set_hide_mode {text}'.format(text=hide_mode))
        self._set_hide_mode_state(hide_mode)
        # Update plugin display
        if self.service_item is not None:
            if hide_mode:
                if not self.service_item.is_command():
                    Registry().execute('live_display_hide', hide_mode)
                self.tell_plugin(self.service_item, 'blank', hide_mode)
            else:
                if not self.service_item.is_command():
                    Registry().execute('live_display_show')
                self.tell_plugin(self.service_item, 'unblank')
        else:
            if hide_mode:
                Registry().execute('live_display_hide', hide_mode)
            else:
                Registry().execute('live_display_show')
        self.update_preview()
        self.update_live_dot()
        # Update loop state
        self.on_toggle_loop()

    def on_slide_selected(self):
        """
        Slide selected in controller
        Note for some reason a dummy field is required.  Nothing is passed!
        """
        self.preview_widget.choose_slide(self.preview_widget.current_slide_number())
        self.slide_selected()

    def slide_selected(self, start=False):
        """
        Generate the preview when you click on a slide. If this is the Live Controller also display on the screen.

        :param start:
        """
        row = self.preview_widget.current_slide_number()
        Registry().execute('slidecontroller_slide_selected', [self.service_item, self.is_live, row])
        # Only one thread should be in here at the time. If already locked just skip, since the update will be
        # done by the thread holding the lock. If it is a "start" slide, we must wait for the lock, but only for 0.2
        # seconds, since we don't want to cause a deadlock
        timeout = 0.2 if start else -1
        if not self.slide_selected_lock.acquire(start, timeout):
            if start:
                self.log_debug(f'Could not get lock in slide_selected after waiting {timeout}, skip to avoid deadlock.')
            # Who has the lock shows this slide too
            self._has_new_slide = True
            return
        self._has_new_slide = False
        # If "click live slide to unblank" is enabled, unblank the display. And start = Item is sent to Live.
        # Note: If this if statement is placed at the bottom of this function instead of top slide transitions are lost.
        if (not start and
           self.is_live and
           self._current_hide_mode and
           self.settings.value('core/click live slide to unblank')):
            Registry().execute('slidecontroller_live_unblank')
        self.selected_row = 0
        if -1 < row < self.preview_widget.slide_count():
            if self.service_item.is_command():
                if self.is_live and not start:
                    self.tell_plugin(self.service_item, 'slide', row)
            else:
                for display in self.displays:
                    display.go_to_slide(row)
                if not self.service_item.is_text():
                    # reset the store used to display first image
                    self.service_item.bg_image_bytes = None
            self.selected_row = row
            self.update_preview()
            # The screen lets in more keys while it changes. Going back to this row would lose them.
            if not self._has_new_slide or self.preview_widget.current_slide_number() == row:
                self.preview_widget.change_slide(row)
            self.update_current_verse()
        # TODO: self.display.setFocus()
        # Release lock
        self.slide_selected_lock.release()
        if self._has_new_slide:
            self._has_new_slide = False
            if self.preview_widget.current_slide_number() != row:
                self.slide_selected()

    def on_slide_change(self, row):
        """
        The slide has been changed. Update the slidecontroller accordingly

        :param row: Row to be selected
        """
        item = self.service_item
        if item and item.is_command() and item.slides:
            # PowerPoint counts the black page after the end too
            row = min(row, len(item.slides) - 1)
        self.preview_widget.change_slide(row)
        # First the number: the web pages are told about it by the next line
        self.selected_row = row
        self.update_preview()
        self.update_current_verse()

    def update_preview(self):
        """
        This updates the preview frame, for example after changing a slide or using *Blank to Theme*.
        """
        self.log_debug('update_preview {text}'.format(text=self.screens.current))
        if self.zoom:
            # The next slide begins in its normal size
            self.zoom.clear()
        if self.is_live:
            self.screen_capture = None
            self.slide_changed_time = max(self.slide_changed_time, datetime.datetime.now())
        if self.service_item:
            if (self.is_live and self.current_hide_mode and
               self.settings.value('core/live preview shows blank screen')):
                # If live, hidden and setting 'live preview shows blank screen' is active
                # blank the live preview panel.
                self.preview_display.hide_display(self.current_hide_mode)
            if self.service_item.is_capable(ItemCapabilities.ProvidesOwnDisplay):
                if (self.is_live and not self.current_hide_mode):
                    # If live and not hidden grab screen-cap of main display in case the service item
                    # provides it's own display.
                    # Waiting here would stop everything else, and the next click with it
                    if self.is_slide_loaded():
                        self.display_maindisplay()
                    else:
                        self.capture_timer.start(100)
                elif not self.settings.value('core/live preview shows blank screen'):
                    # If not live and setting 'live preview shows blank screen' is not active,
                    # use the slide's thumbnail/icon instead in case the service item
                    # provides it's own display.
                    image_path = Path(self.service_item.get_rendered_frame(self.selected_row))
                    self.screen_capture = image_path
                    self.preview_display.set_single_image('#000', image_path)
            else:
                self.preview_display.go_to_slide(self.selected_row)
            if (not self.current_hide_mode and self.preview_display.hide_mode):
                self.preview_display.show_display()
        # Used for updating the main view in Web Remote.
        self.output_has_changed()
        if self.show_picture_taker:
            self.show_picture_taker.update()

    def on_capture_timer(self):
        """
        The slide of the other program could be there now
        """
        if not self.service_item or not self.service_item.is_capable(ItemCapabilities.ProvidesOwnDisplay) or \
                self.current_hide_mode:
            return
        if self.is_slide_loaded():
            self.display_maindisplay()
            self.output_has_changed()
        else:
            self.capture_timer.start(100)

    def tell_plugin(self, item, name, *values):
        """
        Tell something to what shows an item which has its own display. An error there must not stop the change to
        another item, or the old one would stay on the screen.

        :param item: The item
        :param name: What happens, for example "start"
        :param values: What belongs to it
        :return: The results
        """
        try:
            return Registry().execute(f'{item.name.lower()}_{name}', [item, self.is_live, *values])
        except Exception:
            self.log_exception(f'{item.name} does not {name}')
            return []

    def set_step_status(self, status):
        """
        Another animation of the slide has been shown

        :param status: A dictionary with done and total, or None if there are no animations
        """
        if self.zoom and status != self.step_status:
            self.zoom.clear()
        self.step_status = status
        self.output_has_changed()
        if self.show_picture_taker:
            self.show_picture_taker.update()

    def set_media_status(self, status):
        """
        The video of the slide has changed

        :param status: A dictionary with is_playing, is_sound, position and length, or None if there is no video
        """
        old, self.media_status = self.media_status, status
        self.media_bar.set_status(status)
        if (old and old['is_playing']) != (status and status['is_playing']):
            # The time is counted by the web pages
            self.output_has_changed()

    def on_show_running(self, is_running):
        """
        The presentation has been started, or somebody else has closed it: then the audience sees a black screen

        :param is_running: Is it shown?
        """
        self.is_show_lost = not is_running
        if not is_running and self.service_item and len(ScreenList()) == 1:
            # Who closes it with only one screen wants to use the computer
            self._on_interrupted(HideMode.Screen)
        elif is_running and self.is_interrupted:
            self._set_hide_mode_state(None)
        self.update_live_dot()

    def update_live_dot(self):
        """
        Tell whether the audience sees the item
        """
        if not self.live_dot:
            return
        self.update_show_bar()
        self.update_output_bar()
        hide_mode = self._current_hide_mode
        if not self.service_item:
            text = translate('OpenLP.SlideController', 'Nothing is live')
        elif hide_mode == HideMode.Screen:
            text = translate('OpenLP.SlideController', 'Not shown: the audience sees the desktop')
        elif hide_mode == HideMode.Theme:
            text = translate('OpenLP.SlideController', 'Not shown: the audience sees only the background')
        elif hide_mode is not None or self.is_show_lost:
            text = translate('OpenLP.SlideController', 'Not shown: the audience sees a black screen')
        else:
            self.live_dot.set_state(True, translate('OpenLP.SlideController', 'On air: this item is being shown')
                                    if self.settings.value('core/projector output') else
                                    translate('OpenLP.SlideController', 'On air, without the projector'))
            return
        self.live_dot.set_state(False, text)

    def control_media(self, action):
        """
        Control the video which is in the slide of another program

        :param action: "play", "pause", "stop", "back" or "forward"
        """
        if self.service_item and self.service_item.is_command():
            self.tell_plugin(self.service_item, 'media', action)

    def output_has_changed(self):
        """
        The output has changed so we need to poke to POLL Websocket.
        """
        self.slide_count += 1
        self.slidecontroller_changed.emit()

    def display_maindisplay(self):
        """
        Gets an image of the display screen and updates the preview frame.
        """
        display_image = self._capture_maindisplay()
        # display_image.setDevicePixelRatio(self.preview_display.devicePixelRatio())
        base64_image = image_to_byte(display_image)
        self.screen_capture = base64_image
        self.preview_display.set_single_image_data('#000', base64_image)

    def on_show_picture(self, picture, identifier):
        """
        The presentation of another program looks different now, for example because of an animation

        :param picture: The picture as Base64
        :param identifier: The item to which it belongs
        """
        if not self.service_item or self.service_item.unique_identifier != identifier or \
                not self.show_picture_taker.is_needed():
            # It was still on its way when something else became live
            return
        self.screen_capture = picture
        self.preview_display.set_single_image_data('#000', picture)
        # A video changes all the time, but the web pages do not have to ask for every picture of it
        if not self.told_time.isValid() or self.told_time.elapsed() > 1000:
            self.told_time.start()
            self.output_has_changed()

    def show_picture(self, picture, is_in_panel=False):
        """
        Give the web pages what is on the screen now, for what changes all the time. The panel gets the video itself.

        :param QtGui.QPixmap picture: The picture
        :param is_in_panel: Show it in the panel too, when there is no video
        """
        self.screen_capture = image_to_byte(picture)
        if is_in_panel:
            self.preview_display.set_single_image_data('#000', self.screen_capture)
        self.output_has_changed()

    def show_video(self, is_shown):
        """
        Show a video in the panel with all its pictures, instead of one picture from time to time

        :param is_shown: Show it, or the usual preview again
        :return: The QVideoWidget which wants the pictures, or None
        """
        if is_shown and not self.preview_video:
            # It is only needed for this
            from PySide6 import QtMultimediaWidgets
            self.preview_video = QtMultimediaWidgets.QVideoWidget(self.preview_frame)
            self.preview_video.setAttribute(QtCore.Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            self.preview_video.setGeometry(self.preview_display.geometry())
            self.preview_video.show()
            self.preview_video.raise_()
        elif not is_shown and self.preview_video:
            self.preview_video.hide()
            self.preview_video.deleteLater()
            self.preview_video = None
        return self.preview_video

    def _capture_maindisplay(self):
        """
        Creates an image of the current screen.
        """
        self.log_debug('_capture_maindisplay {text}'.format(text=self.screens.current))
        if self.service_item and self.service_item.is_command() and \
                Registry().execute(f'{self.service_item.name.lower()}_is_shown') == [False]:
            # The other program does not show it, so on the screen there is only the desktop or OpenLP itself
            return QtGui.QPixmap(str(self.service_item.get_rendered_frame(self.selected_row or 0)))
        # Some programs can give their own picture, which is right also when something else is in front of them
        picture = self._ask_for_picture()
        if picture is not None:
            if self.zoom and self.zoom.area is not None:
                return QtGui.QPixmap.fromImage(self.zoom.crop(picture.toImage()))
            return picture
        if self._is_covered():
            if self.service_item and self.service_item.is_command() and not self.service_item.is_media():
                return QtGui.QPixmap(str(self.service_item.get_rendered_frame(self.selected_row or 0)))
            return self._capture_maindisplay_window()
        # Wayland needs screenshot fallback even when OpenLP is running on X11/xcb mode.
        fallback_to_windowed = is_wayland_compositor() or \
            self.settings.value('advanced/prefer windowed screen capture')
        if getattr(self.service_item, 'name', None) == 'screenshare':
            # It has its own picture, also when there is no screen for the audience
            fallback_to_windowed = True
        if not fallback_to_windowed:
            # Check if display screen is outside real screen bounds
            # OpenLP can't take reliable screenshots when any of these conditions happens
            # See last warning in grabWindow at https://doc.qt.io/qt-6/qscreen.html#grabWindow
            display_rect = ScreenList().current.display_geometry
            screen_rect = ScreenList().current.geometry
            display_above_horizontal = display_rect.left() < screen_rect.left()
            display_above_vertical = display_rect.top() < screen_rect.top()
            display_beyond_horizontal = (display_rect.left() + display_rect.width() >
                                         screen_rect.left() + screen_rect.width())
            display_beyond_vertical = (display_rect.top() + display_rect.height() >
                                       screen_rect.top() + screen_rect.height())
            fallback_to_windowed = display_above_horizontal or display_above_vertical \
                or display_beyond_horizontal or display_beyond_vertical
        if fallback_to_windowed:
            if self.service_item and (self.service_item.is_capable(ItemCapabilities.ProvidesOwnDisplay) or
                                      self.service_item.is_media() or self.service_item.is_command()):
                # Falling back to desktop capture, maybe it works
                self.log_debug('_capture_maindisplay cannot do window capture, trying to get screenshot from screen'
                               ' anyway')
                return self._capture_maindisplay_desktop()
            else:
                self.log_debug('_capture_maindisplay falling back to window capture')
                return self._capture_maindisplay_window()
        else:
            return self._capture_maindisplay_desktop()

    def _ask_for_picture(self):
        """
        Ask the program which shows the item for a picture

        :return: A QPixmap, or None if it can not do that
        """
        if not self.service_item or not self.service_item.is_command():
            return None
        event_name = f'{self.service_item.name.lower()}_attempt_screenshot'
        results = Registry().execute(event_name, [self.service_item, self.selected_row]) \
            if Registry().has_function(event_name) else []
        return results[0][1] if results and results[0][0] and results[0][1] else None

    def _is_covered(self):
        """
        Is OpenLP itself in front of what the audience should see? This happens when there is only one screen. A picture
        of the screen would show OpenLP inside of OpenLP. Without the projector there is only the desktop.
        """
        if not self.settings.value('core/projector output'):
            return True
        window = Registry().get('main_window')
        if not isinstance(window, QtWidgets.QWidget) or not window.isVisible() or window.isMinimized():
            return False
        return window.frameGeometry().intersects(ScreenList().current.display_geometry)

    def _capture_maindisplay_desktop(self):
        current_screen = ScreenList().current
        display_rect = current_screen.display_geometry
        screen_rect = current_screen.geometry
        # As we capture using current screen object, we need relative coordinates.
        # (OpenLP is storing screen positions like a big one-screen, and we can't change this without
        # disrupting existing users)
        relative_x = display_rect.x() - screen_rect.x()
        relative_y = display_rect.y() - screen_rect.y()
        width = display_rect.width()
        height = display_rect.height()
        win_image = current_screen.try_grab_screen_part(relative_x, relative_y, width, height)
        return win_image

    def _capture_maindisplay_window(self):
        win_image = None
        for display in self.displays:
            if display.is_display:
                if display.hide_mode == HideMode.Screen or display.hide_mode == HideMode.Blank:
                    # Sending a black image to avoid artifacts
                    size = display.size()
                    win_image = QtGui.QPixmap(size)
                    win_image.fill(QtGui.QColorConstants.Black)
                else:
                    win_image = display.grab_screenshot_safe()
                    if win_image:
                        win_image.setDevicePixelRatio(self.preview_display.devicePixelRatio())
                break
        return win_image

    def is_slide_loaded(self):
        """
        Returns a boolean as to whether the slide should be fully visible.
        Takes transition time into consideration.
        """
        slide_delay_time = 0
        if self.service_item:
            slide_delay_time = self.service_item.get_transition_delay() if self.get_hide_mode() is None else 1
        slide_ready_time = self.slide_changed_time + datetime.timedelta(seconds=slide_delay_time)
        return datetime.datetime.now() > slide_ready_time

    @QtCore.Slot(result=str)
    def grab_maindisplay(self) -> str:
        """
        Gets the last taken screenshot
        """
        wait_for(lambda: not self.fetching_screenshot)
        if self.screen_capture is None or isinstance(self.screen_capture, PurePath):
            self.fetching_screenshot = True
            try:
                wait_for(self.is_slide_loaded)
                self.screen_capture = image_to_byte(self._capture_maindisplay())
            finally:
                # An error must not make the next ones wait
                self.fetching_screenshot = False
        return self.screen_capture

    def on_slide_selected_next_action(self, checked):
        """
        Wrapper function from create_action so we can throw away the incorrect parameter

        :param checked: the new state of the of the widget
        """
        self.on_next_lines()

    def on_next_lines(self):
        """
        Show the next lines of the slide in the livestream. After the last ones comes the next slide.
        """
        manager = Registry().get('stream_manager') if self.is_live else None
        if not manager or manager.next_step() is not True:
            self.on_slide_selected_next()

    def on_previous_lines(self):
        """
        Show the lines before in the livestream. Before the first ones comes the slide before, from its end.
        """
        manager = Registry().get('stream_manager') if self.is_live else None
        if not manager or manager.previous_step() is not True:
            self.on_slide_selected_previous()
        if manager:
            # There could be no slide before
            manager.is_going_back = False

    def on_slide_selected_next(self, wrap=None):
        """
        Go to the next slide.

        :param wrap: Are we wrapping round the service item
        """
        if not self.service_item:
            return
        if self.service_item.is_command():
            past_end = self.tell_plugin(self.service_item, 'next')
            # Check if we have gone past the end of the last slide
            if self.is_live and past_end and past_end[0]:
                if wrap is None:
                    if self.slide_limits == SlideLimits.Wrap:
                        self.on_slide_selected_index([0])
                    elif self.is_live and self.slide_limits == SlideLimits.Next:
                        self.service_next()
                elif wrap:
                    self.on_slide_selected_index([0])
            elif self.is_live:
                self.update_preview()
        else:
            row = self.preview_widget.current_slide_number() + 1
            if row == self.preview_widget.slide_count():
                if wrap is None:
                    if self.slide_limits == SlideLimits.Wrap:
                        row = 0
                    elif self.is_live and self.slide_limits == SlideLimits.Next:
                        self.service_next()
                        return
                    else:
                        row = self.preview_widget.slide_count() - 1
                elif wrap:
                    row = 0
                else:
                    row = self.preview_widget.slide_count() - 1
            self.preview_widget.change_slide(row)
            self.slide_selected()

    def on_slide_selected_previous(self):
        """
        Go to the previous slide.
        """
        if not self.service_item:
            return
        if self.service_item.is_command():
            before_start = self.tell_plugin(self.service_item, 'previous')
            # Check id we have tried to go before that start slide
            if self.is_live and before_start and before_start[0]:
                if self.slide_limits == SlideLimits.Wrap:
                    self.on_slide_selected_index([self.preview_widget.slide_count() - 1])
                elif self.is_live and self.slide_limits == SlideLimits.Next:
                    self.keypress_queue.append(ServiceItemAction.PreviousLastSlide)
                    self._process_queue()
            elif self.is_live:
                self.update_preview()
        else:
            row = self.preview_widget.current_slide_number() - 1
            if row == -1:
                if self.slide_limits == SlideLimits.Wrap:
                    row = self.preview_widget.slide_count() - 1
                elif self.is_live and self.slide_limits == SlideLimits.Next:
                    self.keypress_queue.append(ServiceItemAction.PreviousLastSlide)
                    self._process_queue()
                    return
                else:
                    row = 0
            self.preview_widget.change_slide(row)
            self.slide_selected()

    def on_toggle_loop(self):
        """
        Toggles the loop state.
        """
        if self._current_hide_mode is None and (self.play_slides_loop.isChecked() or self.play_slides_once.isChecked()):
            self.on_start_loop()
        else:
            self.on_stop_loop()

    def on_start_loop(self):
        """
        Start the timer loop running and store the timer id
        """
        if self.preview_widget.slide_count() > 1:
            self.timer_id = self.startTimer(int(self.delay_spin_box.value()) * 1000)

    def on_stop_loop(self):
        """
        Stop the timer loop running
        """
        if self.timer_id:
            self.killTimer(self.timer_id)
            self.timer_id = 0

    def on_play_slides_loop(self, checked=None):
        """
        Start or stop 'Play Slides in Loop'

        :param checked: is the check box checked.
        """
        if checked is None:
            checked = self.play_slides_loop.isChecked()
        else:
            self.play_slides_loop.setChecked(checked)
        self.log_debug('on_play_slides_loop {text}'.format(text=checked))
        if checked:
            self.play_slides_loop.setIcon(UiIcons().stop)
            self.play_slides_loop.setText(UiStrings().StopPlaySlidesInLoop)
            self.play_slides_once.setIcon(UiIcons().play_slides)
            self.play_slides_once.setText(UiStrings().PlaySlidesToEnd)
            self.play_slides_menu.setDefaultAction(self.play_slides_loop)
            self.play_slides_once.setChecked(False)
            if self.settings.value('core/click live slide to unblank'):
                Registry().execute('slidecontroller_live_unblank')
        else:
            self.play_slides_loop.setIcon(UiIcons().loop)
            self.play_slides_loop.setText(UiStrings().PlaySlidesInLoop)
        self.on_toggle_loop()

    def on_play_slides_once(self, checked=None):
        """
        Start or stop 'Play Slides to End'

        :param checked: is the check box checked.
        """
        if checked is None:
            checked = self.play_slides_once.isChecked()
        else:
            self.play_slides_once.setChecked(checked)
        self.log_debug('on_play_slides_once {text}'.format(text=checked))
        if checked:
            self.play_slides_once.setIcon(UiIcons().stop)
            self.play_slides_once.setText(UiStrings().StopPlaySlidesToEnd)
            self.play_slides_loop.setIcon(UiIcons().loop)
            self.play_slides_loop.setText(UiStrings().PlaySlidesInLoop)
            self.play_slides_menu.setDefaultAction(self.play_slides_once)
            self.play_slides_loop.setChecked(False)
            if self.settings.value('core/click live slide to unblank'):
                Registry().execute('slidecontroller_live_unblank')
        else:
            self.play_slides_once.setIcon(UiIcons().play_slides)
            self.play_slides_once.setText(UiStrings().PlaySlidesToEnd)
        self.on_toggle_loop()

    def timerEvent(self, event):
        """
        If the timer event is for this window select next slide

        :param event: The triggered event
        """
        if event.timerId() == self.timer_id:
            self.on_slide_selected_next(self.play_slides_loop.isChecked())

    def on_edit_song(self):
        """
        From the preview display requires the service Item to be edited. The plugin updates the preview once the user
        has saved the changes.
        """
        Registry().get(self.service_item.name).on_remote_edit(self.service_item.edit_id, True)

    def update_version_button(self, item=None):
        """
        Show which version of a song is in the preview, if there are others

        :param item: The service item, if it is not the current one
        """
        item = item or self.service_item
        choices = item.get_version_choices() if item else []
        name = next((name for song_id, name in choices if song_id == item.edit_id), '')
        if len(name) > MAX_VERSION_NAME:
            name = name[:MAX_VERSION_NAME].rstrip() + '\u2026'
        # A "&" would only underline the next letter
        self.version_button.setText(name.replace('&', '&&'))
        self.toolbar.set_widget_visible('version_button', bool(choices))

    def fill_version_menu(self):
        """
        Offer all the versions of the song in the preview
        """
        menu = self.version_button.menu()
        menu.clear()
        item = self.service_item
        for song_id, name in item.get_version_choices() if item else []:
            action = menu.addAction(name.replace('&', '&&'))
            action.setCheckable(True)
            action.setChecked(song_id == item.edit_id)
            action.triggered.connect(lambda checked, version_id=song_id: self.change_version(version_id))
        if item:
            Registry().get(item.name).add_version_actions(menu, item.edit_id)

    def change_version(self, version_id):
        """
        Show another version of the song in the preview, from where it can be edited or go live. When the song comes
        from the service, its entry gets the same version, as this is what goes live from there.

        :param version_id: The id of the other version
        """
        item = self.service_item
        if not item or item.edit_id == version_id:
            return
        if item.from_service:
            entry = next((entry['service_item'] for entry in self.service_manager.service_items
                          if entry['service_item'].unique_identifier == item.unique_identifier), None)
            new_item = self.service_manager.change_version(entry, version_id) if entry else None
            if new_item:
                self.add_service_manager_item(new_item, 0)
                self.main_window.show_status_message(translate(
                    'OpenLP.SlideController', 'The service now has this version too.'))
                return
        new_item = Registry().get(item.name).build_item_from_id(version_id)
        if new_item:
            new_item.from_plugin = True
            self.song_edit = False
            self.add_service_item(new_item)

    def is_same_source(self, item):
        """
        Does the item in this controller show the same song or custom slide as another item?

        :param item: The other item
        """
        return bool(self.service_item and self.service_item.name == item.name and item.edit_id and
                    self.service_item.edit_id == item.edit_id)

    def refresh_edited_item(self, new_item):
        """
        Show the new version of an item in this controller, if the previous one is there. The slide stays the same.

        :param new_item: The new item
        """
        if not self.is_same_source(new_item):
            return
        old_item = self.service_item
        new_item = copy.copy(new_item)
        new_item.merge(old_item)
        new_item.from_plugin = old_item.from_plugin
        new_item.from_service = old_item.from_service
        self.replace_service_manager_item(new_item)

    def replace_edited_item(self, new_item, update_live=True, update_service=True):
        """
        Update an item which has been edited wherever it is used: in the service, and live even when it went live
        without being part of the service.

        :param new_item: The new item
        :param update_live: Change what is live. Otherwise a bar lets the user do it.
        :param update_service: Change the item in the service
        """
        item = self.service_item
        is_live = self.is_same_source(new_item)
        if update_service:
            self.service_manager.replace_service_item(new_item, update_live)
        if not is_live or item != self.service_item:
            return
        if not update_live:
            edited_item = copy.copy(new_item)
            edited_item.merge(item)
            if not edited_item.has_same_content(item):
                self.show_edited_bar(new_item)
        elif not any(entry['service_item'] == item for entry in self.service_manager.service_items):
            self.refresh_edited_item(new_item)

    def show_edited_bar(self, new_item):
        """
        Tell the user that a new version of the live item is ready

        :param new_item: The new version, or None to hide the bar
        """
        self.edited_item = new_item
        self.edited_bar.setVisible(new_item is not None)

    def on_update_live(self):
        """
        Show the new version of the live item to the audience
        """
        new_item = self.edited_item
        self.show_edited_bar(None)
        if new_item:
            self.replace_edited_item(new_item)

    def update_verse_bar(self):
        """
        Show the order of the verses of the current item, if the user wants to see it
        """
        if self.verse_bar is None:
            return
        item = self.service_item
        is_visible = self.settings.value('songs/verse order bar') in (self.type_prefix, 'both') and \
            has_verse_order(item)
        if is_visible:
            verses = [part.verse for part in get_parts(item.slides)]
            available_verses = sorted(set(verses) | set(item.available_verses), key=get_natural_key)
            self.verse_bar.set_order(verses, available_verses, bool(item.verse_order))
        self.verse_bar.setVisible(is_visible)
        self.update_current_verse()

    def update_current_verse(self):
        """
        Highlight the verse of the current slide
        """
        if self.verse_bar is not None and not self.verse_bar.isHidden() and self.service_item:
            self.verse_bar.set_current(get_part_at(self.service_item, self.selected_row)[0])

    def on_verse_clicked(self, index):
        """
        Go to a verse of the bar

        :param index: The index of the verse
        """
        row = get_first_row(self.service_item, index)
        self.preview_widget.choose_slide(row)
        self.on_slide_selected_index([row])

    def on_verse_order_changed(self, order):
        """
        Change the order of the verses of this item, here and wherever else this same item is. The song in the database
        does not change, and neither does the slide which is shown, unless its verse has been removed.

        :param order: A list with a tuple for every verse: the verse, and its old index or None
        """
        item = self.service_item
        controllers = [controller for controller in (self.preview_controller, self.live_controller)
                       if controller is self or (item and controller.service_item == item)]
        rows = []
        for controller in controllers:
            index, offset = get_part_at(controller.service_item, controller.selected_row)
            sources = [source for _, source in order]
            if index is not None and index not in sources:
                index, offset = get_replacement(controller.service_item, index, offset, sources)
            rows.append((sources.index(index) if index in sources else None, offset, controller.selected_row))
        new_item = copy_with_order(item, order)
        if new_item is None:
            QtCore.QTimer.singleShot(0, self.update_verse_bar)
            return
        for controller, (index, offset, row) in zip(controllers, rows):
            if index is not None:
                row = get_first_row(new_item, index) + offset
            controller.show_reordered_item(new_item, row)
        self.service_manager.replace_same_item(new_item)

    def show_reordered_item(self, new_item, row):
        """
        Show the item with its new order of the verses

        :param new_item: The new version of the item
        :param row: The new position of the slide which is shown
        """
        old_item = self.service_item
        new_item = copy.copy(new_item)
        new_item.from_plugin = old_item.from_plugin
        new_item.from_service = old_item.from_service
        Registry().set_flag('replace service manager item', True)
        try:
            self._process_item(new_item, row)
        finally:
            Registry().set_flag('replace service manager item', False)

    def on_save_verse_order(self):
        """
        Save the order of the verses in the song
        """
        item = self.service_item
        save_verse_order = getattr(Registry().get(item.name), 'save_verse_order', None)
        if save_verse_order is None or not save_verse_order(item.edit_id, item.verse_order):
            return
        for other in (item, self.preview_controller.service_item, self.live_controller.service_item,
                      *(entry['service_item'] for entry in self.service_manager.service_items)):
            if other and other == item:
                other.verse_order = None
        Registry().get(item.name).update_song_items(item.edit_id, update_live=False)
        self.preview_controller.update_verse_bar()
        self.live_controller.update_verse_bar()
        self.main_window.show_status_message(translate('OpenLP.SlideController', 'The order has been saved in the '
                                                       'song.'))

    def on_reset_verse_order(self):
        """
        Go back to the order which is saved in the song
        """
        item = self.service_item
        song_item = Registry().get(item.name).build_item_from_id(item.edit_id)
        if not song_item:
            return
        old_verses = [part.verse for part in get_parts(item.slides)]
        new_verses = [part.verse for part in get_parts(song_item.slides)]
        current = get_part_at(item, self.selected_row)[0]
        self.on_verse_order_changed(match_sources(old_verses, new_verses, current))
        if [part.verse for part in get_parts(self.service_item.slides)] == new_verses:
            for other in (self.preview_controller.service_item, self.live_controller.service_item,
                          *(entry['service_item'] for entry in self.service_manager.service_items)):
                if other and other == item:
                    other.verse_order = None
        self.preview_controller.update_verse_bar()
        self.live_controller.update_verse_bar()

    def update_translation(self):
        """
        Show the buttons for the translation if the item can have one, and ask for what is missing after a change
        """
        if self.translate_button is None:
            return
        item = self.service_item
        is_possible = can_translate(item)
        self.toolbar.set_widget_visible('translate_button', is_possible)
        self.toolbar.set_widget_visible('split_button', bool(item) and item.is_text() and
                                        item.name == 'songs')
        has_translation = is_possible and bool(item.translation_language)
        language = item.translation_language if has_translation else self.settings.value('translation/language')
        # It is pressed while the translation is shown
        is_shown = has_translation and item.has_visible_translation()
        self.translate_button.setChecked(is_shown)
        if not language:
            text = translate('OpenLP.SlideController', 'Translate')
        elif is_shown:
            text = translate('OpenLP.SlideController', 'The translation is on: {language}. Click to hide it.')
        else:
            text = translate('OpenLP.SlideController', 'The translation is off. Click to show it: {language}')
        self.translate_button.setToolTip(text.format(language=get_language_name(language) if language else ''))
        for_all = self.settings.value('translation/for all songs') and self.settings.value('translation/is on')
        wanted_language = self.settings.value('translation/language')
        if for_all and is_possible and wanted_language and item.translation_language != wanted_language:
            # It was not known before, or it would be there already
            manager = Registry().get('translation_manager')
            problem = manager.get_problem(get_slides(item), wanted_language)
            if problem is None:
                self.translate_item(wanted_language, is_quiet=True)
            elif problem == 'package-missing' and self.is_live and wanted_language not in manager.asked_languages:
                # Otherwise nobody would know why there is no translation. It is only asked once.
                self.translate_item(wanted_language)
        elif has_translation and any(get_key(words) not in item.translations for words in get_slides(item)):
            # A verse has been changed or added
            self.translate_item(item.translation_language, is_quiet=True)

    def _apply_translation_to_all(self):
        """
        Show or hide the translation of the new item before it is drawn, when the user has decided it for all the songs
        """
        item = self.service_item
        if not can_translate(item) or not self.settings.value('translation/for all songs'):
            return
        is_on = self.settings.value('translation/is on')
        language = self.settings.value('translation/language')
        if is_on and language and item.translation_language != language:
            slides = get_slides(item)
            translations = Registry().get('translation_manager').get_translations(slides, language)
            if len(translations) == len(slides):
                item.set_translation(language, translations)
        item.set_translation_hidden(not is_on)

    def set_translation_for_all(self, is_for_all):
        """
        Choose if the button is for all the songs, or only for the one which is shown. What is seen does not change.

        :param is_for_all: It is for all the songs
        """
        self.settings.setValue('translation/for all songs', is_for_all)
        self.settings.setValue('translation/is on',
                               bool(self.service_item) and self.service_item.has_visible_translation())
        for controller in (self.preview_controller, self.live_controller):
            controller.update_translation()

    def on_show_translation(self, is_visible):
        """
        Show or hide the translation in front of the audience, at once

        :param is_visible: Show it
        """
        controllers = [self]
        if self.settings.value('translation/for all songs'):
            self.settings.setValue('translation/is on', is_visible)
            controllers = [self.live_controller, self.preview_controller]
        for controller in controllers:
            item = controller.service_item
            if item and item.translations and item.is_translation_hidden == is_visible:
                new_item = copy.copy(item)
                new_item.set_translation_hidden(not is_visible)
                controller.show_new_version(new_item)
            controller.update_translation()
        self.output_has_changed()

    def fill_translate_menu(self):
        """
        Create the menu with the languages
        """
        menu = self.translate_button.menu()
        menu.clear()
        item = self.service_item
        for code in Registry().get('translation_manager').get_languages():
            action = menu.addAction(get_language_name(code), lambda code=code: self.translate_item(code))
            action.setCheckable(True)
            action.setChecked(bool(item) and item.translation_language == code)
        if item and can_translate(item):
            self._add_source_menu(menu)
        menu.addSection(translate('OpenLP.SlideController', 'The button is for'))
        group = QtGui.QActionGroup(menu)
        for is_for_all, text in ((False, translate('OpenLP.SlideController', 'Only this song')),
                                 (True, translate('OpenLP.SlideController', 'All the songs'))):
            action = menu.addAction(text, lambda is_for_all=is_for_all: self.set_translation_for_all(is_for_all))
            action.setCheckable(True)
            action.setChecked(self.settings.value('translation/for all songs') == is_for_all)
            group.addAction(action)
        menu.addSeparator()
        has_translation = bool(item) and bool(item.translation_language)
        menu.addAction(UiIcons().edit, translate('OpenLP.SlideController', 'Correct the translation...'),
                       self.on_correct_translation).setEnabled(has_translation)
        menu.addAction(UiIcons().edit, translate('OpenLP.SlideController', 'My words...'),
                       lambda: GlossaryForm(self.main_window).show())
        menu.addAction(UiIcons().delete, translate('OpenLP.SlideController', 'Remove the translation'),
                       lambda: self.show_translation(None)).setEnabled(has_translation)
        menu.addSeparator()
        menu.addAction(UiIcons().settings, translate('OpenLP.SlideController', 'Languages...'),
                       lambda: self.settings_form.exec(
                           self.settings_form.translation_tab.tab_title_visible))

    def _add_source_menu(self, menu):
        """
        Add the languages in which the text can be. Usually it is found out, but it can be wrong in a short text.

        :param menu: The menu of the translation
        """
        manager = Registry().get('translation_manager')
        slides = get_slides(self.service_item)
        chosen = next(filter(None, map(manager.store.get_source, slides)), None)
        source_menu = menu.addMenu(translate('OpenLP.SlideController', 'Language of the text'))
        text = translate('OpenLP.SlideController', 'Recognise it automatically')
        if not chosen:
            text += f' ({get_language_name(manager.get_source_language(slides))})'
        codes = sorted([*get_languages(), HEBREW_LATIN], key=lambda code: get_natural_key(get_language_name(code)))
        group = QtGui.QActionGroup(source_menu)
        for code, name in [(None, text), *((code, get_language_name(code)) for code in codes)]:
            action = source_menu.addAction(name, lambda code=code: self.set_source_language(code))
            action.setCheckable(True)
            action.setChecked(code == chosen)
            group.addAction(action)
            if not code:
                source_menu.addSeparator()

    def set_source_language(self, language):
        """
        Say in which language the text is, and translate it again

        :param language: The code of the language, or None to find it out
        """
        item = self.service_item
        manager = Registry().get('translation_manager')
        manager.store.set_source(get_slides(item), language)
        target = item.translation_language or self.settings.value('translation/language')
        if target and target == language:
            # There is nothing to translate any more
            self.show_translation(None)
        elif target:
            self.translate_item(target)

    def on_translate_clicked(self):
        """
        Switch the translation on or off. It is made into the last language, which is asked for the first time.
        """
        item = self.service_item
        language = self.settings.value('translation/language')
        if not can_translate(item):
            return
        if item.translation_language:
            self.on_show_translation(not item.has_visible_translation())
        elif language:
            self.translate_item(language)
        # The button shows what really is, also while the translation is being made
        self.update_translation()
        if not language and not item.translation_language:
            self.translate_button.showMenu()

    def get_translation_state(self):
        """
        Get what a remote has to know about the translation of the item
        """
        item = self.service_item
        manager = Registry().get('translation_manager')
        language = item.translation_language if item else None
        is_possible = can_translate(item)
        is_for_all = self.settings.value('translation/for all songs')
        wanted_language = language or self.settings.value('translation/language') or ''
        problem = None
        if is_possible and is_for_all and wanted_language and self.settings.value('translation/is on') and \
                not item.has_visible_translation() and not manager.is_translating(wanted_language):
            problem = manager.get_problem(get_slides(item), wanted_language) or \
                ('failed' if wanted_language in manager.failed_languages else None)
        elif is_possible and not language and wanted_language in manager.failed_languages:
            problem = 'failed'
        return {
            'possible': is_possible,
            'problem': problem,
            'title': item.title if item else '',
            'language': wanted_language,
            'visible': bool(language) and item.has_visible_translation(),
            'for_all': is_for_all,
            # For all the songs it can be on also when this one has no translation
            'on': self.settings.value('translation/is on') if is_for_all else
            bool(language) and item.has_visible_translation(),
            'busy': any(manager.is_translating(code) for code in manager.get_languages()),
            'languages': [{'code': code, 'name': get_language_name(code)} for code in manager.get_languages()]
        }

    def get_theme_state(self):
        """
        Get what a remote has to know about the theme of the item
        """
        item = self.service_item
        is_possible = bool(item) and item.is_text()
        theme_manager = Registry().get('theme_manager')
        name = theme_manager.global_theme
        if is_possible:
            name = item.get_theme_data().theme_name
        elif self.settings.value('themes/theme level') != ThemeLevel.Global:
            name = self.settings.value('servicemanager/service theme') or name
        return {'possible': is_possible, 'title': item.title if item else '', 'theme': name,
                'is_own': is_possible and bool(item.chosen_theme), 'names': list(theme_manager.get_theme_names())}

    def change_theme(self, theme, is_for_all=False):
        """
        Change the theme from a remote, and show it at once

        :param theme: The name of the theme, or None for the usual one
        :param is_for_all: It is for everything, and not only for this item
        :return: Why it does not work, or None
        """
        item = self.service_item
        is_text = bool(item) and item.is_text()
        if theme is not None and theme not in Registry().get('theme_manager').get_theme_names():
            return 'no-theme'
        if is_for_all and theme is None or not is_for_all and not is_text:
            return 'nothing-live'
        entries = [entry['service_item'] for entry in self.service_manager.service_items]
        changed = [one for one in entries if is_for_all and one.chosen_theme or one == item]
        for one in changed + ([item] if item else []):
            one.chosen_theme = None if is_for_all else theme
            if one.is_text():
                one.clear_rendered_slides()
        if is_for_all:
            if self.settings.value('themes/theme level') != ThemeLevel.Global:
                self.settings.setValue('servicemanager/service theme', theme)
                self.service_manager.on_service_theme_change()
            self.settings.setValue('themes/global theme', theme)
            Registry().get('theme_manager').on_update_global_theme()
            # A song can have a theme of its own, but whoever has asked for this one wants to see it
            item = self.service_item
            if is_text and item.get_theme_data().theme_name != theme:
                item.chosen_theme = theme
                for one in entries:
                    if one == item:
                        one.chosen_theme = theme
        if changed:
            self.service_manager.set_modified()
        if is_text:
            self.render_again()

    def change_translation(self, is_visible, language=None, is_for_all=None):
        """
        Show or hide the translation from a remote. Nothing is asked on the computer.

        :param is_visible: Show it
        :param language: The code of the language, or None for the last one
        :param is_for_all: Whether it is for all the songs, or None to leave it as it is
        :return: Why it does not work, or None. The computer tells how it can be solved.
        """
        item = self.service_item
        if is_for_all is not None:
            self.settings.setValue('translation/for all songs', is_for_all)
        is_for_all = self.settings.value('translation/for all songs')
        if not is_visible:
            self.on_show_translation(False)
            return None
        is_possible = can_translate(item)
        if not is_possible and not is_for_all:
            return 'not-possible'
        manager = Registry().get('translation_manager')
        language = language or (is_possible and item.translation_language) or \
            self.settings.value('translation/language')
        if language not in manager.get_languages():
            tell('no-language')
            return 'no-language'
        if is_for_all:
            self.settings.setValue('translation/language', language)
            self.settings.setValue('translation/is on', True)
            if not is_possible:
                # It starts with the next song
                return None
        if item.translation_language != language:
            problem = manager.get_problem(get_slides(item), language)
            if problem == 'same-language':
                # For all the songs it is on, and is seen with the next one in another language
                return None if is_for_all else problem
            # If the package is missing this asks for it
            self.translate_item(language)
            if problem:
                return problem
        else:
            self.on_show_translation(True)
        return None

    def translate_item(self, language, is_quiet=False):
        """
        Translate the item. It goes on in the background, and the translation is shown when it is ready.

        :param language: The code of the language
        :param is_quiet: Do not ask or tell anything
        """
        item = self.service_item
        if not is_quiet:
            self.settings.setValue('translation/language', language)

        def on_ready():
            """Show the translation, if the item is still there"""
            if self.service_item == item:
                self.show_translation(language, is_quiet)
                if not self.is_processing:
                    # Otherwise the new version waits for the one which is being shown, and asks for this by itself
                    self.update_translation()

        Registry().get('translation_manager').translate_slides(get_slides(item), language, on_ready, is_quiet=is_quiet)

    def show_translation(self, language, is_quiet=False):
        """
        Show a translation which has been made. If this is not the live controller, the live item does not change, but
        there is a button to update it.

        :param language: The code of the language, or None to remove the translation
        :param is_quiet: Leave it hidden if it is hidden
        """
        item = self.service_item
        translations = Registry().get('translation_manager').get_translations(get_slides(item), language)
        is_hidden = item.is_translation_hidden and is_quiet
        if (language, translations, is_hidden) == (item.translation_language, item.translations,
                                                   item.is_translation_hidden):
            return
        new_item = copy.copy(item)
        new_item.set_translation(language, translations)
        new_item.set_translation_hidden(is_hidden)
        if not is_quiet and self.settings.value('translation/for all songs'):
            self.settings.setValue('translation/is on', bool(language))
        self.show_new_version(new_item)

    def show_new_version(self, new_item):
        """
        Show the same item with another translation, also where else it is

        :param new_item: The new version of the item
        """
        item = self.service_item
        controllers = [self]
        if self.is_live and self.preview_controller.service_item == item:
            controllers.append(self.preview_controller)
        elif not self.is_live and self.live_controller.service_item == item and \
                not self.settings.value('translation/for all songs'):
            self.live_controller.show_edited_bar(new_item)
        for controller in controllers:
            controller.show_reordered_item(new_item, get_same_row(controller.service_item, new_item,
                                                                  controller.selected_row))
        self.service_manager.replace_same_item(new_item)

    def refresh_translation(self):
        """
        Make the translation of the item again, if some of it is not valid any more
        """
        item = self.service_item
        if item and item.translation_language:
            self.translate_item(item.translation_language, is_quiet=True)

    def on_correct_translation(self):
        """
        Correct the translation by hand
        """
        item = self.service_item
        form = TranslationForm(get_slides(item), item.translation_language, self.main_window)

        def on_saved():
            """Show the new version"""
            if self.service_item == item and item.translation_language:
                self.show_translation(item.translation_language)

        form.saved.connect(on_saved)
        form.show()

    @staticmethod
    def can_edit_verse(item):
        """
        Can the verses of an item be edited one by one?

        :param item: The service item
        """
        return bool(item and item.is_text() and item.edit_id and item.is_capable(ItemCapabilities.CanEdit) and
                    hasattr(Registry().get(item.name), 'on_quick_edit'))

    def on_slide_menu(self, position):
        """
        Show the menu of the slide under the mouse. In the live controller the slide does not go live.

        :param position: The position in the list
        """
        row = self.preview_widget.rowAt(position.y())
        if not self.can_edit_verse(self.service_item) or row < 0:
            return
        menu = QtWidgets.QMenu(self.preview_widget)
        action = menu.addAction(self.edit_verse_action.icon(), self.edit_verse_action.text())
        action.setShortcut(self.edit_verse_action.shortcut())
        action.triggered.connect(lambda: self.edit_verse(row))
        menu.aboutToHide.connect(menu.deleteLater)
        menu.popup(self.preview_widget.viewport().mapToGlobal(position))

    def on_edit_verse(self, *args):
        """
        Edit the verse of the selected slide
        """
        self.edit_verse(self.preview_widget.current_slide_number())

    def edit_verse(self, row):
        """
        Edit the verse of a slide right in the list. Items which cannot be edited verse by verse are ignored.

        :param row: The row of the slide
        """
        if not self.preview_widget.finish_editing():
            return
        # Saving the previous text may have changed the item
        item = self.service_item
        if not self.can_edit_verse(item) or not 0 <= row < len(item.display_slides):
            return
        slide = item.display_slides[row]
        verse = Registry().get(item.name).on_quick_edit(item.edit_id, slide['verse'], slide['text'])
        if not verse:
            return
        text, save_verse = verse

        def save(new_text):
            """Save the verse, then show it"""
            error, new_item = save_verse(new_text)
            if new_item:
                self.preview_widget.stop_editing()
                self.show_edited_verse(item, new_item)
            return error

        self.preview_widget.start_editing(row, text, save)

    def show_edited_verse(self, item, new_item):
        """
        Update the song wherever it is used. From the preview the live text only changes when the user asks for it.

        :param item: The item which has been edited
        :param new_item: The new version of it
        """
        self.preview_controller.refresh_edited_item(new_item)
        if not self.is_live:
            self.live_controller.replace_edited_item(new_item, update_live=False)
            self.main_window.show_status_message(translate('OpenLP.SlideController', 'Song saved.'))
            return
        # A remote may have sent something else live while the text was edited
        is_still_live = item == self.service_item
        self.replace_edited_item(new_item)
        if not is_still_live:
            message = translate('OpenLP.SlideController', 'Song saved. Another item is live now, so the live text has '
                                'not been changed.')
        elif self.current_hide_mode:
            message = translate('OpenLP.SlideController', 'Song saved and live text updated. The display is still '
                                'hidden.')
        else:
            message = translate('OpenLP.SlideController', 'Song saved and live text updated.')
        self.main_window.show_status_message(message)

    def on_clear(self):
        """
        Clear the preview bar and other bits.
        """
        self.preview_widget.clear_list()
        self.service_item = None
        self.update_live_dot()
        self.update_verse_bar()
        self.update_translation()
        if self.is_live:
            self.mediabar.setVisible(False)
        else:
            self.toolbar.set_widget_visible('editSong', False)
            self.toolbar.set_widget_visible('editPreviewVerse', False)
            self.toolbar.set_widget_visible('clear', False)

    def on_preview_add_to_service(self):
        """
        From the preview display request the Item to be added to service
        """
        if self.service_item:
            self.service_manager.add_service_item(self.service_item)

    def on_preview_double_click(self):
        """
        Triggered when a preview slide item is double clicked
        """
        if self.service_item:
            if self.settings.value('advanced/double click live'):
                # Live and Preview have issues if we have video or presentations
                # playing in both at the same time.
                if self.service_item.is_command():
                    Registry().execute('{text}_stop'.format(text=self.service_item.name.lower()),
                                       [self.service_item, self.is_live])
                if self.service_item.is_media():
                    self.on_media_close()
                self.on_go_live()
            # If ('advanced/double click live') is not enabled, double clicking preview adds the item to Service.
            # Prevent same item in preview from being sent to Service multiple times.
            # Changing the preview slide resets this flag to False.
            # Do note that this still allows to add item to Service multiple times if icon is clicked.
            elif not Registry().get_flag('has doubleclick added item to service') is True:
                self.on_preview_add_to_service()
                Registry().set_flag('has doubleclick added item to service', True)

    def on_go_live(self, field=None):
        """
        If preview copy slide item to live controller from Preview Controller
        """
        row = self.preview_widget.current_slide_number()
        if -1 < row < self.preview_widget.slide_count():
            if self.service_item.from_service:
                self.service_manager.preview_live(self.service_item.unique_identifier, row)
            else:
                self.live_controller.add_service_manager_item(self.service_item, row)
            self.live_controller.preview_widget.setFocus()

    def on_media_start(self, item):
        """
        Respond to the arrival of a media service item but only run if we have media

        :param item: The service item to be processed
        """
        if State().check_preconditions('media'):
            theme_data = item.get_theme_data()
            is_theme_background = BackgroundType.from_string(theme_data.background_type) in [BackgroundType.Stream,
                                                                                             BackgroundType.Video]
            if self.is_live and not item.is_media() and item.requires_media():
                self.media_controller.load_media(self.controller_type, item, is_theme_background)
            elif self.is_live:
                if self._current_hide_mode == HideMode.Theme:
                    self.set_hide_mode(HideMode.Blank)
                self.media_controller.load_media(self.controller_type, item)
            elif item.is_media():
                self.media_controller.load_media(self.controller_type, item)
            if not self.is_live:
                self.preview_display.show()

    def on_media_close(self):
        """
        Respond to a request to close the Video if we have media
        """
        if State().check_preconditions('media'):
            self.media_controller.media_reset(self, delayed=True)

    def _reset_blank(self, no_theme):
        """
        Used by command items which provide their own displays to reset the screen hide attributes

        :param no_theme: Does the new item support theme-blanking.
        """
        if self._current_hide_mode == HideMode.Theme and no_theme:
            # The new item-type doesn't support theme-blanking, so 'switch' to normal blanking.
            self.set_hide_mode(HideMode.Blank)
        else:
            self.set_hide_mode(self._current_hide_mode)

    def get_hide_mode(self):
        """
        Determine what the hide mode should be according to the blank button
        """
        return self.current_hide_mode if self.is_live else None


class PreviewController(RegistryBase, SlideController):
    """
    Set up the Preview Controller.
    """
    slidecontroller_preview_set = QtCore.Signal(list)
    slidecontroller_preview_next = QtCore.Signal()
    slidecontroller_preview_previous = QtCore.Signal()
    slidecontroller_preview_clear = QtCore.Signal()

    def __init__(self, *args, **kwargs):
        """
        Set up the base Controller as a preview.
        """
        self.__registry_name = 'preview_controller'
        super().__init__(*args, **kwargs)
        self.split = 0
        self.type_prefix = 'preview'
        self.category = 'Preview Toolbar'

    def bootstrap_initialise(self):
        """
        process the bootstrap initialise request
        """
        self.initialise()

    def bootstrap_post_set_up(self):
        """
        process the bootstrap post setup request
        """
        self.post_set_up()


class LiveController(RegistryBase, SlideController):
    """
    Set up the Live Controller.
    """
    slidecontroller_live_set = QtCore.Signal(list)
    slidecontroller_live_next = QtCore.Signal()
    slidecontroller_live_previous = QtCore.Signal()
    slidecontroller_toggle_display = QtCore.Signal(str)
    slidecontroller_live_clear = QtCore.Signal()
    mediacontroller_live_play = QtCore.Signal()
    mediacontroller_live_pause = QtCore.Signal()
    mediacontroller_live_stop = QtCore.Signal()

    def __init__(self, *args, **kwargs):
        """
        Set up the base Controller as a live.
        """
        self.__registry_name = 'live_controller'
        super().__init__(*args, **kwargs)
        self.is_live = True
        self.split = 1
        self.type_prefix = 'live'
        # The audience only sees the last picture of a shared screen
        self.is_frozen = False
        self.keypress_queue = deque()
        self.category = UiStrings().LiveToolbar
        ActionList.get_instance().add_category(str(self.category), CategoryOrder.standard_toolbar)

    def bootstrap_initialise(self):
        """
        process the bootstrap initialise request
        """
        self.initialise()

    def bootstrap_post_set_up(self):
        """
        process the bootstrap post setup request
        """
        self.post_set_up()
