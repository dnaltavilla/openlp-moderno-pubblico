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
Test the bar of the presentation which is live
"""
from unittest.mock import MagicMock

from PySide6 import QtWidgets

from openlp.core.common.settings import Settings
from openlp.core.widgets.showbar import ShowBar


def get_buttons(bar):
    """The buttons which can be seen"""
    return [button for button in (bar.stop_button, bar.resume_button, bar.restart_button) if not button.isHidden()]


def test_states(settings: Settings):
    """Test what is shown while it runs, when it is stopped, and without a presentation"""
    bar = ShowBar()
    assert bar.isHidden()
    bar.set_state(3, 10)
    assert not bar.isHidden() and bar.label.text() == 'Slide 3 of 10' and get_buttons(bar) == [bar.stop_button]
    bar.set_state(3, 10, {'done': 1, 'total': 4})
    assert bar.label.text() == 'Slide 3 of 10 \u2013 animation 1 of 4'
    bar.set_state(3, 10, {'done': 1, 'total': 4}, True)
    assert '3' in bar.label.text() and get_buttons(bar) == [bar.resume_button, bar.restart_button]
    bar.set_state(1, 0)
    assert bar.isHidden()


def test_buttons(settings: Settings):
    """Test that every button sends its own signal"""
    bar = ShowBar()
    signals = {'stop': MagicMock(), 'resume': MagicMock(), 'restart': MagicMock()}
    for name, slot in signals.items():
        getattr(bar, f'{name}_requested').connect(slot)
        getattr(bar, f'{name}_button').click()
        assert [slot.call_count for slot in signals.values()].count(1) == list(signals).index(name) + 1


def test_text_is_not_cut(settings: Settings):
    """Test that all the lines of the text can be seen in a narrow panel"""
    panel = QtWidgets.QWidget()
    layout = QtWidgets.QVBoxLayout(panel)
    bar = ShowBar(panel)
    layout.addWidget(bar)
    layout.addWidget(QtWidgets.QListWidget(panel), 1)
    bar.set_state(3, 10, {'done': 1, 'total': 11})
    panel.setFixedWidth(180)
    panel.resize(180, 600)
    panel.show()
    QtWidgets.QApplication.processEvents()
    assert bar.label.height() >= bar.label.heightForWidth(bar.label.width())
    panel.close()


def test_mute_and_close(settings: Settings):
    """Test the buttons for the sound and for closing, and that they are away while the file is being opened"""
    bar = ShowBar()
    muted, closed = MagicMock(), MagicMock()
    bar.mute_requested.connect(muted)
    bar.close_requested.connect(closed)
    bar.set_state(1, 3)
    assert bar.mute_button.isHidden() and not bar.close_button.isHidden()
    bar.set_state(1, 3, is_muted=False)
    assert not bar.mute_button.isHidden() and not bar.mute_button.isChecked()
    bar.mute_button.click()
    muted.assert_called_once_with(True)
    bar.close_button.click()
    closed.assert_called_once_with()
    bar.set_loading('Lezione')
    assert 'Lezione' in bar.label.text() and not bar.progress_bar.isHidden()
    assert all(button.isHidden() for button in bar.buttons)
    bar.set_state(1, 3, is_muted=True)
    assert bar.progress_bar.isHidden() and bar.mute_button.isChecked()
