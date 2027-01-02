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
"""
Test the search of the web remote
"""
from unittest.mock import MagicMock, patch

import pytest

from openlp.core.common.enum import SongSearch
from openlp.core.db.manager import DBManager
from openlp.plugins.songs.lib import clean_song, quicksearch, upgrade
from openlp.plugins.songs.lib.db import Author, Song, SongBook, init_schema
from openlp.plugins.songs.lib.mediaitem import SongMediaItem
from openlp.plugins.songs.lib.openlyricsxml import SongXML
from openlp.plugins.songs.lib.quicksearch import find_songs, fold


@pytest.fixture
def manager(settings, tmp_path):
    """A few songs"""
    quicksearch._folded.clear()
    with patch('openlp.core.common.applocation.AppLocation.get_section_data_path', return_value=tmp_path):
        manager = DBManager('songs', init_schema, upgrade_mod=upgrade)
        for title, author, number, words in (
                ('Gesù è la via', 'Anna Rossi', '12', 'Cammino con te\nogni giorno'),
                ('Canto del mattino', 'Bruno', '120', '{st}Sorge{/st} il sole\nGesù ci chiama'),
                ("Dov'è l'amore", 'Bruno', '7', 'Là dove il mattino\nnasce')):
            xml = SongXML()
            xml.add_verse_to_lyrics('v', '1', words)
            song = Song(title=title, lyrics=str(xml.extract_xml(), 'utf-8'), search_title='', search_lyrics='',
                        verse_order='v1', is_favourite=title.startswith('Dov'))
            song.add_author(manager.get_object_filtered(Author, Author.display_name == author) or
                            Author(display_name=author, first_name='', last_name=author))
            song.add_songbook_entry(manager.get_object_filtered(SongBook, SongBook.name == 'Libro') or
                                    SongBook(name='Libro', publisher=''), number)
            clean_song(manager, song)
            manager.save_object(song)
        yield manager
        manager.finalise()
        manager.session.close()


@pytest.mark.parametrize('text, titles', [
    # The accents do not matter, and the title is more important than the words
    ('gesu', ['Gesù è la via', 'Canto del mattino']),
    ('MATTINO', ['Canto del mattino', "Dov'è l'amore"]),
    # The number in the book, exactly
    ('12', ['Gesù è la via', 'Canto del mattino']),
    # Any order, and the author too
    ('via gesu', ['Gesù è la via']),
    ('rossi giorno', ['Gesù è la via']),
    # With and without the apostrophe
    ("l'amore", ["Dov'è l'amore"]),
    ('lamore', ["Dov'è l'amore"]),
    # Words with a new line between them
    ('te ogni', ['Gesù è la via']),
    # A typing error
    ('matino', ['Canto del mattino']),
    ('zzzz', []),
    # Signs only are like nothing: the favourites come first
    ('', ["Dov'è l'amore", 'Canto del mattino', 'Gesù è la via']),
    ('?!', ["Dov'è l'amore", 'Canto del mattino', 'Gesù è la via']),
    ('%', ["Dov'è l'amore", 'Canto del mattino', 'Gesù è la via'])])
def test_find_songs(text, titles, manager):
    """The best one comes first"""
    assert [song['title'] for song in find_songs(manager, text, 10)] == titles


def test_line(manager):
    """The line tells why the song was found, without the formatting"""
    assert find_songs(manager, 'gesu', 10)[1]['line'] == 'Gesù ci chiama'
    song = find_songs(manager, 'canto', 10)[0]
    assert song['line'] == 'Sorge il sole' and song['authors'] == ['Bruno'] and song['numbers'] == ['Libro #120']


def test_changed_song(manager):
    """A song which was changed is found with its new words only, and one which was deleted is not found"""
    assert len(find_songs(manager, 'cammino', 10)) == 1
    song = manager.get_object_filtered(Song, Song.title == 'Gesù è la via')
    song.title = 'Pace'
    clean_song(manager, song)
    manager.save_object(song)
    assert [one['title'] for one in find_songs(manager, 'pace', 10)] == ['Pace']
    assert 'Pace' not in [one['title'] for one in find_songs(manager, 'via', 10)]
    manager.delete_object(Song, song.id)
    assert find_songs(manager, 'cammino', 10) == []


def test_limit(manager):
    """There are never too many"""
    assert len(find_songs(manager, '', 2)) == 2


def test_fold():
    """Comparable texts"""
    assert fold("  Perché, l'AMORE! ") == 'perche lamore'
    assert fold(None) == ''


@pytest.mark.parametrize('text, titles', [('20', []), ('2', []), ('libro 7', ["Dov'è l'amore"]), ('99', [])])
def test_find_number(text, titles, manager):
    """The end of a number is not the number of a song, and there is no similar number"""
    assert [song['title'] for song in find_songs(manager, text, 10)] == titles


@pytest.mark.parametrize('text, is_found', [
    ('443', True), ('innario 443', True), ('443 innario', True), ('44', False), ('43', False), ('43 innario', False),
    ('innario 44', False), ('8443', False), ('iddoc', False), ('tonalità', True), ('150', True), ('agnel', True)])
def test_is_really_found(text, is_found, manager):
    """The digits of an address and a part of a number do not find a song"""
    song = manager.get_object_filtered(Song, Song.title == 'Gesù è la via')
    song.search_title, song.search_lyrics = 'guarda all agnel di dio@', 'come nel salmo 150'
    song.comments = 'Tonalità: SOL\nhttps://innari.it/innari/?iddoc=8443'
    song.songbook_entries[0].entry, song.songbook_entries[0].songbook.name = '443', 'Innario'
    assert quicksearch.is_really_found(song, text) is is_found
    # Otherwise closing the database waits for the changes
    manager.session.rollback()


