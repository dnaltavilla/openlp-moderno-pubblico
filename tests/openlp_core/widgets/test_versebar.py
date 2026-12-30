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
Test the bar with the order of the verses
"""
from unittest.mock import MagicMock

import pytest

from openlp.core.widgets.versebar import VerseOrderBar


@pytest.fixture()
def bar(settings, qapp):
    widget = VerseOrderBar()
    widget.changed = MagicMock()
    widget.order_changed.connect(widget.changed)
    widget.set_order(['V1', 'C1', 'V2'], ['B1', 'C1', 'V1', 'V2'], False)
    return widget


def test_show(bar: VerseOrderBar):
    """The order is shown without telling that it changed"""
    assert bar.get_order() == [('V1', 0), ('C1', 1), ('V2', 2)]
    assert [action.text() for action in bar.add_button.menu().actions()] == ['B1', 'C1', 'V1', 'V2']
    assert bar.menu_button.isHidden()
    bar.changed.assert_not_called()


def test_add(bar: VerseOrderBar):
    """A verse is added after the current one, or at the end"""
    bar.set_current(0)
    bar.add_button.menu().actions()[0].trigger()
    bar.changed.assert_called_once_with([('V1', 0), ('B1', None), ('C1', 1), ('V2', 2)])
    bar.set_current(None)
    bar.add_verse('C1')
    assert bar.get_order()[-1] == ('C1', None)


def test_context_menu(bar: VerseOrderBar):
    """A verse can be repeated and removed, but one has to stay"""
    actions = bar.create_context_menu(1).actions()
    actions[0].trigger()
    assert bar.get_order() == [('V1', 0), ('C1', 1), ('C1', None), ('V2', 2)]
    bar.create_context_menu(0).actions()[-1].trigger()
    assert bar.get_order() == [('C1', 1), ('C1', None), ('V2', 2)]
    bar.set_order(['V1'], [], True)
    assert bar.create_context_menu(0).actions()[-1].isEnabled() is False
    assert not bar.menu_button.isHidden()


def test_click(bar: VerseOrderBar):
    """A click goes to the verse"""
    clicked = MagicMock()
    bar.verse_clicked.connect(clicked)
    bar.verse_list.itemClicked.emit(bar.verse_list.item(2))
    clicked.assert_called_once_with(2)
