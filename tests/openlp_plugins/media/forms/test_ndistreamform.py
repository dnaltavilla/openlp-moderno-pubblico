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
Test the form which adds an NDI source
"""
from unittest.mock import MagicMock, patch

from openlp.core.common.settings import Settings
from openlp.core.lib import ndi
from openlp.core.ui.media import MediaType, parse_stream_path
from openlp.plugins.media.forms.ndistreamform import NdiStreamForm

FORM = 'openlp.plugins.media.forms.ndistreamform'


@patch(f'{FORM}.is_thread_finished', return_value=True)
@patch(f'{FORM}.run_thread')
@patch(f'{FORM}.ndi.load_library', return_value=True)
def test_sources(mocked_load: MagicMock, mocked_run: MagicMock, mocked_finished: MagicMock, settings: Settings):
    """Test choosing a source"""
    callback = MagicMock()
    form = NdiStreamForm(None, callback)
    mocked_run.assert_called_once()
    assert not form.save_button.isEnabled()
    form.on_found([])
    assert 'no sources' in form.status_label.text()
    form.on_found(['PC (Camera)', 'PC (OBS)'])
    form.source_list.setCurrentRow(1)
    # Searching again keeps the selection
    form.on_found(['A (new)', 'PC (Camera)', 'PC (OBS)'])
    form.accept()
    media_type, name, mrl, _ = parse_stream_path(callback.call_args.args[0])
    assert (media_type, name) == (MediaType.NetworkStream, 'PC (OBS)')
    assert ndi.get_source_name(mrl) == 'PC (OBS)'


@patch(f'{FORM}.ndi.get_error', return_value='missing')
@patch(f'{FORM}.ndi.load_library', return_value=False)
def test_without_ndi(mocked_load: MagicMock, mocked_error: MagicMock, settings: Settings):
    """Test the message when NDI is not installed"""
    form = NdiStreamForm(None, MagicMock())
    assert 'missing' in form.status_label.text()
    form.accept()
    form.callback.assert_not_called()
