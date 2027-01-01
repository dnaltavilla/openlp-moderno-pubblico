# -*- coding: utf-8 -*-

##########################################################################
# OpenLP - Open Source Lyrics Projection                                 #
# ---------------------------------------------------------------------- #
# Copyright (c) 2008 OpenLP Developers                                   #
# ---------------------------------------------------------------------- #
# This program is free software: you can redistribute it and/or modify   #
# it under the terms of the GNU General Public License as published by   #
# the Free Software Foundation, either version 3 of the License, or      #
# (at your option) any later version.                                    #
#                                                                        #
# This program is distributed in the hope that it will be useful,        #
# but WITHOUT ANY WARRANTY; without even the implied warranty of         #
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the          #
# GNU General Public License for more details.                           #
#                                                                        #
# You should have received a copy of the GNU General Public License      #
# along with this program.  If not, see <https://www.gnu.org/licenses/>. #
##########################################################################
"""
Test the translation of the slides
"""
import struct
import hashlib
import json
import sqlite3
import subprocess
import sys
import zipfile
from pathlib import Path
from unittest.mock import MagicMock, PropertyMock, patch

import pytest
from PySide6 import QtWidgets

from openlp.core.common.enum import ServiceItemType
from openlp.core.common.registry import Registry
from openlp.core.common.settings import Settings
from openlp.core.lib import translation
from openlp.core.lib.serviceitem import ServiceItem
from openlp.core.lib.theme import Theme
from openlp.core.lib.verseorder import get_same_row
from openlp.core.pages.translation import TranslationPage
from openlp.core.ui.translationform import GlossaryForm, TranslationForm
from openlp.core.ui.translationmanager import TranslationManager, TranslationWorker
from openlp.core.ui.translationtab import TranslationTab


class FakeService:
    """Puts the language before every text"""
    name = 'fake'

    def __init__(self):
        self.texts = []

    def translate(self, texts, source, target):
        self.texts.extend(texts)
        return [f'{target}: {text}' for text in texts]


@pytest.fixture()
def data_path(tmp_path: Path):
    with patch('openlp.core.lib.translation.AppLocation.get_data_path', return_value=tmp_path):
        yield tmp_path


def test_words(settings: Settings):
    """Only the words count: not the tags, the chords, the optional split and the first line of the next verse"""
    raw_text = '{uc}{y}[D]Santo {/y}Dio\n[---]\n3 x\n\nAmen{preview}Poi{/preview}{/uc}'
    assert translation.get_plain_lines(raw_text) == ['Santo Dio', '', '3 x', '', 'Amen']
    assert translation.get_words(raw_text) == ['Santo Dio', '3 x', 'Amen']
    assert translation.get_words('12') == []


def test_add_and_split(settings: Settings):
    """The translation follows its line, and can not contain HTML"""
    page = translation.add_translation('Uno\n[---]\n\n{y}Due{/y}', ['One <b>', 'Two'])
    assert page == 'Uno<span class=translation>One &lt;b&gt;</span>\n[---]\n\n' \
        '{y}Due{/y}<span class=translation>Two</span>'
    assert translation.split_translation(page) == ('Uno\n[---]\n\n{y}Due{/y}', ['One <b>', 'Two'])


def test_arrange():
    """The translation is where the theme wants it"""
    page = 'a<span class=translation>b</span><br>c<span class=translation>d</span>'
    assert translation.arrange_translation(page, True) == page
    assert translation.arrange_translation(page, False) == 'a<br>c<span class=translation>b<br>d</span>'
    assert translation.arrange_translation('a<br>', False) == 'a<br>'


@pytest.mark.parametrize('lines, units', [
    (['Tu sei la luce,', 'la roccia'], [['Tu sei la luce,', 'la roccia']]),
    (['Tu sei la luce', 'che mi guida'], [['Tu sei la luce', 'che mi guida']]),
    (['Tu sei la luce', 'La roccia'], [['Tu sei la luce', 'La roccia']]),
    (['Amen.', 'poi'], [['Amen.'], ['poi']]),
    (['Io so che Tu', 'Sei il Dio'], [['Io so che Tu', 'Sei il Dio']]),
    (['a,'] * 5, [['a,'] * 5]), ([], [])])
def test_units(lines, units):
    """The lines of a sentence stay together"""
    assert translation.get_units(lines) == units


@pytest.mark.parametrize('lines, text, language, expected', [
    (['Canterò per sempre,', 'grande è il tuo amore'], 'I will sing forever, great is your love', 'en',
     ['I will sing forever,', 'great is your love']),
    (['la tua voce mi guida ancora', 'e non avrò timore'], 'your voice still guides me and I will fear nothing', 'en',
     ['your voice still guides me', 'and I will fear nothing']),
    (['uno', 'due', 'tre'], 'one', 'en', ['one', '', '']),
    (['uno', 'due', 'tre'], 'one two', 'en', ['one', 'two', '']),
    (['uno due', 'tre quattro'], '一二三四', 'zh', ['一二', '三四']),
    (['uno'], '', 'en', [''])])
def test_split_like(lines, text, language, expected):
    """There are always as many lines as before, and they end where it makes sense"""
    assert translation.split_like(lines, text, language) == expected


