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
The :mod:`~openlp.plugins.songs.lib.verseedit` module changes the text of a single verse of a stored song, leaving the
other verses untouched. It has no user interface, so that every editor (desktop or remote) can share the same rules.
"""
from openlp.core.display.render import remove_tags
from openlp.plugins.songs.lib import VerseType
from openlp.plugins.songs.lib.openlyricsxml import SongXML


class VerseConflictError(Exception):
    """
    The verse is no longer the one that was opened for editing.
    """


def get_verse_definition(verse_type, label):
    """
    Build the verse definition shown on the slides (e.g. "V1"), in the same way as the song's slides are generated.

    :param verse_type: The verse type, as stored in the database
    :param label: The verse label (number), as stored in the database
    """
    verse_index = None
    if len(verse_type) > 1:
        verse_index = VerseType.from_translated_string(verse_type)
        if verse_index is None:
            verse_index = VerseType.from_string(verse_type, None)
    if verse_index is None:
        verse_index = VerseType.from_tag(verse_type)
    return f'{VerseType.translated_tags[verse_index]}{label}'.upper()


def _get_lines(text):
    """
    Get the set of non-empty lines of the text, without tags and chords and ignoring the case
    """
    lines = remove_tags(text, can_remove_chords=True).splitlines()
    return {line.strip().lower() for line in lines if line.strip()}


def find_verse(lyrics, verse_definition, slide_text=''):
    """
    Find the verse that a slide was generated from.

    :param lyrics: The lyrics XML of the song
    :param verse_definition: The verse definition of the slide, e.g. "V1"
    :param slide_text: The text of the slide. Used when more verses share the same definition.
    :return: A tuple of the position of the verse in the song and its text, or None when there is no such verse
    """
    candidates = [(position, text) for position, (attributes, text) in enumerate(SongXML().get_verses(lyrics))
                  if get_verse_definition(attributes['type'], attributes['label']) == verse_definition.upper()]
    if not candidates:
        return None
    slide_lines = _get_lines(slide_text)
    # max() returns the first of the best matches
    return max(candidates, key=lambda candidate: len(slide_lines & _get_lines(candidate[1])))


def replace_verse_text(lyrics, position, old_text, new_text):
    """
    Replace the text of one verse.

    :param lyrics: The lyrics XML of the song
    :param position: The position of the verse in the song
    :param old_text: The text the user started from. If the song contains something else, somebody changed it meanwhile.
    :param new_text: The new text of the verse
    :raises VerseConflictError: The verse has been changed or removed since it was read
    :raises ValueError: The text contains characters which cannot be stored
    :return: The new lyrics XML
    """
    verses = SongXML().get_verses(lyrics)
    if position >= len(verses) or verses[position][1] != old_text:
        raise VerseConflictError()
    song_xml = SongXML()
    for index, (attributes, text) in enumerate(verses):
        song_xml.add_verse_to_lyrics(attributes['type'], attributes['label'],
                                     new_text if index == position else text, attributes.get('lang'))
    return str(song_xml.extract_xml(), 'utf-8')
