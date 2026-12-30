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
The :mod:`~openlp.core.api.pairing` module lets in a device whose user can see the screen of the operator: it scans a
code, or types a short one, instead of the password. A code works once and only for some minutes.
"""
import secrets
import time
from threading import Lock

# How long a code works, in seconds
CODE_TIME = 300
# The page asks for the state every 5 seconds, so without it for this time it is closed
SEEN_TIME = 12
_lock = Lock()
# Every code and when it ends
_codes = {}
# The devices which have the page open, and when they were seen
_seen = {}


def create_code(is_short=False, duration=CODE_TIME):
    """
    Make a code

    :param is_short: Make one with six numbers, for typing. Guessing it is stopped by the limit for wrong passwords.
    :param duration: How long it works, in seconds
    """
    code = f'{secrets.randbelow(1000000):06d}' if is_short else secrets.token_urlsafe(24)
    with _lock:
        now = time.monotonic()
        for old in [old for old, end in _codes.items() if end < now]:
            del _codes[old]
        _codes[code] = now + duration
    return code


def use_code(code):
    """
    Let in somebody, if the code is right. It does not work again.

    :param code: What came from the network
    """
    if not isinstance(code, str):
        return False
    code = ''.join(code.split())
    with _lock:
        found = None
        for known in _codes:
            if secrets.compare_digest(known.encode(), code.encode(errors='replace')):
                found = known
        return found is not None and _codes.pop(found) >= time.monotonic()


def is_code_open(code):
    """
    Can this code still be used?
    """
    with _lock:
        return _codes.get(code, 0) >= time.monotonic()


def close_codes():
    """
    None of the codes works any more
    """
    with _lock:
        _codes.clear()


def device_seen(name):
    """
    A device has the page of the presenter open

    :param name: What the user can recognize
    """
    with _lock:
        _seen[name] = time.monotonic()


def get_seen_devices():
    """
    Get the names of the devices which have the page open now
    """
    with _lock:
        now = time.monotonic()
        for name in [name for name, last in _seen.items() if now - last > SEEN_TIME]:
            del _seen[name]
        return sorted(_seen)
