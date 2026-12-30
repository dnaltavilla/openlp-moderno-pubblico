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
Test the history of the songs
"""
import sqlite3
from unittest.mock import MagicMock, patch

import pytest

from openlp.core.db.manager import DBManager
from openlp.plugins.songs.forms.songhistoryform import ONLY_NOW, ONLY_THEN, SongHistoryForm, compare
from openlp.plugins.songs.lib import clean_song, songhistory, upgrade
from openlp.plugins.songs.lib.db import Author, Song, init_schema
from openlp.plugins.songs.lib.openlyricsxml import SongXML
from openlp.plugins.songs.lib.songhistory import SongHistory
from openlp.plugins.songs.lib.songstore import save_song, song_to_dict


@pytest.fixture
def manager(settings, tmp_path):
    """The songs database in a folder of its own"""
    with patch('openlp.core.common.applocation.AppLocation.get_section_data_path', return_value=tmp_path):
        manager = DBManager('songs', init_schema, upgrade_mod=upgrade)
        yield manager
        manager.finalise()
        manager.session.close()


@pytest.fixture
def history(manager, tmp_path):
    """Its history"""
    return SongHistory(manager, tmp_path)


def get_lyrics(text):
    """One verse"""
    xml = SongXML()
    xml.add_verse_to_lyrics('v', '1', text)
    return str(xml.extract_xml(), 'utf-8')


def make_song(manager, text='First'):
    """Save a song"""
    song = Song(title='Song', lyrics=get_lyrics(text), search_title='', search_lyrics='', verse_order='v1')
    song.add_author(Author(display_name='Ann', first_name='', last_name='Ann'))
    clean_song(manager, song)
    assert manager.save_object(song)
    return song


def get_texts(history, song):
    """The words of every earlier text"""
    return [SongXML().get_verses(entry.data['lyrics'])[0][1] for entry in history.get_entries(song)]


def test_every_change_is_kept(manager, history):
    """
    Test that the text before a change is kept, no matter who changes it, and only when there is a change
    """
    # GIVEN: A new song, which has no history
    song = make_song(manager)
    assert history.get_entries(song) == []

    # WHEN: It is changed directly, by the remote, without a change, and in something which is not text
    song.lyrics = get_lyrics('Second')
    assert manager.save_object(song)
    data = song_to_dict(song)
    data['verses'][0]['text'] = 'Third'
    save_song(manager, data, song.id)
    assert manager.save_object(song)
    song.is_favourite = True
    assert manager.save_object(song)

    # THEN: Both earlier texts are there, the last one first
    assert get_texts(history, song) == ['Second', 'First']


def test_restore(manager, history, registry):
    """
    Test that an earlier text comes back, and that this can be undone too
    """
    song = make_song(manager)
    song.lyrics, song.title = get_lyrics('Second'), 'Other'
    manager.save_object(song)
    changed = MagicMock()
    registry.register_function('song_changed', changed)

    assert history.restore(song, history.get_entries(song)[0])

    assert song.title == 'Song' and SongXML().get_verses(song.lyrics)[0][1] == 'First'
    assert 'first' in song.search_lyrics and song.search_title.startswith('song')
    assert get_texts(history, song) == ['Second', 'First']
    changed.assert_called_once_with(song.id)


def test_a_change_which_is_not_saved(manager, history):
    """
    Test that nothing is kept when the database does not save the song
    """
    song = make_song(manager)
    song.lyrics = get_lyrics('Second')
    manager.session.flush()
    manager.session.rollback()
    assert manager.save_object(song)
    assert history.get_entries(song) == []


def test_history_never_prevents_saving(manager, history):
    """
    Test that a song is saved even if its history can not be written
    """
    song = make_song(manager)
    with patch.object(songhistory.sqlite3, 'connect', side_effect=sqlite3.OperationalError):
        song.lyrics = get_lyrics('Second')
        assert manager.save_object(song)
    assert 'Second' in song.lyrics


def test_limit(manager, history):
    """
    Test that a song does not keep more than some texts
    """
    song = make_song(manager)
    with patch.object(songhistory, 'MAX_ENTRIES', 3):
        for number in range(6):
            song.lyrics = get_lyrics(f'Text {number}')
            manager.save_object(song)
    assert get_texts(history, song) == ['Text 4', 'Text 3', 'Text 2']


def test_compare():
    """
    Test that the differences are shown, and that nothing in a song is taken for HTML
    """
    html = compare(['Same', 'Then <b>'], ['Same', 'Now'])
    assert f'{ONLY_THEN}">Then &lt;b&gt;' in html and f'{ONLY_NOW}">Now' in html and '<span style="">Same' in html


def test_form(manager, history):
    """
    Test the window: it compares, and restores the selected text
    """
    song = make_song(manager)
    form = SongHistoryForm(None, manager, history, song)
    assert not form.restore_button.isEnabled() and form.list_widget.count() == 0
    song.lyrics = get_lyrics('Second')
    manager.save_object(song)
    form.load_entries()
    assert form.list_widget.count() == 1 and 'First' in form.text_view.toPlainText()
    form.restore_button.click()
    assert SongXML().get_verses(song.lyrics)[0][1] == 'First'
    assert form.list_widget.count() == 2 and 'Second' in form.text_view.toPlainText()
