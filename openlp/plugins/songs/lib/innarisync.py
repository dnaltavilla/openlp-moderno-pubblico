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
The :mod:`~openlp.plugins.songs.lib.innarisync` module makes this computer the master of a group on Innari.it: whoever
follows the group there sees the song which is live here.

It uses the synchronization of the site itself, from a page of the site in the web browser of OpenLP. The user logs in
there, so that OpenLP never sees a password or a key.
"""
import json
import logging

from PySide6 import QtCore, QtWebEngineCore

from openlp.core.common.mixins import RegistryProperties
from openlp.core.common.registry import Registry
from openlp.core.ui.webbrowserform import BrowserPage, get_web_browser
from openlp.plugins.songs.lib.db import Song
from openlp.plugins.songs.lib.innari import BASE_URL
from openlp.plugins.songs.lib.versions import get_innari_source

log = logging.getLogger(__name__)

# A small page of the site, without a synchronization of its own
PAGE_URL = BASE_URL + 'termini.htm'
WORLD = QtWebEngineCore.QWebEngineScript.ScriptWorldId.MainWorld
# How often the page is asked how it is going, in milliseconds
POLL_TIME = 1000
# The site itself repeats the song this often, so that who comes later gets it too
REFRESH_TIME = 15000
# After this the page is opened again when it could not be loaded
RETRY_TIME = 15000
STOP_TIME = 700

SCRIPT = """
(function () {
  if (window.openlpSync) { return; }
  const state = {code: 'connecting', error: '', groups: [], user: ''};
  let socket = null, group = '', song = null, isMaster = false, retryTimer = null, retries = 0;
  const readJson = async name => {
    const text = await (await fetch(name, {credentials: 'same-origin', cache: 'no-store'})).text();
    return JSON.parse(text.slice(text.indexOf('{'), text.lastIndexOf('}') + 1));
  };
  const fail = (code, error) => { state.code = code; state.error = String(error || '').slice(0, 200); };
  const retry = () => {
    clearTimeout(retryTimer);
    retryTimer = setTimeout(() => { if (socket && !socket.connected) { socket.connect(); } },
      [5000, 15000, 30000][Math.min(retries++, 2)]);
  };
  const send = () => {
    if (!socket || !socket.connected) { return; }
    if (!song || !group) { state.code = 'waiting'; return; }
    const content = {docId: song.id, title: song.title, path: '/innari/'};
    if (isMaster) { socket.emit('sync:master:update', {groupId: group, state: content}, () => {}); return; }
    const wanted = group;
    socket.emit('sync:master:start', {groupId: group, state: content}, answer => {
      if (wanted !== group) { return; }
      if (answer && answer.ok) { isMaster = true; state.code = 'master'; state.error = ''; send(); }
      else { fail('refused', answer && answer.error); }
    });
  };
  const leave = done => {
    if (socket && socket.connected && isMaster) {
      socket.emit('sync:master:stop', {groupId: group}, done || (() => {}));
    }
    isMaster = false;
  };
  const connect = ticket => {
    let first = ticket.token;
    const url = String(ticket.realtimeUrl), path = String(ticket.socketPath);
    const script = document.createElement('script');
    script.src = url.replace(/\\/$/, '') + path.replace(/\\/$/, '') + '/socket.io.js';
    script.onerror = () => { script.remove(); fail('offline', 'socket.io'); setTimeout(start, 15000); };
    script.onload = () => {
      socket = window.io(url, {path: path, transports: ['polling', 'websocket'], timeout: 12000, forceNew: true,
        auth: callback => {
          // Every connection needs a new ticket
          if (first) { callback({token: first}); first = ''; return; }
          readJson('innari-sync-token.asp').then(data => {
            if (!data.ok) { fail(data.error === 'login_required' ? 'login' : 'offline', data.error); }
            callback({token: data.ok ? data.token : ''});
          }).catch(() => callback({token: ''}));
        }});
      socket.on('connect', () => { retries = 0; isMaster = false; state.code = 'waiting'; state.error = ''; send(); });
      socket.on('disconnect', reason => {
        isMaster = false; if (state.code !== 'login') { state.code = 'connecting'; }
        if (reason === 'io server disconnect') { retry(); }
      });
      socket.on('connect_error', () => {
        if (state.code !== 'login') { state.code = 'offline'; }
        if (!socket.active) { retry(); }
      });
      socket.on('sync:master', message => {
        // Somebody else has taken the group
        if (isMaster && message && String(message.groupId) === group && message.active &&
            String(message.master || message.user || '').toLowerCase() !== state.user) {
          isMaster = false; fail('replaced', message.master || message.user);
        }
      });
    };
    document.head.appendChild(script);
  };
  const wait = error => {
    // The user can log in at any time
    fail(error === 'login_required' ? 'login' : 'offline', error);
    setTimeout(start, 4000);
  };
  const start = async () => {
    try {
      const groups = await readJson('innari-msg-groups.asp');
      if (!groups.ok) { wait(groups.error); return; }
      state.groups = groups.groups.map(item => ({id: String(item.id), title: String(item.title)}));
      const ticket = await readJson('innari-sync-token.asp');
      if (!ticket.ok) { wait(ticket.error); return; }
      state.user = String(ticket.user || '').toLowerCase();
      connect(ticket);
    } catch (error) { fail('offline', error); setTimeout(start, 15000); }
  };
  window.openlpSync = {
    setGroup: id => { if (id !== group) { leave(); group = id; send(); } },
    show: (id, title) => { song = {id: id, title: title}; if (state.code !== 'replaced') { send(); } },
    takeBack: () => { if (state.code === 'replaced' || state.code === 'refused') { state.code = 'waiting'; send(); } },
    refresh: () => { if (isMaster) { send(); } },
    stop: () => { leave(() => { state.code = 'stopped'; }); song = null; },
    state: () => JSON.stringify(state)
  };
  start();
})();
"""


class InnariSync(QtCore.QObject, RegistryProperties):
    """
    Shares the songs which go live with the group on Innari.it
    """
    changed = QtCore.Signal()

    def __init__(self, manager, parent=None):
        """
        :param manager: The manager of the songs database
        """
        super().__init__(parent)
        self.manager = manager
        self.page = None
        self.is_ready = False
        self.state = {'code': 'off', 'error': '', 'groups': [], 'user': ''}
        # The number and the title of the last song which Innari.it knows
        self.song = None
        # What is live now is not a song of Innari.it, so that the others still see the last one
        self.is_other_live = False
        self.poll_timer = QtCore.QTimer(self, interval=POLL_TIME)
        self.poll_timer.timeout.connect(self.on_poll)
        self.refresh_timer = QtCore.QTimer(self, interval=REFRESH_TIME)
        self.refresh_timer.timeout.connect(lambda: self._run('window.openlpSync.refresh()'))
        Registry().register_function('slidecontroller_live_started', self.on_live_started)

    @property
    def is_on(self):
        """
        Has the user switched it on?
        """
        return self.page is not None

    def start(self):
        """
        Open the page of the site which does the work
        """
        if self.is_on:
            return
        browser = get_web_browser()
        self.page = BrowserPage(browser.profile, browser)
        self.page.setAudioMuted(True)
        self.page.loadFinished.connect(self.on_load_finished)
        self.state = {**self.state, 'code': 'connecting', 'error': ''}
        controller = Registry().get('live_controller')
        if controller and controller.service_item:
            self.on_live_started([controller.service_item])
        self.load()
        self.poll_timer.start()
        self.refresh_timer.start()
        self.changed.emit()

    def load(self):
        """
        Load the page, also again after the user has logged in
        """
        if self.is_on:
            self.is_ready = False
            self.page.load(QtCore.QUrl(PAGE_URL))

    def stop(self):
        """
        Leave the group. The others stay on their song.
        """
        if not self.is_on:
            return
        page, self.page = self.page, None
        self.poll_timer.stop()
        self.refresh_timer.stop()
        if self.is_ready:
            page.runJavaScript('window.openlpSync && window.openlpSync.stop()', WORLD)
        # The site is told first
        QtCore.QTimer.singleShot(STOP_TIME, page.deleteLater)
        self.is_ready = False
        self.state = {**self.state, 'code': 'off', 'error': ''}
        self.changed.emit()

    def finalise(self):
        """
        Leave the group before OpenLP ends
        """
        if self.is_on:
            self.stop()
            loop = QtCore.QEventLoop()
            QtCore.QTimer.singleShot(STOP_TIME, loop.quit)
            loop.exec(QtCore.QEventLoop.ProcessEventsFlag.ExcludeUserInputEvents)
        Registry().remove_function('slidecontroller_live_started', self.on_live_started)

    def set_group(self, group_id):
        """
        Choose the group

        :param group_id: The number of the group on Innari.it
        """
        self.settings.setValue('songs/innari sync group', group_id)
        self._run(f'window.openlpSync.setGroup({json.dumps(group_id)})')

    def take_back(self):
        """
        Become the master again after somebody else did
        """
        self._run('window.openlpSync.takeBack()')

    def _run(self, script):
        """
        Run something in the page, if it is there
        """
        if self.is_on and self.is_ready:
            self.page.runJavaScript(script, WORLD)

    def _send_song(self):
        """
        Tell the page which song is live
        """
        if self.song:
            self._run(f'window.openlpSync.show({json.dumps(str(self.song[0]))}, {json.dumps(self.song[1])})')

    @QtCore.Slot(bool)
    def on_load_finished(self, is_ok):
        """
        The page is there
        """
        if self.sender() is not self.page:
            return
        if not is_ok:
            self.set_state({**self.state, 'code': 'offline', 'error': ''})
            QtCore.QTimer.singleShot(RETRY_TIME, lambda: self.is_on and not self.is_ready and self.load())
            return
        self.is_ready = True
        self.page.runJavaScript(SCRIPT, WORLD)
        self.set_group(self.settings.value('songs/innari sync group'))
        self._send_song()

    def on_poll(self):
        """
        Ask the page how it is going
        """
        if self.is_on and self.is_ready:
            self.page.runJavaScript('window.openlpSync ? window.openlpSync.state() : ""', WORLD, self.on_state)

    def on_state(self, answer):
        """
        The page has answered

        :param answer: Its state, as JSON
        """
        try:
            state = json.loads(answer)
            state = {'code': str(state['code']), 'error': str(state['error']), 'user': str(state['user']),
                     'groups': [(str(group['id']), str(group['title'])) for group in state['groups']]}
        except (KeyError, TypeError, ValueError):
            return
        if not self.is_on:
            return
        groups = [group_id for group_id, _ in state['groups']]
        if groups and self.settings.value('songs/innari sync group') not in groups:
            # With only one there is nothing to choose
            self.set_group(groups[0] if len(groups) == 1 else '')
        self.set_state(state)

    def set_state(self, state):
        """
        Tell the windows when something is different
        """
        if state != self.state:
            self.state = state
            self.changed.emit()

    def on_live_started(self, message):
        """
        Something went live

        :param message: A list with the item
        """
        if not self.is_on:
            return
        item = message[0]
        song = self.manager.get_object(Song, item.edit_id) if item.name == 'songs' and item.edit_id else None
        source = get_innari_source(self.manager, song) if song else None
        self.is_other_live = source is None
        if source:
            self.song = (source[0], source[1].title)
            self._send_song()
        self.changed.emit()
