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
The devices which do not have to log in again. Each of them has its own key, of which only the hash is saved here, so
that one device can be removed without changing the password.
"""
import hashlib
import json
import re
import secrets
import time
from threading import RLock
from urllib.parse import unquote

from openlp.core.common.registry import Registry

SETTING = 'api/trusted devices'
MOST_DEVICES = 50
# How often the last use is written, in seconds
USE_INTERVAL = 3600
# How the app for Android tells the name which the user has given to the phone
NAME_IN_AGENT = re.compile(r' OpenLPDevice/(\S{1,500})')
_lock = RLock()


def _load():
    devices = json.loads(Registry().get('settings_thread').value(SETTING) or '[]')
    return devices if isinstance(devices, list) else []


def _save(devices):
    Registry().get('settings_thread').setValue(SETTING, json.dumps(devices, ensure_ascii=False))


def _hash(secret):
    return hashlib.sha256(secret.encode()).hexdigest()


def get_device_name(user_agent):
    """
    Get a name which tells the user which device it is

    :param user_agent: How the browser presents itself
    """
    own_name = NAME_IN_AGENT.search(user_agent)
    if own_name:
        # It comes from the network, so nothing but plain text is left
        text = ''.join(letter for letter in unquote(own_name[1]) if letter.isprintable() and letter not in '<>')
        if text.strip():
            return text.strip()[:80]
    systems = [('iPhone', 'iPhone'), ('iPad', 'iPad'), ('Android', 'Android'), ('Windows', 'Windows'),
               ('CrOS', 'Chromebook'), ('Macintosh', 'Mac'), ('Linux', 'Linux')]
    browsers = [('; wv)', 'OpenLP'), ('Edg', 'Edge'), ('OPR/', 'Opera'), ('SamsungBrowser', 'Samsung Internet'),
                ('Firefox', 'Firefox'), ('FxiOS', 'Firefox'), ('CriOS', 'Chrome'), ('Chrome', 'Chrome'),
                ('Safari', 'Safari')]
    names = [next((name for key, name in choices if key in user_agent), '') for choices in (systems, browsers)]
    return ' - '.join(name for name in names if name) or '?'


def get_devices():
    """
    Get the devices, the last used one first. They have the keys "id", "name", "created" and "used".
    """
    with _lock:
        return sorted(_load(), key=lambda device: device['used'], reverse=True)


def trust_device(name, is_paired=False):
    """
    Remember a device

    :param name: Its name for the user
    :param is_paired: It was let in with a code from the screen of the operator, not with the password
    :return: The key which it has to keep. It can not be read again.
    """
    device_id = secrets.token_hex(8)
    secret = secrets.token_urlsafe(32)
    now = int(time.time())
    with _lock:
        devices = get_devices()[:MOST_DEVICES - 1]
        devices.append({'id': device_id, 'name': str(name)[:80], 'hash': _hash(secret), 'created': now, 'used': now,
                        **({'paired': True} if is_paired else {})})
        _save(devices)
    return f'{device_id}.{secret}'


def find_device(token):
    """
    Get the id of the device which has this key, or None
    """
    device_id, _, secret = token.partition('.')
    if not secret:
        return None
    with _lock:
        devices = _load()
        device = next((device for device in devices if device['id'] == device_id), None)
        if not device or not secrets.compare_digest(device['hash'], _hash(secret)):
            return None
        now = int(time.time())
        if now - device['used'] > USE_INTERVAL:
            device['used'] = now
            _save(devices)
        return device_id


def is_paired_device(token):
    """
    Was this device let in with a code from the screen of the operator?
    """
    device_id = find_device(token)
    return device_id is not None and any(device['id'] == device_id and device.get('paired') is True
                                         for device in _load())


def get_name(device_id):
    """
    Get the name of a device which is remembered, or None
    """
    return next((device['name'] for device in _load() if device['id'] == device_id), None)


def is_suspended(token):
    """
    Has the user of the computer taken the access from this device? It keeps its key, so that it can be given back.
    """
    device_id = find_device(token)
    return device_id is not None and any(device['id'] == device_id and device.get('suspended') is True
                                         for device in _load())


def set_suspended(device_id, is_it):
    """
    Take the access from a device, or give it back

    :param device_id: The id of the device
    :param is_it: Can it do nothing from now on?
    """
    with _lock:
        devices = _load()
        for device in devices:
            if device['id'] == device_id:
                device.pop('suspended', None)
                if is_it:
                    device['suspended'] = True
        _save(devices)


def allow_everything(device_id):
    """
    A device which was let in with a code has now used the password
    """
    with _lock:
        devices = _load()
        for device in devices:
            if device['id'] == device_id:
                device.pop('paired', None)
        _save(devices)


def rename_device(device_id, name):
    """
    Give a device another name
    """
    with _lock:
        devices = _load()
        for device in devices:
            if device['id'] == device_id and name.strip():
                device['name'] = name.strip()[:80]
        _save(devices)


def forget_device(device_id):
    """
    Remove a device, which has to log in again
    """
    with _lock:
        _save([device for device in _load() if device['id'] != device_id])


def forget_all_devices():
    """
    Remove all the devices
    """
    with _lock:
        _save([])
