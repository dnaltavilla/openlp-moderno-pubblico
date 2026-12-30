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
import copy
import logging
from pathlib import Path

from PySide6 import QtCore

from openlp.core.common.registry import Registry
from openlp.core.display.screens import ScreenList
from openlp.core.lib import ServiceItemContext
from openlp.core.lib.programsound import ProgramSound
from openlp.core.ui import HideMode
from openlp.plugins.presentations.lib.pdfcontroller import PDF_CONTROLLER_FILETYPES
from openlp.plugins.presentations.lib.presentationcontroller import PresentationList


log = logging.getLogger(__name__)


class Controller(object):
    """
    This is the Presentation listener who acts on events from the slide controller and passes the messages on the
    correct presentation handlers.
    """
    log.info('Controller loaded')

    def __init__(self, live):
        """
        Constructor
        """
        self.is_live = live
        self.doc = None
        self.hide_mode = None
        self.media_status = None
        self.step_status = None
        # Is the show running, as far as OpenLP knows?
        self.is_running = False
        # It does not start again before the user wants to see it
        self.is_interrupted = False
        # The sound of the other program while the user does not want to hear it
        self.sound = None
        log.info('{name} controller loaded'.format(name=live))

    def add_handler(self, controller, file, hide_mode, slide_no, unique_id):
        """
        Add a handler, which is an instance of a presentation and slidecontroller combination. If the slidecontroller
        has a display then load the presentation.
        """
        log.debug('Live = {live}, add_handler {handler}'.format(live=self.is_live, handler=file))
        self.controller = controller
        self.is_running = self.is_interrupted = False
        self.doc = self.controller.add_document(file)
        if not self.doc.load_presentation():
            # Display error message to user
            # Inform slidecontroller that the action failed?
            self.doc.ui_slidenumber = 0
            return
        PresentationList().add(self.doc, f'{unique_id}_is_live_{self.is_live}')
        self.doc.ui_slidenumber = slide_no
        self.hide_mode = hide_mode
        log.debug('add_handler, slide_number: {slide:d}'.format(slide=slide_no))
        if self.is_live:
            if self.doc.ui_slidenumber == 0:
                self.doc.ui_slidenumber = 1
            if hide_mode == HideMode.Screen:
                Registry().execute('live_display_hide', HideMode.Screen)
                self.stop()
            elif hide_mode == HideMode.Theme:
                self.blank(hide_mode)
            elif hide_mode == HideMode.Blank:
                self.blank(hide_mode)
            else:
                self.doc.start_presentation()
                self._set_running()
                Registry().execute('live_display_hide', HideMode.Screen)
                if slide_no > 0:
                    self.slide(slide_no)

    def _set_running(self):
        """
        The show has started
        """
        self.is_running = True
        if self.is_live:
            Registry().execute('slidecontroller_live_running', True)

    def activate(self):
        """
        Active the presentation, and show it on the screen. Use the last slide number.
        """
        log.debug('Live = {live}, activate'.format(live=self.is_live))
        if not self.doc:
            return False
        if self.doc.is_active():
            if self.is_live and not self.is_running:
                # It was only too busy to answer, and its place has been taken by a black screen
                Registry().execute('live_display_hide', HideMode.Screen)
                self._set_running()
            return True
        if not self.doc.is_loaded():
            if not self.doc.load_presentation():
                log.warning('Failed to activate {path}'.format(path=self.doc.file_path))
                return False
        if self.is_live:
            self.doc.start_presentation()
            # Its place could have been taken by a black screen
            Registry().execute('live_display_hide', HideMode.Screen)
            if self.doc.ui_slidenumber > 1:
                if self.doc.ui_slidenumber > self.doc.get_slide_count():
                    self.doc.ui_slidenumber = self.doc.get_slide_count()
                self.doc.goto_slide(self.doc.ui_slidenumber)
            place, self.doc.place = self.doc.place, None
            if place and place['slide'] == self.doc.ui_slidenumber:
                self.doc.goto_place(place)
        if self.doc.is_active():
            self._set_running()
            return True
        else:
            log.warning('Failed to activate {path}'.format(path=self.doc.file_path))
            return False

    def slide(self, slide):
        """
        Go to a specific slide
        """
        log.debug('Live = {live}, slide'.format(live=self.is_live))
        if not self.doc:
            return
        if not self.is_live:
            return
        self.doc.ui_slidenumber = int(slide) + 1
        if self.hide_mode:
            self.poll()
            return
        if not self.activate():
            return
        self.doc.goto_slide(int(slide) + 1)
        self.poll()

    def first(self):
        """
        Based on the handler passed at startup triggers the first slide.
        """
        log.debug('Live = {live}, first'.format(live=self.is_live))
        if not self.doc:
            return
        if not self.is_live:
            return
        self.doc.ui_slidenumber = 1
        if self.hide_mode:
            # It begins again, and not with the animation where it was
            self.doc.place = None
            self.poll()
            return
        if not self.activate():
            return
        self.doc.start_presentation()
        self.poll()

    def last(self):
        """
        Based on the handler passed at startup triggers the last slide.
        """
        log.debug('Live = {live}, last'.format(live=self.is_live))
        if not self.doc:
            return
        if not self.is_live:
            return
        self.doc.ui_slidenumber = self.doc.get_slide_count()
        if self.hide_mode:
            self.poll()
            return
        if not self.activate():
            return
        self.doc.goto_slide(self.doc.get_slide_count())
        self.poll()

    def next(self):
        """
        Based on the handler passed at startup triggers the next slide event.
        """
        log.debug('Live = {live}, next'.format(live=self.is_live))
        return self._step(True)

    def previous(self):
        """
        Based on the handler passed at startup triggers the previous slide event.
        """
        log.debug('Live = {live}, previous'.format(live=self.is_live))
        return self._step(False)

    def _step(self, is_forward):
        """
        Go on or back by one animation or slide

        :return: Whether there was nothing more in this direction
        """
        if not self.doc or not self.is_live:
            return False
        if self.hide_mode:
            if self.doc.is_active():
                number = self.doc.ui_slidenumber + (1 if is_forward else -1)
                self.doc.ui_slidenumber = max(1, min(number, self.doc.get_slide_count()))
                self.poll()
            return False
        # If somebody has closed the show it starts again, at the slide where it was
        if not self.activate():
            return False
        result = self.doc.next_step() if is_forward else self.doc.previous_step()
        self.poll()
        return result

    def shutdown(self, unique_id):
        """
        Based on the handler passed at startup triggers slide show to shut down.
        """
        log.debug('Live = {live}, shutdown'.format(live=self.is_live))
        presentation_to_close = PresentationList().get_presentation_by_id(f'{unique_id}_is_live_{self.is_live}')
        if presentation_to_close:
            PresentationList().remove(f'{unique_id}_is_live_{self.is_live}')
            if presentation_to_close is self.doc:
                self.set_muted(False)
                self.is_running = False
                self.doc = None
            presentation_to_close.close_presentation()

    def blank(self, hide_mode):
        """
        Instruct the controller to blank the presentation.
        """
        log.debug('Live = {live}, blank'.format(live=self.is_live))
        self.hide_mode = hide_mode
        if not self.doc:
            return
        if not self.is_live:
            return
        if self.is_interrupted:
            # There is no show which could be hidden
            Registry().execute('live_display_hide', hide_mode)
            return
        if hide_mode == HideMode.Theme:
            if not self.doc.is_loaded():
                return
            if not self.doc.is_active():
                return
            Registry().execute('live_display_hide', HideMode.Theme)
        elif hide_mode == HideMode.Blank:
            if not self.activate():
                return
            self.doc.blank_screen()
        elif hide_mode == HideMode.Screen:
            self.stop()

    def stop(self):
        """
        Instruct the controller to stop and hide the presentation.
        """
        log.debug('Live = {live}, stop'.format(live=self.is_live))
        # The document has not been loaded yet, so don't do anything. This can happen when going live with a
        # presentation while blanked to desktop.
        if not self.doc:
            return
        # Save the current slide number to be able to return to this slide if the presentation is activated again.
        if self.doc.is_active():
            self.doc.ui_slidenumber = self.doc.get_slide_number()
            if self.is_live:
                self.doc.place = self.doc.get_place()
        self.hide_mode = HideMode.Screen
        if not self.doc:
            return
        if not self.is_live:
            return
        if not self.doc.is_loaded():
            return
        if not self.doc.is_active():
            return
        self.is_running = False
        self.doc.stop_presentation()

    def interrupt(self):
        """
        End the show. It only starts again when the user shows it, or sends something to live.
        """
        log.debug('Live = {live}, interrupt'.format(live=self.is_live))
        self.stop()
        self.is_interrupted = True
        self.is_running = False
        self.update_media()

    def pause(self):
        """
        Something else is shown for a while. The file stays open, so that the show can go on at once.
        """
        log.debug('Live = {live}, pause'.format(live=self.is_live))
        self.set_muted(False)
        self.stop()
        self.is_interrupted = False
        self.is_running = False
        self.update_media()

    def resume(self, hide_mode, slide_no):
        """
        Go on with the presentation which was paused

        :param hide_mode: What is shown instead of it, or None
        :param slide_no: The slide, starting at 0
        """
        log.debug('Live = {live}, resume'.format(live=self.is_live))
        self.doc.ui_slidenumber = slide_no + 1
        if hide_mode is None:
            self.unblank()
        else:
            self.hide_mode = hide_mode
            Registry().execute('live_display_hide', hide_mode)

    def unblank(self):
        """
        Instruct the controller to unblank the presentation.
        """
        log.debug('Live = {live}, unblank'.format(live=self.is_live))
        self.hide_mode = None
        self.is_interrupted = False
        if not self.doc:
            return
        if not self.is_live:
            return
        if not self.activate():
            return
        # if a different slide has been selected while blank, this will transfer to the correct slide
        if not self.doc.keeps_slide or self.doc.get_slide_number() != self.doc.ui_slidenumber:
            self.doc.goto_slide(self.doc.ui_slidenumber)
        self.doc.unblank_screen()
        Registry().execute('live_display_hide', HideMode.Screen)

    def poll(self):
        if not self.doc:
            return
        self.doc.poll_slidenumber(self.is_live, self.hide_mode)
        self.update_steps()

    def watch(self):
        """
        Find out what has changed by itself: the slide, the video, or that somebody has closed the show
        """
        if self.doc and self.is_running and not self.hide_mode and not self.doc.is_still_active():
            log.warning('The presentation was closed by somebody else')
            self.is_running = False
            if len(ScreenList()) == 1:
                # The user wants to use the computer: nothing covers the screen, and it does not start again by itself
                self.hide_mode = HideMode.Screen
                self.is_interrupted = True
            else:
                # The audience must not see the desktop. The next command starts the presentation again.
                Registry().execute('live_display_hide', HideMode.Blank)
            Registry().execute('slidecontroller_live_running', False)
        if self.sound:
            # Another video could have begun
            self.sound.apply(None, True)
        self.poll()
        self.update_media()

    def set_muted(self, is_muted):
        """
        Switch the sound of the other program off or on again. The presentation goes on.

        :param is_muted: Nothing is heard
        """
        if is_muted and self.doc and self.is_live:
            window = self.doc._get_slide_window() if hasattr(self.doc, '_get_slide_window') else None
            self.sound = self.sound or ProgramSound(window=window)
            self.sound.apply(None, True)
        elif not is_muted and self.sound:
            self.sound.restore()
            self.sound = None

    def update_steps(self):
        """
        Tell how many of the animations of this slide the audience has seen
        """
        if not self.is_live:
            return
        status = self.doc.get_steps() if self.doc and self.is_running and not self.hide_mode else None
        if status != self.step_status:
            self.step_status = status
            Registry().execute('slidecontroller_live_steps', status)

    def update_media(self):
        """
        Tell what the video of this slide does
        """
        if not self.is_running:
            self.update_steps()
        status = self.doc.get_media_status() if self.doc and self.is_running else None
        if status != self.media_status:
            self.media_status = status
            Registry().execute('slidecontroller_live_media', status)

    def control_media(self, action):
        """
        Control the video of this slide
        """
        if self.doc and self.is_running:
            self.doc.control_media(action)
            self.update_media()

    def attempt_screenshot(self, index):
        """
        Tries to perform a live screenshot when visible service item uses ProvidesOwnDisplay flag.

        :returns: A tuple: whether the request succedded, and then the image.
        """
        if self.is_live:
            return self.doc.attempt_screenshot(index)
        return (False, None)


