# flake8: noqa
"""speed.py <repo> [profile]: how long the usual actions block the window, with 1000 songs and 25 items in the service"""
import cProfile, os, pstats, sys, time; HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); import boot; sys.path.insert(0, sys.argv[1]); PROFILE = len(sys.argv) > 2
def scenario(check, spin, root):
    from PySide6 import QtCore
    from openlp.core.common.registry import Registry
    from openlp.plugins.songs.lib.db import Song, Author; from openlp.plugins.songs.lib import clean_song; from openlp.plugins.songs.lib.openlyricsxml import SongXML
    r = Registry(); live = r.get('live_controller'); prev = r.get('preview_controller'); songs = r.get('songs'); mw = r.get('main_window'); svc = r.get('service_manager'); mgr = songs.plugin.manager
    mw.resize(1300, 800); mw.show()
    ids = []
    for n in range(1000):
        x = SongXML(); [x.add_verse_to_lyrics(t, str(i), f'Signore {n}, tu sei la mia luce {i}\nCanterò per sempre la tua bontà\nla roccia su cui io starò\nper tutta la mia vita') for t, i in (('v', 1), ('c', 1), ('v', 2), ('v', 3), ('b', 1))]
        s = Song(title=f'Canto numero {n}', lyrics=str(x.extract_xml(), 'utf-8'), search_title='', search_lyrics='', verse_order='v1 c1 v2 c1 v3 c1 b1 c1', copyright=''); s.init_on_load(); clean_song(mgr, s); mgr.session.add(s)
        if n % 200 == 199: mgr.session.commit()
    mgr.session.commit(); ids = [i for (i,) in mgr.session.query(Song.id).order_by(Song.id)]
    songs.on_search_text_button_clicked(); spin(500)
    # What the user waits for: the longest time in which the window does not answer, until nothing happens any more
    def action(name, function, quiet=700):
        beat = [time.perf_counter()]; gaps = [0]; t0 = time.perf_counter(); last = [t0]
        def tick():
            now = time.perf_counter(); gap = now - beat[0]; beat[0] = now
            if gap > .04: gaps.append(gap); last[0] = now
        timer = QtCore.QTimer(); timer.setTimerType(QtCore.Qt.TimerType.PreciseTimer); timer.timeout.connect(tick); timer.start(5)
        p = cProfile.Profile() if PROFILE else None; p and p.enable(); function(); direct = time.perf_counter() - t0
        while time.perf_counter() - last[0] < quiet / 1000: spin(20)
        p and p.disable(); timer.stop()
        print(f'TIME {name}: call {direct * 1000:.0f} ms, longest block {max(gaps) * 1000:.0f} ms, blocked in all {sum(gaps) * 1000:.0f} ms', flush=True)
        if p: pstats.Stats(p).sort_stats('cumulative').print_stats(45)
    for i in ids[:25]: songs.add_to_service_remote([songs.create_item_from_id(i), True]); 
    spin(1500)
    entry = lambda n: svc.service_items[n]['service_item']
    action('first live', lambda: live.add_service_manager_item(entry(0), 0)); action('live from the service', lambda: live.add_service_manager_item(entry(1), 0)); action('live again', lambda: live.add_service_manager_item(entry(2), 0))
    action('live from the library', lambda: live.add_service_item(songs.build_service_item(songs.create_item_from_id(ids[500])))); action('preview from the library', lambda: prev.add_service_item(songs.build_service_item(songs.create_item_from_id(ids[501]))))
    live.add_service_manager_item(entry(3), 0); spin(800); action('next slide', lambda: live.on_slide_selected_next())
    from openlp.plugins.songs.lib.verseedit import find_verse
    save = getattr(songs, '_save_verse', None) or songs._save_live_verse
    def edit():
        lyrics = mgr.get_object(Song, ids[3]).lyrics; slide = live.service_item.display_slides[0]
        position, old = find_verse(lyrics, slide['verse'], slide['text'])
        error = save(ids[3], position, old, old.replace('la roccia', 'la rupe')); assert not error, error
    def update():
        songs.remote_song = ids[3]; songs.remote_triggered = True
        try: item = songs.build_service_item(remote=True)
        finally: songs.remote_song = -1; songs.remote_triggered = None
        getattr(live, 'replace_edited_item', None) and live.replace_edited_item(item) or svc.replace_service_item(item)
    action('save a verse', edit); action('update the live song', update)
    action('list of the songs after the editor', songs.on_song_list_load)
    check('live text', 'la rupe' in live.service_item.display_slides[0]['text'])
boot.run(sys.argv[1], scenario, settings={'core/display on monitor': True, **{f'{name}/status': __import__('openlp.core.common.enum', fromlist=['x']).PluginStatus.Active for name in ('obs_studio', 'custom', 'alerts', 'songusage')}}, timeout=110)