@pytest.mark.parametrize('lines, expected', [
    (['Uno'], 'Uno'), (['Per la grazia', 'Che mi dai'], 'Per la grazia che mi dai'),
    (['Quando cado', 'Tu mi rialzi', 'Mi prendi per mano,', 'E cammino'],
     'Quando cado, Tu mi rialzi, mi prendi per mano, e cammino'),
    (['SEI DEGNO', 'DI LODE'], 'Sei degno di lode')])
def test_join_lines(lines, expected):
    """The service gets a sentence, and not a list of lines"""
    assert translation.join_lines(lines) == expected


def test_store_forgets_the_old_way(data_path: Path):
    """What was translated line by line is made again, but not what the user has written"""
    store = translation.TranslationStore()
    store.save([(['Uno'], ['One'])], 'en', 'local')
    store.save([(['Due'], ['Mine'])], 'en', 'manual')
    connection = sqlite3.connect(store.path)
    connection.execute('PRAGMA user_version = 0')
    connection.close()
    store = translation.TranslationStore()
    assert store.get(['Uno'], 'en') is None
    assert store.get(['Due'], 'en') == ['Mine']


@pytest.mark.parametrize('text, expected', [
    ('Signore tu sei la mia luce e la mia forza', 'it'), ('Lord you are the light of my life', 'en'),
    ('Señor tú eres mi luz y mi salvación en la noche', 'es'), ('Alleluia', 'ro')])
def test_detect_language(text, expected):
    """The language is found, or it is the usual one"""
    assert translation.detect_language([text], 'it' if expected != 'ro' else 'ro') == expected


def test_translate_slides():
    """Capital letters are translated as normal ones, and stay"""
    service = FakeService()
    result = translation.translate_slides(service, [['SEI DEGNO DI LODE'], ['Uno,', 'due']], 'it', 'en')
    assert result == [['EN: SEI DEGNO DI LODE'], ['En: Uno,', 'due']]
    assert service.texts == ['Sei degno di lode', 'Uno, due']


@pytest.mark.parametrize('line, expected', [
    ('Santo sei Signor (x4)', ('', 'Santo sei Signor', [], ' (x4)')),
    ('Ti amo x2…', ('', 'Ti amo', [], ' x2…')),
    ('||: Ti amo :|| [3 volte]', ('||: ', 'Ti amo', [], ' :|| [3 volte]')),
    ('Ti amo bis', ('', 'Ti amo', [], ' bis')),
    ('(x2) Ti amo', ('(x2) ', 'Ti amo', [], '')),
    ('(bis)', ('(bis)', '', [], '')),
    ('Max è x qui', ('', 'Max è x qui', [], '')),
    ('Ti amo...', ('', 'Ti amo', [], '...')),
    ('Ti amo.', ('', 'Ti amo.', [], ''))])
def test_split_marks(line: str, expected: tuple):
    """How often a line is sung is not a part of its words"""
    parts = translation.split_marks(line)
    assert parts == expected
    before, words, inside, after = parts
    assert translation.join_marks(words, before, inside, after) == (line if words else '')


def test_marks_inside():
    """A mark in the middle of a line stays there"""
    before, words, inside, after = translation.split_marks('Santo (x2) sei tu')
    assert words == 'Santo sei tu'
    assert translation.join_marks('Holy are you', before, inside, after) == 'Holy (x2) are you'


@pytest.mark.parametrize('text, language, expected', [
    ('Sol Cristo', 'it', 'Solo Cristo'),
    ('Il sol e il ciel', 'it', 'Il sole e il cielo'),
    ('O Signor, Fondator del mondo', 'it', 'O Signore, Fondatore del mondo'),
    ('diè la vita, ancor cantiam', 'it', 'diede la vita, ancora cantiamo'),
    ("dell'amor di Dio per me", 'it', "dell'amore di Dio per me"),
    ("E' il gran buon Re, con un bel canto", 'it', 'È il gran buon Re, con un bel canto'),
    ('SOL CRISTO', 'it', 'SOLO CRISTO'),
    ('Israel, Emmanuel, Amen', 'it', 'Israel, Emmanuel, Amen'),
    ('Tu sei il mio Dio e la mia luce', 'it', 'Tu sei il mio Dio e la mia luce'),
    ('How great Thou art, o’er all', 'en', 'How great You are, over all'),
    ('Sol de justicia', 'es', 'Sol de justicia')])
def test_modern_text(text: str, language: str, expected: str):
    """The short forms of poems are the words of today, and all the other words stay as they are"""
    assert translation.get_modern_text(text, language) == expected


def test_translate_slides_with_marks():
    """A service only gets words, and what it gets is one sentence"""
    service = FakeService()
    result = translation.translate_slides(service, [['Sol Cristo è la roccia (x4)', '(x2)', 'su cui io starò…'],
                                                    ['Alleluia, ALLELUIA x3']], 'it', 'en')
    assert service.texts == ['Solo Cristo è la roccia su cui io starò']
    assert result[0][0].endswith('(x4)') and result[0][1] == '' and result[0][2].endswith('starò…')
    assert result[1] == ['Hallelujah, HALLELUJAH x3']


