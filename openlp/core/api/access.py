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
The :mod:`~openlp.core.api.access` module keeps the devices which ask to be let in without a code or a password. The
user of the computer decides, and both sides show the same number, so that nobody else is let in by mistake.
"""
import secrets
import time
from dataclasses import dataclass
from threading import RLock

# How long a device waits for the answer, in seconds
WAITING_TIME = 120
# The page asks for the answer every second. A phone which does not ask any more has gone.
SILENCE_TIME = 15
# There are never more of them, so that nobody can fill the screen of the computer
MOST_REQUESTS = 3
# How long a device which was sent away can not ask again. After some times it is until OpenLP is closed.
BLOCK_TIME = 60
MOST_REFUSALS = 3

WAITING = 'waiting'
ALLOWED = 'allowed'
DENIED = 'denied'
EXPIRED = 'expired'


@dataclass
class AccessRequest:
    """
    A device which wants to be let in
    """
    id: str
    number: str
    name: str
    address: str
    created: float
    seen: float
    state: str = WAITING


_lock = RLock()
# The requests, with the secret which only the device knows
_requests = {}
# How often an address was sent away, and when it was the last time
_refusals = {}


def _clean():
    """
    Forget who has gone or has waited for too long
    """
    now = time.monotonic()
    for secret, request in list(_requests.items()):
        if now - request.created > WAITING_TIME or now - request.seen > SILENCE_TIME:
            del _requests[secret]


def is_blocked(address):
    """
    Was this address sent away a short time ago, or too often?
    """
    with _lock:
        count, last = _refusals.get(address, (0, 0))
        return count >= MOST_REFUSALS or bool(count) and time.monotonic() - last < BLOCK_TIME


def ask(name, address):
    """
    A device wants to be let in

    :param name: What the user can recognize
    :param address: Its address in the network. It can only have one request.
    :return: The secret with which it can read the answer and the request, or None if it has to wait
    """
    with _lock:
        _clean()
        for secret in [secret for secret, request in _requests.items() if request.address == address]:
            del _requests[secret]
        if is_blocked(address) or len(_requests) >= MOST_REQUESTS:
            return None
        numbers = {request.number for request in _requests.values()}
        number = next(number for number in iter(lambda: f'{secrets.randbelow(90) + 10}', '') if number not in numbers)
        now = time.monotonic()
        request = AccessRequest(secrets.token_hex(8), number, str(name)[:80], address, now, now)
        secret = secrets.token_urlsafe(32)
        _requests[secret] = request
        return secret, request


def take_answer(secret):
    """
    Get the answer for a device. An answer can only be read once.

    :param secret: What the device got when it asked
    :return: One of the states and the request, which can be None
    """
    with _lock:
        _clean()
        request = _requests.get(secret) if isinstance(secret, str) else None
        if request is None:
            return EXPIRED, None
        request.seen = time.monotonic()
        if request.state != WAITING:
            del _requests[secret]
        return request.state, request


def cancel(secret):
    """
    The device does not want to wait any more
    """
    with _lock:
        if isinstance(secret, str):
            _requests.pop(secret, None)


def find_waiting(request_id):
    """
    Get a request which still waits for the user, or None
    """
    with _lock:
        _clean()
        return next((request for request in _requests.values() if request.id == request_id and
                     request.state == WAITING), None)


def decide(request_id, is_allowed, name=''):
    """
    The user has decided

    :param request_id: The id of the request
    :param is_allowed: Let the device in
    :param name: The name which the user has given to the device
    :return: False if the device has gone in the meantime
    """
    with _lock:
        request = find_waiting(request_id)
        if request is None:
            return False
        if is_allowed:
            request.name = name.strip()[:80] or request.name
            request.state = ALLOWED
            _refusals.pop(request.address, None)
        else:
            request.state = DENIED
            _refusals[request.address] = (_refusals.get(request.address, (0, 0))[0] + 1, time.monotonic())
        return True


def clear():
    """
    Forget all of it
    """
    with _lock:
        _requests.clear()
        _refusals.clear()
