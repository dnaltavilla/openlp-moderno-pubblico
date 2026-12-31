# -*- coding: utf-8 -*-
"""
Make the Italian samples of the first time wizard. The texts are in the public domain:

* The Bibles are the "Riveduta" of 1927 and the "Diodati" (edition of 1885), from https://ebible.org.
* The hymns are from "Inni Cristiani", American Tract Society, New York 1913, except "Tu scendi dalle stelle", which is
  by Alfonso Maria de' Liguori (1754).

Usage: make_italian_samples.py <folder with ita1927_vpl.zip and ita1885_vpl.zip>
"""
import hashlib
import json
import lzma
import re
import sqlite3
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
SAMPLES = ROOT / 'openlp' / 'core' / 'ui' / 'samples'
BOOKS = [('GEN', 'Genesi'), ('EXO', 'Esodo'), ('LEV', 'Levitico'), ('NUM', 'Numeri'), ('DEU', 'Deuteronomio'),
         ('JOS', 'Giosuè'), ('JDG', 'Giudici'), ('RUT', 'Rut'), ('1SA', '1 Samuele'), ('2SA', '2 Samuele'),
         ('1KI', '1 Re'), ('2KI', '2 Re'), ('1CH', '1 Cronache'), ('2CH', '2 Cronache'), ('EZR', 'Esdra'),
         ('NEH', 'Neemia'), ('EST', 'Ester'), ('JOB', 'Giobbe'), ('PSA', 'Salmi'), ('PRO', 'Proverbi'),
         ('ECC', 'Ecclesiaste'), ('SOL', 'Cantico dei Cantici'), ('ISA', 'Isaia'), ('JER', 'Geremia'),
         ('LAM', 'Lamentazioni'), ('EZE', 'Ezechiele'), ('DAN', 'Daniele'), ('HOS', 'Osea'), ('JOE', 'Gioele'),
         ('AMO', 'Amos'), ('OBA', 'Abdia'), ('JON', 'Giona'), ('MIC', 'Michea'), ('NAH', 'Naum'), ('HAB', 'Abacuc'),
         ('ZEP', 'Sofonia'), ('HAG', 'Aggeo'), ('ZEC', 'Zaccaria'), ('MAL', 'Malachia'), ('MAT', 'Matteo'),
         ('MAR', 'Marco'), ('LUK', 'Luca'), ('JOH', 'Giovanni'), ('ACT', 'Atti'), ('ROM', 'Romani'),
         ('1CO', '1 Corinzi'), ('2CO', '2 Corinzi'), ('GAL', 'Galati'), ('EPH', 'Efesini'), ('PHI', 'Filippesi'),
         ('COL', 'Colossesi'), ('1TH', '1 Tessalonicesi'), ('2TH', '2 Tessalonicesi'), ('1TI', '1 Timoteo'),
         ('2TI', '2 Timoteo'), ('TIT', 'Tito'), ('PHM', 'Filemone'), ('HEB', 'Ebrei'), ('JAM', 'Giacomo'),
         ('1PE', '1 Pietro'), ('2PE', '2 Pietro'), ('1JO', '1 Giovanni'), ('2JO', '2 Giovanni'),
         ('3JO', '3 Giovanni'), ('JUD', 'Giuda'), ('REV', 'Apocalisse')]
# The names of the files on eBible.org are not all the usual ones
ALIASES = {'SNG': 'SOL', 'EZK': 'EZE', 'JOL': 'JOE', 'NAM': 'NAH', 'MRK': 'MAR', 'JHN': 'JOH', 'PHP': 'PHI',
           'JAS': 'JAM', '1JN': '1JO', '2JN': '2JO', '3JN': '3JO'}
BIBLES = [('ita1927', 'Riveduta 1927', 'Riveduta_1927.sqlite'), ('ita1885', 'Diodati 1885', 'Diodati_1885.sqlite')]


