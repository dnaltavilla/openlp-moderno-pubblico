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
The :mod:`~openlp.core.lib.logo` module has the logo which stays over everything the projector or the livestream show
"""
import hashlib
import json
import logging
import shutil
from pathlib import Path

from PySide6 import QtCore, QtGui

from openlp.core.common.applocation import AppLocation

log = logging.getLogger(__name__)

# Both have their own picture, place and size
PROJECTOR, NDI = 'projector', 'ndi'
# The smallest and the largest width, in percent of the picture
LEAST_WIDTH, MOST_WIDTH = 2, 100
DEFAULT = {'enabled': False, 'path': '', 'left': 80.0, 'top': 5.0, 'width': 15.0, 'opacity': 100}


def _get_number(value, default, least, most):
    """
    Get a number which is inside of its limits
    """
    if type(value) not in (int, float) or value != value:
        return default
    return min(max(value, least), most)


def get_logo(settings, name):
    """
    Get the settings of a logo

    :param settings: The settings of OpenLP
    :param name: PROJECTOR or NDI
    """
    saved = settings.value(f'core/{name} logo')
    if isinstance(saved, str):
        try:
            saved = json.loads(saved)
        except ValueError:
            saved = None
    saved = saved if isinstance(saved, dict) else {}
    return {'enabled': saved.get('enabled') is True,
            'path': str(saved.get('path') or ''),
            'left': _get_number(saved.get('left'), DEFAULT['left'], 0, 100),
            'top': _get_number(saved.get('top'), DEFAULT['top'], 0, 100),
            'width': _get_number(saved.get('width'), DEFAULT['width'], LEAST_WIDTH, MOST_WIDTH),
            'opacity': _get_number(saved.get('opacity'), DEFAULT['opacity'], 5, 100)}


def save_logo(settings, name, logo):
    """
    Save the settings of a logo. The picture is copied to the data of OpenLP, so it is still there when the user moves
    the file.

    :param settings: The settings of OpenLP
    :param name: PROJECTOR or NDI
    :param logo: The settings of the logo
    """
    path = Path(logo['path']) if logo['path'] else None
    if path and path.is_file():
        folder = AppLocation.get_section_data_path('logos')
        if path.parent != folder:
            try:
                target = folder / f'{hashlib.sha256(path.read_bytes()).hexdigest()[:16]}{path.suffix.lower()}'
                if not target.exists():
                    shutil.copyfile(path, target)
                logo = {**logo, 'path': str(target)}
            except OSError:
                log.exception('The logo could not be copied')
    settings.setValue(f'core/{name} logo', json.dumps(logo))


def load_picture(logo):
    """
    Load the picture of a logo

    :param logo: The settings of the logo
    :return: The picture. It is empty when there is nothing to show.
    """
    if not logo['enabled'] or not logo['path']:
        return QtGui.QImage()
    reader = QtGui.QImageReader(logo['path'])
    reader.setAutoTransform(True)
    picture = reader.read()
    if picture.isNull():
        log.warning('The logo can not be read: %s', reader.errorString())
    return picture


def get_height(width, picture_size, screen_size):
    """
    Get the height which keeps the shape of the picture

    :param width: The width in percent of the screen
    :param QtCore.QSize picture_size: The size of the picture
    :param QtCore.QSize screen_size: The size of the screen
    :return: The height in percent of the screen
    """
    if picture_size.isEmpty() or screen_size.isEmpty():
        return width
    return width * screen_size.width() * picture_size.height() / picture_size.width() / screen_size.height()


def check_place(left, top, width, picture_size, screen_size):
    """
    Keep a logo inside of the screen

    :return: The left, the top, the width and the height in percent
    """
    # As wide as possible is as high as possible for a picture which is higher than the screen
    most = min(MOST_WIDTH, 100 * width / max(get_height(width, picture_size, screen_size), 0.001))
    width = min(max(width, LEAST_WIDTH), max(most, 0.5))
    height = get_height(width, picture_size, screen_size)
    return [round(min(max(0, left), 100 - width), 2), round(min(max(0, top), 100 - height), 2), round(width, 2),
            round(height, 2)]


def get_rect(logo, picture_size, screen_size):
    """
    Get where the logo is

    :param logo: The settings of the logo
    :param QtCore.QSize picture_size: The size of the picture
    :param QtCore.QSize screen_size: The size of the screen
    """
    left, top, width, height = check_place(logo['left'], logo['top'], logo['width'], picture_size, screen_size)
    return QtCore.QRectF(screen_size.width() * left / 100, screen_size.height() * top / 100,
                         screen_size.width() * width / 100, screen_size.height() * height / 100)


def draw_logo(image, logo, picture):
    """
    Draw the logo over a picture

    :param QtGui.QImage image: What is below it
    :param logo: The settings of the logo
    :param QtGui.QImage picture: The logo, from load_picture
    """
    if picture.isNull():
        return
    rect = get_rect(logo, picture.size(), image.size()).toRect()
    # Large pictures only stay clean when they are made smaller in more steps, as this does
    small = picture.scaled(rect.size(), QtCore.Qt.AspectRatioMode.IgnoreAspectRatio,
                           QtCore.Qt.TransformationMode.SmoothTransformation)
    painter = QtGui.QPainter(image)
    painter.setOpacity(logo['opacity'] / 100)
    painter.drawImage(rect.topLeft(), small)
    painter.end()
