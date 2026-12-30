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
The :mod:`~openlp.core.lib.slidelines` module shows the verses of a song a few lines at a time, and knows how much of a
verse has been shown.
"""
from openlp.core.display.render import get_start_tags, remove_html_and_strip, remove_tags
from openlp.core.lib.translation import split_translation
from openlp.core.lib.verseorder import PREVIEW_LINE, get_parts

# The setting is 0 when the whole verse is shown
MOST_LINES = 6


def get_lines_per_slide(settings, item_name):
    """
    Get how many lines of a verse are shown at once

    :param settings: The settings
    :param item_name: The name of the plugin of the item. Only songs are divided.
    :return: The number of lines, or 0 for the whole verse
    """
    lines = settings.value('themes/lines per slide') if settings and item_name == 'songs' else 0
    return min(lines, MOST_LINES) if isinstance(lines, int) and not isinstance(lines, bool) and lines > 0 else 0


def _has_words(line):
    """
    Is there something to see in this line?
    """
    return bool(remove_html_and_strip(remove_tags(line, can_remove_chords=True)))


def split_lines(text, lines_per_slide):
    """
    Divide the text of a slide into groups of lines. The formatting which goes on over more lines goes on in the next
    group too.

    :param text: The text with its formatting tags, and with the translation after every line
    :param lines_per_slide: How many lines there are in a group, or 0
    :return: The texts of the groups
    """
    if not lines_per_slide:
        return [text]
    # The first line of the next verse stays with the end of this one
    preview = ''.join(match.group(0) for match in PREVIEW_LINE.finditer(text))
    groups, group, count = [], [], 0
    for line in PREVIEW_LINE.sub('', text).split('\n'):
        # The groups take the place of the optional splits
        if line.strip() == '[---]':
            continue
        is_shown = _has_words(split_translation(line)[0])
        if is_shown and count == lines_per_slide:
            groups.append(group)
            group, count = [], 0
        if is_shown or count or line.strip():
            group.append(line)
        count += is_shown
    if len(groups) == 0:
        return [text.replace('\n[---]\n', '\n')]
    groups.append(group)
    result, start_tags = [], ''
    for group in groups:
        group_text, start_tags, _ = get_start_tags(start_tags + '\n'.join(group).rstrip('\n'))
        result.append(group_text)
    result[-1] += preview
    return result


def count_lines(page):
    """
    Count the lines of a page, without the translation and the first line of the next verse

    :param page: The text with its formatting tags
    """
    text = PREVIEW_LINE.sub('', split_translation(page)[0]).replace('<br>', '\n')
    return sum(map(_has_words, text.split('\n')))


def add_progress(slides, page_counts, display_slides, line_counts):
    """
    Tell every page which part of its verse it is, and how much of the verse has been seen when it is shown. A verse on
    only one page does not need it.

    :param slides: The slides of the service item
    :param page_counts: How many pages every slide has
    :param display_slides: The pages. They get the "part", the number of "parts" and the "progress" in percent.
    :param line_counts: How many lines every page has
    """
    for part in get_parts(slides):
        start = sum(page_counts[:part.start])
        end = start + sum(page_counts[part.start:part.start + part.count])
        total = sum(line_counts[start:end])
        if end - start < 2 or not total:
            continue
        for row in range(start, end):
            display_slides[row].update({'part': row - start + 1, 'parts': end - start,
                                        'progress': round(100 * sum(line_counts[start:row + 1]) / total)})
