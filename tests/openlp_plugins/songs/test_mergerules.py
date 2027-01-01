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
Tests for what becomes of songs which are versions of one song
"""
from unittest.mock import patch

import pytest

from openlp.core.db.manager import DBManager
from openlp.plugins.songs.lib import clean_song, upgrade
from openlp.plugins.songs.lib.db import Song, SongBook, init_schema
from openlp.plugins.songs.lib.duplicates import find_in_database, find_separate_songs
from openlp.plugins.songs.lib.mergerules import INNARI, OPENLP, RULES_KEY, SOURCE, TEXT, TITLE, Choice, MergedSongs, \
    MergeRules, apply_choice, divide, get_choice, propose, separate_song
from openlp.plugins.songs.lib.openlyricsxml import SongXML
from openlp.plugins.songs.lib.versions import get_innari_source, get_version_label, get_versions

WORDS = 'Grazia infinita quanto dolce il suono\nche un misero come me ha salvato\nero perduto ma ora son trovato'


@pytest.fixture
def manager(settings, registry, tmp_path):
    """The songs database in a folder of its own"""
    with patch('openlp.core.common.applocation.AppLocation.get_section_data_path', return_value=tmp_path):
        manager = DBManager('songs', init_schema, upgrade_mod=upgrade)
        registry.register('songs_manager', manager)
        yield manager
        manager.finalise()
        manager.session.close()


@pytest.fixture
def state(manager):
    """What is known about the merged songs"""
    return MergedSongs(manager)


def make_song(manager, title, number=None, book=None, other_title='', words=WORDS):
    """Save a song"""
    xml = SongXML()
    xml.add_verse_to_lyrics('v', '1', f'{words} {number or ""}')
    song = Song(title=title, alternate_title=other_title, lyrics=str(xml.extract_xml(), 'utf-8'), search_title='',
                search_lyrics='', verse_order='',
                comments=f'https://innari.it/innari/?iddoc={number}' if number else '')
    song.init_on_load(True)
    if book:
        song.add_songbook_entry(manager.get_object_filtered(SongBook, SongBook.name == book) or
                                SongBook(name=book, publisher=''), '7')
    clean_song(manager, song)
    manager.save_object(song)
    return song


def test_rules(settings):
    """The rules are saved, and the titles which were chosen in an older version are still used"""
    rules = MergeRules.load(settings)
    assert (rules.text, rules.titles, rules.sources) == (OPENLP, {}, {})
    settings.setValue('songs/preferred books', '[["Rosso", false], ["Blu", true]]')
    assert MergeRules.load(settings).titles == {'Blu': INNARI}
    MergeRules(INNARI, {'Rosso': INNARI}, {'Blu + Rosso': 'Blu'}).save(settings)
    rules = MergeRules.load(settings)
    assert (rules.text, rules.titles, rules.sources) == (INNARI, {'Rosso': INNARI}, {'Blu + Rosso': 'Blu'})
    assert rules.get_key({'Rosso', 'Blu'}) == 'Blu + Rosso'


@pytest.mark.parametrize('saved', ['broken', '[1]', '{"text": 3, "titles": [], "sources": null}'])
def test_broken_rules(settings, saved):
    """Something else in the settings does not stop the window"""
    settings.setValue(RULES_KEY, saved)
    settings.setValue('songs/preferred books', '[3]')
    rules = MergeRules.load(settings)
    assert (rules.text, rules.titles, rules.sources) == (OPENLP, {}, {})


def test_propose(manager, state):
    """The text, the title and the song for Innari.it do not depend on each other"""
    own, blue, red = songs = [make_song(manager, 'A'), make_song(manager, '12 B', 1, 'Blu'),
                              make_song(manager, '34 C', 2, 'Rosso')]
    assert propose([own, blue], MergeRules(), state) == Choice(own, 'A', 1, False)
    assert propose([own, blue], MergeRules(titles={'Blu': INNARI}), state) == Choice(own, '12 B', 1, False)
    assert propose([own, blue], MergeRules(INNARI), state) == Choice(blue, 'A', 1, False)
    # Two songs are there: the user decides for the collections, or for this song
    assert propose(songs, MergeRules(), state) == Choice(own, 'A', None, True)
    rules = MergeRules(INNARI, {'Rosso': INNARI}, {'Blu + Rosso': 'Rosso'})
    assert propose(songs, rules, state) == Choice(red, '34 C', 2, False)
    assert propose(songs, rules, state, chosen={SOURCE: 1}) == Choice(blue, 'A', 1, False)
    assert propose(songs, rules, state, chosen={TEXT: own, TITLE: 'X'}) == Choice(own, 'X', 2, False)
    # Without a rule what is merged stays as it is
    assert propose(songs, MergeRules(), state, Choice(red, 'C', 2, False)) == Choice(own, 'A', 2, False)
    # Nothing of the user, or nothing of Innari.it
    assert propose([blue, red], rules, state) == Choice(red, '34 C', 2, False)
    assert propose([own], rules, state) == Choice(own, 'A', None, False)


def test_two_songs_of_one_collection(manager, state):
    """A rule for collections can not decide between two songs of the same one"""
    songs = [make_song(manager, 'A'), make_song(manager, 'B', 1, 'Blu'), make_song(manager, 'C', 2, 'Blu')]
    choice = propose(songs, MergeRules(INNARI, sources={'Blu': 'Blu'}), state)
    assert choice.is_open and choice.source is None and choice.default is songs[1]
    # It is still to choose when the songs are merged
    assert apply_choice(manager, songs, choice, state) and get_choice(songs, state) == choice


def test_apply_and_divide(manager, state, settings):
    """What was merged and changed can be taken back completely"""
    own, blue, red = songs = [make_song(manager, 'Mio', other_title='Altro'), make_song(manager, '12 Blu', 1, 'Blu'),
                              make_song(manager, '34 Rosso', 2, 'Rosso')]
    before = [(song.title, song.alternate_title, song.search_title, song.lyrics) for song in songs]
    assert apply_choice(manager, songs, Choice(own, '12 Blu', 2, False), state, {TITLE})
    assert get_versions(manager, blue)[0] is own and own.title == '12 Blu' and own.alternate_title == 'Altro'
    assert get_innari_source(manager, blue) == (2, red) and state.get_chosen(red) == {TITLE}
    assert get_choice(songs, state) == Choice(own, '12 Blu', 2, False)
    # Another text: the first one has its own title again, and the song for Innari.it stays
    state = MergedSongs(manager)
    assert apply_choice(manager, songs, Choice(blue, 'Nuovo', 2, False), state, set())
    assert [song.title for song in songs] == ['Mio', 'Nuovo', '34 Rosso'] and blue.alternate_title == '12 Blu'
    assert get_innari_source(manager, own) == (2, red) and state.get_chosen(own) == set()
    assert divide(manager, songs, MergedSongs(manager), settings)
    assert [(song.title, song.alternate_title, song.search_title, song.lyrics) for song in songs] == before
    assert all(not song.version_group and not song.version_name and not song.is_default_version for song in songs)
    state = MergedSongs(manager)
    assert (state.titles, state.chosen) == ({}, {}) and settings.value('songs/innari sources') in ({}, '{}')
    # They are not proposed again, but they can be found
    assert find_in_database(manager) == [] and find_separate_songs(songs, settings) == [songs]


def test_title_of_the_user_stays(manager, state, settings):
    """A title which was written after the songs were merged is not replaced by the old one"""
    own, blue = songs = [make_song(manager, 'Mio'), make_song(manager, '12 Blu', 1, 'Blu')]
    assert apply_choice(manager, songs, Choice(own, '12 Blu', 1, False), state)
    own.title = 'Corretto'
    manager.save_object(own)
    assert propose(songs, MergeRules(), state).title == 'Corretto'
    assert divide(manager, songs, state, settings) and own.title == 'Corretto'


def test_take_one_out(manager, state, settings):
    """The others stay together, and the song for Innari.it is not one which has left"""
    own, blue, red = songs = [make_song(manager, 'Mio'), make_song(manager, 'Blu', 1, 'Blu'),
                              make_song(manager, 'Rosso', 2, 'Rosso')]
    assert apply_choice(manager, songs, Choice(own, 'Mio', 2, False), state)
    assert divide(manager, songs, state, settings, [red])
    assert get_versions(manager, own) == [own, blue] and not red.version_group
    assert get_innari_source(manager, own) == (1, blue)
    assert find_in_database(manager) == []
    # Nothing is left of a group of one
    own.version_name = 'Corta'
    assert separate_song(manager, blue, settings)
    assert not own.version_group and own.version_name == 'Corta' and blue.version_name


def test_merge_with_versions(manager, state):
    """A song joins others which are merged already"""
    own, blue, red = [make_song(manager, 'Mio'), make_song(manager, 'Blu', 1, 'Blu'),
                      make_song(manager, 'Rosso', 2, 'Rosso')]
    assert apply_choice(manager, [own, blue], Choice(own, 'Blu', 1, False), state, {TITLE})
    assert apply_choice(manager, [own, blue, red], Choice(own, 'Mio', 2, False), state, {SOURCE})
    assert len(get_versions(manager, red)) == 3 and own.title == 'Mio' and state.get_chosen(red) == {SOURCE}
    assert list(state.chosen) == [own.version_group]
    assert get_version_label(red) == 'Imported from Rosso \u2013 innari.it'


def test_interrupted(manager, state, settings):
    """The own title is saved before the song changes, so it is never lost"""
    own, blue = songs = [make_song(manager, 'Mio'), make_song(manager, 'Blu', 1, 'Blu')]
    with patch.object(manager, 'save_object', return_value=False):
        assert not state.set_title(own, 'Blu')
    manager.session.rollback()
    state = MergedSongs(manager)
    assert state.titles == {str(own.id): ['Mio', '', 'Blu']}
    assert own.title == 'Mio' and state.get_own_title(own) == ('Mio', '')
    # Once more, and everything is right
    assert apply_choice(manager, songs, Choice(own, 'Blu', 1, False), state)
    assert divide(manager, songs, MergedSongs(manager), settings) and own.title == 'Mio'
