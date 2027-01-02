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
from unittest.mock import patch

from PySide6 import QtGui, QtWidgets

from openlp.plugins.songs.songsplugin import SongsPlugin


def test_plugin_about():
    result = SongsPlugin.about()

    assert result == (
        '<strong>Songs Plugin</strong>'
        '<br />The songs plugin provides the ability to display and manage songs.'
    )


def test_import_items_need_the_plugin(registry, settings):
    """Nothing can be imported in the library while the plugin is off, also from Innari.it"""
    names = ['song_import_item', 'import_songselect_item', 'import_song_text_item', 'import_innari_item',
             'import_innari_collection_item']
    menu = QtWidgets.QMenu()
    plugin = SongsPlugin.__new__(SongsPlugin)
    with patch('openlp.plugins.songs.songsplugin.create_action',
               side_effect=lambda parent, *args, **kwargs: QtGui.QAction(parent)), \
            patch('openlp.plugins.songs.songsplugin.innari.is_offered', return_value=True) as mocked_offered:
        plugin.add_import_menu_item(menu)
        assert [name for name in names if getattr(plugin, name).isVisible()] == []
        plugin.show_import_items(True)
        assert [name for name in names if getattr(plugin, name).isVisible()] == names
        mocked_offered.return_value = False
        plugin.show_import_items(True)
        assert [name for name in names if getattr(plugin, name).isVisible()] == names[:3]
