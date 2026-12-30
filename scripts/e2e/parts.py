# flake8: noqa
"""parts.py <repo> [folder for pictures]: long texts are divided in parts on the screen, at once and without changing the settings of the livestream"""
import sys, time; sys.path.insert(0, __file__.rsplit('\\',1)[0].rsplit('/',1)[0]); import boot
out = sys.argv[2] if len(sys.argv) > 2 else None
def scenario(check, spin, root):
    import json
    from openlp.core.common.registry import Registry
    from openlp.core.lib.serviceitem import ServiceItem
    from openlp.core.lib import translation as tr
    r = Registry(); live = r.get('live_controller'); songs = r.get('songs'); display = live.displays[0]
    r.get('main_window').resize(1500, 850); spin(200)  # so that every button has its place
    js = lambda code: display._run_javascript(code, is_sync=True)
    M = r'''(() => { const s = Reveal.getCurrentSlide(); const a = s.parentElement.getBoundingClientRect(); return JSON.stringify({area: [a.left, a.top, a.right, a.bottom].map(Math.round), parts: [...s.querySelectorAll('.text-parts > div')].map(p => { const b = p.getBoundingClientRect(); return {box: [b.left, b.top, b.right, b.bottom].map(Math.round), lines: p.innerText.split('\n').filter(l => l.trim())}; }), text: s.innerText}); })()'''
    measure = lambda: json.loads(js(M))
    def choose(**values):
        for name, value in values.items(): live.set_text_parts('themes/text parts' + (' ' + name if name != 'parts' else ''), value)
        spin(1300); return measure()
    def shot(name):
        if out: display.grab().save(f'{out}/parts_{name}.png')
    def show(texts, title):
        item = ServiceItem(songs.plugin); item.title = title; item.add_icon()
        for i, t in enumerate(texts, 1): item.add_from_text(t, f'v{i}')
        live.add_service_item(item); spin(1300); return measure()
    long = '\n'.join(f'Riga {i} del canto' for i in range(1, 9))
    m = show([long, 'Seconda\ncorta'], 'Canto lungo'); check('whole at first', m['parts'] == [] and live.split_button.isVisibleTo(live.toolbar))
    rows = len(live.service_item.rendered_slides)
    t = time.perf_counter(); live.set_text_parts('themes/text parts', 2); print('ms', round((time.perf_counter() - t) * 1000)); spin(1300); m = measure(); p, a = m['parts'], m['area']
    check('two parts', [len(x['lines']) for x in p] == [4, 4], m); check('top and bottom', abs(p[0]['box'][1] - a[1]) <= 2 and 0 <= a[3] - p[1]['box'][3] <= 12 and p[1]['box'][1] > p[0]['box'][3], (a, p)); check('same slides', len(live.service_item.rendered_slides) == rows, rows); shot('edges')
    p = choose(first=2)['parts']; check('first part', [len(x['lines']) for x in p] == [2, 6]); choose(first=0)
    m = choose(layout='close'); p = m['parts']; gap = p[1]['box'][1] - p[0]['box'][3]; check('close', 0 < gap < 100, gap); shot('close')
    m = choose(layout='columns'); p = m['parts']; check('side by side', p[0]['box'][1] == p[1]['box'][1] and p[0]['box'][2] < p[1]['box'][0], p); shot('columns')
    p = choose(parts=3)['parts']; check('three', [len(x['lines']) for x in p] == [3, 3, 2])
    check('from', choose(parts=2, **{'from': 9})['parts'] == []); choose(**{'from': 6})
    live.preview_widget.change_slide(1); live.slide_selected(); spin(600); check('a short verse stays whole', measure()['parts'] == [] and 'corta' in measure()['text'])
    huge = '\n'.join(f'Riga {i}' for i in range(1, 31)); choose(parts=1); show([huge], 'Trenta righe'); whole = len(live.service_item.rendered_slides); m = choose(parts=2, layout='columns'); two = len(live.service_item.rendered_slides); check('columns hold more', two < whole, (whole, two))
    check('nothing is outside', all(x['box'][3] <= m['area'][3] + 2 for x in m['parts']), m); m = choose(layout='edges'); check('edges hold the same or one less', whole <= len(live.service_item.rendered_slides) <= whole + 1); check('nothing is outside at the edges', all(x['box'][3] <= m['area'][3] + 2 for x in m['parts']) and m['parts'][0]['box'][3] <= m['parts'][1]['box'][1], m)
    manager = r.get('translation_manager'); old = manager.get_translations; manager.get_translations = lambda s, l: {tr.get_key(w): [f'Line {i}' for i, _ in enumerate(w, 1)] for w in s} if l else {}
    show(['\n'.join(f'Riga {i}' for i in range(1, 7))], 'Tradotto'); live.show_translation('en'); spin(1300); p = measure()['parts']
    check('every part has its translation', [x['lines'] for x in p] == [['Riga 1', 'Riga 2', 'Riga 3', 'Line 1', 'Line 2', 'Line 3'], ['Riga 4', 'Riga 5', 'Riga 6', 'Line 4', 'Line 5', 'Line 6']] or [x['lines'] for x in p] == [[f'{w} {i}' for i in n for w in ('Riga', 'Line')] for n in ((1, 2, 3), (4, 5, 6))], p); shot('translation'); live.show_translation(None); manager.get_translations = old
    m = show(['{r}' + long + '{/r}'], 'Colore'); check('a tag over more lines', js("[...Reveal.getCurrentSlide().querySelectorAll('.text-parts > div')].every(p => p.querySelector('span[style*=red], [style*=red]'))"), m)
    m = choose(layout='columns'); show(['\n'.join(['بارك يا نفسي الرب'] * 8)], 'Arabo'); p = measure()['parts']; check('the first column is the right one in Arabic', p[0]['box'][0] > p[1]['box'][0], p); shot('arabic')
    live.fill_split_menu(); chosen = [a.text() for a in live.split_button.menu().actions() if a.isChecked()]; check('only the lines are in the menu', chosen == ['Whole verse'], chosen)
    check('off again', choose(parts=1)['parts'] == [])
boot.run(sys.argv[1], scenario, {'core/display on monitor': True}, timeout=70)
