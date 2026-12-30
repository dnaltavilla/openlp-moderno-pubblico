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
The history of a song: its text as it was before every change. It is written whenever a song is saved, no matter from
where, so that a change which was a mistake can be undone later.

It has a file of its own next to the songs, as an older OpenLP does not open a database with a newer structure.
"""
import json
import logging
import sqlite3
from collections import namedtuple
from contextlib import closing
from datetime import datetime
from weakref import WeakKeyDictionary

from sqlalchemy import event, inspect, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, object_session

from openlp.core.common.registry import Registry
from openlp.plugins.songs.lib import clean_song
from openlp.plugins.songs.lib.db import Song

log = logging.getLogger(__name__)

FILE_NAME = 'history.sqlite'
FIELDS = ('title', 'alternate_title', 'lyrics', 'verse_order', 'copyright', 'comments', 'ccli_number')
# The older ones of a song are deleted
MAX_ENTRIES = 50
PENDING = 'openlp-song-history'

# The song as it was until a moment
Entry = namedtuple('Entry', 'id changed data')

# The databases whose changes are kept
_histories = WeakKeyDictionary()


def _to_text(value):
    """
    Get the text of a field, which can be missing and which some importers save as bytes
    """
    return str(value, 'utf-8') if isinstance(value, bytes) else value or ''


class SongHistory:
    """
    Keeps the earlier texts of the songs of one database
    """
    def __init__(self, manager, folder):
        """
        :param manager: The manager of the songs database
        :param Path folder: Where the history is written
        """
        self.manager = manager
        self.path = folder / FILE_NAME
        _histories[manager.session.get_bind()] = self

    def _open(self):
        """
        Open the file, which is created when it is needed
        """
        connection = sqlite3.connect(self.path, timeout=5)
        connection.execute('CREATE TABLE IF NOT EXISTS history (id INTEGER PRIMARY KEY, song_id INTEGER NOT NULL, '
                           'created TEXT NOT NULL, changed TEXT NOT NULL, data TEXT NOT NULL)')
        connection.execute('CREATE INDEX IF NOT EXISTS history_song ON history (song_id, created)')
        return connection

    def add(self, entries):
        """
        Write the texts which have just been replaced. A problem here must never prevent a song from being saved.

        :param entries: A list of tuples with the id of the song, when it was created and its fields
        """
        now = datetime.now().isoformat(timespec='seconds')
        try:
            with closing(self._open()) as connection, connection:
                for song_id, created, data in entries:
                    connection.execute('INSERT INTO history (song_id, created, changed, data) VALUES (?, ?, ?, ?)',
                                       (song_id, created, now, json.dumps(data, ensure_ascii=False)))
                    connection.execute(
                        'DELETE FROM history WHERE song_id = ? AND id NOT IN (SELECT id FROM history WHERE song_id = ? '
                        'ORDER BY id DESC LIMIT ?)', (song_id, song_id, MAX_ENTRIES))
        except (OSError, sqlite3.Error):
            log.exception('Could not write the history of the songs')

    def get_entries(self, song):
        """
        Get the earlier texts of a song, the last one first

        :param song: The song
        """
        if not self.path.is_file():
            return []
        try:
            with closing(self._open()) as connection:
                # The id of a deleted song can be used again by another one, which was created at another time
                rows = connection.execute('SELECT id, changed, data FROM history WHERE song_id = ? AND created = ? '
                                          'ORDER BY id DESC', (song.id, str(song.create_date))).fetchall()
            return [Entry(row[0], datetime.fromisoformat(row[1]), json.loads(row[2])) for row in rows]
        except (OSError, sqlite3.Error, ValueError):
            log.exception('Could not read the history of the songs')
            return []

    def restore(self, song, entry):
        """
        Give a song an earlier text back. The one which it has now becomes a part of the history.

        :param song: The song
        :param entry: What to restore
        :return: Was it saved?
        """
        try:
            for name in FIELDS:
                setattr(song, name, entry.data.get(name, ''))
            clean_song(self.manager, song)
            is_saved = self.manager.save_object(song)
        except (SQLAlchemyError, ValueError):
            log.exception('Could not restore a song')
            is_saved = False
        if not is_saved:
            self.manager.session.rollback()
            return False
        song.init_on_load(True)
        Registry().execute('song_changed', song.id)
        return True


@event.listens_for(Song, 'before_update')
def _before_update(mapper, connection, song):
    """
    Remember what is in the database. The song itself does not always know what it contained before.
    """
    if connection.engine not in _histories:
        return
    changes = {name: inspect(song).attrs[name].history.added for name in FIELDS}
    if not any(changes.values()):
        return
    table = Song.__table__
    row = connection.execute(select(*(table.c[name] for name in (*FIELDS, 'create_date', 'temporary')))
                             .where(table.c.id == song.id)).first()
    if row is None or row.temporary or not row.lyrics:
        return
    data = {name: _to_text(getattr(row, name)) for name in FIELDS}
    if any(added and _to_text(added[0]) != data[name] for name, added in changes.items()):
        object_session(song).info.setdefault(PENDING, []).append(
            (_histories[connection.engine], song.id, str(row.create_date), data))


@event.listens_for(Session, 'after_commit')
def _after_commit(session):
    """
    The songs are saved now
    """
    pending = session.info.pop(PENDING, [])
    for history in {entry[0] for entry in pending}:
        history.add([entry[1:] for entry in pending if entry[0] is history])


@event.listens_for(Session, 'after_soft_rollback')
def _after_rollback(session, previous_transaction):
    """
    Nothing has changed
    """
    session.info.pop(PENDING, None)
