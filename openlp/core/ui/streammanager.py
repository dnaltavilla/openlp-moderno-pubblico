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
The outputs for the livestream which only have the text, and the settings of all the outputs
"""
import json
import logging

from PySide6 import QtCore

from openlp.core.common.enum import ServiceItemType
from openlp.core.common.mixins import LogMixin, RegistryProperties
from openlp.core.common.registry import Registry, RegistryBase
from openlp.core.lib import ndi, translation
from openlp.core.lib.logo import NDI, draw_logo, get_logo, load_picture
from openlp.core.lib.guests import get_row_words
from openlp.core.lib.textoutput import blend, break_lines, draw, get_size, get_step_rows, get_style, \
    is_resolution, split_lines

from openlp.core.ui import HideMode

log = logging.getLogger(__name__)

# How many there are at the beginning, and how many the user can have
OUTPUT_COUNT, MOST_OUTPUTS = 2, 8
# When nothing moves the same picture is sent again, for the programs which connect later
IDLE_INTERVAL = 500
KINDS = ['text', 'lower third', 'theme']
# The programs which receive an output need the same size and speed all the time
SHARED_OPTIONS = ('resolution', 'rate')
# A verse of the Bible is one long line, and without its reference nobody knows what it is
BIBLE_OPTIONS = {'max_lines': 0, 'long_lines': 'wrap', 'footer': True, 'parts_from': 2}


def get_bible_style(style, values=None):
    """
    Get the style for the verses of the Bible

    :param style: The style of all the other texts
    :param values: What was saved, or None for a first one, which looks like the other texts
    """
    values = values if isinstance(values, dict) and values else {**style, **BIBLE_OPTIONS}
    return get_style({**values, **{name: style[name] for name in SHARED_OPTIONS}})


def get_outputs(settings):
    """
    Get the settings of the outputs

    :param settings: The settings of OpenLP
    """
    try:
        saved = json.loads(settings.value('core/ndi outputs'))
    except (TypeError, ValueError):
        saved = None
    count = OUTPUT_COUNT
    if isinstance(saved, list):
        count = min(max(1, len(saved)), MOST_OUTPUTS)
    else:
        # There was only one output, with less options
        saved = [{'enabled': settings.value('core/ndi enabled'), 'name': settings.value('core/ndi name'),
                  'kind': settings.value('core/ndi layout') if settings.value('core/ndi enabled') else 'text',
                  'theme': settings.value('core/ndi theme'), 'transparent': settings.value('core/ndi transparent'),
                  'hide': settings.value('core/ndi hide')}]
    outputs = []
    for index in range(count):
        output = saved[index] if index < len(saved) and isinstance(saved[index], dict) else {}
        style = get_style(output.get('style'))
        outputs.append({
            'enabled': output.get('enabled') is True,
            'name': str(output.get('name') or '').strip() or ('OpenLP' if index == 0 else f'OpenLP {index + 1}'),
            'kind': output.get('kind') if output.get('kind') in KINDS else 'text',
            'theme': str(output.get('theme') or ''),
            'transparent': output.get('transparent') is not False,
            # Whether the slides keep the shadow of their theme. The text has its own one in the style.
            'shadow': output.get('shadow') is not False,
            'hide': output.get('hide') is not False,
            # Of the slides. An empty text is the size of the screen. The text has its size in the style.
            'size': output.get('size') if is_resolution(output.get('size')) else '',
            'style': style,
            # The verses of the Bible can have another look
            'has_bible_style': output.get('has_bible_style') is True,
            'bible_style': get_bible_style(style, output.get('bible_style')),
            'bible_theme': str(output.get('bible_theme') or '')})
    return outputs


def save_outputs(settings, outputs):
    """
    Save the settings of the outputs. Two sources with the same name could not be told apart.
    """
    names = set()
    for index, output in enumerate(outputs):
        name, number = output['name'], index + 1
        while output['name'] in names:
            output['name'] = f'{name} {number}'
            number += 1
        names.add(output['name'])
    settings.setValue('core/ndi outputs', json.dumps(outputs, ensure_ascii=False))


class TextOutput(QtCore.QObject):
    """
    Sends the text with its own look. It only draws something when the text changes.
    """
    def __init__(self, config, parent=None, sender=None):
        """
        :param config: The settings of this output
        :param sender: The source of an earlier output with the same name, or None for a new one
        """
        super().__init__(parent)
        self.config = config
        self.style = config['style']
        self.size = get_size(self.style)
        self.error = ''
        self.sender = sender or ndi.NdiSender(config['name'])
        self.sender.rate = self.style['rate']
        self.content = None
        self.drawn_style = None
        self.old_image = None
        self.new_image = None
        self.image = None
        self.load_logo()
        self.fade_time = QtCore.QElapsedTimer()
        self.timer = QtCore.QTimer(self, timerType=QtCore.Qt.TimerType.PreciseTimer)
        self.timer.timeout.connect(self.send_picture)

    def load_logo(self):
        """
        Load the logo which the user has chosen
        """
        self.logo = get_logo(Registry().get('settings'), NDI)
        self.logo_picture = load_picture(self.logo)
        self.content = None

    def choose_style(self, item):
        """
        Use the style for this kind of text

        :param item: What is live, or None
        """
        is_bible = self.config['has_bible_style'] and getattr(item, 'name', None) == 'bibles'
        self.style = self.config['bible_style' if is_bible else 'style']

    def get_languages(self):
        """
        Get the languages which the styles need
        """
        styles = [self.config['style']] + ([self.config['bible_style']] if self.config['has_bible_style'] else [])
        return {style['language'] for style in styles if style['language'] and style['content'] != 'original'}

    def set_content(self, rows, footer=(), has_logo=True):
        """
        Show something else

        :param rows: The rows, from get_step_rows
        :param footer: The lines of the footer
        :param has_logo: Show the logo too
        """
        content = (rows, list(footer) if self.style['footer'] and rows else [], has_logo)
        # Without a text there is nothing which has a style
        if content == self.content and (self.style is self.drawn_style or not rows):
            return
        self.content, self.drawn_style = content, self.style
        # If it was still moving it goes on from there
        self.old_image = self.image
        self.new_image = draw(*content[:2], self.style, self.size)
        if has_logo:
            draw_logo(self.new_image, self.logo, self.logo_picture)
        self.fade_time.start()
        self.timer.start(round(1000 / self.style['rate']))
        self.send_picture()

    def send_picture(self):
        """
        Send the picture of this moment
        """
        try:
            if self.new_image is not None:
                fade = self.style['fade']
                part = self.fade_time.elapsed() / fade if fade and self.old_image is not None else 1
                self.image = blend(self.old_image, self.new_image, part)
                if part >= 1:
                    self.old_image = self.new_image = None
                    self.timer.start(IDLE_INTERVAL)
            self.sender.send(self.image)
            self.error = ''
        except Exception as error:
            if not self.error:
                log.exception('Unable to send the NDI output')
            self.error = str(error) or type(error).__name__

    def close(self, is_kept=False):
        """
        Stop sending

        :param is_kept: Is the source used by another output? Then the programs which receive it stay connected.
        """
        self.timer.stop()
        if is_kept:
            return
        try:
            self.sender.close()
        except Exception:
            log.exception('Unable to close the NDI output')


class StreamManager(QtCore.QObject, RegistryBase, LogMixin, RegistryProperties):
    """
    Gives the live text to the outputs. Without outputs nothing is loaded.
    """
    # Other lines of the slide are in the livestream
    step_changed = QtCore.Signal()

    def __init__(self, parent=None):
        """
        Constructor
        """
        super().__init__(parent)
        self.outputs = []
        self.step = 0
        self.step_count = 1
        self.is_going_back = False
        self.slide_key = None
        # Which lines are in the livestream, when it does not show the whole slide at once. The remotes tell it too.
        self.shown = None
        self.prepare_timer = QtCore.QTimer(self, interval=400, singleShot=True)
        self.prepare_timer.timeout.connect(self.prepare)

    def bootstrap_completion(self):
        """
        Everything is there
        """
        self.live_controller.slidecontroller_changed.connect(self.update_text)
        self.service_manager.servicemanager_changed.connect(self.on_service_changed)
        Registry().get('translation_manager').translations_changed.connect(self.update_text)
        Registry().register_function('live_display_hide', self.update_text)
        Registry().register_function('live_display_show', self.update_text)
        Registry().register_function('config_stream_changed', self.on_config_changed)
        Registry().register_function('logo_changed', self.on_logo_changed)
        self.start()

    def on_logo_changed(self):
        """
        The user has chosen another logo
        """
        for output in self.outputs:
            output.load_logo()
        self.update_text()

    def on_config_changed(self):
        """
        The user has changed the outputs. The screens are left alone.
        """
        self.live_controller.setup_ndi_displays()
        self.start()

    def start(self):
        """
        Open the outputs which only have the text
        """
        configs = [config for config in get_outputs(self.settings) if config['enabled'] and config['kind'] == 'text']
        # With another style the source stays the same one
        names = [config['name'] for config in configs]
        senders = {output.sender.name: output.sender for output in self.outputs if output.sender.name in names}
        self.stop(senders)
        if configs and ndi.load_library():
            self.outputs = [TextOutput(config, self, senders.get(config['name'])) for config in configs]
            self.update_text()
            self.prepare_timer.start()

    def stop(self, kept=()):
        """
        Close the outputs

        :param kept: The names of the sources which stay open
        """
        for output in self.outputs:
            output.close(output.sender.name in kept)
            output.deleteLater()
        self.outputs = []
        self.step, self.step_count, self.slide_key = 0, 1, None
        if self.shown:
            # The slide stays, and nothing else would take its mark away
            self._show_step(self.shown['slide'], False)
        self._set_shown(None)

    def get_output(self, name):
        """
        Get what is active with this name: an output with only the text, or one with the slides

        :param name: The name of the source
        """
        return next((output for output in [*self.outputs, *self.live_controller.ndi_displays]
                     if output.sender.name == name), None)

    def on_service_changed(self):
        """
        Something was added to the service
        """
        if self.outputs or self.settings.value('translation/for all songs'):
            self.prepare_timer.start()

    def prepare(self):
        """
        Translate what is in the service, for the outputs with their own language and for the screen, when the user
        wants to see the translation of every song
        """
        languages = set().union(*(output.get_languages() for output in self.outputs))
        if self.settings.value('translation/for all songs') and self.settings.value('translation/is on') and \
                self.settings.value('translation/language'):
            languages.add(self.settings.value('translation/language'))
        if languages:
            manager = Registry().get('translation_manager')
            manager.prepare(self.live_controller.service_item, languages)
            for entry in self.service_manager.service_items:
                manager.prepare(entry['service_item'], languages)

    def _get_translation(self, style, words, lines, first, slide):
        """
        Get the translation of a slide

        :param style: The style of the output
        :param words: The lines of the slide
        :param lines: The lines of the whole verse
        :param first: The number of the first line of the slide
        :param slide: The slide as it is on the screen
        """
        if style['content'] == 'original' or not lines:
            return []
        if not style['language']:
            translated = slide.get('translation_lines') or slide.get('translation', '').split('\n')
        else:
            translated = Registry().get('translation_manager').get_translations([lines], style['language']).get(
                translation.get_key(lines), [])[first:first + len(words)]
        return translated if len(translated) == len(words) else []

    def _get_verse_plan(self, output, item, rows, row):
        """
        When a slide has less lines than fit in the output, the output shows more of the verse. It keeps them until the
        slides have come to the end of them.

        :param output: The output
        :param item: What is live
        :param rows: The rows, from get_row_words
        :param row: The number of the slide
        :return: The lines, their translation, the style and the steps which have something of this slide, or None
        """
        words, lines, first = rows[row]
        style = output.style
        if not style['max_lines'] or item.name == 'bibles' or len(lines) <= len(words):
            return None
        start = row
        while rows[start][2] > 0:
            start -= 1
        end = row + 1
        while end < len(rows) and rows[end][2] > 0 and rows[end][1] == lines:
            end += 1
        # The last slide of a verse can be short
        most = max(len(rows[number][0]) for number in range(start, end))
        # What is put together in few rows would be the whole verse here
        style = {**style, 'overflow': 'step'}
        steps = split_lines(lines, style)
        if len(split_lines(lines[:most + 1], style)) > 1:
            return None
        if style['content'] != 'original' and not style['language']:
            translated = [line for number in range(start, end)
                          for line in item.display_slides[number].get('translation', '').split('\n')]
            translated = translated if len(translated) == len(lines) else []
        else:
            translated = self._get_translation(style, lines, lines, 0, {})
        shown = set(range(first, first + len(words)))
        numbers = [number for number, step in enumerate(steps) if any(shown.intersection(line) for line in step)]
        return lines, translated, style, numbers

    def _show_step(self, row, has_steps):
        """
        Tell the user which lines are in the livestream, as the slide stays the same one
        """
        self.live_controller.preview_widget.set_step(
            row, f'NDI {self.step + 1}/{self.step_count}' if has_steps and self.step_count > 1 else '')

    def _set_shown(self, shown):
        """
        Remember what is in the livestream, and tell it when it is something else
        """
        if shown != self.shown:
            self.shown = shown
            self.step_changed.emit()

    def _get_shown(self, row, words, first, contents):
        """
        Find out which lines of the slide are in the livestream

        :param row: The number of the slide
        :param words: The lines of the slide
        :param first: The number of the first of them in the verse
        :param contents: What the outputs have, from update_text
        :return: The place in the slide, the lines and their numbers in the slide. The numbers are None when the lines
                 are divided in another way.
        """
        lines, _, style, steps, is_verse = next(content for content in contents if len(content[3]) == self.step_count)
        numbers = [number for part in split_lines(lines, style)[steps[self.step]] for number in part]
        places = [number - first if is_verse else number for number in numbers]
        is_known = is_verse or lines == words
        return {'slide': row, 'step': self.step + 1, 'steps': self.step_count,
                'lines': [place for place in places if 0 <= place < len(words)] if is_known else None,
                'text': [lines[number] for number in numbers]}

    def update_text(self, *_):
        """
        The live slide has changed, or it is hidden
        """
        if not self.outputs:
            return
        live = self.live_controller
        item, row = live.service_item, live.selected_row or 0
        rows = get_row_words(item) if item and item.service_item_type == ServiceItemType.Text else []
        words, lines, first = rows[row] if 0 <= row < len(rows) else ([], [], 0)
        contents = []
        for output in self.outputs:
            output.choose_style(item)
            content = words, self._get_translation(output.style, words, lines, first, item.display_slides[row]) \
                if words else []
            if words and item.name == 'bibles':
                content = break_lines(*content, output.style, output.size)
            plan = self._get_verse_plan(output, item, rows, row) if words else None
            steps = range(len(split_lines(content[0], output.style)))
            contents.append((*plan, True) if plan else (*content, output.style, steps, False))
        self.step_count = max(len(content[3]) for content in contents)
        key = (item.unique_identifier if item else None, row)
        if key != self.slide_key:
            if self.slide_key is None or key[0] != self.slide_key[0]:
                self.prepare_timer.start()
            self.slide_key = key
            self.step = self.step_count - 1 if self.is_going_back else 0
        self.is_going_back = False
        self.step = min(self.step, self.step_count - 1)
        is_hidden = live.get_hide_mode() is not None
        self._show_step(row, bool(words) and not is_hidden)
        self._set_shown(self._get_shown(row, words, first, contents)
                        if words and not is_hidden and self.step_count > 1 else None)
        for output, content in zip(self.outputs, contents):
            is_away = is_hidden and output.config['hide']
            if not words or is_away:
                output.set_content([], has_logo=not is_away or live.get_hide_mode() == HideMode.Theme)
                continue
            lines, translated, style, steps, _ = content
            step = steps[min(self.step, len(steps) - 1)]
            output.set_content(get_step_rows(lines, translated, style, step), item.raw_footer)

    def next_step(self):
        """
        Show the next lines of the same slide

        :return: Whether there were some. If not, it is time for the next slide.
        """
        if self.outputs and self.live_controller.get_hide_mode() is None and self.step + 1 < self.step_count:
            self.step += 1
            self.update_text()
            return True
        return False

    def previous_step(self):
        """
        Show the lines before

        :return: Whether there were some. If not, the slide before is shown from its end.
        """
        if self.outputs and self.live_controller.get_hide_mode() is None:
            if self.step > 0:
                self.step -= 1
                self.update_text()
                return True
            self.is_going_back = True
        return False
