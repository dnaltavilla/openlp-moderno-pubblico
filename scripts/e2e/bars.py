# flake8: noqa
"""bars.py <repo> [folder for pictures]: when the live panel has more than one notice there is a space between them, and none is left when they are gone"""
import os, sys; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import boot
out = sys.argv[2] if len(sys.argv) > 2 else None
def scenario(check, spin, root):
    from openlp.core.common.registry import Registry
    from openlp.plugins.songs.lib.db import Song; from openlp.plugins.songs.lib import clean_song; from openlp.plugins.songs.lib.openlyricsxml import SongXML
    r = Registry(); live = r.get('live_controller'); preview = r.get('preview_controller'); songs = r.get('songs'); mw = r.get('main_window'); mw.resize(1400, 900); mw.show()
    x = SongXML(); x.add_verse_to_lyrics('v', '1', '\n'.join(f'una riga abbastanza lunga {n}' for n in range(1, 20))); s = Song(title='Prova', lyrics=str(x.extract_xml(), 'utf-8'), search_title='', search_lyrics='', verse_order=''); s.init_on_load(True); clean_song(songs.plugin.manager, s); songs.plugin.manager.save_object(s)
    songs.go_live(s.id); spin(900)
    bars = [bar for bar in (live.output_bar, live.hidden_bar, live.show_bar, live.edited_bar, live.pause_bar, live.fit_bar) if bar]
    top = lambda w: w.mapTo(live.controller, w.rect().topLeft()).y(); below = lambda: live.verse_bar if live.verse_bar.isVisible() else live.preview_widget
    for bar in bars: bar.hide()
    spin(200); start = top(below()); check('no empty space without a notice', start == 0, start)
    for bar in bars: bar.show()
    spin(300); gaps = [top(b) - top(a) - a.height() for a, b in zip(bars, bars[1:])]; check('space between all of them', len(bars) == 6 and all(gap >= 4 for gap in gaps), gaps)
    for bar in bars: bar.setVisible(bar in (live.output_bar, live.fit_bar))
    spin(300); gap = top(live.fit_bar) - top(live.output_bar) - live.output_bar.height(); check('also when some between them are hidden', 4 <= gap <= 8, gap)
    if out: live.panel.grab().save(f'{out}/bars.png')
    for bar in bars: bar.hide()
    spin(200); check('nothing is left', top(below()) == 0, top(below()))
boot.run(sys.argv[1], scenario, {'core/display on monitor': True}, timeout=60)
