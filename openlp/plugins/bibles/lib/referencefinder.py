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
Finds the references of the installed Bible in what was heard, and the verses which are read without their reference
"""
import time
from pathlib import Path

from openlp.core.common.i18n import LANGUAGES, translate
from openlp.core.ui.listeningform import MIN_CONFIDENCE, Candidate, CandidateFinder
from openlp.plugins.bibles.lib import BibleStrings, get_reference_separator
from openlp.plugins.bibles.lib.db import BiblesResourcesDB
from openlp.plugins.bibles.lib.spokenreference import SpokenReference, choose_text, find_references, \
    get_reference_phrases, may_have_reference
from openlp.plugins.bibles.lib.spokenwords import WORDS
from openlp.plugins.bibles.lib.versetextindex import MAX_WORDS, VerseTextIndex, fold
from openlp.plugins.bibles.lib.writtenreference import find_written_references

# How many words of the previous sentence can belong to the same reference
MAX_PREVIOUS_WORDS = 12
# How similar a verse has to be to what was read to be certain, and how much its words have to say
READ_SCORE = 0.62
READ_WEIGHT = 20
# The same when it is in the chapter which is being read
SAME_CHAPTER_SCORE = 0.5
SAME_CHAPTER_WEIGHT = 15
# A verse which is nearly as similar as the best one can be the right one too
RIVAL = 0.85
# How long a chapter is remembered, in seconds
CHAPTER_TIME = 300
# How certain a verse is which was only recognised by its words
READ_CONFIDENCE, UNCERTAIN = 0.95, 0.5
MAX_RIVALS = 3


class ReferenceFinder(CandidateFinder):
    """
    Finds Bible references
    """
    # The languages of which the names of the books and the numbers are known
    languages = ('it', 'en', *WORDS)
    has_context = True
    can_read = True

    def __init__(self, media_item):
        """
        :param media_item: The library of the Bibles
        """
        self.media_item = media_item
        self.title = translate('BiblesPlugin.ReferenceFinder', 'Bible Listening')
        self.unavailable_message = translate('BiblesPlugin.ReferenceFinder', 'There is no Bible. Import one first.')
        self.references = {}
        # The words of the Bibles in the language which is spoken, and the files they come from
        self.text_index = None
        self.index_key = None
        # The book and the chapter which are being read, and since when
        self.chapter = None
        self.chapter_time = 0
        # The verses which were recognised by their words
        self.read_keys = set()

    @property
    def manager(self):
        """The manager of the Bibles"""
        return self.media_item.plugin.manager

    def prepare(self):
        """
        A Bible is needed
        """
        if self.media_item.bible is None:
            return False
        self.load_texts()
        return True

    def get_text_bibles(self):
        """
        Get the Bibles in which what is read is searched: all the ones of the language which is spoken, as nobody knows
        which translation is used, and the selected one
        """
        bibles = self.manager.get_bibles() or {}
        language_ids = {str(language.id) for language in LANGUAGES if language.code[:2].lower() == self.language}
        result = []
        for name, bible in bibles.items():
            data = self.manager.get_meta_data(name, 'language_id')
            # The ones on the internet only have the chapters which were shown
            if not bible.is_web_bible and (bible is self.media_item.bible or data and str(data.value) in language_ids):
                result.append(bible)
        return result

    def load_texts(self):
        """
        Read the words of the Bibles again if something has changed. This goes on in another thread.
        """
        paths = [Path(bible.path) / bible.file_path for bible in self.get_text_bibles()] if self.is_reading else []
        key = [(path, path.stat().st_mtime_ns) for path in sorted(paths) if path.is_file()]
        if key == self.index_key:
            return
        if self.text_index:
            self.text_index.close()
        self.index_key = key
        self.text_index = VerseTextIndex([path for path, _ in key]) if key else None
        if self.text_index:
            self.text_index.start()

    def get_book_name(self, book_id):
        """
        Get the name of a book which the selected Bible understands, or None if it does not have the book
        """
        bible = self.media_item.bible
        book = bible.get_book_by_book_ref_id(book_id)
        if not book:
            return None
        resource = next((item for item in BiblesResourcesDB.get_books() if item['id'] == book_id), None)
        names = [book.name]
        if resource:
            names += [BibleStrings().BookNames.get(resource['abbreviation'], ''), resource['name']]
        for name in names:
            references = self.manager.parse_ref(bible.name, f'{name} 1') if name else None
            if references and [reference[0] for reference in references] == [book_id]:
                return name
        return None

    def create_candidate(self, reference):
        """
        Create a candidate if the reference exists in the selected Bible

        :param SpokenReference reference: What was heard
        """
        bible = self.media_item.bible
        name = self.get_book_name(reference.book_id)
        if not name:
            return None
        verse_count = bible.get_verse_count(reference.book_id, reference.chapter)
        if not verse_count or any(not 0 < verse <= verse_count for verse in reference.verses):
            return None
        text = f'{name} {reference.chapter}'
        if reference.verses:
            separator = get_reference_separator('sep_r_display' if reference.is_range else 'sep_l_display')
            text += get_reference_separator('sep_v_display') + separator.join(map(str, reference.verses))
        verses = self.manager.get_verses(bible.name, self.manager.parse_ref(bible.name, text), False)
        if not verses:
            return None
        self.references[reference.key] = reference
        return Candidate(reference.key, text, ' '.join(verse.text for verse in verses[:4])[:200], text,
                         reference.confidence)

    def get_phrases(self):
        """
        The names of the books get lost among all the words of the language
        """
        return get_reference_phrases() if self.language == 'it' else ()

    def is_second_needed(self, text):
        """
        Only a sentence with something like a reference
        """
        return may_have_reference(text)

    def choose_text(self, text, second_text):
        """
        The second one, if the first one has lost a reference
        """
        return choose_text(text, second_text)

    def find(self, text, previous_text):
        """
        Find references. "John three" and "verse sixteen" can be two sentences.
        """
        references = find_references(text, self.language)
        if previous_text:
            previous_text = ' '.join(previous_text.split()[-MAX_PREVIOUS_WORDS:])
            known = {reference.key for reference in find_references(previous_text, self.language)}
            joined = [reference for reference in find_references(f'{previous_text} {text}', self.language)
                      if reference.key not in known]
            if len(joined) >= len(references):
                references = joined
        # The last one is what is needed now
        candidates = [self.create_candidate(reference) for reference in reversed(references)]
        candidates = [candidate for candidate in candidates if candidate]
        best = next((candidate for candidate in candidates if candidate.confidence >= MIN_CONFIDENCE), None)
        if not best:
            return self.find_read(text, previous_text) + candidates
        self.chapter, self.chapter_time = self.references[best.key].key[:2], time.monotonic()
        return candidates

    def find_read(self, text, previous_text=''):
        """
        Find the verse which is being read

        :param text: The last sentence
        :param previous_text: The sentence before. Only a part of the verse can be in each of them.
        """
        if not self.text_index or not self.is_reading:
            return []
        if time.monotonic() - self.chapter_time > CHAPTER_TIME:
            self.chapter = None
        verses = self._choose_read(self.text_index.find(text))
        if previous_text and not (verses and self._is_certain(verses[0], verses)):
            joined = f'{previous_text} {text}'
            # It has to go on in the last sentence, or it would be the same one again
            end = min(MAX_WORDS, len(fold(joined).split())) - len(fold(text).split())
            verses = self._choose_read([verse for verse in self.text_index.find(joined) if verse.end > end]) or verses
        if not verses:
            return []
        is_certain = self._is_certain(verses[0], verses)
        if is_certain:
            self.chapter, self.chapter_time = verses[0].reference[:2], time.monotonic()
        candidates = []
        for verse in verses[:1 if is_certain else MAX_RIVALS]:
            confidence = min(1, 0.4 + verse.score) * READ_CONFIDENCE if is_certain else UNCERTAIN
            candidate = self.create_candidate(SpokenReference(
                verse.book_id, verse.chapter, (verse.verse,), False, round(confidence, 2)))
            if candidate:
                self.read_keys.add(candidate.key)
                candidates.append(candidate)
        return candidates

    def _choose_read(self, verses):
        """
        Put the verse first which is being read now. In one sentence there can be several verses of the same chapter,
        and the last one is the one which is needed.

        :param verses: The verses which were found, the best one first
        """
        if not verses:
            return []
        same = [verse for verse in verses if verse.reference[:2] == self.chapter and self._is_enough(verse)]
        # Words which are also in another book belong to the chapter which is being read
        best = same[0] if same and same[0].rank > RIVAL * verses[0].rank else verses[0]
        last = max((verse for verse in verses if verse.reference[:2] == best.reference[:2] and
                    (verse is best or self._is_enough(verse))), key=lambda verse: verse.end)
        chosen = last if last.end > best.end + 3 else best
        return [chosen, *[verse for verse in verses if verse is not chosen]]

    def _is_enough(self, verse):
        """
        Check if a verse is similar enough to what was said
        """
        if verse.reference[:2] == self.chapter:
            return verse.score >= SAME_CHAPTER_SCORE and verse.weight >= SAME_CHAPTER_WEIGHT
        return verse.score >= READ_SCORE and verse.weight >= READ_WEIGHT

    def _is_certain(self, verse, verses):
        """
        Check that a verse is the one which is being read, and not one of several with nearly the same words

        :param verse: The verse
        :param verses: All the verses which were found
        """
        if not self._is_enough(verse):
            return False
        return verse.reference[:2] == self.chapter or not any(
            other.reference[:2] != verse.reference[:2] and other.rank > RIVAL * verse.rank for other in verses)

    def search(self, text):
        """
        Find a reference written by the user
        """
        bible = self.media_item.bible
        verses = self.manager.get_verses(bible.name, self.manager.parse_ref(bible.name, text), False)
        if verses:
            return [Candidate(('typed', text), text, ' '.join(verse.text for verse in verses[:4])[:200], text)]
        candidates = [candidate for candidate in map(self.create_candidate, find_references(text, self.language))
                      if candidate]
        return candidates or self.find_read(text)

    def find_written(self, text):
        """
        Find the references of a line, as in the plan of a service
        """
        candidates = [self.create_candidate(reference) for reference in find_written_references(text)]
        return [candidate for candidate in candidates if candidate]

    def create_item(self, candidate, has_context=False):
        """
        Create the item with the whole chapter, one verse on every slide, so that the verse can be selected in it
        """
        bible = self.media_item.bible
        references = self.manager.parse_ref(bible.name, candidate.item_id) if has_context and bible else None
        if not references or len({reference[:2] for reference in references}) != 1:
            return super().create_item(candidate)
        book_id, chapter, first_verse = references[0][:3]
        verses = self.manager.get_verses(bible.name, [(book_id, chapter, 1, -1)], False)
        if not verses:
            return super().create_item(candidate)
        items = self.media_item.build_list_widget_items(self.media_item.build_display_results(bible, None, verses))
        service_item = self.media_item.build_chapter_item(items)
        numbers = [verse.verse for verse in verses]
        return service_item, numbers.index(first_verse) if first_verse in numbers else 0

    def get_context_key(self, candidate):
        """
        The verses of a chapter share the same item
        """
        bible = self.media_item.bible
        references = self.manager.parse_ref(bible.name, candidate.item_id) if bible else None
        return (bible.name, *references[0][:2]) if references else None

    def replaces(self, new, old):
        """
        A reference with the verses replaces the one of the chapter, and a verse which is read the one before it
        """
        if {new.key, old.key} <= self.read_keys and new.key[:2] == old.key[:2]:
            return True
        new_reference, old_reference = self.references.get(new.key), self.references.get(old.key)
        return new.key == old.key or isinstance(new_reference, SpokenReference) and \
            isinstance(old_reference, SpokenReference) and new_reference.is_more_precise(old_reference)
