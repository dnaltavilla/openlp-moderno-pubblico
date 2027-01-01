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
The :mod:`~openlp.core.lib.screenshare` module receives the requests of the computers which want to show their screen.

A browser only shares its screen with a page which arrives over HTTPS, so there is a small server of its own with its
own certificate. It only runs while the user wants it. It passes on the two messages which connect the browsers: the
video goes directly from one computer to the other, without any server outside of the local network.
"""
import datetime
import hashlib
import hmac
import http.server
import ipaddress
import json
import logging
import re
import secrets
import socket
import ssl
import threading
import time
from pathlib import Path

from PySide6 import QtCore

from openlp.core.common import get_network_interfaces
from openlp.core.common.applocation import AppLocation
from openlp.core.common.path import create_paths
from openlp.core.lib.videostream import VideoStream

log = logging.getLogger(__name__)

PAGE_PATH = Path(__file__).parent.parent / 'api' / 'pages' / 'screen-share.html'
DEFAULT_PORT = 4318
# How long the other computer has to receive the end of an answer, in seconds
CLOSE_TIME = 2
TEXTS_TAG = b'<script src="/openlp-texts.js"></script>'
MAX_BODY = 256 * 1024
MAX_WAITING = 5
# How many wrong codes are allowed in a minute, from everybody together
MAX_ERRORS = 10
# How long a ticket can be used, in seconds
TICKET_TIME = 300
# A page which does not ask for its state for this time was closed, in seconds
TIMEOUT = 15
# A device which has closed its video and does not ask any more was switched off, or its app was ended. In seconds.
ENDED_TIME = 3
# After how long the audience does not see the last picture of a device any more when this tells nothing, in seconds
SILENT_TIME = 6
# How long a device can come back after OpenLP was closed, in seconds
RESUME_TIME = 12 * 3600
MAX_RESUME_KEYS = 20
# What can be sent. A video goes through a stream of its own, and everything else through WebRTC.
KINDS = ('video', 'slides', 'audio')


def get_addresses():
    """
    Get the addresses of this computer in the local network
    """
    return [interface['ip'] for interface in get_network_interfaces().values()
            if not interface['ip'].startswith('127.')]


def is_local_address(address):
    """
    Check that somebody is in the local network
    """
    try:
        address = ipaddress.ip_address(address.split('%')[0])
    except ValueError:
        return False
    address = getattr(address, 'ipv4_mapped', None) or address
    return address.is_private or address.is_loopback or address.is_link_local


def get_certificate(addresses):
    """
    Get the certificate of this computer, which is created again when the addresses change or before it expires

    :param addresses: The addresses which the other computers use
    :return: The path of the file with the certificate and its key, and the fingerprint
    """
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec

    folder = AppLocation.get_data_path() / 'screenshare'
    path = folder / 'certificate.pem'
    now = datetime.datetime.now(datetime.timezone.utc)
    names = {str(ipaddress.ip_address(address)) for address in [*addresses, '127.0.0.1']}
    try:
        certificate = x509.load_pem_x509_certificate(path.read_bytes())
        known = certificate.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
        if names <= {str(address) for address in known.get_values_for_type(x509.IPAddress)} and \
                certificate.not_valid_after_utc - now > datetime.timedelta(days=7):
            return path, certificate.fingerprint(hashes.SHA256()).hex(':').upper()
    except (OSError, ValueError, x509.ExtensionNotFound):
        # There is none, or it is damaged
        pass
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, 'OpenLP')])
    certificate = x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key()) \
        .serial_number(x509.random_serial_number()).not_valid_before(now - datetime.timedelta(days=1)) \
        .not_valid_after(now + datetime.timedelta(days=365)) \
        .add_extension(x509.SubjectAlternativeName(
            [x509.IPAddress(ipaddress.ip_address(address)) for address in sorted(names)] +
            [x509.DNSName('localhost')]), critical=False) \
        .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True) \
        .sign(key, hashes.SHA256())
    create_paths(folder)
    path.touch(mode=0o600)
    path.write_bytes(
        key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                          serialization.NoEncryption()) + certificate.public_bytes(serialization.Encoding.PEM))
    return path, certificate.fingerprint(hashes.SHA256()).hex(':').upper()


def use_real_addresses(sdp, addresses):
    """
    Browsers hide the addresses behind names which other computers often cannot find

    :param sdp: The answer of this computer
    :param addresses: The addresses of this computer
    :return: The answer with the real addresses
    """
    lines = []
    for line in sdp.splitlines():
        if re.match(r'a=candidate:\S+ \d+ \S+ \d+ \S+\.local ', line):
            parts = line.split(' ')
            for index, address in enumerate(addresses):
                lines.append(' '.join([f'{parts[0]}{index}', *parts[1:4], address, *parts[5:]]))
        else:
            lines.append(line)
    return '\r\n'.join(lines) + '\r\n'


class ResumeKeys(object):
    """
    Lets a device which was allowed to share come back by itself after OpenLP was closed and opened again. Only the
    hashes are written to the disk, and a key works until the device is back
    or somebody ends the sharing.
    """
    def __init__(self):
        self.lock = threading.Lock()

    @staticmethod
    def _get_path():
        """
        Get the path of the file, which can not be known before the folder of the data is
        """
        return AppLocation.get_data_path() / 'screenshare' / 'resume.json'

    def _load(self):
        """
        Read the hashes and when they end
        """
        try:
            keys = json.loads(self._get_path().read_text(encoding='utf-8'))
            return {str(key): end for key, end in keys.items()
                    if isinstance(end, (int, float)) and time.time() < end <= time.time() + RESUME_TIME}
        except (OSError, ValueError, AttributeError):
            return {}

    def _save(self, keys):
        """
        Write them. Without the file the device has to be started again, and nothing else is lost.
        """
        newest = sorted(keys.items(), key=lambda item: item[1])[-MAX_RESUME_KEYS:]
        try:
            create_paths(self._get_path().parent)
            self._get_path().write_text(json.dumps(dict(newest)), encoding='utf-8')
        except OSError:
            log.exception('Unable to write who can come back')

    @staticmethod
    def _hash(key):
        """
        What is written instead of the key
        """
        return hashlib.sha256(key.encode(errors='replace')).hexdigest()

    def create(self):
        """
        Make a key for a device which is allowed to share
        """
        key = secrets.token_urlsafe(24)
        with self.lock:
            self._save({**self._load(), self._hash(key): time.time() + RESUME_TIME})
        return key

    def is_known(self, key):
        """
        Is this key right?

        :param key: What came from the network
        """
        if not isinstance(key, str) or not key:
            return False
        with self.lock:
            return self._hash(key) in self._load()

    def remove(self, key):
        """
        This key does not work any more

        :param key: The key, or anything else, which is ignored
        """
        if not isinstance(key, str) or not key:
            return
        with self.lock:
            keys = self._load()
            if keys.pop(self._hash(key), None) is not None:
                self._save(keys)


resume_keys = ResumeKeys()


class Sharer(object):
    """
    Somebody who wants to share the screen
    """
    def __init__(self, name, address, server_address):
        self.token = secrets.token_urlsafe(24)
        self.name = name
        self.address = address
        # The address of this computer which it can reach
        self.server_address = server_address
        # "waiting", "accepted", "rejected" or "stopped"
        self.state = 'waiting'
        self.offer_id = 0
        self.answer = None
        self.last_time = time.monotonic()
        # When the device has closed its video, without beginning another one
        self.closed_time = None
        # One of KINDS
        self.kind = 'slides'
        # How it goes on the device which sends a video
        self.numbers = {}
        self.stream = None
        # The audience only sees the last picture
        self.is_paused = False
        # What lets it come back after OpenLP was closed
        self.resume_key = ''
        # The name of who took its place
        self.replaced_by = ''


class ShareServer(QtCore.QObject):
    """
    The server. The signals are emitted from its threads.
    """
    # The token, the name and the address of somebody who is waiting to be accepted
    requested = QtCore.Signal(str, str, str)
    # The token, the number of the offer and the offer itself
    offered = QtCore.Signal(str, int, str)
    # The token and the name of somebody who was let in by a ticket, so nobody has to accept it
    trusted = QtCore.Signal(str, str)
    # The token of somebody who sends a video, and the VideoStream
    streamed = QtCore.Signal(str, object)
    # The token of a device which wants to pause, or to go on
    paused = QtCore.Signal(str, bool)
    # Somebody stopped or closed the page
    stopped = QtCore.Signal(str)

    def __init__(self, port=DEFAULT_PORT, parent=None, host='0.0.0.0'):
        """
        :param port: The port to use, or 0 for any
        :param host: The address of this computer on which it can be reached, all of them by default
        """
        super().__init__(parent)
        self.host = host
        self.port = port
        self.code = f'{secrets.randbelow(10 ** 6):06}'
        self.fingerprint = ''
        # Whether somebody who only has the code can ask
        self.is_open = True
        # How long a video waits before it is played, in seconds
        self.delay = 0.5
        # The tickets, when they end and the name of who gets them
        self.tickets = {}
        self.sharers = {}
        self.errors = []
        self.lock = threading.Lock()
        self.server = None

    def start(self):
        """
        Start to accept requests

        :raises OSError: The port is used by another program
        """
        path, self.fingerprint = get_certificate(get_addresses())
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.minimum_version = ssl.TLSVersion.TLSv1_2
        context.load_cert_chain(path)
        share_server = self

        class Handler(ShareHandler):
            owner = share_server
            ssl_context = context

        class Server(http.server.ThreadingHTTPServer):
            daemon_threads = True
            # On Windows this would allow two programs to use the same port
            allow_reuse_address = False

            def handle_error(self, request, client_address):
                # Closed pages and refused certificates are normal
                log.debug('Connection closed', exc_info=True)

        self.server = Server((self.host, self.port), Handler)
        self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, name='screenshare', daemon=True).start()

    def create_ticket(self, name=''):
        """
        Let in somebody who has already logged in, once and only for the next minutes

        :param name: How the user recognizes the device, when it does not tell its name
        """
        ticket = secrets.token_urlsafe(24)
        with self.lock:
            now = time.monotonic()
            self.tickets = {key: value for key, value in self.tickets.items() if value[0] > now}
            self.tickets[ticket] = (now + TICKET_TIME, name)
        return ticket

    def forget_tickets(self):
        """
        Nobody can use a ticket any more which was not used until now
        """
        with self.lock:
            self.tickets.clear()

    def stop(self, is_closing=False):
        """
        Stop, and forget everybody

        :param is_closing: OpenLP is closed. Whoever shares now goes on when it is open again.
        """
        with self.lock:
            for sharer in self.sharers.values():
                if not is_closing:
                    sharer.state = 'stopped'
                    resume_keys.remove(sharer.resume_key)
                self.close_stream(sharer)
        if self.server:
            self.server.shutdown()
            self.server.server_close()
        self.server = None

    def decide(self, token, is_accepted):
        """
        Accept or reject a request
        """
        with self.lock:
            sharer = self.sharers.get(token)
            if sharer and sharer.state == 'waiting':
                sharer.state = 'accepted' if is_accepted else 'rejected'

    def get_address(self, token):
        """
        Get the address of somebody, or nothing
        """
        with self.lock:
            return self.sharers[token].address if token in self.sharers else ''

    def disconnect_sharer(self, token, replaced_by=''):
        """
        Stop somebody who was accepted

        :param token: The token
        :param replaced_by: The name of who shares now instead
        """
        with self.lock:
            if token in self.sharers:
                self.sharers[token].replaced_by = replaced_by
                self.sharers[token].state = 'stopped'
                resume_keys.remove(self.sharers[token].resume_key)
                self.close_stream(self.sharers[token])

    @staticmethod
    def close_stream(sharer):
        """
        End the video of somebody
        """
        if sharer.stream:
            sharer.stream.close()
        sharer.stream = None

    def get_kind(self, token):
        """
        What somebody sends: one of KINDS
        """
        with self.lock:
            return self.sharers[token].kind if token in self.sharers else 'slides'

    def get_numbers(self, token):
        """
        How it goes on the device which sends a video, as it tells it
        """
        with self.lock:
            return self.sharers[token].numbers if token in self.sharers else {}

    def open_stream(self, token, address):
        """
        Somebody begins to send a video. It takes the place of the one before, for example after the Wi-Fi was away.

        :return: The VideoStream, or None if it is not allowed
        """
        with self.lock:
            sharer = self.sharers.get(token)
            if not sharer or sharer.address != address or sharer.state != 'accepted':
                return None
            self.close_stream(sharer)
            stream = sharer.stream = VideoStream(self.delay)
            sharer.closed_time = None
            sharer.kind = 'video'
        self.streamed.emit(token, stream)
        return stream

    def end_stream(self, token, stream):
        """
        The device has closed its video. Either it begins another one, or it has gone.
        """
        with self.lock:
            sharer = self.sharers.get(token)
            if sharer and sharer.stream is stream:
                sharer.closed_time = time.monotonic()

    def is_silent(self, token):
        """
        Has a device told nothing for so long that the audience should not see its last picture any more?
        """
        with self.lock:
            return token in self.sharers and time.monotonic() - self.sharers[token].last_time > SILENT_TIME

    def set_paused(self, token, is_paused):
        """
        Remember that somebody is paused. The device asks for it from time to time.
        """
        with self.lock:
            if token in self.sharers:
                self.sharers[token].is_paused = is_paused

    def set_answer(self, token, offer_id, sdp):
        """
        Give the answer to an offer
        """
        with self.lock:
            sharer = self.sharers.get(token)
            if sharer and sharer.offer_id == offer_id:
                addresses = [sharer.server_address]
                addresses += [address for address in get_addresses() if address not in addresses]
                sharer.answer = {'id': offer_id, 'sdp': use_real_addresses(sdp, addresses)}

    def remove_old_sharers(self):
        """
        Forget who closed the page without saying it
        """
        with self.lock:
            now = time.monotonic()
            old = [sharer for sharer in self.sharers.values() if now - sharer.last_time > TIMEOUT or
                   sharer.closed_time and now - max(sharer.closed_time, sharer.last_time) > ENDED_TIME]
            for sharer in old:
                self.close_stream(sharer)
                del self.sharers[sharer.token]
        for sharer in old:
            self.stopped.emit(sharer.token)

    def handle(self, action, data, address, server_address):
        """
        Handle a message of a page

        :param action: What the page wants
        :param dict data: The content
        :param address: Who sends it
        :param server_address: Which address of this computer was used
        :return: The HTTP status and the answer
        """
        if action == 'request':
            return self.handle_request(data, address, server_address)
        event = None
        with self.lock:
            sharer = self.sharers.get(str(data.get('token', '')))
            if not sharer or sharer.address != address:
                return 404, {'state': 'stopped'}
            sharer.last_time = time.monotonic()
            if data.get('kind') in KINDS:
                sharer.kind = data['kind']
            numbers = data.get('numbers')
            if isinstance(numbers, dict):
                sharer.numbers = {key: value for key, value in numbers.items()
                                  if key in ('pictures', 'lost', 'bitrate') and type(value) is int}
            result = {'state': sharer.state}
            if sharer.replaced_by:
                result['by'] = sharer.replaced_by
            if action == 'status':
                if sharer.state == 'accepted':
                    result['answer'] = sharer.answer
                    is_paused = data.get('paused')
                    if isinstance(is_paused, bool) and is_paused != sharer.is_paused:
                        sharer.is_paused = is_paused
                        event = (self.paused, sharer.token, is_paused)
                    result['paused'] = sharer.is_paused
                elif sharer.state in ('rejected', 'stopped'):
                    del self.sharers[sharer.token]
            elif action == 'offer':
                sdp = data.get('sdp')
                if sharer.state != 'accepted' or not isinstance(sdp, str) or not sdp.startswith('v=0'):
                    return 403, result
                sharer.offer_id += 1
                sharer.answer = None
                result['id'] = sharer.offer_id
                event = (self.offered, sharer.token, sharer.offer_id, sdp)
            elif action == 'stop':
                self.close_stream(sharer)
                resume_keys.remove(sharer.resume_key)
                del self.sharers[sharer.token]
                result['state'] = 'stopped'
                event = (self.stopped, sharer.token)
            else:
                return 404, {}
        if event:
            event[0].emit(*event[1:])
        return 200, result

    def handle_request(self, data, address, server_address):
        """
        Somebody wants to share the screen
        """
        with self.lock:
            now = time.monotonic()
            self.errors = [error for error in self.errors if now - error < 60]
            if len(self.errors) >= MAX_ERRORS:
                return 429, {'error': 'blocked'}
            ticket_end, known_name = self.tickets.pop(str(data.get('ticket', '')), (0, ''))
            is_trusted = ticket_end > now
            if not is_trusted and not (self.is_open and hmac.compare_digest(
                    str(data.get('code', '')).strip().encode(), self.code.encode())):
                self.errors.append(now)
                return 403, {'error': 'code'}
            # The page was opened again, or the answer to the first request was lost
            old = [sharer.token for sharer in self.sharers.values()
                   if sharer.state == 'waiting' and sharer.address == address]
            for token in old:
                del self.sharers[token]
            if sum(sharer.state == 'waiting' for sharer in self.sharers.values()) >= MAX_WAITING:
                return 429, {'error': 'busy'}
            name = ''.join(char for char in str(data.get('name') or known_name) if char.isprintable())
            name = ' '.join(name.split())[:40]
            sharer = Sharer(name or address, address, server_address)
            if data.get('kind') in KINDS:
                sharer.kind = data['kind']
            if is_trusted:
                sharer.state = 'accepted'
                if 'resume' in data:
                    # The one before, if there is one, is not needed any more
                    resume_keys.remove(data['resume'])
                    sharer.resume_key = resume_keys.create()
            self.sharers[sharer.token] = sharer
        for token in old:
            self.stopped.emit(token)
        if is_trusted:
            self.trusted.emit(sharer.token, sharer.name)
        else:
            self.requested.emit(sharer.token, sharer.name, address)
        return 200, {'state': sharer.state, 'token': sharer.token,
                     **({'resume': sharer.resume_key} if sharer.resume_key else {})}


class ShareHandler(http.server.BaseHTTPRequestHandler):
    """
    Answers the pages. The encryption starts here and not in the thread which waits for connections, or one slow
    computer would stop all the others.
    """
    owner = None
    ssl_context = None
    timeout = 10
    server_version = 'OpenLP'
    sys_version = ''

    def setup(self):
        """
        Start the encryption
        """
        self.request.settimeout(self.timeout)
        if is_local_address(self.client_address[0]):
            self.request = self.ssl_context.wrap_socket(self.request, server_side=True)
        super().setup()

    def finish(self):
        """
        End the encrypted connection in order. The server only knows the socket without encryption.
        """
        super().finish()
        try:
            # Say that it is the end and wait for the other computer to say the same. To close before that throws away
            # the part of the answer which is still on its way, so the page would sometimes be empty.
            self.request.settimeout(CLOSE_TIME)
            self.request = self.request.unwrap()
            self.request.shutdown(socket.SHUT_WR)
            end = time.monotonic() + CLOSE_TIME
            while self.request.recv(4096) and time.monotonic() < end:
                pass
        except (OSError, AttributeError):
            # The other computer closed first, or it was never encrypted as it is not from the local network
            pass
        self.request.close()

    def handle(self):
        """
        Only for the local network
        """
        if is_local_address(self.client_address[0]):
            super().handle()

    def answer(self, status, content, content_type):
        """
        Send an answer
        """
        self.send_response(status)
        for name, value in (
                ('Content-Type', content_type), ('Content-Length', str(len(content))), ('Cache-Control', 'no-store'),
                ('X-Content-Type-Options', 'nosniff'), ('Referrer-Policy', 'no-referrer'),
                ('Content-Security-Policy', "default-src 'none'; style-src 'unsafe-inline'; script-src "
                                            "'self' 'unsafe-inline'; connect-src 'self'; media-src blob:; "
                                            "frame-ancestors 'none'; base-uri 'none'")):
            self.send_header(name, value)
        # Everything together, as a connection which is closed between two parts loses the second one
        self._headers_buffer.append(b'\r\n' + content)
        self.flush_headers()

    def do_GET(self):
        """
        The page
        """
        if self.path.split('?')[0] == '/':
            # With the texts inside. If a connection for a second file fails, the page would be empty without a reason.
            texts = (PAGE_PATH.parent / 'translations.js').read_bytes()
            page = PAGE_PATH.read_bytes().replace(TEXTS_TAG, b'<script>' + texts + b'</script>', 1)
            self.answer(200, page, 'text/html; charset=utf-8')
        elif self.path == '/openlp-texts.js':
            self.answer(200, (PAGE_PATH.parent / 'translations.js').read_bytes(), 'text/javascript; charset=utf-8')
        else:
            self.answer(404, b'', 'text/plain')

    def do_POST(self):
        """
        A message of the page
        """
        if self.path == '/stream':
            self.receive_stream()
            return
        status, result = 400, {}
        try:
            size = int(self.headers.get('Content-Length', 0))
            # It has to be read even when it is refused, or the browser would not receive the answer
            body = self.rfile.read(size) if 0 < size <= MAX_BODY else b''
            # Pages of other sites cannot send this type without asking first, which is never allowed here
            if body and self.headers.get_content_type() == 'application/json':
                data = json.loads(body)
                if isinstance(data, dict):
                    status, result = self.owner.handle(self.path.strip('/'), data, self.client_address[0],
                                                       self.connection.getsockname()[0])
        except (ValueError, UnicodeDecodeError):
            pass
        self.answer(status, json.dumps(result).encode(), 'application/json')

    def receive_stream(self):
        """
        A video, which goes on until the device stops
        """
        self.close_connection = True
        token = self.headers.get('X-OpenLP-Token', '')
        stream = self.owner.open_stream(token, self.client_address[0])
        if not stream:
            self.answer(403, b'', 'text/plain')
            return
        self.send_response(200)
        self.end_headers()
        self.request.settimeout(TIMEOUT)
        try:
            while data := self.request.recv(65536):
                if not stream.feed(data):
                    break
            else:
                self.owner.end_stream(token, stream)
        except ConnectionError:
            # The app was ended while it was sending
            self.owner.end_stream(token, stream)
        except OSError:
            # The device sends it again as soon as it can
            log.info('The video was interrupted')
        finally:
            stream.close()

    def log_message(self, format, *args):
        """
        Never log the addresses in the console
        """
        log.debug(format, *args)
