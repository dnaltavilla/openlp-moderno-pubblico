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
Talks with LibreOffice through :mod:`~openlp.plugins.presentations.lib.officebridge`, which runs in its own process. It
works with a LibreOffice which is installed, and with the copy which OpenLP can download.
"""
import ctypes
import json
import logging
import queue
import shutil
import subprocess
import tempfile
import threading
import time
from pathlib import Path

from openlp.core.common import delete_file
from openlp.core.common.applocation import AppLocation
from openlp.core.common.httputils import download_file
from openlp.core.common.path import create_paths
from openlp.core.common.platform import is_macosx, is_win
from openlp.core.display.screens import ScreenList
from openlp.core.threading import ThreadWorker
from openlp.plugins.presentations.lib.presentationcontroller import PresentationDocument

from PySide6 import QtCore

if is_win():
    import ctypes.wintypes

log = logging.getLogger(__name__)

BRIDGE_PATH = Path(__file__).with_name('officebridge.py')
# The official file, with the checksum which is published next to it
OFFICE_URL = 'https://download.documentfoundation.org/libreoffice/stable/26.8.4/win/x86_64/' \
    'LibreOffice_26.8.4_Win_x86-64.msi'
OFFICE_ARCHIVE_URL = 'https://downloadarchive.documentfoundation.org/libreoffice/old/26.8.4.1/win/x86_64/' \
    'LibreOffice_26.8.4.1_Win_x86-64.msi'
OFFICE_SHA256 = 'ee44cbdb322e78eb730ccc4f6a3363443f71918b8ac7970dd3297a44da4588db'
OFFICE_SIZE = 376360960
# Dictionaries and help, which nobody needs to present
UNNEEDED_FOLDERS = ('help', 'readmes', 'share/extensions')
# Answers take milliseconds, but a big file on a slow computer needs more
SHORT_TIMEOUT = 20
LONG_TIMEOUT = 180
# Only the messages which another thread is waiting for
PM_QS_SENDMESSAGE = 0x40 << 16


class OfficeError(Exception):
    """
    LibreOffice does not do what it was asked
    """


def answer_all_windows():
    """
    Handle what other programs are waiting for in this thread, but neither the mouse nor the keyboard nor any event of
    OpenLP
    """
    if is_win():
        # This does not take anything out of the queue, but it handles the messages for which the sender waits
        ctypes.windll.user32.PeekMessageW(ctypes.byref(ctypes.wintypes.MSG()), None, 0, 0, PM_QS_SENDMESSAGE)


def get_office_path():
    """
    Get the folder of the copy which OpenLP can download
    """
    return AppLocation.get_data_path() / 'office'


def find_office():
    """
    Find LibreOffice

    :return: The folder of the program and its Python, or None
    """
    if is_macosx():
        folders = [Path(root) / 'LibreOffice.app' / 'Contents' for root in ('/Applications', Path.home() /
                                                                            'Applications')]
        found = [(folder / 'MacOS', folder / 'Resources' / 'python') for folder in folders]
        return next((pair for pair in found if pair[1].exists()), None)
    if not is_win():
        return None
    folders = [Path(root) / 'LibreOffice' / 'program' for root in (r'C:\Program Files', r'C:\Program Files (x86)')]
    folders.append(get_office_path() / 'program')
    for folder in folders:
        if (folder / 'soffice.exe').is_file() and (folder / 'python.exe').is_file():
            return folder, folder / 'python.exe'
    return None


class OfficeClient(object):
    """
    One LibreOffice in the background. It starts with the first request.
    """
    def __init__(self, name='office-profile'):
        """
        :param name: The folder of the profile. Two clients which run at the same time need two of them.
        """
        self.name = name
        self.process = None
        self.answers = None
        self.last_id = 0
        self.lock = threading.RLock()

    def _start(self):
        """
        Start the process
        """
        office = find_office()
        if not office:
            raise OfficeError('LibreOffice was not found')
        flags = subprocess.CREATE_NO_WINDOW if is_win() else 0
        self.process = subprocess.Popen(
            [str(office[1]), str(BRIDGE_PATH), str(office[0]), str(AppLocation.get_data_path() / self.name)],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, encoding='utf-8',
            creationflags=flags)
        self.answers = queue.Queue()
        threading.Thread(target=self._read, args=(self.process, self.answers), name='office', daemon=True).start()

    @staticmethod
    def _read(process, answers):
        """
        Read the answers. This runs in a thread, as it is not possible to stop to wait for a line.
        """
        for line in process.stdout:
            try:
                answers.put(json.loads(line))
            except ValueError:
                log.warning('Unexpected answer of LibreOffice')
        answers.put(None)

    def _wait(self, timeout):
        """
        Wait for the answer. When a presentation starts Windows tells it to all the windows, and LibreOffice waits until
        they have got it. The ones of OpenLP get it here, or both programs would wait for each other.

        :raises queue.Empty: There is no answer in time
        """
        end = time.monotonic() + timeout
        while True:
            answer_all_windows()
            try:
                return self.answers.get(timeout=0.02)
            except queue.Empty:
                if time.monotonic() > end:
                    raise

    def request(self, method, timeout=SHORT_TIMEOUT, **arguments):
        """
        Ask something, and wait for the answer

        :raises OfficeError: It did not work
        """
        with self.lock:
            if self.process is None or self.process.poll() is not None:
                self._start()
            self.last_id += 1
            try:
                self.process.stdin.write(json.dumps({'id': self.last_id, 'method': method, 'arguments': arguments}) +
                                         '\n')
                self.process.stdin.flush()
                answer = self._wait(timeout)
            except (OSError, queue.Empty) as error:
                log.exception('LibreOffice does not answer')
                self.kill()
                raise OfficeError('LibreOffice does not answer') from error
            if answer is None:
                self.kill()
                raise OfficeError('LibreOffice has closed')
            if 'error' in answer:
                raise OfficeError(answer['error'])
            return answer['result']

    def stop(self):
        """
        Close LibreOffice in order
        """
        with self.lock:
            if self.process and self.process.poll() is None:
                try:
                    self.process.stdin.close()
                    self.process.wait(8)
                except (OSError, subprocess.TimeoutExpired):
                    self.kill()
            self.process = None

    def kill(self):
        """
        End the process and the LibreOffice which it has started
        """
        if self.process and self.process.poll() is None:
            if is_win():
                subprocess.run(['taskkill', '/T', '/F', '/PID', str(self.process.pid)], capture_output=True,
                               creationflags=subprocess.CREATE_NO_WINDOW)
            else:
                self.process.kill()
        self.process = None


class OfficeDocument(PresentationDocument):
    """
    A presentation which LibreOffice shows, with its animations
    """
    def __init__(self, controller, document_path):
        super().__init__(controller, document_path)
        self.client = controller.client
        self.document = None
        self.process = None
        self.slide_count = 0
        self.texts = []
        self.notes = []

    def load_presentation(self):
        """
        Open the file, and make the pictures if there are none
        """
        try:
            data = self.client.request('open', LONG_TIMEOUT, path=str(self.file_path))
            self.document = data['document']
            # The numbers are only valid in this process
            self.process = self.client.process
            self.slide_count, self.texts, self.notes = data['count'], data['texts'], data['notes']
            if self.slide_count and not self.check_thumbnails():
                folder = self.get_temp_folder()
                create_paths(folder)
                paths = self.client.request('export', LONG_TIMEOUT, document=self.document, folder=str(folder),
                                            width=960)
                for number, path in enumerate(paths, 1):
                    self.convert_thumbnail(Path(path), number)
                    delete_file(Path(path))
            self.save_titles_and_notes([' '.join(title.split()) for title in data['titles']], self.notes)
            return self.slide_count > 0
        except (OfficeError, OSError):
            log.exception('Unable to open %s', self.file_path)
            return False

    def _ask(self, method, **arguments):
        """
        Ask something about this document

        :return: The answer, or None if it did not work
        """
        if not self.is_loaded():
            return None
        try:
            return self.client.request(method, document=self.document, **arguments)
        except OfficeError:
            log.exception('LibreOffice: %s', method)
            return None

    def close_presentation(self):
        """
        Close the file
        """
        self._ask('close')
        self.document = None
        self.controller.remove_doc(self)

    def is_loaded(self):
        """
        Is the file open?
        """
        return self.document is not None and self.process is not None and self.process is self.client.process and \
            self.process.poll() is None

    def _get_state(self):
        """
        Where it is now
        """
        return self._ask('get_state') or {'is_running': False, 'slide': 0, 'is_paused': False}

    def is_active(self):
        """
        Is it on the screen?
        """
        return self._get_state()['is_running']

    def is_blank(self):
        """
        Is the screen black?
        """
        return self._get_state()['is_paused']

    def blank_screen(self):
        """
        Make the screen black
        """
        self._ask('blank')

    def unblank_screen(self):
        """
        Show the slide again
        """
        if self.is_blank():
            self._ask('resume')

    def stop_presentation(self):
        """
        Take it away from the screen
        """
        self._ask('stop')

    def start_presentation(self):
        """
        Show it from the beginning
        """
        if self.is_active():
            self.goto_slide(1)
            return
        # The first screen of LibreOffice is the main one, the others follow in their order
        display = 0
        if not self.settings.value('presentations/impress use display setting'):
            screens = list(ScreenList())
            current = ScreenList().current
            others = [screen for screen in screens if not screen.is_primary]
            display = 1 if current.is_primary or current not in others else others.index(current) + 2
        self._ask('start', display=display)

    def get_slide_number(self):
        """
        The current slide, from 1
        """
        return self._get_state()['slide']

    def get_slide_count(self):
        """
        The number of slides
        """
        return self.slide_count

    def goto_slide(self, slide_no):
        """
        Show a slide, from 1
        """
        self._ask('goto', slide=slide_no)

    def next_step(self):
        """
        Go on with the next animation or slide

        :return: Whether it was the end
        """
        return bool((self._ask('next') or {}).get('is_at_end'))

    def previous_step(self):
        """
        Go back one animation or slide

        :return: Whether it was the beginning
        """
        return bool((self._ask('previous') or {}).get('is_at_end'))

    def get_slide_text(self, slide_no):
        """
        The text of a slide, from 1
        """
        return self.texts[slide_no - 1] if 0 < slide_no <= len(self.texts) else ''

    def get_slide_notes(self, slide_no):
        """
        The notes of a slide, from 1
        """
        return self.notes[slide_no - 1] if 0 < slide_no <= len(self.notes) else ''


class OfficeDownloadWorker(ThreadWorker):
    """
    Downloads LibreOffice into the data folder. It is not installed, so no administrator is needed (Windows).
    """
    progress = QtCore.Signal(int)
    finished = QtCore.Signal(bool)

    def __init__(self):
        super().__init__()
        self.is_cancelled = False
        self.last_percent = -1
        # Used by the download
        self.file_size = 0

    def start(self):
        """
        Download, check and unpack. It is there only when it is complete.
        """
        is_ready = False
        try:
            self._download()
            is_ready = not self.is_cancelled
        except Exception:
            if not self.is_cancelled:
                log.exception('Unable to get LibreOffice')
        self.finished.emit(is_ready)
        self.quit.emit()

    def _download(self):
        """
        Do the work
        """
        target = get_office_path()
        create_paths(target.parent)
        with tempfile.TemporaryDirectory(dir=target.parent, prefix='office_', ignore_cleanup_errors=True) as folder:
            package = Path(folder) / 'office.msi'
            for url in (OFFICE_URL, OFFICE_ARCHIVE_URL):
                if download_file(self, url, package, sha256=OFFICE_SHA256) or self.is_cancelled:
                    break
            if self.is_cancelled:
                return
            if not package.is_file() or package.stat().st_size != OFFICE_SIZE:
                raise OfficeError('The download is not complete')
            new_folder = Path(folder) / 'office'
            # "/a" only unpacks. The quotes have to be around the value and not around the whole argument.
            result = subprocess.run(f'msiexec.exe /a "{package}" /qn TARGETDIR="{new_folder}"', timeout=900,
                                    creationflags=subprocess.CREATE_NO_WINDOW)
            if result.returncode or not (new_folder / 'program' / 'soffice.exe').is_file():
                raise OfficeError(f'Unable to unpack LibreOffice ({result.returncode})')
            for name in UNNEEDED_FOLDERS:
                shutil.rmtree(new_folder / name, ignore_errors=True)
            if self.is_cancelled:
                return
            shutil.rmtree(target, ignore_errors=True)
            shutil.move(new_folder, target)

    def update_progress(self, count, block_size):
        """
        Called while downloading. The last part is for unpacking.
        """
        percent = min(90, count * block_size * 90 // OFFICE_SIZE)
        if percent != self.last_percent:
            self.last_percent = percent
            self.progress.emit(percent)

    def stop(self):
        """
        Cancel
        """
        self.is_cancelled = True
