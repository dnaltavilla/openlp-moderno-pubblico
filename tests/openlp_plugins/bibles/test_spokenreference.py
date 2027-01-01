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
Test finding Bible references in speech
"""
import pytest

from openlp.plugins.bibles.lib.spokenreference import SpokenReference, choose_text, \
    find_references, get_reference_phrases, may_have_reference
from openlp.plugins.bibles.lib.spokenwords import get_numbers


def short(text):
    """What was found, without the confidence"""
    return [reference.key for reference in find_references(text)]


@pytest.mark.parametrize('text, expected', [
    # Italian
    ('apriamo la bibbia in giovanni capitolo tre versetto sedici', (43, 3, (16,), False)),
    ('leggiamo matteo cinque dal versetto uno al dodici', (40, 5, (1, 12), True)),
    ('prima corinzi tredici quattro', (46, 13, (4,), False)),
    ('la prima lettera di paolo ai corinzi capitolo tredici versetti da quattro a sette', (46, 13, (4, 7), True)),
    ('prima corinzi capitolo tredici versetto quadro', (46, 13, (4,), False)),
    ('prima corinzi tredici un quadro', (46, 13, (), False)),
    ('il salmo ventitré ci dice che il signore è il mio pastore', (19, 23, (), False)),
    ('salmo centodiciannove versetto centocinque', (19, 119, (105,), False)),
    ('salmo cento diciannove versetto cento cinque', (19, 119, (105,), False)),
    ('dal vangelo secondo giovanni capitolo uno', (43, 1, (), False)),
    ('secondo giovanni capitolo uno', (43, 1, (), False)),
    ('seconda lettera di giovanni versetto sei', (63, 1, (6,), False)),
    ('prima giovanni quattro otto', (62, 4, (8,), False)),
    ('al capitolo tre di giovanni versetto sedici', (43, 3, (16,), False)),
    ('i versetti da uno a tre del capitolo otto di luca', (42, 8, (1, 3), True)),
    ('secondo libro dei re capitolo cinque versetti uno e due', (12, 5, (1, 2), True)),
    ('isaia quaranta versetti ventotto e trentuno', (23, 40, (28, 31), False)),
    ('atti degli apostoli capitolo due', (44, 2, (), False)),
    ('cantico dei cantici due uno', (22, 2, (1,), False)),
    ('giuda versetto tre', (65, 1, (3,), False)),
    ('apocalisse ventuno dal versetto uno fino al versetto quattro', (66, 21, (1, 4), True)),
    ('Giovanni 3:16', (43, 3, (16,), False)),
    ('tessalonicessi capitolo cinque', None),
    # English
    ('please turn to john chapter three verse sixteen', (43, 3, (16,), False)),
    ('first corinthians thirteen versus four to seven', (46, 13, (4, 7), True)),
    ('psalm one hundred and twenty one', (19, 121, (), False)),
    ('psalm one nineteen', (19, 119, (), False)),
    ('psalm twenty three verse four', (19, 23, (4,), False)),
    ('the gospel according to john chapter one verses one through five', (43, 1, (1, 5), True)),
    ('genesis chapter one verse to', (1, 1, (2,), False)),
    ('mark chapter for verse for to six', (41, 4, (4, 6), True)),
    ('second kings five one', (12, 5, (1,), False)),
    ('the first epistle of peter chapter two verse nine', (60, 2, (9,), False)),
])
def test_find_reference(text, expected):
    """Test the different ways to say a reference"""
    if expected:
        assert short(text) == [expected]
    else:
        assert all(reference.confidence < 0.5 for reference in find_references(text))


@pytest.mark.parametrize('text', [
    'buongiorno a tutti oggi siamo in tre e abbiamo due minuti', 'il re davide aveva tre amici', 'giovanni disse',
    'matteo e marco sono fratelli', 'the kings of the earth and two men', '', 'capitolo tre versetto due',
    'cinque sei sette otto', 'i romani erano molti'])
def test_no_reference(text):
    """Test what is not a reference"""
    assert find_references(text) == []


def test_several_references():
    """Test that the parts of one reference are not used for the next one"""
    assert short('romani otto ventotto e poi seconda timoteo capitolo due versetti da tre a sette') == [
        (45, 8, (28,), False), (55, 2, (3, 7), True)]
    assert short('giovanni capitolo tre marco capitolo quattro') == [(43, 3, (), False), (41, 4, (), False)]


def test_missing_number():
    """Test that all the books with the same name are suggested, but none is certain"""
    references = find_references('corinzi capitolo tredici versetto quattro')
    assert [reference.book_id for reference in references] == [46, 47]
    assert all(reference.confidence < 0.6 for reference in references)


def test_uncertain():
    """Test that a name with a single number is less certain than a whole reference"""
    assert find_references('allora marco tre volte rispose')[0].confidence < 0.6
    assert find_references('marco capitolo tre')[0].confidence > 0.6


def test_sounds_like():
    """Test the names which the recogniser does not know"""
    reference, = find_references('sonia capitolo uno')
    assert reference.key == (36, 1, (), False)
    assert reference.confidence < 0.6
    # Nobody else is followed by a chapter and a verse
    reference, = find_references('sonia capitolo uno versetto due')
    assert reference.key == (36, 1, (2,), False)
    assert 0.6 < reference.confidence < 0.7
    assert find_references('sonia ha tre anni') == []


def test_is_more_precise():
    """Test the reference which is completed later"""
    chapter = SpokenReference(43, 3)
    verse = SpokenReference(43, 3, (16,))
    verses = SpokenReference(43, 3, (16, 18), True)
    assert verse.is_more_precise(chapter) and verses.is_more_precise(verse)
    assert not chapter.is_more_precise(verse)
    assert not SpokenReference(43, 3, (17,)).is_more_precise(verse)
    assert not SpokenReference(42, 3, (17,)).is_more_precise(chapter)


@pytest.mark.parametrize('language, text, expected', [
    ('es', 'abramos la biblia en juan capítulo tres versículo dieciséis', (43, 3, (16,), False)),
    ('es', 'primera carta a los corintios trece versículos del cuatro al siete', (46, 13, (4, 7), True)),
    ('es', 'salmo ciento diecinueve versículo treinta y uno', (19, 119, (31,), False)),
    ('es', 'segundo libro de los reyes capítulo cinco', (12, 5, (), False)),
    ('es', 'hechos de los apóstoles capítulo dos', (44, 2, (), False)),
    ('fr', "ouvrons la bible dans l'évangile selon jean chapitre trois verset seize", (43, 3, (16,), False)),
    ('fr', 'première épître aux corinthiens chapitre treize versets quatre à sept', (46, 13, (4, 7), True)),
    ('fr', 'psaume cent dix-neuf verset quatre-vingt-dix-sept', (19, 119, (97,), False)),
    ('fr', 'esaïe quarante verset vingt et un', (23, 40, (21,), False)),
    ('de', 'wir lesen johannes kapitel drei vers sechzehn', (43, 3, (16,), False)),
    ('de', 'erster brief des paulus an die korinther kapitel dreizehn verse vier bis sieben',
     (46, 13, (4, 7), True)),
    ('de', 'psalm hundertneunzehn vers einundzwanzig', (19, 119, (21,), False)),
    ('de', 'das erste buch mose kapitel eins', (1, 1, (), False)),
    ('de', 'der römerbrief kapitel acht vers achtundzwanzig', (45, 8, (28,), False)),
    ('pt', 'evangelho segundo joão capítulo três versículo dezesseis', (43, 3, (16,), False)),
    ('pt', 'segunda carta a timóteo capítulo dois versículos de três a sete', (55, 2, (3, 7), True)),
    ('pt', 'salmo cento e dezenove versículo vinte e um', (19, 119, (21,), False)),
    ('nl', 'johannes hoofdstuk drie vers zestien', (43, 3, (16,), False)),
    ('nl', 'eerste brief aan de korintiërs hoofdstuk dertien vers vier tot en met zeven', (46, 13, (4, 7), True)),
    ('nl', 'psalm honderdnegentien vers drieëntwintig', (19, 119, (23,), False))])
def test_other_languages(language, text, expected):
    """The names of the books and the numbers are known in some other languages too"""
    assert expected in [reference.key for reference in find_references(text, language)]


@pytest.mark.parametrize('language, text', [
    ('es', 'hoy hace un día muy bueno y somos tres'), ('fr', 'il y a trois ans que nous sommes ici'),
    ('de', 'wir haben heute drei lieder'), ('pt', 'hoje somos cento e vinte pessoas'),
    ('nl', 'wij zijn vandaag met zestien mensen')])
def test_other_languages_nothing(language, text):
    """What is not a reference is not found"""
    assert find_references(text, language) == []


@pytest.mark.parametrize('language', ['es', 'fr', 'de', 'pt', 'nl'])
def test_numbers(language):
    """Every number of a chapter or a verse can be said"""
    assert set(get_numbers(language).values()) == set(range(1, 200))


@pytest.mark.parametrize('text, expected', [
    ('primo cronaca capitolo sedici versetto trentaquattro', (13, 16, (34,), False)),
    ('andiamo al libro delle cronache il primo capitolo ventinove versetto undici', (13, 29, (11,), False)),
    ('libro dei re il secondo capitolo quattro versetto uno', (12, 4, (1,), False))])
def test_number_after_name(text, expected):
    """The number of the book can also be said after its name"""
    assert [reference.key for reference in find_references(text, 'it') if reference.confidence >= .9] == [expected]


@pytest.mark.parametrize('text, second, is_second', [
    # What Vosk really wrote for these sentences, with two voices
    ('primo capitolo tre versetto cinque', 'primo re capitolo tre versetto cinque', True),
    ('apriamo la bibbia in primo ore diciannove dodici', 'apriamo bibbia in primo re diciannove dodici', True),
    ('nella mia capitolo otto versetto dieci', 'neemia capitolo otto versetto dieci', True),
    ('i cieli capitolo trentasei versetto ventisei', 'ezechiele capitolo trentasei versetto ventisei', True),
    ('primo ore diciotto', 'primo re diciotto', True),
    ('secondo che ventidue', 'secondo cronache ventidue', True),
    ('prima tessalonicesi quadro', 'prima tessalonicesi quattro', True),
    ('malattia tre', 'malachia tre', True),
    ('luca capitolo quindici versi che undici', 'luca capitolo quindici versetto undici', True),
    ('michea capitolo sei versi toto', 'michea capitolo sei versetto otto', True),
    ('chiuda versetto venti', 'giuda versetto venti', True),
    ('luca capitolo sei', 'luca capitolo sei versetto otto', False),
    ('canto numero ventidue', 'santo numeri ventidue', False),
    ('giovanni a cinque anni', 'giovanni cinque', False),
    ('primo corinzi capitolo tredici versetto quattro', 'primo re capitolo tredici versetto quattro', False),
    ('vi do tre annunci il primo riguarda la cena di sabato alle otto', 'primo re di alle otto', False),
    ('leggiamo il capitolo tre versetto cinque', 'giacomo capitolo tre versetto sei', False),
    ('questo e il primo capitolo del libro che vi ho consigliato', 'questo dei primo capitolo del libro', False)])
def test_choose_text(text, second, is_second):
    """A lost name is taken from the second time, but nothing is made up"""
    assert may_have_reference(text)
    assert choose_text(text, second) == (second if is_second else text)


def test_second_time_is_rare():
    """Without anything like a reference a sentence is not recognised again"""
    for text in ('oggi ringraziamo il nostro re', 'le cronache di questi giorni',
                 'questa sera siamo in tre e poi andiamo a casa'):
        assert not may_have_reference(text), text


def test_reference_phrases():
    """The phrases are the ones of Italian references"""
    phrases = get_reference_phrases()
    assert {'primo re', 'secondo libro delle cronache', 'prima lettera ai corinzi', 'capitolo tre', 'versetto trentuno',
            'genesi', 'cantico dei cantici'} <= set(phrases)
    assert not {'kings', 'verse', 'twenty', 'judges'} & set(phrases)
    assert len(phrases) == len(set(phrases))


@pytest.mark.parametrize('text, key', [
    ('seconda cronache ventidue', (14, 22, (), False)), ('secondo cronache ventidue', (14, 22, (), False)),
    ('leggiamo in seconda cronaca ventidue il re giosia', (14, 22, (), False)),
    ('prima corinzi tredici', (46, 13, (), False)), ('oggi parliamo di deuteronomio sei', (5, 6, (), False)),
    ('primo re tre', (11, 3, (), False)), ('apriamo matteo cinque', (40, 5, (), False)),
    ('marco tre', (41, 3, (), False))])
def test_chapter_without_its_word(text, key):
    """A book and a number are enough, when it can not be anything else"""
    reference, = find_references(text, 'it')
    assert reference.key == key
    assert reference.confidence >= 0.75


@pytest.mark.parametrize('text', ['il primo re tre volte pregò', 'ringraziamo marco tre anni dopo',
                                  'gli atti due giorni fa', 'erano ebrei undici di loro'])
def test_common_words_stay_uncertain(text):
    """The name of a person or a common word with a number is not enough"""
    assert all(reference.confidence < 0.6 for reference in find_references(text, 'it'))


def test_correct_name():
    """The numbers of the first time and the name of the second time are put together"""
    assert choose_text('malattia tre dieci', 'malachia dieci') == 'malachia tre dieci'


@pytest.mark.parametrize('text, key', [
    ('malachia terzo capitolo', (39, 3, (), False)), ('nel terzo capitolo di malachia', (39, 3, (), False)),
    ('luca quindicesimo capitolo undicesimo versetto', (42, 15, (11,), False)),
    ('al ventitreesimo capitolo di luca', (42, 23, (), False)),
    ("luca quindici versetti dall'undici al trentadue", (42, 15, (11, 32), True)),
    ("luca capitolo quindici dall'undici all'otto", (42, 15, (11,), False)),
    ('malattia capitolo tre versetto dieci', (39, 3, (10,), False)),
    ('malattia capitolo tre perfetto dieci', (39, 3, (10,), False)),
    ('malacchia capitolo tre versetto dieci', (39, 3, (10,), False)),
    ('non capitolo uno versetto sette', (34, 1, (7,), False)),
    ('secondo re terzo capitolo', (12, 3, (), False))])
def test_said_or_heard_in_another_way(text, key):
    """What is really said, and what the recogniser writes for a name it does not know"""
    reference, = find_references(text, 'it')
    assert reference.key == key
    assert reference.confidence >= 0.6


@pytest.mark.parametrize('text', ['questa malattia di tre anni', 'leggiamo questo capitolo tre versetto due',
                                  'non capitolo uno', 'il primo riguarda il capitolo due', 'una lunga malattia'])
def test_nothing_is_guessed(text):
    """Words before a chapter are not always a book"""
    assert all(reference.confidence < 0.5 for reference in find_references(text, 'it'))


@pytest.mark.parametrize('text, second_text, book, chapter, verses', [
    ('capitolo due versetto cinque', 'a geo capitolo due versetto cinque', 37, 2, (5,)),
    ('il profeta al capitolo due versetto cinque', 'profeta geo capitolo due versetto cinque', 37, 2, (5,)),
    ('via capitolo uno versetto sette', 'abd dia capitolo uno versetto sette', 31, 1, (7,)),
    ('non capitolo uno versetto sette', 'nahum capitolo uno versetto sette', 34, 1, (7,)),
    ('sonia due cinque', 'so fonia due cinque', 36, 2, (5,)),
    # The first time it was another book
    ('dal libro del profeta gioele capitolo due versetto cinque',
     'libro dei profeta geo capitolo due versetto cinque', 37, 2, (5,))])
def test_names_which_the_recogniser_does_not_have(text, second_text, book, chapter, verses):
    """Test the names for which it only has other words"""
    references = find_references(choose_text(text, second_text), 'it')
    assert [(reference.book_id, reference.chapter, reference.verses) for reference in references] == \
        [(book, chapter, verses)]


@pytest.mark.parametrize('text, second_text', [
    ('il gelo di due giorni fa', 'il geo di due giovanni'),
    ('capitolo due versetto cinque', 'capitolo due versetto cinque')])
def test_stand_ins_do_not_invent_books(text, second_text):
    """Test that the other words are not always names"""
    assert find_references(choose_text(text, second_text), 'it') == []


def test_phrases_are_known():
    """Test that the recogniser gets the other words, and that the names which it has stay"""
    phrases = get_reference_phrases()
    assert {'a geo', 'ab dia capitolo', 'nahum', 'so fonia', 'gioele', 'isaia'} <= set(phrases)
