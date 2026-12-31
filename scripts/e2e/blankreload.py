"""
What is hidden stays hidden when the outputs are made again, for example after the settings were changed.

    python blankreload.py <repo>
"""
import sys

import boot

STATE = """JSON.stringify([getComputedStyle(document.body).backgroundColor, document.body.classList.value,
    document.documentElement.classList.value, getComputedStyle(document.querySelector('.reveal')).opacity])"""


def scenario(check, spin, root):
    from openlp.core.common.registry import Registry
    from openlp.core.ui import HideMode
    from openlp.plugins.songs.lib.db import Song
    from openlp.plugins.songs.lib.openlyricsxml import SongXML

    live, songs = Registry().get('live_controller'), Registry().get('songs')
    xml = SongXML()
    xml.add_verse_to_lyrics('v', '1', 'Parola di prova')
    song = Song(title='Prova', lyrics=str(xml.extract_xml(), 'utf-8'), search_title='prova@',
                search_lyrics='parola di prova')
    songs.plugin.manager.save_object(song)
    songs.go_live(song.id, remote=True)
    spin(500)
    for mode, name in ((HideMode.Blank, 'black'), (HideMode.Theme, 'theme'), (None, 'shown')):
        live.set_hide_mode(mode)
        spin(900)
        before = live.display._run_javascript(STATE, is_sync=True)
        live.setup_displays()
        spin(1800)
        after = live.display._run_javascript(STATE, is_sync=True)
        modes = live.current_hide_mode, live.display.hide_mode
        check(f'{name}: the same after the outputs were made again', before == after and modes == (mode, mode),
              (before, after, *modes))


if __name__ == '__main__':
    boot.run(sys.argv[1], scenario, {'core/display on monitor': True, 'api/port': 4490, 'api/websocket port': 4491},
             timeout=60)