def test_glossary():
    """The words of the user are used in the text and in one language of the translation"""
    service = FakeService()
    glossary = [['', 'la roccia', 'la rupe'], ['en', 'cristo', 'Christ Jesus'], ['fr', 'rupe', 'x']]
    result = translation.translate_slides(service, [['Cristo è la roccia']], 'it', 'en', glossary)
    assert service.texts == ['Cristo è la rupe']
    assert result == [['En: Christ Jesus è la rupe']]


def test_store(data_path: Path):
    """What the user corrects is never replaced, also when everything is translated again"""
    store = translation.TranslationStore()
    assert store.get(['Uno'], 'en') is None
    assert not store.path.exists()
    store.save([(['Uno'], ['One'])], 'en', 'local')
    store.save([(['Uno'], ['Mine'])], 'en', 'manual')
    store.save([(['Uno'], ['One'])], 'en', 'local')
    assert store.get(['Uno'], 'en') == translation.TranslationStore().get(['Uno'], 'en') == ['Mine']
    assert store.get(['Uno'], 'fr') is None
    store.save([(['Due'], ['Two'])], 'en', 'local')
    store.forget([['Uno'], ['Due']], 'en')
    assert store.get(['Uno'], 'en') == ['Mine']
    assert store.get(['Due'], 'en') is None


def test_corrected_lines(data_path: Path):
    """A line which the user has corrected is used in the other slides too, but not a short one"""
    store = translation.TranslationStore()
    assert store.get_corrected_lines('en') == {}
    store.save([(['Io canto a te,', 'Amen'], ['I sing to You,', 'So be it'])], 'en', 'manual')
    store.save([(['Io vedo la luce'], ['I see'])], 'en', 'local')
    corrected = store.get_corrected_lines('en')
    assert corrected == {'io canto a te': 'I sing to You,'}
    assert store.get_corrected_lines('fr') == {}
    result = translation.translate_song(FakeService(), [['io canto a te', 'Amen e amen']], ['it'], 'en',
                                        corrected=corrected)
    assert result[0][0] == 'I sing to You,' and result[0][1] != 'So be it'


def test_archive_comes_first():
    """The lines of the archive do not need a service, and the ones which are there in part are given in Hebrew"""
    service = FakeService()
    slides = [['Ose shalom bimromav', "hu ya'aseh shalom alenu"], ['Atah kadosh', 'nora al hamayim']]
    result = translation.translate_slides(service, slides, 'he-latn', 'it')
    assert result[0] == ['Colui che fa la pace nei suoi cieli', 'faccia la pace su di noi']
    assert result[1][0] == 'Tu sei santo'
    assert len(service.texts) == 1 and translation.hebrew.is_hebrew_script(service.texts[0])
    assert not translation.needs_service(slides[0], 'he-latn', 'it')
    assert translation.needs_service(slides[1], 'he-latn', 'it')
    assert translation.needs_service(slides[0], 'he-latn', 'fr') and not translation.needs_service(['a'], 'it', 'it')


def test_archive_for_other_languages():
    """The service gets the English text of the archive, which is easier than Hebrew"""
    service = FakeService()
    result = translation.translate_slides(service, [['Shema Yisrael']], 'he-latn', 'es')
    assert service.texts == ['Hear, O Israel'] and result == [['es: Hear, O Israel']]


def test_versions():
    """There are different versions of a slide, without the same one twice"""
    versions = translation.get_versions([FakeService(), FakeService()], ['Shochen betoch libi'], 'he-latn', 'it')
    assert versions[0] == ['Dimori nel mio cuore'] and 2 <= len(versions) <= 4
    assert translation.get_versions([FakeService()], ['Uno due'], 'it', 'it') == []
    broken = MagicMock(spec=['translate'])
    broken.translate.side_effect = translation.TranslationError('no')
    assert len(translation.get_versions([broken, FakeService()], ['Uno due'], 'it', 'en')) == 1
    with pytest.raises(translation.TranslationError):
        translation.get_versions([broken], ['Uno due'], 'it', 'en')


def test_mymemory_ignores_users():
    """The sentences which anybody can add to the service are never used, whatever it says"""
    answers = [{'responseData': {'translatedText': 'Bad words'}, 'responseStatus': 200, 'matches': [
        {'translation': 'Bad words', 'created-by': 'MateCat', 'match': 1, 'segment': 'Signore'},
        {'translation': 'Lord &amp; King', 'created-by': 'MT!', 'match': 0.85, 'segment': 'Signore'}]}]
    with patch('openlp.core.lib.translation._request', side_effect=answers):
        assert translation.MyMemoryService().translate(['Signore'], 'it', 'en') == ['Lord & King']
    answers[0]['matches'].pop()
    with patch('openlp.core.lib.translation._request', side_effect=answers * 3), \
            patch('openlp.core.lib.translation.time'), pytest.raises(translation.TranslationError):
        translation.MyMemoryService().translate(['Signore'], 'it', 'en')


