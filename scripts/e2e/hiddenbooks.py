# flake8: noqa
"""hiddenbooks.py <repo> [folder for pictures]: the songs which are only in hidden song books are not listed or found, and stay in the services"""
import sys, time; sys.path.insert(0, __file__.rsplit('\\',1)[0].rsplit('/',1)[0]); import boot
out = sys.argv[2] if len(sys.argv) > 2 else None
def scenario(check, spin, root):
    from openlp.core.common.registry import Registry
    from openlp.plugins.songs.lib import clean_song
    from openlp.plugins.songs.lib.db import Song, SongBook
    from openlp.plugins.songs.lib.hiddenbooks import get_hidden_books, set_book_hidden
    from openlp.plugins.songs.lib.openlyricsxml import SongXML
    from openlp.plugins.songs.lib.songfinder import SongFinder
    from openlp.plugins.songs.lib.ui import SongStrings
    r = Registry(); songs = r.get('songs'); m = songs.plugin.manager; form = songs.song_maintenance_form
    books = {}
    for name in ('Innario Rosso', 'Innario Blu'):
        books[name] = SongBook(name=name, publisher='Prova'); m.save_object(books[name])
    def add(title, words, *names):
        song = Song(); song.title = title; song.alternate_title = ''; song.verse_order = ''; xml = SongXML(); xml.add_verse_to_lyrics('v', '1', words); song.lyrics = str(xml.extract_xml(), 'utf-8'); song.copyright = song.comments = song.ccli_number = ''; song.theme_name = None
        for number, name in enumerate(names, 1): song.add_songbook_entry(books[name], str(number))
        clean_song(m, song); m.save_object(song); return song.id
    add('Rosso solo', 'Parole soltanto del rosso cantiamo insieme', 'Innario Rosso'); add('Blu solo', 'Parole soltanto del blu cantiamo insieme', 'Innario Blu'); add('In tutti e due', 'Questo canto ha due raccolte', 'Innario Rosso', 'Innario Blu'); add('Senza raccolta', 'Nessuna raccolta contiene questo')
    def rows(): return sorted(songs.list_view.item(i).text() for i in range(songs.list_view.count()))
    def search(text='', kind=None):
        if kind is not None: songs.search_text_edit.set_current_search_type(kind)
        songs.search_text_edit.setText(text); songs.on_search_text_button_clicked(); return rows()
    from openlp.plugins.songs.lib.mediaitem import SongSearch
    check('all at first', len(search('', SongSearch.Entire)) == 4, rows())
    sm = r.get('service_manager'); item = songs.build_service_item(songs.create_item_from_id(m.get_all_objects(Song, Song.title == 'Rosso solo')[0].id)); item.from_plugin = False; sm.add_service_item(item); spin(300)
    form.from_song_edit = False; form.reset_authors(); form.reset_topics(); form.reset_song_books(); form.type_list_widget.setCurrentRow(2); lw = form.song_books_list_widget
    lw.setCurrentRow(next(i for i in range(lw.count()) if 'Rosso' in lw.item(i).text())); form.hide_book_button.click(); spin(100)
    check('marked', 'Rosso' in lw.currentItem().text() and get_hidden_books(m) == {books['Innario Rosso'].id} and form.hide_book_button.text() not in ('Hide', 'Nascondi'), (lw.currentItem().text(), form.hide_book_button.text()))
    if out: form.resize(700, 420); form.show(); spin(300); form.grab().save(f'{out}/books.png'); form.hide()
    check('the library is refreshed', len(rows()) == 3 and not any('Rosso solo' in t for t in rows()), rows())
    check('words', search('rosso') == [t for t in search('rosso') if 'In tutti' in t]); check('titles', not search('Rosso', SongSearch.Titles)); check('lyrics', not search('soltanto del rosso', SongSearch.Lyrics)); check('books', len(search('Innario Blu ', SongSearch.Books)) == 2, rows())
    ids = lambda text: sorted(s['title'].split(' (')[0] for s in songs.find_quickly(text)); check('remote', ids('') == ['Blu solo', 'In tutti e due', 'Senza raccolta'] and 'Rosso solo' not in ids('soltanto rosso'), ids('')); check('old remote', len(songs.find_remote_songs('', 50)) == 3); check('names for the singers', len(songs.get_titles()) == 3)
    f = SongFinder(songs); f.prepare(); check('listening', not any('Rosso solo' in c.text for c in f.find('Parole soltanto del rosso cantiamo insieme', '')), f.find('Parole soltanto del rosso cantiamo insieme', ''))
    sm.service_manager_list.setCurrentItem(sm.service_manager_list.topLevelItem(0)); sm.make_live(); spin(900); live = r.get('live_controller'); check('the service still has it', live.service_item and live.service_item.title == 'Rosso solo'); check('it can be edited', songs.get_live_song() is not None)
    songs.favourite_toggle_button.setChecked(True); check('favourites with titles', search('solo', SongSearch.Titles) == []); one = m.get_all_objects(Song, Song.title == 'Blu solo')[0]; one.is_favourite = True; m.save_object(one); check('one favourite', len(search('solo', SongSearch.Titles)) == 1, rows()); songs.favourite_toggle_button.setChecked(False)
    form.hide_book_button.click(); check('shown again', len(search('', SongSearch.Entire)) == 4 and not get_hidden_books(m))
    empty = SongBook(name='Vuoto', publisher=''); m.save_object(empty); number = empty.id; set_book_hidden(m, number, True); m.delete_object(SongBook, number); check('a deleted book is forgotten', get_hidden_books(m) == set(), get_hidden_books(m))
    t = time.perf_counter(); search(''); print('ms', round((time.perf_counter() - t) * 1000))
boot.run(sys.argv[1], scenario, {'core/display on monitor': True}, timeout=60)
