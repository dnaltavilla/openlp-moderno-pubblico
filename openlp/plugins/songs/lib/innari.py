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
The :mod:`~openlp.plugins.songs.lib.innari` module finds and reads the songs of https://innari.it, a site with songs in
Italian. It is only offered when OpenLP is in Italian.

The site does not allow to copy whole collections without a permission. For this reason the user has to confirm it.
Collections are read by the :mod:`~openlp.plugins.songs.lib.innarisite` module, as the browser of OpenLP has the login
which some of them need.
"""
import html
import json
import logging
import re
import time
from functools import lru_cache
from threading import Lock
from urllib.parse import parse_qs, urlparse

import requests
from openlp.core.common.httputils import get_proxy_settings
from openlp.core.common.i18n import LanguageManager
from openlp.plugins.songs.lib.textstructure import parse_text

log = logging.getLogger(__name__)

BASE_URL = 'https://innari.it/innari/'
SEARCH_URL = BASE_URL + 'chordsSearch2026.asp'
TERMS_URL = BASE_URL + 'termini.htm'
MAX_SIZE = 8 * 1024 * 1024
# The time between two requests, in seconds
REQUEST_INTERVAL = 0.5

# Some songs have more chords in the same braces, as in {SOL RE/FA#} or {LAmSOL}, or a note about how it is played
GROUP = re.compile(r'\{([^{}\n]*)\}')
CHORD = re.compile(r'(?:DO|RE|MI|FA|SOL|LA|SI)[#b]?(?:maj|min|dim|aug|sus|add|m|[+°\d-]|\([\d#b+/-]*\))*'
                   r'(?:/(?:DO|RE|MI|FA|SOL|LA|SI)[#b]?)?', re.IGNORECASE)
BETWEEN_CHORDS = re.compile(r'(?:[\s|,.]|\(\d*\s*x\s*\d*\))*', re.IGNORECASE)
SOURCE = re.compile(r'<textarea id="sorgente"[^>]*>(.*?)</textarea>', re.DOTALL)
TITLE = re.compile(r'<title>(.*?)</title>', re.DOTALL)
DETAIL = re.compile(r'SongDetailRow"><span>(.*?)</span>\s*<strong[^>]*>(.*?)</strong>', re.DOTALL)
AUTHOR_LABELS = ('autore', 'autori', 'testo', 'compositore', 'compositori', 'musica', 'testo e musica')
TRANSLATOR_LABELS = ('traduzione', 'traduttore', 'traduttori', 'adattamento')
COPYRIGHT_LABELS = ('copyright', 'editore', 'diritti')
# These are about the page and not about the song
IGNORED_LABELS = ('visualizzazioni totali', 'data inserimento', 'data modifica', 'ultima modifica')

_lock = Lock()
_last_request = 0


class InnariError(Exception):
    """
    Something did not work. The reason is a code: "network", "not-found", "not-allowed" or "format".
    """
    def __init__(self, reason):
        super().__init__(reason)
        self.reason = reason


def is_offered():
    """
    The songs are in Italian, so it would only be in the way for everybody else
    """
    return LanguageManager.get_language().lower().startswith('it')


def _fetch(url, parameters):
    """
    Read a page of the site, but not too many in a short time

    :param url: The address, which is always one of this module
    :param parameters: The parameters of the request
    :return: The response
    """
    global _last_request
    with _lock:
        time.sleep(max(0.0, _last_request + REQUEST_INTERVAL - time.monotonic()))
        try:
            with requests.get(url, params=parameters, headers={'User-Agent': 'OpenLP'}, proxies=get_proxy_settings(),
                              timeout=(6, 20), stream=True, allow_redirects=False) as response:
                response.raise_for_status()
                data = bytearray()
                for chunk in response.iter_content(65536):
                    data += chunk
                    if len(data) > MAX_SIZE:
                        raise InnariError('format')
                if response.status_code != 200:
                    raise InnariError('not-found')
                return bytes(data)
        except requests.HTTPError as error:
            raise InnariError('not-found' if error.response.status_code in (404, 410) else 'network') from error
        except requests.RequestException as error:
            log.info('Innari.it does not answer: %s', type(error).__name__)
            raise InnariError('network') from error
        finally:
            _last_request = time.monotonic()


def _fetch_list(name, parameters):
    """
    Read a list of the site

    :param name: The name of the list in the answer
    :param parameters: The parameters of the request
    """
    data = _fetch(SEARCH_URL, parameters)
    try:
        # A line break inside of a text is accepted
        entries = json.loads(data.decode('utf-8', 'replace'), strict=False)[name]
        return [entry for entry in entries if isinstance(entry, dict)]
    except (KeyError, TypeError, ValueError) as error:
        raise InnariError('format') from error


def _to_text(value):
    """
    Get the text of a piece of HTML in one line
    """
    return ' '.join(html.unescape(re.sub(r'<[^>]+>', ' ', str(value or ''))).split())


def _to_song(entry):
    """
    Convert a song in a list of the site

    :return: A dictionary
    """
    tempo, speed = _to_text(entry.get('tempo')), _to_text(entry.get('bpm'))
    return {'id': int(entry['iddoc']), 'title': _to_text(entry.get('titolo')), 'author': _to_text(entry.get('autore')),
            'songbook': _to_text(entry.get('innario')), 'number': _to_text(entry.get('numero')),
            'key': _to_text(entry.get('chiave')), 'tempo': tempo, 'bpm': '' if speed == '0' else speed,
            'line': _to_text(str(entry.get('primoVerso') or '').split('\n')[0])}


def _to_songs(entries):
    """
    Convert a list of songs of the site, leaving out what is not a song
    """
    songs = []
    for entry in entries:
        try:
            songs.append(_to_song(entry))
        except (KeyError, TypeError, ValueError):
            log.warning('A song of Innari.it has no number')
    return songs


def get_song_id(address):
    """
    Get the number of a song from its address

    :param address: What the user has written
    :return: The number, or None if this is not the address of a song of the site
    """
    address = address.strip()
    if not re.match(r'https?://', address, re.IGNORECASE):
        address = f'https://{address}'
    try:
        parts = urlparse(address)
        if parts.hostname not in ('innari.it', 'www.innari.it'):
            return None
    except ValueError:
        return None
    number = parse_qs(parts.query).get('iddoc', [parts.query])[0]
    return int(number) if re.fullmatch(r'[0-9]{1,9}', number) else None


@lru_cache(maxsize=20000)
def get_linked_song_id(comments):
    """
    Find out which song of Innari.it a song was made from

    :param comments: The comments of the song, where the import writes its address
    :return: The number of the song there, or None
    """
    for address in re.findall(r'https?://\S+', comments or ''):
        song_id = get_song_id(address)
        if song_id is not None:
            return song_id
    return None


def search(text):
    """
    Search the songs by title, number, author or words, also inside of their texts

    :param text: The words
    :return: A list of songs, without their texts. The ones with the words in the title are the first ones.
    """
    songs = _to_songs(_fetch_list('results', {'q': text[:200], 'words': '1', 'body': '1', 'innari': ''}))
    words = text.lower().split()
    return sorted(songs, key=lambda song: not all(word in song['title'].lower() for word in words))


def _read_json(text):
    """
    Read an answer of the site

    :param text: The JSON, in which a line break inside of a text is accepted
    """
    try:
        data = json.loads(text, strict=False)
    except (TypeError, ValueError) as error:
        raise InnariError('format') from error
    if not isinstance(data, dict):
        raise InnariError('format')
    return data


def _get_entries(data, name):
    """
    Get a list which is part of an answer
    """
    if not isinstance(data.get(name), list):
        raise InnariError('format')
    return [entry for entry in data[name] if isinstance(entry, dict)]


def read_collections(text):
    """
    Read the list of the collections. Who has logged in also gets those of the own groups.

    :param text: The answer of the site
    :return: A list of dictionaries with id, name and count
    """
    collections = []
    for entry in _get_entries(_read_json(text), 'innari'):
        count = _to_text(entry.get('numeroBrani'))
        collections.append({'id': _to_text(entry.get('id')), 'name': _to_text(entry.get('nome'))[:128],
                            'count': int(count) if re.fullmatch('[0-9]{1,9}', count) else 0})
    return [collection for collection in collections if collection['id'] and collection['name']]


def read_collection(text):
    """
    Read a whole collection

    :param text: The answer of the site
    :return: A list of songs with their source, for :func:`make_song`
    """
    data = _read_json(text)
    if data.get('ok') is not True:
        raise InnariError('not-allowed')
    songs = []
    for entry in _get_entries(data, 'songs'):
        try:
            songs.append({**_to_song({**entry, 'iddoc': entry['id'], 'chiave': entry.get('chiaveLabel')}),
                          'text': str(entry.get('testo') or '')})
        except (KeyError, TypeError, ValueError):
            log.warning('A song of Innari.it has no number')
    return songs


def make_song(entry, keep_chords=True, notation='english'):
    """
    Make a song of what is in a collection

    :param entry: The song, as :func:`read_collection` returns it
    :param keep_chords: Keep the chords
    :param notation: The notation of the chords in OpenLP
    :return: A dictionary for the songstore module
    """
    song = _parse_source(entry['text'], keep_chords, notation)
    authors = [name.strip() for name in entry['author'].split(';')]
    return {**song, 'title': entry['title'][:255], 'authors': [name for name in dict.fromkeys(authors) if name],
            'comments': _get_comments([], entry, entry['id']),
            'songbook': {'name': entry['songbook'], 'number': entry['number']}}


def _separate_chords(match):
    """
    Give every chord its own braces, and leave out what is nobody's words

    :param match: A match of GROUP
    """
    content = match[1].strip()
    chords = CHORD.findall(content)
    if not content or re.match(r't(?:\s|[A-Z][a-z]|:)', content):
        return ''
    if len(chords) > 1 and BETWEEN_CHORDS.fullmatch(CHORD.sub('', content)):
        return ''.join(f'{{{chord}}}' for chord in chords)
    return match[0]


def _parse_source(source, keep_chords, notation):
    """
    Read the text of a song

    :return: The verses and their order
    """
    parsed = parse_text(GROUP.sub(_separate_chords, html.unescape(source)), keep_chords=keep_chords, notation=notation)
    if not parsed.sections:
        raise InnariError('format')
    # A brace which is left has lost the other one, and OpenLP would take it for a formatting tag
    return {'authors': parsed.authors, 'verse_order': parsed.verse_order if len(parsed.verse_order) <= 128 else '',
            'verses': [{'type': section.type, 'number': str(section.number), 'text': re.sub('[{}]', '', section.text)}
                       for section in parsed.sections]}


def _get_comments(notes, details, song_id):
    """
    Get the comments of a song. The address in them tells later where it comes from.
    """
    names = (('Tonalità', 'key'), ('Tempo', 'tempo'), ('BPM', 'bpm'))
    return '\n'.join([*notes, *(f'{label}: {details[name]}' for label, name in names if details.get(name)),
                      f'{BASE_URL}?iddoc={song_id}'])


def read_details(page):
    """
    Read what the page of a song tells about it

    :param page: The HTML of the page, or only the rows with the details
    :return: A dictionary with the lists authors, translators, rights and notes
    """
    details = {'authors': [], 'translators': [], 'rights': [], 'notes': []}
    for label, value in DETAIL.findall(page):
        label, value = _to_text(label), _to_text(value)
        if not value or label.lower() in IGNORED_LABELS:
            continue
        names = [name.strip() for name in value.split(';') if name.strip()]
        if label.lower() in AUTHOR_LABELS:
            details['authors'] += names
        elif label.lower() in TRANSLATOR_LABELS:
            details['translators'] += names
        elif label.lower() in COPYRIGHT_LABELS:
            details['rights'].append(value)
        else:
            details['notes'].append(f'{label}: {value}')
    return {name: list(dict.fromkeys(values)) for name, values in details.items()}


def parse_page(page, keep_chords=True, notation='english'):
    """
    Read the page of a song

    :param page: The HTML of the page
    :param keep_chords: Keep the chords
    :param notation: The notation of the chords in OpenLP
    :return: A dictionary for the songstore module
    """
    source, title = SOURCE.search(page), TITLE.search(page)
    if not source or not title:
        raise InnariError('not-found')
    song = _parse_source(source.group(1), keep_chords, notation)
    # The title is followed by the name of the collection and by the name of the site
    title, *rest = _to_text(title.group(1)).rsplit(' | ', 2)
    details = read_details(page)
    return {**song, 'title': title[:255], 'authors': details['authors'] or song['authors'],
            'translators': details['translators'], 'copyright': ', '.join(details['rights'])[:255],
            'comments': '\n'.join(details['notes']),
            'songbook': {'name': rest[0] if len(rest) == 2 else '', 'number': ''}}


def get_song(song_id, details=None, keep_chords=True, notation='english'):
    """
    Get a song with everything the site knows about it

    :param song_id: The number of the song on the site
    :param details: The song in a list of the site, which has the number, the key and the speed
    :param keep_chords: Keep the chords
    :param notation: The notation of the chords in OpenLP
    :return: A dictionary for the songstore module
    """
    page = _fetch(BASE_URL, {'iddoc': str(song_id)}).decode('cp1252', 'replace')
    song = parse_page(page, keep_chords, notation)
    if details is None:
        # Only the lists have the number in the collection and the key
        try:
            details = next((entry for entry in search(song['title']) if entry['id'] == song_id), {})
        except InnariError:
            details = {}
    song['title'] = details.get('title') or song['title']
    if details.get('songbook'):
        song['songbook'] = {'name': details['songbook'], 'number': details['number']}
    song['comments'] = _get_comments([song['comments']] if song['comments'] else [], details, song_id)
    return song
