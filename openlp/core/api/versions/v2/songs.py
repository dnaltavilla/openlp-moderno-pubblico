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
The songs API v2 endpoints, to search, create and change songs from a remote.

Unlike the other endpoints these always need a login, even when the authentication of the remotes is disabled, and they
do not work until the default password has been changed.
"""
import io
import logging
from functools import wraps

from flask import Blueprint, jsonify, request
from PIL import Image, ImageOps
from PySide6 import QtCore, QtGui

from openlp.core.api.lib import GuiThreadTimeout, get_login_problem, run_in_gui_thread
from openlp.core.common.registry import Registry
from openlp.core.ui.notices import tell

songs_views = Blueprint('songs', __name__)
log = logging.getLogger(__name__)

MAX_REQUEST_SIZE = 2 * 1024 * 1024
MAX_PHOTO_SIZE = 25 * 1024 * 1024
# The photos of some phones, which need a decoder with a licence
HEIC_BRANDS = (b'heic', b'heix', b'heim', b'heis', b'hevc', b'hevx', b'mif1', b'msf1')
MAX_RESULTS = 100


def editor_required(f):
    """
    Only allow users who are logged in with a password of their own. This does not depend on the authentication setting.
    """
    @wraps(f)
    def decorated(*args, **kwargs):
        problem = get_login_problem()
        if problem:
            return jsonify({'error': problem[0]}), problem[1]
        max_size = MAX_PHOTO_SIZE if request.endpoint == 'songs.read_photo' else MAX_REQUEST_SIZE
        if (request.content_length or 0) > max_size:
            return jsonify({'error': 'too-large'}), 413
        plugin = Registry().get('songs_plugin')
        if not plugin or not plugin.is_active():
            tell('plugin-off', plugin='songs')
            return jsonify({'error': 'songs-disabled'}), 503
        try:
            return f(plugin, *args, **kwargs)
        except GuiThreadTimeout:
            return jsonify({'error': 'busy'}), 503
    return decorated


def _save(plugin, song_id=None):
    """
    Create or change a song and convert the outcome to a response
    """
    from openlp.plugins.songs.lib import songstore

    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'error': 'invalid', 'fields': {'song': 'invalid'}}), 422
    try:
        result = run_in_gui_thread(lambda: plugin.media_item.save_remote_song(data, song_id))
    except songstore.SongValidationError as error:
        return jsonify({'error': 'invalid', 'fields': error.errors}), 422
    except songstore.SongConflictError as error:
        return jsonify({'error': error.reason, 'id': error.song_id}), 409
    except songstore.SongNotFoundError:
        return jsonify({'error': 'not-found'}), 404
    except songstore.SongSaveError:
        return jsonify({'error': 'not-saved'}), 500
    if result is None:
        return jsonify({'error': 'open-on-computer'}), 423
    return jsonify(result), 201 if song_id is None else 200


@songs_views.route('/', methods=['GET'])
@editor_required
def search_songs(plugin):
    """
    Search the songs. Without a "text" parameter the first songs are returned.
    """
    text = request.args.get('text', '').strip()
    return jsonify(run_in_gui_thread(lambda: plugin.media_item.find_remote_songs(text, MAX_RESULTS)))


@songs_views.route('/live', methods=['GET'])
@editor_required
def get_live_song(plugin):
    """
    Get the song which is live now, like any other song
    """
    song = run_in_gui_thread(lambda: plugin.media_item.get_live_song())
    if song is None:
        return jsonify({'error': 'no-live-song'}), 404
    return jsonify(song)


@songs_views.route('/<int:song_id>', methods=['GET'])
@editor_required
def get_song(plugin, song_id):
    """
    Get a song with its verses and the revision that is needed to change it
    """
    song = run_in_gui_thread(lambda: plugin.media_item.get_remote_song(song_id))
    if song is None:
        return jsonify({'error': 'not-found'}), 404
    return jsonify(song)


@songs_views.route('/', methods=['POST'])
@editor_required
def create_song(plugin):
    """
    Create a song. A song with the same title is only accepted with "allow_duplicate".
    """
    return _save(plugin)


@songs_views.route('/<int:song_id>', methods=['PUT'])
@editor_required
def change_song(plugin, song_id):
    """
    Change a song. The "revision" has to be the one of the song as it was read.
    """
    return _save(plugin, song_id)


@songs_views.route('/innari', methods=['GET'])
@editor_required
def search_innari(plugin):
    """
    Search the songs of Innari.it. Without a "text" parameter it only tells if this is offered.
    """
    from openlp.plugins.songs.lib import innari

    if not innari.is_offered():
        return jsonify({'is_offered': False, 'songs': []})
    text = request.args.get('text', '').strip()
    try:
        return jsonify({'is_offered': True, 'songs': innari.search(text)[:MAX_RESULTS] if text else []})
    except innari.InnariError as error:
        return jsonify({'error': f'innari-{error.reason}'}), 502


@songs_views.route('/innari', methods=['POST'])
@editor_required
def read_innari_song(plugin):
    """
    Read a song of Innari.it from its "address". Nothing is saved.
    """
    from openlp.plugins.songs.lib import innari

    data = request.get_json(silent=True)
    address = data.get('address') if isinstance(data, dict) else None
    song_id = innari.get_song_id(address) if isinstance(address, str) else None
    if song_id is None or not innari.is_offered():
        return jsonify({'error': 'innari-address'}), 422
    notation = Registry().get('settings_thread').value('songs/chord notation')
    try:
        return jsonify(innari.get_song(song_id, notation=notation, keep_chords=data.get('has_chords') is not False))
    except innari.InnariError as error:
        return jsonify({'error': f'innari-{error.reason}'}), 502


def _get_photo(data):
    """
    Get the image of a request, upright as the camera has seen it

    :param data: The file
    :return: A QImage, which is empty when this is not an image
    """
    content = QtCore.QByteArray(data)
    buffer = QtCore.QBuffer(content)
    buffer.open(QtCore.QIODevice.OpenModeFlag.ReadOnly)
    reader = QtGui.QImageReader(buffer)
    reader.setAutoTransform(True)
    image = reader.read()
    if image.isNull() and data:
        # Some formats of the phones, such as AVIF, are only known by Pillow
        try:
            with Image.open(io.BytesIO(data)) as picture:
                picture = ImageOps.exif_transpose(picture).convert('RGB')
            image = QtGui.QImage(picture.tobytes(), picture.width, picture.height, 3 * picture.width,
                                 QtGui.QImage.Format.Format_RGB888).copy()
        except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
            log.warning('A photo of %d bytes cannot be opened, it starts with %r', len(data), bytes(data[:16]))
    return image


@songs_views.route('/photo', methods=['POST'])
@editor_required
def read_photo(plugin):
    """
    Read the text of the photo in the request, on this computer. Nothing is saved.
    """
    from openlp.plugins.songs.lib import ocr

    if not ocr.is_available():
        return jsonify({'error': 'photo-not-available'}), 503
    data = request.get_data()
    if not data:
        log.warning('A photo without content has arrived')
        return jsonify({'error': 'photo-empty'}), 422
    image = _get_photo(data)
    if image.isNull():
        is_heic = data[4:8] == b'ftyp' and data[8:12] in HEIC_BRANDS
        return jsonify({'error': 'photo-heic' if is_heic else 'photo'}), 422
    try:
        text, doubtful = ocr.read_image(image)
    except ocr.OcrError:
        return jsonify({'error': 'photo-not-read'}), 500
    return jsonify({'text': text, 'doubtful': doubtful})


@songs_views.route('/parse', methods=['POST'])
@editor_required
def parse_song(plugin):
    """
    Recognise the verses of a plain text. Nothing is saved.
    """
    from openlp.plugins.songs.lib.textstructure import parse_text

    data = request.get_json(silent=True)
    if not isinstance(data, dict) or not isinstance(data.get('text'), str):
        return jsonify({'error': 'invalid', 'fields': {'text': 'required'}}), 422
    song = parse_text(data['text'])
    return jsonify({
        'title': song.title,
        'authors': song.authors,
        'verses': [{'type': section.type, 'number': str(section.number), 'text': section.text}
                   for section in song.sections],
        'verse_order': song.verse_order,
        'warnings': [{'code': code, 'section': section} for code, section in song.warnings]
    })
