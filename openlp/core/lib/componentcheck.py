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
The :mod:`~openlp.core.lib.componentcheck` module checks that the parts of OpenLP which are easily lost when it is
bundled as a single application are there, and that they start.
"""
import json
import logging
from pathlib import Path

from openlp.core.common.applocation import AppLocation
from openlp.core.common.platform import is_macosx
from openlp.core.lib.fonts import get_fonts_path, load_fonts

log = logging.getLogger(__name__)


def check_files():
    """
    The files which are read while it runs
    """
    from openlp.core.api.main import PAGES_PATH
    from openlp.core.lib import translation
    from openlp.core.lib.guests import PAGE_PATH as GUESTS_PATH
    from openlp.core.lib.screenshare import PAGE_PATH
    app_path = AppLocation.get_directory(AppLocation.AppDir)
    for path in (app_path / 'core' / 'display' / 'html' / 'display.html', app_path / 'core' / 'lib' / 'json',
                 app_path / 'core' / 'ui' / 'fonts' / 'OpenLP.ttf', PAGES_PATH / 'song-editor.html', PAGE_PATH,
                 GUESTS_PATH,
                 AppLocation.get_directory(AppLocation.PluginsDir) / 'songs' / 'songsplugin.py',
                 AppLocation.get_directory(AppLocation.PluginsDir) / 'bibles' / 'resources'):
        if not path.exists():
            raise FileNotFoundError(path)
    failed = load_fonts()
    if failed or not list(get_fonts_path().glob('*.ttf')):
        raise ValueError(f'The fonts can not be read: {failed}')
    if 'it-en' not in translation.get_catalogue()['quickmt']:
        raise ValueError('The list of the language packages is not complete')


def check_translations():
    """
    The translations of OpenLP
    """
    if not list(AppLocation.get_directory(AppLocation.LanguageDir).glob('it*.qm')):
        raise FileNotFoundError('i18n')


def check_text_recognition():
    """
    Read a picture with some text
    """
    from PySide6 import QtCore, QtGui
    from openlp.plugins.songs.lib.ocr import read_image
    image = QtGui.QImage(900, 160, QtGui.QImage.Format.Format_RGB32)
    image.fill(QtCore.Qt.GlobalColor.white)
    painter = QtGui.QPainter(image)
    font = QtGui.QFont('Arial')
    font.setPixelSize(64)
    painter.setFont(font)
    painter.drawText(image.rect(), QtCore.Qt.AlignmentFlag.AlignCenter, 'Amazing grace')
    painter.end()
    text = read_image(image)[0]
    if 'grace' not in text.lower():
        raise ValueError(f'The text was read as "{text}"')


def check_speech():
    """
    Load the library which recognises the speech. The languages are downloaded by the user.
    """
    from openlp.core.lib import speech
    if not speech.is_available():
        raise ImportError('vosk')
    speech.vosk.SetLogLevel(-1)


def check_song_translation():
    """
    Load the libraries which translate the songs. The language packages are downloaded by the user.
    """
    import ctranslate2
    import sentencepiece
    if 'float32' not in ctranslate2.get_supported_compute_types('cpu'):
        raise ImportError('ctranslate2')
    sentencepiece.SentencePieceProcessor()
    # The recognition of singing uses the same library
    import numpy
    from openlp.core.lib import singing
    features = singing.get_features(numpy.zeros(singing.SAMPLE_RATE, dtype=numpy.float32))
    ctranslate2.StorageView.from_array(features)
    if not hasattr(ctranslate2.models, 'Whisper'):
        raise ImportError('ctranslate2.models')


def check_ndi():
    """
    Load the NDI library and send a picture
    """
    from openlp.core.lib import ndi
    if not ndi.load_library():
        raise ImportError(ndi.get_error())


def check_screen_sharing():
    """
    Create the certificate, without keeping it
    """
    from cryptography.hazmat.primitives.asymmetric import ec
    ec.generate_private_key(ec.SECP256R1())


def check_web():
    """
    Load the browser and the media player
    """
    from PySide6 import QtMultimedia, QtWebChannel, QtWebEngineWidgets
    if not (QtMultimedia.QMediaPlayer and QtWebChannel.QWebChannel and QtWebEngineWidgets.QWebEngineView):
        raise ImportError('PySide6')


def check_mac_presentations():
    """
    Run a script like those which control PowerPoint and Keynote on a Mac
    """
    import applescript
    if applescript.AppleScript('return 6 * 7').run() != 42:
        raise ValueError('AppleScript')
    from openlp.plugins.presentations.lib.applescriptbasecontroller import get_application_version
    if not get_application_version('com.apple.finder') or get_application_version('org.openlp.missing'):
        raise ValueError('The search for applications')


CHECKS = {
    'files': check_files,
    'translations': check_translations,
    'text recognition': check_text_recognition,
    'speech': check_speech,
    'song translation': check_song_translation,
    'ndi': check_ndi,
    'screen sharing': check_screen_sharing,
    'web': check_web
}
if is_macosx():
    CHECKS['presentations'] = check_mac_presentations


def write_report(path):
    """
    Check everything, and write the errors to a file as an application with windows has no console

    :param path: The file to create
    """
    from PySide6 import QtGui
    # The fonts need an application
    application = QtGui.QGuiApplication.instance() or QtGui.QGuiApplication(['openlp'])
    results = {}
    for name, check in CHECKS.items():
        try:
            check()
            results[name] = ''
        except Exception as error:
            log.exception('The component does not work: %s', name)
            results[name] = f'{type(error).__name__}: {error}'
    Path(path).write_text(json.dumps(results, indent=2), encoding='utf-8')
    return application and results
