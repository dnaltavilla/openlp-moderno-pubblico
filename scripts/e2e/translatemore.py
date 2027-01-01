# flake8: noqa
"""translatemore.py <repo> <outdir> [online]: a translation with more lines than the text, the space above it, Hebrew with our letters, and the online service if wanted"""
import sys, os; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import boot; OUT = sys.argv[2]; ONLINE = 'online' in sys.argv
def scenario(check, spin, root):
    from PySide6 import QtCore, QtWidgets; from openlp.core.common.registry import Registry; from openlp.core.lib.serviceitem import ServiceItem; from openlp.core.ui.translationform import TranslationForm
    from openlp.plugins.songs.lib import clean_song; from openlp.plugins.songs.lib.db import Song; from openlp.plugins.songs.lib.openlyricsxml import SongXML
    r = Registry(); live = r.get('live_controller'); songs = r.get('songs'); mw = r.get('main_window'); manager = r.get('translation_manager'); mgr = songs.plugin.manager; mw.resize(1300, 760); mw.show()
    def add(title, *verses):
        x = SongXML(); [x.add_verse_to_lyrics('v', str(n + 1), v) for n, v in enumerate(verses)]; s = Song(title=title, lyrics=str(x.extract_xml(), 'utf-8'), verse_order='', search_title='', search_lyrics='')
        clean_song(mgr, s); mgr.save_object(s); s.init_on_load(True); return s.id
    def js(code): v = live.displays[0]._run_javascript(code, is_sync=True); return v if hasattr(v, 'toVariant') else v
    shown = lambda: js('Reveal.getCurrentSlide().innerText.trim()')
    def wait(f, ms=25000):
        t = QtCore.QDeadlineTimer(ms)
        while not f() and not t.hasExpired(): spin(30)
        return f()
    one = add('Prova', 'Prima riga del canto\nseconda riga del canto', 'Altra strofa qui\ncon due righe'); songs.go_live_remote([one, True]); spin(1200)
    from openlp.core.lib.translation import get_slides
    slides = get_slides(live.service_item); manager.store.save([(slides[0], ['First line', 'second line']), (slides[1], ['Other', 'verse'])], 'en', 'local'); live.show_translation('en'); spin(300)
    live.on_correct_translation(); form = [w for w in QtWidgets.QApplication.topLevelWidgets() if isinstance(w, TranslationForm) and w.isVisible()][0]
    form.edits[0].setPlainText('First line\nsecond line\na third line'); spin(100); form.grab().save(f'{OUT}/more_form.png'); form.accept(); spin(400)
    check('three lines under two', shown().split('\n')[-3:] == ['First line', 'second line', 'a third line'], repr(shown()))
    gap = lambda: float(js("(() => { const t = document.querySelector('section.present .translation') || Reveal.getCurrentSlide().querySelector('.translation'); return parseFloat(getComputedStyle(t).marginTop) / parseFloat(getComputedStyle(t).fontSize) })()"))
    check('space of a new theme', abs(gap() - .3) < .01, gap()); mw.grab().save(f'{OUT}/more_30.png')
    theme = live.service_item.get_theme_data(); theme.font_translation_gap = 150; ServiceItem.get_theme_data = lambda self, level=None: theme
    def again(): live.service_item._clear_slides_cache(); live._process_item(live.service_item, 0); spin(600)
    again(); check('space of the theme', abs(gap() - 1.5) < .01, gap()); mw.grab().save(f'{OUT}/more_150.png')
    theme.font_translation_below_line = True; again(); check('below every line', shown().split('\n') == ['Prima riga del canto', 'First line', 'seconda riga del canto', 'second line', 'a third line'] or shown().replace('\n\n', '\n').split('\n') == ['Prima riga del canto', 'First line', 'seconda riga del canto', 'second line', 'a third line'], repr(shown())); mw.grab().save(f'{OUT}/more_line.png')
    mw.settings.setValue('themes/lines per slide', 1); again(); check('a line at a time', [d['translation'] for d in live.service_item.display_slides[:2]] == ['First line', 'second line\na third line'], [d['translation'] for d in live.service_item.display_slides]); mw.settings.setValue('themes/lines per slide', 0); again()
    tf = r.get('theme_manager').theme_form; tf.theme = theme; tf.set_translation_page_values(); check('wizard shows it', tf.translation_page.gap == 150); tf.translation_page.resize(700, 480); tf.translation_page.grab().save(f'{OUT}/more_theme.png')
    mw.settings.setValue('translation/source', 'it'); mw.settings.setValue('translation/language', 'it')
    two = add('Hava nagila', 'Hava nagila (x3)\nvenismecha', 'Uru, uru achim\nuru achim belev sameach'); songs.go_live_remote([two, True]); spin(800)
    slides = get_slides(live.service_item); check('Hebrew', manager.get_source_languages(slides) == ['he-latn'] * 2, manager.get_source_languages(slides))
    live.fill_translate_menu(); menu = live.translate_button.menu(); sub = menu.findChildren(QtWidgets.QMenu)[-1]; names = [a.text() for a in sub.actions()]; check('languages to choose', len(names) > 20 and [a.isChecked() for a in sub.actions()][0], names[:6]); sub.adjustSize(); sub.grab().save(f'{OUT}/more_menu.png')
    live.set_source_language('en'); check('chosen by the user', manager.get_source_languages(slides) == ['en'] * 2); spin(300)
    for box in list(manager.package_boxes.values()): box.reject()
    live.fill_translate_menu(); check('ticked', [a.text() for a in menu.findChildren(QtWidgets.QMenu)[-1].actions() if a.isChecked()] == ['English']); manager.store.set_source(slides, None)
    if ONLINE:
        mw.settings.setValue('translation/service', 'mymemory'); live.translate_item('it'); check('translated online', wait(lambda: live.service_item.translation_language == 'it')); spin(300); print('   ', repr(shown()), manager.failed_languages)
boot.run(sys.argv[1], scenario, timeout=100, qpa=os.environ.get('E2E_QPA', 'offscreen'))
