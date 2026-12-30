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
This module contains tests for the manager submodule of the Bibles plugin.
"""
from pathlib import Path
from unittest.mock import MagicMock, patch

from openlp.plugins.bibles.lib.db import BibleDB
from openlp.plugins.bibles.lib.manager import BibleManager


def test_delete_bible_by_file_path(settings):
    """
    Test the BibleManager delete_bible method
    """
    # GIVEN: An instance of BibleManager and a mocked bible
    with patch.object(BibleManager, 'reload_bibles'), \
            patch('openlp.plugins.bibles.lib.manager.delete_file', return_value=True) as mocked_delete_file:
        instance = BibleManager(MagicMock())
        # We need to keep a reference to the mock for close_all as it gets set to None later on!
        mocked_close = MagicMock()
        mocked_bible = MagicMock(file_path='KJV.sqlite', path=Path('bibles'),
                                 **{'session.close': mocked_close})
        instance.db_cache = {'KJV': mocked_bible}

        # WHEN: Calling delete_bible with 'KJV'
        result = instance.delete_bible('KJV')

        # THEN: The session should have been closed and set to None, the bible should be deleted, and the result of
        #       the deletion returned.
        assert result is True
        mocked_close.assert_called_once_with()
        assert mocked_bible.session is None
        mocked_delete_file.assert_called_once_with(Path('bibles') / 'KJV.sqlite')


def test_delete_bible_by_name(settings):
    """
    Test the BibleManager delete_bible method
    """
    # GIVEN: An instance of BibleManager and a mocked bible
    with patch.object(BibleManager, 'reload_bibles'), \
            patch('openlp.plugins.bibles.lib.manager.delete_file', return_value=True) as mocked_delete_file:
        instance = BibleManager(MagicMock())
        # We need to keep a reference to the mock for close_all as it gets set to None later on!
        mocked_close = MagicMock()
        mocked_bible = MagicMock(file_path=None, path=Path('bibles'),
                                 **{'session.close': mocked_close})
        mocked_bible.name = 'KJV'
        instance.db_cache = {'KJV': mocked_bible}

        # WHEN: Calling delete_bible with 'KJV'
        result = instance.delete_bible('KJV')

        # THEN: The session should have been closed and set to None, the bible should be deleted, and the result of
        #       the deletion returned.
        assert result is True
        mocked_close.assert_called_once_with()
        assert mocked_bible.session is None
        mocked_delete_file.assert_called_once_with(Path('bibles') / 'KJV.sqlite')


def _create_bible(folder, file_name, name=None, has_book=False):
    """
    Create a real Bible file
    """
    bible = BibleDB(MagicMock(), path=folder, file=Path(file_name))
    if name:
        bible.save_object(bible.BibleMeta(key='name', value=name))
    if has_book:
        bible.save_object(bible.Book(name='Genesis', book_reference_id=1, testament_reference_id=1))
    engine = bible.session.get_bind()
    bible.session.close()
    engine.dispose()


def test_bible_files(settings, tmp_path):
    """
    Test with real files that an empty Bible without a name is removed, that nothing with a content is, and that a
    Bible can be deleted. Windows does not delete files which are still open.
    """
    # GIVEN: A Bible, one which was never imported, and one with books whose name is missing
    folder = tmp_path / 'bibles'
    folder.mkdir()
    with patch('openlp.core.common.applocation.AppLocation.get_data_path', return_value=tmp_path):
        _create_bible(folder, 'Riveduta.sqlite', 'Riveduta', True)
        _create_bible(folder, '..sqlite')
        _create_bible(folder, 'nameless.sqlite', None, True)

        # WHEN: The Bibles are loaded
        manager = BibleManager(MagicMock())

        # THEN: Only the empty one is removed
        assert list(manager.db_cache) == ['Riveduta']
        assert sorted(path.name for path in folder.glob('*.sqlite')) == ['Riveduta.sqlite', 'nameless.sqlite']

        # WHEN: The Bible is deleted
        result = manager.delete_bible('Riveduta')

        # THEN: The file is gone
        assert result is True
        assert [path.name for path in folder.glob('*.sqlite')] == ['nameless.sqlite']