def test_mymemory_limits():
    """Long texts are split, and the limit of the day is explained"""
    parts = translation.MyMemoryService._split('così ' * 200)
    assert len(parts) == 3 and all(len(part.encode()) <= translation.MYMEMORY_LIMIT for part in parts)
    with patch('openlp.core.lib.translation._request', return_value={'quotaFinished': True}), \
            pytest.raises(translation.TranslationError, match='limit'):
        translation.MyMemoryService().translate(['Uno'], 'it', 'en')


def test_deepl():
    """The key goes in the header, and decides the address"""
    answer = MagicMock(status_code=200)
    answer.json.return_value = {'translations': [{'text': 'One'}]}
    with patch('openlp.core.lib.translation.requests.request', return_value=answer) as request, \
            patch('openlp.core.lib.translation.get_proxy_settings', return_value={}):
        assert translation.DeepLService('x:fx').translate(['Uno'], 'it', 'en') == ['One']
        assert request.call_args.args == ('post', 'https://api-free.deepl.com/v2/translate')
        assert request.call_args.kwargs['headers'] == {'Authorization': 'DeepL-Auth-Key x:fx'}
        answer.status_code = 403
        with pytest.raises(translation.TranslationError, match='key'):
            translation.DeepLService('x').translate(['Uno'], 'it', 'en')
    with pytest.raises(translation.TranslationError):
        translation.DeepLService('').translate(['Uno'], 'it', 'en')


@pytest.mark.skipif(not translation.is_win(), reason='Only Windows can encrypt it')
def test_protect():
    """The key can not be read in the settings"""
    protected = translation.protect('segreto-è')
    assert protected and 'segreto' not in protected
    assert translation.unprotect(protected) == 'segreto-è'
    assert translation.unprotect('x') == translation.unprotect('') == ''


def test_catalogue():
    """Everything goes through English, and every file of the bigger packages has a checksum"""
    languages = translation.get_languages()
    assert {'it', 'en', 'es', 'fr', 'de', 'ro', 'sq', 'uk', 'pt'} <= set(languages)
    catalogue = translation.get_catalogue()
    for code in languages:
        assert all(pair in catalogue['quickmt'] or pair in catalogue['argos']
                   for pair in [*translation.get_route(code, 'en'), *translation.get_route('en', code)])
    assert all(len(checksum) in (40, 64) for package in catalogue['quickmt'].values()
               for _, checksum in package['files'].values())
    assert translation.get_route('it', 'es') == ['it-en', 'en-es']
    assert translation.get_route('it', 'it') == []


@pytest.fixture()
def package(data_path: Path):
    """A package on the internet"""
    files = {'config.json': b'{}', 'model.bin': b'model' * 100}
    catalogue = {'quickmt': {'it-en': {'revision': 'abc', 'files': {
        'config.json': [2, hashlib.sha1(b'blob 2\0{}').hexdigest()],
        'model.bin': [500, hashlib.sha256(files['model.bin']).hexdigest()]}}}, 'argos': {}}

    def download(worker, url, path, sha256=None):
        path.write_bytes(files[url.split('/')[-1]])
        worker.update_progress(1, 250)
        return True

    with patch('openlp.core.lib.translation.get_catalogue', return_value=catalogue), \
            patch('openlp.core.lib.translation.download_file', side_effect=download):
        yield files, catalogue


@pytest.mark.parametrize('damage', [None, 'config.json', 'model.bin', 'cancel'])
def test_download(damage: str, package: tuple, data_path: Path):
    """A package is there only if it is complete"""
    files, _ = package
    worker = translation.PackageDownloadWorker(['it-en'])
    if damage == 'cancel':
        worker.stop()
    elif damage:
        files[damage] = b'[]' if damage == 'config.json' else b'x'
    finished = MagicMock()
    worker.finished.connect(finished)
    assert translation.get_download_size(['it-en']) == 502
    worker.start()
    finished.assert_called_once_with(damage is None)
    assert translation.is_installed('it-en') is (damage is None)
    assert [path.name for path in (data_path / 'translationmodels').iterdir()] == ([] if damage else ['it-en'])


def test_download_argos(package: tuple, data_path: Path):
    """The packages of Argos Translate are archives. What is not needed is left out."""
    files, catalogue = package
    with zipfile.ZipFile(data_path / 'x.zip', 'w') as archive:
        for name in ('en_sq/sentencepiece.model', 'en_sq/model/model.bin', 'en_sq/stanza/x.pt', '../../bad/model/x'):
            archive.writestr(name, name)
    files['sq.zip'] = (data_path / 'x.zip').read_bytes()
    catalogue['argos']['en-sq'] = {'url': 'https://x/sq.zip', 'size': len(files['sq.zip'])}
    translation.PackageDownloadWorker(['en-sq']).start()
    assert sorted(path.name for path in (data_path / 'translationmodels' / 'en-sq').iterdir()) == \
        ['joint.spm.model', 'model.bin']
    assert not (data_path.parent / 'bad').exists()


def test_engine_is_not_loaded_early():
    """Asking whether it can translate does not load the engine, which needs a lot of memory"""
    code = 'import sys; import openlp.core.ui.translationtab as tab; tab.translation.is_local_available(); ' \
        'print([name for name in ("ctranslate2", "sentencepiece", "numpy", "cyndilib") if name in sys.modules])'
    result = subprocess.run([sys.executable, '-c', code], capture_output=True, text=True, timeout=60)
    assert result.stdout.strip() == '[]', result.stderr


