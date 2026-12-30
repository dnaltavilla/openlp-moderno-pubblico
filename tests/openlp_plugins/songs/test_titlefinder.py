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
"""
Test the search for the songs of a written line
"""
from unittest.mock import MagicMock, patch

import pytest

from openlp.plugins.songs.lib.titlefinder import TitleFinder, compare_titles, get_title_words


@pytest.mark.parametrize('text, words', [
    ('1. Mai solo', 'mai solo'),
    ('Canto n. 12: Mai pi\u00f9 solo (45)', 'mai piu solo'), ('10:30 Inno Alleluia', 'alleluia'),
    ('Canto', 'canto'), ('77', '77'), ('3. Mai solo - Sol', 'mai solo'), ('Mai solo (Re-)', 'mai solo'),
    ('Mai solo (45 inn.)', 'mai solo'), ('Mai solo / F#m', 'mai solo'), ('Vado da solo', 'vado da solo')])
def test_get_title_words(text, words):
    """What stands before a title is left out, unless there is nothing else"""
    assert ' '.join(get_title_words(text)) == words


def test_compare_titles():
    """Wrong letters and other words after the title count little, and other songs are far away"""
    line = get_title_words
    assert compare_titles(line('Mai solo'), line('mai solo!')) == 1
    assert compare_titles(line('Ma1 pi\u00f9 so1o'), line('Mai pi\u00f9 solo')) > 0.75
    assert compare_titles(line('Mai pi\u00f9 solo (Rossi)'), line('Mai pi\u00f9 solo')) > 0.75
    assert compare_titles(line('Mai pi\u00f9 solo'), line('Dolce vento')) < 0.5


def test_find_written():
    """The number of the song book helps, and the first words are enough"""
    def make(number, title, lyrics, entry=None):
        """Make a song"""
        song = MagicMock(id=number, title=title, alternate_title='', search_lyrics=lyrics, temporary=False, authors=[],
                         songbook_entries=[MagicMock(entry=entry)] if entry else [], version_group=None)
        return song
    songs = {1: make(1, 'Grande gioia', 'una gioia che non passa', '12'), 2: make(2, 'Grande pace', 'la pace mia'),
             3: make(3, 'Il vento', 'dolce vento soffia su di me')}
    media_item = MagicMock()
    media_item.plugin.manager.get_all_objects.return_value = list(songs.values())
    media_item.plugin.manager.get_object.side_effect = lambda _, number: songs[number]
    finder = TitleFinder(media_item)
    with patch('openlp.plugins.songs.lib.titlefinder.VersionGroups') as groups:
        groups.return_value.hidden_songs = set()
        groups.return_value.get_default_id.side_effect = lambda song: song.id
        assert finder.prepare()
    assert [one.item_id for one in finder.find_written('12 Grande')][0] == 1
    assert finder.find_written('Grande pace')[0].confidence == 1
    assert [one.item_id for one in finder.find_written('Dolce vento soffia su di me')] == [3]
    assert finder.find_written('Una riga qualunque') == []
    assert finder.find_written('Inoltrato da Gina') == finder.find_written('Vengo io') == []
