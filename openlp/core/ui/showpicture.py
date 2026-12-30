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
The :mod:`~openlp.core.ui.showpicture` module keeps the picture in the live panel the same as what another program, like
PowerPoint, shows to the audience. Its animations run by themselves, so one picture after a click is not enough.
"""
import logging

from PySide6 import QtCore

from openlp.core.api.mainpicture import LastingThread, MainPicture
from openlp.core.lib import image_to_byte
from openlp.core.lib.windowpicture import get_window_image
from openlp.core.ui import HideMode

log = logging.getLogger(__name__)

# The largest picture for the panel and the web pages
SIZE = QtCore.QSize(1280, 720)
# The time between two pictures in milliseconds, while something moves and when nothing has moved for a while
FAST, SLOW = 80, 250
# After so many equal pictures nothing moves any more
MOST_EQUAL = 15


class ShowPicture(QtCore.QObject):
    """
    Takes pictures of the window of the other program while its presentation is live
    """
    # The picture as Base64, and the identifier of the item to which it belongs
    changed = QtCore.Signal(str, object)
    # The whole picture, while a part of it is shown bigger
    taken = QtCore.Signal(object)

    def __init__(self, controller):
        """
        :param controller: The live controller
        """
        super().__init__(controller)
        self.controller = controller
        self.thread = None
        self.job = None
        self.last_pixels = None
        self.equal_count = 0
        self.timer = QtCore.QTimer(self)
        self.timer.timeout.connect(self.take_picture)

    def update(self):
        """
        Something else is live, or another slide or animation: look again, or stop when there is nothing to look at
        """
        if not self.is_needed():
            self.timer.stop()
            self.last_pixels = None
            return
        self.equal_count = 0
        self.timer.start(FAST)

    def is_needed(self):
        """
        Is a presentation of another program shown now?
        """
        item = self.controller.service_item
        return bool(item) and self.controller.is_office_show(item) and \
            self.controller.get_hide_mode() not in (HideMode.Blank, HideMode.Screen, HideMode.Theme)

    def take_picture(self):
        """
        Begin with the next picture, unless the last one is not ready yet
        """
        if self.job and not self.job.done():
            return
        if not self.is_needed():
            self.update()
            return
        item = self.controller.service_item
        window = MainPicture.get_window(item)
        if window:
            # Another thread takes it, so that the user does not have to wait
            self.thread = self.thread or LastingThread('show_picture')
            self.job = self.thread.submit(self.make_picture, window, item.unique_identifier)
        self.timer.start(SLOW if not window or self.equal_count > MOST_EQUAL else FAST)

    def make_picture(self, window, identifier):
        """
        Take the picture, and tell it when it is another one. This runs in another thread.

        :param window: The handle of the window
        :param identifier: The item to which it belongs
        """
        try:
            image = get_window_image(window)
            if image is None or image.isNull():
                return
            if self.controller.zoom.area is not None:
                self.taken.emit(image)
                image = self.controller.zoom.crop(image)
            if image.width() > SIZE.width() or image.height() > SIZE.height():
                image = image.scaled(SIZE, QtCore.Qt.AspectRatioMode.KeepAspectRatio,
                                     QtCore.Qt.TransformationMode.SmoothTransformation)
            pixels = hash(bytes(image.constBits()))
            if pixels == self.last_pixels:
                self.equal_count += 1
                return
            self.last_pixels = pixels
            self.equal_count = 0
            self.changed.emit(image_to_byte(image), identifier)
        except RuntimeError:
            log.debug('OpenLP is being closed')
        except Exception:
            log.exception('Unable to take a picture of the presentation')