def test_local_missing(data_path: Path):
    """A package which is not there is not an unexpected error"""
    with pytest.raises(translation.PackageMissing):
        translation.LocalService().translate(['Uno'], 'it', 'en')


# The service item

@pytest.fixture()
def item(registry: Registry, settings: Settings):
    renderer = MagicMock()
    # Every line has its own page
    renderer.format_slide.side_effect = lambda text, _: text.split('\n')
    theme = MagicMock(font_translation_below_line=False)
    with patch.object(ServiceItem, 'renderer', new_callable=PropertyMock, return_value=renderer), \
            patch.object(ServiceItem, 'get_theme_data', return_value=theme):
        song = ServiceItem(None)
        song.name = 'songs'
        song.edit_id = 1
        song.service_item_type = ServiceItemType.Text
        song.add_from_text('Titolo', 'O1', metadata={'songs_first_slide_type': 1})
        song.add_from_text('Uno\ndue', 'V1')
        song.add_from_text('Coro', 'C1')
        song.add_from_text('Uno\ndue', 'V1')
        yield song


def _get_translations(item: ServiceItem):
    return {translation.get_key(lines): [f'en {line}' for line in lines] for lines in translation.get_slides(item)}


def test_item(item: ServiceItem):
    """Every page has the translation of its own lines"""
    assert translation.can_translate(item) is True
    assert translation.get_slides(item) == [['Uno', 'due'], ['Coro']]
    item.set_translation('en', _get_translations(item))
    assert [(slide['text'], slide['translation']) for slide in item.display_slides] == [
        ('Titolo', ''), ('Uno', 'en Uno'), ('due', 'en due'), ('Coro', 'en Coro'), ('Uno', 'en Uno'),
        ('due', 'en due')]
    assert item.rendered_slides[-1]['text'] == 'due<span class=translation>en due</span>'
    assert 'en due' not in item.rendered_slides[-1]['chords']
    header = item.get_service_repr(False)['header']
    assert header['translation_language'] == 'en' and json.dumps(header['translations'])
    item.set_translation(None, {})
    assert all(not slide['translation'] for slide in item.display_slides)


def test_hidden_translation(item: ServiceItem):
    """Without the translation the slides are as they were before, and going back takes no time"""
    original = [slide['text'] for slide in item.rendered_slides]
    item.set_translation('en', _get_translations(item))
    translated = item.rendered_slides
    item.set_translation_hidden(True)
    assert not item.has_visible_translation()
    assert [slide['text'] for slide in item.rendered_slides] == original
    assert all(not slide['translation'] for slide in item.display_slides)
    item.set_translation_hidden(False)
    assert item.rendered_slides is translated
    # It is saved, and a change of the song does not show it
    item.set_translation_hidden(True)
    other = ServiceItem(None)
    other.merge(item)
    assert other.is_translation_hidden and other.translations == item.translations


def test_item_merge(item: ServiceItem):
    """The language stays when the song is edited"""
    item.set_translation('en', _get_translations(item))
    new_item = ServiceItem(None)
    new_item.service_item_type = ServiceItemType.Text
    new_item.add_from_text('Coro', 'C1')
    new_item.add_from_text('Nuovo', 'V2')
    new_item.merge(item)
    assert [slide['translation'] for slide in new_item.display_slides] == ['en Coro', '']
    assert new_item.has_same_content(item) is False


def test_same_row():
    """The slide stays the same when a verse needs more pages than before"""
    old_item, new_item = (MagicMock(slides=[1, 2], page_counts=counts, shown_page_counts=counts)
                          for counts in ([1, 2], [2, 4]))
    assert [get_same_row(old_item, new_item, row) for row in range(3)] == [0, 2, 4]
    assert get_same_row(None, new_item, 3) == 3


# The manager and the windows

@pytest.fixture()
def manager(data_path: Path, registry: Registry, settings: Settings):
    registry.register('main_window', MagicMock())
    settings.setValue('translation/source', 'it')
    translation_manager = TranslationManager()
    translation_manager.service = FakeService()

    def run(worker, name, can_start=True, queued_connections=None):
        for signal, slot in queued_connections:
            signal.connect(slot)
        translation_manager.application.worker_threads[name] = {'thread': MagicMock(start=lambda _: worker.start())}

    translation_manager.application.worker_threads = {}
    with patch('openlp.core.ui.translationmanager.run_thread', side_effect=run), \
            patch.object(translation_manager, 'get_service', return_value=translation_manager.service):
        yield translation_manager
    translation_manager.next_timer.stop()


def test_manager(manager: TranslationManager):
    """Something is only translated once"""
    ready = MagicMock()
    manager.translate_slides([['Uno'], ['Due']], 'en', ready)
    manager.application.worker_threads.clear()
    manager._go_on()
    manager.translate_slides([['Uno'], ['Tre']], 'en', ready)
    assert manager.service.texts == ['Uno', 'Due', 'Tre']
    assert ready.call_count == 2
    assert manager.get_translations([['Uno'], ['Altro']], 'en') == {translation.get_key(['Uno']): ['En: Uno']}
    assert manager.get_translations([['Uno']], None) == {}


