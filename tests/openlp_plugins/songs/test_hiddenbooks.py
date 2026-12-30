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
Test the song books which the user does not want to see
"""
from unittest.mock import patch

import pytest

from openlp.core.db.manager import DBManager
from openlp.plugins.songs.lib import upgrade
from openlp.plugins.songs.lib.db import Song, SongBook, init_schema
from openlp.plugins.songs.lib.hiddenbooks import get_hidden_books, get_hidden_songs, set_book_hidden


@pytest.fixture
def manager(settings, tmp_path):
    """The songs database in a folder of its own, with two song books"""
    with patch('openlp.core.common.applocation.AppLocation.get_section_data_path', return_value=tmp_path):
        manager = DBManager('songs', init_schema, upgrade_mod=upgrade)
        for name in ('Red', 'Blue'):
            manager.save_object(SongBook(name=name, publisher=''))
        yield manager
        manager.finalise()
        manager.session.close()


def add_song(manager, *names):
    """Save a song which is in these song books"""
    song = Song(title='Song', lyrics='', search_title='', search_lyrics='')
    for name in names:
        song.add_songbook_entry(manager.get_object_filtered(SongBook, SongBook.name == name), '1')
    manager.save_object(song)
    return song.id


def test_hidden_songs(manager):
    """Only the songs without any other song book are hidden"""
    red = manager.get_object_filtered(SongBook, SongBook.name == 'Red').id
    only_red, both, none = add_song(manager, 'Red'), add_song(manager, 'Red', 'Blue'), add_song(manager)
    assert get_hidden_songs(manager) == set()
    set_book_hidden(manager, red, True)
    assert get_hidden_books(manager) == {red} and get_hidden_songs(manager) == {only_red}
    assert both != none
    set_book_hidden(manager, red, False)
    assert get_hidden_books(manager) == set() and get_hidden_songs(manager) == set()


def test_deleted_book(manager):
    """The next song book may get the same id, and is not hidden"""
    blue = manager.get_object_filtered(SongBook, SongBook.name == 'Blue').id
    set_book_hidden(manager, blue, True)
    manager.delete_object(SongBook, blue)
    assert get_hidden_books(manager) == set()
