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
The :mod:`~openlp.core.ui.samples` module contains songs and Bibles in languages which are not among the samples that
can be downloaded. They are made with `scripts/make_italian_samples.py`.
"""
import hashlib
import json
import logging
import lzma

from openlp.core.common.applocation import AppLocation

log = logging.getLogger(__name__)


def _get_folder():
    """
    Get the folder with the samples
    """
    return AppLocation.get_directory(AppLocation.AppDir) / 'core' / 'ui' / 'samples'


def get_samples():
    """
    Get the list of the samples

    :return: A dictionary with the lists "songs" and "bibles"
    """
    try:
        return json.loads((_get_folder() / 'index.json').read_text('utf-8'))
    except (OSError, ValueError):
        log.exception('Could not read the samples')
        return {'songs': [], 'bibles': []}


def get_sample_path(file_name):
    """
    Get the packed file of a sample

    :param file_name: The name of the sample
    :return: The path, or None if OpenLP does not come with this sample
    """
    path = _get_folder() / f'{file_name}.xz'
    return path if path.is_file() else None


def unpack_sample(file_name, destination, sha256):
    """
    Unpack a sample

    :param file_name: The name of the sample
    :param destination: The file to write
    :param sha256: The hash of the unpacked file
    :return: Whether it worked
    """
    try:
        data = lzma.decompress(get_sample_path(file_name).read_bytes())
        if hashlib.sha256(data).hexdigest() != sha256:
            log.error('The sample %s is damaged', file_name)
            return False
        destination.write_bytes(data)
    except (OSError, lzma.LZMAError):
        log.exception('Could not unpack the sample %s', file_name)
        return False
    return True
