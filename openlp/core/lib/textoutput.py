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
The :mod:`~openlp.core.lib.textoutput` module draws the text for the livestream. It does not need a web page for it, so
it costs little, and the look does not depend on the theme of the screen.

All the sizes are made for a picture which is 1080 pixels high, and follow the real size.
"""
import copy
import math
import re

from PySide6 import QtCore, QtGui

from openlp.core.lib.fonts import get_available_font
from openlp.core.lib.textblocks import LAYOUTS as SCREEN_LAYOUTS, is_right_to_left, share_parts

BASE_SIZE = 1080
# More than on the screen, as every part can have its own place
MOST_PARTS = 8
# Here every part can also have its own place, which the user draws
LAYOUTS = [*SCREEN_LAYOUTS, 'free']
# The smallest place, in percent of the picture
LEAST_WIDTH, LEAST_HEIGHT = 10, 6
# How small the text can become in order to fit, compared to what the user has chosen
MIN_SHRINK = 0.35
# What is offered. Every other size is possible too, from the smallest to the largest side.
RESOLUTIONS = ['1280x720', '1920x1080', '2560x1440', '3840x2160', '1080x1920', '1080x1080']
LEAST_SIDE, MOST_SIDE = 64, 4096

# The options: the default value, and the choices or the lowest and the highest value
OPTIONS = {
    # What
    'content': ('original', ['original', 'translation', 'both']),
    # An empty text is the language which was chosen for the song
    'language': ('', None),
    'translation_position': ('block', ['block', 'line']),
    'max_lines': (2, (0, 12)),
    # With more lines than that: go on with the command for the next slide, or put lines together
    'overflow': ('step', ['step', 'join']),
    'long_lines': ('shrink', ['shrink', 'wrap']),
    'uppercase': (False, None),
    'footer': (False, None),
    # In how many parts the text is divided, and from how many lines
    'parts': (1, (1, MOST_PARTS)),
    'parts_from': (4, (2, 40)),
    'parts_layout': ('edges', LAYOUTS),
    # 0 = as many as in the other ones
    'parts_first': (0, (0, 20)),
    'parts_gap': (5, (0, 50)),
    # The places of "free": the left, the top, the width and the height of every part, in percent of the picture. An
    # empty list is a place for every part, one below the other.
    'parts_places': ([], 'places'),
    # Font
    'font': ('Arial', None),
    # One of the styles which this font has, like "Light" or "Black". An empty text is what "bold" and "italic" say.
    'font_style': ('', None),
    'size': (64, (10, 400)),
    'bold': (True, None),
    'italic': (False, None),
    'color': ('#ffffff', 'color'),
    'line_spacing': (100, (60, 250)),
    'translation_size': (75, (20, 200)),
    'translation_color': ('#ffe08a', 'color'),
    'translation_italic': (True, None),
    'footer_size': (40, (10, 100)),
    # Position
    'align': ('center', ['left', 'center', 'right']),
    'valign': ('bottom', ['top', 'middle', 'bottom']),
    'margin_left': (5, (0, 90)),
    'margin_right': (5, (0, 90)),
    'margin_top': (5, (0, 90)),
    'margin_bottom': (6, (0, 90)),
    # Effects
    'outline': (4, (0, 40)),
    'outline_color': ('#000000', 'color'),
    'shadow': (4, (0, 40)),
    'shadow_color': ('#000000', 'color'),
    'shadow_opacity': (60, (0, 100)),
    'band': ('none', ['none', 'text', 'wide']),
    'band_color': ('#000000', 'color'),
    'band_opacity': (60, (0, 100)),
    'band_padding': (24, (0, 200)),
    'band_radius': (12, (0, 200)),
    'background': ('transparent', ['transparent', 'color']),
    'background_color': ('#00b140', 'color'),
    # Video
    'resolution': ('1920x1080', 'resolution'),
    'rate': (30, [25, 30, 50, 60]),
    'fade': (250, (0, 3000))
}


def get_first_places(parts):
    """
    Get places for the parts which the user has not moved yet: one below the other, from the top to the bottom

    :param parts: How many parts there are
    """
    height = 88 / parts
    return [[5.0, round(6 + height * index, 2), 90.0, round(height - 4, 2)] for index in range(parts)]


def check_place(place):
    """
    Keep a place inside of the picture, and large enough

    :param place: The left, the top, the width and the height in percent
    """
    left, top, width, height = (float(value) for value in place)
    width, height = min(100.0, max(LEAST_WIDTH, width)), min(100.0, max(LEAST_HEIGHT, height))
    return [round(min(max(0.0, left), 100 - width), 2), round(min(max(0.0, top), 100 - height), 2), round(width, 2),
            round(height, 2)]


def _check_places(places):
    """
    Get only places which are right. One which is wrong would move the other ones to another part, so then all are new.
    """
    for place in places:
        if not isinstance(place, (list, tuple)) or len(place) != 4 or \
                not all(type(value) in (int, float) and math.isfinite(value) for value in place):
            return []
    return [check_place(place) for place in places[:MOST_PARTS]]


def is_resolution(value):
    """
    Is this a size which can be sent? NDI needs even numbers.

    :param value: For example "1920x1080"
    """
    found = re.fullmatch(r'(\d{2,4})x(\d{2,4})', value, re.ASCII) if isinstance(value, str) else None
    return bool(found) and all(LEAST_SIDE <= int(side) <= MOST_SIDE and int(side) % 2 == 0 for side in found.groups())


def is_placed(style):
    """
    Has the user drawn where the text is? A text which is not divided has only one place.

    :param style: The style
    """
    return style['parts_layout'] == 'free' and (style['parts'] > 1 or bool(style['parts_places']))


def get_places(style, parts=None):
    """
    Get the places of the parts

    :param style: The style
    :param parts: How many parts, or None for as many as the style has
    """
    parts = parts or style['parts']
    return (style['parts_places'] + get_first_places(parts)[len(style['parts_places']):])[:parts]


def get_style(values=None):
    """
    Get a complete style. What is missing or wrong gets its default value.

    :param values: A dictionary with some of the options
    """
    values = values if isinstance(values, dict) else {}
    style = {}
    for name, (default, limits) in OPTIONS.items():
        value = values.get(name, default)
        if type(value) is not type(default):
            value = copy.copy(default)
        elif isinstance(limits, tuple):
            value = min(max(value, limits[0]), limits[1])
        elif isinstance(limits, list) and value not in limits:
            value = default
        elif limits == 'places':
            value = _check_places(value)
        elif limits == 'resolution' and not is_resolution(value):
            value = default
        elif limits == 'color' and not QtGui.QColor(value).isValid():
            value = default
        style[name] = value
    return style


def load_styles(styles):
    """
    Check the styles which the user has saved

    :param styles: The value of the settings, a dictionary with the styles by their name
    """
    return {str(name): get_style(values) for name, values in styles.items()} if isinstance(styles, dict) else {}


def _has_parts(count, style):
    """
    Is a slide with so many lines divided?
    """
    return style['parts'] > 1 and count >= max(2, style['parts_from'])


def split_lines(lines, style):
    """
    Divide the lines of a slide in what is shown together. When the text is divided every part has its lines.

    :param lines: The lines
    :param style: The style
    :return: A list of steps. A step is a list of rows, and a row a list with the numbers of its lines: there are more
             than one when they are put together.
    """
    count, most = len(lines), style['max_lines']
    if _has_parts(count, style):
        most *= style['parts']
    if not most or count <= most:
        return [[[number] for number in range(count)]]
    if style['overflow'] == 'join':
        # As many lines in every row as possible, the longer rows first
        rows, start = [], 0
        for index in range(most):
            size = math.ceil((count - start) / (most - index))
            rows.append(list(range(start, start + size)))
            start += size
        return [rows]
    return [[[number] for number in range(start, min(start + most, count))] for start in range(0, count, most)]


def _get_part_size(style, size, scale):
    """
    How much room there is for the text of one part

    :param style: The style
    :param size: The size of the picture
    :param scale: The size of the picture compared to the one which the options are made for
    :return: The width and the height
    """
    padding = style['band_padding'] * scale * 2 if style['band'] != 'none' else 0
    parts = style['parts']
    if style['parts_layout'] == 'free':
        places = get_places(style)
        return (max(1.0, size.width() * min(place[2] for place in places) / 100 - padding),
                max(1.0, size.height() * min(place[3] for place in places) / 100 - padding))
    width = size.width() * (100 - style['margin_left'] - style['margin_right']) / 100 - padding
    height = size.height() * (100 - style['margin_top'] - style['margin_bottom']) / 100 - padding
    if style['parts_layout'] == 'columns':
        width = (width - (style['parts_gap'] / 100 * width + padding) * (parts - 1)) / parts
    else:
        height = (height - (style['parts_gap'] / 100 * height + padding) * (parts - 1)) / parts
    return max(1.0, width), max(1.0, height)


def _divide_words(text, count):
    """
    Divide a text in pieces which are about as long as each other

    :param text: The text
    :param count: How many pieces
    """
    words, pieces = text.split(), []
    for index in range(count):
        length = sum(len(word) + 1 for word in words) / (count - index)
        piece = []
        while words and (index == count - 1 or not piece or
                         sum(len(word) + 1 for word in piece) + len(words[0]) / 2 < length):
            piece.append(words.pop(0))
        pieces.append(' '.join(piece))
    return pieces


def _wrap_all(paragraphs, style, scale, width):
    """
    Divide some paragraphs in lines

    :return: The lines of every paragraph, and the height of a line
    """
    metrics = QtGui.QFontMetricsF(_make_font(style, style['size'] * scale, style['italic']))
    texts = [text.upper() if style['uppercase'] else text for text in paragraphs]
    return [_wrap(text, metrics, width) for text in texts], metrics.height() * style['line_spacing'] / 100


def break_lines(lines, translation, style, size):
    """
    Divide a text without lines of its own, like a verse of the Bible, in lines which fit in a part. Without this it
    would be one long line, which can not be divided between the parts.

    :param lines: The paragraphs
    :param translation: Their translation, with as many paragraphs, or an empty list
    :param style: The style
    :param QtCore.QSize size: The size of the picture
    :return: The lines, and their translation
    """
    if style['parts'] < 2 or not lines:
        return lines, translation
    translation = translation if any(translation) else []
    is_translation = style['content'] == 'translation' and bool(translation)
    has_both = style['content'] == 'both' and bool(translation)
    paragraphs = translation if is_translation else lines
    scale = min(size.width(), size.height()) / BASE_SIZE
    width, height = _get_part_size(style, size, scale)

    shrink = 1.0
    wrapped, line_height = _wrap_all(paragraphs, style, scale, width)
    if not _has_parts(sum(map(len, wrapped)), style):
        return lines, translation
    if not style['max_lines']:
        # All of it is shown at once, so a long text gets smaller
        used = 1 + has_both * style['translation_size'] / 100
        extra = style['footer_size'] / 100 if style['footer'] else 0
        while shrink > MIN_SHRINK / 2:
            most = math.ceil(sum(map(len, wrapped)) / style['parts'])
            if (most * used + extra) * line_height <= height:
                break
            smaller, line_height = _wrap_all(paragraphs, style, scale * shrink * 0.94, width)
            if not _has_parts(sum(map(len, smaller)), style) or sum(map(len, smaller)) < style['parts']:
                # Every part has to get something
                break
            wrapped, shrink = smaller, shrink * 0.94
    # As many lines as before, but all of them about as long, so that no part has one word only
    while width > 1:
        narrower, _ = _wrap_all(paragraphs, style, scale * shrink, width * 0.96)
        if list(map(len, narrower)) != list(map(len, wrapped)):
            break
        wrapped, width = narrower, width * 0.96
    result, other = [], []
    for index, pieces in enumerate(wrapped):
        # The words as they were written, as capital letters are made later
        words = paragraphs[index].split()
        for piece in pieces:
            count = len(piece.split())
            result.append(' '.join(words[:count]))
            del words[:count]
        if translation:
            other += _divide_words((lines if is_translation else translation)[index], len(pieces))
    return (other, result) if is_translation else (result, other)


def get_step_rows(lines, translation, style, step=0):
    """
    Get the texts to draw

    :param lines: The lines of the slide
    :param translation: Their translation, with as many lines, or an empty list
    :param style: The style
    :param step: Which part of the slide
    :return: A list with pairs: whether it is a translation, and the text. There is None between two parts.
    """
    if not lines:
        return []
    steps = split_lines(lines, style)
    numbers = steps[min(step, len(steps) - 1)]
    parts = share_parts(len(numbers), style['parts'], style['parts_first']) if _has_parts(len(lines), style) else \
        [(0, len(numbers))]
    result = []
    for start, end in parts:
        rows = _get_part_rows(lines, translation, style, numbers[start:end])
        if rows:
            result += [None, *rows] if result else rows
    return result


def _get_part_rows(lines, translation, style, numbers):
    """
    Get the texts of one part

    :param numbers: The numbers of the lines in every row
    """
    def join(texts):
        """Make the text of every row"""
        rows = [' '.join(texts[number].strip() for number in row if number < len(texts)).strip() for row in numbers]
        return [row.upper() if style['uppercase'] else row for row in rows]

    originals = [(False, text) for text in join(lines)]
    translations = [(True, text) for text in join(translation)] if any(translation) else []
    if not translations or style['content'] == 'original':
        result = originals
    elif style['content'] == 'translation':
        result = [(False, text) for _, text in translations]
    elif style['translation_position'] == 'line':
        result = [row for pair in zip(originals, translations) for row in pair]
    else:
        result = originals + translations
    # A translation can have more lines than the text
    return [(is_translation, line) for is_translation, text in result for line in text.split('\n') if line]


def _make_font(style, size, is_italic):
    """
    Make a font with a size in pixels
    """
    name = get_available_font(style['font'])
    if style['font_style'] in QtGui.QFontDatabase.styles(name):
        font = QtGui.QFontDatabase.font(name, style['font_style'], 12)
        if is_italic:
            # With the name of a style nothing else would be used
            weight = font.weight()
            font = QtGui.QFont(name)
            font.setWeight(weight)
            font.setItalic(True)
    else:
        font = QtGui.QFont(name)
        font.setBold(style['bold'])
        font.setItalic(is_italic)
    font.setPixelSize(max(1, round(size)))
    # The paths of the letters do not need it, and it moves them
    font.setHintingPreference(QtGui.QFont.HintingPreference.PreferNoHinting)
    return font


def _wrap(text, metrics, width):
    """
    Divide a text in lines which are not wider than the space
    """
    lines, line = [], ''
    for word in text.split():
        longer = f'{line} {word}'.strip()
        if line and metrics.horizontalAdvance(longer) > width:
            lines.append(line)
            line = word
        else:
            line = longer
    return [*lines, line]


def _set_out(rows, footer, style, scale, shrink, width):
    """
    Get every line with its font

    :return: A list with the text, the font, the metrics, the color and the height of every line
    """
    size = style['size'] * scale * shrink
    kinds = {
        'text': (_make_font(style, size, style['italic']), style['color']),
        'translation': (_make_font(style, size * style['translation_size'] / 100, style['translation_italic']),
                        style['translation_color']),
        'footer': (_make_font(style, size * style['footer_size'] / 100, False), style['color'])}
    result = []
    for kind, text in [*(('translation' if is_translation else 'text', text) for is_translation, text in rows),
                       *(('footer', text) for text in footer)]:
        font, color = kinds[kind]
        metrics = QtGui.QFontMetricsF(font)
        # The footer is never the reason to make the text smaller
        texts = _wrap(text, metrics, width) if style['long_lines'] == 'wrap' or kind == 'footer' else [text]
        for line in texts:
            result.append((line, font, metrics, color, metrics.height() * style['line_spacing'] / 100))
    return result


def _split_parts(rows):
    """
    Get the rows of every part
    """
    parts = [[]]
    for row in rows:
        if row is None:
            parts.append([])
        else:
            parts[-1].append(row)
    return parts


def draw(rows, footer, style, size):
    """
    Draw the text

    :param rows: The rows, from get_step_rows
    :param footer: The lines of the footer, which are only used if the style has them
    :param style: The style
    :param QtCore.QSize size: The size of the picture
    :return: The picture, with its transparency
    """
    image = QtGui.QImage(size, QtGui.QImage.Format.Format_ARGB32_Premultiplied)
    has_background = style['background'] == 'color'
    image.fill(QtGui.QColor(style['background_color']) if has_background else QtCore.Qt.GlobalColor.transparent)
    if not rows:
        return image
    footer = [line for line in footer if line.strip()] if style['footer'] else []
    scale = min(size.width(), size.height()) / BASE_SIZE
    left, top = size.width() * style['margin_left'] / 100, size.height() * style['margin_top'] / 100
    area = QtCore.QRectF(left, top, max(1.0, size.width() * (100 - style['margin_right']) / 100 - left),
                         max(1.0, size.height() * (100 - style['margin_bottom']) / 100 - top))
    padding = style['band_padding'] * scale if style['band'] != 'none' else 0
    inner = area.adjusted(padding, padding, -padding, -padding)
    if inner.width() < 1 or inner.height() < 1:
        inner = area
    parts = _split_parts(rows)
    if is_placed(style) and (len(parts) > 1 or style['parts'] == 1):
        return _draw_free(image, parts, footer, style, scale)
    has_columns = style['parts_layout'] == 'columns' and len(parts) > 1
    # Between two parts there is also what is around their text
    gap = style['parts_gap'] / 100 * (inner.width() if has_columns else inner.height()) + padding * 2
    width = (inner.width() - gap * (len(parts) - 1)) / len(parts) if has_columns else inner.width()
    if width < 1:
        gap, width = 0, inner.width() / len(parts)
    shrink = 1.0
    while True:
        # The footer is in the last part
        parts_lines = [_set_out(part, footer if part is parts[-1] else [], style, scale, shrink, width)
                       for part in parts]
        widths = [max(metrics.horizontalAdvance(text) for text, _, metrics, _, _ in lines) for lines in parts_lines]
        heights = [sum(line[4] for line in lines) for lines in parts_lines]
        text_height = max(heights) if has_columns else sum(heights) + gap * (len(parts) - 1)
        fits = max(widths) <= width + 1 and text_height <= inner.height() + 1
        if fits or shrink <= MIN_SHRINK:
            break
        shrink = max(MIN_SHRINK, shrink * 0.94)
    y = {'top': inner.top(), 'middle': inner.top() + (inner.height() - text_height) / 2,
         'bottom': inner.bottom() - text_height}[style['valign']]
    if style['parts_layout'] == 'edges' and len(parts) > 1:
        y = inner.top()
        gap = max(0, inner.height() - sum(heights)) / (len(parts) - 1)
    # Where every part starts
    places = []
    for index, height in enumerate(heights):
        column = len(parts) - 1 - index if has_columns and is_right_to_left(parts[0][0][1]) else index
        places.append((inner.left() + (column * (width + gap) if has_columns else 0), y))
        y += 0 if has_columns else height + gap
    _paint(image, parts_lines, [(left, y, width) for left, y in places], style, scale, shrink, has_columns)
    return image


def _draw_free(image, parts, footer, style, scale):
    """
    Draw every part in the place which the user has drawn. All of them have the same size of the text.

    :param image: The picture
    :param parts: The rows of every part
    :param footer: The lines of the footer
    :param style: The style
    :param scale: The size of the picture compared to the one which the options are made for
    """
    padding = style['band_padding'] * scale if style['band'] != 'none' else 0
    areas = []
    # A text with fewer lines than parts only uses the first places
    for left, top, width, height in get_places(style)[:len(parts)]:
        area = QtCore.QRectF(image.width() * left / 100, image.height() * top / 100,
                             image.width() * width / 100, image.height() * height / 100)
        inner = area.adjusted(padding, padding, -padding, -padding)
        areas.append(inner if inner.width() >= 1 and inner.height() >= 1 else area)
    shrink = 1.0
    while True:
        parts_lines = [_set_out(part, footer if part is parts[-1] else [], style, scale, shrink, area.width())
                       for part, area in zip(parts, areas)]
        heights = [sum(line[4] for line in lines) for lines in parts_lines]
        fits = all(height <= area.height() + 1 and
                   max(metrics.horizontalAdvance(text) for text, _, metrics, _, _ in lines) <= area.width() + 1
                   for lines, area, height in zip(parts_lines, areas, heights))
        # A place can be much smaller than the whole picture, so the text can become smaller too
        if fits or shrink <= MIN_SHRINK / 2:
            break
        shrink = max(MIN_SHRINK / 2, shrink * 0.94)
    places = []
    for area, height in zip(areas, heights):
        y = {'top': area.top(), 'middle': area.top() + (area.height() - height) / 2,
             'bottom': area.bottom() - height}[style['valign']]
        places.append((area.left(), y, area.width()))
    _paint(image, parts_lines, places, style, scale, shrink, False)
    return image


def _paint(image, parts_lines, places, style, scale, shrink, has_columns):
    """
    Paint the lines, and what is around and behind them

    :param image: The picture
    :param parts_lines: The lines of every part, from _set_out
    :param places: The left, the top and the width of every part
    :param style: The style
    :param scale: The size of the picture compared to the one which the options are made for
    :param shrink: How much smaller the text is than the user wants
    :param has_columns: Are the parts side by side? Then they have the same band.
    """
    size = image.size()
    padding = style['band_padding'] * scale
    widths = [max(metrics.horizontalAdvance(text) for text, _, metrics, _, _ in lines) for lines in parts_lines]
    heights = [sum(line[4] for line in lines) for lines in parts_lines]
    painter = QtGui.QPainter(image)
    painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)

    def get_x(left, width, text_width):
        """Where something starts"""
        return left + {'left': 0, 'center': (width - text_width) / 2, 'right': width - text_width}[style['align']]

    if style['band'] != 'none':
        color = QtGui.QColor(style['band_color'])
        color.setAlphaF(style['band_opacity'] / 100)
        for index, (left, top, width) in enumerate(places):
            if style['band'] == 'text':
                band = QtCore.QRectF(get_x(left, width, widths[index]), top, widths[index], heights[index])
                radius = style['band_radius'] * scale
                path = QtGui.QPainterPath()
                path.addRoundedRect(band.adjusted(-padding, -padding, padding, padding), radius, radius)
                painter.fillPath(path, color)
            elif not has_columns or not index:
                # Columns have the same band
                band = QtCore.QRectF(0, top, size.width(), max(heights) if has_columns else heights[index])
                painter.fillRect(band.adjusted(0, -padding, 0, padding), color)
    paths = []
    for lines, (left, y, width) in zip(parts_lines, places):
        for text, font, metrics, color, height in lines:
            path = QtGui.QPainterPath()
            path.setFillRule(QtCore.Qt.FillRule.WindingFill)
            baseline = y + (height - metrics.height()) / 2 + metrics.ascent()
            path.addText(QtCore.QPointF(get_x(left, width, metrics.horizontalAdvance(text)), baseline), font, text)
            paths.append((path, color))
            y += height
    outline = style['outline'] * scale * shrink
    # The line is drawn half inside of the letters, where the letters cover it
    pen = QtGui.QPen(QtGui.QColor(style['outline_color']), outline * 2, QtCore.Qt.PenStyle.SolidLine,
                     QtCore.Qt.PenCapStyle.RoundCap, QtCore.Qt.PenJoinStyle.RoundJoin)
    if style['shadow'] and style['shadow_opacity']:
        color = QtGui.QColor(style['shadow_color'])
        # It is drawn as a whole, so that it is not darker where the outline and the letters overlap
        shadow = QtGui.QImage(size, QtGui.QImage.Format.Format_ARGB32_Premultiplied)
        shadow.fill(QtCore.Qt.GlobalColor.transparent)
        shadow_painter = QtGui.QPainter(shadow)
        shadow_painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        for path, _ in paths:
            shadow_painter.fillPath(path, color)
            if outline:
                shadow_painter.strokePath(path, QtGui.QPen(color, outline * 2, QtCore.Qt.PenStyle.SolidLine,
                                                           QtCore.Qt.PenCapStyle.RoundCap,
                                                           QtCore.Qt.PenJoinStyle.RoundJoin))
        shadow_painter.end()
        painter.setOpacity(style['shadow_opacity'] / 100)
        offset = style['shadow'] * scale * shrink
        painter.drawImage(QtCore.QPointF(offset, offset), shadow)
        painter.setOpacity(1)
    if outline:
        for path, _ in paths:
            painter.strokePath(path, pen)
    for path, color in paths:
        painter.fillPath(path, QtGui.QColor(color))
    painter.end()


def blend(old, new, part):
    """
    Go from a picture to another one

    :param old: The first picture
    :param new: The second picture, with the same size
    :param part: How much of the second one there is, from 0 to 1
    """
    if part >= 1 or old is None or old.size() != new.size():
        return new
    pictures = []
    for picture, opacity in ((old, 1 - part), (new, part)):
        image = QtGui.QImage(new.size(), QtGui.QImage.Format.Format_ARGB32_Premultiplied)
        image.fill(QtCore.Qt.GlobalColor.transparent)
        painter = QtGui.QPainter(image)
        painter.setOpacity(opacity)
        painter.drawImage(0, 0, picture)
        painter.end()
        pictures.append(image)
    # The sum of both, so that what is in both pictures, like the band, does not become lighter in the meantime
    image, other = pictures
    painter = QtGui.QPainter(image)
    painter.setCompositionMode(QtGui.QPainter.CompositionMode.CompositionMode_Plus)
    painter.drawImage(0, 0, other)
    painter.end()
    return image


def get_size(style):
    """
    Get the size of the picture
    """
    return QtCore.QSize(*(int(part) for part in style['resolution'].split('x')))
