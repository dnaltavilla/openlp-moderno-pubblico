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
Build the application for the system on which this runs, and what is needed to install it: on Windows a folder with
OpenLP.exe and the installer, which needs Inno Setup 6 (https://jrsoftware.org/isinfo.php, free), and on macOS
OpenLP.app and a disk image. PyInstaller cannot build for another system.

Both systems also get an OpenLP which can stay beside the usual one, whatever its version, and shares nothing with it.

    python scripts/bundle_app.py [--without cyndilib] [--no-archive] [--no-installer]
                                 [--other-versions]

It never changes the code, it does not use the network and only writes in the folders "build" and "dist".
"""
import argparse
import json
import os
import platform
import plistlib
import re
import shutil
import subprocess
import sys
import tempfile
import time
from importlib import metadata
from pathlib import Path

from packaging.requirements import Requirement

ROOT = Path(__file__).resolve().parent.parent
PREPARED = ROOT / 'build' / 'prepared'
DIST = ROOT / 'dist'
ANDROID_APPS = [ROOT / 'openlp' / 'core' / 'api' / 'pages' / name
                for name in ('openlp-presenter.apk', 'openlp-singers.apk')]
sys.path.insert(0, str(ROOT))


def prepare(revision=0):
    """
    Create the files which are not in the repository: the version and the compiled translations

    :param revision: Tells copies of the same version apart, which are not published. It is the build number.
    :return: The version
    """
    import PySide6
    from openlp.core.version import get_version
    shutil.rmtree(PREPARED, ignore_errors=True)
    (PREPARED / 'i18n').mkdir(parents=True)
    version = get_version()['full']
    if revision:
        version = f'{version.split("+")[0]}+{revision}'
    (PREPARED / '.version').write_text(version)
    qt_folder = Path(PySide6.__file__).parent
    lrelease = shutil.which('pyside6-lrelease', path=os.pathsep.join([str(Path(sys.executable).parent),
                                                                      os.environ['PATH']]))
    for path in (ROOT / 'resources' / 'i18n').glob('*.ts'):
        subprocess.run([lrelease, '-silent', str(path), '-qm', str(PREPARED / 'i18n' / f'{path.stem}.qm')],
                       check=True)
    for folder in (qt_folder / 'translations', qt_folder / 'Qt' / 'translations'):
        for path in folder.glob('qt*.qm'):
            shutil.copy(path, PREPARED / 'i18n')
    return version


def get_program():
    """
    Get the path of the built program
    """
    if sys.platform == 'darwin':
        return DIST / 'OpenLP.app' / 'Contents' / 'MacOS' / 'OpenLP'
    return DIST / 'OpenLP' / ('OpenLP.exe' if sys.platform == 'win32' else 'OpenLP')


def check(without):
    """
    Start the built program to check its components

    :param without: The components which were left out
    :return: Whether everything works
    """
    with tempfile.TemporaryDirectory() as folder:
        report = Path(folder) / 'report.json'
        subprocess.run([str(get_program()), '--check-components', str(report)], timeout=60, cwd=folder)
        results = json.loads(report.read_text(encoding='utf-8'))
    for name, error in results.items():
        print(f'{"ok" if not error else "FAILED":<8}{name} {error}')
    return not [name for name, error in results.items() if error and name not in without]


def get_other_versions():
    """
    Find the libraries whose version is not the one of constraints.txt. With them the program would not be the one which
    was tested.

    :return: Texts like "numpy 2.6.0 instead of 2.5.5"
    """
    others = []
    for line in (ROOT / 'constraints.txt').read_text(encoding='utf-8').splitlines():
        if not line or line.startswith('#'):
            continue
        requirement = Requirement(line)
        if requirement.marker and not requirement.marker.evaluate():
            continue
        try:
            version = metadata.version(requirement.name)
        except metadata.PackageNotFoundError:
            # Not every component is needed
            continue
        if not requirement.specifier.contains(version, prereleases=True):
            others.append(f'{requirement.name} {version} instead of {str(requirement.specifier).strip("=")}')
    return others


def find_inno_setup():
    """
    Find the compiler of the installers. The variable ISCC can tell where it is.

    :return: The path or None
    """
    folders = [os.environ.get(name) for name in ('ProgramFiles(x86)', 'ProgramFiles')]
    if os.environ.get('LOCALAPPDATA'):
        folders.append(os.path.join(os.environ['LOCALAPPDATA'], 'Programs'))
    places = [os.environ.get('ISCC'), shutil.which('ISCC')]
    places += [os.path.join(folder, 'Inno Setup 6', 'ISCC.exe') for folder in folders if folder]
    return next((place for place in places if place and Path(place).is_file()), None)


def get_file_version(version):
    """
    Get the version for the names of the files. "4.0a3+g8dfad03ce" is "4.0a3", and "4.0a3+2" is "4.0a3.2".
    """
    number, _, build = version.partition('+')
    return f'{number}.{build}' if build.isdigit() else number


def get_version_numbers(version):
    """
    Get the four numbers which Windows wants for a version. "4.0a3.dev51+g8dfad03ce" is "4.0.3.51", "4.0a3+2" is
    "4.0.3.2".
    """
    match = re.match(r'(\d+)\.(\d+)(?:\.(\d+))?(?:(?:a|b|rc)(\d+))?(?:(?:\.dev|\+)(\d+))?', version)
    major, minor, patch, pre_release, build = match.groups() if match else ('0',) * 5
    return '.'.join(number or '0' for number in (major, minor, patch or pre_release, build))


def create_windows_installers(version, name):
    """
    Create the programs which install OpenLP on Windows: the usual one, which updates the OpenLP which is there, and one
    for an OpenLP which stays beside it and shares nothing with it

    :return: The paths, none without Inno Setup
    """
    compiler = find_inno_setup()
    if not compiler:
        print('There is no installer, as Inno Setup 6 was not found: https://jrsoftware.org/isdl.php')
        return []
    paths = []
    for suffix, options in (('Setup', []), ('Separato-Setup', ['/DSeparate'])):
        subprocess.run([compiler, '/Q', *options, f'/DVersion={get_file_version(version)}',
                        f'/DNumbers={get_version_numbers(version)}',
                        f'/DSource={DIST / "OpenLP"}', f'/DOutput={DIST}', f'/DName={name}-{suffix}',
                        str(ROOT / 'scripts' / 'installer.iss')], check=True)
        paths.append(DIST / f'{name}-{suffix}.exe')
    return paths


def create_separate_app():
    """
    Make the application for macOS which can stay beside the usual OpenLP. It has another name, identifier and icon, and
    does not open the services which are double-clicked. The file separate.txt tells it to have its own data, settings
    and network ports too.

    :return: The path
    """
    from PIL import Image
    name = (ROOT / 'scripts' / 'separate.txt').read_text(encoding='utf-8').strip()
    path = DIST / f'{name}.app'
    shutil.rmtree(path, ignore_errors=True)
    subprocess.run(['ditto', str(DIST / 'OpenLP.app'), str(path)], check=True)
    resources = path / 'Contents' / 'Resources'
    shutil.copy2(ROOT / 'scripts' / 'separate.txt', resources)
    icon_path = ROOT / 'resources' / 'images' / 'OpenLP-separate.ico'
    shutil.copy2(icon_path, resources / 'separate.ico')
    Image.open(icon_path).save(resources / 'separate.icns')
    info_path = path / 'Contents' / 'Info.plist'
    info = plistlib.loads(info_path.read_bytes())
    info.update(CFBundleName=name, CFBundleDisplayName=name, CFBundleIdentifier='org.openlp.OpenLP-Separato',
                CFBundleIconFile='separate.icns')
    info.pop('CFBundleDocumentTypes', None)
    info_path.write_bytes(plistlib.dumps(info))
    # What was changed is part of the signature, which is needed also when it is not the one of a developer
    subprocess.run(['codesign', '--force', '--deep', '--all-architectures', '--sign', '-', str(path)], check=True)
    subprocess.run(['codesign', '--verify', '--deep', '--strict', str(path)], check=True)
    return path


def create_mac_image(name, app):
    """
    Create the disk image from which an application is dragged into the others

    :param str name: The name of the image
    :param Path app: The application
    :return: The path
    """
    path = DIST / f'{name}.dmg'
    with tempfile.TemporaryDirectory() as folder:
        # The usual ways to copy lose the links and the signature of the application
        subprocess.run(['ditto', str(app), str(Path(folder) / app.name)], check=True)
        os.symlink('/Applications', Path(folder) / 'Applications')
        command = ['hdiutil', 'create', '-volname', app.stem, '-srcfolder', folder, '-ov', '-format', 'UDZO',
                   str(path)]
        # On a busy Mac the folder can still be in use for a moment
        for seconds in (10, 30, 60):
            if subprocess.run(command).returncode == 0:
                break
            time.sleep(seconds)
        else:
            subprocess.run(command, check=True)
    return path


def main():
    """
    Build and check
    """
    parser = argparse.ArgumentParser(description='Build OpenLP for this system')
    parser.add_argument('--without', default='', help='Components to leave out, separated by commas. E.g. "cyndilib", '
                                                      'as the NDI library in it is not free software.')
    parser.add_argument('--no-archive', action='store_true', help='Do not create the ZIP file')
    parser.add_argument('--revision', type=int, default=0, help='Tells copies of the same version apart')
    parser.add_argument('--other-versions', action='store_true',
                        help='Build also with other versions of the libraries than the tested ones')
    parser.add_argument('--no-installer', action='store_true', help='Do not create what installs OpenLP')
    args = parser.parse_args()
    if not all(app.is_file() for app in ANDROID_APPS):
        print('The remote will not offer all apps for Android, as they were not built: python scripts/build_android.py')
    others = get_other_versions()
    if others:
        print('These libraries are not the ones of constraints.txt:', *others, sep='\n    ')
        if not args.other_versions:
            sys.exit('Install them with: python -m pip install -c constraints.txt ".[...]", or use --other-versions')
    version = prepare(args.revision)
    print(f'Building OpenLP {version}...')
    subprocess.run([sys.executable, '-m', 'PyInstaller', '--noconfirm', '--log-level', 'WARN', '--distpath', str(DIST),
                    '--workpath', str(ROOT / 'build' / 'pyinstaller'), str(ROOT / 'scripts' / 'bundle_app.spec')],
                   check=True, cwd=ROOT, env={**os.environ, 'OPENLP_PREPARED': str(PREPARED),
                                              'OPENLP_WITHOUT': args.without})
    names = {'cyndilib': 'ndi', 'vosk': 'speech', 'rapidocr': 'text recognition',
             'ctranslate2': 'song translation', 'sentencepiece': 'song translation'}
    if not check([names.get(name, name) for name in args.without.split(',')]):
        sys.exit('Some components do not work')
    name = f'OpenLP-{get_file_version(version)}-{platform.system()}-{platform.machine()}'
    if not args.no_installer and sys.platform in ('win32', 'darwin'):
        if sys.platform == 'darwin':
            installers = [create_mac_image(name, DIST / 'OpenLP.app'),
                          create_mac_image(f'{name}-Separato', create_separate_app())]
        else:
            installers = create_windows_installers(version, name)
        for installer in installers:
            print(f'Created {installer}')
    if not args.no_archive:
        if sys.platform == 'darwin':
            # The usual archives lose the links and the signature of the application
            subprocess.run(['ditto', '-c', '-k', '--keepParent', str(DIST / 'OpenLP.app'), str(DIST / f'{name}.zip')],
                           check=True)
        else:
            shutil.make_archive(str(DIST / name), 'zip', DIST, 'OpenLP')
        print(f'Created {DIST / name}.zip')
    print(f'The program is {get_program()}')


if __name__ == '__main__':
    main()
