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
Test the order of the verses of a service item
"""
from unittest.mock import MagicMock, PropertyMock, patch

import pytest

from openlp.core.common.enum import ServiceItemType
from openlp.core.common.registry import Registry
from openlp.core.common.settings import Settings
from openlp.core.lib.serviceitem import ServiceItem
from openlp.core.lib.verseorder import change_order, copy_with_order, get_first_row, get_part_at, get_parts, \
    get_replacement, has_verse_order, match_sources


@pytest.fixture()
def item(registry: Registry, settings: Settings):
    """A song with a title slide, and with a first verse which has two slides, the second one with two pages"""
    renderer = MagicMock()
    renderer.format_slide.side_effect = lambda text, _: text.split('|')
    with patch.object(ServiceItem, 'renderer', new_callable=PropertyMock, return_value=renderer):
        song = ServiceItem(None)
        song.name = 'songs'
        song.edit_id = 1
        song.service_item_type = ServiceItemType.Text
        song.add_from_text('Titolo', 'O1', metadata={'songs_first_slide_type': 1})
        for text, verse in (('Uno', 'V1'), ('due|tre', 'V1'), ('Coro', 'C1'), ('Coro', 'C1'), ('Quattro', 'V2')):
            song.add_from_text(text, verse)
        song.available_verses = {'B1': [song.create_slide_from_text('Ponte', 'B1')]}
        song.test_renderer = renderer
        yield song


def get_texts(item):
    return [slide['text'] for slide in item.display_slides]


def test_parts(item: ServiceItem):
    """The slides are split into verses, also when one is sung twice in a row. The title is not a verse."""
    assert [(part.verse, part.count) for part in get_parts(item.slides)] == \
        [('V1', 2), ('C1', 1), ('C1', 1), ('V2', 1)]
    assert has_verse_order(item) is True
    assert [get_part_at(item, row) for row in range(7)] == \
        [(None, 0), (0, 0), (0, 1), (0, 2), (1, 0), (2, 0), (3, 0)]
    assert [get_first_row(item, index) for index in range(4)] == [1, 4, 5, 6]


@pytest.mark.parametrize('part, offset, remaining, expected', [
    (1, 0, [0, 2, 3], (2, 0)), (2, 0, [0, 1, 3], (1, 0)), (0, 2, [1, 2, 3], (1, 0)), (3, 0, [0, 1, 2], (2, 0)),
    (0, 0, [None, 3], (3, 0)), (0, 0, [None], (None, 0))])
def test_replacement(part: int, offset: int, remaining: list, expected: tuple, item: ServiceItem):
    """When the verse which is shown is removed, the same one stays if it is sung twice, else the next one comes"""
    assert get_replacement(item, part, offset, remaining) == expected


@pytest.mark.parametrize('change', [{'edit_id': None}, {'slides': []}])
def test_no_verse_order(change: dict, item: ServiceItem):
    """Other items have no order"""
    with patch.multiple(item, **change):
        assert has_verse_order(item) is False
    assert has_verse_order(None) is False


def test_copy_with_order(item: ServiceItem):
    """The verses are moved in a copy, without rendering anything again"""
    before = get_texts(item)
    calls = item.test_renderer.format_slide.call_count
    new_item = copy_with_order(item, [('V2', 3), ('C1', 1), ('V1', 0), ('C1', None)])
    assert get_texts(new_item) == ['Titolo', 'Quattro', 'Coro', 'Uno', 'due', 'tre', 'Coro']
    assert [slide['verse'] for slide in new_item.rendered_slides] == list(range(7))
    assert item.test_renderer.format_slide.call_count == calls
    assert new_item == item
    assert new_item.verse_order == ['V2', 'C1', 'V1', 'C1']
    assert get_texts(item) == before
    assert item.verse_order is None


def test_add_unused_verse(item: ServiceItem):
    """A verse which the song does not use can be added, and one which was removed can be added again"""
    new_item = copy_with_order(item, [('B1', None), ('V2', 3)])
    assert get_texts(new_item) == ['Titolo', 'Ponte', 'Quattro']
    assert change_order(new_item, [('V1', None), ('V9', None)]) is True
    assert get_texts(new_item) == ['Titolo', 'Uno', 'due', 'tre']


def test_unknown_verses(item: ServiceItem):
    """Nothing changes when there would be nothing left"""
    assert copy_with_order(item, [('V9', None)]) is None
    assert copy_with_order(item, []) is None


def test_merge(item: ServiceItem):
    """The order stays when the song is edited, and it is saved in the service"""
    old_item = copy_with_order(item, [('C1', 1), ('V2', 3), ('C1', 2)])
    new_item = ServiceItem(None)
    new_item.service_item_type = ServiceItemType.Text
    for text, verse in (('Coro nuovo', 'C1'), ('Quattro', 'V2')):
        new_item.add_from_text(text, verse)
    new_item.merge(old_item)
    assert [slide['text'] for slide in new_item.slides] == ['Coro nuovo', 'Quattro', 'Coro nuovo']
    assert old_item.get_service_repr(False)['header']['verse_order'] == ['C1', 'V2', 'C1']


def test_preview_line(item: ServiceItem):
    """The first line of the next verse is the one of the new order"""
    item.slides = [item.create_slide_from_text(text, verse) for text, verse in (
        ('{uc}Uno\n{preview}Coro{/preview}{/uc}', 'V1'), ('{uc}Coro\nfine\n{preview}Due{/preview}{/uc}', 'C1'),
        ('{uc}Due{/uc}', 'V2'))]
    change_order(item, [('C1', 1), ('V1', 0), ('C1', None)])
    assert [slide['text'] for slide in item.slides] == [
        '{uc}Coro\nfine\n{preview}Uno{/preview}{/uc}', '{uc}Uno\n{preview}Coro{/preview}{/uc}', '{uc}Coro\nfine{/uc}']


def test_match_sources():
    """The parts which stay are recognised, first of all the one which is shown"""
    assert match_sources(['V1', 'C1', 'V2'], ['V1', 'V2', 'C1']) == [('V1', 0), ('V2', 2), ('C1', None)] or \
        match_sources(['V1', 'C1', 'V2'], ['V1', 'V2', 'C1']) == [('V1', 0), ('V2', None), ('C1', 1)]
    assert ('C1', 1) in match_sources(['V1', 'C1', 'V2'], ['V1', 'V2', 'C1'], 1)
    assert ('V2', 2) in match_sources(['V1', 'C1', 'V2'], ['V1', 'V2', 'C1'], 2)
