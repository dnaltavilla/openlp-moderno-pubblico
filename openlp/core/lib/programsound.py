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
The :mod:`~openlp.core.lib.programsound` module changes the volume of another program, as the volume mixer of Windows
does. A program which receives the screen of an iPad plays its sound by itself: in this way it is only heard while its
window is live.
"""
import ctypes
import logging
from contextlib import contextmanager
from ctypes import wintypes

from openlp.core.common.platform import is_win

log = logging.getLogger(__name__)

CLSCTX_ALL = 23
RENDER = 0
DEVICE_STATE_ACTIVE = 1
TH32CS_SNAPPROCESS = 2
DEVICE_ENUMERATOR = '{BCDE0395-E52F-467C-8E3D-C4579291692E}'
IID_DEVICE_ENUMERATOR = '{A95664D2-9614-4F35-A746-DE8DB63617E6}'
IID_SESSION_MANAGER = '{77AA99A0-1BD6-484F-8BC7-2C654C9A9B6F}'
IID_SESSION_CONTROL = '{BFB7FF88-7239-4FC9-8FA2-07C950BE9C6D}'
IID_VOLUME = '{87CE5498-68D6-44E5-9215-6DA47EF883D8}'
IID_METER = '{C02216F6-8C67-4B5B-9D00-D008E73E0064}'
# The places of the methods in the interfaces, which never change
QUERY_INTERFACE, RELEASE = 0, 2
ENUMERATE_DEVICES, GET_COUNT, GET_ITEM, ACTIVATE, GET_SESSIONS, GET_PROCESS_ID = 3, 3, 4, 3, 5, 14
SET_VOLUME, GET_VOLUME, SET_MUTE, GET_PEAK = 3, 4, 5, 3


class ProcessEntry(ctypes.Structure):
    """PROCESSENTRY32W"""
    _fields_ = [('size', wintypes.DWORD), ('usage', wintypes.DWORD), ('process_id', wintypes.DWORD),
                ('heap_id', ctypes.c_size_t), ('module_id', wintypes.DWORD), ('threads', wintypes.DWORD),
                ('parent_id', wintypes.DWORD), ('priority', ctypes.c_long), ('flags', wintypes.DWORD),
                ('name', ctypes.c_wchar * 260)]


def _guid(text):
    """
    Convert an identifier to what Windows wants
    """
    guid = (ctypes.c_ubyte * 16)()
    ctypes.oledll.ole32.CLSIDFromString(ctypes.c_wchar_p(text), guid)
    return guid


def _call(interface, index, types, *args):
    """
    Call a method of a COM interface. An error raises OSError.
    """
    table = ctypes.cast(interface, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
    return ctypes.WINFUNCTYPE(ctypes.HRESULT, ctypes.c_void_p, *types)(table[index])(interface, *args)


@contextmanager
def _get(interface, index, types=(), *args):
    """
    Call a method which gives another interface, and release that one at the end
    """
    result = ctypes.c_void_p()
    _call(interface, index, (*types, ctypes.c_void_p), *args, ctypes.byref(result))
    try:
        yield result
    finally:
        table = ctypes.cast(result, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
        ctypes.WINFUNCTYPE(ctypes.c_ulong, ctypes.c_void_p)(table[RELEASE])(result)


def _query(interface, iid):
    """
    Get another interface of the same object
    """
    return _get(interface, QUERY_INTERFACE, (ctypes.c_void_p,), _guid(iid))


def _get_items(collection):
    """
    Go through a collection
    """
    count = ctypes.c_int()
    _call(collection, GET_COUNT, (ctypes.c_void_p,), ctypes.byref(count))
    for index in range(count.value):
        with _get(collection, GET_ITEM, (ctypes.c_int,), index) as item:
            yield item


def _get_sessions(process_ids):
    """
    Go through what some processes play, on every output
    """
    enumerator = ctypes.c_void_p()
    ctypes.oledll.ole32.CoCreateInstance(_guid(DEVICE_ENUMERATOR), None, CLSCTX_ALL, _guid(IID_DEVICE_ENUMERATOR),
                                         ctypes.byref(enumerator))
    with _query(enumerator, IID_DEVICE_ENUMERATOR) as devices:
        # There are two references now, and the first one is not needed
        table = ctypes.cast(enumerator, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
        ctypes.WINFUNCTYPE(ctypes.c_ulong, ctypes.c_void_p)(table[RELEASE])(enumerator)
        with _get(devices, ENUMERATE_DEVICES, (ctypes.c_int, wintypes.DWORD), RENDER, DEVICE_STATE_ACTIVE) as outputs:
            for output in _get_items(outputs):
                with _get(output, ACTIVATE, (ctypes.c_void_p, wintypes.DWORD, ctypes.c_void_p),
                          _guid(IID_SESSION_MANAGER), CLSCTX_ALL, None) as manager, \
                        _get(manager, GET_SESSIONS) as sessions:
                    for session in _get_items(sessions):
                        with _query(session, IID_SESSION_CONTROL) as control:
                            process_id = wintypes.DWORD()
                            _call(control, GET_PROCESS_ID, (ctypes.c_void_p,), ctypes.byref(process_id))
                            if process_id.value in process_ids:
                                yield control


def get_process_of_window(title):
    """
    Find which process a window belongs to

    :param title: The title of the window
    :return: The number of the process, or None
    """
    if not is_win():
        return None
    ctypes.windll.user32.FindWindowW.restype = wintypes.HWND
    window = ctypes.windll.user32.FindWindowW(None, ctypes.c_wchar_p(title))
    process_id = wintypes.DWORD()
    if window:
        ctypes.windll.user32.GetWindowThreadProcessId(wintypes.HWND(window), ctypes.byref(process_id))
    return process_id.value or None


def get_process_of_handle(window):
    """
    Find which process a window belongs to

    :param window: The handle of the window
    :return: The number of the process, or None
    """
    if not is_win() or not window:
        return None
    process_id = wintypes.DWORD()
    ctypes.windll.user32.GetWindowThreadProcessId(wintypes.HWND(window), ctypes.byref(process_id))
    return process_id.value or None


def get_process_family(process_id):
    """
    Find the processes which a process has started, as often one of them plays the sound

    :param process_id: The number of the process
    :return: A set with the numbers, the given one is in it too
    """
    kernel = ctypes.windll.kernel32
    kernel.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    snapshot = wintypes.HANDLE(kernel.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0))
    parents = {}
    entry = ProcessEntry(size=ctypes.sizeof(ProcessEntry))
    try:
        is_found = kernel.Process32FirstW(snapshot, ctypes.byref(entry))
        while is_found:
            parents[entry.process_id] = entry.parent_id
            is_found = kernel.Process32NextW(snapshot, ctypes.byref(entry))
    finally:
        kernel.CloseHandle(snapshot)
    family = {process_id}
    while new := {child for child, parent in parents.items() if parent in family} - family:
        family |= new
    return family


class ProgramSound(object):
    """
    The sound of the program to which a window belongs
    """
    def __init__(self, title='', window=None):
        """
        :param title: The title of the window
        :param window: The handle of the window, when it is known
        """
        self.process_id = get_process_of_handle(window) if window else get_process_of_window(title)
        self.is_failed = False
        # How loud it was, to leave it as it was found
        self.old_volume = None

    def apply(self, volume, is_muted):
        """
        Set the volume. This has to be repeated, as the program can start to play later.

        :param volume: From 0 to 1, or None to leave it as it is
        :param is_muted: Nothing is heard
        :return: How loud it is now, from 0 to 1, or None if it plays nothing
        """
        if not self.process_id or self.is_failed:
            return None
        level = None
        try:
            for session in _get_sessions(get_process_family(self.process_id)):
                with _query(session, IID_VOLUME) as control:
                    if self.old_volume is None:
                        old_volume = ctypes.c_float()
                        _call(control, GET_VOLUME, (ctypes.c_void_p,), ctypes.byref(old_volume))
                        self.old_volume = old_volume.value
                    if volume is not None:
                        _call(control, SET_VOLUME, (ctypes.c_float, ctypes.c_void_p), volume, None)
                    _call(control, SET_MUTE, (wintypes.BOOL, ctypes.c_void_p), is_muted, None)
                with _query(session, IID_METER) as meter:
                    peak = ctypes.c_float()
                    _call(meter, GET_PEAK, (ctypes.c_void_p,), ctypes.byref(peak))
                    level = max(level or 0, peak.value)
        except OSError:
            # The program stays as it is, and can be heard
            log.exception('Unable to change the volume of a program')
            self.is_failed = True
        return level

    def restore(self):
        """
        Leave the program as it was. It is never left muted, as Windows would remember it.
        """
        if self.old_volume is not None:
            self.apply(self.old_volume, False)
            self.old_volume = None