@pytest.mark.parametrize('text, found', [
    # A letter too much, one too few, a wrong one, two which are exchanged
    ('grazzia infinita', [1]), ('graza infinita', [1]), ('grasia infinita', [1]), ('garzia infinita', [1]),
    # The last word is not finished yet, and the order does not matter
    ('grazia infin', [1]), ('infinita grazia', [1]), ('misereb', [1]),
    # In the words of the song, near to each other
    ('dolcce suono', [1]), ('grazia fiume', []), ('montagne sciolgno', [2]),
    # The number has to be right
    ('montagna 131', [2]), ('montagna 132', []), ('131', []),
    ('elefante', []), ('di', []), ('', [])])
def test_typing_errors(text, found):
    """A typing error does not hide a song"""
    words = 'quanto dolce il suono che un miserabile come me ha salvato ' + 'altre parole ' * 10 + 'il fiume scorre'
    texts = {1: ('grazia infinita', words), 2: ('montagne 131', 'le montagne si sciolgono come cera')}
    assert quicksearch.find_similar_ids(texts, text) == found


def test_library_search_with_typing_errors(manager):
    """The library finds the songs, where the user has searched and among the ones which are wanted"""
    def find(*arguments):
        """Get the titles"""
        return [song.title for song in quicksearch.find_similar_songs(manager, *arguments)]
    assert find('cantto del matino') == ['Canto del mattino']
    assert find('cantto del matino', False, True) == []
    assert find('cantto del matino', True, False, Song.title == 'Pace') == []
    assert [song['title'] for song in find_songs(manager, 'sorgge il solle', 10)] == ['Canto del mattino']


@pytest.mark.parametrize('search_type, text, titles', [
    # What is written without accents, with them, with the wrong ones, or with an apostrophe instead
    *((SongSearch.Entire, text, ['Gesù è la via', 'Canto del mattino']) for text in
      ('gesu', 'Gesù', 'GESÙ', 'gesú', "gesu'")),
    *((SongSearch.Entire, text, ['Gesù è la via']) for text in
      ('gesu e la', 'Gesù e la', 'gesu è la', 'gesù é la')),
    # An accent which is only in the search
    (SongSearch.Entire, 'canto dèl mattinò', ['Canto del mattino']),
    (SongSearch.Entire, 'la dove il', ["Dov'è l'amore"]),
    (SongSearch.Titles, 'gesu e', ['Gesù è la via']),
    (SongSearch.Titles, 'gesu', ['Gesù è la via']),
    (SongSearch.Lyrics, 'gesu', ['Canto del mattino']),
    # The name of a book, and its number as a whole
    (SongSearch.Entire, 'libro di lode', ['Gesù è la via', 'Canto del mattino', "Dov'è l'amore"]),
    (SongSearch.Entire, '7 libro', ["Dov'è l'amore"]),
    (SongSearch.Entire, 'libro di lode e gioia 12', ['Gesù è la via']),
    (SongSearch.Entire, 'gesu e il padre', [])])
def test_library_search_without_accents(search_type, text, titles, manager):
    """The accents do not matter in the library, and a song is there only once"""
    book = manager.get_object_filtered(SongBook, SongBook.name == 'Libro')
    book.name = 'Libro di lodè e gioia'
    manager.save_object(book)
    with patch('openlp.core.lib.mediamanageritem.MediaManagerItem._setup'):
        item = SongMediaItem(None, MagicMock(manager=manager))
    item.search_timer, item.favourite_toggle_button = MagicMock(), MagicMock(**{'isChecked.return_value': False})
    item.search_text_edit = MagicMock(**{'displayText.return_value': text,
                                         'current_search_type.return_value': search_type})
    with patch.object(item, 'display_results_song') as mocked_display, \
            patch.object(item, 'search_similar', return_value=[]):
        item.on_search_text_button_clicked()
    assert sorted(song.title for song in mocked_display.call_args.args[0]) == sorted(titles)


@pytest.mark.parametrize('search_type, text, found', [
    (SongSearch.Authors, 'niccolo', ['Niccolò']), (SongSearch.Authors, 'ànna', ['Anna Rossi']),
    (SongSearch.Books, 'piu 12', ['Gesù è la via'])])
def test_library_search_of_names_without_accents(search_type, text, found, manager):
    """Nor do they matter in the names of authors and song books"""
    manager.save_object(Author(display_name='Niccolò', first_name='', last_name='Niccolò'))
    book = manager.get_object_filtered(SongBook, SongBook.name == 'Libro')
    book.name = 'Più cantici'
    manager.save_object(book)
    with patch('openlp.core.lib.mediamanageritem.MediaManagerItem._setup'):
        item = SongMediaItem(None, MagicMock(manager=manager))
    item.search_timer, item.favourite_toggle_button = MagicMock(), MagicMock(**{'isChecked.return_value': False})
    item.search_text_edit = MagicMock(**{'displayText.return_value': text,
                                         'current_search_type.return_value': search_type})
    with patch.object(item, 'display_results_author') as mocked_authors, \
            patch.object(item, 'display_results_book') as mocked_books:
        item.on_search_text_button_clicked()
    if search_type == SongSearch.Authors:
        assert [author.display_name for author in mocked_authors.call_args.args[0]] == found
    else:
        # The beginning of a number is enough
        assert found[0] in [row[2] for row in mocked_books.call_args.args[0]]
