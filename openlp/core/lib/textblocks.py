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
The :mod:`~openlp.core.lib.textblocks` module divides a long text in parts, which are shown in different places of the
same picture: for example a part at the top and the other one at the bottom.

The screen and the text for the livestream use the same rules, each one with its own settings.
"""
import unicodedata

# At the top and at the bottom, one below the other, side by side
LAYOUTS = ['edges', 'close', 'columns']
MOST_PARTS = 4


def share_parts(count, parts, first=0):
    """
    Divide some lines. The first parts are the longer ones. display.js does the same.

    :param count: How many lines there are
    :param parts: How many parts
    :param first: How many lines are in the first part, or 0 when they are all the same
    :return: A list with the first line of every part and the one after its last line
    """
    result, start = [], 0
    for index in range(min(parts, count)):
        left = min(parts, count) - index
        # Nobody gets nothing
        size = min(first, count - left + 1) if first and not index and left > 1 else -((start - count) // left)
        result.append((start, start + size))
        start += size
    return result


def is_right_to_left(text):
    """
    Is this text written from the right to the left, like Arabic and Hebrew?

    :param text: The text
    """
    return next((direction != 'L' for direction in map(unicodedata.bidirectional, text)
                 if direction in ('L', 'R', 'AL')), False)


def get_screen_blocks(settings):
    """
    Get how the text is divided on the screen

    :param settings: The settings
    :return: The options for the display, or None when it is not divided
    """
    parts = settings.value('themes/text parts') if settings else 1
    if not isinstance(parts, int) or parts < 2:
        return None
    layout = settings.value('themes/text parts layout')
    return {'parts': min(parts, MOST_PARTS), 'from': settings.value('themes/text parts from'),
            'first': settings.value('themes/text parts first'), 'gap': settings.value('themes/text parts gap'),
            'layout': layout if layout in LAYOUTS else LAYOUTS[0]}