def test_prepare(manager: TranslationManager, item: ServiceItem):
    """Something which has failed in the background is not tried again at once"""
    with patch.object(manager, 'translate_slides') as translate_slides:
        manager.prepare(None, ['en'])
        manager.prepare(item, ['en', 'es'])
        manager.prepare(item, ['en'])
        assert [call.args[1] for call in translate_slides.call_args_list] == ['en', 'es']
        with patch('openlp.core.ui.translationmanager.RETRY_TIME', 0):
            manager.prepare(item, ['en'])
        assert translate_slides.call_count == 3


def test_manager_same_language(manager: TranslationManager):
    """There is nothing to translate"""
    ready = MagicMock()
    manager.translate_slides([['Uno']], 'it', ready, is_quiet=True)
    manager.main_window.toasts.show.assert_not_called()
    manager.translate_slides([['Uno']], 'it', ready)
    manager.main_window.toasts.show.assert_called_once()
    ready.assert_not_called()


def test_manager_error(manager: TranslationManager):
    """The user is told what is wrong, but not about what is prepared in the background"""
    ready = MagicMock()
    manager.service.translate = MagicMock(side_effect=translation.TranslationError('No connection'))
    manager.translate_slides([['Uno']], 'en', ready, is_quiet=True)
    manager.application.worker_threads.clear()
    with patch('openlp.core.ui.translationmanager.tell') as mocked_tell:
        manager._go_on()
        mocked_tell.assert_not_called()
        manager.translate_slides([['Uno']], 'en', ready)
    mocked_tell.assert_called_once_with('translation-failed', error='No connection')
    assert manager.failed_languages == {'en'}
    ready.assert_not_called()


def test_manager_missing_package(manager: TranslationManager):
    """The user is asked about the package, but not for something in the background"""
    manager.service.name = 'local'
    with patch.object(manager, '_ask_for_package') as ask:
        manager.translate_slides([['Uno']], 'en', MagicMock(), is_quiet=True)
        ask.assert_not_called()
        manager.translate_slides([['Uno']], 'en', MagicMock())
        ask.assert_called_once()
    assert manager.service.texts == []


@pytest.mark.parametrize('choice', ['Download', 'Use the internet this time', 'Cancel'])
def test_ask_for_package(choice: str, manager: TranslationManager):
    """The user decides, and the main window can be used in the meantime"""
    manager.service.name = 'local'
    parent = QtWidgets.QWidget()
    ready = MagicMock()
    with patch.object(TranslationManager, 'main_window', new_callable=PropertyMock, return_value=parent), \
            patch('openlp.core.ui.translationmanager.translation.is_local_available', return_value=True), \
            patch.object(manager, 'download') as download:
        manager.translate_slides([['Uno']], 'en', ready)
        box = parent.findChild(QtWidgets.QMessageBox)
        assert box.isModal() is False
        assert '403 MB' in box.text() and 'MyMemory' in box.informativeText()
        with patch.object(manager, 'translate_slides') as translate_slides:
            next(button for button in box.buttons() if button.text().replace('&', '') == choice).click()
    assert download.called is (choice == 'Download')
    if choice == 'Download':
        assert download.call_args.args[0] == ['it-en']
    if choice == 'Use the internet this time':
        translate_slides.assert_called_once_with([['Uno']], 'en', ready, service_name='mymemory')
    else:
        translate_slides.assert_not_called()


def test_worker_unexpected_error(data_path: Path):
    """Any problem ends in a message"""
    service = MagicMock()
    service.translate.side_effect = RuntimeError('broken')
    worker = TranslationWorker(service, translation.TranslationStore(), [['Uno']], 'it', 'en')
    finished = MagicMock()
    worker.finished.connect(finished)
    worker.start()
    finished.assert_called_once_with('broken')


def test_form(manager: TranslationManager):
    """What the user writes is saved, with a line for every line of the text"""
    slides = [['Uno', 'due'], ['Tre']]
    manager.store.save([(slides[0], ['One', 'two']), (slides[1], ['Three'])], 'en', 'local')
    form = TranslationForm(slides, 'en')
    saved = MagicMock()
    form.saved.connect(saved)
    assert form.edits[0].toPlainText() == 'One\ntwo'
    form.edits[0].setPlainText('A\nb\nc\n')
    form.accept()
    saved.assert_called_once()
    # There are more lines than in the text, and they stay as they were written
    assert manager.store.get(slides[0], 'en') == ['A', 'b\nc']
    assert TranslationForm(slides, 'en').edits[0].document().blockCount() == 2
    with patch.object(manager.store, 'save') as save:
        TranslationForm(slides, 'en').accept()
    save.assert_not_called()


