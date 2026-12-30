# flake8: noqa
"""keeplines.py <repo> [folder for pictures]: a theme which keeps the lines of a song, with one size for all of it"""
import os, sys; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import boot
out = sys.argv[2] if len(sys.argv) > 2 else None
def scenario(check, spin, root):
    from openlp.core.common.registry import Registry
    from openlp.core.lib.theme import Theme
    from openlp.plugins.songs.lib import clean_song
    from openlp.plugins.songs.lib.db import Song
    from openlp.plugins.songs.lib.openlyricsxml import SongXML
    r = Registry(); live = r.get('live_controller'); songs = r.get('songs'); tm = r.get('theme_manager'); mgr = songs.plugin.manager
    def make(title, *verses):
        x = SongXML(); [x.add_verse_to_lyrics('v', str(n), text) for n, text in enumerate(verses, 1)]
        s = Song(title=title, lyrics=str(x.extract_xml(), 'utf-8'), verse_order='', search_title='', search_lyrics='', copyright=''); clean_song(mgr, s); mgr.save_object(s); return s.id
    a = make('Lungo', 'Una riga corta\nun altra', 'Questa riga invece è molto più lunga delle altre\ne poi una corta\ne una terza', 'Fine')
    b = make('Corto', 'Una riga\ndue righe', 'Tre'); c = make('Impossibile', 'Corta', ' '.join(['parola'] * 60))
    def use(**k):
        t = Theme(); t.theme_name = 'Prova'; t.set_default_header_footer(); t.font_main_size = 60
        for n, v in k.items(): setattr(t, n, v)
        tm.save_theme(t); tm.global_theme = 'Prova'; r.get('settings').setValue('themes/global theme', 'Prova'); tm.load_themes(); r.get('renderer').set_theme_level(r.get('renderer').theme_level); return t
    def js(code): return live.displays[0]._run_javascript(code, is_sync=True)
    # The lines as they are on the screen: every different height of a piece of the text is one
    lines = "(() => { const s = Reveal.getCurrentSlide(), w = document.createTreeWalker(s, NodeFilter.SHOW_TEXT), y = new Set(); while (w.nextNode()) { const g = document.createRange(); g.selectNodeContents(w.currentNode); for (const q of g.getClientRects()) { if (q.width > 2) { y.add(Math.round(q.top / 8)); } } } return y.size; })()"
    size = "getComputedStyle(Reveal.getCurrentSlide()).fontSize"
    def show(sid):
        songs.go_live_remote([sid, True]); spin(1500); res = []
        for n in range(len(live.service_item.display_slides)): live.on_slide_selected_index([n]); spin(500); res.append((js(lines), js(size)))
        return res, [s.get('size') for s in live.service_item.rendered_slides]
    use(); before = show(a); print('without', before); check('without it a line is divided', before[0][1][0] > 3, before)
    t = use(font_main_keep_lines=True); tm.save_theme(t); check('it is saved', tm.get_theme_data('Prova').font_main_keep_lines is True)
    after = show(a); print('with', after); check('every line is one line', [n for n, _ in after[0]] == [2, 3, 1], after); check('one size for the whole song', len(set(after[1])) == 1 and len({s for _, s in after[0]}) == 1 and 24 <= after[1][0] < 60, after)
    if out: live.on_slide_selected_index([1]); spin(600); live.displays[0].grab().save(f'{out}/keep.png')
    short = show(b); print('short', short); check('a short song keeps the size of the theme', set(short[1]) == {60}, short)
    hard = show(c); print('impossible', hard); check('a line which never fits', len(set(hard[1])) == 1 and hard[1][0] >= 24, hard)
    # The theme wizard
    form = tm.theme_form; form.theme = tm.get_theme_data('Prova'); form.set_defaults() if hasattr(form, 'set_defaults') else None; form.set_main_area_page_values(); box = form.main_area_page.keep_lines_check_box
    check('the wizard knows it', box.isChecked() and not form.main_area_page.autosize_check_box.isEnabled() and not box.isHidden()); box.setChecked(False); form.update_theme(); check('and can change it', form.theme.font_main_keep_lines is False and form.main_area_page.autosize_check_box.isEnabled())
    if out: box.setChecked(True); form.main_area_page.resize(700, 420); form.main_area_page.grab().save(f'{out}/keep_page.png')
    r.get('plugin_manager').finalise_plugins()
boot.run(sys.argv[1], scenario, {'core/display on monitor': True, 'themes/hot reload': False}, timeout=80)
