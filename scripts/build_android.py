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
Build the apps for Android, and put them where OpenLP gives them to the devices: the one which sends the screen of a
phone or tablet, and the one for the singers.

It needs a JDK 17 or later (JAVA_HOME), the Android SDK (ANDROID_HOME) and Gradle 8.13 or later (in the PATH, or
GRADLE_HOME). All of them are free, and no account is needed:

    python scripts/build_android.py

The first time it makes the key which signs the app, in android/signing. Keep a copy of that folder in a safe place, and
do not give it to anybody: Android only installs an update when it is signed with the same key.
"""
import os
import secrets
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PROJECT = ROOT / 'android'
SIGNING = PROJECT / 'signing'
PAGES = ROOT / 'openlp' / 'core' / 'api' / 'pages'
# The part of the project, and the file which OpenLP gives to the devices
APPS = (('app', 'openlp-presenter.apk'), ('singers', 'openlp-singers.apk'))


def find_tool(name, variable):
    """
    Find a program

    :param name: The name, without the ending
    :param variable: The environment variable with its folder
    """
    folder = os.environ.get(variable)
    path = shutil.which(name, path=str(Path(folder) / 'bin')) if folder else shutil.which(name)
    if not path:
        sys.exit(f'{name} was not found. Set {variable}.')
    return path


def make_key():
    """
    Make the key which signs the app, if there is none
    """
    if (SIGNING / 'signing.properties').exists():
        return
    keytool = find_tool('keytool', 'JAVA_HOME')
    SIGNING.mkdir(exist_ok=True)
    password = secrets.token_urlsafe(24)
    # The password is given in the environment, as everybody can see the arguments of a program
    subprocess.run([keytool, '-genkeypair', '-keystore', str(SIGNING / 'openlp-presenter.p12'), '-storetype', 'PKCS12',
                    '-alias', 'openlp', '-keyalg', 'RSA', '-keysize', '3072', '-validity', '10950', '-dname',
                    'CN=OpenLP Presenter', '-storepass:env', 'OPENLP_KEY'],
                   env={**os.environ, 'OPENLP_KEY': password}, check=True)
    (SIGNING / 'signing.properties').write_text(
        f'file=openlp-presenter.p12\nalias=openlp\npassword={password}\n', encoding='ascii')


def main():
    """
    Build it
    """
    if not os.environ.get('ANDROID_HOME'):
        sys.exit('Set ANDROID_HOME to the folder of the Android SDK.')
    gradle = find_tool('gradle', 'GRADLE_HOME')
    make_key()
    subprocess.run([gradle, '--no-daemon', '--console=plain', 'lintRelease', 'assembleRelease'], cwd=PROJECT,
                   check=True)
    for module, name in APPS:
        target = PAGES / name
        shutil.copyfile(PROJECT / module / 'build' / 'outputs' / 'apk' / 'release' / f'{module}-release.apk', target)
        print(f'{target} ({target.stat().st_size / 1e6:.1f} MB)')


if __name__ == '__main__':
    main()
