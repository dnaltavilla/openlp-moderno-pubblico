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
This module contains tests for the plugin class Song plugin.
"""
from unittest.mock import MagicMock, patch

import pytest
from PySide6 import QtGui, QtWidgets

from openlp.core.common.enum import PluginStatus
from openlp.core.common.registry import Registry
from openlp.plugins.songs.songsplugin import SongsPlugin


def test_plugin_about():
    result = SongsPlugin.about()

    assert result == (
        '<strong>Songs Plugin</strong>'
        '<br />The songs plugin provides the ability to display and manage songs.'
    )


def test_import_items_are_offered(registry, settings):
    """What imports songs is always there, and Innari.it only for those who can use it"""
    names = ['song_import_item', 'import_songselect_item', 'import_song_text_item', 'import_innari_item',
             'import_innari_collection_item']
    menu = QtWidgets.QMenu()
    plugin = SongsPlugin.__new__(SongsPlugin)
    with patch('openlp.plugins.songs.songsplugin.create_action',
               side_effect=lambda parent, *args, **kwargs: QtGui.QAction(parent)), \
            patch('openlp.plugins.songs.songsplugin.innari.is_offered', return_value=True) as mocked_offered:
        plugin.add_import_menu_item(menu)
        assert [name for name in names if getattr(plugin, name).isVisible()] == names
        mocked_offered.return_value = False
        plugin.show_import_items()
        assert [name for name in names if getattr(plugin, name).isVisible()] == names[:3]


@pytest.mark.parametrize('name', ['on_song_import_item_clicked', 'on_import_songselect_item_triggered',
                                  'on_import_song_text_item_triggered', 'on_import_innari_item_triggered',
                                  'on_import_innari_collection_item_triggered'])
def test_import_offers_to_switch_the_plugin_on(registry, settings, name):
    """Who imports while the songs are off is told so. Nothing happens without a yes, and with it the import goes on."""
    for service in ('application', 'main_window'):
        Registry().remove(service)
        registry.register(service, MagicMock())
    plugin = SongsPlugin.__new__(SongsPlugin)
    plugin.name, plugin.status, plugin.name_strings = 'songs', PluginStatus.Inactive, {'plural': 'Songs'}
    plugin.media_item, plugin.songselect_form, plugin.innari_form = MagicMock(), MagicMock(), MagicMock()
    buttons = QtWidgets.QMessageBox.StandardButton
    with patch.object(SongsPlugin, 'initialise') as mocked_initialise, patch.object(SongsPlugin, 'app_startup'), \
            patch('openlp.core.lib.plugin.QtWidgets.QMessageBox.question', return_value=buttons.No) as mocked_ask, \
            patch('openlp.plugins.songs.songsplugin.open_web_browser') as mocked_open:
        def count():
            return len(plugin.media_item.method_calls + plugin.songselect_form.method_calls +
                       plugin.innari_form.method_calls + mocked_open.mock_calls)

        getattr(plugin, name)()
        assert mocked_ask.call_count == 1 and count() == 0 and not plugin.is_active()
        mocked_ask.return_value = buttons.Yes
        getattr(plugin, name)()
        assert count() > 0 and settings.value('songs/status') == PluginStatus.Active
        getattr(plugin, name)()
    assert mocked_ask.call_count == 2
    mocked_initialise.assert_called_once_with()
