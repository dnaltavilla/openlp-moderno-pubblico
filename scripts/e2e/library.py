# flake8: noqa
"""library.py <repo> [folder for pictures]: a new user has the whole library, Innari.it switches the songs on again, and the channels of a mixer can be chosen for the listening"""
import os, sys; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import boot
out = sys.argv[2] if len(sys.argv) > 2 else None
def scenario(check, spin, root):
    from unittest.mock import MagicMock, patch
    from PySide6 import QtMultimedia
    from openlp.core.common.enum import PluginStatus
    from openlp.core.common.registry import Registry
    from openlp.core.common.settings import Settings
    from openlp.core.ui import listeningform
    r = Registry(); mw = r.get('main_window'); plugins = r.get('plugin_manager'); mw.show(); spin(300)
    names = ('songs', 'bibles', 'images', 'media', 'custom', 'presentations')
    check('on without a choice', all(Settings.__default_settings__[f'{name}/status'] == PluginStatus.Active for name in names))
    check('on', all(plugins.get_plugin_by_name(name).is_active() for name in names))
    library = lambda: [mw.media_tool_box.itemText(i) for i in range(mw.media_tool_box.count())]
    songs = plugins.get_plugin_by_name('songs'); full = library()
    songs.toggle_status(PluginStatus.Inactive); spin(300)
    actions = (songs.import_innari_item, songs.import_innari_collection_item)
    check('the imports are still offered', all(action.isVisible() for action in (*actions, songs.import_song_text_item, songs.song_import_item)), library())
    from PySide6 import QtWidgets; B = QtWidgets.QMessageBox.StandardButton; ask = patch.object(QtWidgets.QMessageBox, 'question', return_value=B.No)
    with ask as asked, patch('openlp.plugins.songs.songsplugin.open_web_browser') as browser: songs.import_innari_item.trigger(); spin(200)
    check('a no changes nothing', not songs.is_active() and not browser.called and asked.call_count == 1, asked.call_args.args[2])
    with patch.object(QtWidgets.QMessageBox, 'question', return_value=B.Yes), patch('openlp.plugins.songs.songsplugin.open_web_browser') as browser: songs.import_innari_item.trigger(); spin(500)
    check('it switches the songs on', songs.is_active() and browser.call_count == 1 and sorted(library()) == sorted(full) and songs.import_song_text_item.isVisible(), library())
    check('the songs can be searched', songs.media_item is not None and songs.manager is not None)
    bibles = plugins.get_plugin_by_name('bibles'); bibles.toggle_status(PluginStatus.Inactive); spin(200)
    with patch.object(QtWidgets.QMessageBox, 'question', return_value=B.Yes) as asked, patch.object(type(bibles.media_item), 'on_import_click') as imported: bibles.import_bible_item.trigger(); spin(300)
    check('the same for the Bibles', bibles.is_active() and asked.call_count == 1 and imported.call_count == 1 and sorted(library()) == sorted(full))
    form = r.get('bibles').on_listen_click(); spin(200)
    device = MagicMock(); device.description.return_value = 'X-USB'; device.maximumChannelCount.return_value = 32; device.preferredFormat.return_value.channelCount.return_value = 32
    with patch.object(QtMultimedia.QMediaDevices, 'audioInputs', return_value=[device]):
        form.device_combo_box.clear(); form.load_devices(); form.options_button.click(); spin(200)
        first, second = form.channel_combo_boxes
        check('32 channels', first.count() == second.count() == 33 and first.isVisible() and not second.isEnabled(), first.count())
        form.options_panel.grab().save(f'{out or root}/channels_1.png')
        first.setCurrentIndex(17); first.activated.emit(17); second.setCurrentIndex(18); second.activated.emit(18); spin(100)
        check('chosen', form.get_channels() == [16, 17] and form.input_label.text().endswith('17 + 18'), form.input_label.text())
        form.scroll_area.window().grab(); form.grab().save(f'{out or root}/channels_2.png')
        form.load_devices(); check('kept', form.get_channels() == [16, 17])
boot.run(sys.argv[1], scenario, {'core/language': 'it'}, timeout=60)
