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
Test finding the live verses in the Bibles of other languages
"""
import threading
from unittest.mock import MagicMock, patch

import pytest

from openlp.core.common.settings import Settings
from openlp.plugins.bibles.lib import otherbibles
from openlp.plugins.bibles.lib.importers import http
from openlp.plugins.bibles.lib.otherbibles import ChapterWorker, OtherBibles, count_letters, find_verses

VERSES = [[43, 3, 16, 10], [43, 3, 17, 20], [43, 3, 18, 5]]


def _bible(name, language, is_web=False):
    """A Bible"""
    bible = MagicMock(is_web_bible=is_web)
    bible.name = name
    bible.language = language
    return bible


@pytest.fixture()
def bibles(settings: Settings):
    """Bibles in some languages"""
    cache = {bible.name: bible for bible in (_bible('Web', '30', True), _bible('King', '30'), _bible('Diodati', '56'),
                                             _bible('Unknown', '99999'), _bible('Empty', None))}
    manager = MagicMock()
    manager.get_bibles.return_value = cache
    manager.get_meta_data.side_effect = lambda name, key: MagicMock(value=cache[name].language)
    return OtherBibles(manager)


def _item(verses, pages):
    """A service item with a slide, which needs some pages"""
    item = MagicMock(slides=[{}], page_counts=[len(pages)], display_slides=[{'text': page} for page in pages])
    item.data_string = {'verses': [verses]}
    return item


def test_count_letters(settings: Settings):
    """Numbers, tags and spaces are not the same everywhere"""
    assert count_letters('{su}3:16&nbsp;{/su}Perché Dio, <br>ha') == 11


@pytest.mark.parametrize('pages, first, numbers', [
    ([35], 0, [16, 17, 18]), ([10, 25], 0, [16]), ([10, 25], 1, [17, 18]), ([15, 20], 0, [16, 17]),
    ([15, 20], 1, [17, 18]), ([12, 12, 11], 1, [17]), ([30, 5, 0], 2, [])])
def test_find_verses(pages: list, first: int, numbers: list):
    """Every part of a slide has its verses, also the ones which go on in the next part"""
    assert [verse[2] for verse in find_verses(pages, VERSES, first)] == numbers


def test_choices(bibles: OtherBibles, settings: Settings):
    """The Bibles on this computer come first, and the user can choose another one or none"""
    assert bibles.get_choices() == {'en': ['King', 'Web'], 'it': ['Diodati']}
    assert bibles.get_bible_name('en') == 'King' and bibles.get_bible_name('fr') is None
    settings.setValue('guests/bibles', {'en': 'Web', 'it': '-'})
    assert bibles.get_bible_name('en') == 'Web' and bibles.is_online('en') and bibles.get_bible_name('it') is None
    settings.setValue('guests/bibles', {'en': 'It was deleted'})
    assert bibles.get_bible_name('en') == 'King' and not bibles.is_online('en')


def test_text(bibles: OtherBibles):
    """The guests see the verses and where they come from"""
    book = MagicMock()
    book.name = 'John'
    verses = [MagicMock(chapter=3, verse=number, text=f' Words {{it}}{number}{{/it}} ', book=book)
              for number in (16, 17)]
    item = _item(VERSES[:2], ['a' * 30])
    with patch.object(otherbibles.BibleDB, 'get_verses', return_value=verses) as mocked_get:
        lines, note = bibles.get_text(item, 0, 'en')
    assert mocked_get.call_args.args[1:] == ([(43, 3, 16, 16), (43, 3, 17, 17)], False)
    assert lines == ['16 Words 16', '17 Words 17'] and note == 'John 3:16-17 · King'


@pytest.mark.parametrize('data', ['', {}, {'bibles': []}, {'verses': [[[None, 3, 16, 30]]]}, {'verses': [[], []]}])
def test_no_text(data, bibles: OtherBibles):
    """An item of an older service does not know its verses, and then there is nothing to show"""
    item = _item([], ['a' * 30])
    item.data_string = data
    assert bibles.get_text(item, 0, 'en') is None
    assert bibles.prepare(item, 'en') is False


def test_download(bibles: OtherBibles, settings: Settings):
    """A chapter from the internet is asked for once, saved, and not asked for again at once when it has failed"""
    settings.setValue('guests/bibles', {'en': 'Web'})
    web = bibles.manager.get_bibles()['Web']
    item, changed = _item(VERSES + [[43, 4, 1, 3]], ['a' * 38]), MagicMock()
    bibles.changed.connect(changed)
    with patch.object(otherbibles, 'run_thread') as mocked_run, patch.object(otherbibles, 'ChapterWorker'), \
            patch.object(otherbibles.BibleDB, 'get_verse_count', return_value=0):
        assert bibles.prepare(item, 'en') and bibles.prepare(item, 'en')
        mocked_run.assert_called_once()
        bibles.on_finished((('Web', 43, 3), {16: 'Words'}))
        assert web.create_chapter.call_args.args[1:] == (3, {16: 'Words'}) and mocked_run.call_count == 2
        bibles.on_finished((('Web', 43, 4), {}))
        assert changed.call_count == 2 and web.create_chapter.call_count == 1 and not bibles.waiting
        assert bibles.prepare(_item([[43, 4, 1, 3]], ['aaa']), 'en') is False and mocked_run.call_count == 2


def test_worker(settings: Settings):
    """Whatever goes wrong with the connection, the answer comes"""
    bible, finished = _bible('Web', '30', True), MagicMock()
    bible.get_book_by_book_ref_id.return_value.name = 'John'
    worker = ChapterWorker(bible, 43, 3)
    worker.finished.connect(finished)
    bible.get_chapter.return_value.verse_list = {1: 'Words'}
    worker.start()
    bible.get_chapter.side_effect = OSError()
    worker.start()
    assert [call.args[0] for call in finished.call_args_list] == [(('Web', 43, 3), {1: 'Words'}), (('Web', 43, 3), {})]


def test_no_window_from_another_thread(settings: Settings):
    """A download in the background does not open a window with an error, which would close OpenLP"""
    with patch.object(http, 'critical_error_message_box') as mocked_box:
        thread = threading.Thread(target=http.send_error_message, args=['download'])
        thread.start()
        thread.join()
        mocked_box.assert_not_called()
        http.send_error_message('download')
        mocked_box.assert_called_once()
