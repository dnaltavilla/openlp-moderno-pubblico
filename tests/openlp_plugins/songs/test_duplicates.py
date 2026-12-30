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
Test the search for songs which are there more than once
"""
from pathlib import Path
from unittest.mock import patch

import pytest

from openlp.core.db.manager import DBManager
from openlp.plugins.songs.lib import clean_song, duplicates, upgrade
from openlp.plugins.songs.lib.db import Author, Song, SongBook, init_schema
from openlp.plugins.songs.lib.openlyricsxml import SongXML
from openlp.plugins.songs.lib.versions import count_songs, get_innari_source, get_versions, join_versions, \
    set_default_version

GRACE = 'Grazia infinita, quanto dolce il suono\nche un miserabile come me ha salvato\n' \
        'Ero perduto ma ora son trovato\nero cieco ma adesso ci vedo'
OTHER = 'Le montagne si sciolgono come cera\ndavanti al volto del Signore\ntutti i popoli vedono la gloria\n' \
        'e gli angeli cantano per sempre'
# One line of the first song in a long one
MEDLEY = '\n'.join([GRACE.split('\n')[0], *(f'{line} {number}' for number in range(6) for line in OTHER.split('\n'))])


@pytest.fixture
def manager(settings, registry, tmp_path):
    """The songs database in a folder of its own"""
    with patch('openlp.core.common.applocation.AppLocation.get_section_data_path', return_value=tmp_path):
        manager = DBManager('songs', init_schema, upgrade_mod=upgrade)
        registry.register('songs_manager', manager)
        yield manager
        manager.finalise()
        manager.session.close()


def make_song(manager, title, text, number=None):
    """Save a song"""
    xml = SongXML()
    xml.add_verse_to_lyrics('v', '1', text)
    song = Song(title=title, lyrics=str(xml.extract_xml(), 'utf-8'), search_title='', search_lyrics='', verse_order='',
                comments=f'Nota\nhttps://innari.it/innari/?iddoc={number}' if number else '')
    song.init_on_load(True)
    song.add_author(manager.get_object_filtered(Author, Author.display_name == 'Ann') or
                    Author(first_name='', last_name='', display_name='Ann'))
    clean_song(manager, song)
    manager.save_object(song)
    return song


@pytest.mark.parametrize('title, text, is_found', [
    ('Grazia infinita', GRACE, True),
    ('Un altro titolo', GRACE.upper().replace(',', ' -').replace('\n', '\n\n'), True),
    ('Grazia', GRACE.replace('miserabile', 'peccatore').replace('adesso', 'ora'), True),
    ('Grazia infinita', GRACE.split('\nEro')[0] + '\n' + OTHER, True),
    ('Montagne', OTHER, False),
    ('Medley', MEDLEY, False),
    ('Vuoto', '', False)])
def test_find(manager, title, text, is_found):
    """The same words are found whatever they look like, and a common line alone is not enough"""
    songs = [make_song(manager, 'Grazia infinita', GRACE), make_song(manager, title, text),
             make_song(manager, 'Alleluia', 'Alleluia'), make_song(manager, 'Osanna', 'Osanna')]
    assert duplicates.find_duplicates(songs) == ([songs[:2]] if is_found else [])


def test_short_and_stopped(manager):
    """A song with one word can be there twice too, and the search can be stopped"""
    songs = [make_song(manager, 'A', 'Alleluia!'), make_song(manager, 'B', 'alleluia')]
    assert duplicates.find_duplicates(songs) == [songs]
    assert duplicates.find_duplicates(songs, on_progress=lambda part: False) is None


def test_versions_and_keep_apart(manager, settings):
    """Versions of one song are no duplicates, and neither are songs which the user wants to keep apart"""
    first, second, third = songs = [make_song(manager, str(number), GRACE) for number in range(3)]
    join_versions(manager, songs[:2])
    assert duplicates.find_in_database(manager) == [songs]
    duplicates.keep_apart(settings, [(first, third)])
    # They all have the same words, so this is true for all of them
    assert duplicates.find_in_database(manager) == []
    third.lyrics = third.lyrics.replace('miserabile', 'peccatore')
    clean_song(manager, third)
    assert duplicates.find_duplicates(songs, duplicates.get_separate_songs(settings)) == [songs]


def test_kind(manager):
    """The user is told how different they are"""
    one, same, written, other = (make_song(manager, 'A', text) for text in (
        GRACE, GRACE, GRACE.replace(',', ''), GRACE.replace('suono', 'canto')))
    assert duplicates.get_kind([one, same]) == duplicates.SAME_TEXT
    assert duplicates.get_kind([one, same, written]) == duplicates.SAME_WORDS
    assert duplicates.get_kind([one, written, other]) == duplicates.OTHER_WORDS
    texts = duplicates.compare(one, other)
    assert ['suono</span>' in texts[0], 'canto</span>' in texts[1], texts[0].count('<span')] == [True, True, 1]


def test_merge(manager):
    """Some become versions, some are deleted, and the song is still found on Innari.it"""
    one, two, three, four = (make_song(manager, f'S{number}', GRACE + str(number), linked)
                             for number, linked in enumerate((None, None, 12, None)))
    four_id = four.id
    songs = duplicates.merge_songs(manager, one, [two], [three, four])
    assert [song.id for song in get_versions(manager, one)] == [one.id, two.id] == [song.id for song in songs]
    assert one.is_default_version and manager.get_object(Song, four_id) is None
    assert get_innari_source(manager, two) == (12, one) and one.comments == 'https://innari.it/innari/?iddoc=12'


def test_merge_takes_out_of_a_group(manager):
    """A version which the user leaves alone does not stay in the group"""
    one, two, three = songs = [make_song(manager, 'A', GRACE + str(number)) for number in range(3)]
    join_versions(manager, songs)
    duplicates.merge_songs(manager, two, [three], [])
    assert get_versions(manager, one) == [one] and get_versions(manager, three) == [two, three]


def test_innari_source(manager):
    """Any version is shown on Innari.it with the one song which is there, or with the one which the user has chosen"""
    plain, first, second = songs = [make_song(manager, 'A', GRACE + str(number), number or None)
                                    for number in range(3)]
    assert get_innari_source(manager, plain) is None and get_innari_source(manager, first) == (1, first)
    join_versions(manager, songs[:2])
    assert plain.is_default_version and get_innari_source(manager, plain) == (1, first)
    # Two of them: without a choice each one is itself
    join_versions(manager, songs)
    assert [get_innari_source(manager, song)[0] for song in songs] == [1, 1, 2]
    # The new default one is the master for all of them
    set_default_version(manager, second)
    assert [get_innari_source(manager, song) for song in songs] == [(2, second)] * 3
    set_default_version(manager, plain)
    assert [get_innari_source(manager, song) for song in songs] == [(2, second)] * 3


def test_save_copy(manager, settings, tmp_path):
    """The copy can be opened, and has all the songs"""
    make_song(manager, 'A', GRACE)
    with patch('openlp.plugins.songs.lib.duplicates.get_backup_folder', return_value=tmp_path / 'new'):
        path = duplicates.save_copy(manager, settings)
    assert Path(path).parent == tmp_path / 'new' and path.stat().st_size > 1000


def test_choose_songs(manager):
    """One song book decides about the default version, and another one about Innari.it"""
    def make(title, text, number=None, book=None):
        """Save a song which is in a song book"""
        song = make_song(manager, title, text, number)
        if book:
            song.add_songbook_entry(manager.get_object_filtered(SongBook, SongBook.name == book) or
                                    SongBook(name=book, publisher=''), '7')
            manager.save_object(song)
        return song
    old, blue, red = make('A', GRACE), make('B', GRACE + ' x', 1, 'Blu'), make('C', GRACE + ' y', 2, 'Rosso ')
    songs = [old, blue, red]
    assert duplicates.choose_songs(songs) == (None, None)
    assert duplicates.choose_songs(songs, innari_master='Blu') == (blue, 1)
    assert duplicates.choose_songs(songs, duplicates.NOT_INNARI, 'Rosso') == (old, 2)
    assert duplicates.choose_songs(songs, 'Blu') == (blue, 1)
    assert duplicates.choose_songs(songs, 'Blu', 'Rosso') == (blue, 2)
    assert duplicates.choose_songs(songs, 'Verde') == (None, None)
    assert duplicates.choose_songs([old, blue], 'Verde') == (old, None)
    # Two different ones of the same book: the user has to choose
    other = make('D', GRACE + ' z', None, 'Blu')
    assert duplicates.choose_songs([old, blue, other], 'Blu') == (None, None)
    assert duplicates.choose_songs([old, blue, make('E', GRACE + ' x', None, 'Blu')], 'Blu') == (blue, None)


def test_stop_keeping_apart(manager, settings):
    """Songs which were kept apart by mistake are found and come back"""
    songs = [make_song(manager, 'A', GRACE), make_song(manager, 'B', GRACE.replace('cieco', 'sordo'))]
    make_song(manager, 'C', OTHER)
    assert duplicates.find_separate_songs(manager.get_all_objects(Song), settings) == []
    duplicates.keep_apart(settings, [songs])
    assert duplicates.find_in_database(manager) == []
    assert duplicates.find_separate_songs(manager.get_all_objects(Song), settings) == [songs]
    duplicates.stop_keeping_apart(settings, songs)
    assert duplicates.find_separate_songs(manager.get_all_objects(Song), settings) == []
    assert duplicates.find_in_database(manager) == [songs]


def test_difference(manager):
    """Different chords are no different words, and they are not marked"""
    one, chords, layout, order, other = songs = [make_song(manager, 'A', text) for text in (
        GRACE, GRACE.replace('suono', '[E]suo[A/C#]no'), GRACE.replace(',', ''), GRACE,
        GRACE.replace('suono', 'canto'))]
    order.verse_order = 'v1 v1'
    assert [duplicates.describe_difference([one, song]) for song in (one, *songs[1:])] == [
        'Identical lyrics', 'Identical lyrics, different chords', 'Same words, different punctuation or layout',
        'Identical lyrics, different verse order', 'Different lyrics']
    texts = duplicates.compare(one, chords)
    assert texts[0] == texts[1] and '<span' not in texts[0] and '[E]' not in texts[1]
    assert duplicates.have_same_lyrics([one, chords, order]) and not duplicates.have_same_lyrics([one, layout])


def test_propose_songs(manager):
    """Something is always proposed, also when the rules do not decide"""
    plain, first, second = songs = [make_song(manager, 'A', GRACE + str(number), number or None)
                                    for number in range(3)]
    assert duplicates.propose_songs(songs) == (plain, 1)
    assert duplicates.propose_songs([second, first]) == (first, 1)
    assert duplicates.propose_songs([plain, plain]) == (plain, None)


def test_count_songs(manager):
    """The versions of a song are counted once, and the temporary songs are not"""
    songs = [make_song(manager, str(number), GRACE + str(number)) for number in range(4)]
    join_versions(manager, songs[:2])
    songs[3].temporary = True
    manager.save_object(songs[3])
    assert count_songs(manager) == (2, 3)
