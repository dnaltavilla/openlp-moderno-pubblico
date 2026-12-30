# flake8: noqa
"""centering.py <repo>: the text is in the same place with the same size after the translation has been shown and hidden"""
import sys, time; sys.path.insert(0, __file__.rsplit('\\',1)[0].rsplit('/',1)[0]); import boot
def scenario(check, spin, root):
    import copy, json
    from openlp.core.common.registry import Registry
    from openlp.core.lib import ItemCapabilities; from openlp.core.lib.serviceitem import ServiceItem
    from openlp.core.lib import translation as tr
    r = Registry(); live = r.get('live_controller'); songs = r.get('songs')
    TEXTS = {'short': ['Santo sei Signor\nper sempre regnerai'], 'long': ['\n'.join(f'Riga numero {i} del canto che è abbastanza lunga da riempire lo schermo' for i in range(1, 8)), 'Seconda strofa\ncorta']}
    M = r'''(() => { const s = Reveal.getCurrentSlide(); const w = document.createTreeWalker(s, NodeFilter.SHOW_TEXT); const o = []; let n;
      while (n = w.nextNode()) { if (n.parentElement.closest('.translation') || !n.data.trim()) continue; const g = document.createRange(); g.selectNodeContents(n); for (const b of g.getClientRects()) o.push([Math.round(b.left), Math.round(b.top), Math.round(b.width), Math.round(b.height)]); } return JSON.stringify(o); })()'''
    measure = lambda: json.loads(live.displays[0]._run_javascript(M, is_sync=True) or '[]')
    for name, texts in TEXTS.items():
        for below in (False, True):
            theme = r.get('theme_manager'); item = ServiceItem(songs.plugin); item.title = name; item.add_icon(); item.add_capability(ItemCapabilities.CanEdit) if False else None
            for i, t in enumerate(texts, 1): item.add_from_text(t, f'v{i}')
            data = item.get_theme_data(); data.font_translation_below_line = below; item.get_theme_data = lambda *a, d=data: d
            live.add_service_item(item); spin(1300); before = measure(); rows = len(live.service_item.rendered_slides)
            slides = tr.get_slides(live.service_item); manager = r.get('translation_manager'); old = manager.get_translations
            manager.get_translations = lambda s, l: {tr.get_key(w): [f'The line {i} of the song translated' for i, _ in enumerate(w)] for w in s} if l else {}
            t = time.perf_counter(); live.show_translation('en'); live.update_translation(); on = time.perf_counter() - t; spin(1200); shown = measure()
            check(f'{name} {below} translated', 'translated' in live.displays[0]._run_javascript('Reveal.getCurrentSlide().innerText', is_sync=True))
            t = time.perf_counter(); live.on_translate_clicked(); off = time.perf_counter() - t; spin(1200); hidden = measure(); check(f'{name} {below} hidden is as before', hidden == before and len(live.service_item.rendered_slides) == rows, f'\n   {before}\n   {hidden}')
            live.on_translate_clicked(); spin(1200); check(f'{name} {below} shown again', measure() == shown, f'\n   {shown}\n   {measure()}')
            live.show_translation(None); spin(1200); check(f'{name} {below} removed is as before', measure() == before, f'\n   {before}\n   {measure()}'); print('ms', round(on * 1000), round(off * 1000)); manager.get_translations = old
boot.run(sys.argv[1], scenario, {'translation/language': 'en'}, timeout=70)
