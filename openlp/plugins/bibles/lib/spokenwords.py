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
The :mod:`~openlp.plugins.bibles.lib.spokenwords` module has the words of Bible references in other languages than
Italian and English, which are in :mod:`~openlp.plugins.bibles.lib.spokenreference`. All the words are without accents.
"""
from itertools import product

# The highest verse of the Bible is Psalm 119:176
LAST_NUMBER = 199

WORDS = {
    'es': {
        'books': {
            1: 'genesis', 2: 'exodo', 3: 'levitico', 4: 'numeros', 5: 'deuteronomio', 6: 'josue', 7: 'jueces',
            8: 'rut ruth', 15: 'esdras', 16: 'nehemias', 17: 'ester esther', 18: 'job', 19: 'salmo salmos',
            20: 'proverbios', 21: 'eclesiastes', 22: 'cantar_cantares cantares', 23: 'isaias', 24: 'jeremias',
            25: 'lamentaciones', 26: 'ezequiel', 27: 'daniel', 28: 'oseas', 29: 'joel', 30: 'amos', 31: 'abdias',
            32: 'jonas', 33: 'miqueas', 34: 'nahum', 35: 'habacuc', 36: 'sofonias', 37: 'hageo ageo', 38: 'zacarias',
            39: 'malaquias', 40: 'mateo', 41: 'marcos', 42: 'lucas', 43: 'juan', 44: 'hechos_apostoles hechos',
            45: 'romanos', 48: 'galatas', 49: 'efesios', 50: 'filipenses', 51: 'colosenses', 56: 'tito',
            57: 'filemon', 58: 'hebreos', 59: 'santiago', 65: 'judas', 66: 'apocalipsis', 67: 'judit judith',
            68: 'sabiduria', 69: 'tobias tobit', 70: 'siracides eclesiastico', 71: 'baruc'},
        'numbered': {
            (9, 10): 'samuel', (11, 12): 'reyes', (13, 14): 'cronicas', (46, 47): 'corintios',
            (52, 53): 'tesalonicenses', (54, 55): 'timoteo', (60, 61): 'pedro', (62, 63, 64): 'juan',
            (72, 73): 'macabeos'},
        'need_number': ('reyes',),
        'ordinals': {1: 'primera primer primero', 2: 'segunda segundo', 3: 'tercera tercer tercero'},
        'codes': {'C': 'capitulo capitulos', 'V': 'versiculo versiculos verso versos', 'T': 'a al hasta', 'F': 'desde',
                  'A': 'y e'},
        'fillers': 'el la los las lo de del en carta libro epistola san santo pablo apostol profeta evangelio segun'},
    'fr': {
        'books': {
            1: 'genese', 2: 'exode', 3: 'levitique', 4: 'nombres', 5: 'deuteronome', 6: 'josue', 7: 'juges',
            8: 'ruth', 15: 'esdras', 16: 'nehemie', 17: 'esther', 18: 'job', 19: 'psaume psaumes', 20: 'proverbes',
            21: 'ecclesiaste qohelet', 22: 'cantique_cantiques cantique', 23: 'esaie isaie', 24: 'jeremie',
            25: 'lamentations', 26: 'ezechiel', 27: 'daniel', 28: 'osee', 29: 'joel', 30: 'amos', 31: 'abdias',
            32: 'jonas', 33: 'michee', 34: 'nahum', 35: 'habacuc habakuk', 36: 'sophonie', 37: 'aggee',
            38: 'zacharie', 39: 'malachie', 40: 'matthieu mathieu', 41: 'marc', 42: 'luc', 43: 'jean',
            44: 'actes_apotres actes', 45: 'romains', 48: 'galates', 49: 'ephesiens', 50: 'philippiens',
            51: 'colossiens', 56: 'tite', 57: 'philemon', 58: 'hebreux', 59: 'jacques', 65: 'jude',
            66: 'apocalypse', 67: 'judith', 68: 'sagesse', 69: 'tobie tobit', 70: 'siracide ecclesiastique',
            71: 'baruch'},
        'numbered': {
            (9, 10): 'samuel', (11, 12): 'rois', (13, 14): 'chroniques', (46, 47): 'corinthiens',
            (52, 53): 'thessaloniciens', (54, 55): 'timothee', (60, 61): 'pierre', (62, 63, 64): 'jean',
            (72, 73): 'maccabees'},
        'need_number': ('rois',),
        'ordinals': {1: 'premiere premier premiers', 2: 'deuxieme seconde second', 3: 'troisieme'},
        'codes': {'C': 'chapitre chapitres', 'V': 'verset versets', 'T': 'a au jusque jusqu', 'F': 'depuis', 'A': 'et'},
        'fillers': 'le la les l du de des d aux dans en lettre epitre livre saint paul apotre prophete evangile selon'},
    'de': {
        'books': {
            1: 'genesis', 2: 'exodus', 3: 'levitikus', 4: 'numeri', 5: 'deuteronomium', 6: 'josua', 7: 'richter',
            8: 'rut ruth', 15: 'esra', 16: 'nehemia', 17: 'ester esther', 18: 'hiob ijob', 19: 'psalm psalmen',
            20: 'spruche sprichworter sprichworten', 21: 'prediger kohelet', 22: 'hoheslied hohelied hohes_lied',
            23: 'jesaja', 24: 'jeremia', 25: 'klagelieder', 26: 'hesekiel ezechiel', 27: 'daniel', 28: 'hosea',
            29: 'joel', 30: 'amos', 31: 'obadja', 32: 'jona', 33: 'micha', 34: 'nahum', 35: 'habakuk',
            36: 'zefanja zephanja', 37: 'haggai', 38: 'sacharja', 39: 'maleachi',
            40: 'matthaus matthausevangelium', 41: 'markus markusevangelium', 42: 'lukas lukasevangelium',
            43: 'johannes johannesevangelium', 44: 'apostelgeschichte', 45: 'romer romerbrief',
            48: 'galater galaterbrief', 49: 'epheser epheserbrief', 50: 'philipper philipperbrief',
            51: 'kolosser kolosserbrief', 56: 'titus titusbrief', 57: 'philemon philemonbrief',
            58: 'hebraer hebraerbrief', 59: 'jakobus jakobusbrief', 65: 'judas judasbrief',
            66: 'offenbarung apokalypse', 67: 'judit judith', 68: 'weisheit', 69: 'tobit tobias',
            70: 'jesus_sirach sirach', 71: 'baruch'},
        'numbered': {
            (1, 2, 3, 4, 5): 'mose mosis', (9, 10): 'samuel', (11, 12): 'konige', (13, 14): 'chronik',
            (46, 47): 'korinther korintherbrief', (52, 53): 'thessalonicher thessalonicherbrief',
            (54, 55): 'timotheus timotheusbrief', (60, 61): 'petrus petrusbrief',
            (62, 63, 64): 'johannes johannesbrief', (72, 73): 'makkabaer'},
        'need_number': ('mose', 'mosis', 'konige'),
        'ordinals': {1: 'erste erster erstes ersten', 2: 'zweite zweiter zweites zweiten',
                     3: 'dritte dritter drittes dritten', 4: 'vierte viertes vierten', 5: 'funfte funftes funften'},
        'codes': {'C': 'kapitel kapitels', 'V': 'vers verse versen', 'T': 'bis', 'F': 'von vom ab', 'A': 'und'},
        'fillers': 'der die das den dem des im in an am zum zur buch brief evangelium nach sankt heiligen apostel '
                   'paulus prophet propheten'},
    'pt': {
        'books': {
            1: 'genesis genese', 2: 'exodo', 3: 'levitico', 4: 'numeros', 5: 'deuteronomio', 6: 'josue', 7: 'juizes',
            8: 'rute', 15: 'esdras', 16: 'neemias', 17: 'ester', 18: 'jo', 19: 'salmo salmos', 20: 'proverbios',
            21: 'eclesiastes', 22: 'cantico_canticos canticos cantares', 23: 'isaias', 24: 'jeremias',
            25: 'lamentacoes', 26: 'ezequiel', 27: 'daniel', 28: 'oseias', 29: 'joel', 30: 'amos',
            31: 'obadias abdias', 32: 'jonas', 33: 'miqueias', 34: 'naum', 35: 'habacuque habacuc', 36: 'sofonias',
            37: 'ageu', 38: 'zacarias', 39: 'malaquias', 40: 'mateus', 41: 'marcos', 42: 'lucas', 43: 'joao',
            44: 'atos_apostolos atos actos', 45: 'romanos', 48: 'galatas', 49: 'efesios', 50: 'filipenses',
            51: 'colossenses', 56: 'tito', 57: 'filemon filemom', 58: 'hebreus', 59: 'tiago', 65: 'judas',
            66: 'apocalipse', 67: 'judite', 68: 'sabedoria', 69: 'tobias', 70: 'siracida eclesiastico',
            71: 'baruc baruque'},
        'numbered': {
            (9, 10): 'samuel', (11, 12): 'reis', (13, 14): 'cronicas', (46, 47): 'corintios',
            (52, 53): 'tessalonicenses', (54, 55): 'timoteo', (60, 61): 'pedro', (62, 63, 64): 'joao',
            (72, 73): 'macabeus'},
        'need_number': ('reis',),
        'ordinals': {1: 'primeira primeiro', 2: 'segunda segundo', 3: 'terceira terceiro'},
        'codes': {'C': 'capitulo capitulos', 'V': 'versiculo versiculos verso versos', 'T': 'a ao ate', 'F': 'desde',
                  'A': 'e'},
        'fillers': 'o os as do da dos das de no na nos nas aos carta livro epistola sao santo paulo apostolo profeta '
                   'evangelho',
        # "Evangelho segundo Joao" is not the second letter, which would be "segunda"
        'gospel': ('joao', ('primeiro', 'segundo', 'terceiro'))},
    'nl': {
        'books': {
            1: 'genesis', 2: 'exodus', 3: 'leviticus', 4: 'numeri', 5: 'deuteronomium', 6: 'jozua',
            7: 'richteren rechters', 8: 'ruth', 15: 'ezra', 16: 'nehemia', 17: 'ester esther', 18: 'job',
            19: 'psalm psalmen', 20: 'spreuken', 21: 'prediger', 22: 'hooglied', 23: 'jesaja', 24: 'jeremia',
            25: 'klaagliederen', 26: 'ezechiel', 27: 'daniel', 28: 'hosea', 29: 'joel', 30: 'amos', 31: 'obadja',
            32: 'jona', 33: 'micha', 34: 'nahum', 35: 'habakuk', 36: 'sefanja zefanja', 37: 'haggai',
            38: 'zacharia', 39: 'maleachi', 40: 'matteus mattheus', 41: 'marcus markus', 42: 'lucas lukas',
            43: 'johannes', 44: 'handelingen_apostelen handelingen', 45: 'romeinen', 48: 'galaten',
            49: 'efeziers efeze', 50: 'filippenzen', 51: 'kolossenzen', 56: 'titus', 57: 'filemon',
            58: 'hebreeen', 59: 'jakobus', 65: 'judas', 66: 'openbaring openbaringen', 67: 'judit judith',
            68: 'wijsheid', 69: 'tobit', 70: 'jezus_sirach sirach', 71: 'baruch'},
        'numbered': {
            (9, 10): 'samuel', (11, 12): 'koningen', (13, 14): 'kronieken', (46, 47): 'korintiers korinthiers',
            (52, 53): 'tessalonicenzen thessalonicenzen', (54, 55): 'timoteus timotheus', (60, 61): 'petrus',
            (62, 63, 64): 'johannes', (72, 73): 'makkabeeen'},
        'need_number': ('koningen',),
        'ordinals': {1: 'eerste', 2: 'tweede', 3: 'derde'},
        'codes': {'C': 'hoofdstuk hoofdstukken', 'V': 'vers verzen', 'T': 'tot t', 'F': 'vanaf', 'A': 'en'},
        'fillers': 'de het van der den in aan met m brief boek evangelie volgens heilige apostel paulus profeet',
        # "Up to and including"
        'phrases': {('tot', 'en', 'met'): 'tot'}}}


def _get_spanish_numbers():
    """The ways to say the numbers below 100, and the words before the rest of the ones above"""
    units = 'uno dos tres cuatro cinco seis siete ocho nueve diez once doce trece catorce quince dieciseis ' \
            'diecisiete dieciocho diecinueve veinte veintiuno veintidos veintitres veinticuatro veinticinco ' \
            'veintiseis veintisiete veintiocho veintinueve'.split()
    numbers = {number + 1: [word] for number, word in enumerate(units)}
    for index, ten in enumerate('treinta cuarenta cincuenta sesenta setenta ochenta noventa'.split()):
        value = (index + 3) * 10
        numbers[value] = [ten]
        numbers.update({value + unit: [f'{ten} y {units[unit - 1]}'] for unit in range(1, 10)})
    return numbers, ['cien', 'ciento'], ['ciento ']


def _get_french_numbers():
    """See above. In Belgium and in Switzerland there are other words for 70 and 90."""
    units = 'un deux trois quatre cinq six sept huit neuf dix onze douze treize quatorze quinze seize'.split()
    units += ['dix sept', 'dix huit', 'dix neuf']
    numbers = {number + 1: [word] for number, word in enumerate(units)}
    tens = {20: 'vingt', 30: 'trente', 40: 'quarante', 50: 'cinquante', 60: 'soixante', 70: 'septante',
            80: 'huitante', 90: 'nonante'}
    for value, ten in tens.items():
        numbers.setdefault(value, []).append(ten)
        for unit in range(1, 10):
            numbers.setdefault(value + unit, []).append(f'{ten} et un' if unit == 1 else f'{ten} {units[unit - 1]}')
    for unit in range(1, 20):
        numbers.setdefault(80 + unit, []).append(f'quatre vingt {units[unit - 1]}')
        if unit > 9:
            numbers[60 + unit].append('soixante et onze' if unit == 11 else f'soixante {units[unit - 1]}')
    numbers[80] += ['quatre vingt', 'quatre vingts']
    return numbers, ['cent'], ['cent ']


def _get_german_numbers():
    """See above"""
    units = 'eins zwei drei vier funf sechs sieben acht neun zehn elf zwolf dreizehn vierzehn funfzehn sechzehn ' \
            'siebzehn achtzehn neunzehn'.split()
    numbers = {number + 1: [word] for number, word in enumerate(units)}
    numbers[1].append('ein')
    numbers[2].append('zwo')
    for index, ten in enumerate('zwanzig dreißig vierzig funfzig sechzig siebzig achtzig neunzig'.split()):
        value = (index + 2) * 10
        numbers[value] = [ten]
        for unit in range(1, 10):
            numbers[value + unit] = [f'{units[unit - 1] if unit > 1 else "ein"}und{ten}']
    return numbers, ['hundert', 'einhundert'], ['hundert', 'einhundert', 'hundert ', 'einhundert ', 'hundertund']


def _get_portuguese_numbers():
    """See above, with the words of Brazil and of Portugal"""
    units = 'um dois tres quatro cinco seis sete oito nove dez onze doze treze catorze quinze dezesseis dezessete ' \
            'dezoito dezenove'.split()
    numbers = {number + 1: [word] for number, word in enumerate(units)}
    for number, word in {14: 'quatorze', 16: 'dezasseis', 17: 'dezassete', 19: 'dezanove', 6: 'meia'}.items():
        numbers[number].append(word)
    for index, ten in enumerate('vinte trinta quarenta cinquenta sessenta setenta oitenta noventa'.split()):
        value = (index + 2) * 10
        numbers[value] = [ten]
        numbers.update({value + unit: [f'{ten} e {units[unit - 1]}'] for unit in range(1, 10)})
    return numbers, ['cem', 'cento'], ['cento e ']


def _get_dutch_numbers():
    """See above"""
    units = 'een twee drie vier vijf zes zeven acht negen tien elf twaalf dertien veertien vijftien zestien ' \
            'zeventien achttien negentien'.split()
    numbers = {number + 1: [word] for number, word in enumerate(units)}
    for index, ten in enumerate('twintig dertig veertig vijftig zestig zeventig tachtig negentig'.split()):
        value = (index + 2) * 10
        numbers[value] = [ten]
        numbers.update({value + unit: [f'{units[unit - 1]}en{ten}'] for unit in range(1, 10)})
    return numbers, ['honderd'], ['honderd', 'honderd ', 'honderd en ', 'honderden']


NUMBER_WORDS = {'es': _get_spanish_numbers, 'fr': _get_french_numbers, 'de': _get_german_numbers,
                'pt': _get_portuguese_numbers, 'nl': _get_dutch_numbers}


def get_numbers(language):
    """
    Get the ways to say the numbers of chapters and verses

    :param language: One of the languages in WORDS
    :return: A dictionary of numbers by tuples of words
    """
    numbers, hundreds, prefixes = NUMBER_WORDS[language]()
    result = {tuple(text.split()): number for number, texts in numbers.items() for text in texts}
    result.update({(word,): 100 for word in hundreds})
    for prefix, (number, texts) in product(prefixes, list(numbers.items())):
        if 100 + number <= LAST_NUMBER:
            result.update({tuple((prefix + text).split()): 100 + number for text in texts})
    return result
