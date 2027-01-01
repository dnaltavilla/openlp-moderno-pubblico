# flake8: noqa
"""translatefast.py <repo>: the translation is on for all the songs, and songs go live quickly while their translation becomes ready at the worst moment. Nothing goes round in circles."""
import os, sys; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import boot
def scenario(check, spin, root):
    from openlp.core.common.registry import Registry; from openlp.core.lib import translation; from openlp.core.ui import slidecontroller
    from openlp.plugins.songs.lib import clean_song; from openlp.plugins.songs.lib.db import Song; from openlp.plugins.songs.lib.openlyricsxml import SongXML
    r = Registry(); live = r.get('live_controller'); preview = r.get('preview_controller'); songs = r.get('songs'); mw = r.get('main_window'); manager = r.get('translation_manager'); db = songs.plugin.manager; mw.resize(1300, 760); mw.show()
    errors = []; old = sys.excepthook; sys.excepthook = lambda *a: (errors.append(a[0].__name__), old(*a))
    def add(number):
        x = SongXML(); [x.add_verse_to_lyrics('v', str(n), f'Canto numero {number} della strofa {n}\nche il popolo canta con gioia') for n in (1, 2, 3)]; s = Song(title=f'Canto {number}', lyrics=str(x.extract_xml(), 'utf-8'), verse_order='', search_title='', search_lyrics='')
        clean_song(db, s); db.save_object(s); s.init_on_load(True); return s.id
    ids = [add(n) for n in range(8)]
    class Service:
        name = 'mymemory'; limit = 500
        def translate(self, texts, source, target): return [f'EN {t}' for t in texts]
    save = lambda item: manager.store.save([(s, ['EN ' + line for line in s]) for s in translation.get_slides(item)], 'en', 'local')
    for name, value in (('translation/for all songs', True), ('translation/is on', True), ('translation/language', 'en'), ('translation/service', 'mymemory')): mw.settings.setValue(name, value)
    manager.get_service = lambda name=None: Service()
    # The translation is written while the song is being loaded, after it was looked for
    bar = slidecontroller.SlideController.update_fit_bar
    def late(self): self.service_item and save(self.service_item); return bar(self)
    slidecontroller.SlideController.update_fit_bar = late
    for i in ids[:3]: songs.go_live_remote([i, True]); spin(500); check('ready while it is loaded', live.service_item.has_visible_translation() and not errors, errors[:2])
    slidecontroller.SlideController.update_fit_bar = bar
    for i in ids[3:] * 2: songs.go_live_remote([i, True]); spin(60)
    for c in (preview, live, preview, live): c.add_service_item(songs.build_service_item(songs.create_item_from_id(ids[5]))); spin(20)
    spin(4000); check('after many quick ones', live.service_item.title == 'Canto 5' and live.service_item.has_visible_translation() and preview.service_item.has_visible_translation() and not errors, (live.service_item.title, errors[:3]))
    live.on_show_translation(False); spin(200); check('hidden for all', not live.service_item.has_visible_translation()); songs.go_live_remote([ids[1], True]); spin(500); check('also for the next one', not live.service_item.has_visible_translation() and not errors, errors[:3])
boot.run(sys.argv[1], scenario, {'core/display on monitor': False}, web=True, timeout=70)
