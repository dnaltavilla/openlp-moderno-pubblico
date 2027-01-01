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
The entrypoint for OpenLP
"""
import atexit
import faulthandler
import logging
import multiprocessing
import sys
import weakref

from openlp.core.lib.audioinput import OPTION, run_reader

if __name__ in ('__main__', 'openlp.__main__') and OPTION in sys.argv[1:2]:
    # This process only reads an audio device. What comes below would take a second, and write to the files of OpenLP.
    sys.exit(run_reader(sys.argv[2:]))

# from OpenGL import GL  # noqa

from openlp.core.app import main  # noqa: E402
from openlp.core.common.applocation import AppLocation  # noqa: E402
from openlp.core.common.freezes import keep_previous  # noqa: E402
from openlp.core.common.path import create_paths  # noqa: E402
from openlp.core.common.platform import is_win  # noqa: E402
from openlp.core.common.registry import Registry  # noqa: E402
from openlp.core.lib.ndi import end_process  # noqa: E402

log = logging.getLogger(__name__)
error_log_file = None


def tear_down_fault_handling():
    """
    When Python exits, close the file we were using for the faulthandler
    """
    global error_log_file  # noqa: F824
    error_log_file.close()


def set_up_fault_handling():
    """
    Set up the Python fault handler
    """
    global error_log_file
    # Create the cache directory if it doesn't exist, and enable the fault handler to log to an error log file
    try:
        create_paths(AppLocation.get_directory(AppLocation.CacheDir))
        error_log_path = AppLocation.get_directory(AppLocation.CacheDir) / 'error.log'
        keep_previous(error_log_path)
        error_log_file = error_log_path.open('wb')
        atexit.register(tear_down_fault_handling)
        faulthandler.enable(error_log_file)
    except OSError:
        log.exception('An exception occurred when enabling the fault handler')
        atexit.unregister(tear_down_fault_handling)
        if error_log_file:
            error_log_file.close()


def end_before_windows_are_deleted(code):
    """
    Let the process end as soon as Python has finished, before Qt deletes the windows. Everything is saved by then, but
    deleting a window waits for the graphics driver: on a busy computer this took more than 20 seconds, or crashed.

    :param code: The exit code
    """
    if Registry().has('web_browser_form') and Registry().get('web_browser_form'):
        # The browser writes the last logins only while it is deleted
        return

    def end():
        if Registry().has('settings'):
            Registry().get('settings').sync()
        weakref.finalize._exitfunc()
        for stream in (sys.stdout, sys.stderr):
            # Without a console there is none
            if stream:
                stream.flush()
        end_process(code)

    # The last one which is registered is the first one to be called, and Qt was registered long ago
    atexit.register(end)


def start():
    """
    Instantiate and run the application.
    """
    set_up_fault_handling()
    # Add support for using multiprocessing from frozen Windows executable (built using PyInstaller),
    # see https://docs.python.org/3/library/multiprocessing.html#multiprocessing.freeze_support
    if is_win():
        multiprocessing.freeze_support()
    try:
        main()
    except SystemExit as error:
        if is_win():
            end_before_windows_are_deleted(error.code)
        raise


if __name__ == '__main__':
    start()                 # pragma: nocover
