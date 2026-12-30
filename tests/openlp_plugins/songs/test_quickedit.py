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
This module tests editing the live verse against a real song database, from the media item to the lyrics.
"""
from unittest.mock import MagicMock, patch

import pytest
from sqlalchemy.exc import OperationalError

from openlp.core.common.registry import Registry
from openlp.core.common.settings import Settings
from openlp.core.db.manager import DBManager
from openlp.plugins.songs.lib import clean_song
from openlp.plugins.songs.lib.db import Song, init_schema
from openlp.plugins.songs.lib.mediaitem import SongMediaItem
from openlp.plugins.songs.lib.openlyricsxml import SongXML

MEDIA_ITEM = 'openlp.plugins.songs.lib.mediaitem'


@pytest.fixture()
def media_item(registry: Registry, settings: Settings, temp_folder: str):
    """A song media item with one song in a real database"""
    for name in ('service_list', 'main_window', 'media_controller'):
        registry.register(name, MagicMock())
    manager = DBManager('songs', init_schema, db_file_path=f'{temp_folder}/songs.sqlite')
    song_xml = SongXML()
    song_xml.add_verse_to_lyrics('v', '1', 'Prima strofa')
    song_xml.add_verse_to_lyrics('c', '1', 'Il coro')
    song = Song(title='Canto', lyrics=str(song_xml.extract_xml(), 'utf-8'), verse_order='v1 c1 v1', search_title='',
                search_lyrics='')
    clean_song(manager, song)
    manager.save_object(song)
    with patch('openlp.core.lib.mediamanageritem.MediaManagerItem._setup'):
        item = SongMediaItem(None, MagicMock(manager=manager))
    item.remote_triggered = None
    item.edit_song_form = MagicMock(**{'are_tags_valid.return_value': True, 'is_editing.return_value': False})
    item.build_service_item = MagicMock(side_effect=lambda remote: (item.remote_song, item.remote_triggered))
    item.test_song_id = song.id
    yield item
    manager.session.close()
    manager.session.get_bind().dispose()


def get_texts(media_item):
    """The text of the verses, as they are in the database"""
    manager = media_item.plugin.manager
    manager.session.expire_all()
    return [text for _, text in SongXML().get_verses(manager.get_object(Song, media_item.test_song_id).lyrics)]


def test_on_quick_edit(media_item: SongMediaItem):
    """Test that saving changes the verse in the database and builds the new service item"""
    song_changed = MagicMock()
    Registry().register_function('song_changed', song_changed)

    # WHEN: The first verse is edited
    text, save = media_item.on_quick_edit(media_item.test_song_id, 'V1', 'Prima strofa')
    assert text == 'Prima strofa'
    assert get_texts(media_item) == ['Prima strofa', 'Il coro']
    result = save('Strofa nuova')

    # THEN: Only that verse has changed, it can be searched, and the service item is built from that song
    assert get_texts(media_item) == ['Strofa nuova', 'Il coro']
    song = media_item.plugin.manager.get_object(Song, media_item.test_song_id)
    assert song.search_lyrics == 'strofa nuova il coro'
    assert song.verse_order == 'v1 c1 v1'
    assert result == (None, (media_item.test_song_id, True))
    assert (media_item.remote_song, media_item.remote_triggered) == (-1, None)
    song_changed.assert_called_once_with(media_item.test_song_id)


@pytest.mark.parametrize('text, message', [('  \n', 'type some text'), ('[H7x]Canto', 'invalid chord')])
def test_on_quick_edit_invalid(text: str, message: str, media_item: SongMediaItem, settings: Settings):
    """Test that a text which cannot be shown is not saved"""
    settings.setValue('songs/enable chords', True)
    _, save = media_item.on_quick_edit(media_item.test_song_id, 'V1', 'Prima strofa')
    error, item = save(text)
    assert message in error
    assert item is None
    assert get_texts(media_item) == ['Prima strofa', 'Il coro']


@pytest.mark.parametrize('song_id, verse_definition', [(999, 'V1'), (0, 'V1'), (None, 'V1'), (1, '1')])
@patch(f'{MEDIA_ITEM}.critical_error_message_box')
def test_on_quick_edit_unknown(mocked_message_box: MagicMock, song_id: int, verse_definition: str,
                               media_item: SongMediaItem):
    """Test that a missing song, or a slide which is not a verse, is reported"""
    assert media_item.on_quick_edit(song_id, verse_definition, '') is None
    mocked_message_box.assert_called_once()


def test_on_quick_edit_open_in_editor(media_item: SongMediaItem):
    """Test that a song cannot be changed in two windows at the same time"""
    media_item.edit_song_form.is_editing.return_value = True
    assert media_item.on_quick_edit(media_item.test_song_id, 'V1', 'Prima strofa') is None
    media_item.edit_song_form.bring_to_front.assert_called_once_with()


def test_save_verse_conflict(media_item: SongMediaItem):
    """Test that a change made by somebody else is not overwritten"""
    error = media_item._save_verse(media_item.test_song_id, 0, 'An older text', 'Mine')
    assert 'somebody else' in error
    assert get_texts(media_item) == ['Prima strofa', 'Il coro']


def test_save_verse_invalid_tags(media_item: SongMediaItem):
    """Test that a verse with misplaced tags is not saved"""
    media_item.edit_song_form.are_tags_valid.return_value = False
    assert 'tags' in media_item._save_verse(media_item.test_song_id, 0, 'Prima strofa', '{st}Mine')
    assert get_texts(media_item) == ['Prima strofa', 'Il coro']


@pytest.mark.parametrize('failure', [{'return_value': False}, {'side_effect': OperationalError('', {}, Exception())}])
def test_save_verse_database_error(failure: dict, media_item: SongMediaItem):
    """Test that a database error is reported, and that the unsaved text does not stay in the song"""
    with patch.object(media_item.plugin.manager, 'save_object', **failure):
        assert 'could not be saved' in media_item._save_verse(media_item.test_song_id, 0, 'Prima strofa', 'Mine')
    media_item.plugin.manager.session.commit()
    assert get_texts(media_item) == ['Prima strofa', 'Il coro']


def test_song_without_author(media_item: SongMediaItem):
    """A song is saved without an author, and nothing is made up for it"""
    song = media_item.plugin.manager.get_object(Song, media_item.test_song_id)
    song.init_on_load(True)
    assert song.authors == []
    assert song.song_detail == 'Canto'
    assert media_item.search_entire('Canto') == [song]


def test_song_without_author_in_service(media_item: SongMediaItem):
    """A song without an author is recognised when a service is loaded, so that it is not added twice"""
    song = media_item.plugin.manager.get_object(Song, media_item.test_song_id)
    assert media_item._authors_match(song, '') is True
    assert media_item._authors_match(song, 'John Newton') is False


def test_unsaved_songs_have_their_own_title(media_item: SongMediaItem):
    """Songs which are not in the database yet, for example copies, do not get the text of each other"""
    songs = [Song(title=title, lyrics='') for title in ('Uno', 'Due')]
    for song in songs:
        song.init_on_load()
    assert [song.song_detail for song in songs] == ['Uno', 'Due']
