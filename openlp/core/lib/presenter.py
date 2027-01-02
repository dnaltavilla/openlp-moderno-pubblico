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
The :mod:`~openlp.core.lib.presenter` module keeps the presentations which arrive from a tablet or a phone. Every one
is a folder with a picture for every page, so that showing it does not need any other program.
"""
import hashlib
import json
import logging
import re
import secrets
import shutil
import time
from pathlib import Path
from threading import Lock

from PySide6 import QtCore, QtGui

from openlp.core.common import sha256_file_hash
from openlp.core.common.applocation import AppLocation
from openlp.core.common.mixins import RegistryProperties
from openlp.core.common.path import create_paths
from openlp.core.common.registry import Registry

log = logging.getLogger(__name__)

MAX_PAGES = 500
# The longer side of the small pictures
SMALL_SIZE = 480
# These are shown by the program which is on this computer, with their animations
OFFICE_TYPES = ('pptx', 'ppt', 'ppsx', 'pps', 'pptm', 'odp')
IMAGE_TYPES = ('jpg', 'jpeg', 'png', 'webp', 'gif', 'bmp')
NOT_IN_NAMES = r'[\x00-\x1f<>:"/\\|?*]'
ID_PATTERN = re.compile(r'^[0-9a-f]{16}$')
# It is not deleted at once, as somebody may only have made a mistake. In seconds.
KEPT_AFTER_USE = 10 * 60
# What was sent the day before has to be there, but not what everybody has forgotten
KEPT_UNUSED = 7 * 24 * 60 * 60
# Tells that a presentation was shown, and when for the last time
USED_NAME = 'used'
# Pages are made one presentation at a time, so that the computer is free for the live output
_lock = Lock()


class PresentationError(Exception):
    """
    The files can not be shown. The text is a code for the page.
    """
    def __init__(self, code, reason=''):
        """
        :param code: The code
        :param reason: What the other program has said, for the user of the computer
        """
        super().__init__(code)
        self.reason = reason


def get_folder():
    """
    Get the folder with the presentations of the earlier versions, which stay there until the user deletes them
    """
    return AppLocation.get_data_path() / 'presenter'


def get_temporary_folder():
    """
    Get the folder with the presentations, which are deleted after their use. It is not with the data, which can be in a
    folder that is copied to the internet.
    """
    data_path = AppLocation.get_data_path()
    if Registry().get('settings').value('advanced/is portable'):
        return data_path / 'presenter-temporary'
    # Every OpenLP on this computer only deletes its own ones
    name = hashlib.sha256(str(data_path).encode()).hexdigest()[:12]
    return AppLocation.get_directory(AppLocation.CacheDir) / 'presenter' / name


def get_library_folder():
    """
    Get the folder with the files which were added to the library
    """
    return AppLocation.get_data_path() / 'received'


def is_received(path):
    """
    Did a file come from another device? It must not be able to run something on this computer.

    :param Path path: The file
    """
    return any(path.is_relative_to(folder) for folder in (get_folder(), get_temporary_folder(), get_library_folder()))


def get_presentation_path(presentation_id):
    """
    Get the folder of a presentation, or None if it does not exist

    :param presentation_id: The id, which comes from the network
    """
    if not isinstance(presentation_id, str) or not ID_PATTERN.match(presentation_id):
        return None
    for folder in (get_temporary_folder(), get_folder()):
        if (folder / presentation_id / 'presentation.json').is_file():
            return folder / presentation_id
    return None


def get_slide_path(presentation_id, number, is_small=False):
    """
    Get the picture of a page, or None if it does not exist

    :param presentation_id: The id of the presentation
    :param int number: The number of the page, from 1
    :param is_small: Get the small picture
    """
    folder = get_presentation_path(presentation_id)
    path = folder / f'{"small" if is_small else "slide"}{number:04d}.jpg' if folder else None
    return path if path and path.is_file() else None


def get_presentation(presentation_id):
    """
    Get the id, the title, the number of pages and the notes of a presentation, or None if it does not exist
    """
    path = get_presentation_path(presentation_id)
    if path is None:
        return None
    try:
        data = json.loads((path / 'presentation.json').read_text(encoding='utf-8'))
        return {'id': presentation_id, 'title': str(data['title']), 'count': int(data['count']),
                'notes': [str(note) for note in data.get('notes', [])], 'file': data.get('file'),
                'is_temporary': path.parent == get_temporary_folder(), 'saved': data.get('saved')}
    except (OSError, ValueError, KeyError, TypeError):
        log.exception('Unable to read the presentation %s', presentation_id)
        return None


def get_presentations():
    """
    Get all the presentations, the last one first
    """
    paths = [path for folder in (get_temporary_folder(), get_folder()) if folder.is_dir()
             for path in folder.iterdir() if get_presentation_path(path.name) == path]
    paths.sort(key=lambda path: (path / 'presentation.json').stat().st_mtime, reverse=True)
    return [data for data in (get_presentation(path.name) for path in paths) if data]


def _delete_thumbnails(folder):
    """
    Delete the pictures which the plugin has made of a file. The library still uses those of a file which is there too.

    :param folder: The folder of the presentation
    """
    data = get_presentation(folder.name)
    if not data or not data['file'] or data['saved'] or not (folder / data['file']).is_file():
        return
    name = sha256_file_hash(folder / data['file'])
    # Every program has a folder of its own there
    for path in list(AppLocation.get_section_data_path('presentations').glob(f'*/{name}')) if name else ():
        shutil.rmtree(path, ignore_errors=True)


def delete_presentation(presentation_id):
    """
    Delete the copy of a presentation

    :return: Whether it was there
    """
    path = get_presentation_path(presentation_id)
    if path is None:
        return False
    _delete_thumbnails(path)
    shutil.rmtree(path, ignore_errors=True)
    return True


def set_used(presentation_id):
    """
    Remember that a presentation is shown now
    """
    path = get_presentation_path(presentation_id)
    if path and path.parent == get_temporary_folder():
        try:
            (path / USED_NAME).touch()
        except OSError:
            log.exception('Unable to mark the presentation %s', presentation_id)


def clean_up(used_ids, is_closing=False):
    """
    Delete the presentations whose use has ended

    :param used_ids: The ids of those which are on the screen, paused or in the service
    :param is_closing: OpenLP is closed, so that nobody goes on with those which were shown
    """
    folder = get_temporary_folder()
    now = time.time()
    for path in list(folder.iterdir()) if folder.is_dir() else []:
        if not ID_PATTERN.match(path.name):
            continue
        try:
            if path.name in used_ids and not is_closing:
                set_used(path.name)
                continue
            marker = path / USED_NAME
            if marker.is_file():
                is_over = is_closing or now - marker.stat().st_mtime > KEPT_AFTER_USE
            else:
                is_over = now - path.stat().st_mtime > KEPT_UNUSED
            if is_over:
                _delete_thumbnails(path)
                # Another program can have a file open for a moment. What is left goes away the next time.
                shutil.rmtree(path, ignore_errors=True)
                if path.exists():
                    marker.touch()
        except OSError:
            log.exception('Unable to delete the presentation %s', path.name)


class PresentationCleaner(QtCore.QObject, RegistryProperties):
    """
    Deletes the presentations after their use, while OpenLP runs and when it is closed
    """
    def __init__(self):
        super().__init__()
        self.timer = QtCore.QTimer(self)
        self.timer.setInterval(60 * 1000)
        self.timer.timeout.connect(self.clean_up)
        self.timer.start()

    def get_used_ids(self):
        """
        Get the ids of the presentations which are still needed
        """
        items = [self.live_controller.service_item, self.live_controller.paused_item,
                 self.preview_controller.service_item]
        items += [entry['service_item'] for entry in self.service_manager.service_items]
        return {get_presentation_id(item) for item in items} - {None}

    def clean_up(self):
        """
        Delete what is not needed any more
        """
        clean_up(self.get_used_ids())


def _get_free_path(folder, name):
    """
    Get a path in a folder which does not exist yet

    :param folder: The folder
    :param name: The name of the file or of the folder which is wanted
    """
    path, number = folder / name, 1
    while path.exists():
        number += 1
        path = folder / f'{Path(name).stem} ({number}){Path(name).suffix}'
    return path


def save_to_library(presentation_id):
    """
    Add a presentation to the library of OpenLP, where it stays. This runs in the thread of the user interface.

    :param presentation_id: The id
    :return: The name of the plugin which has it now, or None if the presentation does not exist
    :raises PresentationError: It can not be added
    """
    data = get_presentation(presentation_id)
    if data is None:
        return None
    if data['saved']:
        return data['saved']
    folder = get_presentation_path(presentation_id)
    manager = Registry().get('plugin_manager')
    plugins = {name: manager.get_plugin_by_name(name) for name in ('presentations', 'images')}
    original = folder / data['file'] if data['file'] else next(folder.glob('*.pdf'), None)
    plugin = plugins['presentations']
    if original and plugin and plugin.is_active() and plugin.media_item.find_controller_by_type(original):
        sources, target = [original], None
    elif data['file']:
        raise PresentationError(get_office_problem() or 'no-office')
    else:
        # The pages are pictures already
        plugin = plugins['images']
        if not plugin or not plugin.is_active():
            raise PresentationError('images-off')
        sources = [get_slide_path(presentation_id, number) for number in range(1, data['count'] + 1)]
        name = re.sub(NOT_IN_NAMES, ' ', data['title']).strip(' .') or 'OpenLP'
        target = _get_free_path(get_library_folder(), name)
    copies = []
    try:
        create_paths(target or get_library_folder())
        for source in filter(None, sources):
            copies.append(target / source.name if target else _get_free_path(get_library_folder(), source.name))
            shutil.copyfile(source, copies[-1])
        plugin.media_item.add_received_files(copies, target.name if target else None)
        content = json.loads((folder / 'presentation.json').read_text(encoding='utf-8'))
        (folder / 'presentation.json').write_text(json.dumps({**content, 'saved': plugin.name}), encoding='utf-8')
    except OSError as error:
        log.exception('Unable to add the presentation to the library')
        raise PresentationError('not-saved') from error
    return plugin.name


def _get_pdf_pages(path, size):
    """
    Draw the pages of a PDF, one after the other

    :param path: The file
    :param QtCore.QSize size: The size of the screen
    """
    from PySide6.QtPdf import QPdfDocument

    document = QPdfDocument(None)
    try:
        error = document.load(str(path))
        if error == QPdfDocument.Error.IncorrectPassword or error == QPdfDocument.Error.UnsupportedSecurityScheme:
            raise PresentationError('password')
        if error != QPdfDocument.Error.None_ or not document.pageCount():
            raise PresentationError('damaged')
        if document.pageCount() > MAX_PAGES:
            raise PresentationError('too-many-pages')
        for number in range(document.pageCount()):
            page_size = document.pagePointSize(number)
            if page_size.isEmpty():
                raise PresentationError('damaged')
            page_size = page_size.scaled(QtCore.QSizeF(size), QtCore.Qt.AspectRatioMode.KeepAspectRatio).toSize()
            page = document.render(number, page_size)
            # A page has no color where nothing is written
            image = QtGui.QImage(page_size, QtGui.QImage.Format.Format_RGB32)
            image.fill(QtCore.Qt.GlobalColor.white)
            painter = QtGui.QPainter(image)
            painter.drawImage(0, 0, page)
            painter.end()
            yield image
    finally:
        document.close()


def _get_picture(path, size):
    """
    Read a picture, turned as it was taken

    :param path: The file
    :param QtCore.QSize size: The size of the screen
    """
    reader = QtGui.QImageReader(str(path))
    reader.setAutoTransform(True)
    # The name does not matter, what is inside does
    reader.setDecideFormatFromContent(True)
    if bytes(reader.format()).decode() not in IMAGE_TYPES:
        raise PresentationError('damaged')
    image = reader.read()
    if image.isNull():
        raise PresentationError('damaged')
    if image.width() > size.width() or image.height() > size.height():
        image = image.scaled(size, QtCore.Qt.AspectRatioMode.KeepAspectRatio,
                             QtCore.Qt.TransformationMode.SmoothTransformation)
    if image.hasAlphaChannel():
        opaque = QtGui.QImage(image.size(), QtGui.QImage.Format.Format_RGB32)
        opaque.fill(QtCore.Qt.GlobalColor.black)
        painter = QtGui.QPainter(opaque)
        painter.drawImage(0, 0, image)
        painter.end()
        return opaque
    return image


def get_office_plugin():
    """
    Get the plugin which shows PowerPoint files, or None if it is off or if there is no program for them
    """
    manager = Registry().get('plugin_manager')
    plugin = manager.get_plugin_by_name('presentations') if manager else None
    if not plugin or not plugin.is_active() or not plugin.media_item.find_controller_by_type(Path('a.pptx')):
        return None
    return plugin


def get_office_problem():
    """
    Tell why PowerPoint files can not be shown, as each reason is solved in another place

    :return: "plugin-off" when the plugin for presentations is off, "no-office" when no program can open them, or None
    """
    if get_office_plugin():
        return None
    manager = Registry().get('plugin_manager')
    plugin = manager.get_plugin_by_name('presentations') if manager else None
    return 'plugin-off' if plugin and not plugin.is_active() else 'no-office'


def prepare(presentation_id):
    """
    Start the program which shows a presentation, so that the user interface does not have to wait for it

    :param str presentation_id: The id
    """
    data = get_presentation(presentation_id)
    plugin = get_office_plugin() if data and data['file'] else None
    if plugin:
        media_item = plugin.media_item
        controller = media_item.controllers.get(media_item.find_controller_by_type(Path(data['file'])))
        if hasattr(controller, 'warm_up'):
            controller.warm_up()


def _load_in_gui_thread(controller, path, folder):
    """
    Let a program draw the pages which can only be used in the thread of the user interface

    :param controller: The controller of the program
    :param path: The file
    :param folder: The folder of the presentation
    :return: The pictures, the notes, and why there are none
    """
    from openlp.core.api.lib import run_in_gui_thread

    def load():
        document = controller.add_document(path)
        try:
            if not document.load_presentation():
                return [], [], getattr(document, 'problem', '')
            count = document.get_slide_count()
            notes = document.get_titles_and_notes()[1]
            if hasattr(document, 'export_pages'):
                return document.export_pages(folder, 1280), notes, ''
            return [document.get_thumbnail_path(number, True) for number in range(1, count + 1)], notes, ''
        finally:
            document.close_presentation()

    return run_in_gui_thread(load, 120)


def _get_office_pages(path, folder, data):
    """
    Let the other program draw the pages, and keep the file and the notes

    :param path: The file
    :param folder: The folder of the presentation
    :param dict data: Where the notes are written
    """
    plugin = get_office_plugin()
    if not plugin:
        raise PresentationError(get_office_problem() or 'no-office')
    media_item = plugin.media_item
    first = media_item.find_controller_by_type(path)
    suffix = path.suffix[1:].lower()
    # When a program can not open the file, another one which is installed may do it
    names = [first] + [name for name, other in media_item.controllers.items() if name != first and other.enabled() and
                       suffix in [*other.supports, *other.also_supports]]
    paths, problem = [], ''
    for name in names:
        controller = media_item.controllers[name]
        if hasattr(controller, 'load_in_background'):
            paths, data['notes'] = controller.load_in_background(path, folder)
        else:
            paths, data['notes'], reason = _load_in_gui_thread(controller, path, folder)
            problem = problem or reason
        if paths and all(paths):
            break
        log.warning('%s has not opened the presentation', name)
    if not paths or not all(paths):
        raise PresentationError('office-failed', problem) if problem else PresentationError('damaged')
    if len(paths) > MAX_PAGES:
        raise PresentationError('too-many-pages')
    for picture in paths:
        image = QtGui.QImage(str(picture))
        if image.isNull():
            raise PresentationError('damaged')
        if Path(picture).parent == folder:
            # They are saved again, in the format of the tablet
            Path(picture).unlink()
        yield image


def add_presentation(files, title, size):
    """
    Make a presentation. This does not need the thread of the user interface.

    :param files: A list with the path and the original name of every file: one PDF or PowerPoint file, or one or more
        pictures
    :param title: The title, or an empty text for the name of the file
    :param QtCore.QSize size: The size of the screen
    :return: The presentation, as from get_presentation
    :raises PresentationError: The files can not be used
    """
    suffixes = [Path(name).suffix.lower().lstrip('.') for _, name in files]
    if not files:
        raise PresentationError('no-files')
    is_office = len(files) == 1 and suffixes[0] in OFFICE_TYPES
    if not (suffixes == ['pdf'] or is_office or all(suffix in IMAGE_TYPES for suffix in suffixes)):
        raise PresentationError('wrong-type')
    if len(files) > MAX_PAGES:
        raise PresentationError('too-many-pages')
    title = ' '.join((title or Path(files[0][1]).stem).split())[:100] or 'OpenLP'
    presentation_id = secrets.token_hex(8)
    folder = get_temporary_folder() / presentation_id
    # The name is the title which the operator sees
    name = re.sub(NOT_IN_NAMES, ' ', title).strip(' .') or 'OpenLP'
    with _lock:
        create_paths(folder)
        try:
            count = 0
            data = {}
            if suffixes == ['pdf']:
                pages = _get_pdf_pages(files[0][0], size)
                # Only the library needs it, if the user wants to keep it
                shutil.copyfile(files[0][0], folder / f'{name}.pdf')
            elif is_office:
                data['file'] = f'{name}.{suffixes[0]}'
                source = folder / data['file']
                shutil.copyfile(files[0][0], source)
                pages = _get_office_pages(source, folder, data)
            else:
                pages = (_get_picture(path, size) for path, _ in files)
            for image in pages:
                count += 1
                small = image.scaled(SMALL_SIZE, SMALL_SIZE, QtCore.Qt.AspectRatioMode.KeepAspectRatio,
                                     QtCore.Qt.TransformationMode.SmoothTransformation)
                if not image.save(str(folder / f'slide{count:04d}.jpg'), 'jpg', 92) or \
                        not small.save(str(folder / f'small{count:04d}.jpg'), 'jpg', 80):
                    raise PresentationError('not-saved')
            # This is the last file, so that a presentation which is not complete is never shown
            (folder / 'presentation.json').write_text(
                json.dumps({'title': title, 'count': count, **data}), encoding='utf-8')
        except OSError as error:
            log.exception('Unable to save the presentation')
            shutil.rmtree(folder, ignore_errors=True)
            raise PresentationError('not-saved') from error
        except PresentationError:
            shutil.rmtree(folder, ignore_errors=True)
            raise
    return get_presentation(presentation_id)


def build_service_item(presentation_id):
    """
    Make the slides of a presentation, or None if it does not exist

    :param presentation_id: The id of the presentation
    """
    from openlp.core.lib import ItemCapabilities, ServiceItemContext
    from openlp.core.lib.serviceitem import ServiceItem

    data = get_presentation(presentation_id)
    if data is None:
        return None
    if data['file']:
        plugin = get_office_plugin()
        item = ServiceItem(plugin)
        item.add_icon()
        path = get_presentation_path(presentation_id) / data['file']
        if not plugin or not plugin.media_item.generate_slide_data(item, file_path=path, remote=True,
                                                                   context=ServiceItemContext.Live):
            return None
        item.title = data['title']
        return item
    item = ServiceItem()
    item.name = 'images'
    item.title = data['title']
    # Pictures do not need a theme
    item.theme = -1
    for capability in (ItemCapabilities.CanPreview, ItemCapabilities.CanLoop, ItemCapabilities.ProvidesOwnTheme,
                       ItemCapabilities.CanEditTitle, ItemCapabilities.HasThumbnails):
        item.add_capability(capability)
    for number in range(1, data['count'] + 1):
        path, small_path = (get_slide_path(presentation_id, number, is_small) for is_small in (False, True))
        if path and small_path:
            item.add_from_image(path, data['title'], thumbnail=small_path)
    item.add_icon()
    item.validate_item()
    return item if item.slides else None


def get_presentation_id(item):
    """
    Get the id of the presentation of an item, or None if it is something else

    :param item: The service item, or None
    """
    if not item or not item.slides or not (item.is_image() or item.is_command()):
        return None
    path = Path(item.slides[0]['path'])
    if item.is_command():
        # Here the path is the one of the folder
        path /= item.slides[0]['title']
    return path.parent.name if path.parent.parent in (get_folder(), get_temporary_folder()) else None
