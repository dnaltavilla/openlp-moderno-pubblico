#!/usr/bin/env python3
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
This script starts a program which was built, with empty data, and checks that what the audience would see is really
drawn. It works on every system, also on a computer which nobody looks at:

    python scripts/check_projection.py dist/OpenLP/OpenLP.exe folder [--screen]

The folder must not exist. The log and the pictures stay there. With --screen, only on a Mac, the slide is shown on the
monitor as well, and looked for in a picture of it.
"""
import argparse
import base64
import json
import re
import secrets
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

from PySide6 import QtCore, QtGui
from websockets.exceptions import WebSocketException
from websockets.sync.client import connect

PORT = 4394
URL = f'http://127.0.0.1:{PORT}'
COLOURS = {'red': '1 0 0', 'green': '0 1 0', 'blue': '0 0 1', 'yellow': '1 1 0'}
# Some of the computers which build the programs are slow
WAIT_TIME = 60


def write_pdf(path):
    """
    Write a page with another colour in every corner: red and green above, blue and yellow below

    :param Path path: The file
    """
    places = ('0 225', '400 225', '0 0', '400 0')
    content = ' '.join(f'{colour} rg {place} 400 225 re f' for colour, place in zip(COLOURS.values(), places))
    objects = ['<</Type/Catalog/Pages 2 0 R>>', '<</Type/Pages/Kids[3 0 R]/Count 1>>',
               '<</Type/Page/Parent 2 0 R/MediaBox[0 0 800 450]/Contents 4 0 R>>',
               f'<</Length {len(content)}>>stream\n{content}\nendstream']
    text = '%PDF-1.4\n'
    offsets = []
    for number, item in enumerate(objects, 1):
        offsets.append(len(text))
        text += f'{number} 0 obj{item}endobj\n'
    start = len(text)
    text += f'xref\n0 {len(objects) + 1}\n0000000000 65535 f \n'
    text += ''.join(f'{offset:010d} 00000 n \n' for offset in offsets)
    text += f'trailer<</Size {len(objects) + 1}/Root 1 0 R>>\nstartxref\n{start}\n%%EOF\n'
    path.write_bytes(text.encode('ascii'))


def write_settings(path, version, password, on_monitor):
    """
    Write the settings of a user who has already started the program once

    :param Path path: The file
    :param version: The version of the program
    :param password: The password of the remote
    :param on_monitor: Whether the slides are shown when there is only one monitor
    """
    lines = ['[core]', 'has%20run%20wizard=true', f'application%20version={version}', 'update%20check=false',
             f'display%20on%20monitor={str(on_monitor).lower()}', 'show%20splash=false', 'tour%20version=99',
             '[api]', f'password={password}', f'port={PORT}', f'websocket%20port={PORT + 1}', 'ip%20address=127.0.0.1',
             'update%20check=false', '[settings]', 'version=4']
    for plugin in ('songs', 'bibles', 'images', 'media', 'custom', 'presentations'):
        lines += [f'[{plugin}]', 'status=1']
    path.write_text('\n'.join(lines) + '\n', encoding='utf-8')


class Remote:
    """
    Asks the program what a tablet asks
    """
    token = None
    picture = b''

    def watch(self):
        """
        Look at the page of the main view, and keep the latest picture. This is done in a thread of its own.
        """
        while True:
            try:
                with connect(f'ws://127.0.0.1:{PORT + 1}/main', max_size=None) as socket:
                    for message in socket:
                        if isinstance(message, bytes):
                            self.picture = message
                        socket.send('ok')
            except (OSError, WebSocketException):
                time.sleep(1)

    def ask(self, method, path, data=None, file=None):
        """
        :param method: GET or POST
        :param path: The path after the API
        :param data: What is sent as JSON
        :param Path file: The file which is sent
        :return: The answer
        """
        headers = {'Authorization': self.token} if self.token else {}
        body = None
        if file:
            boundary = secrets.token_hex(16)
            headers['Content-Type'] = f'multipart/form-data; boundary={boundary}'
            body = (f'--{boundary}\r\nContent-Disposition: form-data; name="files"; filename="{file.name}"\r\n'
                    'Content-Type: application/pdf\r\n\r\n').encode() + file.read_bytes() + \
                f'\r\n--{boundary}--\r\n'.encode()
        elif data is not None or method == 'POST':
            headers['Content-Type'] = 'application/json'
            body = json.dumps(data or {}).encode()
        request = urllib.request.Request(f'{URL}/api/v2/{path}', body, headers, method=method)
        for attempt in range(20):
            try:
                with urllib.request.urlopen(request, timeout=60) as response:
                    content = response.read()
                return json.loads(content) if content else None
            except ConnectionError:
                # While it starts it can still be too busy
                time.sleep(1)
        raise TimeoutError(path)

    def get_picture(self):
        """
        :return: What the audience sees
        """
        return QtGui.QImage.fromData(self.picture)


def get_corners(image):
    """
    Name the colours near the four corners of the slide, which has the shape of a wide screen

    :param QtGui.QImage image: The picture
    """
    if image.isNull():
        return ['nothing'] * 4
    known = {**{name: [255 * int(part) for part in value.split()] for name, value in COLOURS.items()},
             'black': [0, 0, 0], 'white': [255, 255, 255]}
    height = min(image.height(), image.width() * 9 / 16)
    names = []
    for x, y in ((.25, -.25), (.75, -.25), (.25, .25), (.75, .25)):
        colour = image.pixelColor(int(image.width() * x), int(image.height() / 2 + height * y)).getRgb()[:3]
        # A monitor does not show exactly the same colours
        names.append(min(known, key=lambda name: sum(abs(a - b) for a, b in zip(known[name], colour))))
    return names


def get_alike(image, other):
    """
    Compare two pictures of the monitor

    :return: How much is alike, from 0 to 1: of the whole picture, and of the line with the menu bar
    """
    rows = []
    for y in range(40):
        pairs = [(image.pixelColor(int(image.width() * (x + .5) / 64), int(image.height() * (y + .5) / 40)),
                  other.pixelColor(int(other.width() * (x + .5) / 64), int(other.height() * (y + .5) / 40)))
                 for x in range(64)]
        rows.append(sum(sum(abs(a - b) for a, b in zip(one.getRgb()[:3], two.getRgb()[:3])) < 90
                        for one, two in pairs) / 64)
    return sum(rows) / 40, rows[0]


def get_black(image):
    """
    :return: How much of a picture of the monitor is black, from 0 to 1. A window of a dark theme is only dark.
    """
    colours = [image.pixelColor(int(image.width() * (x + .5) / 64), int(image.height() * (y + .5) / 40)).getRgb()[:3]
               for x in range(64) for y in range(40)]
    return sum(max(colour) < 12 for colour in colours) / len(colours)


def print_picture(name, image):
    """
    Write a small picture in the output, which can be read without an account
    """
    data = QtCore.QByteArray()
    buffer = QtCore.QBuffer(data)
    buffer.open(QtCore.QIODevice.OpenModeFlag.WriteOnly)
    image.scaledToWidth(200, QtCore.Qt.TransformationMode.SmoothTransformation).save(buffer, 'JPG', 50)
    print('     PICTURE', name, base64.b64encode(data.data()).decode(), flush=True)


def wait_until(test, seconds=WAIT_TIME):
    """
    :param test: What has to become true
    :param seconds: How long it may take
    :return: The seconds it took, or None
    """
    start = time.monotonic()
    while time.monotonic() - start < seconds:
        try:
            if test():
                return max(time.monotonic() - start, .01)
        except (urllib.error.URLError, OSError):
            pass
        time.sleep(.3)
    return None


def main():
    """
    Start the program, use it and look
    """
    parser = argparse.ArgumentParser(description='Check that a program which was built shows the slides')
    parser.add_argument('program', type=Path)
    parser.add_argument('folder', type=Path)
    parser.add_argument('--screen', action='store_true', help='Look at the monitor too (macOS)')
    args = parser.parse_args()
    folder = args.folder.resolve()
    (folder / 'Data').mkdir(parents=True)
    program_path = args.program.resolve()
    # With another version it would ask what to do with the data
    version = next(program_path.parents[sys.platform == 'darwin'].rglob('.version')).read_text().strip()
    password = secrets.token_hex(12)
    write_settings(folder / 'Data' / 'OpenLP.ini', version, password, args.screen)
    write_pdf(folder / 'corners.pdf')
    remote = Remote()
    failed = []
    name_file = program_path.parent / 'separate.txt'
    # On Windows an OpenLP which somebody uses would get the call instead of this one
    has_name = sys.platform != 'win32' or name_file.exists()
    if not has_name:
        name_file.write_text('OpenLP Check', encoding='utf-8')

    def check(name, is_right, info=''):
        print('PASS' if is_right else 'FAIL', name, info, flush=True)
        if not is_right:
            failed.append(name)

    def take(name):
        path = folder / f'{name}.png'
        subprocess.run(['screencapture', '-x', str(path)], check=False)
        return QtGui.QImage(str(path))

    if args.screen:
        # With one monitor the program covers it as soon as it starts
        before = take('before')
        print_picture('before', before)
    with open(folder / 'output.txt', 'wb') as output:
        program = subprocess.Popen([str(program_path), '-p', '-P', str(folder), '-l', 'info'], stdout=output,
                                   stderr=output)
    try:
        took = wait_until(lambda: remote.ask('GET', 'core/system'), 150)
        check('it starts', took is not None, f'{took or 0:.0f} s')
        remote.token = remote.ask('POST', 'core/login', {'username': 'openlp', 'password': password})['token']

        item = remote.ask('POST', 'presenter/', file=folder / 'corners.pdf')
        remote.ask('POST', f'presenter/{item["id"]}/live')
        threading.Thread(target=remote.watch, daemon=True).start()
        whole = ['red', 'green', 'blue', 'yellow']
        took = wait_until(lambda: get_corners(remote.get_picture()) == whole)
        picture = remote.get_picture()
        picture.save(str(folder / 'slide.png'))
        check('the slide is drawn', took is not None, f'{took or 0:.1f} s {get_corners(picture)}')
        if args.screen:
            def look():
                return get_corners(take('screen'))
            # The system may not allow to take a picture of the monitor, so that this is only told
            is_seen = wait_until(lambda: look() == whole, 20) is not None
            print('PASS' if is_seen else 'NOTE', 'it is on the monitor', look(), flush=True)
            if is_seen:
                check('it covers the menu bar', get_alike(before, take('live'))[1] < .3)
                for number in range(2):
                    remote.ask('POST', 'core/display', {'display': 'desktop'})
                    time.sleep(4)
                    desktop = take(f'desktop-{number}')
                    print_picture('desktop', desktop)
                    # The window of the program can cover the desktop, but not the menu bar
                    menu_bar, black, corners = get_alike(before, desktop)[1], get_black(desktop), get_corners(desktop)
                    check('the desktop is shown again', menu_bar > .7 and black < .5 and corners != whole,
                          (menu_bar, black, corners))
                    remote.ask('POST', 'core/display', {'display': 'show'})
                    check('the slide comes back', wait_until(lambda: look() == whole, 20) is not None, look())
        remote.ask('POST', 'presenter/zoom', {'factor': 2.2, 'x': .25, 'y': .25})
        took = wait_until(lambda: get_corners(remote.get_picture()) == ['red'] * 4, 20)
        check('a part of it is made bigger', took is not None, get_corners(remote.get_picture()))
        song = remote.ask('POST', 'songs/parse', {'text': 'Prova\n\n1) Uno due tre'})
        try:
            song = remote.ask('POST', 'songs/', {**song, 'authors': []})
        except urllib.error.HTTPError as error:
            # It is there when the answer to an earlier attempt was lost
            song = json.loads(error.read())
        remote.ask('POST', 'plugins/songs/live', {'id': song['id']})
        took = wait_until(lambda: 'Uno due' in str(remote.ask('GET', 'controller/live-items')))
        check('a song is live', took is not None)

        def has_text():
            image = remote.get_picture().scaled(200, 112)
            colours = {image.pixelColor(x, y).name() for x in range(200) for y in range(112)}
            return get_corners(image) != ['red'] * 4 and len(colours) > 5
        check('its words are drawn', wait_until(has_text, 30) is not None)
        remote.get_picture().save(str(folder / 'song.png'))
        check('it still runs', program.poll() is None, program.poll())
    except Exception as error:
        check('no error', False, repr(error))
    finally:
        program.kill()
        program.wait(20)
        if not has_name:
            name_file.unlink()
    log = ''.join(path.read_text(encoding='utf-8', errors='replace') for path in folder.glob('Other/*.log'))
    ready = len(re.findall('Display is initialised: True', log))
    check('the pages of the display answer', ready > 0, ready)
    check('nobody waited in vain', 'Timed out waiting' not in log, log.count('Timed out waiting'))
    log += (folder / 'output.txt').read_text(encoding='utf-8', errors='replace')
    problem = re.search(r'Traceback[\s\S]{0,3000}|CRITICAL.*', log)
    check('no error in the log', problem is None, problem.group() if problem else '')
    sys.exit(f'It does not work: {", ".join(failed)}' if failed else 0)


if __name__ == '__main__':
    main()
