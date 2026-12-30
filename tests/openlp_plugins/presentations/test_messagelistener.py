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
This module contains tests for the lib submodule of the Presentations plugin.
"""
from unittest.mock import MagicMock, call, patch

import pytest

from openlp.core.common.registry import Registry
from openlp.core.ui import HideMode
from openlp.plugins.presentations.lib.mediaitem import MessageListener
from openlp.plugins.presentations.lib.messagelistener import Controller
from openlp.plugins.presentations.lib.presentationcontroller import PresentationList


@patch('openlp.plugins.presentations.lib.mediaitem.MessageListener._setup')
def test_start_presentation(media_mock, media_item):
    """
    Find and chose a controller to play a presentations.
    """
    # GIVEN: A single controller and service item wanting to use the controller
    mock_item = MagicMock()
    mock_item.processor = 'Powerpoint'
    mock_item.get_frame_path.return_value = "test.ppt"
    media_item.automatic = False
    mocked_controller = MagicMock()
    mocked_controller.available = True
    mocked_controller.supports = ['ppt']
    controllers = {
        'Powerpoint': mocked_controller
    }
    ml = MessageListener(media_item)
    ml.media_item = media_item
    ml.controllers = controllers
    ml.preview_handler = MagicMock()
    ml.timer = MagicMock()

    # WHEN: request the presentation to start
    ml.startup([mock_item, False, False, False])

    # THEN: The controllers will be setup.
    assert len(controllers) > 0, 'We have loaded a controller'


@patch('openlp.plugins.presentations.lib.mediaitem.MessageListener._setup')
def test_start_presentation_with_no_player(media_mock, media_item):
    """
    Find and chose a controller to play a presentations when the player is not available.
    """
    # GIVEN: A single controller and service item wanting to use the controller
    mock_item = MagicMock()
    mock_item.processor = 'Powerpoint'
    mock_item.get_frame_path.return_value = "test.ppt"
    media_item.automatic = False
    mocked_controller = MagicMock()
    mocked_controller.available = True
    mocked_controller.supports = ['ppt']
    mocked_controller1 = MagicMock()
    mocked_controller1.available = False
    mocked_controller1.supports = ['ppt']
    controllers = {
        'Impress': mocked_controller,
        'Powerpoint': mocked_controller1
    }
    ml = MessageListener(media_item)
    ml.media_item = media_item
    ml.controllers = controllers
    ml.preview_handler = MagicMock()
    ml.timer = MagicMock()

    # WHEN: request the presentation to start
    ml.startup([mock_item, False, False, False])

    # THEN: The controllers will be setup.
    assert len(controllers) > 0, 'We have loaded a controller'


@patch('openlp.plugins.presentations.lib.mediaitem.MessageListener._setup')
def test_start_pdf_presentation(media_mock, media_item):
    """
    Test the startup of pdf presentation succeed.
    """
    # GIVEN: A sservice item with a pdf
    mock_item = MagicMock()
    mock_item.processor = 'Pdf'
    mock_item.get_frame_path.return_value = "test.pdf"
    expected_identifier = mock_item.unique_identifier
    media_item.generate_slide_data = MagicMock()
    ml = MessageListener(media_item)
    ml.media_item = media_item
    ml.preview_handler = MagicMock()

    # WHEN: request the presentation to start
    ml.startup([mock_item, False, False, False])

    # THEN: The handler should be set to None
    assert ml.handler is None, 'The handler should be None'

    # THEN: unique_identifier should still be the same.
    assert mock_item.unique_identifier == expected_identifier, 'unique_identifier should not be changed'


def test_add_handler_failure():
    """
    Test that add_handler does set doc.slidenumber to 0 in case filed loading
    """
    # GIVEN: A Controller, a mocked doc-controller
    controller = Controller(True)
    mocked_doc_controller = MagicMock()
    mocked_doc = MagicMock()
    mocked_doc.load_presentation.return_value = False
    mocked_doc_controller.add_document.return_value = mocked_doc

    # WHEN: calling add_handler that fails
    controller.add_handler(mocked_doc_controller, MagicMock(), True, 0, "uuid")

    # THEN: ui_slidenumber should be 0
    assert controller.doc.ui_slidenumber == 0, 'doc.ui_slidenumber should be 0'


@patch('openlp.plugins.presentations.lib.messagelistener.PresentationList')
@patch('openlp.plugins.presentations.lib.messagelistener.Registry')
def test_add_handler_hide_mode_screen_and_slidenumber_zero(
        mocked_registry: MagicMock, mocked_presentation_list: MagicMock):
    """
    Test that add_handler calls stop() and Registry().execute() when hide_mode is HideMode.Screen.
    Also, verify that ui_slidenumber is set to 1 when slide_no = 0.
    """
    # GIVEN: A Controller, a mocked document controller, and dependencies
    controller = Controller(True)
    mocked_doc_controller = MagicMock()
    mocked_doc = MagicMock()
    mocked_doc.load_presentation.return_value = True
    mocked_doc_controller.add_document.return_value = mocked_doc
    mocked_registry_instance = mocked_registry.return_value

    # WHEN: Calling add_handler with hide_mode = HideMode.Screen and slide_no = 0
    with patch.object(controller, 'stop') as mocked_stop:
        controller.add_handler(mocked_doc_controller, MagicMock(), HideMode.Screen, 0, "uuid")

    # THEN: stop() and Registry.execute() should have been called, and ui_slidenumber should be set to 1
    mocked_registry_instance.execute.assert_called_with('live_display_hide', HideMode.Screen)
    mocked_stop.assert_called_once()
    assert controller.doc.ui_slidenumber == 1, 'doc.ui_slidenumber should be 1'


@patch('openlp.plugins.presentations.lib.messagelistener.PresentationList')
def test_add_handler_hide_mode_theme(mocked_presentation_list: MagicMock):
    """
    Test that add_handler calls blank() when hide_mode is HideMode.Theme.
    """
    # GIVEN: A Controller and a mocked document controller
    controller = Controller(True)
    mocked_doc_controller = MagicMock()
    mocked_doc = MagicMock()
    mocked_doc.load_presentation.return_value = True
    mocked_doc_controller.add_document.return_value = mocked_doc

    # WHEN: Calling add_handler with hide_mode = HideMode.Theme
    with patch.object(controller, 'blank') as mocked_blank:
        controller.add_handler(mocked_doc_controller, MagicMock(), HideMode.Theme, 1, "uuid")

    # THEN: blank() should have been called with HideMode.Theme
    mocked_blank.assert_called_once_with(HideMode.Theme)


@patch('openlp.plugins.presentations.lib.messagelistener.PresentationList')
def test_add_handler_hide_mode_blank(mocked_presentation_list: MagicMock):
    """
    Test that add_handler calls blank() when hide_mode is HideMode.Blank.
    """
    # GIVEN: A Controller and a mocked document controller
    controller = Controller(True)
    mocked_doc_controller = MagicMock()
    mocked_doc = MagicMock()
    mocked_doc.load_presentation.return_value = True
    mocked_doc_controller.add_document.return_value = mocked_doc

    # WHEN: Calling add_handler with hide_mode = HideMode.Blank
    with patch.object(controller, 'blank') as mocked_blank:
        controller.add_handler(mocked_doc_controller, MagicMock(), HideMode.Blank, 1, "uuid")

    # THEN: blank() should have been called with HideMode.Blank
    mocked_blank.assert_called_once_with(HideMode.Blank)


@patch('openlp.plugins.presentations.lib.messagelistener.PresentationList')
@patch('openlp.plugins.presentations.lib.messagelistener.Registry')
def test_add_handler_slidenumber_one(mocked_registry: MagicMock, mocked_presentation_list: MagicMock):
    """
    Test that add_handler calls slide(), start_presentation(), and Registry().execute() when slide_no = 1.
    """
    # GIVEN: A Controller, a mocked document controller, and dependencies
    controller = Controller(True)
    mocked_doc_controller = MagicMock()
    mocked_doc = MagicMock()
    mocked_doc.load_presentation.return_value = True
    mocked_doc.start_presentation = MagicMock()
    mocked_doc_controller.add_document.return_value = mocked_doc
    mocked_registry_instance = mocked_registry.return_value

    # WHEN: Calling add_handler with slide_no = 1
    with patch.object(controller, 'slide') as mocked_slide:
        controller.add_handler(mocked_doc_controller, MagicMock(), None, 1, "uuid")

    # THEN: slide(), start_presentation(), and Registry.execute() should have been called
    mocked_slide.assert_called_once_with(1)
    mocked_doc.start_presentation.assert_called_once()
    mocked_registry_instance.execute.assert_called_with('live_display_hide', HideMode.Screen)


@pytest.fixture()
def listener(registry):
    """The live handler with a running presentation"""
    listener = MessageListener(MagicMock(controllers={}))
    handler = listener.live_handler
    handler.doc = MagicMock(keeps_slide=True, ui_slidenumber=2)
    handler.doc.is_active.return_value = handler.doc.is_still_active.return_value = True
    handler.doc.get_slide_number.return_value = 2
    handler.doc.get_media_status.return_value = None
    handler.doc.get_slide_count.return_value = 3
    handler.is_running = True
    PresentationList().add(handler.doc, 'one_is_live_True')
    yield listener
    listener.timer.stop()
    PresentationList()._presentations.clear()


def test_other_presentation_is_followed(listener):
    """Test that closing the old presentation does not stop the watch of the new one"""
    # GIVEN: A new presentation, which has started before the old one is closed
    old, listener.live_handler.doc = listener.live_handler.doc, MagicMock()
    listener.live_handler.doc.get_media_status.return_value = None
    listener.timer.start()

    # WHEN: The old one is closed
    listener.shutdown([MagicMock(unique_identifier='one'), True])

    # THEN: The new one should still be watched
    old.close_presentation.assert_called_once()
    assert listener.timer.isActive() and listener.live_handler.doc


def test_last_presentation(listener):
    """Test that nothing is asked after the last presentation"""
    listener.timer.start()
    listener.shutdown([MagicMock(unique_identifier='one'), True])
    assert not listener.timer.isActive() and listener.live_handler.doc is None and not listener.is_shown()


def test_closed_by_somebody(listener):
    """Test that the audience sees black instead of the desktop, and that the next command starts it again"""
    # GIVEN: A show which was closed with Esc
    hide = MagicMock()
    Registry().register_function('live_display_hide', hide)
    doc = listener.live_handler.doc
    doc.is_active.return_value = doc.is_still_active.return_value = False

    # WHEN: The timer finds it, and the user goes on
    listener.timeout()
    listener.timeout()
    hide.assert_called_once_with(HideMode.Blank)
    doc.is_active.side_effect = [False, True, True]
    listener.live_handler.next()

    # THEN: It should be there again
    doc.start_presentation.assert_called_once()
    doc.goto_slide.assert_called_once_with(2)
    doc.next_step.assert_called_once()
    assert listener.live_handler.is_running and hide.call_args[0][0] == HideMode.Screen


def test_unblank_keeps_the_video(listener):
    """Test that the slide only starts again if another one was chosen in the meantime"""
    doc = listener.live_handler.doc
    listener.live_handler.unblank()
    doc.goto_slide.assert_not_called()
    doc.ui_slidenumber = 3
    listener.live_handler.unblank()
    doc.goto_slide.assert_called_once_with(3)


def test_media_status(listener):
    """Test that the panel is told about the video, but only when something changes"""
    tell = MagicMock()
    Registry().register_function('slidecontroller_live_media', tell)
    status = {'is_playing': True, 'is_sound': False, 'position': 1, 'length': 5}
    listener.live_handler.doc.get_media_status.return_value = status
    listener.timeout()
    listener.timeout()
    tell.assert_called_once_with(status)
    listener.control_media([None, True, 'pause'])
    listener.live_handler.doc.control_media.assert_called_once_with('pause')


def test_closed_with_one_screen(listener):
    """Test that the user can use the computer again after closing the show, until the show is wanted again"""
    # GIVEN: A computer without a projector, and a show which was closed with Esc
    hide, doc = MagicMock(), listener.live_handler.doc
    Registry().register_function('live_display_hide', hide)
    doc.is_active.return_value = doc.is_still_active.return_value = False
    with patch('openlp.plugins.presentations.lib.messagelistener.ScreenList') as mocked_screens:
        mocked_screens.return_value.__len__.return_value = 1

        # WHEN: The timer finds it, and the user chooses other slides
        listener.timeout()
        listener.live_handler.next()
        listener.live_handler.slide(1)

        # THEN: Nothing should cover the screen
        hide.assert_not_called()
        doc.start_presentation.assert_not_called()


def test_interrupt(listener):
    """Test that an interrupted show does not come back by itself"""
    # GIVEN: A show which was interrupted
    hide, doc = MagicMock(), listener.live_handler.doc
    Registry().register_function('live_display_hide', hide)
    listener.interrupt([MagicMock(), False])
    doc.stop_presentation.assert_not_called()
    listener.interrupt([MagicMock(), True])
    doc.stop_presentation.assert_called_once()
    doc.is_active.return_value = doc.is_still_active.return_value = False

    # WHEN: The timer runs, and the user hides the screen in another way
    listener.timeout()
    listener.live_handler.blank(HideMode.Blank)
    hide.assert_called_once_with(HideMode.Blank)
    doc.start_presentation.assert_not_called()

    # THEN: It should only start again when the user shows it
    doc.is_active.side_effect = [False, True, True]
    listener.live_handler.unblank()
    doc.start_presentation.assert_called_once()


def test_pause_and_resume(listener):
    """While it is paused nothing asks for its slide, and it goes on without being opened again"""
    # GIVEN: A presentation which is live
    doc = MagicMock()
    listener.live_handler = MagicMock(doc=doc)
    listener.timer = MagicMock()
    item = MagicMock(unique_identifier='a')

    # WHEN: Something else is shown
    listener.pause([item, True])

    # THEN: It is still open
    listener.timer.stop.assert_called_once_with()
    listener.live_handler.pause.assert_called_once_with()
    listener.live_handler.shutdown.assert_not_called()

    # WHEN: It goes on
    with patch('openlp.plugins.presentations.lib.messagelistener.PresentationList') as mocked_list:
        mocked_list.return_value.get_presentation_by_id.return_value = doc
        listener.resume([item, True, None, 3])

    # THEN: It is at the same slide
    listener.live_handler.resume.assert_called_once_with(None, 3)


def test_resume_when_closed(listener):
    """Somebody has closed it in the meantime, so it is opened again"""
    listener.live_handler = MagicMock()
    listener.startup = MagicMock()
    message = [MagicMock(), True, None, 3]
    with patch('openlp.plugins.presentations.lib.messagelistener.PresentationList') as mocked_list:
        mocked_list.return_value.get_presentation_by_id.return_value = None
        listener.resume(message)
    listener.startup.assert_called_once_with(message)
    listener.live_handler.resume.assert_not_called()


@pytest.mark.parametrize('slide, is_same', [(2, True), (3, False)])
def test_exact_place(listener, slide, is_same):
    """Test that the show goes on at the same animation, but not when another slide was chosen in the meantime"""
    # GIVEN: A presentation with two animations done on its second slide
    handler = listener.live_handler
    place = {'slide': 2, 'click': 2, 'media': []}
    handler.doc.get_place.return_value = place
    # WHEN: Something else is shown, and then the presentation again
    handler.pause()
    handler.doc.is_active.side_effect = [False, True, True, True]
    handler.doc.get_slide_number.return_value = slide
    handler.resume(None, slide - 1)
    # THEN: The place should only be used for its slide, and only once
    assert handler.doc.goto_place.call_args_list == ([call(place)] if is_same else [])
    assert handler.doc.place is None


def test_steps_are_told_once(registry):
    """Test that the web pages know how many animations have been seen, and that they are forgotten with the show"""
    # GIVEN: A show with two animations on the slide
    told = []
    registry.register_function('slidecontroller_live_steps', told.append)
    controller = Controller(True)
    controller.doc, controller.is_running = MagicMock(), True
    controller.doc.get_steps.return_value = {'done': 1, 'total': 2}
    controller.doc.get_media_status.return_value = None

    # WHEN: It is asked twice, and the show ends
    controller.poll()
    controller.poll()
    controller.is_running = False
    controller.update_media()

    # THEN: Only the changes are told
    assert told == [{'done': 1, 'total': 2}, None]
