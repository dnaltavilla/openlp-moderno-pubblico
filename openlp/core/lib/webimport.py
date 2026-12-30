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
The :mod:`~openlp.core.lib.webimport` module gets images and texts out of web pages, one at a time and only when the
user asks for it.
"""
import base64
import binascii
import hashlib
import logging
import re
from urllib.parse import unquote_to_bytes, urlparse

import requests
from PySide6 import QtCore, QtGui
from requests.adapters import HTTPAdapter
from urllib3.util import Retry

from openlp.core.common.path import create_paths
from openlp.core.threading import ThreadWorker

log = logging.getLogger(__name__)

MAX_IMAGE_SIZE = 40 * 1024 * 1024
MAX_IMAGE_PIXELS = 100_000_000
# Smaller images look blurred on a projector
LOW_RESOLUTION_WIDTH = 1000
IMAGE_EXTENSIONS = {'jpeg': 'jpg', 'jpg': 'jpg', 'png': 'png', 'webp': 'webp', 'gif': 'gif', 'bmp': 'bmp'}

# This script runs in a world of its own: the page cannot call OpenLP, nor change what is sent to it. The button only
# reacts to real clicks, as the page could simulate the other ones.
IMAGE_BUTTON_SCRIPT = '''
(() => {
  if (window.openlpReady || window.top !== window) { return; }
  window.openlpReady = true;
  const button = document.createElement('button');
  let image = null;
  let bridge = null;
  button.type = 'button';
  button.textContent = %(label)s;
  button.style.cssText = 'all:initial;position:fixed;z-index:2147483647;display:none;cursor:pointer;color:#fff;' +
    'background:#1a66c2;border:2px solid #fff;border-radius:10px;padding:7px 12px;font:600 14px system-ui,sans-serif;' +
    'box-shadow:0 2px 8px #0008';
  const hide = () => { button.style.display = 'none'; };
  const getSources = () => {
    const sources = [];
    const link = image.closest('a[href]');
    if (link) {
      try {
        const original = new URL(link.href).searchParams.get('imgurl');
        if (original) { sources.push(original); }
      } catch (error) { /* Not an address */ }
    }
    const sizes = (image.srcset || '').split(/,\\s+/).map(entry => entry.trim().split(/\\s+/))
      .filter(entry => entry[0]).sort((a, b) => parseFloat(b[1] || '1') - parseFloat(a[1] || '1'));
    if (sizes.length) { sources.push(new URL(sizes[0][0], document.baseURI).href); }
    if (image.currentSrc || image.src) { sources.push(image.currentSrc || image.src); }
    return [...new Set(sources)];
  };
  document.addEventListener('mousemove', event => {
    if (event.target === button) { return; }
    const found = document.elementsFromPoint(event.clientX, event.clientY)
      .find(element => element.tagName === 'IMG' && element.clientWidth >= 90 && element.clientHeight >= 60);
    if (!found) { hide(); return; }
    image = found;
    const box = found.getBoundingClientRect();
    if (!button.isConnected) { document.documentElement.append(button); }
    button.style.display = 'block';
    button.style.left = Math.max(4, box.left + 6) + 'px';
    button.style.top = Math.max(4, box.top + 6) + 'px';
  }, {capture: true, passive: true});
  window.addEventListener('scroll', hide, {capture: true, passive: true});
  for (const name of ['mousedown', 'mouseup', 'pointerdown', 'pointerup', 'click']) {
    button.addEventListener(name, event => {
      event.stopImmediatePropagation();
      event.preventDefault();
      if (name === 'click' && event.isTrusted && bridge && image) {
        bridge.import_image(JSON.stringify(getSources()), image.alt || document.title);
        hide();
      }
    }, true);
  }
  new QWebChannel(qt.webChannelTransport, channel => { bridge = channel.objects.openlp; });
})();
'''

# Get the selected text, or on innari.it the words of the song which is open. There the notes for the musicians
# are left out, and the chords and the headings are written in braces, so that they can be told from the words.
TEXT_SCRIPT = '''
(() => {
  const isInnari = /(^|\\.)innari\\.it$/.test(location.hostname);
  const selection = window.getSelection();
  let content = null;
  let isSelection = false;
  if (selection && !selection.isCollapsed && selection.toString().trim()) {
    content = document.createElement('div');
    for (let index = 0; index < selection.rangeCount; index++) {
      content.append(selection.getRangeAt(index).cloneContents());
    }
    isSelection = true;
  } else if (isInnari && document.querySelector('#testo')) {
    content = document.querySelector('#testo').cloneNode(true);
  }
  if (!content) { return JSON.stringify({text: '', title: ''}); }
  if (isInnari) {
    content.querySelectorAll('.nDIVp, .nDIVf, span.ts, span.space').forEach(element => element.remove());
    content.querySelectorAll('span.noc').forEach(element => element.replaceWith(' '));
    content.querySelectorAll('span.fd').forEach(bass => { bass.textContent = '/' + bass.textContent; });
    content.querySelectorAll('span.c').forEach(chord => chord.replaceWith('{' + chord.textContent.trim() + '}'));
    content.querySelectorAll('p.par, p.parSoloTesto').forEach(heading => {
      const name = heading.textContent.trim().replace(/:$/, '');
      heading.textContent = name.includes(':') || !name ? '' : '{t ' + name + '}';
    });
  }
  content.querySelectorAll('script, style, noscript, template, button').forEach(element => element.remove());
  const BLOCKS = /^(P|DIV|LI|TR|H[1-6]|SECTION|ARTICLE|BLOCKQUOTE|PRE|UL|OL|TABLE|DT|DD)$/;
  let text = '';
  const newLine = () => { if (text && !text.endsWith('\\n')) { text += '\\n'; } };
  const walk = node => {
    if (node.nodeType === Node.TEXT_NODE) {
      const isPlain = node.parentElement && node.parentElement.closest('pre');
      const words = isPlain ? node.data : node.data.replace(/\\s+/g, ' ');
      // The spaces between two paragraphs in the source of the page are not part of the text
      text += !isPlain && (!text || text.endsWith('\\n')) ? words.trimStart() : words;
    } else if (node.nodeType === Node.ELEMENT_NODE) {
      if (node.tagName === 'BR') { text += '\\n'; return; }
      const isBlock = BLOCKS.test(node.tagName);
      if (isBlock) { newLine(); }
      const before = text;
      node.childNodes.forEach(walk);
      // A paragraph with only a line break or a space is an empty line, while one without anything takes no space
      if (node.tagName === 'P' && node.childNodes.length && !node.textContent.trim() &&
          (node.querySelector('br') || node.textContent.includes('\\u00a0'))) { text = before + '\\n'; }
      if (isBlock) { newLine(); }
    }
  };
  walk(content);
  const title = isInnari && document.querySelector('#testo') ? document.title.split('|')[0].trim() : '';
  return JSON.stringify({text: text.trim(), title: title, selected: isSelection});
})()
'''


class WebImportError(Exception):
    """
    The image cannot be imported. The reason is a code: "address", "network", "size" or "format".
    """
    def __init__(self, reason):
        super().__init__(reason)
        self.reason = reason


def _decode_data_url(url):
    """
    Get the content of an address which contains the image itself
    """
    header, _, content = url.partition(',')
    try:
        data = base64.b64decode(unquote_to_bytes(content)) if header.endswith(';base64') else unquote_to_bytes(content)
    except (binascii.Error, ValueError) as error:
        raise WebImportError('format') from error
    if len(data) > MAX_IMAGE_SIZE:
        raise WebImportError('size')
    return data


def _download(url, headers, tries=2):
    """
    Download an image, giving up as soon as it is too large

    :param url: The address
    :param headers: The headers of the request
    :param tries: How often to try when the connection is dropped in the middle of the image
    """
    session = requests.Session()
    # Connections are often dropped once by busy sites and by the web filters of antivirus programs
    adapter = HTTPAdapter(max_retries=Retry(total=4, status=0, backoff_factor=0.1))
    session.mount('http://', adapter)
    session.mount('https://', adapter)
    try:
        with session, session.get(url, headers=headers, timeout=(5, 15), stream=True) as response:
            response.raise_for_status()
            data = bytearray()
            for chunk in response.iter_content(65536):
                data += chunk
                if len(data) > MAX_IMAGE_SIZE:
                    raise WebImportError('size')
            return bytes(data)
    except requests.exceptions.ChunkedEncodingError as error:
        if tries > 1:
            return _download(url, headers, tries - 1)
        raise WebImportError('network') from error
    except requests.RequestException as error:
        log.info('Could not download an image: %s', type(error).__name__)
        raise WebImportError('network') from error


def _check_image(data):
    """
    Check that the data really is an image which can be shown

    :return: A tuple with the file extension and the width
    """
    byte_array = QtCore.QByteArray(data)
    buffer = QtCore.QBuffer(byte_array)
    buffer.open(QtCore.QIODevice.OpenModeFlag.ReadOnly)
    reader = QtGui.QImageReader(buffer)
    extension = IMAGE_EXTENSIONS.get(bytes(reader.format()).decode())
    size = reader.size()
    if not extension or not size.isValid():
        raise WebImportError('format')
    if size.width() * size.height() > MAX_IMAGE_PIXELS:
        raise WebImportError('size')
    if reader.read().isNull():
        raise WebImportError('format')
    return extension, size.width()


def save_web_image(urls, name, folder, page_url='', user_agent=''):
    """
    Save an image of a web page.

    :param urls: The addresses of the same image, starting from the best one. The first one that works is used.
    :param name: A description of the image, for the name of the file
    :param folder: The folder where the image is saved
    :param page_url: The page of the image, as some sites only give their images to their own pages
    :param user_agent: The user agent of the browser
    :raises WebImportError: No address gave an image
    :return: A tuple with the path and the width of the image
    """
    page = urlparse(page_url)
    headers = {'Accept': 'image/*'}
    if page.scheme in ('http', 'https'):
        headers['Referer'] = f'{page.scheme}://{page.netloc}/'
    if user_agent:
        headers['User-Agent'] = user_agent
    last_error = WebImportError('address')
    for url in urls:
        try:
            if url.startswith('data:image/'):
                data = _decode_data_url(url)
            elif urlparse(url).scheme in ('http', 'https'):
                data = _download(url, headers)
            else:
                continue
            extension, width = _check_image(data)
        except WebImportError as error:
            last_error = error
            continue
        except ValueError:
            # Not an address at all
            continue
        clean_name = re.sub(r'[^\w-]+', ' ', name).strip()[:50].strip() or 'image'
        path = folder / f'{clean_name} {hashlib.sha256(data).hexdigest()[:10]}.{extension}'
        create_paths(folder)
        path.write_bytes(data)
        return path, width
    raise last_error


class WebImageWorker(ThreadWorker):
    """
    Saves an image without blocking the user interface
    """
    finished = QtCore.Signal(str, int)
    failed = QtCore.Signal(str)

    def __init__(self, *args):
        """
        :param args: The parameters of :func:`save_web_image`
        """
        super().__init__()
        self.args = args

    def start(self):
        """
        Save the image
        """
        try:
            path, width = save_web_image(*self.args)
            self.finished.emit(str(path), width)
        except WebImportError as error:
            self.failed.emit(error.reason)
        except OSError:
            log.exception('Could not save an image')
            self.failed.emit('disk')
        self.quit.emit()
