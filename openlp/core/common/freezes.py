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
The :mod:`~openlp.core.common.freezes` module writes down where OpenLP was when it did not answer any more. Without this
nothing tells afterwards what has happened.
"""
import faulthandler
import logging
import os
import time
from datetime import datetime

from PySide6 import QtCore

log = logging.getLogger(__name__)

# How long nothing happens until it counts as a freeze, and how often this is checked, in seconds
FREEZE_TIME = 10
BEAT_TIME = 2
# The file begins again when it is bigger, in bytes
MAX_SIZE = 500_000


def keep_previous(path):
    """
    Keep what was written the last time, as it is needed when OpenLP had to be closed by force

    :param Path path: The file, which is about to be written again
    """
    try:
        if path.is_file() and path.stat().st_size:
            path.replace(path.with_name(f'{path.stem}.previous{path.suffix}'))
    except OSError:
        log.debug('The file %s can not be kept', path)


class FreezeRecorder(QtCore.QObject):
    """
    The user interface tells again and again that it is alive. When it does not, the places where all the threads are go
    to a file. The handler of Python does it, which also works when Python itself is waiting.
    """
    def __init__(self, path, parent=None):
        """
        :param Path path: The file
        """
        super().__init__(parent)
        self.path = path
        self.file = None
        self.size = 0
        self.last_time = 0
        self.timer = QtCore.QTimer(self)
        self.timer.setInterval(BEAT_TIME * 1000)
        self.timer.timeout.connect(self.beat)

    def start(self, version):
        """
        Start to watch

        :param version: The version of OpenLP
        """
        try:
            is_big = self.path.is_file() and self.path.stat().st_size > MAX_SIZE
            self.file = self.path.open('w' if is_big else 'a', encoding='utf-8')
            self.write(f'--- OpenLP {version} started')
        except OSError:
            log.exception('Freezes can not be written down')
            self.file = None
            return
        self.last_time = time.monotonic()
        self.beat()
        self.timer.start()

    def write(self, text):
        """
        Write a line with the time
        """
        self.file.write(f'{datetime.now():%Y-%m-%d %H:%M:%S} {text}\n')
        self.file.flush()
        self.size = os.fstat(self.file.fileno()).st_size

    def beat(self):
        """
        The user interface is alive
        """
        faulthandler.cancel_dump_traceback_later()
        now = time.monotonic()
        # Only when something was written, because after the computer has slept the time is long too
        if os.fstat(self.file.fileno()).st_size > self.size:
            self.write(f'--- It went on after {now - self.last_time:.0f} seconds')
            log.warning('The user interface stood still for %.0f seconds, see %s', now - self.last_time, self.path)
        self.last_time = now
        faulthandler.dump_traceback_later(FREEZE_TIME, file=self.file)

    def stop(self):
        """
        OpenLP is being closed
        """
        self.timer.stop()
        faulthandler.cancel_dump_traceback_later()
        if self.file:
            self.write('--- closed')
            self.file.close()
            self.file = None
