# flake8: noqa
"""lines.py <repo> [folder for pictures]: songs are shown a few lines at a time, and everybody sees how much of the verse has been shown"""
import os; import sys, time; sys.path.insert(0, __file__.rsplit('\\',1)[0].rsplit('/',1)[0]); import boot
out = sys.argv[2] if len(sys.argv) > 2 else None
def scenario(check, spin, root):
    import threading
    from openlp.core.common.registry import Registry
    from openlp.core.lib import ItemCapabilities, translation as tr
    from openlp.core.lib.serviceitem import ServiceItem
    from openlp.core.widgets.verseprogress import PROGRESS_ROLE
    r = Registry(); live = r.get('live_controller'); songs = r.get('songs'); display = live.displays[0]; st = r.get('settings')
    r.get('main_window').resize(1500, 850); r.get('main_window').show(); spin(300)
    seen = lambda: [l for l in display._run_javascript("Reveal.getCurrentSlide().innerText", is_sync=True).split('\n') if l.strip()]
    def call(method, path, headers=None, **kw):
        import requests; box = []
        t = threading.Thread(target=lambda: box.append(requests.request(method, f'http://127.0.0.1:{os.environ.get("OPENLP_E2E_PORT", 4416)}/api/v2/{path}', headers=headers, timeout=20, **kw))); t.start()
        while t.is_alive(): spin(20)
        a = box[0]; return a.status_code, a.json() if a.content and a.status_code == 200 else None
    H = {'Authorization': call('POST', 'core/login', json={'username': 'openlp', 'password': 'prova-e2e'})[1]['token']}
    def show(texts, title):
        item = ServiceItem(songs.plugin); item.title = title; item.add_icon(); item.add_capability(ItemCapabilities.CanSoftBreak)
        for tag, t in texts: item.add_from_text(t, tag)
        live.add_service_item(item); spin(1200)
    def shot(name):
        if out: live.panel.grab().save(f'{out}/lines_{name}.png')
    V1 = 'Prima riga\nSeconda riga\n[---]\nTerza riga\nQuarta riga'; V2 = '{r}Uno\nDue\nTre{/r}\nQuattro\nCinque'
    show([('V1', V1), ('C1', 'Alleluia\nAlleluia'), ('V2', V2)], 'Canto di prova')
    rows = lambda: [s['text'].split('\n') for s in live.service_item.display_slides]; prog = lambda: [s.get('progress') for s in live.service_item.display_slides]
    check('whole at first', len(rows()) == 3 and prog() == [None] * 3, rows())
    live.preview_widget.change_slide(2); live.slide_selected(); spin(500)
    t = time.perf_counter(); live.set_text_parts('themes/lines per slide', 2); print('ms', round((time.perf_counter() - t) * 1000)); spin(1300)
    check('two lines', rows() == [['Prima riga', 'Seconda riga'], ['Terza riga', 'Quarta riga'], ['Alleluia', 'Alleluia'], ['Uno', 'Due'], ['Tre', 'Quattro'], ['Cinque']], rows())
    check('progress', prog() == [50, 100, None, 40, 80, 100], prog()); check('the same verse stays', live.preview_widget.current_slide_number() == 3 and seen() == ['Uno', 'Due'], (live.preview_widget.current_slide_number(), seen()))
    check('list knows it', live.preview_widget.item(0, 0).data(PROGRESS_ROLE) == (1, 2, 50)); check('no warning about long verses', not live.service_item.split_verses and live.fit_bar.isHidden()); shot('two')
    live.on_slide_selected_next(); spin(700); check('next lines', seen() == ['Tre', 'Quattro'], seen())
    check('the colour goes on', display._run_javascript("Reveal.getCurrentSlide().querySelector('[style*=red]').innerText", is_sync=True).strip() == 'Tre')
    status, data = call('GET', 'controller/live-text'); check('remote', [s.get('progress') for s in data['slides']] == prog() and data['slides'][1]['part'] == 2, data)
    status, data = call('GET', 'controller/live-item'); check('stage', data['slides'][0].get('progress') == 80, data['slides'])
    check('from the remote', call('POST', 'controller/lines-per-slide', H, json={'lines': 1})[0] == 204); spin(1300); check('one line', len(rows()) == 11 and prog()[:4] == [25, 50, 75, 100] and prog()[4:6] == [50, 100], (rows(), prog())); shot('one')
    check('read', call('GET', 'controller/lines-per-slide', H)[1] == {'lines': 1, 'most': 6}); check('login needed', call('POST', 'controller/lines-per-slide', json={'lines': 2})[0] == 401); check('wrong', [call('POST', 'controller/lines-per-slide', H, json={'lines': v})[0] for v in (-1, 99, '2', True, None)] == [400] * 5)
    live.fill_split_menu(); marked = [a.text() for a in live.split_button.menu().actions() if a.isChecked()]; check('menu', len(marked) == 1, marked)
    manager = r.get('translation_manager'); old = manager.get_translations; manager.get_translations = lambda s, l: {tr.get_key(w): [f'T {i}' for i, _ in enumerate(w, 1)] for w in s} if l else {}
    live.set_text_parts('themes/lines per slide', 2); spin(1200); live.show_translation('en'); spin(1200); live.on_slide_selected_index([1]); spin(700)
    check('translation', seen() == ['Terza riga', 'T 3', 'Quarta riga', 'T 4'] or seen() == ['Terza riga', 'Quarta riga', 'T 3', 'T 4'], seen()); check('progress with it', prog()[:2] == [50, 100]); live.show_translation(None); manager.get_translations = old
    from openlp.core.lib.guests import get_row_words
    show([('V1', V1), ('V2', V2)], 'Ospiti'); w = get_row_words(live.service_item); check('guests', w[1][0] == ['Terza riga', 'Quarta riga'] and w[1][2] == 2 and len(w[1][1]) == 4, w)
    from openlp.core.lib.verseorder import get_first_row
    check('second verse', get_first_row(live.service_item, 1) == 2)
    custom = ServiceItem(r.get('custom').plugin) if r.get('custom') else None
    if custom:
        custom.title = 'Avviso'; custom.add_icon(); custom.add_from_text('a\nb\nc\nd', '1'); live.add_service_item(custom); spin(900); check('only songs', len(live.service_item.display_slides) == 1)
    live.set_text_parts('themes/lines per slide', 0); spin(300); show([('V1', V1)], 'Intera'); check('whole again', len(rows()) == 1)
boot.run(sys.argv[1], scenario, {'core/display on monitor': True, 'api/authentication enabled': True, 'api/password': 'prova-e2e'}, timeout=80, web=True)
