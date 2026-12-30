"""
Test the songs of Innari.it
"""
import json
from unittest.mock import patch

import pytest

from openlp.plugins.songs.lib import innari

# Written for this test
PAGE = '''<title>Canto &amp; prova | Raccolta | Testo e accordi</title>
<textarea id="sorgente" style="display: none;">
{v1}
Pri{SOL}ma riga
seconda
{c}
Ri{RE}tornello
</textarea>
<div class="innari2026SongDetailRow"><span>Autore</span><strong class="a"><a>Anna Prova; Ugo Prova</a></strong></div>
<div class="innari2026SongDetailRow"><span>Traduzione</span><strong>Ivo Prova</strong></div>
<div class="innari2026SongDetailRow"><span>Note</span><strong>Una nota</strong></div>
<div class="innari2026SongDetailRow"><span>Visualizzazioni totali</span><strong>9</strong></div>'''
ENTRY = {'iddoc': 7, 'titolo': 'Canto', 'autore': 'Anna Prova', 'primoVerso': 'Prima\nseconda', 'innario': 'Raccolta',
         'numero': '12', 'chiave': 'SOL', 'tempo': '4/4', 'bpm': '0'}


@pytest.mark.parametrize('address, number', [
    ('https://innari.it/innari/?iddoc=2866', 2866), ('innari.it/?2866', 2866), (' https://www.innari.it/?12 ', 12),
    ('https://example.com/?iddoc=1', None), ('https://innari.it@example.com/?iddoc=3', None), ('Santo', None),
    ('https://innari.it/innari/?op=cerca', None), ('https://[innari.it/?1', None)])
def test_get_song_id(address, number):
    """Only the songs of this site are read, whatever is written"""
    assert innari.get_song_id(address) == number


def test_parse_page():
    """Everything the page knows is used, without what is not about the song"""
    song = innari.parse_page(PAGE)
    assert song['title'] == 'Canto & prova' and song['songbook'] == {'name': 'Raccolta', 'number': ''}
    assert song['authors'] == ['Anna Prova', 'Ugo Prova'] and song['translators'] == ['Ivo Prova']
    assert song['comments'] == 'Note: Una nota'
    assert [(verse['type'], verse['text']) for verse in song['verses']] == \
        [('v', 'Pri[G]ma riga\nseconda'), ('c', 'Ri[D]tornello')]
    assert '[' not in innari.parse_page(PAGE, keep_chords=False)['verses'][0]['text']


@pytest.mark.parametrize('page, reason', [('<title>Innari</title>', 'not-found'),
                                          (PAGE.split('{v1}')[0] + '</textarea>', 'format')])
def test_other_page(page, reason):
    """A page without a song is an error, and not an empty song"""
    with pytest.raises(innari.InnariError) as error:
        innari.parse_page(page)
    assert error.value.reason == reason


def test_get_song():
    """The number, the key and the address are added"""
    with patch.object(innari, '_fetch', return_value=PAGE.encode('cp1252')):
        song = innari.get_song(7, innari._to_song(ENTRY))
    assert song['title'] == 'Canto' and song['songbook'] == {'name': 'Raccolta', 'number': '12'}
    assert song['comments'].split('\n')[1:] == ['Tonalità: SOL', 'Tempo: 4/4', 'https://innari.it/innari/?iddoc=7']


def test_search():
    """What is not a song is left out"""
    answer = json.dumps({'results': [ENTRY, {'titolo': 'x'}, 'y']}).encode()
    with patch.object(innari, '_fetch', return_value=answer):
        assert [song['id'] for song in innari.search('canto')] == [7]
    # Also in the words of the songs, but a title is better
    answer = json.dumps({'results': [{**ENTRY, 'iddoc': 8, 'titolo': 'Altro'}, ENTRY]}).encode()
    with patch.object(innari, '_fetch', return_value=answer) as mocked_fetch:
        assert [song['id'] for song in innari.search('Canto')] == [7, 8]
    assert mocked_fetch.call_args.args[1]['body'] == '1'
    with patch.object(innari, '_fetch', return_value=b'<html>'), pytest.raises(innari.InnariError):
        innari.search('canto')


