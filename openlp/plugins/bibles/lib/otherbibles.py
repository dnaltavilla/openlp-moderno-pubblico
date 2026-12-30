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
The verses which are live, in the Bibles of other languages. Whoever reads along in another language gets a real Bible
and not a translation made by a machine.
"""
import logging
import time

from PySide6 import QtCore

from openlp.core.common.i18n import LANGUAGES
from openlp.core.common.mixins import RegistryProperties
from openlp.core.lib.guests import NO_BIBLE
from openlp.core.lib.translation import get_plain_lines
from openlp.core.threading import ThreadWorker, run_thread
from openlp.plugins.bibles.lib import get_reference_separator
from openlp.plugins.bibles.lib.db import BibleDB

log = logging.getLogger(__name__)

THREAD_NAME = 'other_bible'
# How many seconds a chapter which could not be downloaded is left alone
RETRY_TIME = 120


def count_letters(text):
    """
    How many letters of a text are shown. A verse is divided into slides in many ways, but its letters stay the same.

    :param text: The text with its formatting tags
    """
    return sum(character.isalpha() for line in get_plain_lines(text) for character in line)


def find_verses(pages, verses, first):
    """
    Find out which verses are on a part of a slide

    :param pages: How many letters every part of the slide has
    :param verses: The verses of the slide: the number of the book, the chapter, the verse and how many letters it has
    :param first: The number of the part
    :return: The verses, without the letters
    """
    start = sum(pages[:first])
    end = start + pages[first]
    result, position = [], 0
    for *reference, letters in verses:
        if position < end and position + letters > start:
            result.append(tuple(reference))
        position += letters
    return result


class ChapterWorker(ThreadWorker):
    """
    Gets a chapter of a Bible which is on the internet
    """
    finished = QtCore.Signal(object)

    def __init__(self, bible, book_id, chapter):
        """
        :param bible: The Bible
        :param book_id: The number of the book
        :param chapter: The number of the chapter
        """
        super().__init__()
        self.bible = bible
        self.book_name = bible.get_book_by_book_ref_id(book_id).name
        self.key = (bible.name, book_id, chapter)

    def start(self):
        """
        Get it. It is saved in the other thread, to which the database belongs.
        """
        verses = {}
        try:
            result = self.bible.get_chapter(self.book_name, self.key[2])
            if result and result.has_verse_list():
                verses = dict(result.verse_list)
        except Exception:
            log.exception('The chapter could not be downloaded')
        self.finished.emit((self.key, verses))
        self.quit.emit()


class OtherBibles(QtCore.QObject, RegistryProperties):
    """
    Finds the live verses in other Bibles
    """
    # There are new verses
    changed = QtCore.Signal()

    def __init__(self, manager, parent=None):
        """
        :param manager: The manager of the Bibles
        """
        super().__init__(parent)
        self.manager = manager
        self.failed = {}
        self.waiting = []
        self.is_busy = False

    def get_choices(self):
        """
        Get the Bibles of every language. The ones on this computer come before the ones on the internet.

        :return: The names of the Bibles by the code of the language
        """
        result = {}
        bibles = self.manager.get_bibles() or {}
        for name in sorted(bibles, key=lambda name: (bool(bibles[name].is_web_bible), name.lower())):
            code = self.get_language(name)
            if code:
                result.setdefault(code, []).append(name)
        return result

    def get_language(self, name):
        """
        Get the code of the language of a Bible, or an empty text if it is not known

        :param name: The name of the Bible
        """
        data = self.manager.get_meta_data(name, 'language_id') if name in (self.manager.get_bibles() or {}) else None
        try:
            number = int(data.value)
        except (AttributeError, TypeError, ValueError):
            return ''
        return next((language.code[:2].lower() for language in LANGUAGES if language.id == number), '')

    def get_bible_name(self, code):
        """
        Which Bible is used for a language, or None

        :param code: The code of the language
        """
        chosen = self.settings.value('guests/bibles').get(code)
        names = self.get_choices().get(code, [])
        if chosen == NO_BIBLE or not names:
            return None
        return chosen if chosen in names else names[0]

    def is_online(self, code):
        """
        Is the Bible for a language on the internet?

        :param code: The code of the language
        """
        name = self.get_bible_name(code)
        return bool(name and self.manager.get_bibles()[name].is_web_bible)

    def get_references(self, item, row):
        """
        Get the verses which are on a slide

        :param item: The service item
        :param row: The number of the slide
        :return: Tuples with the number of the book, the chapter and the verse
        """
        all_verses = item.data_string.get('verses') if isinstance(item.data_string, dict) else None
        if not all_verses or len(all_verses) != len(item.slides):
            return []
        first = 0
        for verses, count in zip(all_verses, item.page_counts):
            if first <= row < first + count:
                pages = [count_letters(page['text']) for page in item.display_slides[first:first + count]]
                return find_verses(pages, verses, row - first)
            first += count
        return []

    def get_text(self, item, row, code):
        """
        Get the verses of a slide in another language

        :param item: The service item
        :param row: The number of the slide
        :param code: The code of the language
        :return: The lines and where they come from, or None if there is no such Bible or it does not have them
        """
        name = self.get_bible_name(code)
        references = self.get_references(item, row) if name else []
        if not references or any(not reference[0] for reference in references):
            return None
        bible = self.manager.get_bibles()[name]
        # Not the method of the Bible itself: the one of a Bible on the internet stops everything until it has answered
        wanted = [(book, chapter, verse, verse) for book, chapter, verse in references]
        verses = BibleDB.get_verses(bible, wanted, False)
        if not verses:
            return None
        separator = get_reference_separator('sep_v_display')
        places = []
        for verse in verses:
            place = f'{verse.book.name} {verse.chapter}'
            if not places or places[-1][0] != place:
                places.append([place, verse.verse, verse.verse])
            places[-1][2] = verse.verse
        note = '; '.join(f'{place}{separator}{first}' + (f'-{last}' if last != first else '')
                         for place, first, last in places)
        lines = [f'{verse.verse} {" ".join(get_plain_lines(verse.text)).strip()}' for verse in verses]
        return lines, f'{note} · {name}'

    def prepare(self, item, code):
        """
        Download what is missing for an item, so that it is there when it is shown

        :param item: The service item
        :param code: The code of the language
        :return: The verses are there or they are coming. Otherwise somebody has to translate them.
        """
        name = self.get_bible_name(code)
        verses = item.data_string.get('verses') if name and isinstance(item.data_string, dict) else None
        if not verses:
            return False
        bible = self.manager.get_bibles()[name]
        chapters = dict.fromkeys((verse[0], verse[1]) for slide in verses for verse in slide)
        is_there = bool(chapters)
        for book, chapter in chapters:
            key = (name, book, chapter)
            if key in self.waiting or book and BibleDB.get_verse_count(bible, book, chapter):
                continue
            if not book or not bible.is_web_bible or not bible.get_book_by_book_ref_id(book) or \
                    time.monotonic() - self.failed.get(key, -RETRY_TIME) < RETRY_TIME:
                is_there = False
                continue
            self.waiting.append(key)
        self._start_next()
        return is_there

    def _start_next(self):
        """
        Download the next chapter. They come one after the other.
        """
        while self.waiting and not self.is_busy:
            name, book, chapter = self.waiting[0]
            bible = (self.manager.get_bibles() or {}).get(name)
            if not bible:
                self.waiting.pop(0)
                continue
            self.is_busy = True
            worker = ChapterWorker(bible, book, chapter)
            run_thread(worker, f'{THREAD_NAME}_{time.monotonic_ns()}', queued_connections=[
                (worker.finished, self.on_finished)])

    @QtCore.Slot(object)
    def on_finished(self, result):
        """
        A chapter is here, or it could not be downloaded

        :param result: The name of the Bible, the book and the chapter, and the verses
        """
        key, verses = result
        self.is_busy = False
        if key in self.waiting:
            self.waiting.remove(key)
        bible = (self.manager.get_bibles() or {}).get(key[0])
        if not verses:
            self.failed[key] = time.monotonic()
        elif bible and not BibleDB.get_verse_count(bible, key[1], key[2]):
            bible.create_chapter(bible.get_book_by_book_ref_id(key[1]).id, key[2], verses)
        self._start_next()
        # Also when it has failed, so that it is translated
        self.changed.emit()