def test_form_lines_which_belong_together(manager: TranslationManager):
    """A line of the text can have two lines of translation, in the middle too"""
    slides = [['Uno', 'due']]
    form = TranslationForm(slides, 'en')
    height = form.edits[0].height()
    form.edits[0].setPlainText('One\u2028more\ntwo\n\n')
    assert form.text_edits[0].height() == form.edits[0].height() > height
    form.accept()
    assert manager.store.get(slides[0], 'en') == ['One\nmore', 'two']
    # In another slide the line has the same translation, if it is known which one it is
    manager.store.save([(['Una riga lunga qui', 'e la fine di essa'], ['A\nb', 'c']),
                        (['Prima riga di tre', 'ultima riga di tre'], ['D', 'e\nf'])], 'en', 'manual')
    assert manager.store.get_corrected_lines('en') == {'una riga lunga qui': 'A\nb', 'e la fine di essa': 'c'}


def test_more_lines_than_the_text(settings: Settings):
    """Test the way of a translation with more lines into a page and back"""
    page = translation.add_translation('Uno\ndue', ['One\n<more>', 'two\nthree'])
    assert page.count('\n') == 1 and '<br>' not in page
    assert translation.split_translation(page) == ('Uno\ndue', ['One\n<more>', 'two\nthree'])
    assert translation.arrange_translation(page.replace('\n', '<br>'), False) == \
        'Uno<br>due<span class=translation>One<br/>&lt;more&gt;<br>two<br/>three</span>'


def test_chosen_source(manager: TranslationManager):
    """The user can say in which language a text is, and its translations are made again"""
    slides = [['Barubu lalala tirindi'], ['The king of the world is with us']]
    manager.store.save([(slides[0], ['x'])], 'en', 'local')
    manager.store.save([(slides[1], ['y'])], 'fr', 'manual')
    with patch('openlp.core.ui.translationmanager.translation.detect_languages', return_value=['it', 'en']):
        assert manager.get_source_languages(slides) == ['it', 'en']
        manager.store.set_source(slides, 'es')
        assert manager.get_source_languages(slides) == ['es', 'es']
        # The verse in English is not taken for Hebrew
        manager.store.set_source(slides, 'he-latn')
        assert manager.get_source_languages(slides) == ['he-latn', 'en']
        assert manager.get_source_languages(slides[1:]) == ['he-latn']
        assert type(manager.store)(manager.store.path).get_source(slides[0]) == 'he-latn'
        manager.store.set_source(slides, None)
        assert manager.get_source_languages(slides) == ['it', 'en']
    assert manager.store.get(slides[0], 'en') is None
    assert manager.store.get(slides[1], 'fr') == ['y']


def test_hebrew_without_sure_words():
    """A song is also Hebrew when it only has words which could be in another language"""
    slides = [['Hava nagila (x3)', 'venismecha'], ['Hava neranena (x3)', 'venismecha'],
              ['Uru, uru achim,', 'uru achim belev sameach'], ['Rallegriamoci e cantiamo', 'con il cuore felice']]
    assert translation.detect_languages(slides, 'it') == ['he-latn', 'he-latn', 'he-latn', 'it']


def test_online_service_stops_in_the_middle():
    """The first translation is used when the service does not answer to the second question about the same words"""
    service = MagicMock()
    service.translate.side_effect = [['qualcosa'], translation.TranslationError('limit')]
    with patch('openlp.core.lib.translation.hebrewwords.get_score', return_value=0.1), \
            patch('openlp.core.lib.translation.hebrewwords.is_word_by_word_better', return_value=False):
        result = translation.translate_slides(service, [['boker tov lekulam']], 'he-latn', 'it')
    assert result[0][0].lower() == 'qualcosa'
    assert service.translate.call_count == 2


def test_glossary_form(manager: TranslationManager):
    """New words are saved, and only the translations with them are made again"""
    manager.store.save([(['Sol Cristo'], ['Sun Christ']), (['Tu sei'], ['You are'])], 'en', 'local')
    manager.store.save([(['Il sol'], ['The sun, by hand'])], 'en', 'manual')
    controller = MagicMock()
    Registry().register('live_controller', controller)
    Registry().register('preview_controller', controller)
    form = GlossaryForm()
    form.table.item(0, 1).setText(' Sol ')
    form.table.item(0, 2).setText('Solo')
    form.add_row('en', 'Lord', 'LORD')
    form.add_row()
    form.accept()
    assert manager.get_glossary() == [['', 'Sol', 'Solo'], ['en', 'Lord', 'LORD']]
    assert manager.store.get(['Sol Cristo'], 'en') is None
    assert manager.store.get(['Tu sei'], 'en') == ['You are']
    assert manager.store.get(['Il sol'], 'en') == ['The sun, by hand']
    assert controller.refresh_translation.call_count == 2
    # Damaged settings do not stop the translation
    manager.settings.setValue('translation/glossary', '{"a')
    assert manager.get_glossary() == []


