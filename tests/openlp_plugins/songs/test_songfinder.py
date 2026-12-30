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
Test finding songs from their words
"""
from openlp.plugins.songs.lib.songfinder import LyricsIndex

SONGS = {
    1: 'Quanto sei grande quanto sei grande signore della terra voglio cantare la tua lode',
    2: 'Santo santo santo il signore della terra i cieli sono pieni della tua gloria',
    3: 'Amazing grace how sweet the sound that saved a wretch like me',
    4: 'Perché tu sei il mio pastore nulla mi mancherà'}


def find(text):
    """The ids which are found"""
    return [song_id for song_id, _ in LyricsIndex(SONGS).find(text)]


def test_find():
    """Test finding a song, also with errors of the recognition and in the middle"""
    assert find('voglio cantare la tua lode')[0] == 1
    assert find('sono pieni della sua gloria')[0] == 2
    assert find('how sweet the sound that saved a rich like me')[0] == 3
    assert find('perche tu sei il mio pastore')[0] == 4


def test_not_found():
    """Test speech which is not a song"""
    assert find('buongiorno a tutti oggi siamo in tre') == []
    assert find('signore della') == []
    assert find('') == []
    assert LyricsIndex({}).find('una due tre quattro') == []


def test_same_words():
    """Test that songs with the same words have the same score"""
    results = LyricsIndex({**SONGS, 5: SONGS[3]}).find('amazing grace how sweet the sound')
    assert {song_id for song_id, _ in results} == {3, 5}
    assert results[0][1] == results[1][1]
