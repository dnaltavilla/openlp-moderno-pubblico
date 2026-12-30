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
A dictionary of Hebrew for songs, also when it is written with our letters. It knows what the words mean, with the small
words which are written together with them. With it

* the words are written with the right Hebrew letters before a service translates them,
* a translation in which their meaning is missing is noticed,
* a line can be translated word by word, when no service understands it.

The words are in json/hebrew_words.txt, where it is explained how they are written.
"""
import re
from dataclasses import dataclass, replace
from functools import lru_cache

from openlp.core.common.applocation import AppLocation
from openlp.core.lib import hebrew, hebrewsongs

LANGUAGES = hebrewsongs.LANGUAGES
# How much of the meaning a translation needs
ENOUGH = .7
# How many of the words have to be known to translate word by word
ENOUGH_KNOWN = .9
# What it costs when a word is not known
UNKNOWN = 3
# The most words of an expression
LONGEST = 7
# The endings of a noun: how they sound, their letters, and whose it is. First after one thing, then after more of them.
ENDINGS = (
    (('i', 'י', 0), ('cha', 'ך', 1), ('echa', 'ך', 1), ('ech', 'ך', 1), ('o', 'ו', 2), ('ah', 'ה', 2), ('enu', 'נו', 3),
     ('chem', 'כם', 4), ('am', 'ם', 5)),
    (('ai', 'י', 0), ('echa', 'יך', 1), ('ayich', 'יך', 1), ('av', 'יו', 2), ('eha', 'יה', 2), ('enu', 'ינו', 3),
     ('echem', 'יכם', 4), ('ehem', 'יהם', 5)))
OWNERS = {'en': ('my', 'your', 'his', 'our', 'your', 'their'),
          'it': (('mio', 'mia', 'miei', 'mie'), ('tuo', 'tua', 'tuoi', 'tue'), ('suo', 'sua', 'suoi', 'sue'),
                 ('nostro', 'nostra', 'nostri', 'nostre'), ('vostro', 'vostra', 'vostri', 'vostre'), ('loro',) * 4)}
# The small words before another one: how they sound, their letters, and "and", "that", the preposition and "the"
_PREPOSITIONS = (('', '', '', False), ('ha', 'ה', '', True), ('he', 'ה', '', True), ('be', 'ב', 'in', False),
                 ('bi', 'ב', 'in', False), ('ba', 'ב', 'in', True), ('le', 'ל', 'a', False), ('li', 'ל', 'a', False),
                 ('la', 'ל', 'a', True), ('mi', 'מ', 'da', False), ('me', 'מ', 'da', False), ('meha', 'מה', 'da', True),
                 ('ke', 'כ', 'come', False), ('ki', 'כ', 'come', False), ('ka', 'כ', 'come', True))
PREFIXES = [(start + that + sound, ('ו' if start else '') + ('ש' if that else '') + letters, bool(start), bool(that),
             preposition, has_article)
            for start in ('', 've', 'va', 'u', 'vi') for that in ('', 'Se')
            for sound, letters, preposition, has_article in _PREPOSITIONS]
# The Italian prepositions which are written together with the article
_JOINED = {'di': 'del', 'a': 'al', 'da': 'dal', 'in': 'nel', 'su': 'sul'}
_ENGLISH = {'di': 'of', 'a': 'to', 'da': 'from', 'in': 'in', 'come': 'like', 'su': 'on'}
# What is missing before a name or an adjective, as Hebrew has no "is"
_IS = {'אני': ('io sono', 'I am'), 'אתה': ('tu sei', 'you are'), 'את': ('tu sei', 'you are'),
       'הוא': ('egli è', 'he is'),
       'היא': ('ella è', 'she is'), 'אנחנו': ('noi siamo', 'we are'), 'הם': ('essi sono', 'they are'),
       'אתם': ('voi siete', 'you are'), 'מי': ('chi è', 'who is'), 'זה': ('questo è', 'this is'),
       'זאת': ('questa è', 'this is')}
# Words which say too little to find out if a translation is right
_SMALL = set("""il lo la l i gli le un una uno di del dello della dei degli delle a al allo alla ai agli alle da dal
    dallo
    dalla dai dagli dalle in nel nello nella nei negli nelle su sul sullo sulla sui sugli sulle con per e ed o che chi
    è sia sono non mio mia miei mie tuo tua tuoi tue suo sua suoi sue nostro nostra nostri nostre vostro vostra vostri
    vostre loro ci vi ti mi si me te lui lei noi voi io egli ella essi come se questo questa questi colui quelli così
    the an of to from and or is are be was were who he she it we you they i my your his her our their him them us me
    with for on upon by will shall may let have has had do not this that these like as if so""".split())
# Other words for the same thing: a translation may use any of them
_SAME = [set(row.split()) for row in (
    'signore dio lord god', 'pace shalom peace', 'cant ingegg inneg sing song', 'lod celebr esalt magnific prais exalt '
    'magnif', 'gioi esult rallegr alleg felic joy rejoic glad', 'bont grazi miseri amor clemen fedel pieta merc love '
    'grac kind stead loving', 'etern sempr forev everl etern', 'rend ringra thank', 'forz poten fort migh stre power '
    'stro', 'glori onor maest splen hono majes', 'salve salva soccor salva savi save deliv', 'redim reden risca redee '
    'ranso', 'cuor cuori inti hear', 'anim soul', 'inchin prostr adora piegh ingin worsh bow kneel', 'mond terr unive '
    'worl eart univ', 'nazio popol gent nati peop', 'abit dimor risie vive dwel live', 'temp casa santua palaz hall '
    'templ hous sanct', 'temer paura timor fear afra', 'meravi miraco prodi wond mira marve', 'spos bride groom',
    'giust retti right just', 'coman prece comma', 'sant sacr holi holy sanct', 'grand immen grea', 'opere azion opera '
    'work deed', 'figli bambi chil sons', 'cust prote guar keep guard prot', 'viene verra venir veng venut come came '
    'coming', 'perdo colp pecc forg pard', 'legg torah torà law')]


@dataclass(frozen=True)
class Form:
    """
    One way in which a word of the dictionary is written
    """
    kind: str
    sound: str
    hebrew: str
    # The meaning for every one of LANGUAGES
    texts: tuple
    gender: str = ''
    is_plural: bool = False
    # A father has no article in "mio padre"
    is_family: bool = False
    # A place in OWNERS
    owner: int = None


@dataclass(frozen=True)
class Piece:
    """
    A word, or an expression, of a line
    """
    start: int
    end: int
    form: Form = None
    letters: str = ''
    has_and: bool = False
    has_that: bool = False
    preposition: str = ''
    has_article: bool = False
    # How different it sounds
    distance: float = 0

    @property
    def is_name(self):
        """
        Is it a thing or a person?
        """
        return bool(self.form) and self.form.kind in 'np'

    @property
    def is_certain(self):
        """
        Is it a certain one, like "the king" or "my king"?
        """
        return self.has_article or self.is_name and (self.form.kind == 'p' or self.form.owner is not None)


def read_words(lines):
    """
    Read the dictionary

    :param lines: The lines of the file
    :return: All the forms of the words
    """
    forms = []
    for line in lines:
        if not line.strip() or line.startswith('#'):
            continue
        kind, sounds, *fields = [part.strip() for part in line.split('|')]
        if kind == 'n':
            forms.extend(_read_noun(sounds, *fields))
            continue
        sounds = [part.strip() for part in sounds.split(',')]
        if kind == 'a':
            hebrews, italian, english = ([part.strip() for part in field.split(',')] for field in fields)
            for index, (sound, letters, text) in enumerate(zip(sounds, hebrews, italian)):
                forms.append(Form('a', _read(sound), letters, (text, english[0]), 'mf'[index % 2], index > 1))
            continue
        letters, italian, english = fields
        gender = ''
        if kind == 'p':
            italian, gender = (part.strip() for part in italian.split(','))
        forms.extend(Form(kind, _read(sound), letters, (italian, english), gender.strip('-')[:1], gender == 'mp')
                     for sound in sounds)
    return forms


def _read_noun(words, gender, italian, english):
    """
    All the forms of a noun

    :param words: Like "melech=מלך, +malk=מלכ, *melachim=מלכים, *+malch=מלכ"
    """
    texts = list(zip(*([part.strip() for part in field.split(',')] for field in (italian, english))))
    values = {'gender': gender[0], 'is_family': len(gender) > 1}
    for word in words.split(','):
        sound, letters = word.strip().split('=')
        is_plural, has_owner = sound.startswith('*'), '+' in sound
        sound = sound.strip('*+')
        form = Form('n', _read(sound), letters, texts[is_plural], is_plural=is_plural, **values)
        if is_plural and form.texts[0] in ('labbra', 'braccia', 'ginocchia', 'grida'):
            form = replace(form, gender='f')
        if not has_owner:
            yield form
            continue
        if is_plural:
            # "The songs of"
            yield replace(form, sound=_read(sound + 'ei'), hebrew=letters + 'י')
        elif sound.endswith('at'):
            yield form
        for ending, more, owner in ENDINGS[is_plural]:
            yield replace(form, sound=_read(sound + ending), hebrew=letters + more, owner=owner)


def _read(text, is_known=True):
    """
    How something sounds

    :param text: The text
    :param is_known: Is it a word of the dictionary?
    """
    # "Beemunah" is "be-emunah", and "beyadecha" is not "bei-adecha"
    text = re.sub(r'\b(u?v|b|l|k|m|sh)ee(?=\w{2})', r'\1e', text, flags=re.IGNORECASE)
    text = re.sub('ey(?=[aeiou])', 'eiy', text.lower())
    sound = ''.join(hebrewsongs.read_word(word) for word in hebrew.WORD.findall(text))
    # The H at the end is not heard. When somebody else has written it, it can also be a CH.
    return re.sub('(?<=[aeo])h$', '', sound) if is_known else sound


@lru_cache(maxsize=1)
def _get_index():
    """
    The words by their consonants, and by their Hebrew letters
    """
    path = AppLocation.get_directory(AppLocation.AppDir) / 'core' / 'lib' / 'json' / 'hebrew_words.txt'
    with path.open(encoding='utf-8') as file:
        forms = read_words(file)
    sounds, letters = {}, {}
    for form in forms:
        for key in hebrew.get_keys(form.sound):
            sounds.setdefault(key, []).append(form)
        letters.setdefault(form.hebrew, form)
    return sounds, letters, {form: number for number, form in reversed(list(enumerate(forms)))}


@lru_cache(maxsize=5000)
def _find(words):
    """
    Find a word or an expression

    :param words: The words, which are looked for all together
    :return: How bad it is, and a Piece without its place, or None
    """
    sounds, letters, places = _get_index()
    if any(hebrew.LETTERS.search(word) for word in words):
        # A line of the archive ends where our letters begin
        return _find_letters(' '.join(words), letters) if all(hebrew.LETTERS.search(word) for word in words) else \
            (UNKNOWN, None)
    # "b'yadcha". Some write a big I instead of a small L.
    words = [re.sub("^I(?=['’‘`ʼʻ][^aeiou])", 'l', word) for word in words]
    words = [re.sub("^(b|l|v|m|k|sh)['’‘`ʼʻ](?=[^aeiou])", r'\1e', word.lower()) for word in words]
    sound = _read(' '.join(words), False)
    best, place, difference = (UNKNOWN, None), 0, 0
    for start, written, has_and, has_that, preposition, has_article in PREFIXES:
        if not sound.startswith(start) or len(sound) == len(start):
            continue
        price = .35 * bool(start) + .1 * (len(written) - bool(start) + has_and * .5)
        rests = [(sound[len(start):], price)]
        if start[-1:] in ('a', 'e'):
            # In "haav" only one of them is heard
            rests.append((start[-1] + rests[0][0], price + .1))
        if rests[0][0][0] in 'vfx':
            # After a vowel "beit" becomes "veit"
            rests.append((rests[0][0].translate(str.maketrans('vfx', 'bpk'))[0] + rests[0][0][1:], price + .6))
        if sound[-2:] in ('ah', 'eh', 'oh'):
            rests.extend([(rest[:-1], price) for rest, price in rests])
        for rest, price in rests:
            if len(rest) < 2:
                continue
            limit = max(.6, len(rest) * .13) if len(rest) > 3 else .4
            for form in {form for key in hebrew.get_keys(rest) for form in sounds.get(key, ())}:
                if start and form.kind == 'w' and ' ' in form.hebrew and not has_and:
                    continue
                distance = hebrew.get_distance(rest, form.sound)
                # "Yeshua teinu" can be one word
                is_divided = len(words) > 1 and ' ' not in form.hebrew
                cost = distance + price + .25 * is_divided - .05 * (form.kind == 'r') + \
                    .05 * bool(form.kind == 'a' and preposition)
                # The order of the file decides between the same sounds
                if distance <= limit and (cost, places[form]) < (best[0], place):
                    place = places[form]
                    difference = distance
                    best = (cost, Piece(0, 0, form, written + form.hebrew, has_and, has_that, preposition,
                                        has_article, distance))
    if len(words) == 1 and difference > .3 and any(
            distance < difference - .3 for _, _, distance in hebrew.get_words().find(hebrew.read_latin(words[0]))):
        # The Bible has another word which sounds exactly like this
        return UNKNOWN, None
    return best


def _find_letters(text, letters):
    """
    Find what is already written in Hebrew, for example as the archive of songs knows it
    """
    line = hebrewsongs.find_letters(text)
    if line:
        return 0, Piece(0, 0, Form('w', '', text, line[2:]), text)
    for _, written, has_and, has_that, preposition, has_article in PREFIXES:
        if text.startswith(written) and text[len(written):] in letters:
            return .1 * len(written), Piece(0, 0, letters[text[len(written):]], text, has_and, has_that, preposition,
                                            has_article)
    return UNKNOWN, None


def find_pieces(line):
    """
    Find the words of a line

    :param line: The line
    :return: The places of the words in the line, and the pieces. What is not known has no form.
    """
    tokens = list(hebrew.WORD.finditer(line))
    words = [token.group() for token in tokens]
    ways = [(0, [])] + [None] * len(words)
    for start in range(len(words)):
        cost, pieces = ways[start]
        for end in range(start + 1, min(len(words), start + LONGEST) + 1):
            if end > start + 1 and re.search('[,.;:!?]', line[tokens[end - 2].end():tokens[end - 1].start()]):
                break
            price, piece = _find(tuple(words[start:end]))
            if not piece and end > start + 1:
                continue
            if piece and piece.form.kind == 'r' and end == len(words):
                # Nothing comes after it
                price += 1
            new = cost + price + .1
            if ways[end] is None or new < ways[end][0]:
                ways[end] = (new, pieces + [replace(piece or Piece(0, 0), start=start, end=end)])
    return tokens, [_choose(piece, ways[-1][1], index, line, tokens) for index, piece in enumerate(ways[-1][1])]


def _choose(piece, pieces, index, line, tokens):
    """
    Some small words sound the same: the words beside them show which one it is
    """
    if piece.form and not piece.has_that and piece.form.hebrew == 'לא' and index and \
            not _is_beside(pieces, index, line, tokens) and piece.end == len(tokens):
        # "Sing to him"
        return replace(piece, form=replace(piece.form, hebrew='לו', texts=('a lui', 'to him')),
                       letters=piece.letters[:-1] + 'ו')
    if piece.form and piece.form.hebrew == 'עם' and piece.form.kind == 'r' and index + 1 < len(pieces) and \
            pieces[index + 1].form and not pieces[index + 1].is_name:
        return replace(piece, form=replace(piece.form, kind='w', hebrew='אם', texts=('se', 'if')),
                       letters=piece.letters.replace('ע', 'א'))
    return piece


def get_readings(line, count=1):
    """
    Write a line with Hebrew letters in the ways which are most likely. The expressions of the dictionary are certain,
    and for its words the ones beside them are also looked at.

    :param line: The line
    :param count: How many ways
    :return: A list
    """
    tokens, pieces = find_pieces(line)
    result, position, hints = '', 0, {}
    for piece in pieces:
        start, end = tokens[piece.start].start(), tokens[piece.end - 1].end()
        result += line[position:start]
        if piece.form and piece.end > piece.start + 1:
            result += piece.letters
        else:
            if piece.form:
                hints[len(result)] = piece.letters, (4 if piece.distance < .3 else 1.5)
            result += line[start:end]
        position = end
    return [reading for reading, _ in hebrew.get_readings(result + line[position:], count, hints=hints)]


def is_word_by_word_better(line, score):
    """
    Is it better to translate a line word by word than to use a translation?

    :param line: The line
    :param score: What get_score has said about the translation
    """
    if score is None or score >= ENOUGH:
        return False
    return get_known(line) >= (.75 if score < .4 else ENOUGH_KNOWN)


def get_known(line):
    """
    How many of the words are known, from 0 to 1
    """
    tokens, pieces = find_pieces(line)
    return sum(piece.end - piece.start for piece in pieces if piece.form) / len(tokens) if tokens else 0


def translate_line(line, language):
    """
    Translate a line word by word

    :param line: The line
    :param language: One of LANGUAGES
    :return: The translation, and how many of the words are known, from 0 to 1
    """
    tokens, pieces = find_pieces(line)
    if not pieces:
        return line, 0
    known = get_known(line)
    result, preposition, skipped = '', '', set()
    for index, piece in enumerate(pieces):
        if index:
            between = line[tokens[piece.start - 1].end():tokens[piece.start].start()]
            result += re.sub(r'[^,.;:!?…]', '', between)
        if index in skipped:
            continue
        if not piece.form:
            text = ' '.join(filter(None, [_write_preposition(preposition, language),
                                          line[tokens[piece.start].start():tokens[piece.end - 1].end()]]))
            preposition = ''
        else:
            text, preposition = _write(pieces, index, preposition, language, line, tokens, skipped)
        result += ' ' * bool(result and text) + text
    return result[:1].upper() + result[1:], known


def _write_preposition(preposition, language):
    """
    A preposition without an article
    """
    return _ENGLISH.get(preposition, preposition) if language == 'en' else preposition


def _is_beside(pieces, index, line, tokens):
    """
    Does the next piece belong to this one?
    """
    if index + 1 >= len(pieces) or not pieces[index + 1].form:
        return False
    after = pieces[index + 1]
    return not after.has_and and not after.has_that and not after.preposition and not re.search(
        '[,.;:!?]', line[tokens[pieces[index].end - 1].end():tokens[after.start].start()])


def _write(pieces, index, preposition, language, line, tokens, skipped):
    """
    Write a piece in another language

    :param pieces: All the pieces of the line
    :param index: Which one
    :param preposition: What the piece before it needs, like "di"
    :param skipped: The pieces which are already written, which can be changed
    :return: The text, and what the next one needs
    """
    piece, following = pieces[index], ''
    form, is_english = piece.form, language == 'en'
    text = form.texts[LANGUAGES.index(language)]
    before = [('and' if is_english else 'e')] if piece.has_and else []
    if before and re.match('(e|and) ', text):
        before = []
    preposition = piece.preposition or preposition
    after = pieces[index + 1] if _is_beside(pieces, index, line, tokens) else None
    if form.hebrew == 'כל' and after and after.is_name and (after.is_certain or after.form.is_plural):
        gender = 'a' if after.form.gender == 'f' else 'o'
        text = 'all' if is_english else 'tutt' + ({'o': 'i', 'a': 'e'}[gender] if after.form.is_plural else gender)
        following = 'art'
    if after and form.hebrew in _IS and (after.is_name or after.form.kind == 'a') and \
            text and not preposition:
        text = _IS[form.hebrew][LANGUAGES.index(language)]
    elif after and form.hebrew == 'מה' and after.form.kind == 'a':
        text = 'how' if is_english else 'quanto ' + ('sono' if after.form.is_plural else 'è')
    elif form.hebrew == 'אין' and index + 1 < len(pieces) and pieces[index + 1].preposition == 'come':
        text = 'there is none' if is_english else 'nessuno è'
    if form.kind == 'r':
        # The last word of it joins with the article
        *start, last = text.split()
        if preposition not in ('', 'art'):
            before.append(_write_preposition(preposition, language))
        if not is_english and last in _JOINED:
            return ' '.join(before + start), last
        return ' '.join(before + [text]), ''
    if piece.has_that:
        before.append('that' if is_english else 'che')
    if not piece.is_name:
        follows_name = index and pieces[index - 1].is_name or index and pieces[index - 1].form and \
            pieces[index - 1].form.kind == 'a'
        has_article = piece.has_article and form.kind == 'a' and not follows_name
        if piece.has_article and form.kind == 'w' and text and text.split()[0] not in (
                'questo', 'questa', 'questi', 'this', 'these', 'colui', 'he'):
            before.append('who' if is_english else 'che')
        if preposition == 'art':
            preposition = ''
        if text:
            before.append(_join_article(preposition, text, form, language) if has_article else ' '.join(
                filter(None, [_write_preposition(preposition, language), text])))
        # "Et" has no meaning, so what it needs is for the next one
        return ' '.join(before), following if text else preposition
    if after and after.form.hebrew == 'של' and form.owner is not None:
        # "His blood of the lamb"
        form = replace(form, owner=None)
        piece = replace(piece, form=form, has_article=True)
    has_article = piece.has_article or preposition == 'art' or bool(form.kind == 'p' and form.gender)
    if preposition == 'art':
        preposition = ''
    is_beside_name = bool(after) and after.is_name
    belongs = is_beside_name and after.form != form and form.hebrew != 'שלום' and not piece.is_certain and \
        _is_certain(pieces, index + 1, line, tokens)
    if belongs or is_beside_name and form.hebrew == 'אלהי':
        # "The name of the Lord"
        following = 'di'
        has_article = has_article or form.kind == 'n'
        text = text.removesuffix(' of')
    else:
        text = text.removesuffix(' of')
    if is_english:
        # "The great name"
        while after and after.form.kind == 'a' and form.kind == 'n':
            text = f'{after.form.texts[1]} {text}'
            index += 1
            skipped.add(index)
            after = pieces[index + 1] if _is_beside(pieces, index, line, tokens) else None
    if form.owner is not None:
        owner = OWNERS[language][form.owner]
        text = f'{owner if is_english else owner[(form.gender == "f") + 2 * form.is_plural]} {text}'
        has_article = not is_english and (not form.is_family or form.is_plural or form.owner == 5)
    if following and is_english:
        following = 'di'
    before.append(_join_article(preposition, text, form, language) if has_article else
                  ' '.join(filter(None, [_write_preposition(preposition, language), text])))
    return ' '.join(before), following


def _is_certain(pieces, index, line, tokens):
    """
    Is it a certain thing, also because of the one after it, like in "the throne of the king"?
    """
    piece = pieces[index]
    if piece.is_certain:
        return True
    return _is_beside(pieces, index, line, tokens) and pieces[index + 1].is_name and \
        pieces[index + 1].form != piece.form and \
        _is_certain(pieces, index + 1, line, tokens)


def _join_article(preposition, text, form, language):
    """
    Write a preposition and the article before a text
    """
    if language == 'en':
        return ' '.join(filter(None, [_write_preposition(preposition, language), 'the', text]))
    is_vowel = text[0].lower() in 'aeiouàèéìòù'
    is_hard = bool(re.match('(?i)s[^aeiou]|z|gn|ps|x|y', text))
    if form.gender == 'f':
        article = 'le' if form.is_plural else "l'" if is_vowel else 'la'
    elif form.is_plural:
        article = 'gli' if is_vowel or is_hard else 'i'
    else:
        article = "l'" if is_vowel else 'lo' if is_hard else 'il'
    if preposition in _JOINED:
        joined = _JOINED[preposition]
        article = joined if article == 'il' else joined[:-1] + 'i' if article == 'i' else \
            joined[:-1] + article if article == 'gli' else joined + article
    elif preposition:
        article = f'{preposition} {article}'
    return article + ('' if article.endswith("'") else ' ') + text


def _get_stems(text):
    """
    The words which tell something, without their endings
    """
    return {word[:max(4, len(word) - 3)] for word in re.findall(r'[^\W\d_]+', text.lower())
            if word not in _SMALL and len(word) > 2}


def _get_group(stem):
    """
    Everything which means the same
    """
    return {stem}.union(*(row for row in _SAME if any(stem.startswith(other) or other.startswith(stem)
                                                      for other in row)))


def get_score(line, translation, language):
    """
    How much of what is known about a line is in its translation?

    :param line: The line, or some lines
    :param translation: The translation
    :param language: Its language, one of LANGUAGES
    :return: From 0 to 1, or None if too little is known
    """
    tokens, pieces = find_pieces(line)
    words = [word for word in re.findall(r'[^\W\d_]+', translation.lower())]
    found, total = 0, 0
    for piece in pieces:
        stems = _get_stems(piece.form.texts[LANGUAGES.index(language)]) if piece.form else ()
        if not stems:
            continue
        total += len(stems)
        found += sum(any(word.startswith(other) for other in _get_group(stem) for word in words) for stem in stems)
    if total < 2 and len(tokens) > 3 or not total:
        return None
    if len(words) > len(tokens) * 4 + 6:
        # The same words again and again
        return 0
    return found / total
