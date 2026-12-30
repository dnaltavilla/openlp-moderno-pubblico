"""What is hidden stays hidden when the outputs are made again, for example after the settings were changed.   python blankreload.py <repo>"""
import sys, boot


def scenario(check, spin, root):
    import json
    from openlp.core.common.registry import Registry; from openlp.core.ui import HideMode; from openlp.plugins.songs.lib.db import Song; from openlp.plugins.songs.lib.openlyricsxml import SongXML
    r = Registry(); live = r.get('live_controller'); songs = r.get('songs')
    x = SongXML(); x.add_verse_to_lyrics('v', '1', 'Parola di prova'); s = Song(title='Prova', lyrics=str(x.extract_xml(), 'utf-8'), search_title='prova@', search_lyrics='parola di prova'); songs.plugin.manager.save_object(s)
    songs.go_live(s.id, remote=True); spin(500)
    page = lambda: live.display._run_javascript("JSON.stringify([getComputedStyle(document.body).backgroundColor, document.body.classList.value, document.documentElement.classList.value, getComputedStyle(document.querySelector('.reveal')).opacity])", is_sync=True)
    for mode, name in ((HideMode.Blank, 'black'), (HideMode.Theme, 'theme'), (None, 'shown')):
        live.set_hide_mode(mode); spin(900); before = page(); live.setup_displays(); spin(1800); after = page()
        check(f'{name}: the same after the outputs were made again', before == after and live.current_hide_mode == mode and live.display.hide_mode == mode, (before, after, live.current_hide_mode, live.display.hide_mode))


if __name__ == '__main__':
    boot.run(sys.argv[1], scenario, {'core/display on monitor': True, 'api/port': 4490, 'api/websocket port': 4491}, timeout=60)