def make_bible(source, name, path):
    """
    Make the database of a Bible
    """
    with zipfile.ZipFile(next(source.parent.glob(f'{source.name}*.zip'))) as archive:
        lines = archive.read(f'{source.name}_vpl.txt').decode('utf-8-sig').splitlines()
    verses = {}
    for line in lines:
        match = re.match(r'(\w{3}) (\d+):(\d+)\s*(.*)', line)
        if match:
            code, chapter, verse, text = match.groups()
            verses.setdefault(ALIASES.get(code, code), []).append((int(chapter), int(verse), text.strip()))
    assert set(verses) == {code for code, _ in BOOKS}, set(verses) ^ {code for code, _ in BOOKS}
    from openlp.core.common.i18n import get_language
    database = sqlite3.connect(path)
    database.executescript('''
        CREATE TABLE metadata (key VARCHAR(255) NOT NULL PRIMARY KEY, value VARCHAR(255));
        CREATE TABLE book (id INTEGER NOT NULL PRIMARY KEY, book_reference_id INTEGER, testament_reference_id INTEGER,
                           name VARCHAR(50));
        CREATE TABLE verse (id INTEGER NOT NULL PRIMARY KEY, book_id INTEGER REFERENCES book (id), chapter INTEGER,
                            verse INTEGER, text TEXT);''')
    # Version 2 is the current one of the databases of the Bibles
    database.executemany('INSERT INTO metadata VALUES (?, ?)', [
        ('version', '2'), ('name', name), ('copyright', 'Pubblico dominio'), ('permissions', 'Pubblico dominio'),
        ('language_id', str(get_language('it').id))])
    for number, (code, book) in enumerate(BOOKS, 1):
        database.execute('INSERT INTO book VALUES (?, ?, ?, ?)', (number, number, 1 if number < 40 else 2, book))
        database.executemany('INSERT INTO verse (book_id, chapter, verse, text) VALUES (?, ?, ?, ?)',
                             [(number, *verse) for verse in verses[code] if verse[2]])
    # An index of the text would only double the size
    for column in ('book_id', 'chapter', 'verse'):
        database.execute(f'CREATE INDEX ix_verse_{column} ON verse ({column})')
    database.execute('CREATE INDEX ix_book_name ON book (name)')
    database.commit()
    database.execute('VACUUM')
    database.close()


def make_songs(path):
    """
    Make the database with the songs
    """
    from openlp.core.db.manager import DBManager
    from openlp.plugins.songs.lib.db import init_schema
    from openlp.plugins.songs.lib.songstore import save_song
    manager = DBManager('songs', init_schema, db_file_path=path)
    text = (ROOT / 'scripts' / 'italian_songs.txt').read_text('utf-8')
    for block in text.split('\n=== ')[1:]:
        title, _, words = block.partition('\n')
        title, _, author = title.partition(' | ')
        verses = []
        for part in re.split(r'\n\s*\n', words.strip()):
            tag, _, lines = part.partition('\n')
            verses.append({'type': tag[0], 'number': tag[1:], 'text': lines})
        numbers = [verse['type'] + verse['number'] for verse in verses]
        order = ' '.join(number if number == 'c1' else f'{number} c1' for number in numbers if number != 'c1') \
            if 'c1' in numbers else ''
        save_song(manager, {'title': title, 'authors': [author or 'Inni Cristiani, 1913'], 'verses': verses,
                            'copyright': 'Pubblico dominio', 'verse_order': order})
    manager.session.close()
    manager.session.get_bind().dispose()
    database = sqlite3.connect(path)
    database.execute('VACUUM')
    database.close()


def main(source):
    """
    Make all the samples
    """
    from openlp.core.common.registry import Registry
    from openlp.core.common.settings import Settings
    Registry.create()
    Registry().register('settings', Settings())
    SAMPLES.mkdir(exist_ok=True)
    index = {}
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        for code, name, file_name in BIBLES:
            make_bible(source / code, name, Path(folder) / file_name)
        make_songs(Path(folder) / 'songs_it.sqlite')
        for file_name in [bible[2] for bible in BIBLES] + ['songs_it.sqlite']:
            data = (Path(folder) / file_name).read_bytes()
            (SAMPLES / f'{file_name}.xz').write_bytes(lzma.compress(data, preset=9 | lzma.PRESET_EXTREME))
            index[file_name] = hashlib.sha256(data).hexdigest()
    (SAMPLES / 'index.json').write_text(json.dumps({
        'songs': [{'language': 'it', 'title': 'Italiano', 'file_name': 'songs_it.sqlite',
                   'sha256': index['songs_it.sqlite']}],
        'bibles': [{'language': 'it', 'title': 'Italiano', 'translations': [
            {'title': name, 'file_name': file_name, 'sha256': index[file_name]} for _, name, file_name in BIBLES]}]
    }, indent=2) + '\n', 'utf-8')


if __name__ == '__main__':
    main(Path(sys.argv[1]))
