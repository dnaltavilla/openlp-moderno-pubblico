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
Test the outputs for the livestream which only have the text
"""
import json
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest
from PySide6 import QtCore, QtGui, QtWidgets

from openlp.core.common.enum import ServiceItemType
from openlp.core.common.registry import Registry
from openlp.core.common.settings import Settings
from openlp.core.lib.textblocks import share_parts
from openlp.core.lib.textoutput import OPTIONS, blend, break_lines, draw, get_size, get_step_rows, get_style, \
    is_placed, load_styles, split_lines
from openlp.core.ui import HideMode
from openlp.core.ui.streammanager import StreamManager, TextOutput, get_outputs, save_outputs
from openlp.core.ui.streamtab import MOVEMENT_PAUSE, BIBLE_VERSES, StreamTab, get_presets, get_sample

FOUR = ['uno', 'due', 'tre', 'quattro']
SIZE = QtCore.QSize(640, 360)


def test_style_is_always_valid():
    """Wrong values are replaced, and the missing ones are added"""
    style = get_style({'size': 9999, 'align': 'x', 'color': 'nothing', 'bold': 1, 'band': 'wide', 'other': 1})
    assert style['size'] == 400
    assert (style['align'], style['color'], style['bold'], style['band']) == ('center', '#ffffff', True, 'wide')
    assert set(style) == set(OPTIONS)
    assert get_style(None) == get_style([]) == get_style()
    assert load_styles({'A': {'size': 20}})['A']['size'] == 20
    assert load_styles('') == load_styles([1]) == load_styles(None) == {}


@pytest.mark.parametrize('count, options, expected', [
    (2, {}, [[[0], [1]]]),
    (5, {}, [[[0], [1]], [[2], [3]], [[4]]]),
    (5, {'overflow': 'join'}, [[[0, 1, 2], [3, 4]]]),
    (5, {'max_lines': 0}, [[[0], [1], [2], [3], [4]]]),
    (0, {}, [[]])])
def test_split_lines(count: int, options: dict, expected: list):
    """Every line is shown exactly once"""
    assert split_lines(['x'] * count, get_style(options)) == expected


@pytest.mark.parametrize('value, expected', [
    ('1920x1080', '1920x1080'), ('1366x768', '1366x768'), ('64x4096', '64x4096'), ('1365x768', '1920x1080'),
    ('9000x100', '1920x1080'), ('10x10', '1920x1080'), ('1920x1080\n', '1920x1080'), ('axb', '1920x1080'),
    (5, '1920x1080')])
def test_any_size(value, expected: str, qapp):
    """An output can have any size which NDI can send, and what is drawn has it"""
    style = get_style({'resolution': value})
    assert style['resolution'] == expected
    image = draw(get_step_rows(['uno'], [], style), [], style, get_size(style))
    assert f'{image.width()}x{image.height()}' == expected


@pytest.mark.parametrize('options, step, expected', [
    ({}, 1, ['tre', 'quattro']), ({}, 9, ['tre', 'quattro']),
    ({'content': 'translation'}, 0, ['1', '2']),
    ({'content': 'both'}, 1, ['tre', 'quattro', '3', '4']),
    ({'content': 'both', 'translation_position': 'line'}, 0, ['uno', '1', 'due', '2']),
    ({'overflow': 'join', 'uppercase': True}, 0, ['UNO DUE', 'TRE QUATTRO'])])
def test_step_rows(options: dict, step: int, expected: list):
    """The translation stays with its lines"""
    assert [text for _, text in get_step_rows(FOUR, ['1', '2', '3', '4'], get_style(options), step)] == expected


def test_step_rows_without_translation():
    """The original is shown as long as there is no translation"""
    assert get_step_rows(['uno'], [], get_style({'content': 'translation'})) == [(False, 'uno')]
    assert get_step_rows([], [], get_style()) == []


def _get_box(image):
    """The part of the picture which is not empty: left, top, right, bottom"""
    points = [(x, y) for y in range(0, image.height(), 2) for x in range(0, image.width(), 2)
              if image.pixelColor(x, y).alpha() > 0]
    return (min(x for x, _ in points), min(y for _, y in points), max(x for x, _ in points),
            max(y for _, y in points)) if points else None


@pytest.mark.parametrize('align, valign, is_left, is_top', [
    ('left', 'top', True, True), ('right', 'bottom', False, False)])
def test_draw_position(align: str, valign: str, is_left: bool, is_top: bool, qapp):
    """The text is where the user wants it, inside of the margins, and the rest is transparent"""
    style = get_style({'align': align, 'valign': valign, 'margin_left': 10, 'margin_top': 10, 'outline': 0,
                       'shadow': 0})
    left, top, right, bottom = _get_box(draw([(False, 'Hi')], [], style, SIZE))
    assert (right < 320) is is_left and (left > 320) is not is_left
    assert (bottom < 180) is is_top and (top > 180) is not is_top
    assert left >= 60 and top >= 34 and right <= 610 and bottom <= 340


def test_draw_long_line(qapp):
    """A long line gets smaller, or goes on in the next one"""
    text = 'una riga molto lunga ' * 4
    style = {'outline': 0, 'shadow': 0, 'size': 100}
    small = _get_box(draw([(False, text)], [], get_style(style), SIZE))
    wrapped = _get_box(draw([(False, text)], [], get_style({**style, 'long_lines': 'wrap'}), SIZE))
    assert small[0] >= 30 and small[2] <= 610
    assert wrapped[3] - wrapped[1] > 2 * (small[3] - small[1])


def test_draw_effects(qapp):
    """The band, the outline and the background have their colors"""
    band = draw([(False, 'Hi')], [], get_style({'band': 'wide', 'band_color': '#ff0000', 'band_opacity': 50}), SIZE)
    color = band.pixelColor(2, 330)
    assert (color.red(), color.green()) == (255, 0) and 120 <= color.alpha() <= 135
    assert band.pixelColor(2, 10).alpha() == 0
    green = draw([], [], get_style({'background': 'color', 'background_color': '#00ff00'}), SIZE)
    assert green.pixelColor(5, 5).name() == '#00ff00'
    plain, outlined = (draw([(False, 'Hi')], [], get_style({'shadow': 0, 'outline': width}), SIZE) for width in (0, 10))
    assert _get_box(outlined)[0] < _get_box(plain)[0]


def test_footer(qapp):
    """Authors and copyright are only there if the user wants them"""
    boxes = [_get_box(draw([(False, 'Hi')], ['', 'Autore'], get_style({'footer': has_footer}), SIZE))
             for has_footer in (False, True)]
    assert boxes[1][1] < boxes[0][1]


def test_blend(qapp):
    """What does not change stays the same while the text changes"""
    old, new = (QtGui.QImage(4, 1, QtGui.QImage.Format.Format_ARGB32_Premultiplied) for _ in range(2))
    old.fill(QtGui.QColor(200, 0, 0, 255))
    new.fill(QtGui.QColor(200, 0, 0, 255))
    new.setPixelColor(1, 0, QtGui.QColor(0, 0, 0, 0))
    half = blend(old, new, 0.5)
    assert half.pixelColor(0, 0).alpha() >= 253
    assert 120 <= half.pixelColor(1, 0).alpha() <= 135
    assert blend(old, new, 1) is new
    assert blend(None, new, 0) is new


# The settings

def test_get_outputs(settings: Settings):
    """The only output of the last version stays as it was, and two sources never have the same name"""
    outputs = get_outputs(settings)
    assert [output['enabled'] for output in outputs] == [False, False]
    assert [output['kind'] for output in outputs] == ['text', 'text']
    settings.setValue('core/ndi enabled', True)
    settings.setValue('core/ndi name', 'Regia')
    outputs = get_outputs(settings)
    assert (outputs[0]['enabled'], outputs[0]['name'], outputs[0]['kind']) == (True, 'Regia', 'lower third')
    outputs[1]['name'] = 'Regia'
    save_outputs(settings, outputs)
    assert [output['name'] for output in get_outputs(settings)] == ['Regia', 'Regia 2']
    settings.setValue('core/ndi outputs', '[{"kind": "x", "style": 3}, 5, 6]')
    assert [output['name'] for output in get_outputs(settings)] == ['OpenLP', 'OpenLP 2', 'OpenLP 3']
    # As many as the user wants, within a limit
    settings.setValue('core/ndi outputs', json.dumps([{'name': 'A', 'size': '1000x700'}]))
    assert [(output['name'], output['size']) for output in get_outputs(settings)] == [('A', '1000x700')]
    settings.setValue('core/ndi outputs', json.dumps([{'size': '1001x700'}] * 30))
    outputs = get_outputs(settings)
    assert len(outputs) == 8 and outputs[0]['size'] == ''
    for output in outputs:
        output['name'] = 'A'
    save_outputs(settings, outputs)
    assert len({output['name'] for output in get_outputs(settings)}) == 8


# The outputs

@pytest.fixture()
def sender():
    with patch('openlp.core.ui.streammanager.ndi') as mocked_ndi:
        yield mocked_ndi.NdiSender.return_value


@pytest.fixture()
def manager(registry: Registry, settings: Settings, sender: MagicMock):
    item = MagicMock(service_item_type=ServiceItemType.Text, unique_identifier='a', raw_footer=['Autore'],
                     slides=[{'text': '\n'.join(FOUR)}, {'text': 'Fine'}], page_counts=[1, 1],
                     display_slides=[{'text': '\n'.join(FOUR), 'translation': '1\n2\n3\n4'},
                                     {'text': 'Fine', 'translation': ''}])
    live = MagicMock(service_item=item, selected_row=0, ndi_displays=[])
    live.get_hide_mode.return_value = None
    registry.register('live_controller', live)
    registry.register('service_manager', MagicMock(service_items=[{'service_item': item}]))
    registry.register('translation_manager', MagicMock())
    settings.setValue('core/ndi outputs', json.dumps([
        {'enabled': True, 'name': 'A', 'style': {'resolution': '1280x720', 'fade': 0}},
        {'enabled': True, 'name': 'B', 'style': {'resolution': '1280x720', 'content': 'both', 'max_lines': 0}}]))
    stream_manager = StreamManager()
    stream_manager.start()
    yield stream_manager
    stream_manager.prepare_timer.stop()
    stream_manager.stop()


def _get_texts(manager: StreamManager):
    return [[text for _, text in output.content[0]] for output in manager.outputs]


def test_steps(manager: StreamManager):
    """An output goes through the slide while the other one shows all of it"""
    whole = [*FOUR, '1', '2', '3', '4']
    assert _get_texts(manager) == [['uno', 'due'], whole]
    assert manager.next_step() is True
    assert _get_texts(manager) == [['tre', 'quattro'], whole]
    assert manager.next_step() is False
    manager.live_controller.selected_row = 1
    manager.update_text()
    assert _get_texts(manager) == [['Fine'], ['Fine']]
    assert manager.next_step() is False
    assert manager.previous_step() is False
    manager.live_controller.selected_row = 0
    manager.update_text()
    assert _get_texts(manager)[0] == ['tre', 'quattro']
    assert manager.previous_step() is True
    assert _get_texts(manager)[0] == ['uno', 'due']


def test_shown_lines(manager: StreamManager):
    """The remotes hear which lines of the slide are in the livestream, when it shows them one after the other"""
    changes = MagicMock()
    manager.step_changed.connect(changes)
    assert manager.shown == {'slide': 0, 'step': 1, 'steps': 2, 'lines': [0, 1], 'text': ['uno', 'due']}
    manager.next_step()
    assert manager.shown == {'slide': 0, 'step': 2, 'steps': 2, 'lines': [2, 3], 'text': ['tre', 'quattro']}
    changes.assert_called_once_with()
    manager.live_controller.get_hide_mode.return_value = HideMode.Blank
    manager.update_text()
    assert manager.shown is None
    manager.live_controller.get_hide_mode.return_value = None
    manager.live_controller.selected_row = 1
    manager.update_text()
    assert manager.shown is None


VERSE = ' '.join(f'parola{index}' for index in range(60))


@pytest.mark.parametrize('options', [
    {'parts_layout': 'free'}, {'parts_layout': 'edges'}, {'parts_layout': 'stack'}, {'parts_layout': 'columns'},
    {'parts_layout': 'free', 'content': 'both', 'footer': True}, {'content': 'translation', 'uppercase': True}])
def test_break_lines(options: dict, qapp):
    """A verse of the Bible is one line. It is divided between all the parts, and no word is lost or shown twice."""
    style = get_style({'parts': 4, 'max_lines': 0, 'long_lines': 'wrap', **options})
    translation = [' '.join(f'word{index}' for index in range(45))]
    lines, translated = break_lines([VERSE], translation, style, get_size(style))
    # There can be more lines than words in the translation
    assert ' '.join(lines) == VERSE and ' '.join(translated).split() == translation[0].split()
    assert len(lines) == len(translated) >= 4
    rows = get_step_rows(lines, translated, style)
    assert rows.count(None) == 3
    parts = ' '.join('|' if row is None else row[1] for row in rows).split('|')
    assert all(part.strip() for part in parts) and len(set(parts)) == 4


def test_break_lines_only_when_needed(qapp):
    """Without parts, or when it is short, a verse stays as it is"""
    for text, options in ((VERSE, {}), ('Gesù pianse.', {'parts': 4}), (VERSE, {'parts': 2, 'parts_from': 40})):
        style = get_style(options)
        assert break_lines([text], [], style, get_size(style)) == ([text], [])
    assert break_lines([], [], get_style({'parts': 4}), SIZE) == ([], [])


@pytest.mark.parametrize('is_bible', [True, False])
@pytest.mark.parametrize('layout', ['free', 'columns'])
@pytest.mark.parametrize('parts, parts_from', [(1, 4), (2, 2), (4, 4), (8, 12)])
def test_sample_is_divided(parts: int, parts_from: int, layout: str, is_bible: bool, qapp):
    """The example is divided as the real text, and no part repeats another one"""
    style = get_style({'parts': parts, 'parts_from': parts_from, 'parts_layout': layout, 'max_lines': 0,
                       'long_lines': 'wrap'})
    lines, translated, _ = get_sample(style, is_bible)
    rows = get_step_rows(lines, translated, style)
    assert rows.count(None) == parts - 1
    if is_bible:
        assert ' '.join(text for _, text in filter(None, rows)) == ' '.join(lines)
        assert len(set(BIBLE_VERSES)) == len(BIBLE_VERSES)


def test_bible_is_divided_live(manager: StreamManager):
    """A verse of the Bible gets to every part of the output, a song is left as it is"""
    # GIVEN: An output with four parts, and a song
    output = manager.outputs[0]
    output.config['style'] = output.style = get_style({'parts': 4, 'max_lines': 0, 'long_lines': 'wrap'})
    item = manager.live_controller.service_item
    item.slides = [{'text': VERSE}, {'text': 'Fine'}]
    item.display_slides[0] = {'text': VERSE, 'translation': ''}
    item.name = 'songs'
    manager.update_text()
    assert _get_texts(manager)[0] == [VERSE]

    # WHEN: It is a verse of the Bible
    item.name = 'bibles'
    manager.update_text()

    # THEN: Every part has its words
    rows = output.content[0]
    assert rows.count(None) == 3
    assert ' '.join(row[1] for row in rows if row) == VERSE


def test_step_when_switched_off(manager: StreamManager, settings: Settings):
    """The slide does not tell the lines of an output which is no longer there"""
    set_step = manager.live_controller.preview_widget.set_step
    set_step.assert_called_with(0, 'NDI 1/2')
    settings.setValue('core/ndi outputs', json.dumps([{'enabled': False, 'name': 'A'}]))
    manager.on_config_changed()
    assert manager.outputs == [] and manager.shown is None
    set_step.assert_called_with(0, '')


def test_step_at_the_beginning(manager: StreamManager):
    """Going back at the first slide does not jump to its end"""
    assert manager.previous_step() is False
    manager.update_text()
    assert _get_texts(manager)[0] == ['uno', 'due']


@pytest.mark.parametrize('count, parts, first, expected', [
    (8, 2, 0, [(0, 4), (4, 8)]), (7, 2, 0, [(0, 4), (4, 7)]), (8, 3, 0, [(0, 3), (3, 6), (6, 8)]),
    (8, 2, 2, [(0, 2), (2, 8)]), (8, 3, 2, [(0, 2), (2, 5), (5, 8)]), (3, 2, 9, [(0, 2), (2, 3)]),
    (2, 4, 0, [(0, 1), (1, 2)]), (0, 2, 0, [])])
def test_share_parts(count: int, parts: int, first: int, expected: list):
    """No line is lost, and no part is empty"""
    assert share_parts(count, parts, first) == expected


def test_parts():
    """A long slide is divided, and every part has its own translation"""
    style = {'max_lines': 0, 'parts': 2, 'parts_from': 4, 'content': 'both'}
    translation = ['1', '2', '3', '4']
    texts = [row and row[1] for row in get_step_rows(FOUR, translation, get_style(style))]
    assert texts == [*FOUR[:2], '1', '2', None, *FOUR[2:], '3', '4']
    assert None not in get_step_rows(FOUR[:3], translation[:3], get_style(style))
    # Every part has as many lines as the user wants at once
    style = get_style({'max_lines': 1, 'parts': 2, 'parts_from': 3})
    assert split_lines(FOUR, style) == [[[0], [1]], [[2], [3]]]
    assert [row and row[1] for row in get_step_rows(FOUR, [], style, 1)] == [FOUR[2], None, FOUR[3]]


@pytest.mark.parametrize('layout, areas', [
    ('edges', [(0, 0, 1, .3), (0, .7, 1, 1)]), ('columns', [(0, .3, .5, .7), (.5, .3, 1, .7)]),
    ('close', [(0, .2, 1, .49), (0, .51, 1, .8)])])
@pytest.mark.parametrize('band', ['none', 'text'])
def test_draw_parts(layout: str, areas: list, band: str):
    """The parts are where the user wants them, and there is nothing between them"""
    style = get_style({'parts': 2, 'parts_layout': layout, 'valign': 'middle', 'size': 40, 'band': band})
    picture = draw([(False, 'Hi'), None, (False, 'Hi')], [], style, SIZE)
    width, height = SIZE.width(), SIZE.height()
    boxes = [_get_box(picture.copy(round(x * width), round(y * height), round((right - x) * width),
                                   round((bottom - y) * height))) for x, y, right, bottom in areas]
    assert all(boxes)
    alone = [_get_box(draw([(False, 'Hi')], [], get_style({'size': 40, 'band': band}), SIZE))]
    for left, top, right, bottom in boxes:
        assert abs((right - left) - (alone[0][2] - alone[0][0])) <= 2
        assert abs((bottom - top) - (alone[0][3] - alone[0][1])) <= 2


@pytest.mark.parametrize('per_slide, max_lines, wanted', [
    (2, 4, [(0, 'abcd'), (1, 'abcd'), (2, 'efgh'), (3, 'efgh')]),
    (3, 4, [(0, 'abcd'), (1, 'abcd'), (1, 'efgh'), (2, 'efgh')]),
    (4, 2, [(0, 'ab'), (0, 'cd'), (1, 'ef'), (1, 'gh')]),
    (3, 2, [(0, 'ab'), (0, 'c'), (1, 'de'), (1, 'f'), (2, 'gh')]),
    (2, 0, [(0, 'ab'), (1, 'cd'), (2, 'ef'), (3, 'gh')]),
    (2, 2, [(0, 'ab'), (1, 'cd'), (2, 'ef'), (3, 'gh')])])
def test_other_number_of_lines(manager: StreamManager, per_slide: int, max_lines: int, wanted: list):
    """When the output has more or less lines than the slides, nothing is left out, forwards and backwards"""
    # GIVEN: A verse with eight lines on more than one slide
    live, item, lines = manager.live_controller, manager.live_controller.service_item, 'abcdefgh'
    pages = [lines[start:start + per_slide] for start in range(0, 8, per_slide)]
    item.slides, item.page_counts = [{'text': '\n'.join(lines)}], [len(pages)]
    item.display_slides = [{'text': '\n'.join(page), 'translation': '\n'.join(page.upper())} for page in pages]
    manager.outputs = manager.outputs[:1]
    manager.outputs[0].config['style'].update(max_lines=max_lines, content='both', translation_position='below')
    live.selected_row = 0
    manager.slide_key = None
    manager.update_text()

    def look():
        texts = _get_texts(manager)[0]
        assert texts[len(texts) // 2:] == [text.upper() for text in texts[:len(texts) // 2]]
        return live.selected_row, ''.join(texts[:len(texts) // 2])

    # WHEN: The user goes to the end and back
    seen = [look()]
    while manager.next_step() or live.selected_row + 1 < len(pages):
        if manager.step == 0 or seen[-1] == look():
            live.selected_row += 1
            manager.update_text()
        seen.append(look())
    back = [look()]
    while len(back) < len(seen):
        if not manager.previous_step():
            live.selected_row -= 1
            manager.update_text()
        back.append(look())

    # THEN: Everything was there in its order
    assert seen == wanted
    assert back == wanted[::-1]


def test_hidden(manager: StreamManager):
    """The text goes away with the screen, unless this output should stay"""
    manager.outputs[1].config['hide'] = False
    manager.live_controller.get_hide_mode.return_value = HideMode.Blank
    manager.update_text()
    assert _get_texts(manager)[0] == [] and _get_texts(manager)[1]
    assert manager.next_step() is False


def test_translation(manager: StreamManager):
    """The translation follows the button, or has its own language"""
    # An item without a visible translation has none in its slides
    manager.live_controller.service_item.display_slides[0]['translation'] = ''
    manager.update_text()
    assert _get_texts(manager)[1] == FOUR
    manager.outputs[1].style['language'] = 'en'
    with patch('openlp.core.ui.streammanager.translation.get_key', return_value='k'):
        Registry().get('translation_manager').get_translations.return_value = {'k': ['a', 'b', 'c', 'd']}
        manager.update_text()
    assert _get_texts(manager)[1] == [*FOUR, 'a', 'b', 'c', 'd']
    manager.prepare()
    Registry().get('translation_manager').prepare.assert_called_with(manager.live_controller.service_item, {'en'})


def test_no_outputs(manager: StreamManager, settings: Settings):
    """Without outputs the slides go on as always"""
    settings.setValue('core/ndi outputs', '')
    manager.on_config_changed()
    manager.live_controller.setup_ndi_displays.assert_called_once()
    assert manager.outputs == []
    manager.update_text()
    assert manager.next_step() is False and manager.previous_step() is False


def test_output_is_quiet(sender: MagicMock, qapp, settings: Settings):
    """The same text is not drawn again, and when nothing moves there are only a few pictures"""
    output = TextOutput({'name': 'X', 'style': get_style({'fade': 0, 'resolution': '1280x720'})})
    with patch('openlp.core.ui.streammanager.draw', side_effect=draw) as mocked_draw:
        output.set_content([(False, 'uno')], ['Autore'])
        output.set_content([(False, 'uno')], ['Altro'])
        mocked_draw.assert_called_once()
    assert output.timer.interval() == 500
    assert sender.send.call_args.args[0].width() == 1280
    sender.send.side_effect = RuntimeError('broken')
    output.send_picture()
    assert output.error == 'broken'
    output.close()
    sender.close.assert_called_once()


def test_output_fades(sender: MagicMock, qapp, settings: Settings):
    """The first text is there at once, the next one comes slowly"""
    output = TextOutput({'name': 'X', 'style': get_style({'fade': 3000, 'resolution': '1280x720', 'rate': 25})})
    output.set_content([(False, 'uno')])
    assert output.timer.interval() == 500
    output.set_content([(False, 'due')])
    assert output.timer.interval() == 40
    assert output.new_image is not None
    output.close()


# The settings tab

@pytest.fixture()
def tab(registry: Registry, settings: Settings):
    registry.register('settings_form', MagicMock())
    registry.register('main_window', MagicMock())
    parent = QtWidgets.QWidget()
    stream_tab = StreamTab(parent)
    stream_tab.load()
    yield stream_tab
    parent.deleteLater()


def test_tab_keeps_everything(tab: StreamTab, settings: Settings):
    """What is loaded is saved again, and nothing starts again if nothing is different"""
    outputs = get_outputs(settings)
    outputs[0]['style'].update(size=77, band='text', align='left', rate=50, uppercase=True, color='#123456')
    save_outputs(settings, outputs)
    # The size and the speed are also the ones of the Bible
    outputs = get_outputs(settings)
    tab.load()
    tab.save()
    assert get_outputs(settings) == outputs
    tab.settings_form.register_post_process.assert_not_called()
    tab.output_widgets[1].enabled_check_box.setChecked(True)
    tab.save()
    tab.settings_form.register_post_process.assert_called_once_with('config_stream_changed')


def test_tab_instructions(tab: StreamTab):
    """The instructions have the names of the outputs"""
    tab.output_widgets[0].name_edit.setText('Testo <1>')
    assert '(Testo &lt;1&gt;)' in tab.obs_widget.label.text() and 'DistroAV' in tab.obs_widget.label.text()
    tab.tabs.setCurrentWidget(tab.obs_widget)
    tab.update_status()


def test_tab_similar_font(tab: StreamTab, settings: Settings):
    """The well known fonts are in the list like all the other ones, and what is chosen is kept"""
    widget = tab.output_widgets[0]
    fonts = widget.widgets['font']
    names = [fonts.itemText(index) for index in range(fonts.count())]
    assert {'Didot', 'Avenir'} <= set(names) and len(names) == len(set(names))
    fonts.setCurrentIndex(names.index('Didot'))
    assert widget.get_style()['font'] == 'Didot'
    tab.save()
    tab.load()
    assert widget.get_style()['font'] == 'Didot' and fonts.currentText() == 'Didot'
    fonts.setCurrentFont(QtGui.QFont('Avenir'))
    assert widget.get_style()['font'] == 'Avenir' and fonts.currentText() == 'Avenir'


def _name_style(name: str):
    return patch.object(QtWidgets.QInputDialog, 'getText', return_value=(name, bool(name)))


def test_tab_styles(tab: StreamTab, settings: Settings):
    """A style of the user is saved once, can be used by all the outputs, changed, renamed and deleted"""
    # GIVEN: An output with the first style of OpenLP
    first, second = tab.output_widgets
    presets = list(get_presets())
    assert list(first.gallery.buttons) == presets and first.gallery.current == presets[0]
    assert first.update_button.isHidden() and first.delete_button.isHidden() and first.rename_button.isHidden()

    # WHEN: Something is changed
    first.widgets['size'].setValue(33)

    # THEN: It is not a style of OpenLP any more, and it can be saved with a new name only
    assert first.gallery.current == '' and presets[0] in first.style_label.text()
    with _name_style(presets[0]):
        first.save_button.click()
    assert first.styles == {}
    with _name_style('Mio'):
        first.save_button.click()
    assert first.gallery.current == 'Mio' and not first.delete_button.isHidden()

    # WHEN: The other output uses it with its own size, and changes it
    second.widgets['resolution'].value = '1000x500'
    second.gallery.buttons['Mio'].click()
    assert second.get_style()['size'] == 33 and second.get_style()['resolution'] == '1000x500'
    assert second.gallery.current == 'Mio'
    second.widgets['size'].setValue(44)
    assert not second.update_button.isHidden()
    second.update_button.click()

    # THEN: The style is another one, the first output keeps its look
    assert second.gallery.current == 'Mio' and first.styles['Mio']['size'] == 44 and first.get_style()['size'] == 33

    # WHEN: It is renamed, saved and deleted
    with _name_style('Regia'):
        second.rename_button.click()
    assert second.gallery.current == 'Regia' and 'Mio' not in first.gallery.buttons
    tab.save()
    assert list(load_styles(settings.value('core/ndi styles'))) == ['Regia']
    second.delete_button.click()
    assert 'Regia' not in first.gallery.buttons and second.get_style()['size'] == 44


def test_tab_count(tab: StreamTab, settings: Settings):
    """There can be more or fewer outputs, and they are saved"""
    tab.output_widgets[1].widgets['resolution'].value = '1366x768'
    tab.on_add_clicked()
    tab.on_add_clicked()
    assert [tab.tabs.tabText(index) for index in range(4)] == ['Output 1', 'Output 2', 'Output 3', 'Output 4']
    tab.tabs.setCurrentIndex(0)
    tab.remove_button.click()
    tab.save()
    outputs = get_outputs(settings)
    assert [output['name'] for output in outputs] == ['OpenLP 2', 'OpenLP 3', 'OpenLP 4']
    assert [output['enabled'] for output in outputs] == [False, True, True]
    assert {output['style']['resolution'] for output in outputs} == {'1366x768'}
    tab.load()
    assert len(tab.output_widgets) == 3 and tab.output_widgets[0].widgets['resolution'].value == '1366x768'
    # The instructions are not an output
    tab.tabs.setCurrentWidget(tab.obs_widget)
    assert not tab.remove_button.isEnabled()
    for _ in range(10):
        tab.add_button.click()
    assert len(tab.output_widgets) == 8 and not tab.add_button.isEnabled()


def test_wheel_does_not_change_values(tab: StreamTab):
    """Moving the page with the wheel never changes what is under the mouse"""
    widget = tab.output_widgets[0]
    before = widget.get_output()
    for target in (widget.kind_combo_box, widget.widgets['size'], widget.widgets['parts'], tab.tabs.tabBar(),
                   widget.widgets['resolution'].combo_box, widget.widgets['font'], widget.option_tabs.tabBar()):
        event = QtGui.QWheelEvent(QtCore.QPointF(5, 5), QtCore.QPointF(5, 5), QtCore.QPoint(), QtCore.QPoint(0, -120),
                                  QtCore.Qt.MouseButton.NoButton, QtCore.Qt.KeyboardModifier.NoModifier,
                                  QtCore.Qt.ScrollPhase.NoScrollPhase, False)
        QtWidgets.QApplication.sendEvent(target, event)
        assert not event.isAccepted(), target
    assert widget.get_output() == before and tab.tabs.currentIndex() == 0


def test_presets(qapp):
    """The styles of OpenLP only have options which exist"""
    for values in get_presets().values():
        assert {name: get_style(values)[name] for name in values} == values
    assert get_size(get_style()) == QtCore.QSize(1920, 1080)


@pytest.mark.parametrize('places, expected', [
    ([[10, 20, 30, 40]], [[10.0, 20.0, 30.0, 40.0]]),
    ([[-5, 90, 200, 1]], [[0.0, 90.0, 100.0, 6.0]]),
    ([[95, 98, 20, 20]], [[80.0, 80.0, 20.0, 20.0]]),
    ([[1, 2, 3]], []), ([[1, 2, 3, '4']], []), ([[1, 2, float('nan'), 4]], []), ([[True, 1, 2, 3]], []), ('x', []),
    ([[0, 0, 50, 50]] * 9, [[0.0, 0.0, 50.0, 50.0]] * 8)])
def test_places_are_always_valid(places: list, expected: list):
    """Test that places from a file or from another version can not draw outside of the picture"""
    assert get_style({'parts_places': places})['parts_places'] == expected


def test_styles_do_not_share_places():
    """Test that one output does not change the places of the other one"""
    first = get_style({'parts_places': None})
    first['parts_places'].append([0, 0, 50, 50])
    assert get_style()['parts_places'] == [] and get_style({'parts_places': 5})['parts_places'] == []


@pytest.mark.parametrize('band', ['none', 'text', 'wide'])
@pytest.mark.parametrize('valign', ['top', 'middle', 'bottom'])
def test_draw_free(band: str, valign: str, qapp):
    """Test that every part is where the user has put it"""
    # GIVEN: The first part at the right, and the second one at the left, also in a small place with long lines
    places = [[60, 5, 35, 30], [2, 60, 30, 20]]
    style = get_style({'parts': 2, 'parts_from': 2, 'parts_layout': 'free', 'parts_places': places, 'max_lines': 0,
                       'valign': valign, 'shadow': 0, 'outline': 0, 'band': band, 'band_padding': 4})
    lines = ['Una riga piuttosto lunga', 'due', 'Tre righe anche qui, lunga', 'quattro']

    # WHEN: It is drawn
    image = draw(get_step_rows(lines, [], style), [], style, QtCore.QSize(960, 540))

    # THEN: There is something in both places and nothing around them
    def has_text(left, top, width, height):
        return any(image.pixelColor(x, y).alpha() for x in range(round(left * 9.6), round((left + width) * 9.6), 2)
                   for y in range(round(top * 5.4), round((top + height) * 5.4), 2))
    assert all(has_text(*place) for place in places)
    assert not has_text(0, 40, 100, 15) and not has_text(0, 85, 100, 15)
    if band != 'wide':
        assert not has_text(0, 0, 55, 40) and not has_text(36, 55, 64, 45)


def test_tab_one_place(tab: StreamTab):
    """Test that a text which is not divided can be anywhere too, and that it can go back to its margins"""
    # GIVEN: The text at the bottom
    widget = tab.output_widgets[0]
    assert widget.get_style()['parts'] == 1 and not is_placed(widget.get_style())

    # WHEN: It is placed by hand, and moved to the top at the left
    widget.place_button.click()
    assert widget.preview_label.is_active and len(widget.preview_label.places) == 1
    assert widget.preview_label.places[0][1] > 50
    widget.preview_label.change((1, 0), widget.preview_label.places[0], -50, 0)
    widget.preview_label.change((0, 0), widget.preview_label.places[0], -90, -90)

    # THEN: It is drawn there, also in the output
    style = widget.get_style()
    assert style['parts'] == 1 and is_placed(style)
    box = _get_box(draw([(False, 'Hi')], [], style, SIZE))
    assert box[2] < SIZE.width() / 2 and box[3] < SIZE.height() / 2

    # WHEN: The user wants the margins again
    widget.place_button.click()

    # THEN: It is at the bottom
    assert not widget.preview_label.is_active and not is_placed(widget.get_style())
    assert _get_box(draw([(False, 'Hi')], [], widget.get_style(), SIZE))[1] > SIZE.height() / 2


@pytest.mark.parametrize('fade', [0, 400])
def test_tab_movement(tab: StreamTab, fade: int):
    """Test that the example goes from a text to another one as the output does"""
    # GIVEN: The page with the movement
    widget = tab.output_widgets[0]
    widget.widgets['fade'].setValue(fade)
    seen = []
    widget.show_picture = seen.append
    with patch.object(widget, 'movement_time') as mocked_time:
        # WHEN: Time goes by
        for moment in (0, MOVEMENT_PAUSE - 1, MOVEMENT_PAUSE + fade // 2, MOVEMENT_PAUSE + fade + 1,
                       2 * (MOVEMENT_PAUSE + fade) + 1):
            mocked_time.elapsed.return_value = moment
            widget.show_movement()

    # THEN: There is the first text, something between them, the second text and the first one again
    first, second = widget.movement_pictures[1:]
    assert first != second
    assert seen[0] == seen[1] == seen[4] == first and seen[3] == second
    assert (seen[2] not in (first, second)) is bool(fade)


def test_tab_places(tab: StreamTab, settings: Settings):
    """Test that the parts are dragged on the picture, saved, and put back"""
    # GIVEN: The settings of the text, which is not divided
    widget = tab.output_widgets[0]
    placer = widget.preview_label
    assert not placer.is_active
    widget.widgets['parts'].setValue(2)
    widget.place_button.click()
    assert placer.is_active and widget.get_style()['parts'] == 2 and widget.get_style()['parts_layout'] == 'free'
    placer.resize(480, 270)
    before = [list(place) for place in placer.places]

    def drag(start, end, modifier=QtCore.Qt.KeyboardModifier.AltModifier):
        types, button = QtCore.QEvent.Type, QtCore.Qt.MouseButton.LeftButton
        for name, kind, point in (('mousePressEvent', types.MouseButtonPress, start),
                                  ('mouseMoveEvent', types.MouseMove, end),
                                  ('mouseReleaseEvent', types.MouseButtonRelease, end)):
            getattr(placer, name)(QtGui.QMouseEvent(kind, point, point, button, button, modifier))

    # A smaller window still shows the whole picture
    placer.resize(480, 180)
    assert placer.get_picture_rect().size() == QtCore.QSizeF(320, 180)
    placer.resize(480, 270)

    # WHEN: The second part is dragged up, and then its right edge to the left
    rect = placer.get_rect(before[1])
    drag(rect.center(), rect.center() - QtCore.QPointF(0, 27))
    moved = placer.places[1]
    rect = placer.get_rect(moved)
    drag(QtCore.QPointF(rect.right() - 2, rect.center().y()), QtCore.QPointF(rect.right() - 98, rect.center().y()))

    # THEN: Only this one is different, and it is in the settings
    assert placer.places[0] == before[0]
    assert moved == pytest.approx([before[1][0], before[1][1] - 10, *before[1][2:]], abs=.1)
    assert placer.places[1] == pytest.approx([moved[0], moved[1], moved[2] - 20, moved[3]], abs=.1)
    assert widget.get_output()['style']['parts_places'] == placer.places

    # WHEN: It is dragged far outside, moved near the middle, and with the keys
    drag(placer.get_rect(placer.places[1]).center(), QtCore.QPointF(5000, 5000))
    left, top, width, height = placer.places[1]
    assert left + width == pytest.approx(100, abs=.1) and top + height == pytest.approx(100, abs=.1)
    rect = placer.get_rect(placer.places[1])
    drag(rect.center(), QtCore.QPointF(243, rect.center().y()), QtCore.Qt.KeyboardModifier.NoModifier)
    left, top, width, height = placer.places[1]
    assert left + width / 2 == pytest.approx(50, abs=.02)
    for modifier in (QtCore.Qt.KeyboardModifier.NoModifier, QtCore.Qt.KeyboardModifier.ShiftModifier):
        placer.keyPressEvent(QtGui.QKeyEvent(QtCore.QEvent.Type.KeyPress, QtCore.Qt.Key.Key_Left, modifier))
    assert placer.places[1] == pytest.approx([left - 1, top, width - 1, height], abs=.02)

    # THEN: They stay when there is only one part for a while, which has the first place, and the button puts them back
    drawn = [list(place) for place in placer.places]
    widget.widgets['parts'].setValue(1)
    assert placer.places == drawn[:1]
    widget.widgets['parts'].setValue(3)
    assert placer.places[:2] == drawn and len(placer.places) == 3
    widget.place_button.click()
    assert widget.get_style()['parts_places'] == []


def test_source_stays_with_another_style(manager: StreamManager, settings: Settings):
    """Test that the programs which receive an output stay connected when only its look changes"""
    # GIVEN: The first output, with its source
    outputs = get_outputs(settings)
    outputs[0].update(enabled=True, name='Regia', kind='text')
    save_outputs(settings, outputs)
    with patch('openlp.core.ui.streammanager.ndi.NdiSender',
               side_effect=lambda name: SimpleNamespace(name=name, rate=30, send=MagicMock(), close=MagicMock())):
        manager.start()
        first = manager.outputs[0].sender

        # WHEN: The style changes, and then the name
        outputs[0]['style']['size'], outputs[0]['style']['rate'] = 99, 25
        save_outputs(settings, outputs)
        manager.start()
        assert manager.outputs[0].sender is first and first.rate == 25
        first.close.assert_not_called()
        outputs[0]['name'] = 'Altro'
        save_outputs(settings, outputs)
        manager.start()

    # THEN: Only another name needs another source
    first.close.assert_called_once_with()
    assert manager.outputs[0].sender.name == 'Altro'


def test_bible_style(tab: StreamTab, settings: Settings):
    """The verses of the Bible begin with the look of the songs, and then have their own"""
    widget = tab.output_widgets[0]
    widget.widgets['size'].setValue(70)
    assert widget.side_widget.isHidden()
    widget.bible_check_box.setChecked(True)
    assert not widget.side_widget.isHidden() and widget.side_buttons.checkedId() == 1
    assert widget.widgets['size'].value() == 70 and widget.widgets['footer'].isChecked()
    widget.widgets['size'].setValue(40)
    widget.widgets['rate'].setCurrentIndex(widget.widgets['rate'].findData(60))
    tab.save()
    output = get_outputs(settings)[0]
    assert (output['style']['size'], output['bible_style']['size']) == (70, 40)
    assert output['style']['rate'] == output['bible_style']['rate'] == 60
    assert output['has_bible_style'] and not output['style']['footer']
    # Everything is there again, and it begins with the songs
    tab.load()
    assert widget.side_buttons.checkedId() == 0 and widget.widgets['size'].value() == 70
    widget.show_side(1)
    assert widget.widgets['size'].value() == 40
    assert tab.output_widgets[0].get_output() == output


def test_bible_style_follows(tab: StreamTab, settings: Settings):
    """While it is off, the look of the Bible is not frozen"""
    widget = tab.output_widgets[0]
    widget.widgets['size'].setValue(33)
    tab.save()
    output = get_outputs(settings)[0]
    assert not output['has_bible_style'] and output['bible_style']['size'] == 33


def test_output_chooses_style(settings: Settings):
    """The output changes its look by itself"""
    config = get_outputs(settings)[0]
    config.update(has_bible_style=True)
    config['bible_style']['language'], config['bible_style']['content'] = 'en', 'both'
    output = TextOutput(config, sender=MagicMock())
    output.choose_style(MagicMock())
    assert output.style is config['style']
    bible = MagicMock()
    bible.name = 'bibles'
    output.choose_style(bible)
    assert output.style is config['bible_style'] and output.get_languages() == {'en'}
    config['has_bible_style'] = False
    output.choose_style(bible)
    assert output.style is config['style'] and output.get_languages() == set()


@pytest.mark.parametrize('name', ['outline', 'shadow'])
def test_tab_switches(tab: StreamTab, name: str):
    """An effect is switched off without losing its size, and then nothing of it is drawn"""
    output = tab.output_widgets[0]
    switch, widget = output.switches[name], output.widgets[name]
    output.set_style({'outline': 0, 'shadow': 0, name: 9, f'{name}_color': '#ff0000', 'color': '#ffffff'})
    assert switch.isChecked() and widget.isEnabled()

    def has_red():
        image = draw([(False, 'Testo')], [], output.get_style(), QtCore.QSize(480, 270))
        return any(color.red() > 150 and color.green() < 60 and color.alpha() > 60 for color in (
            image.pixelColor(x, y) for x in range(0, 480, 2) for y in range(0, 270, 2)))

    assert has_red()
    switch.setChecked(False)
    assert output.get_style()[name] == 0 and not widget.isEnabled() and not has_red()
    switch.setChecked(True)
    assert output.get_style()[name] == 9 and has_red()
    # A style without it switches it off, too
    output.set_style({name: 0})
    assert not switch.isChecked()
