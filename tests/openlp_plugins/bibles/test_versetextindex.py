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
Package to test the search for the words of verses: in the Bibles, and while somebody reads
"""
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from openlp.core.common.i18n import LANGUAGES
from openlp.plugins.bibles.lib import referencefinder
from openlp.plugins.bibles.lib.db import BibleDB
from openlp.plugins.bibles.lib.referencefinder import ReferenceFinder
from openlp.plugins.bibles.lib.versetextindex import VerseTextIndex, fold

# Invented verses. The first Bible has curly apostrophes, the second one says the same in other words.
FIRST = {(23, 1, 1): 'Questo mi ha detto all’orecchio il custode: «Le lanterne verdi si spengono all’alba».',
         (23, 1, 2): 'Il mercante venì dalla montagna, portò sette ceste di mele rosse e le diede ai bambini.',
         (23, 1, 3): 'Poi il mercante dormì presso il fiume, perché la notte era tiepida e senza vento.',
         (42, 2, 5): 'Chi pianta una quercia pensa ai nipoti, chi pianta grano pensa al pane di domani.',
         (43, 4, 7): 'La barca azzurra attraversa il lago quando suonano le campane della sera.',
         (44, 4, 8): 'La barca azzurra attraversa il lago quando suonano le campane della sera.'}
SECOND = {(23, 1, 1): 'Il guardiano mi sussurrò: I lumi di smeraldo si estingueranno quando sorge il sole.',
          (42, 2, 5): 'Colui che mette a dimora una quercia ha in mente i figli dei figli.'}


def make_bible(path, name, verses, language_id):
    """Make a real file"""
    bible = BibleDB(MagicMock(), path=path, name=name, file=Path(f'{name}.sqlite'))
    bible.name = name
    bible.save_meta('name', name)
    bible.save_meta('language_id', language_id)
    books = {}
    for (book_id, chapter, verse), text in verses.items():
        if book_id not in books:
            books[book_id] = bible.create_book(f'Libro {book_id}', book_id, 1).id
        bible.create_verse(books[book_id], chapter, verse, text)
    bible.session.commit()
    return bible


@pytest.fixture()
def bibles(tmp_path, registry, settings, monkeypatch):
    """Two Italian Bibles and an English one. Without the patch they would be made in the folder of the user."""
    monkeypatch.setattr('openlp.core.db.helpers.AppLocation.get_section_data_path', lambda section: tmp_path)
    made = [make_bible(tmp_path, 'Prima', FIRST, 56), make_bible(tmp_path, 'Seconda', SECOND, 56),
            make_bible(tmp_path, 'English', {(23, 1, 1): 'Something else is written here by nobody'},
                       next(language.id for language in LANGUAGES if language.code == 'en'))]
    yield made
    for bible in made:
        bible.session.close()
        bible.session.get_bind().dispose()


@pytest.fixture()
def finder(bibles):
    """The finder with the first Bible"""
    manager = MagicMock()
    manager.get_bibles.return_value = {bible.name: bible for bible in bibles}
    manager.get_meta_data.side_effect = lambda name, key: next(
        bible.get_object(bible.BibleMeta, key) for bible in bibles if bible.name == name)
    media_item = SimpleNamespace(bible=bibles[0], plugin=SimpleNamespace(manager=manager))
    finder = ReferenceFinder(media_item)
    finder.language, finder.is_reading = 'it', True
    finder.create_candidate = lambda reference: SimpleNamespace(key=reference.key, confidence=reference.confidence)
    return finder


def load(finder):
    """Read the Bibles in this thread"""
    original, VerseTextIndex.start = VerseTextIndex.start, VerseTextIndex.load
    try:
        assert finder.prepare()
    finally:
        VerseTextIndex.start = original


def references(verses):
    """Where the verses are"""
    return [(verse.book.book_reference_id, verse.chapter, verse.verse) for verse in verses]


def test_fold():
    """Test that only the letters count"""
    assert fold('«Perché l’uomo… <i>disse</i>,') == fold("perche l'uomo DISSE") == 'perche l uomo disse'


@pytest.mark.parametrize('text', [
    "Questo mi ha detto all'orecchio ", 'questo mi ha detto all’orecchio', 'QUESTO MI HA DETTO',
    'detto questo orecchio', "orecchio il custode: le lanterne", '«Le lanterne verdi'])
def test_search_ignores_how_it_is_written(bibles, text):
    """Test that apostrophes, quotation marks, punctuation and capital letters do not matter"""
    assert references(bibles[0].verse_search(text)) == [(23, 1, 1)]


@pytest.mark.parametrize('text, expected', [
    ('perche la notte', [(23, 1, 3)]), ('perché', [(23, 1, 3)]), ('porto sette', [(23, 1, 2)]),
    ('mercante', [(23, 1, 2), (23, 1, 3)]), ('quercia, orecchio', [(23, 1, 1), (42, 2, 5)]),
    # The verse which has everything is before the ones which only have a part
    ('il mercante, perché la notte era', [(23, 1, 2), (23, 1, 3)]),
    ('mercante dormì presso il fiume, perché la notte', [(23, 1, 3)]),
    ('elefante', []), ("  ', ", [])])
def test_search(bibles, text, expected):
    """Test accents, several words, and words separated by commas"""
    assert references(bibles[0].verse_search(text)) == expected


def test_search_similar(bibles, easy):
    """Test that a verse is found when it was not typed as it is written"""
    assert references(bibles[0].verse_search('il mercante venne dal monte e porto sette ceste di mele rosse'))[:1] == [
        (23, 1, 2)]


def test_index_of_broken_file(tmp_path):
    """Test that a file which is not a Bible does no harm"""
    (tmp_path / 'broken.sqlite').write_bytes(b'nothing')
    index = VerseTextIndex([tmp_path / 'broken.sqlite', tmp_path / 'missing' / 'file.sqlite'])
    index.load()
    assert index.find('il mercante dormi presso il fiume') == []


def test_bibles_of_the_language(finder):
    """Test that all the Bibles of the spoken language are used, and always the selected one"""
    names = [bible.name for bible in finder.get_text_bibles()]
    assert names == ['Prima', 'Seconda']
    finder.language = 'en'
    assert [bible.name for bible in finder.get_text_bibles()] == ['Prima', 'English']


@pytest.fixture()
def easy(monkeypatch):
    """In a few verses the words say less than in a whole Bible"""
    for name in ('READ_WEIGHT', 'SAME_CHAPTER_WEIGHT'):
        monkeypatch.setattr(referencefinder, name, 3)
    monkeypatch.setattr('openlp.plugins.bibles.lib.versetextindex.LEAST_WEIGHT', 3)
    monkeypatch.setattr('openlp.plugins.bibles.lib.versetextindex.COMMON', 0.9)


def test_read_verse(finder, easy):
    """Test that a verse is recognised by its words, also in a translation which is not the selected one"""
    load(finder)
    candidates = finder.find('il mercante venne dalla montagna porto sette ceste di mele', '')
    assert candidates[0].key == (23, 1, (2,), False) and candidates[0].confidence > 0.6
    candidates = finder.find('il guardiano mi sussurro i lumi di smeraldo si estingueranno', '')
    assert candidates[0].key == (23, 1, (1,), False) and candidates[0].confidence > 0.6


def test_read_on(finder, easy):
    """Test that the verse which is read now is taken when there are two in a sentence, and that it follows"""
    load(finder)
    text = 'portò sette ceste di mele rosse e le diede ai bambini poi il mercante dormì presso il fiume perché la notte'
    assert finder.find(text, '')[0].key == (23, 1, (3,), False)
    first, second = finder.find('il mercante venì dalla montagna', ''), finder.find('dormì presso il fiume perche', '')
    assert finder.replaces(second[0], first[0])


def test_same_words_twice(finder, easy):
    """Test that nothing is certain when two books have the same words, unless one of them was named before"""
    load(finder)
    text = 'la barca azzurra attraversa il lago quando suonano le campane'
    candidates = finder.find(text, '')
    assert {candidate.key[0] for candidate in candidates} == {43, 44}
    assert all(candidate.confidence < 0.6 for candidate in candidates)
    finder.references[44, 4, (), False] = SimpleNamespace(key=(44, 4, (), False))
    assert finder.find('atti capitolo quattro', '')[0].key == (44, 4, (), False)
    candidates = finder.find(text, '')
    assert [candidate.key for candidate in candidates] == [(44, 4, (8,), False)] and candidates[0].confidence > 0.6


def test_talking(finder):
    """Test that other words find nothing, and that it can be switched off"""
    load(finder)
    assert finder.find('questa sera alle otto ci vediamo in chiesa con tutti i giovani', '') == []
    finder.is_reading = False
    assert finder.prepare() and finder.text_index is None
    assert finder.find('il mercante venì dalla montagna portò sette ceste', '') == []
