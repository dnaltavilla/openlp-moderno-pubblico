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
Test the versions of a song
"""
import sqlite3
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from openlp.core.db.manager import DBManager
from openlp.core.db.upgrades import upgrade_db
from openlp.plugins.songs.lib import clean_song, upgrade
from openlp.plugins.songs.lib.db import Author, MediaFile, Song, SongBook, Topic, init_schema
from openlp.plugins.songs.lib.mediaitem import SongMediaItem
from openlp.plugins.songs.lib.mergerules import INNARI, OPENLP, MergedSongs, MergeRules, has_innari_title
from openlp.plugins.songs.lib.openlyricsxml import OpenLyrics, SongXML
from openlp.plugins.songs.lib.versions import VersionGroups, create_version, find_version, get_book_texts, \
    get_repeated_numbers, get_version_label, get_version_labels, get_versions, is_name_used, join_versions, \
    link_imported_version, separate_version, set_default_version, set_source_id, suggest_name


@pytest.fixture
def manager(settings, tmp_path):
    """The songs database in a folder of its own"""
    with patch('openlp.core.common.applocation.AppLocation.get_section_data_path', return_value=tmp_path):
        manager = DBManager('songs', init_schema, upgrade_mod=upgrade)
        yield manager
        manager.finalise()
        manager.session.close()


def make_song(manager, title='Amazing Song', text='Words', author='Ann', version_name=None):
    """Save a song"""
    xml = SongXML()
    xml.add_verse_to_lyrics('v', '1', text)
    song = Song(title=title, lyrics=str(xml.extract_xml(), 'utf-8'), search_title='', search_lyrics='',
                verse_order='v1', version_name=version_name)
    song.add_author(manager.get_object_filtered(Author, Author.display_name == author) or
                    Author(display_name=author, first_name='', last_name=author))
    clean_song(manager, song)
    manager.save_object(song)
    return song


def test_create_version(manager, tmp_path):
    """Test that a new version is a complete copy, which does not share anything that belongs to one song"""
    # GIVEN: A song with everything
    song = make_song(manager)
    song.add_songbook_entry(SongBook(name='Book', publisher=''), '12')
    song.topics.append(Topic(name='Topic'))
    sound = tmp_path / 'sound.mp3'
    sound.write_bytes(b'sound')
    song.media_files.append(MediaFile(file_path=sound, file_hash='hash'))
    manager.save_object(song)

    # WHEN: A version is made and changed
    version = create_version(manager, song, ' Short ')
    version.lyrics = version.lyrics.replace('Words', 'Others')
    manager.save_object(version)

    # THEN: The song is still the same
    assert version.id != song.id
    assert 'Words' in song.lyrics and 'Others' in version.lyrics
    assert (version.title, version.version_name, version.full_title) == \
        ('Amazing Song', 'Short', 'Amazing Song \u2013 Short')
    assert song.full_title == 'Amazing Song'
    assert [author.display_name for author in version.authors] == ['Ann']
    assert [str(entry) for entry in version.songbook_entries] == ['Book #12']
    assert [topic.name for topic in version.topics] == ['Topic']
    assert 'Short' in version.song_detail
    assert version.media_files[0].file_path != sound and version.media_files[0].file_path.read_bytes() == b'sound'
    assert len(song.media_files) == 1
    assert get_versions(manager, version) == [song, version]


def test_names(manager):
    """Test that every version of a song has another name"""
    song = make_song(manager)
    assert suggest_name(manager, song) == 'Version 2'
    create_version(manager, song, 'Version 3')
    assert suggest_name(manager, song) == 'Version 4'
    assert is_name_used(manager, song, 'version 3 ')
    assert is_name_used(manager, song, '', True)
    assert not is_name_used(manager, song, '')


def test_join_and_separate(manager):
    """Test making versions out of songs which are already there, and the other way round"""
    first, second, third = make_song(manager), make_song(manager), make_song(manager, 'Other title', 'Text', 'Bob')
    join_versions(manager, [first, second, third])
    versions = get_versions(manager, first)
    assert {song.id for song in versions} == {first.id, second.id, third.id}
    assert first.version_name is None and len({song.version_name for song in versions}) == 3
    separate_version(manager, second)
    assert get_versions(manager, second) == [second]
    assert second not in get_versions(manager, first)


def test_default_version(manager):
    """Test that there is always exactly one default version, and that it stands for the others in a list"""
    song, other = make_song(manager), make_song(manager, 'Other title')
    version = create_version(manager, song, 'Short')
    third = create_version(manager, song, 'Long')
    # Without a choice it is the original one
    rows = VersionGroups(manager).collapse([version, other, song])
    assert [(row[0], [one[:4] for one in row[1]]) for row in rows] == \
        [(song, [(song.id, None, False, 'Original'), (third.id, 'Long', False, 'Long'),
                 (version.id, 'Short', False, 'Short')]), (other, [])]
    set_default_version(manager, version)
    set_default_version(manager, third)
    assert [one.is_default_version for one in (song, version, third)] == [False, False, True]
    assert get_versions(manager, song) == [third, song, version]
    assert [row[0] for row in VersionGroups(manager).collapse([other, version, song])] == [other, third]
    # Joining does not make another one, and a separated one is not a default one any more
    join_versions(manager, [other, song])
    assert get_versions(manager, other)[0] is third and other.is_default_version is False
    separate_version(manager, third)
    assert not third.is_default_version and VersionGroups(manager).get(third) == []
    assert get_versions(manager, other)[0].version_name is None


def test_books_of_versions(manager, settings):
    """Test that an own version is known for the song books of the others, and of the chosen one with more of them"""
    own, first, second = (make_song(manager, 'Same') for _ in range(3))
    for song, book, number in ((first, 'Hymns', '12'), (second, 'Songs', '7')):
        song.comments = f'https://innari.it/innari/?iddoc={number}00'
        song.add_songbook_entry(SongBook(name=book, publisher=''), number)
        manager.save_object(song)
    assert VersionGroups(manager).get_books(first) == [('Hymns', '12')]
    assert VersionGroups(manager).get_books(own) == []
    join_versions(manager, [own, first])
    set_default_version(manager, own)
    assert VersionGroups(manager).get_books(own) == [('Hymns', '12')]
    join_versions(manager, [own, second])
    assert sorted(VersionGroups(manager).get_books(own)) == [('Hymns', '12'), ('Songs', '7')]
    set_source_id(own, 700)
    assert VersionGroups(manager).get_books(own) == [('Songs', '7')]


def test_repeated_numbers(manager):
    """Test that the number of a song book which gives the same one to nearly all its songs is not shown"""
    book, other = SongBook(name='Songs', publisher=''), SongBook(name='Hymns', publisher='')
    for index in range(10):
        song = make_song(manager, f'Song {index}')
        song.add_songbook_entry(book, '1' if index else '110')
        song.add_songbook_entry(other, str(index))
        manager.save_object(song)
        if index == 8:
            # Too few songs to know it
            assert get_repeated_numbers(manager.session) == {}
    groups = VersionGroups(manager)
    assert get_repeated_numbers(manager.session) == groups.repeated == {'Songs': '1'}
    assert groups.describe_books([('Songs', '1'), ('Hymns', '1')]) == 'Songs, 1 Hymns'
    assert groups.describe_books([('Songs', '110'), ('Other', '')]) == '110 Songs, Other'
    assert sorted(get_book_texts(song, groups.repeated)) == ['Hymns #9', 'Songs']


@pytest.mark.parametrize('own, imported, rule, is_given, expected', [
    # Another title: what is shown tells it
    ('101 - Mine', 'Theirs', OPENLP, False, False), ('101 - Mine', 'Theirs', INNARI, True, True),
    # The same title: the rule tells it
    ('Same', 'Same', OPENLP, False, False), ('Same', 'Same', INNARI, False, True)])
def test_has_innari_title(manager, settings, own, imported, rule, is_given, expected):
    """Test that a song with an own title does not seem to have the one of Innari.it"""
    song, other = make_song(manager, own), make_song(manager, imported)
    other.comments = 'https://innari.it/innari/?iddoc=12'
    other.add_songbook_entry(SongBook(name='Hymns', publisher=''), '5')
    manager.save_object(other)
    join_versions(manager, [song, other])
    set_default_version(manager, song)
    state = MergedSongs(manager)
    if is_given:
        state.set_title(song, imported)
    groups, rules = VersionGroups(manager), MergeRules(titles={'Hymns': rule})
    assert has_innari_title(groups.get(song), ['Hymns'], rules, state) is expected
    song.init_on_load(True)
    text = SongMediaItem._get_song_text(song, groups.get(song), groups, rules, state)
    assert text == (f'{song.title} (5 Hymns)' if expected else f'{song.title} (Ann)')


def test_deleted_versions(manager):
    """Test that the last version is a normal song, and that temporary songs do not count"""
    song = make_song(manager)
    version = create_version(manager, song, 'Short')
    version.temporary = True
    manager.save_object(version)
    assert VersionGroups(manager).get(song) == []
    manager.delete_object(Song, version.id)
    assert VersionGroups(manager).collapse([song]) == [(song, [])]


def test_openlyrics_keeps_version(manager):
    """Test that an exported version is a version again when it is imported, whatever comes first"""
    song = make_song(manager)
    version = create_version(manager, song, 'Short')
    open_lyrics = OpenLyrics(manager)
    files = [open_lyrics.song_to_xml(version), open_lyrics.song_to_xml(song)]
    manager.delete_object(Song, song.id)
    manager.delete_object(Song, version.id)
    songs = [open_lyrics.xml_to_song(xml) for xml in files]
    assert [one.version_name for one in songs] == ['Short', None]
    assert songs[0].version_group and songs[0].version_group == songs[1].version_group


def test_import_does_not_link_others(manager):
    """Test that songs without the name of a version, or of other authors, stay apart"""
    first, second = make_song(manager), make_song(manager)
    link_imported_version(manager, second)
    assert not first.version_group and not second.version_group
    other = make_song(manager, author='Bob', version_name='Short')
    link_imported_version(manager, other)
    assert not other.version_group


def test_find_version(manager):
    """Test finding the version of a service, also when it has been renamed or when it does not exist"""
    song = make_song(manager)
    version = create_version(manager, song, 'Short')
    songs = [song, version]
    assert find_version(manager, songs, {'version_name': 'Short'}) is version
    assert find_version(manager, songs, {}) is song
    data = {'version_name': 'Old name', 'version_group': song.version_group, 'song_id': version.id}
    assert find_version(manager, songs, data) is version
    assert find_version(manager, songs, {'version_name': 'Unknown'}) is None
    assert find_version(manager, [], {}) is None


def test_upgrade_keeps_songs(settings, tmp_path):
    """Test that the database of the version before gets the new columns and keeps its songs"""
    # GIVEN: A database without the columns
    path = tmp_path / 'songs.sqlite'
    with patch('openlp.core.common.applocation.AppLocation.get_section_data_path', return_value=tmp_path):
        manager = DBManager('songs', init_schema, upgrade_mod=upgrade)
        make_song(manager)
        manager.finalise()
        manager.session.close()
        manager.session.get_bind().dispose()
    connection = sqlite3.connect(path)
    for name in ('version_group', 'version_name', 'is_default_version'):
        connection.execute(f'ALTER TABLE songs DROP COLUMN {name}')
    connection.execute("UPDATE metadata SET value = '9' WHERE key = 'version'")
    connection.commit()
    connection.close()

    # WHEN: It is upgraded twice
    versions = [upgrade_db(f'sqlite:///{Path(path).as_posix()}', upgrade) for _ in range(2)]

    # THEN: The song is there, with the columns
    assert versions == [(11, 11), (11, 11)]
    connection = sqlite3.connect(path)
    rows = connection.execute('SELECT title, version_group, version_name, is_default_version FROM songs').fetchall()
    assert rows == \
        [('Amazing Song', None, None, None)]
    connection.close()


def test_change_version_in_service(registry, settings):
    """Test that another version takes the place in the service with its notes, and that the live item is left alone"""
    from openlp.core.lib.serviceitem import ServiceItem, ServiceItemType
    from openlp.core.ui.servicemanager import ServiceManager

    old_item, new_item = ServiceItem(), ServiceItem()
    for item, song_id in ((old_item, 1), (new_item, 2)):
        item.name, item.edit_id, item.service_item_type = 'songs', song_id, ServiceItemType.Text
        item._new_item()
    old_item.notes, old_item.verse_order, old_item.from_service = 'Slowly', ['V2'], True
    old_id = old_item.unique_identifier
    registry.register('songs', MagicMock(**{'build_item_from_id.return_value': new_item}))
    manager = MagicMock(service_items=[{'service_item': old_item}])

    ServiceManager.change_version(manager, old_item, 2)

    assert manager.service_items[0]['service_item'] is new_item
    assert (new_item.notes, new_item.verse_order, new_item.from_service) == ('Slowly', None, True)
    assert new_item.unique_identifier != old_id and old_id in new_item.previous_identifiers
    assert old_item.verse_order == ['V2']


def test_labels_say_where_a_version_comes_from(manager):
    """Test the names of the versions which the user has not named"""
    def add(number=None, book=None, name=None):
        """Add a song, perhaps from Innari.it"""
        song = make_song(manager)
        song.comments = f'https://innari.it/innari/?iddoc={number}' if number else ''
        song.version_name = name
        if book:
            song.add_songbook_entry(manager.get_object_filtered(SongBook, SongBook.name == book) or
                                    SongBook(name=book, publisher=''), '7')
        manager.save_object(song)
        return song

    def get_labels(*songs):
        """Merge them and get the names"""
        join_versions(manager, songs)
        labels = get_version_labels(songs)
        assert {version.id: version.label for version in VersionGroups(manager).get(songs[0])} == labels
        assert [get_version_label(song) for song in songs] == list(map(labels.get, [song.id for song in songs]))
        return [labels[song.id] for song in songs]

    assert get_labels(add(1, 'Blu'), add()) == ['Imported from Blu \u2013 innari.it', 'OpenLP']
    assert get_labels(add(name='Innari.it 9'), add(2), add()) == ['OpenLP 1', 'Imported from innari.it', 'OpenLP 2']
    # What the user has written stays, also for a copy of a song from there
    assert get_labels(add(3, 'Blu', 'Corta'), add(name='Lunga')) == ['Corta', 'Lunga']
    assert get_labels(add(4, 'Blu'), add(4, 'Blu', 'Versione 2')) == \
        ['Imported from Blu \u2013 innari.it', 'Versione 2']
    # Two songs of the same collection
    assert get_labels(add(5, 'Blu'), add(6, 'Blu')) == \
        ['Imported from Blu \u2013 innari.it (5)', 'Imported from Blu \u2013 innari.it (6)']
    assert get_labels(add(), add()) == ['Original', 'Version 2']
