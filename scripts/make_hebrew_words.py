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
Make the list of the Hebrew words with their sounds, openlp/core/lib/json/hebrew.txt.gz:

    python scripts/make_hebrew_words.py <folder> [<result>]

The folder has the books of the Westminster Leningrad Codex (public domain) as wlc/*.xml, in the edition of the Open
Scriptures Hebrew Bible (https://github.com/openscriptures/morphhb, CC BY 4.0), and the sections of the prayer book from
https://www.sefaria.org as sid/*.json. Of these only the versions with the licenses CC BY and public domain are used.
Only words and pairs of words are kept, not the texts.
"""
import gzip
import html
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path
from xml.etree import ElementTree

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))

from openlp.core.lib.hebrew import get_sound    # noqa: E402

NAMESPACE = '{http://www.bibletechnologies.net/2003/OSIS/namespace}'
# Vowels, dots and the marks of shin, but not the ones for singing
MARKS = '\u05b0-\u05bc\u05c1\u05c2\u05c7'
VOWELS = re.compile('[\u05b0-\u05bb]')
# The name of God is not spoken as it is written
NAMES = {'יהוה': ['adonay'], 'ליהוה': ['ladonay', 'leadonay'], 'ביהוה': ['badonay'], 'ויהוה': ['vadonay', 'veadonay'],
         'מיהוה': ['meadonay'], 'כיהוה': ['kadonay']}
# Here the vowel is an o
KOL = {'כל': 'kol', 'בכל': 'bexol', 'וכל': 'vexol', 'לכל': 'lexol', 'מכל': 'mikol', 'ובכל': 'uvexol', 'שכל': 'Sekol'}
# More than any word can have
ALWAYS = 99999


def get_word(text):
    """
    Remove everything but the letters and their vowels
    """
    return re.sub(f'[^\u05d0-\u05ea{MARKS}]', '', text)


def read_bible(folder):
    """
    Get the words of every verse
    """
    for path in sorted(folder.glob('*.xml')):
        for verse in ElementTree.parse(path).iter(NAMESPACE + 'verse'):
            yield [get_word(''.join(word.itertext())) for word in verse.iter(NAMESPACE + 'w')
                   if word.get('type') != 'x-ketiv']


def get_texts(value):
    """
    Get the texts out of lists in lists
    """
    if isinstance(value, str):
        yield value
    for part in value if isinstance(value, list) else []:
        yield from get_texts(part)


def read_prayers(folder):
    """
    Get the words of every sentence
    """
    for path in sorted(folder.glob('*.json')):
        for version in json.loads(path.read_text(encoding='utf-8')).get('versions') or []:
            if version.get('license') in ('CC-BY', 'Public Domain'):
                for text in get_texts(version.get('text')):
                    for part in re.split(r'[.:,;\n()]', re.sub(r'<[^>]+>', '', html.unescape(text))):
                        yield [get_word(word) for word in re.split(r'[\s\u05be-]+', part) if get_word(word)]


def main():
    """
    Count the words and write the list
    """
    folder = Path(sys.argv[1])
    target = Path(sys.argv[2]) if len(sys.argv) > 2 else ROOT / 'openlp' / 'core' / 'lib' / 'json' / 'hebrew.txt.gz'
    counts, sounds, pairs = Counter(), defaultdict(Counter), Counter()
    # There are fewer prayers, but they are what is sung
    for rows, weight in ((read_bible(folder / 'wlc'), 1), (read_prayers(folder / 'sid'), 4)):
        for row in rows:
            last_word = None
            for written in row:
                word = re.sub('[^\u05d0-\u05ea]', '', written)
                word = 'יהוה' if word == 'יי' else word
                if not word or word == 'ה' or len(word) > 12:
                    last_word = None
                    continue
                counts[word] += weight
                if VOWELS.search(written) and word not in NAMES:
                    sounds[word][get_sound(written)] += weight
                if last_word:
                    pairs[last_word, word] += weight
                last_word = word
    for word, names in NAMES.items():
        sounds[word] = Counter(names)
        counts[word] = max(counts[word], 50)
    for word, sound in KOL.items():
        sounds[word][sound] += ALWAYS
    for line in Path(__file__).with_name('hebrew_extra.txt').read_text(encoding='utf-8').splitlines():
        if line and not line.startswith('#'):
            word, count, *more = line.split()
            counts[word] = max(counts[word], int(count))
            sounds[word].update({sound: ALWAYS for sound in more})
    words = [word for word, _ in counts.most_common() if sounds[word]]
    numbers = {word: number for number, word in enumerate(words)}
    lines = ['# Hebrew words, how often they are used and how they sound. Made by scripts/make_hebrew_words.py from '
             'the Open Scriptures Hebrew Bible (https://github.com/openscriptures/morphhb, CC BY 4.0) and from the '
             'prayer book of https://www.sefaria.org (Metsudah, CC BY, and Daat, public domain)']
    for word in words:
        common = sounds[word].most_common(4)
        lines.append(' '.join([word, str(counts[word]), *(
            sound for sound, count in common if count >= 20 or count * 12 >= common[0][1])]))
    lines += [f'{numbers[first]} {numbers[second]} {count}' for (first, second), count in pairs.most_common()
              if count >= 4 and first in numbers and second in numbers]
    with target.open('wb') as file, gzip.GzipFile(filename='', fileobj=file, mode='wb', mtime=0) as archive:
        archive.write('\n'.join(lines).encode())
    print(f'{len(words)} words, {target.stat().st_size} bytes')


if __name__ == '__main__':
    main()
