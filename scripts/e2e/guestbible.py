# flake8: noqa
"""guestbible.py <repo> [folder for pictures]: a Bible is live, and the guests read the same verses in the Bible of their language"""
import json, os, sys; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import boot
OUT = sys.argv[2] if len(sys.argv) > 2 else None
def scenario(check, spin, root):
    from pathlib import Path
    from PySide6 import QtCore, QtWebEngineCore, QtWebEngineWidgets
    from openlp.core.common.registry import Registry
    from openlp.core.common.enum import LayoutStyle
    from openlp.plugins.bibles.lib.db import BibleDB
    from openlp.plugins.bibles.lib.importers.http import HTTPBible
    from openlp.core.ui.guestform import show_guest_form
    r = Registry(); live = r.get('live_controller'); bibles = r.get('bibles'); m = bibles.plugin.manager; guests = r.get('guest_manager'); s = r.get('settings'); sm = r.get('service_manager')
    s.setValue('translation/source', 'it'); s.setValue('guests/port', 4419); s.setValue('translation/languages', [])
    def bible(name, language, word, **meta):
        b = BibleDB(bibles.plugin, path=m.path, name=name, file=Path(name + '.sqlite')); [b.save_meta(k, v) for k, v in {'name': name, 'language_id': language, 'copyright': '', 'permissions': '', **meta}.items()]
        # Every Bible calls the book in its own way. Only the number is the same.
        book = b.create_book({'it': 'Giovanni', 'en': 'John', 'es': 'Juan'}[word], 43, 2)
        if not meta: [b.create_verse(book.id, c, v, f'{word} parola {"abc" * v} capitolo') for c in (1, 2, 3, 4) for v in range(1, 37) if (word, v) != ('en', 20)]
        b.session.commit()
    bible('Italiana', 56, 'it'); bible('English One', 30, 'en'); bible('English Two', 30, 'en'); bible('Española', 110, 'es', download_source='BibleGateway', download_name='X')
    asked = []
    class Found:
        book, chapter, verse_list = 'Juan', 3, {n: f'es web {n}' for n in range(1, 37)}
        def has_verse_list(self): return True
    def get_chapter(self, book, chapter): asked.append((book, chapter, QtCore.QThread.currentThread() == r.get('application').thread())); return Found() if chapter == 3 else None
    HTTPBible.get_chapter = get_chapter
    m.reload_bibles(); r.execute('bibles_load_list'); spin(300)
    choices = bibles.plugin.other_bibles.get_choices(); check('a Bible for every language', choices.get('en') == ['English One', 'English Two'] and choices.get('it') == ['Italiana'] and choices.get('es') == ['Española'], choices)
    form = show_guest_form(); form.enabled_check_box.click(); t = QtCore.QElapsedTimer(); t.start()
    while not guests.is_running and t.elapsed() < 8000: spin(30)
    check('the languages without any package', guests.languages == ['en', 'es'], guests.languages)
    class Phone:
        def __init__(self, lang):
            self.profile = QtWebEngineCore.QWebEngineProfile(); self.profile.setHttpAcceptLanguage(lang); self.v = QtWebEngineWidgets.QWebEngineView(self.profile); self.v.resize(390, 780); self.v.show(); self.v.load(QtCore.QUrl('http://127.0.0.1:4419/'))
        def js(self, code):
            got = []; self.v.page().runJavaScript(code, got.append); n = 0
            while not got and n < 300: spin(10); n += 1
            return got[0] if got else None
        words = lambda self: self.js("document.querySelector('#words').innerText.trim()")
        source = lambda self: self.js("document.querySelector('#from').hidden ? null : document.querySelector('#from').textContent")
        def until(self, test, ms=6000):
            for _ in range(ms // 50):
                if test(self.words() or ''): return True
                spin(50)
            return False
    en, it, es = Phone('en-GB'), Phone('it-IT'), Phone('es-ES'); n = 0
    while sum(guests.guests.values()) < 3 and n < 200: spin(30); n += 1
    bibles.bible = m.get_bibles()['Italiana']; tab = bibles.settings_tab
    def show(reference, style, row=0):
        tab.layout_style = style; bibles.search_results = m.get_verses('Italiana', m.parse_ref('Italiana', reference), False); items = bibles.build_list_widget_items(bibles.build_display_results(bibles.bible, None, bibles.search_results)); item = bibles.build_service_item(items); live.add_service_manager_item(item, row); spin(200); return item
    show('Giovanni 3:16-18', LayoutStyle.VersePerSlide); ref = lambda v: 'en parola ' + 'abc' * v + ' capitolo'
    check('the same verse in English', en.until(lambda w: w == '16 ' + ref(16)), en.words()); check('and which Bible it is', en.source() == 'John 3:16 · English One', en.source()); check('Italians see the original', it.until(lambda w: 'it parola' in w) and not it.source(), (it.words(), it.source()))
    check('Spanish comes from the internet', es.until(lambda w: w == '16 es web 16') and es.source() == 'Juan 3:16 · Española', (es.words(), es.source())); check('asked once, and not in the thread of the windows', asked == [('Juan', 3, False)], asked)
    live.on_slide_selected_index([1]); check('follows the slides', en.until(lambda w: w.startswith('17 ')) and es.until(lambda w: w == '17 es web 17'), (en.words(), es.words()))
    # Several verses on a slide, and a slide which does not fit
    item = show('Giovanni 3:1-4', LayoutStyle.Continuous); check('all the verses of a slide', en.until(lambda w: w.count('capitolo') == 4 and w.startswith('1 ')) and en.source() == 'John 3:1-4 · English One', (en.words(), en.source()))
    if OUT: en.v.grab().save(f'{OUT}/guest_bible.png')
    item = show('Giovanni 3:1-36', LayoutStyle.Continuous); pages = len(item.display_slides); seen = []
    check('a long passage has many slides', pages > 3, pages)
    for row in range(pages):
        refs = bibles.plugin.other_bibles.get_references(live.service_item, row); seen.append([v[2] for v in refs])
    flat = [v for one in seen for v in one]; check('every slide has its verses, in order and all of them', sorted(set(flat)) == list(range(1, 37)) and all(one == list(range(one[0], one[-1] + 1)) for one in seen) and all(b[0] in (a[-1], a[-1] + 1) for a, b in zip(seen, seen[1:])), seen)
    # What is not there
    show('Giovanni 3:20', LayoutStyle.VersePerSlide); spin(500); check('a verse which this Bible does not have: the original', en.until(lambda w: 'it parola' in w) and not en.source(), (en.words(), en.source()))
    show('Giovanni 4:2', LayoutStyle.VersePerSlide); spin(600); check('no connection: the original, and nothing breaks', es.until(lambda w: 'it parola' in w) and ('Juan', 4, False) in asked, (es.words(), asked)); n = len(asked); live.on_slide_selected_index([0]); spin(500); check('it does not ask again and again', len(asked) == n, asked)
    # Another Bible, or a translation
    spin(100); box = form.bible_combo_boxes['en']; check('the Bibles to choose', [box.itemText(i) for i in range(box.count())][:2] == ['English One', 'English Two'] and set(form.bible_combo_boxes) == {'en', 'es', 'it'}); box.setCurrentIndex(1); box.activated.emit(1); show('Giovanni 3:16', LayoutStyle.VersePerSlide); check('the chosen one', en.until(lambda w: w.startswith('16 ')) and en.source() == 'John 3:16 · English Two', en.source()); 
    if OUT: form.grab().save(f'{OUT}/guest_bible_form.png')
    # The Bible is English, and most guests speak Italian
    bibles.bible = m.get_bibles()['English One']; tab.layout_style = LayoutStyle.VersePerSlide
    results = m.get_verses('English One', m.parse_ref('English One', 'John 3:16'), False); live.add_service_manager_item(bibles.build_service_item(bibles.build_list_widget_items(bibles.build_display_results(bibles.bible, None, results))), 0)
    check('Italian for an English Bible', it.until(lambda w: w.startswith('16 it parola')) and it.source() == 'Giovanni 3:16 · Italiana', (it.words(), it.source())); check('and English is the original', en.until(lambda w: 'en parola' in w) and not en.source(), (en.words(), en.source()))
    # Light and dark
    en.js("get('look').click()"); check('light', en.js("getComputedStyle(document.body).backgroundColor") == 'rgb(236, 239, 246)')
    if OUT: en.v.grab().save(f'{OUT}/guest_light.png')
    # The service remembers the verses
    old = live.service_item; from openlp.core.lib.serviceitem import ServiceItem; again = ServiceItem(); again.set_from_service({'serviceitem': json.loads(json.dumps(old.get_service_repr(False), default=str))}); check('saved with the service', again.data_string.get('verses') == old.data_string['verses'] and again.data_string['verses'][0][0][:3] == [43, 3, 16], again.data_string)
boot.run(sys.argv[1], scenario, {'api/port': 4416, 'api/websocket port': 4417, 'core/display on monitor': True}, timeout=90)