def test_tab(manager: TranslationManager, registry: Registry, settings: Settings):
    """The settings are shown and saved"""
    settings.setValue('translation/languages', ['en', 'sq'])
    parent = QtWidgets.QWidget()
    registry.register('settings_form', MagicMock())
    tab = TranslationTab(parent)
    items = {item.data(0, 256): item for item in tab._items()}
    # The usual language is there too, for the songs in other languages
    assert items['it'].text(1).endswith('MB to download, for songs in other languages')
    items['it'].setSelected(True)
    assert tab._get_selected_pairs() == ['en-it']
    items['it'].setSelected(False)
    assert '403 MB' in items['en'].text(1)
    items['en'].setSelected(True)
    assert tab.remove_button.isEnabled() is False
    items['en'].setCheckState(0, items['fr'].checkState(0))
    tab.service_combo_box.setCurrentIndex(2)
    tab.key_edit.setText('chiave:fx')
    tab.save()
    assert settings.value('translation/languages') == ['sq']
    assert settings.value('translation/service') == 'deepl'
    assert 'chiave' not in settings.value('translation/deepl api key')
    assert manager.get_deepl_key() == 'chiave:fx'


def test_theme_page(settings: Settings):
    """The font can be the one of the text"""
    with patch('openlp.core.lib.theme.ScreenList'):
        theme = Theme()
    assert theme.font_translation_override is False
    page = TranslationPage()
    page.set_main_style('Arial', '#ff0000', 40, True, False)
    assert page.font_size_spinbox.isEnabled() is False
    assert page.sample_label.text().count('#ff0000') == 4
    page.has_own_font = True
    page.font_color = '#00ff00'
    page.is_below_line = True
    assert theme.font_translation_gap == 30
    page.gap = 100
    page.font_size = 40
    assert page.sample_label.text().count('margin-top: 24px') == 2
    assert page.font_size_spinbox.isEnabled() is True
    assert page.sample_label.text().count('#00ff00') == 2


@pytest.mark.parametrize('lines, expected', [
    (['Hineh ma tov uma naim', 'shevet achim gam yachad'], 'he-latn'),
    (['Hineh ma tov'], 'he-latn'), (['Shalom aleichem'], 'he-latn'),
    (['Alleluia, alleluia'], 'it'), (['Yeshua'], 'it'), (['Alleluia, amen, Yeshua'], 'it'),
    (['Santo, santo'], 'it'), (['Uma na sur'], 'pt'), (['Ma tu sei il mio Re'], 'it'), (['Oh, la la la'], 'it')])
def test_short_hebrew_song(lines, expected):
    """A song of one or two lines is known to be Hebrew, and a word which everybody sings is not enough"""
    assert translation.detect_languages([lines], 'it') == [expected]


def write_package(path, version=6):
    """Write a small file like the ones of ctranslate2"""
    import numpy
    table = numpy.array([[1, -2, 0.5], [0, 0, 0], [3, 1.5, -0.75]], '<f2')

    def variable(name, value, kind):
        return struct.pack('<H', len(name) + 1) + name + b'\0' + struct.pack('<B', value.ndim) + \
            struct.pack(f'<{value.ndim}I', *value.shape) + struct.pack('<BI', kind, value.nbytes) + value.tobytes()

    path.write_bytes(struct.pack('<IH', version, 5) + b'Spec\0' + struct.pack('<II', 7, 3) +
                     variable(b'layer/weight', table, 4) + variable(b'layer/beta', table[0], 4) +
                     variable(b'heads', numpy.array(8, '<i2'), 2) +
                     struct.pack('<I', 1) + struct.pack('<H', 2) + b'a\0' + struct.pack('<H', 6) + b'heads\0')


def read_package(path):
    """Read all the variables of a package"""
    with path.open('rb') as source:
        translation._read_head(source)
        return {name: (sizes, kind, source.read(length))
                for name, sizes, kind, length in translation._read_variables(source)}, source.read()


def test_compress_package(tmp_path):
    """The tables of a package need one byte for every number, and everything else stays as it is"""
    import numpy
    path = tmp_path / 'model.bin'
    write_package(path)
    before, _ = read_package(path)
    assert translation.compress_package(tmp_path)
    after, _ = read_package(path)
    sizes, kind, data = after[b'layer/weight\0']
    assert (sizes, kind) == ([3, 3], 1)
    assert numpy.frombuffer(data, numpy.int8).tolist() == [64, -127, 32, 0, 0, 0, 127, 64, -32]
    assert numpy.frombuffer(after[b'layer/weight_scale\0'][2], '<f4') == pytest.approx([63.5, 1, 127 / 3])
    assert after[b'layer/beta\0'] == before[b'layer/beta\0'] and after[b'heads\0'] == before[b'heads\0']
    assert path.read_bytes().endswith(b'\2\0a\0\6\0heads\0')
    # It is only done once
    assert not translation.compress_package(tmp_path)
    assert [file.name for file in tmp_path.iterdir()] == ['model.bin']


def test_compress_package_fails(tmp_path):
    """A package which is unknown or can not be replaced stays as it is"""
    path = tmp_path / 'model.bin'
    write_package(path, 7)
    data = path.read_bytes()
    assert not translation.compress_package(tmp_path) and path.read_bytes() == data
    write_package(path)
    data = path.read_bytes()
    with patch('openlp.core.lib.translation.os.replace', side_effect=PermissionError):
        assert not translation.compress_package(tmp_path)
    assert path.read_bytes() == data and [file.name for file in tmp_path.iterdir()] == ['model.bin']
