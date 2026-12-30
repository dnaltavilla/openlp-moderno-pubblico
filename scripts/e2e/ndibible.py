# flake8: noqa
"""ndibible.py <repo> <folder for the pictures>: one NDI output with a look for the songs and another one for the Bible"""
import sys, os, json; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import boot; OUT = sys.argv[2]
def scenario(check, spin, root):
    from pathlib import Path
    from openlp.core.common.registry import Registry
    from openlp.core.lib import ItemCapabilities
    from openlp.core.lib.serviceitem import ServiceItem
    from openlp.plugins.bibles.lib.db import BibleDB
    r = Registry(); live = r.get('live_controller'); bibles = r.get('bibles'); st = r.get('stream_manager')
    m = bibles.plugin.manager; b = BibleDB(bibles.plugin, path=m.path, name='Prova', file=Path('Prova.sqlite')); [b.save_meta(k, v) for k, v in (('name', 'Prova'), ('language_id', 73), ('copyright', ''), ('permissions', ''))]
    book = b.create_book('Salmi', 19, 1); [b.create_verse(book.id, c, 1, 'x') for c in range(1, 23)]; [b.create_verse(book.id, 23, v, t) for v, t in ((1, 'Il Signore è il mio pastore: nulla mi manca.'), (2, 'Egli mi fa riposare in verdeggianti pascoli, mi guida lungo le acque calme.'))]; b.session.commit(); m.reload_bibles(); bibles.reload_bibles()
    form = r.get('settings_form'); tab = form.stream_tab; tab.load(); tab.resize(780, 900); tab.show(); w = tab.output_widgets[0]; spin(300); tab.grab().save(f'{OUT}/ndib_off.png')
    w.bible_check_box.click(); w.widgets['size'].setValue(44); w.widgets['color'].color = '#ffe14d'; w.widgets['band'].setCurrentIndex(w.widgets['band'].findData('wide')); w.on_option_changed(); spin(300); tab.grab().save(f'{OUT}/ndib_bible.png')
    w.side_buttons.button(0).click(); spin(300); check('the songs are as before', w.widgets['size'].value() == 64 and w.widgets['band'].currentData() == 'none'); tab.grab().save(f'{OUT}/ndib_songs.png'); tab.save(); r.execute('config_stream_changed'); spin(400)
    o = st.outputs[0]; sender = o.sender
    x = ServiceItem(); x.name = 'songs'; x.title = 'Canto'; x.add_icon(); x.add_capability(ItemCapabilities.CanPreview); x.add_from_text('Prima riga\nSeconda riga'); live.add_service_item(x); spin(900)
    check('a song has its look', o.style['size'] == 64 and o.content[0][0][1] == 'Prima riga', (o.style['size'], o.content)); o.image.save(f'{OUT}/ndib_out_song.png')
    verses = m.get_verses('Prova', m.parse_ref('Prova', 'Salmi 23:1-2'), False); item = bibles.build_chapter_item(bibles.build_list_widget_items(bibles.build_display_results(bibles.bible, None, verses)))
    check('a passage', item is not None and item.name == 'bibles', item); live.add_service_item(item); spin(900)
    check('the Bible has its look', o.style['size'] == 44 and o.style['color'] == '#ffe14d' and 'pastore' in str(o.content[0]) and 'Salmi 23' in str(o.content[1]), (o.style['size'], o.content)); o.image.save(f'{OUT}/ndib_out_bible.png')
    check('the same source', st.outputs[0] is o and o.sender is sender and not o.error); live.add_service_item(x); spin(600); check('and back', o.style['size'] == 64)
    # The outputs with the slides have another theme
    tm = r.get('theme_manager'); names = tm.get_theme_names; tm.get_theme_names = lambda: [*names(), 'Solo Bibbia']; tab.load()
    w.kind_combo_box.setCurrentIndex(2); w.bible_check_box.setChecked(True); w.bible_theme_combo_box.setCurrentIndex(w.bible_theme_combo_box.count() - 1); name = w.bible_theme_combo_box.currentData(); tab.grab().save(f'{OUT}/ndib_slides.png'); check('there is a theme', bool(name)); tab.save(); r.execute('config_stream_changed'); spin(2500)
    d = live.ndi_displays[0]; used = []; old = tm.get_theme_data; tm.get_theme_data = lambda n: (used.append(n), old(n))[1]; live.add_service_item(item); spin(800); a = list(used); used.clear(); live.add_service_item(x); spin(800); tm.get_theme_data = old
    check('its theme is only for the Bible', name in a and name not in used, (a, used)); r.get('plugin_manager').finalise_plugins()
boot.run(sys.argv[1], scenario, settings={'core/ndi outputs': json.dumps([{'enabled': True, 'name': 'Prova Bibbia', 'kind': 'text', 'style': {}}]), 'core/display on monitor': True, 'custom/status': 1, 'core/language': 'it'}, timeout=80)
