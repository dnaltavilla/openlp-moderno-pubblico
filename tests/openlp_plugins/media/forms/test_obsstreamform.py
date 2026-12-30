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
Test the form for OBS Studio, and opening saved streams in the other forms
"""
from unittest.mock import MagicMock, patch

from openlp.core.common.settings import Settings
from openlp.core.ui.media import MediaType, parse_stream_path
from openlp.plugins.media.forms.networkstreamselectorform import NetworkStreamSelectorForm
from openlp.plugins.media.forms.obsstreamform import ObsStreamForm
from openlp.plugins.media.forms.streamselectorform import StreamSelectorForm

FORM = 'openlp.plugins.media.forms.obsstreamform'


@patch(f'{FORM}.get_network_interfaces', return_value={'lo': {'ip': '127.0.0.1'}, 'eth': {'ip': '192.168.1.5'}})
def test_obs_stream(mocked_interfaces: MagicMock, settings: Settings):
    """Test the addresses and the stream which is saved"""
    callback = MagicMock()
    form = ObsStreamForm(None, callback)
    assert form.address_edit.text() == 'udp://127.0.0.1:5004?pkt_size=1316'
    form.source_combo_box.setCurrentIndex(1)
    form.port_spin_box.setValue(6000)
    form.name_edit.setText('Regia && sala')
    assert form.address_edit.text() == 'udp://192.168.1.5:6000?pkt_size=1316'
    form.accept()
    assert parse_stream_path(callback.call_args.args[0]) == (MediaType.NetworkStream, 'Regia & sala',
                                                             'udp://0.0.0.0:6000', '')


@patch(f'{FORM}.critical_error_message_box')
def test_obs_stream_without_name(mocked_message_box: MagicMock, settings: Settings):
    """Test that the name is needed"""
    callback = MagicMock()
    form = ObsStreamForm(None, callback)
    form.name_edit.setText(' ')
    form.accept()
    mocked_message_box.assert_called_once()
    callback.assert_not_called()


def test_open_saved_network_stream(settings: Settings):
    """Test that a stream which was saved can be opened and saved again"""
    callback = MagicMock()
    form = NetworkStreamSelectorForm(None, callback, True)
    form.set_mrl('networkstream: &&udp://127.0.0.1:5004&&')
    assert form.net_mrl_lineedit.text() == 'udp://127.0.0.1:5004'
    form.accept()
    callback.assert_called_once_with('networkstream: &&udp://127.0.0.1:5004&&')


@patch('openlp.plugins.media.forms.streamselectordialog.QMediaDevices')
def test_audio_delay(mocked_devices: MagicMock, settings: Settings):
    """Test that the delay is saved and read again"""
    mocked_devices.videoInputs.return_value = [MagicMock(**{'description.return_value': 'Cam'})]
    mocked_devices.audioInputs.return_value = []
    callback = MagicMock()
    form = StreamSelectorForm(None, callback)
    form.set_mrl('devicestream:x&&qt6video=Cam;qt6audio=&&audiodelay=150')
    assert form.capture_widget.audio_delay_spin_box.value() == 150
    form.stream_name_edit.setText('Palco')
    form.capture_widget.audio_delay_spin_box.setValue(200)
    form.accept()
    callback.assert_called_once_with('devicestream:Palco&&qt6video=Cam;qt6audio=&&audiodelay=200')
