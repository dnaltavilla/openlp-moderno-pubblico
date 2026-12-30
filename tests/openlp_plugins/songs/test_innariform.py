"""
Test the form which imports a collection of Innari.it, and what asks the site for it
"""
import json
from unittest.mock import MagicMock, patch

import pytest

from openlp.core.common.registry import Registry
from openlp.plugins.songs.forms import innariform
from openlp.plugins.songs.lib import innarisite
from openlp.plugins.songs.lib.innari import InnariError

COLLECTIONS = json.dumps({'innari': [{'id': '1', 'nome': 'Prima', 'numeroBrani': 3},
                                     {'id': '2', 'nome': 'Seconda', 'numeroBrani': 4}]})


@pytest.fixture()
def form(settings, registry):
    """The form, with two collections and a site which does not answer by itself"""
    Registry().register('songs', MagicMock())
    Registry().register('main_window', MagicMock())
    dialog = innariform.InnariForm(None, MagicMock(), lambda text: True)
    dialog.site = MagicMock()
    dialog.on_collections_read(COLLECTIONS)
    dialog.permission_check_box.setChecked(True)
    yield dialog
    dialog.work_timer.stop()
    dialog.deleteLater()


def make_entry(number):
    """A song of a collection"""
    return {'id': number, 'title': f'Canto {number}', 'author': 'Anna', 'songbook': 'Prima', 'number': str(number),
            'text': 'testo'}


def begin(form, entries, existing=None):
    """Start an import, and give it the songs"""
    with patch.object(innariform, 'read_collection', return_value=entries), \
            patch.object(form, 'get_existing_songs', return_value=existing or {}):
        form.on_import_clicked()
        form.on_collection_read('{}')
    form.work_timer.stop()


def test_permission(form, settings):
    """Nothing is copied before the user says that it is allowed, which is only asked once"""
    form.permission_check_box.setChecked(False)
    assert not form.import_button.isEnabled()
    settings.setValue('songs/innari permission', True)
    dialog = innariform.InnariForm(None, MagicMock(), lambda text: True)
    assert dialog.permission_check_box.isHidden() and dialog.permission_check_box.isChecked()
    dialog.deleteLater()


def test_login(form):
    """After the login the collections are read again, and the chosen one stays"""
    form.collection_combo_box.setCurrentIndex(1)
    form.on_login_checked('{"ok":false,"error":"login_required"}')
    assert not form.login_button.isHidden() and form.login_timer.isActive()
    form.on_login_checked('{"ok":true,"groups":[]}')
    assert form.login_button.isHidden() and not form.login_timer.isActive()
    assert form.site.ask.call_args_list[0][0][0] == innariform.COLLECTIONS_PAGE
    form.on_collections_read(COLLECTIONS)
    assert form.collection_combo_box.currentData()['id'] == '2'


@pytest.mark.parametrize('with_numbers', [True, False])
def test_import(form, with_numbers):
    """The songs are saved in the song book of the collection, with a number if the user wants it"""
    form.numbers_check_box.setChecked(with_numbers)
    form.details_check_box.setChecked(False)
    begin(form, [make_entry(number) for number in (1, 2, 3)])
    results = [MagicMock(id=1), innariform.SongValidationError({'verses': 'required'}), MagicMock(id=3)]
    with patch.object(innariform, 'make_song', side_effect=lambda entry, *_: {'title': entry['title']}), \
            patch.object(innariform, 'WORK_TIME', 60), \
            patch.object(innariform, 'save_song', side_effect=results) as save:
        form.save_songs()
    assert save.call_args_list[0][0][1]['songbook'] == {'name': 'Prima', 'number': '1' if with_numbers else ''}
    assert (form.imported_count, form.failed_titles, form.is_importing) == (2, ['Canto 2'], False)
    assert 'Canto 2' in form.status_label.text()


def test_existing_song_gets_its_number(form):
    """A song which is there is not imported again, but its missing number is added"""
    entry = MagicMock(entry='')
    entry.songbook.name = 'Prima'
    song = MagicMock(songbook_entries=[entry])
    form.manager.get_object.return_value = song
    begin(form, [make_entry(131)], {131: 5})
    with patch.object(innariform, 'save_song') as mocked_save:
        form.save_songs()
        mocked_save.assert_not_called()
    assert entry.entry == '131' and (form.existing_count, form.numbered_count) == (1, 1)


def test_details(form):
    """They come after the songs, and without a connection they end"""
    begin(form, [make_entry(number) for number in range(1, 9)])
    with patch.object(innariform, 'make_song', side_effect=lambda entry, *_: {'title': entry['title']}), \
            patch.object(innariform, 'WORK_TIME', 60), \
            patch.object(innariform, 'save_song', side_effect=lambda *_, **__: MagicMock(id=9)):
        form.save_songs()
    assert form.step == 'details' and form.site.ask.call_args[0][1] == {'iddoc': '1'}
    with patch.object(innariform, 'add_song_details') as mocked_add:
        form.on_details_read('SongDetailRow"><span>Traduzione</span><strong>Ivo</strong>')
        assert mocked_add.call_args[0][1:] == (9, {'authors': [], 'translators': ['Ivo'], 'rights': [], 'notes': []})
    for _ in range(innariform.MAX_FAILURES):
        form.on_details_read(None)
    assert not form.is_importing and '4' in form.status_label.text()


def test_close(form):
    """The import goes on without the form, and the end of it is told in the main window"""
    form.on_import_clicked()
    form.reject()
    assert form.is_importing
    form.site.close.assert_not_called()
    form.on_collection_read(None)
    assert not form.is_importing
    form.main_window.show_status_message.assert_called_once()
    form.site.close.assert_called_once_with()


@pytest.fixture()
def site(qapp):
    """The part which asks the site, with a page which only remembers"""
    asking = innarisite.InnariSite()
    with patch.object(innarisite, 'get_web_browser'), patch.object(innarisite, 'BrowserPage') as mocked_page:
        asking.browser_page = mocked_page.return_value
        yield asking
    asking.close()


def test_site_answers(site):
    """A question waits for the page, and its answer reaches who has asked"""
    answer = MagicMock()
    site.ask('', {'iddoc': '7'}, answer, is_details=True)
    site.browser_page.runJavaScript.assert_not_called()
    site.on_load_finished(True)
    assert site.browser_page.runJavaScript.call_args[0][0] == 'window.openlpSite.ask(1, "./?iddoc=7", true)'
    site.on_answers('nonsense')
    site.on_answers(json.dumps([{'id': 1, 'isOk': True, 'text': 'x'}, {'id': 5, 'isOk': True, 'text': 'y'}]))
    answer.assert_called_once_with('x')
    assert not site.poll_timer.isActive()


def test_site_is_not_there(site):
    """Without the page, or without an answer for a long time, everybody is told"""
    answer = MagicMock()
    site.ask('a', {}, answer)
    site.on_load_finished(False)
    answer.assert_called_once_with(None)
    with patch.object(innarisite, 'MAX_TIME', -1):
        site.ask('a', {}, answer)
    site.on_poll()
    assert answer.call_count == 2


def test_error_texts(form):
    """Every reason has its own words"""
    assert len({form.get_error(InnariError(reason).reason) for reason in ('network', 'not-allowed', 'format')}) == 3
