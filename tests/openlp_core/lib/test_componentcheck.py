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
Test the check of the components
"""
import json
from pathlib import Path
from unittest.mock import patch

from openlp.core.lib import componentcheck


def test_write_report(tmp_path: Path, qapp):
    """Test that an error does not stop the other checks"""
    def fail():
        raise ImportError('not there')

    with patch.dict(componentcheck.CHECKS, {'first': fail, 'second': lambda: None}, clear=True):
        componentcheck.write_report(tmp_path / 'report.json')
    assert json.loads((tmp_path / 'report.json').read_text()) == {'first': 'ImportError: not there', 'second': ''}


def test_check_files():
    """Test that the files which are checked are the ones of this version"""
    componentcheck.check_files()
