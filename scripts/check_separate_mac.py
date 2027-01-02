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
This script starts the usual OpenLP and the one which can stay beside it at the same time, on a Mac without the data of
anybody, as it needs the usual folders and settings:

    python scripts/check_separate_mac.py OpenLP.app "OpenLP Separato.app" folder

The folder must not exist. The pictures of the monitor stay there.
"""
import argparse
import base64
import hashlib
import json
import plistlib
import secrets
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

NAME = 'OpenLP Separato'
DOMAIN = 'org.openlp.'
SUPPORT = Path.home() / 'Library' / 'Application Support'
OTHER_PORT, PORT = 4316, 4326
START_TIME = 240
LIVE_TIME = 60
OLD_SETTINGS = Path(__file__).parents[1] / 'tests' / 'resources' / 'settings' / 'org.openlp.OpenLP-3-1-3.plist'
LAYOUT_TIME = 90
IN_FRONT = 'return unix id of first process whose frontmost is true'


def ask(port, method, path, data=None, token=None):
    """
    Ask one of the two programs what a tablet asks
    """
    headers = {'Content-Type': 'application/json', **({'Authorization': token} if token else {})}
    body = json.dumps(data or {}).encode() if method == 'POST' else None
    request = urllib.request.Request(f'http://127.0.0.1:{port}/api/v2/{path}', body, headers, method=method)
    for _ in range(20):
        try:
            with urllib.request.urlopen(request, timeout=60) as response:
                content = response.read()
            return json.loads(content) if content else None
        except ConnectionError:
            time.sleep(1)
    raise TimeoutError(path)


def answers(port):
    """
    Whether the program with this port has started
    """
    try:
        with urllib.request.urlopen(f'http://127.0.0.1:{port}/api/v2/core/system', timeout=5):
            return True
    except (urllib.error.URLError, OSError):
        return False


def get_settings(name):
    """
    The settings of a program, as the system keeps them
    """
    result = subprocess.run(['defaults', 'export', DOMAIN + name, '-'], capture_output=True)
    return plistlib.loads(result.stdout) if result.returncode == 0 and result.stdout else {}


def get_files():
    """
    The content of the data of the usual OpenLP, without its log
    """
    return {str(path): hashlib.sha256(path.read_bytes()).hexdigest() for path in (SUPPORT / 'openlp').rglob('*')
            if path.is_file() and path.suffix != '.log' and not path.name.endswith('-journal')}


def run_script(*lines):
    """
    Ask System Events, which sees the windows as somebody who cannot see the screen does

    :return: The answer or the error
    """
    script = '\n'.join(('tell application "System Events"', *lines, 'end tell'))
    try:
        result = subprocess.run(['osascript', '-e', script], capture_output=True, text=True, timeout=30)
    except subprocess.TimeoutExpired:
        return 'no answer'
    return ' '.join((result.stdout.strip() + ' ' + result.stderr.strip()).split())


def show_screen(path):
    """
    Write what is on the monitor in the output, to see why nobody answers
    """
    small = path.with_suffix('.jpg')
    subprocess.run(['sips', '-Z', '1100', '-s', 'format', 'jpeg', '-s', 'formatOptions', '35', str(path), '--out',
                    str(small)], capture_output=True)
    if small.exists():
        text = base64.b64encode(small.read_bytes()).decode()
        for index in range(0, len(text), 4000):
            print('     SCREEN', text[index:index + 4000], flush=True)


def main():
    """
    Use both and look
    """
    parser = argparse.ArgumentParser(description='Check that two OpenLP can be used on one Mac')
    parser.add_argument('other', type=Path)
    parser.add_argument('app', type=Path)
    parser.add_argument('folder', type=Path)
    args = parser.parse_args()
    if sys.platform != 'darwin':
        sys.exit('This is only for a Mac')
    # The checks before this one leave an empty folder or a log, but no data
    for folder, name in (('openlp', 'OpenLP'), (NAME, NAME)):
        there = [str(path) for path in (SUPPORT / folder).rglob('*')]
        print('     There before:', folder, there[:20], sorted(get_settings(name))[:20], flush=True)
        if any(path.endswith('.sqlite') for path in there) or 'core.has run wizard' in get_settings(name):
            sys.exit('This needs a Mac on which OpenLP has never been used')
    args.folder.mkdir(parents=True)
    failed = []
    programs = []

    def check(name, is_right, info=''):
        print('PASS' if is_right else 'FAIL', name, info, flush=True)
        if not is_right:
            failed.append(name)

    def start(app, port, answer=False):
        """
        :param answer: Whether to press Return, which copies the data
        :return: The program and the seconds until it answers
        """
        with open(args.folder / f'output-{len(programs)}.txt', 'wb') as output:
            program = subprocess.Popen([str(app / 'Contents' / 'MacOS' / 'OpenLP'), '-l', 'info'], stdout=output,
                                       stderr=output)
        programs.append(program)
        begin = time.monotonic()
        count = tries = 0
        while time.monotonic() - begin < START_TIME and program.poll() is None:
            if answers(port):
                return program, time.monotonic() - begin
            count += 1
            is_copying = (SUPPORT / NAME / 'Data-copy').exists()
            if is_copying:
                # Return would press the button which cancels it
                print('     It is copying', flush=True)
            if answer and count % 5 == 0 and not is_copying and not (SUPPORT / NAME / 'Data' / 'songs').exists():
                picture = args.folder / f'question-{count}.png'
                subprocess.run(['screencapture', '-x', str(picture)])
                # Both processes have the same name. A variable would keep the name, which can mean the other one.
                process = f'first process whose unix id is {program.pid}'
                windows = run_script(f'return name of every window of {process}')
                if not windows:
                    print('     No window yet', flush=True)
                    time.sleep(1)
                    continue
                tries += 1
                run_script(f'set frontmost of {process} to true')
                time.sleep(1)
                if run_script(IN_FRONT) != str(program.pid):
                    subprocess.run(['open', '-a', str(app)])
                    time.sleep(2)
                front = run_script(IN_FRONT)
                buttons = run_script(f'return name of every button of window 1 of {process}')
                print('     Windows:', windows, '- buttons:', buttons, '- in front:', front, 'of', program.pid,
                      flush=True)
                if tries == 3:
                    subprocess.run(['screencapture', '-x', str(picture)])
                    show_screen(picture)
                if front == str(program.pid):
                    print('     Return', run_script('keystroke return'), flush=True)
            time.sleep(1)
        subprocess.run(['screencapture', '-x', str(args.folder / f'no-answer-{len(programs)}.png')])
        return program, None

    def was_copied():
        """
        Whether this start has the songs of the other program, or an empty folder of its own
        """
        return 'api.password' in get_settings(NAME) and get_settings(NAME)['api.password'] == password

    def stop(program):
        program.terminate()
        try:
            program.wait(20)
        except subprocess.TimeoutExpired:
            program.kill()
            program.wait(20)

    try:
        info = plistlib.loads((args.app / 'Contents' / 'Info.plist').read_bytes())
        other_info = plistlib.loads((args.other / 'Contents' / 'Info.plist').read_bytes())
        check('another name and identifier', info['CFBundleDisplayName'] == NAME and
              info['CFBundleIdentifier'] != other_info['CFBundleIdentifier'], info['CFBundleIdentifier'])
        check('the services are not opened with it', 'CFBundleDocumentTypes' not in info)
        # Somebody who has used the usual one
        version = next((args.other / 'Contents').rglob('.version')).read_text().strip()
        password = secrets.token_hex(12)
        values = {'core.has run wizard': 'true', 'core.application version': version, 'core.update check': 'false',
                  'core.show splash': 'false', 'core.tour version': '99', 'api.password': password,
                  'api.update check': 'false', 'settings.version': '4'}
        # OpenLP 3 saved the plugins which are on in a way which PySide6 does not read
        old = plistlib.loads(OLD_SETTINGS.read_bytes())
        plugins = ('songs', 'bibles', 'presentations', 'images', 'media', 'custom')
        values.update({f'{plugin}.status': old[f'{plugin}.status'] for plugin in plugins})
        # One which nobody can read, and one which was never saved
        values['bibles.status'] = b'@Variant(\x00\x00\x00\x7f?)'
        del values['images.status']
        subprocess.run(['defaults', 'import', DOMAIN + 'OpenLP', '-'], input=plistlib.dumps(values), check=True)
        other, took = start(args.other, OTHER_PORT)
        check('the usual one starts', took is not None, f'{took or 0:.0f} s')
        login = {'username': 'openlp', 'password': password}
        other_token = ask(OTHER_PORT, 'POST', 'core/login', login)['token']
        found = {plugin['key'] for plugin in ask(OTHER_PORT, 'GET', 'core/plugins', token=other_token)}
        check('the plugins of OpenLP 3 are on', found >= set(plugins) - {'presentations'}, sorted(found))
        song = ask(OTHER_PORT, 'POST', 'songs/parse', {'text': 'Prova\n\n1) Uno due tre'}, other_token)
        ask(OTHER_PORT, 'POST', 'songs/', {**song, 'authors': []}, other_token)
        # It saves where its own panels are some seconds after the start, which must not look like a change by the other
        begin = time.monotonic()
        while 'user interface.main window geometry' not in get_settings('OpenLP') and \
                time.monotonic() - begin < LAYOUT_TIME:
            time.sleep(1)
        check('it saves where its panels are', 'user interface.main window geometry' in get_settings('OpenLP'),
              f'{time.monotonic() - begin:.0f} s')
        time.sleep(10)
        files, settings = get_files(), get_settings('OpenLP')
        check('it has data and settings', any(name.endswith('songs.sqlite') for name in files) and
              settings.get('api.password') == password, (len(files), len(settings)))

        separate, took = start(args.app, PORT, answer=True)
        check('the other one starts beside it', took is not None and other.poll() is None, f'{took or 0:.0f} s')
        check('the copy was made', was_copied(), sorted(path.name for path in (SUPPORT / NAME).rglob('*'))[:30])
        token = ask(PORT, 'POST', 'core/login', login)['token']
        found = ask(PORT, 'GET', 'plugins/songs/search?text=Prova', token=token)
        check('the songs and the settings were copied', 'Prova' in str(found), found)
        song_id = next(song['id'] if isinstance(song, dict) else song[0] for song in found if 'Prova' in str(song))
        begin = time.monotonic()
        try:
            ask(PORT, 'POST', 'plugins/songs/live', {'id': song_id}, token)
        except urllib.error.HTTPError as error:
            # Two programs which have just started can be too slow for the time limit, but the song must still arrive
            if error.code != 503:
                raise
            print('     The song was not live in time', flush=True)
        is_live = False
        while not is_live and time.monotonic() - begin < LIVE_TIME:
            is_live = 'Uno due' in str(ask(PORT, 'GET', 'controller/live-items', token=token))
            time.sleep(1)
        took = time.monotonic() - begin
        time.sleep(5)
        subprocess.run(['screencapture', '-x', str(args.folder / 'both.png')])
        check('its song is live', is_live, f'{took:.0f} s')
        check('nothing is live in the usual one',
              'Uno due' not in str(ask(OTHER_PORT, 'GET', 'controller/live-items', token=other_token)))
        # What is changed in the copy is only there
        song = ask(PORT, 'POST', 'songs/parse', {'text': 'Seconda\n\n1) Quattro cinque'}, token)
        ask(PORT, 'POST', 'songs/', {**song, 'authors': []}, token)
        found = ask(OTHER_PORT, 'GET', 'plugins/songs/search?text=Seconda', token=other_token)
        check('a new song is only in the copy', 'Seconda' not in str(found), found)
        check('it has its own folder', (SUPPORT / NAME / 'Data' / 'songs' / 'songs.sqlite').is_file() and
              not (SUPPORT / NAME / 'Data-copy').exists())
        stop(separate)
        own = get_settings(NAME)
        check('it has its own settings', own and 'advanced.data path' not in own and str(own.get('api.port')) == '4326',
              own.get('api.port'))
        # As the third release candidate has left it
        for plugin in ('songs', 'bibles', 'images', 'media', 'custom'):
            subprocess.run(['defaults', 'write', DOMAIN + NAME, f'{plugin}.status', '-int', '0'], check=True)
        subprocess.run(['defaults', 'delete', DOMAIN + NAME, 'core.is library checked'], check=True)
        separate, took = start(args.app, PORT)
        check('the second time it asks nothing', took is not None, f'{took or 0:.0f} s')
        token = ask(PORT, 'POST', 'core/login', login)['token']
        found = {plugin['key'] for plugin in ask(PORT, 'GET', 'core/plugins', token=token)}
        check('an empty library is filled again', found >= set(plugins) - {'presentations'}, sorted(found))
        check('both still run', separate.poll() is None and other.poll() is None and answers(OTHER_PORT))
        after, after_settings = get_files(), get_settings('OpenLP')
        check('the data of the usual one is as before', files == after,
              sorted(name for name in {*files, *after} if files.get(name) != after.get(name)))
        check('the settings of the usual one are as before', settings == after_settings,
              sorted(name for name in {*settings, *after_settings} if settings.get(name) != after_settings.get(name)))
    except Exception as error:
        check('no error', False, repr(error))
    finally:
        for program in programs:
            if program.poll() is None:
                stop(program)
    text = ''.join(path.read_text(encoding='utf-8', errors='replace') for path in
                   [*(SUPPORT / 'openlp').glob('*.log'), *(SUPPORT / NAME).glob('*.log'),
                    *args.folder.glob('output-*.txt')])
    lines = text.splitlines()
    problems = [number for number, line in enumerate(lines) if 'Traceback' in line or 'CRITICAL' in line]
    check('no error in the logs', not problems, '\n'.join(lines[problems[0]:problems[0] + 40]) if problems else '')
    sys.exit(f'It does not work: {", ".join(failed)}' if failed else 0)


if __name__ == '__main__':
    main()
