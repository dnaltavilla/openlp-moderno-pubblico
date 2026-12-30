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
Test showing a verse a few lines at a time
"""
import pytest

from openlp.core.lib.slidelines import MOST_LINES, add_progress, count_lines, get_lines_per_slide, split_lines


@pytest.mark.parametrize('value, name, lines', [(0, 'songs', 0), (2, 'songs', 2), (2, 'bibles', 0), (2, None, 0),
                                                (99, 'songs', MOST_LINES), (-1, 'songs', 0)])
def test_lines_per_slide(settings, value, name, lines):
    """Only songs are divided, and wrong values do nothing"""
    settings.setValue('themes/lines per slide', value)
    assert get_lines_per_slide(settings, name) == lines


@pytest.mark.parametrize('text, lines, groups', [
    ('a\nb\nc\nd', 0, ['a\nb\nc\nd']), ('a\nb\nc\nd', 2, ['a\nb', 'c\nd']), ('a\nb\nc', 2, ['a\nb', 'c']),
    ('a\nb', 2, ['a\nb']), ('a\nb\n[---]\nc\nd', 3, ['a\nb\nc', 'd']), ('a\n\nb\nc', 2, ['a\n\nb', 'c'])])
def test_split(settings, text, lines, groups):
    """Empty lines do not count, and the optional splits are replaced"""
    assert split_lines(text, lines) == groups


def test_split_keeps_formatting(settings):
    """What is formatted goes on in the next group"""
    groups = split_lines('{it}a\nb{/it}', 1)
    assert groups[0].startswith('{it}a') and groups[0].endswith('{/it}')
    assert groups[1].startswith('{it}b') and groups[1].endswith('{/it}')


def test_progress(settings):
    """Two lines of four are the half, and a verse on one page has no progress"""
    slides = [{'verse': 'V1', 'text': 'a'}, {'verse': 'C1', 'text': 'b'}]
    pages = [{}, {}, {}]
    add_progress(slides, [2, 1], pages, [count_lines('a<br>b'), count_lines('c<br>d'), 1])
    assert pages == [{'part': 1, 'parts': 2, 'progress': 50}, {'part': 2, 'parts': 2, 'progress': 100}, {}]
