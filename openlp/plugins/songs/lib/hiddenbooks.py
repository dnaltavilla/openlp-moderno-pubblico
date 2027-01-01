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
The :mod:`~openlp.plugins.songs.lib.hiddenbooks` module knows which song books the user does not want to see. Their
songs stay in the database and in the services, but they are not listed and nobody finds them.

The list is in the database, so that it always belongs to its song books, also on another computer.
"""
import json
import logging

from sqlalchemy import event, text
from sqlalchemy.exc import SQLAlchemyError

from openlp.plugins.songs.lib.db import SongBook, SongBookEntry

log = logging.getLogger(__name__)

KEY = 'hidden_books'


def read_value(connection, key):
    """
    Read something which belongs to the songs and not to this computer

    :param connection: The session or the connection
    :param key: Its name
    :return: What was written, or None
    """
    try:
        value = connection.execute(text(f'SELECT value FROM metadata WHERE {_get_column(connection)} = :key'),
                                   {'key': key}).scalar()
        return json.loads(value) if isinstance(value, str) else None
    except (SQLAlchemyError, ValueError, TypeError):
        log.debug('%s can not be read', key)
        return None


def write_value(connection, key, value):
    """
    Write something which belongs to the songs and not to this computer

    :param connection: The session or the connection
    :param key: Its name
    :param value: Anything which fits into JSON. What is empty is removed.
    """
    column = _get_column(connection)
    connection.execute(text(f'DELETE FROM metadata WHERE {column} = :key'), {'key': key})
    if value:
        connection.execute(text(f'INSERT INTO metadata ({column}, value) VALUES (:key, :value)'),
                           {'key': key, 'value': json.dumps(value)})


def _read(connection):
    """
    Read the list

    :param connection: The session or the connection
    """
    books = read_value(connection, KEY)
    return {book for book in books if isinstance(book, int)} if isinstance(books, list) else set()


def _get_column(connection):
    """
    "key" is a word of the language of the database, and MySQL has other quotes
    """
    bind = connection.get_bind() if hasattr(connection, 'get_bind') else connection
    return '`key`' if getattr(bind.dialect, 'name', '') == 'mysql' else '"key"'


def _write(connection, books):
    """
    Write the list

    :param connection: The session or the connection
    :param books: The ids of the song books
    """
    write_value(connection, KEY, sorted(books))


def get_hidden_books(manager):
    """
    Get the ids of the song books which are hidden

    :param manager: The manager of the songs database
    """
    return _read(manager.session)


def set_book_hidden(manager, book_id, is_hidden):
    """
    Hide a song book, or show it again

    :param manager: The manager of the songs database
    :param book_id: The id of the song book
    :param is_hidden: Hide it
    """
    books = get_hidden_books(manager)
    _write(manager.session, books | {book_id} if is_hidden else books - {book_id})
    manager.session.commit()


def get_hidden_songs(manager):
    """
    Get the ids of the songs which are hidden: the ones which are only in hidden song books

    :param manager: The manager of the songs database
    """
    books = get_hidden_books(manager)
    if not books:
        return set()
    hidden, shown = set(), set()
    for song_id, book_id in manager.session.query(SongBookEntry.song_id, SongBookEntry.songbook_id):
        (hidden if book_id in books else shown).add(song_id)
    return hidden - shown


@event.listens_for(SongBook, 'after_delete')
def _on_book_deleted(mapper, connection, book):
    """
    The next song book can get the same id
    """
    books = _read(connection)
    if book.id in books:
        _write(connection, books - {book.id})