def test_fetch_error():
    """Without a connection there is a reason which can be told"""
    with patch.object(innari.requests, 'get', side_effect=innari.requests.ConnectionError), \
            patch.object(innari, 'get_proxy_settings'), patch.object(innari.time, 'sleep'), \
            pytest.raises(innari.InnariError) as error:
        innari._fetch(innari.BASE_URL, {})
    assert error.value.reason == 'network'


@pytest.mark.parametrize('language, is_offered', [('it', True), ('it_IT', True), ('en', False), ('fr', False)])
def test_is_offered(language, is_offered):
    """It is only for who uses OpenLP in Italian"""
    with patch.object(innari.LanguageManager, 'get_language', return_value=language):
        assert innari.is_offered() is is_offered


def make_entry(**changes):
    """A song in the answer for a whole collection"""
    return {'id': '7', 'titolo': 'Canto', 'autore': 'Anna Prova;Ugo Prova', 'innario': 'Raccolta ', 'numero': '131',
            'chiave': '7', 'chiaveLabel': 'SOL', 'tempo': '', 'bpm': '0', 'testo': '{v1}\r\nPri{SOL}ma riga', **changes}


def test_read_collections():
    """What has no name or no id is left out"""
    text = json.dumps({'innari': [{'id': '1', 'nome': 'Prima ', 'numeroBrani': 3}, {'id': '', 'nome': 'x'}, 'y',
                                  {'id': '2', 'nome': 'Seconda', 'numeroBrani': None}]})
    assert innari.read_collections(text) == [{'id': '1', 'name': 'Prima', 'count': 3},
                                             {'id': '2', 'name': 'Seconda', 'count': 0}]


def test_whole_collection():
    """The songs of one answer have everything a song needs"""
    text = json.dumps({'ok': True, 'songs': [make_entry(), {'titolo': 'x'}]}).replace('Prova;', 'Prova;\t')
    entry, = innari.read_collection(text)
    song = innari.make_song(entry)
    assert song['title'] == 'Canto' and song['authors'] == ['Anna Prova', 'Ugo Prova']
    assert song['songbook'] == {'name': 'Raccolta', 'number': '131'}
    assert song['comments'] == 'Tonalità: SOL\nhttps://innari.it/innari/?iddoc=7'
    assert song['verses'] == [{'type': 'v', 'number': '1', 'text': 'Pri[G]ma riga'}]
    assert '[' not in innari.make_song(entry, keep_chords=False)['verses'][0]['text']


@pytest.mark.parametrize('text, reason', [
    ('{"ok": false, "error": "x"}', 'not-allowed'), ('<html>', 'format'), ('[]', 'format'), ('{"ok": true}', 'format')])
def test_no_collection(text, reason):
    """A collection of somebody else is told apart from an answer which is not understood"""
    with pytest.raises(innari.InnariError) as error:
        innari.read_collection(text)
    assert error.value.reason == reason


@pytest.mark.parametrize('text, with_chords, without', [
    ('fedel{SOL RE/FA#} mio', 'fedel[G][D/F#] mio', 'fedel mio'), ('or{LAmSOL}mai', 'or[Am][G]mai', 'ormai'),
    ('di{REm7 me', 'diREm7 me', 'diREm7 me'), ('in Te {} vivo', 'in Te vivo', 'in Te vivo'),
    ('gloria {t DA CAPO}', 'gloria', 'gloria'), ('Re{DO} mio', 'Re[C] mio', 'Re mio')])
def test_irregular_chords(text, with_chords, without):
    """What is written in an unusual way does not keep a song out"""
    entry, = innari.read_collection(json.dumps({'ok': True, 'songs': [make_entry(testo='{v1}\n' + text)]}))
    assert innari.make_song(entry)['verses'][0]['text'] == with_chords
    assert innari.make_song(entry, keep_chords=False)['verses'][0]['text'] == without


def test_song_without_text():
    """It is an error, and not an empty song"""
    entry, = innari.read_collection(json.dumps({'ok': True, 'songs': [make_entry(testo='')]}))
    with pytest.raises(innari.InnariError):
        innari.make_song(entry)
