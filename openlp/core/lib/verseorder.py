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
Change the order of the verses of a service item, without changing the song it comes from. The slides are put together
again from the ones which are already there, so that the song does not have to be rendered again.
"""
import copy
import re
from dataclasses import dataclass
from difflib import SequenceMatcher

# The first line of the next verse, which the songs can show at the end of a slide
PREVIEW_LINE = re.compile(r'\n?\{preview\}(.*?)\{/preview\}', re.DOTALL)


@dataclass
class VersePart:
    """
    A verse at its place in the song. It can have more than one slide.
    """
    verse: str
    # The position of its first slide, and how many slides there are
    start: int
    count: int


def _is_fixed(slide):
    """
    The title slide is not a verse, it always stays at the beginning
    """
    return 'songs_first_slide_type' in (slide.get('metadata') or {})


def _get_plain_text(slide):
    """
    The text of a slide without the first line of the next one
    """
    return PREVIEW_LINE.sub('', slide['text'])


def get_parts(slides):
    """
    Split the slides into the verses they belong to. A verse which is sung twice in a row makes two parts.

    :param slides: The slides of the service item
    :return: A list of VersePart objects
    """
    parts = []
    for index, slide in enumerate(slides):
        if _is_fixed(slide):
            continue
        part = parts[-1] if parts else None
        if part and part.verse == slide['verse'] and _get_plain_text(slides[part.start]) != _get_plain_text(slide):
            part.count += 1
        else:
            parts.append(VersePart(slide['verse'], index, 1))
    return parts


def has_verse_order(item):
    """
    Does the item have verses which can be ordered, like the ones of a song?

    :param item: The service item, or None
    """
    if not item or not item.is_text() or not item.edit_id:
        return False
    parts = get_parts(item.slides)
    return bool(parts) and not any(part.verse.isdigit() for part in parts)


def get_part_at(item, row):
    """
    Find the part a row of the slide controller belongs to

    :param item: The service item
    :param row: The row
    :return: The index of the part and the position of the row in it, or (None, 0) for the title slide
    """
    page_counts = item.page_counts
    for index, part in enumerate(get_parts(item.slides)):
        start = sum(page_counts[:part.start])
        count = sum(page_counts[part.start:part.start + part.count])
        if start <= row < start + count:
            return index, row - start
    return None, 0


def get_first_row(item, part_index):
    """
    Find the first row of a part in the slide controller

    :param item: The service item
    :param part_index: The index of the part
    """
    return sum(item.page_counts[:get_parts(item.slides)[part_index].start])


def get_replacement(item, part_index, offset, remaining):
    """
    Find out what to show when the verse which is shown is removed: the same verse if it is sung again next to it, so
    that the audience sees no change, otherwise the verse which comes next, or the last one.

    :param item: The service item in its old order
    :param part_index: The index of the part which is removed
    :param offset: The slide of that part which is shown
    :param remaining: The indexes of the old parts which are still there. New parts are None.
    :return: The index of the old part, or None, and the slide of that part
    """
    parts = get_parts(item.slides)
    remaining = [index for index in remaining if index is not None]
    for index in (part_index + 1, part_index - 1):
        if index in remaining and parts[index].verse == parts[part_index].verse:
            return index, min(offset, parts[index].count - 1)
    following = [index for index in remaining if index > part_index]
    if following:
        return min(following), 0
    return (max(remaining), 0) if remaining else (None, 0)


def get_same_row(old_item, new_item, row):
    """
    Find a row again, after the slides have been split in another way

    :param old_item: The item the row belongs to
    :param new_item: The new version of the item
    :param row: The row
    """
    if old_item and old_item.is_text() and new_item.is_text() and len(old_item.slides) == len(new_item.slides):
        old_start = new_start = 0
        for old_count, new_count in zip(old_item.shown_page_counts, new_item.page_counts):
            if row < old_start + old_count:
                return new_start + (row - old_start) * new_count // old_count
            old_start, new_start = old_start + old_count, new_start + new_count
    return row


def match_sources(old_verses, new_verses, current=None):
    """
    Find out which parts of the new order are the ones of the old order

    :param old_verses: The old order, e.g. ['V1', 'C1']
    :param new_verses: The new order
    :param current: The index of the old part which is shown. It is matched with any part with the same verse.
    :return: A list with a tuple for every new part: the verse, and the index of the old part or None
    """
    sources = [None] * len(new_verses)
    for block in SequenceMatcher(None, old_verses, new_verses, autojunk=False).get_matching_blocks():
        for offset in range(block.size):
            sources[block.b + offset] = block.a + offset
    if current is not None and current not in sources and old_verses[current] in new_verses:
        sources[new_verses.index(old_verses[current])] = current
    return list(zip(new_verses, sources))


def _update_preview_lines(slides):
    """
    Show the first line of the verse which comes next now

    :param slides: The slides in the new order
    """
    result = []
    for index, slide in enumerate(slides):
        if PREVIEW_LINE.search(slide['text']):
            next_text = _get_plain_text(slides[index + 1]) if index + 1 < len(slides) else ''
            lines = next_text.replace('{uc}', '').replace('{/uc}', '').strip().splitlines()
            line = '\n{preview}' + lines[0] + '{/preview}' if lines else ''
            slide = {**slide, 'text': PREVIEW_LINE.sub(lambda match: line, slide['text'])}
        result.append(slide)
    return result


def change_order(item, order):
    """
    Put the verses of an item in another order

    :param item: The service item, which is changed. The lists of slides are replaced and not changed, so that copies of
        the item are left alone.
    :param order: A list with a tuple for every part: the verse, and the index of the part to take it from or None. A
        verse without a part is taken from the other parts, or from the verses of the song which are not used.
    :return: False when none of the verses exists. Nothing is changed in this case.
    """
    parts = get_parts(item.slides)
    first_parts = {}
    for part in parts:
        first_parts.setdefault(part.verse, part)
    # The old position of every slide, or None for the ones which were not in the item
    slides = [(index, slide) for index, slide in enumerate(item.slides) if _is_fixed(slide)]
    fixed_count = len(slides)
    verses = []
    for verse, source in order:
        part = parts[source] if source is not None else first_parts.get(verse)
        if part:
            slides.extend((index, item.slides[index]) for index in range(part.start, part.start + part.count))
        elif verse in item.available_verses:
            slides.extend((None, slide) for slide in item.available_verses[verse])
        else:
            continue
        verses.append(verse)
    if len(slides) == fixed_count:
        return False
    # Keep the verses which are not used any more, so that they can be added again
    for part in parts:
        item.available_verses = {part.verse: item.slides[part.start:part.start + part.count], **item.available_verses}
    old_slides, positions = item.slides, [index for index, _ in slides]
    item.slides = _update_preview_lines([slide for _, slide in slides])
    can_reuse = None not in positions and all(
        slide is old_slides[index] for index, slide in zip(positions, item.slides))
    item.reorder_rendered_slides(positions if can_reuse else None)
    item.verse_order = verses
    return True


def copy_with_order(item, order):
    """
    Make a copy of an item with the verses in another order

    :param item: The service item
    :param order: The new order, as in change_order
    :return: The new item, or None when none of the verses exists
    """
    new_item = copy.copy(item)
    return new_item if change_order(new_item, order) else None
