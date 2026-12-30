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
The :mod:`~openlp.plugins.presentations.lib.comfilter` module lets OpenLP try again when PowerPoint is busy.

While it starts a video or changes the slide PowerPoint rejects what other programs ask ("Call was rejected by callee").
Windows gives up at once, unless the program has a filter which tells it to try again.
"""
import ctypes
import logging
import time
from contextlib import contextmanager

import pythoncom
import pywintypes
from win32com.client.dynamic import CDispatch

log = logging.getLogger(__name__)

# RPC_E_CALL_REJECTED and RPC_E_SERVERCALL_RETRYLATER
BUSY_ERRORS = (-2147418111, -2147417846)
# How long a command is tried again, in milliseconds
PATIENCE = 4000
RETRY_DELAY = 100
# After this has not helped, the next commands do not wait either for this time, in seconds. Otherwise OpenLP would
# stand still for the time of all of them together.
REST_TIME = 5
E_NOINTERFACE = -2147467262
IID_UNKNOWN = '{00000000-0000-0000-C000-000000000046}'
IID_MESSAGE_FILTER = '{00000016-0000-0000-C000-000000000046}'

_patience = PATIENCE
_rest_until = 0
_filter = None


def is_busy(error):
    """
    Is this the error of a program which is only busy? pywin32 can make another error of it.
    """
    while error is not None:
        if isinstance(error, pywintypes.com_error) and getattr(error, 'hresult', None) in BUSY_ERRORS:
            return True
        if isinstance(error, AttributeError) and _was_refused(error):
            return True
        error = error.__cause__ or error.__context__
    return False


def _was_refused(error):
    """
    When a program refuses to tell the number of a name pywin32 says that the name does not exist, without the reason.
    So the program is asked again.

    :param error: The AttributeError
    """
    if not error.name or not isinstance(error.obj, CDispatch):
        return False
    try:
        with no_patience():
            error.obj._oleobj_.GetIDsOfNames(0, error.name)
    except pywintypes.com_error as reason:
        return getattr(reason, 'hresult', None) in BUSY_ERRORS
    # The name exists, so it was busy a moment ago
    return True


@contextmanager
def no_patience():
    """
    Do not wait for what is not important, as it is asked again soon
    """
    global _patience
    old, _patience = _patience, 0
    try:
        yield
    finally:
        _patience = old


def _make_filter():
    """
    Make the object which Windows asks. It is an IMessageFilter, which pywin32 does not have.
    """
    pointer, number = ctypes.c_void_p, ctypes.c_ulong

    def query_interface(this, iid, result):
        """The only interfaces which it has"""
        is_known = str(pywintypes.IID(ctypes.string_at(iid, 16), True)).upper() in (IID_UNKNOWN, IID_MESSAGE_FILTER)
        result[0] = this if is_known else None
        return 0 if is_known else E_NOINTERFACE

    def retry_rejected_call(this, task, elapsed, kind):
        """How long to wait before the next try, or -1 to give up"""
        global _rest_until
        now = time.monotonic()
        if now < _rest_until:
            return -1
        if elapsed < _patience:
            return RETRY_DELAY
        if _patience:
            _rest_until = now + REST_TIME
        return -1

    methods = [
        (ctypes.WINFUNCTYPE(ctypes.c_long, pointer, pointer, ctypes.POINTER(pointer)), query_interface),
        # It is there as long as OpenLP, so nobody has to count who uses it
        (ctypes.WINFUNCTYPE(number, pointer), lambda this: 1),
        (ctypes.WINFUNCTYPE(number, pointer), lambda this: 1),
        # HandleInComingCall: SERVERCALL_ISHANDLED
        (ctypes.WINFUNCTYPE(number, pointer, number, pointer, number, pointer), lambda *_: 0),
        (ctypes.WINFUNCTYPE(ctypes.c_long, pointer, pointer, number, number), retry_rejected_call),
        # MessagePending: PENDINGMSG_WAITDEFPROCESS
        (ctypes.WINFUNCTYPE(number, pointer, pointer, number, number), lambda *_: 2)]
    functions = [kind(function) for kind, function in methods]
    table = (pointer * len(functions))(*(ctypes.cast(function, pointer).value for function in functions))
    instance = (pointer * 1)(ctypes.addressof(table))
    # All of them have to stay in the memory
    return instance, table, functions


def install():
    """
    Use the filter in this thread. It does nothing the second time.
    """
    global _filter
    if _filter is not None:
        return
    try:
        pythoncom.CoInitialize()
        _filter = _make_filter()
        result = ctypes.windll.ole32.CoRegisterMessageFilter(ctypes.byref(_filter[0]), None)
        if result:
            log.warning('Windows does not take the filter for busy programs: %s', result)
    except Exception:
        log.exception('Unable to install the filter for busy programs')
