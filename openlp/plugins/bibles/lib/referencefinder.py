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
Finds the references of the installed Bible in what was heard
"""
from openlp.core.common.i18n import translate
from openlp.core.ui.listeningform import Candidate, CandidateFinder
from openlp.plugins.bibles.lib import BibleStrings, get_reference_separator
from openlp.plugins.bibles.lib.db import BiblesResourcesDB
from openlp.plugins.bibles.lib.spokenreference import SpokenReference, choose_text, find_references, \
    get_reference_phrases, may_have_reference
from openlp.plugins.bibles.lib.spokenwords import WORDS
from openlp.plugins.bibles.lib.writtenreference import find_written_references

# How many words of the previous sentence can belong to the same reference
MAX_PREVIOUS_WORDS = 12


class ReferenceFinder(CandidateFinder):
    """
    Finds Bible references
    """
    # The languages of which the names of the books and the numbers are known
    languages = ('it', 'en', *WORDS)
    has_context = True

    def __init__(self, media_item):
        """
        :param media_item: The library of the Bibles
        """
        self.media_item = media_item
        self.title = translate('BiblesPlugin.ReferenceFinder', 'Bible Listening')
        self.unavailable_message = translate('BiblesPlugin.ReferenceFinder', 'There is no Bible. Import one first.')
        self.references = {}

    @property
    def manager(self):
        """The manager of the Bibles"""
        return self.media_item.plugin.manager

    def prepare(self):
        """
        A Bible is needed
        """
        return self.media_item.bible is not None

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
        return [candidate for candidate in candidates if candidate]

    def search(self, text):
        """
        Find a reference written by the user
        """
        bible = self.media_item.bible
        verses = self.manager.get_verses(bible.name, self.manager.parse_ref(bible.name, text), False)
        if verses:
            return [Candidate(('typed', text), text, ' '.join(verse.text for verse in verses[:4])[:200], text)]
        candidates = map(self.create_candidate, find_references(text, self.language))
        return [candidate for candidate in candidates if candidate]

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
        A reference with the verses replaces the one of the chapter
        """
        new_reference, old_reference = self.references.get(new.key), self.references.get(old.key)
        return new.key == old.key or isinstance(new_reference, SpokenReference) and \
            isinstance(old_reference, SpokenReference) and new_reference.is_more_precise(old_reference)
