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
The :mod:`~openlp.core.ui.tourform` module contains the tour of the new functions. It opens by itself the first time,
and shows where every function is in the main window, which can be used in the meantime. An animation shows what to do,
and the tour notices when the user has really done it.
"""
from dataclasses import dataclass
from typing import Callable

from PySide6 import QtCore, QtGui, QtWidgets

from openlp.core.common.i18n import LanguageManager, translate
from openlp.core.common.mixins import RegistryProperties
from openlp.core.common.registry import Registry
from openlp.core.lib import speech
from openlp.core.ui.icons import UiIcons
from openlp.core.ui.style import get_colors
from openlp.core.widgets.dialogs import create_scroll_area, fit_to_screen
from openlp.core.widgets.tourscene import TourScene

# Raise it when there is something new to show, and the tour opens again by itself
TOUR_VERSION = 6
MARGIN = 12


@dataclass
class Step(object):
    """
    A page of the tour
    """
    icon: QtGui.QIcon
    title: str
    text: str
    # Gives what is pointed out in the main window: widgets, of which the first visible one is taken, or a menu
    targets: tuple = ()
    button: str = ''
    action: Callable = None
    # The name of the animation
    scene: str = ''
    # What the user can try now, and what changes when it is done
    task: str = ''
    watch: Callable = None
    # A setting which gets its old value again after the user has tried it
    setting: str = ''
    needs_song: bool = False


class Highlight(QtWidgets.QWidget):
    """
    A frame around a part of a window. The mouse goes through it.
    """
    def __init__(self, parent):
        """
        Create it, still hidden
        """
        super().__init__(parent)
        self.setAttribute(QtCore.Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setFocusPolicy(QtCore.Qt.FocusPolicy.NoFocus)
        self.hide()

    def show_at(self, rect):
        """
        Show it around a rectangle of the window
        """
        rect = rect.adjusted(-4, -4, 4, 4).intersected(self.parentWidget().rect())
        if self.geometry() != rect:
            self.setGeometry(rect)
        if self.isHidden():
            self.show()
        self.raise_()

    def paintEvent(self, event):
        """
        Draw the frame
        """
        painter = QtGui.QPainter(self)
        painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        colour = QtGui.QColor(get_colors()['accent_hover'])
        painter.setPen(QtGui.QPen(colour, 4))
        colour.setAlpha(30)
        painter.setBrush(colour)
        painter.drawRoundedRect(self.rect().adjusted(2, 2, -3, -3), 6, 6)


class TourForm(QtWidgets.QDialog, RegistryProperties):
    """
    The window of the tour. It does not block the others.
    """
    def __init__(self, parent):
        """
        Create the window
        """
        super().__init__(parent, QtCore.Qt.WindowType.WindowSystemMenuHint | QtCore.Qt.WindowType.WindowTitleHint |
                         QtCore.Qt.WindowType.WindowCloseButtonHint)
        self.setObjectName('tour_form')
        self.setWindowTitle(translate('OpenLP.TourForm', 'Discover What Is New'))
        self.steps = self.get_steps()
        self.index = 0
        self.done_steps = set()
        self.first_value = None
        self.old_setting = None
        self.highlight = Highlight(parent)
        self.setup_ui()
        # The main window can be moved or changed while the tour is open
        self.follow_timer = QtCore.QTimer(self)
        self.follow_timer.setInterval(250)
        self.follow_timer.timeout.connect(self.update_highlight)
        self.follow_timer.timeout.connect(self.check_task)

    def setup_ui(self):
        """
        Create the widgets
        """
        fit_to_screen(self, QtCore.QSize(500, 500))
        layout = QtWidgets.QVBoxLayout(self)
        page = QtWidgets.QWidget(self)
        page_layout = QtWidgets.QVBoxLayout(page)
        title_layout = QtWidgets.QHBoxLayout()
        self.icon_label = QtWidgets.QLabel(page)
        self.title_label = QtWidgets.QLabel(page)
        self.title_label.setWordWrap(True)
        font = self.title_label.font()
        font.setPointSizeF(font.pointSizeF() * 1.5)
        font.setBold(True)
        self.title_label.setFont(font)
        title_layout.addWidget(self.icon_label)
        title_layout.addWidget(self.title_label, 1)
        page_layout.addLayout(title_layout)
        self.scene = TourScene(page)
        page_layout.addWidget(self.scene)
        self.text_label = QtWidgets.QLabel(page)
        self.text_label.setWordWrap(True)
        self.text_label.setTextFormat(QtCore.Qt.TextFormat.RichText)
        page_layout.addWidget(self.text_label)
        self.task_frame = QtWidgets.QFrame(page)
        self.task_frame.setObjectName('tour_task')
        task_layout = QtWidgets.QHBoxLayout(self.task_frame)
        self.task_icon = QtWidgets.QLabel(self.task_frame)
        self.task_label = QtWidgets.QLabel(self.task_frame)
        self.task_label.setWordWrap(True)
        self.task_label.setTextFormat(QtCore.Qt.TextFormat.RichText)
        self.example_button = QtWidgets.QPushButton(translate('OpenLP.TourForm', 'Open an example'), self.task_frame)
        self.example_button.setAutoDefault(False)
        self.example_button.clicked.connect(self.on_example_clicked)
        task_layout.addWidget(self.task_icon)
        task_layout.addWidget(self.task_label, 1)
        task_layout.addWidget(self.example_button)
        page_layout.addWidget(self.task_frame)
        self.task_frame.setStyleSheet('QFrame#tour_task { border: 1px solid palette(mid); border-radius: 6px; }')
        self.action_button = QtWidgets.QPushButton(page)
        self.action_button.setAutoDefault(False)
        page_layout.addWidget(self.action_button, 0, QtCore.Qt.AlignmentFlag.AlignLeft)
        page_layout.addStretch()
        self.scroll_area = create_scroll_area(page)
        layout.addWidget(self.scroll_area, 1)
        self.again_check_box = QtWidgets.QCheckBox(translate('OpenLP.TourForm', 'Show it again at the next start'),
                                                   self)
        layout.addWidget(self.again_check_box)
        button_layout = QtWidgets.QHBoxLayout()
        self.place_label = QtWidgets.QLabel(self)
        self.back_button = QtWidgets.QPushButton(translate('OpenLP.TourForm', '&Back'), self)
        self.back_button.setAutoDefault(False)
        self.next_button = QtWidgets.QPushButton(self)
        self.next_button.setDefault(True)
        button_layout.addWidget(self.place_label, 1)
        button_layout.addWidget(self.back_button)
        button_layout.addWidget(self.next_button)
        layout.addLayout(button_layout)
        self.action_button.clicked.connect(self.on_action_clicked)
        self.back_button.clicked.connect(lambda: self.show_step(self.index - 1))
        self.next_button.clicked.connect(self.on_next_clicked)

    def get_steps(self):
        """
        Get what the tour shows. What is switched off or not installed is left out.
        """
        window = self.main_window
        live, preview = self.live_controller, self.preview_controller
        songs = Registry().get('songs')
        steps = [
            Step(self.windowIcon() if self.windowIcon() and not self.windowIcon().isNull() else window.windowIcon(),
                 translate('OpenLP.TourForm', 'Welcome'),
                 translate('OpenLP.TourForm', '<p>This tour shows how OpenLP works. A short animation shows what to '
                           'do, and a blue frame shows where.</p><p>Try it at once in the main window: when you have '
                           'done it, the tour tells you. You can also go on without trying, and close the tour '
                           'whenever you want.</p>'), scene='live'),
            Step(UiIcons().live, translate('OpenLP.TourForm', 'Send a song live'),
                 translate('OpenLP.TourForm', '<p>The <b>preview</b> is only for you, <b>live</b> is what the audience '
                           'sees.</p><p>Double click a song in the library to open it in the preview, then use the '
                           'button with this symbol to send it live.</p>'),
                 (preview.toolbar, songs.list_view if songs else None), scene='live', needs_song=True,
                 task=translate('OpenLP.TourForm', 'Send a song live.'), watch=self.get_live_item),
            Step(UiIcons().arrow_down, translate('OpenLP.TourForm', 'Go through the verses'),
                 translate('OpenLP.TourForm', '<p>Click a verse of the live panel, or use the keys <b>\u2193</b> and '
                           '<b>\u2191</b>. The audience sees the verse which is selected.</p>'),
                 (live.preview_widget,), scene='next', needs_song=True,
                 task=translate('OpenLP.TourForm', 'Go to another verse in the live panel.'),
                 watch=lambda: [live.service_item and (self.get_live_item(), live.selected_row)]),
            Step(UiIcons().edit, translate('OpenLP.TourForm', 'Correct a verse at once'),
                 translate('OpenLP.TourForm', '<p>Right click a verse, in the preview or live, and choose <b>Quick '
                           'Edit</b>. You can also press F2.</p><p>Write directly in the list. <b>Ctrl+Enter</b> '
                           'saves, <b>Esc</b> cancels. When it is live, the screen, the song and the service '
                           'change together.</p>'),
                 (live.preview_widget, preview.preview_widget), scene='edit', needs_song=True,
                 task=translate('OpenLP.TourForm', 'Change a word of a verse and save it.'), watch=self.get_texts),
            Step(UiIcons().move_down, translate('OpenLP.TourForm', 'Change the order of the verses'),
                 translate('OpenLP.TourForm', '<p>When a song is open, its verses are in a row above the list: '
                           'V1 C1 V2…'
                           '</p><p>Click one to go there, drag it to move it, right click it to repeat it or take it '
                           'away. It only counts for this time, and with <b>+</b> you can save it in the song.</p>'),
                 (live.verse_bar, preview.verse_bar, live.preview_widget), scene='order', needs_song=True,
                 task=translate('OpenLP.TourForm', 'Move a verse to another place.'), watch=self.get_orders),
            Step(UiIcons().split_text, translate('OpenLP.TourForm', 'A few lines at a time'),
                 translate('OpenLP.TourForm', '<p>With <b>Lines per slide</b>, in the menu of this button, a verse is '
                           'shown one, two or more lines at a time. The bar below every slide tells how much of the '
                           'verse has been shown.</p>'),
                 (live.split_button, preview.split_button, live.toolbar, preview.toolbar), scene='lines',
                 needs_song=True, setting='themes/lines per slide',
                 task=translate('OpenLP.TourForm', 'Choose two lines per slide. Afterwards your setting comes back.'),
                 watch=lambda: self.settings.value('themes/lines per slide')),
            Step(UiIcons().projector, translate('OpenLP.TourForm', 'Projector output'),
                 translate('OpenLP.TourForm', '<p>This button leaves the projector free for another program, while the '
                           'livestream, the web pages and the previews go on. A yellow bar reminds you until the '
                           'output is on again.</p>'),
                 (live.output_button, live.toolbar), scene='output', setting='core/projector output',
                 task=translate('OpenLP.TourForm',
                                'Switch the output off, or on. Afterwards your setting comes back.'),
                 watch=lambda: self.settings.value('core/projector output')),
            Step(UiIcons().translate, translate('OpenLP.TourForm', 'Translate with a click'),
                 translate('OpenLP.TourForm', '<p>When a song is open, a button with this symbol appears here. The '
                           'first time you choose the language, then it shows and hides the translation.</p><p>The '
                           'arrow beside it opens the languages, your corrections, and whether it is for this song or '
                           'for all of them.</p><p>It also understands Hebrew with our letters, like "Al kol '
                           'hanissim". With <b>Correct the translation</b> you can choose among other versions, and '
                           'what you write is never replaced.</p>'),
                 (live.translate_button, preview.translate_button, live.toolbar, preview.toolbar), scene='translate')]
        if songs:
            steps.append(Step(
                UiIcons().clone, translate('OpenLP.TourForm', 'Several versions of a song'),
                translate('OpenLP.TourForm', '<p>Right click a song in the library and choose <b>Versions of the song, '
                          'New version</b>: you get a copy, with a name of your choice, for other words or another '
                          'order of the verses.</p><p>The library shows the song only once. Open it in the preview: '
                          'the button with this symbol chooses the version to edit or to send live. In <b>Versions '
                          'of the song, Manage the versions</b> you decide which one opens by default.</p>'),
                (songs.list_view, songs.toolbar)))
            steps.append(Step(
                UiIcons().download, translate('OpenLP.TourForm', 'New songs without typing'),
                translate('OpenLP.TourForm', '<p>In <b>File, Import</b> you can paste a text or open a picture: OpenLP '
                          'reads it and finds the verses and the chorus by itself.</p>') +
                (translate('OpenLP.TourForm', '<p>In the same menu you can open Innari.it and take a song from the '
                           'page, or import a whole collection.</p>')
                 if LanguageManager.get_language().lower().startswith('it') else ''),
                (window.file_menu,), translate('OpenLP.TourForm', 'Try with a text or a picture'),
                lambda: self.trigger('importSongTextItem'), scene='import'))
            steps.append(Step(
                UiIcons().hidden, translate('OpenLP.TourForm', 'Only the songbooks you use'),
                translate('OpenLP.TourForm', '<p>In <b>Song Maintenance, Songbooks</b> you can hide a songbook. Its '
                          'songs are no longer listed or found, but nothing is deleted, and the services which have '
                          'them still work.</p>'),
                (songs.toolbar,), translate('OpenLP.TourForm', 'Open it'), songs.on_song_maintenance_click,
                scene='books'))
            if speech.is_available() and self.settings.value('songs/listening offered'):
                steps.append(Step(
                    UiIcons().listen, translate('OpenLP.TourForm', 'OpenLP listens'),
                    translate('OpenLP.TourForm', '<p>With the microphone button OpenLP finds the song which is sung, '
                              'or the Bible verse which is said, and prepares it for you.</p><p>The sound stays on '
                              'this computer. The panel can be docked where you want.</p>'),
                    (songs.toolbar.actions_map.get('listen_action') and
                     songs.toolbar.widgetForAction(songs.toolbar.actions_map['listen_action']), songs.toolbar),
                    translate('OpenLP.TourForm', 'Open the panel'), songs.on_listen_click))
        steps += [
            Step(UiIcons().desktop, translate('OpenLP.TourForm', 'Present from a tablet or a phone'),
                 translate('OpenLP.TourForm', '<p>In <b>Tools, Present</b> choose what you want to show, and follow '
                           'the steps. The tablet scans a code and needs no password: it shows the notes and all the '
                           'slides together, and controls them and their videos.</p><p>You can also show the screen of '
                           'a computer, of Android or of an iPad. On Android you choose <b>Video</b>, <b>Slides and '
                           'texts</b> or <b>Only the sound</b>.</p><p>Without a camera, <b>Copy the link</b> gives you '
                           'an address which opens the app and logs in by itself. The app also has the remote, takes '
                           'files from PowerPoint with "Share", and tells you when there is a new version.</p>'),
                 (window.tools_menu,), translate('OpenLP.TourForm', 'Open it'), window.tools_screen_share_item.trigger),
            Step(UiIcons().network_stream, translate('OpenLP.TourForm', 'The new web remote'),
                 translate('OpenLP.TourForm', '<p>On the phone, <b>one tap goes live</b>: in the service or in the '
                           'search, which finds songs with a few letters. The button <b>+</b> only adds to the '
                           'service.</p><p>Below there are Back, Black and Next. Everything else is '
                           'under <b>More</b>: the editor of the songs, the themes, a light or dark look, the language '
                           'and the buttons at the bottom, which you can add and change. The addresses are in the '
                           'settings.</p>'),
                 (window.settings_menu,), translate('OpenLP.TourForm', 'Open the settings of the remote'),
                 lambda: self.open_settings(window.settings_form.api_tab), scene='phone'),
            Step(UiIcons().translate, translate('OpenLP.TourForm', 'The translation for guests'),
                 translate('OpenLP.TourForm', '<p>Guests scan a code and read the songs on their phone, each one in '
                           'the language they choose. They cannot control anything.</p><p>When a Bible is live they '
                           'see the same verses in the Bible of their language, if you have one.</p>'),
                 (window.tools_menu,), translate('OpenLP.TourForm', 'Open it'), window.tools_guests_item.trigger),
            Step(UiIcons().live, translate('OpenLP.TourForm', 'Texts for the livestream'),
                 translate('OpenLP.TourForm', '<p>OpenLP can send the texts to OBS with a transparent background '
                           '(NDI), with their own style: the projector does not change.</p><p>Long texts can be '
                           'divided, and you drag every part where you want it on the picture.</p>'),
                 (window.settings_menu,), translate('OpenLP.TourForm', 'Open the settings of the livestream'),
                 lambda: self.open_settings(window.settings_form.stream_tab)),
            Step(UiIcons().database, translate('OpenLP.TourForm', 'Your data is safe'),
                 translate('OpenLP.TourForm', '<p>When you close OpenLP it makes a backup by itself, once a day at '
                           'most. In <b>Tools, Backup</b> you can make one now, or go back to an older one.</p>'),
                 (window.tools_menu,), translate('OpenLP.TourForm', 'Open it'), window.tools_backup_item.trigger),
            Step(UiIcons().light_bulb, translate('OpenLP.TourForm', 'You are ready'),
                 translate('OpenLP.TourForm', '<p>You find this tour again in <b>Help, Discover What Is New</b>.</p>'
                           '<p>Try the new functions before the service, with the projector and the devices which you '
                           'will use.</p>'), (window.help_menu,))]
        return steps

    def get_live_item(self):
        """
        Get what is live, as something which can be compared
        """
        item = self.live_controller.service_item
        return item.unique_identifier if item else None

    def _get_text_items(self):
        """
        Get the songs and texts which are open
        """
        return [controller.service_item if controller.service_item and controller.service_item.is_text() else None
                for controller in (self.preview_controller, self.live_controller)]

    def get_texts(self):
        """
        Get the words of what is open. Another song is not a change of the words.
        """
        return [item and (item.edit_id, sorted({slide['verse']: slide['text'] for slide in item.slides}.items()))
                for item in self._get_text_items()]

    def get_orders(self):
        """
        Get the order of the verses of what is open
        """
        return [item and (item.edit_id, [slide['verse'] for slide in item.slides]) for item in self._get_text_items()]

    def is_task_done(self, old, new):
        """
        Has the user done it?

        :param old: What it was when the page was opened
        :param new: What it is now
        """
        if not new or not isinstance(new, list):
            return new != old and new is not None
        # Only the same song counts, before and after
        return any(before and after and before[0] == after[0] and before[1] != after[1]
                   for before, after in zip(old, new))

    def check_task(self):
        """
        Look whether the user has done what the page is about
        """
        step = self.steps[self.index]
        if not step.watch or self.index in self.done_steps:
            return
        value = step.watch()
        if self.is_task_done(self.first_value, value):
            self.done_steps.add(self.index)
            self.show_task()
        elif isinstance(value, list):
            # Another song may have been opened in the meantime
            self.first_value = value

    def show_task(self):
        """
        Show what can be tried, or that it is done
        """
        step = self.steps[self.index]
        is_done = self.index in self.done_steps
        self.task_frame.setVisible(bool(step.task))
        if not step.task:
            return
        self.task_icon.setPixmap((UiIcons().tick if is_done else UiIcons().light_bulb).pixmap(QtCore.QSize(24, 24)))
        self.task_label.setText('<b>{title}</b><br>{text}'.format(
            title=translate('OpenLP.TourForm', 'Done!') if is_done else translate('OpenLP.TourForm', 'Try it now'),
            text=translate('OpenLP.TourForm', 'Well done, you can go on.') if is_done else step.task))
        self.example_button.setVisible(step.needs_song and not is_done and Registry().has('songs'))

    def on_example_clicked(self):
        """
        Open a song to try things with. It is not in the library, and is deleted when OpenLP is closed.
        """
        Registry().get('songs').open_example_song(translate('OpenLP.TourForm', 'Example'), [
            translate('OpenLP.TourForm', 'This is the first verse{n}it has four lines{n}and nobody sings it{n}it is '
                      'only an example').replace('{n}', '\n'),
            translate('OpenLP.TourForm', 'This is the chorus{n}it comes back again').replace('{n}', '\n'),
            translate('OpenLP.TourForm', 'This is the second verse{n}you can change it{n}you can move it{n}nothing '
                      'can go wrong').replace('{n}', '\n')])

    def restore_setting(self):
        """
        Give the setting which was tried its old value
        """
        setting = self.steps[self.index].setting
        if not setting or self.old_setting is None or self.settings.value(setting) == self.old_setting:
            return
        if setting == 'core/projector output':
            self.live_controller.set_projector_output(self.old_setting)
        else:
            self.live_controller.set_text_parts(setting, self.old_setting)

    def trigger(self, name):
        """
        Use an entry of a menu of a plugin

        :param name: The name of the action
        """
        action = self.main_window.findChild(QtGui.QAction, name)
        if action:
            action.trigger()

    def open_settings(self, tab):
        """
        Open the settings at a page
        """
        self.main_window.settings_form.exec(tab.tab_title_visible)

    def showEvent(self, event):
        """
        Start from the beginning. It counts as seen now, also if the computer is switched off.
        """
        super().showEvent(event)
        self.settings.setValue('core/tour version', TOUR_VERSION)
        self.show_step(0)
        self.follow_timer.start()

    def hideEvent(self, event):
        """
        Remove the frame, and remember if the tour is wanted again
        """
        super().hideEvent(event)
        self.restore_setting()
        self.old_setting = None
        self.follow_timer.stop()
        self.highlight.hide()
        self.settings.setValue('core/tour version', 0 if self.again_check_box.isChecked() else TOUR_VERSION)

    def show_step(self, index):
        """
        Show a page

        :param index: The number of the page, from 0
        """
        self.restore_setting()
        self.index = max(0, min(index, len(self.steps) - 1))
        step = self.steps[self.index]
        self.old_setting = self.settings.value(step.setting) if step.setting else None
        self.first_value = step.watch() if step.watch else None
        self.scene.play(step.scene)
        self.show_task()
        is_last = self.index == len(self.steps) - 1
        self.icon_label.setPixmap(step.icon.pixmap(QtCore.QSize(40, 40)))
        self.title_label.setText(step.title)
        self.text_label.setText(step.text)
        self.action_button.setText(step.button)
        self.action_button.setVisible(bool(step.button))
        self.place_label.setText(translate('OpenLP.TourForm', '{number} of {count}').format(
            number=self.index + 1, count=len(self.steps)))
        self.back_button.setEnabled(self.index > 0)
        self.next_button.setText(translate('OpenLP.TourForm', '&Close') if is_last else
                                 translate('OpenLP.TourForm', '&Next'))
        self.scroll_area.verticalScrollBar().setValue(0)
        self.setAccessibleDescription(f'{step.title}. {self.place_label.text()}')
        self.update_highlight()
        self.keep_clear()

    def on_next_clicked(self):
        """
        Go on, or close at the end
        """
        if self.index == len(self.steps) - 1:
            self.accept()
        else:
            self.show_step(self.index + 1)

    def on_action_clicked(self):
        """
        Open what the page is about
        """
        self.highlight.hide()
        self.steps[self.index].action()

    def get_target(self):
        """
        Find what has to be pointed out

        :return: Its place in the main window, or None if it can not be seen
        """
        window = self.highlight.parentWidget()
        for target in self.steps[self.index].targets:
            if isinstance(target, QtWidgets.QMenu):
                bar = window.menuBar()
                return QtCore.QRect(bar.mapTo(window, bar.actionGeometry(target.menuAction()).topLeft()),
                                    bar.actionGeometry(target.menuAction()).size())
            # A panel can be another window
            if target and target.isVisible() and target.window() is window and not target.visibleRegion().isEmpty():
                return QtCore.QRect(target.mapTo(window, QtCore.QPoint(0, 0)), target.size())
        return None

    def update_highlight(self):
        """
        Put the frame where it has to be now
        """
        rect = self.get_target()
        if rect and not QtWidgets.QApplication.activeModalWidget():
            self.highlight.show_at(rect)
        else:
            self.highlight.hide()

    def keep_clear(self):
        """
        Do not cover what is pointed out
        """
        window = self.highlight.parentWidget()
        rect = self.get_target()
        if not rect:
            return
        rect.moveTopLeft(window.mapToGlobal(rect.topLeft()))
        frame = self.frameGeometry()
        if not frame.intersects(rect):
            return
        area = window.screen().availableGeometry()
        for point in (QtCore.QPoint(rect.left() - frame.width() - MARGIN, frame.top()),
                      QtCore.QPoint(rect.right() + MARGIN, frame.top()),
                      QtCore.QPoint(frame.left(), rect.bottom() + MARGIN),
                      QtCore.QPoint(frame.left(), rect.top() - frame.height() - MARGIN)):
            if area.contains(QtCore.QRect(point, frame.size())):
                self.move(point)
                return


def show_tour():
    """
    Show the tour. There is only one window.
    """
    form = Registry().get('tour_form') if Registry().has('tour_form') else None
    if form is None:
        form = TourForm(Registry().get('main_window'))
        Registry().register('tour_form', form)
    form.show()
    form.raise_()
    form.activateWindow()
    return form


def show_tour_when_ready():
    """
    Show the tour if it was not seen yet, after the questions which can be there at the start
    """
    if Registry().get('settings').value('core/tour version') >= TOUR_VERSION:
        return
    if QtWidgets.QApplication.activeModalWidget():
        QtCore.QTimer.singleShot(1000, show_tour_when_ready)
    else:
        show_tour()
