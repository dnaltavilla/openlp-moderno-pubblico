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
Test the tour of the new functions
"""
from unittest.mock import MagicMock, patch

import pytest
from PySide6 import QtGui, QtWidgets

from openlp.core.common.registry import Registry
from openlp.core.common.settings import Settings
from openlp.core.ui import tourform
from openlp.core.ui.tourform import TOUR_VERSION, Step, TourForm, show_tour_when_ready
from openlp.core.widgets.tourscene import SCENES, TourScene


@pytest.fixture()
def window(settings: Settings):
    """A main window with a button and a menu"""
    window = QtWidgets.QMainWindow()
    window.resize(600, 400)
    window.button = QtWidgets.QPushButton('Button', window)
    window.button.setGeometry(100, 100, 80, 30)
    window.menu = window.menuBar().addMenu('Menu')
    Registry().register('main_window', window)
    window.show()
    yield window
    window.close()


@pytest.fixture()
def form(window: QtWidgets.QMainWindow):
    """The tour with three pages"""
    calls = []
    steps = [Step(QtGui.QIcon(), 'One', 'Text'),
             Step(QtGui.QIcon(), 'Two', 'Text', (QtWidgets.QPushButton(), None, window.button), 'Do it',
                  lambda: calls.append(1)),
             Step(QtGui.QIcon(), 'Three', 'Text', (window.menu,))]
    # PySide looks at the methods of the class, and crashes when one of them is a MagicMock
    with patch.object(TourForm, 'get_steps', lambda self: steps):
        form = TourForm(window)
    form.calls = calls
    form.show()
    yield form
    form.close()


def test_steps(form: TourForm, window: QtWidgets.QMainWindow):
    """Test going through the tour, and what is pointed out"""
    # GIVEN: The first page
    assert form.title_label.text() == 'One' and not form.back_button.isEnabled()
    assert form.highlight.isHidden() and form.action_button.isHidden()

    # WHEN: Going on
    form.next_button.click()

    # THEN: The first widget which is there should be pointed out, and the function can be opened
    assert form.highlight.geometry().contains(window.button.geometry())
    form.action_button.click()
    assert form.calls == [1]
    form.next_button.click()
    assert form.highlight.geometry().top() < 30
    assert form.place_label.text() == '3 of 3'

    # WHEN: It ends
    form.next_button.click()

    # THEN: Nothing should remain
    assert form.isHidden() and form.highlight.isHidden()


@pytest.mark.parametrize('is_wanted, version', [(False, TOUR_VERSION), (True, 0)])
def test_remembered(form: TourForm, settings: Settings, is_wanted: bool, version: int):
    """Test that it only comes back when the user wants it"""
    assert settings.value('core/tour version') == TOUR_VERSION
    form.again_check_box.setChecked(is_wanted)
    form.close()
    assert settings.value('core/tour version') == version


def test_only_new(settings: Settings):
    """Test that it opens by itself only when there is something new, and not over a question"""
    with patch.object(tourform, 'show_tour') as mocked_show, \
            patch.object(tourform.QtWidgets.QApplication, 'activeModalWidget') as mocked_modal, \
            patch.object(tourform.QtCore.QTimer, 'singleShot') as mocked_timer:
        settings.setValue('core/tour version', TOUR_VERSION)
        show_tour_when_ready()
        settings.setValue('core/tour version', TOUR_VERSION - 1)
        show_tour_when_ready()
        mocked_show.assert_not_called()
        mocked_timer.assert_called_once()
        mocked_modal.return_value = None
        show_tour_when_ready()
        mocked_show.assert_called_once_with()


def test_task(form: TourForm, settings: Settings):
    """Test that the tour notices what the user does, and gives the setting its old value again"""
    # GIVEN: A page where the user can try a setting
    form.steps[1].task, form.steps[1].scene = 'Change it', 'lines'
    form.steps[1].setting = 'core/tour version'
    form.steps[1].watch = lambda: settings.value('core/tour version')
    Registry().register('live_controller', MagicMock(set_text_parts=settings.setValue))
    form.next_button.click()
    form.check_task()
    assert not form.done_steps and not form.task_frame.isHidden() and form.scene.timer.isActive()

    # WHEN: The user changes it
    settings.setValue('core/tour version', 3)
    form.check_task()

    # THEN: It is done, and the change does not remain
    assert form.done_steps == {1}
    form.next_button.click()
    assert settings.value('core/tour version') == TOUR_VERSION
    assert form.task_frame.isHidden() and form.scene.isHidden() and not form.scene.timer.isActive()


@pytest.mark.parametrize('old, new, is_done', [(None, 'a', True), ('a', 'a', False), ('a', None, False),
                                               ([None], [(1, 'x')], False), ([(1, 'x')], [(1, 'y')], True),
                                               ([(1, 'x')], [(2, 'y')], False)])
def test_is_task_done(form: TourForm, old, new, is_done):
    """Another song is not a change of the song"""
    assert form.is_task_done(old, new) is is_done


@pytest.mark.parametrize('name', SCENES)
def test_scenes(settings: Settings, name: str):
    """Test that every animation can be drawn from the start to the end"""
    scene = TourScene()
    scene.play(name)
    pictures = set()
    for _ in range(int(SCENES[name][1] / 0.2)):
        image = scene.grab().toImage()
        pictures.add(hash(bytes(image.constBits())))
        scene.time += 0.2
    assert len(pictures) > 5