class MessageListener(object):
    """
    This is the Presentation listener who acts on events from the slide controller and passes the messages on the
    correct presentation handlers
    """
    log.info('Message Listener loaded')

    def __init__(self, media_item):
        self._setup(media_item)

    def _setup(self, media_item):
        """
        Start up code moved out to make mocking easier
        :param media_item: The plugin media item handing Presentations
        """
        self.controllers = media_item.controllers
        self.media_item = media_item
        self.preview_handler = Controller(False)
        self.live_handler = Controller(True)
        # messages are sent from core.ui.slidecontroller
        Registry().register_function('presentations_start', self.startup)
        Registry().register_function('presentations_stop', self.shutdown)
        Registry().register_function('presentations_hide', self.hide)
        Registry().register_function('presentations_interrupt', self.interrupt)
        Registry().register_function('presentations_pause', self.pause)
        Registry().register_function('presentations_resume', self.resume)
        Registry().register_function('presentations_first', self.first)
        Registry().register_function('presentations_previous', self.previous)
        Registry().register_function('presentations_next', self.next)
        Registry().register_function('presentations_last', self.last)
        Registry().register_function('presentations_slide', self.slide)
        Registry().register_function('presentations_blank', self.blank)
        Registry().register_function('presentations_unblank', self.unblank)
        Registry().register_function('presentations_attempt_screenshot', self.attempt_live_screenshot)
        Registry().register_function('presentations_is_shown', self.is_shown)
        Registry().register_function('presentations_window', self.get_window)
        Registry().register_function('presentations_media', self.control_media)
        Registry().register_function('presentations_mute', self.mute)
        self.timer = QtCore.QTimer()
        self.timer.setInterval(500)
        self.timer.timeout.connect(self.timeout)

    def startup(self, message):
        """
        Start of new presentation. Save the handler as any new presentations start here
        """
        log.debug('Startup called with message {text}'.format(text=message))
        is_live = message[1]
        item = message[0]
        hide_mode = message[2]
        file_path = Path(item.get_frame_path())
        self.handler = item.processor
        # When starting presentation from the servicemanager we convert
        # PDF/XPS/OXPS-serviceitems into image-serviceitems. When started from the mediamanager
        # the conversion has already been done at this point.
        file_type = file_path.suffix.lower()[1:]
        if file_type in PDF_CONTROLLER_FILETYPES:
            log.debug('Converting from pdf/xps/oxps/epub/cbz/fb2 to images for serviceitem with file {name}'
                      .format(name=file_path))
            # Create a copy of the original item, and then clear the original item so it can be filled with images
            item_cpy = copy.copy(item)
            item.__init__(None)
            context = ServiceItemContext.Live if is_live else ServiceItemContext.Preview
            self.media_item.generate_slide_data(item, item=item_cpy, context=context, file_path=file_path)
            # Some of the original serviceitem attributes is needed in the new serviceitem
            item.footer = item_cpy.footer
            item.from_service = item_cpy.from_service
            item.iconic_representation = item_cpy.icon
            item.main = item_cpy.main
            item.theme = item_cpy.theme
            item.unique_identifier = item_cpy.unique_identifier
            # When presenting PDF/XPS/OXPS, we are using the image presentation code,
            # so handler & processor is set to None, and we skip adding the handler.
            self.handler = None
        else:
            if self.handler == self.media_item.automatic:
                self.handler = self.media_item.find_controller_by_type(file_path)
                if not self.handler:
                    return
            else:
                # the saved handler is not present so need to use one based on file_path suffix.
                if not self.controllers[self.handler].available:
                    self.handler = self.media_item.find_controller_by_type(file_path)
                    if not self.handler:
                        return
        if is_live:
            controller = self.live_handler
        else:
            controller = self.preview_handler
        # When presenting PDF/XPS/OXPS, we are using the image presentation code,
        # so handler & processor is set to None, and we skip adding the handler.
        if self.handler is None:
            self.controller = controller
        else:
            controller.add_handler(self.controllers[self.handler], file_path, hide_mode, message[3],
                                   message[0].unique_identifier)
            self.timer.start()

    def slide(self, message):
        """
        React to the message to move to a specific slide.

        :param message: The message {1} is_live {2} slide
        """
        is_live = message[1]
        slide = message[2]
        if is_live:
            self.live_handler.slide(slide)
        else:
            self.preview_handler.slide(slide)

    def first(self, message):
        """
        React to the message to move to the first slide.

        :param message: The message {1} is_live
        """
        is_live = message[1]
        if is_live:
            self.live_handler.first()
        else:
            self.preview_handler.first()

    def last(self, message):
        """
        React to the message to move to the last slide.

        :param message: The message {1} is_live
        """
        is_live = message[1]
        if is_live:
            self.live_handler.last()
        else:
            self.preview_handler.last()

    def next(self, message):
        """
        React to the message to move to the next animation/slide.

        :param message: The message {1} is_live
        """
        is_live = message[1]
        if is_live:
            ret = self.live_handler.next()
            if Registry().get('settings').value('core/click live slide to unblank'):
                Registry().execute('slidecontroller_live_unblank')
            return ret
        else:
            return self.preview_handler.next()

    def previous(self, message):
        """
        React to the message to move to the previous animation/slide.

        :param message: The message {1} is_live
        """
        is_live = message[1]
        if is_live:
            ret = self.live_handler.previous()
            if Registry().get('settings').value('core/click live slide to unblank'):
                Registry().execute('slidecontroller_live_unblank')
            return ret
        else:
            return self.preview_handler.previous()

    def shutdown(self, message):
        """
        React to message to shutdown the presentation. I.e. end the show and close the file.

        :param message: The message {1} is_live
        """
        is_live = message[1]
        if is_live:
            self.live_handler.shutdown(message[0].unique_identifier)
            # Another presentation could have started before this one is closed
            if not self.live_handler.doc:
                self.timer.stop()
            self.live_handler.update_media()
        else:
            self.preview_handler.shutdown(message[0].unique_identifier)

    def hide(self, message):
        """
        React to the message to show the desktop.

        :param message: The message {1} is_live
        """
        is_live = message[1]
        if is_live:
            self.live_handler.stop()

    def interrupt(self, message):
        """
        React to the message to end the show, but to keep the presentation

        :param message: The message {1} is_live
        """
        if message[1]:
            self.live_handler.interrupt()

    def pause(self, message):
        """
        React to the message that something else is shown until the presentation goes on

        :param message: The message {1} is_live
        """
        if message[1]:
            # It must not say any more which slide is shown
            self.timer.stop()
            self.live_handler.pause()

    def resume(self, message):
        """
        React to the message to go on with the presentation which was paused

        :param message: The message {0} item {1} is_live {2} hide_mode {3} slide
        """
        doc = PresentationList().get_presentation_by_id(f'{message[0].unique_identifier}_is_live_True')
        if not message[1] or not doc or doc is not self.live_handler.doc:
            self.startup(message)
            return
        self.live_handler.resume(message[2], message[3])
        self.timer.start()

    def blank(self, message):
        """
        React to the message to blank the display.

        :param message: The message {1} is_live {2} slide
        """
        is_live = message[1]
        hide_mode = message[2]
        if is_live:
            self.live_handler.blank(hide_mode)

    def unblank(self, message):
        """
        React to the message to unblank the display.

        :param message: The message {1} is_live
        """
        is_live = message[1]
        if is_live:
            self.live_handler.unblank()

    def timeout(self):
        """
        The presentation may be timed or might be controlled by the application directly, rather than through OpenLP.
        Poll occasionally to check which slide is currently displayed so the slidecontroller view can be updated.
        """
        self.live_handler.watch()

    def is_shown(self):
        """
        Is the presentation on the screen? Otherwise a picture of the screen would show something else.
        """
        return bool(self.live_handler.doc and self.live_handler.doc.is_active())

    def get_window(self):
        """
        Get the handle of the window with the slide, or None when the other program does not tell it
        """
        doc = self.live_handler.doc
        return doc._get_slide_window() if doc and hasattr(doc, '_get_slide_window') else None

    def control_media(self, message):
        """
        Control the video of the slide

        :param message: The item, whether it is live, and the action
        """
        if message[1]:
            self.live_handler.control_media(message[2])

    def mute(self, message):
        """
        Switch the sound of the presentation off or on again

        :param message: The item, whether it is live, and whether nothing is heard
        """
        if message[1]:
            self.live_handler.set_muted(message[2])

    def attempt_live_screenshot(self, message):
        """
        Tries to perform a live screenshot when visible service item uses ProvidesOwnDisplay flag.

        :returns: A tuple: whether the request succedded, and then the image.
        """
        current_row = message[1]
        result = self.live_handler.attempt_screenshot(current_row)
        return result
