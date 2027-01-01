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
Main API views for OpenLP.
"""

import json
import os
from pathlib import Path

from flask import Blueprint, Response, abort, redirect, request, send_from_directory
from openlp.core.api.deploy import BUNDLED_VERSION, get_installed_version
from openlp.core.common.applocation import AppLocation
from openlp.core.common.mime import get_mime_type

main_views = Blueprint('main', __name__)
PAGES_PATH = Path(__file__).parent / 'pages'
# Which web remote a browser has chosen, and for how long it is remembered, in seconds
REMOTE_COOKIE = 'openlp-remote'
COOKIE_TIME = 400 * 24 * 3600


@main_views.route('/')
def remote():
    """
    Serve the web remote of OpenLP. The classic one, which was downloaded, has its own addresses, like /service. Every
    browser can choose which of them it wants to see here.

    :return: The page.
    :rtype: flask.Response
    """
    has_classic = (AppLocation.get_section_data_path('remotes') / 'index.html').is_file()
    chosen = request.args.get('remote')
    if chosen in ('classic', 'new'):
        response = redirect('/service' if chosen == 'classic' and has_classic else '/')
        response.set_cookie(REMOTE_COOKIE, chosen, max_age=COOKIE_TIME, samesite='Lax')
        response.headers['Cache-Control'] = 'no-store'
        return response
    if has_classic and not request.args and request.cookies.get(REMOTE_COOKIE) == 'classic':
        response = redirect('/service')
        response.headers['Cache-Control'] = 'no-store'
        return response
    page = (PAGES_PATH / 'remote.html').read_text(encoding='utf-8').replace('REMOTE_VERSION', BUNDLED_VERSION)
    if has_classic:
        page = page.replace('data-t="classic" hidden>', 'data-t="classic">')
    return Response(page, mimetype='text/html', headers={'Cache-Control': 'no-cache'})


@main_views.route('/main')
def main_view():
    """
    Serve the page which shows what the audience sees, with everything which moves in it

    :return: The page.
    :rtype: flask.Response
    """
    return Response((PAGES_PATH / 'main.html').read_text(encoding='utf-8'), mimetype='text/html',
                    headers={'Cache-Control': 'no-cache'})


@main_views.route('/stage')
@main_views.route('/chords')
def stage_view():
    """
    Serve the page for the musicians and the speakers: the current slide, what comes next and the clock. The page finds
    out by its address whether it shows the chords.

    :return: The page.
    :rtype: flask.Response
    """
    return Response((PAGES_PATH / 'stage.html').read_text(encoding='utf-8'), mimetype='text/html',
                    headers={'Cache-Control': 'no-cache'})


@main_views.route('/<path>')
def index(path):
    """
    Serve the downloaded web remote: its index file or other files from the remotes directory.

    :param path: The path to the file.
    :type path: Path
    :return: The requested file or index.html.
    :rtype: flask.Response
    """
    directory = AppLocation.get_section_data_path('remotes')
    if os.path.isfile(directory / path):
        return send_from_directory(str(directory),
                                   path, mimetype=get_mime_type(path))
    index_path = directory / 'index.html'
    if not index_path.is_file():
        abort(404)
    # What the web remote does not have is added when it is sent, so its files stay as they were downloaded
    page = index_path.read_text(encoding='utf-8')
    # Browsers would keep the number of an old version for a long time
    page = page.replace('assets/version.js"', f'assets/version.js?{get_installed_version()}"')
    page = page.replace('<head>', '<head>\n    <script src="/openlp-login.js"></script>'
                        '<script src="/openlp-texts.js"></script>'
                        '<script src="/remote-extras.js"></script>', 1)
    return Response(page, mimetype='text/html', headers={'Cache-Control': 'no-cache'})


@main_views.route('/remote-extras.js')
def remote_extras():
    """
    Serve what OpenLP adds to the web remote: the menu to change the live song, to translate it and to sing.

    :return: The script.
    :rtype: flask.Response
    """
    return send_from_directory(str(PAGES_PATH), 'remote-extras.js', mimetype='text/javascript')


@main_views.route('/openlp-login.js')
def login_script():
    """
    Serve how the pages keep the login.

    :return: The script.
    :rtype: flask.Response
    """
    return send_from_directory(str(PAGES_PATH), 'login.js', mimetype='text/javascript')


@main_views.route('/openlp-texts.js')
def texts_script():
    """
    Serve the languages of the pages, and which letter this OpenLP uses for each kind of verse: "S" is a verse in
    Italian.

    :return: The script.
    :rtype: flask.Response
    """
    from openlp.plugins.songs.lib import VerseType
    tags = dict(zip(VerseType.translated_tags, VerseType.tags))
    script = (PAGES_PATH / 'translations.js').read_text(encoding='utf-8')
    return Response(f'{script}openlpTexts.tags = {json.dumps(tags)};\n', mimetype='text/javascript',
                    headers={'Cache-Control': 'no-cache'})


@main_views.route('/openlp-connection.js')
def connection_script():
    """
    Serve what tells a page that OpenLP is closed.

    :return: The script.
    :rtype: flask.Response
    """
    return send_from_directory(str(PAGES_PATH), 'connection.js', mimetype='text/javascript')


@main_views.route('/openlp-app-update.js')
def app_update_script():
    """
    Serve what tells the app for Android that there is a newer one.

    :return: The script.
    :rtype: flask.Response
    """
    return send_from_directory(str(PAGES_PATH), 'app-update.js', mimetype='text/javascript')


@main_views.route('/singers')
def singers():
    """
    Serve the page with the words of the whole live song. It does not need a login, as it can not change anything.

    :return: The page.
    :rtype: flask.Response
    """
    return send_from_directory(str(PAGES_PATH), 'singers.html', mimetype='text/html')


@main_views.route('/openlp-singers.apk')
def singers_app():
    """
    Give the app for Android which shows the singers the words and their own sheets. It needs no login, like their page.

    :return: The app.
    :rtype: flask.Response
    """
    return send_from_directory(str(PAGES_PATH), 'openlp-singers.apk', as_attachment=True,
                               mimetype='application/vnd.android.package-archive')


@main_views.route('/openlp-presenter.apk')
def android_app():
    """
    Give the app for Android, which sends the screen. It needs no login, as it contains nothing of this computer.

    :return: The app.
    :rtype: flask.Response
    """
    return send_from_directory(str(PAGES_PATH), 'openlp-presenter.apk', as_attachment=True,
                               mimetype='application/vnd.android.package-archive')


@main_views.route('/presenter')
def presenter():
    """
    Serve the page to show a presentation from a tablet or a phone.

    :return: The page.
    :rtype: flask.Response
    """
    return send_from_directory(str(PAGES_PATH), 'presenter.html', mimetype='text/html')


@main_views.route('/song-editor')
def song_editor():
    """
    Serve the page to create and change songs. It is part of OpenLP, so it works with every version of the web remote.

    :return: The page.
    :rtype: flask.Response
    """
    return send_from_directory(str(PAGES_PATH), 'song-editor.html', mimetype='text/html')


@main_views.route('/assets/<path:path>')
def assets(path):
    """
    Serve assets.

    :param path: The path to the asset file.
    :type path: str
    :return: The asset file.
    :rtype: flask.Response
    """
    directory = AppLocation.get_section_data_path('remotes')
    return send_from_directory(str(directory / 'assets'),
                               path, mimetype=get_mime_type(path))


@main_views.route('/media/<path:path>')
def media(path):
    """
    Serve media files.

    :param path: The path to the media file.
    :type path: str
    :return: The media file.
    :rtype: flask.Response
    """
    directory = AppLocation.get_section_data_path('remotes')
    return send_from_directory(str(directory / 'media'),
                               path, mimetype=get_mime_type(path))


@main_views.route('/stage/<path>/')
def stages(path):
    """
    Serve stage HTML file.

    :param path: The path to the stage directory.
    :type path: Path
    :return: The stage HTML file.
    :rtype: flask.Response
    """
    directory = AppLocation.get_section_data_path('stages')
    return send_from_directory(str(directory / path),
                               'stage.html', mimetype='text/html')


@main_views.route('/stage/<path:path>/<file>')
def stage_assets(path, file):
    """
    Serve stage asset files.

    :param path: The path to the stage directory.
    :type path: Path
    :param file: The asset file name.
    :type file: str
    :return: The stage asset file.
    :rtype: flask.Response
    """
    directory = AppLocation.get_section_data_path('stages')
    return send_from_directory(str(directory / path),
                               file, mimetype=get_mime_type(file))
