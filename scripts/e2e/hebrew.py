# flake8: noqa
"""hebrew.py <repo> <packages> [folder for pictures]: a song with verses in Hebrew, with our letters, and in Italian is translated in the real application. The folder needs the packages he-en and en-it"""
import sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent)); import boot
MODELS, out = Path(sys.argv[2]), sys.argv[3] if len(sys.argv) > 3 else None
def scenario(check, spin, root):
    from openlp.core.common.registry import Registry
    from openlp.core.lib import translation
    from openlp.plugins.songs.lib import clean_song
    from openlp.plugins.songs.lib.db import Song
    from openlp.plugins.songs.lib.openlyricsxml import SongXML
    r = Registry(); live = r.get('live_controller'); songs = r.get('songs'); manager = songs.plugin.manager
    translation.get_packages_path = lambda: MODELS
    x = SongXML(); x.add_verse_to_lyrics('v', '1', 'Al kol hanissim\nve-al hapurkan'); x.add_verse_to_lyrics('v', '2', 'Shema Yisrael\nAdonai Eloheinu Adonai echad'); x.add_verse_to_lyrics('v', '3', 'Per tutti i miracoli\ne per la tua salvezza')
    song = Song(title='Al kol hanissim', lyrics=str(x.extract_xml(), 'utf-8'), verse_order='v1 v2 v3', search_title='', search_lyrics=''); clean_song(manager, song); manager.save_object(song); song.init_on_load(True)
    songs.go_live_remote([song.id, True]); spin(1500)
    check('it is live', live.service_item is not None and len(translation.get_slides(live.service_item)) == 3)
    slides = translation.get_slides(live.service_item); tm = r.get('translation_manager')
    check('the language of every verse', tm.get_source_languages(slides) == ['he-latn', 'he-latn', 'it'], tm.get_source_languages(slides))
    check('both packages are there', tm.get_problem(slides, 'it') is None)
    live.translate_item('it')
    end = time.time() + 45
    while time.time() < end and not all(tm.store.get(lines, 'it') for lines in slides): spin(300)
    result = [tm.store.get(lines, 'it') for lines in slides]; print(result)
    check('the Hebrew is translated', all(result[:2]) and 'miracoli' in ' '.join(result[0]).lower() and 'signore' in ' '.join(result[1]).lower(), result)
    check('the Italian is not shown twice', result[2] is not None and not any(result[2]), result)
    spin(1500); shown = live.displays[0]._run_javascript('Reveal.getCurrentSlide().innerText.trim()', is_sync=True); print(repr(shown))
    check('both are on the screen', 'Al kol hanissim' in shown and 'miracoli' in shown.lower(), shown)
    # A line of the archive
    from openlp.core.ui.translationform import TranslationForm
    x = SongXML(); x.add_verse_to_lyrics('v', '1', "Vehi she'amda la'avoteinu velanu")
    added = Song(title='Vehi Sheamda', lyrics=str(x.extract_xml(), 'utf-8'), verse_order='v1', search_title='', search_lyrics=''); clean_song(manager, added); manager.save_object(added); added.init_on_load(True)
    songs.go_live_remote([added.id, True]); spin(1200)
    translation.get_packages_path = lambda: Path('C:/does/not/exist')
    slides = translation.get_slides(live.service_item)
    check('the archive needs no package', tm.get_problem(slides, 'it') is None)
    live.translate_item('it'); spin(2500)
    result = [tm.store.get(lines, 'it') for lines in slides]; print(result)
    check('it has the translation of the archive', result[0] and result[0][0] == 'È questa che ha sostenuto i nostri padri e noi', result)
    # The whole song of two lines, of which nothing is needed but the archive
    x = SongXML(); x.add_verse_to_lyrics('v', '1', 'Hineh ma tov uma naim\nshevet achim gam yachad')
    short = Song(title='Hineh Ma Tov', lyrics=str(x.extract_xml(), 'utf-8'), verse_order='v1', search_title='', search_lyrics=''); clean_song(manager, short); manager.save_object(short); short.init_on_load(True)
    songs.go_live_remote([short.id, True]); spin(1200); slides = translation.get_slides(live.service_item)
    check('two lines are enough', tm.get_source_languages(slides) == ['he-latn'] and tm.get_problem(slides, 'it') is None, tm.get_problem(slides, 'it'))
    live.translate_item('it'); spin(2500); print(tm.store.get(slides[0], 'it')); check('and are translated', 'fratelli' in ' '.join(tm.store.get(slides[0], 'it') or []), slides)
    if out: live.grab().save(out + '/hineh.png')
    # Another version is chosen, saved, and stays
    translation.get_packages_path = lambda: MODELS
    form = TranslationForm(slides, 'it', r.get('main_window')); form.show(); form.on_versions_clicked(0)
    end = time.time() + 60
    while time.time() < end and not getattr(form, 'versions_menu', None): spin(200)
    menu = getattr(form, 'versions_menu', None); texts = [action.text() for action in menu.actions()] if menu else []; print(texts)
    check('there are several versions', len(texts) > 1, texts)
    if out: form.grab().save(out + '/hebrew_versions.png')
    if len(texts) > 1:
        menu.close(); menu.actions()[1].trigger(); chosen = form.edits[0].toPlainText(); form.accept(); spin(300)
        check('the chosen one is saved', '\n'.join(tm.store.get(slides[0], 'it')) == chosen, chosen)
        tm.store.forget(slides, 'it'); check('it stays', '\n'.join(tm.store.get(slides[0], 'it')) == chosen)
    if out: r.get('main_window').grab().save(out + '/hebrew.png')
boot.run(sys.argv[1], scenario, timeout=200)
