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
The :mod:`~openlp.core.lib.windowpicture` module takes a picture of a window of another program, also when other windows
are in front of it. It only works on Windows.
"""
import ctypes
import logging

from PySide6 import QtGui

from openlp.core.common.platform import is_win

log = logging.getLogger(__name__)

# PW_RENDERFULLCONTENT, without which what the graphics card draws is black
FULL_CONTENT = 2


class BitmapHeader(ctypes.Structure):
    """
    BITMAPINFOHEADER of Windows
    """
    _fields_ = [('size', ctypes.c_uint32), ('width', ctypes.c_int32), ('height', ctypes.c_int32),
                ('planes', ctypes.c_uint16), ('bits', ctypes.c_uint16), ('compression', ctypes.c_uint32),
                ('image_size', ctypes.c_uint32), ('x_pixels', ctypes.c_int32), ('y_pixels', ctypes.c_int32),
                ('colours', ctypes.c_uint32), ('important', ctypes.c_uint32)]


def _get_libraries():
    """
    The functions of Windows with the types of their values. Handles are longer than numbers.
    """
    user, gdi = ctypes.WinDLL('user32'), ctypes.WinDLL('gdi32')
    handle, number, pointer = ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p
    for function, result, values in (
            (user.IsWindow, number, [handle]), (user.IsIconic, number, [handle]),
            (user.GetWindowRect, number, [handle, pointer]), (user.GetDC, handle, [handle]),
            (user.ReleaseDC, number, [handle, handle]), (user.PrintWindow, number, [handle, handle, ctypes.c_uint]),
            (gdi.CreateCompatibleDC, handle, [handle]), (gdi.DeleteDC, number, [handle]),
            (gdi.SelectObject, handle, [handle, handle]), (gdi.DeleteObject, number, [handle]),
            (gdi.CreateDIBSection, handle, [handle, pointer, ctypes.c_uint, pointer, handle, ctypes.c_uint32])):
        function.restype, function.argtypes = result, values
    return user, gdi


def get_window_picture(window):
    """
    Take a picture of a window

    :param window: The handle of the window
    :return: A QPixmap, or None if this is not possible
    """
    image = get_window_image(window)
    return None if image is None else QtGui.QPixmap.fromImage(image)


def get_window_image(window):
    """
    Take a picture of a window. This can be done in every thread.

    :param window: The handle of the window
    :return: A QImage, or None if this is not possible
    """
    if not is_win() or not window:
        return None
    user, gdi = _get_libraries()
    if not user.IsWindow(window) or user.IsIconic(window):
        return None
    edges = (ctypes.c_long * 4)()
    user.GetWindowRect(window, ctypes.byref(edges))
    width, height = edges[2] - edges[0], edges[3] - edges[1]
    if width <= 0 or height <= 0:
        return None
    screen = user.GetDC(None)
    memory = gdi.CreateCompatibleDC(screen)
    # The height is negative because the first line is at the top
    header = BitmapHeader(ctypes.sizeof(BitmapHeader), width, -height, 1, 32)
    data = ctypes.c_void_p()
    bitmap = gdi.CreateDIBSection(screen, ctypes.byref(header), 0, ctypes.byref(data), None, 0)
    try:
        if not bitmap:
            return None
        old = gdi.SelectObject(memory, bitmap)
        is_done = user.PrintWindow(window, memory, FULL_CONTENT)
        gdi.SelectObject(memory, old)
        if not is_done:
            return None
        pixels = ctypes.string_at(data, width * height * 4)
        return _make_image(pixels, width, height)
    finally:
        if bitmap:
            gdi.DeleteObject(bitmap)
        gdi.DeleteDC(memory)
        user.ReleaseDC(None, screen)


def _make_image(pixels, width, height):
    """
    Make a picture which does not need the bytes any more
    """
    return QtGui.QImage(pixels, width, height, width * 4, QtGui.QImage.Format.Format_RGB32).copy()
