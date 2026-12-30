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
The :mod:`~openlp.plugins.songs.lib.innarisite` module reads Innari.it with the web browser of OpenLP, where the user
can have logged in. This gives the collections of the own groups too, and the login never leaves the browser.
"""
import json
import logging
import time
from urllib.parse import urlencode

from PySide6 import QtCore

from openlp.core.ui.webbrowserform import BrowserPage, get_web_browser
from openlp.plugins.songs.lib.innarisync import PAGE_URL, WORLD

log = logging.getLogger(__name__)

COLLECTIONS_PAGE = 'chordsSearch2026.asp'
COLLECTION_PAGE = 'offline-api.asp'
GROUPS_PAGE = 'innari-msg-groups.asp'
# How often the page is asked for its answers, in milliseconds
POLL_TIME = 60
# How long an answer can take, in seconds
MAX_TIME = 60
# A script can not be waited for, so the answers are collected until they are fetched
SCRIPT = """
(function () {
  if (window.openlpSite) { return; }
  let answers = [];
  window.openlpSite = {
    ask: (id, address, isDetails) => {
      fetch(address, {credentials: 'same-origin', cache: 'no-store'}).then(async response => {
        if (!response.ok) { throw new Error(response.status); }
        const isUtf8 = /utf-8/i.test(response.headers.get('content-type') || '');
        let text = new TextDecoder(isUtf8 ? 'utf-8' : 'windows-1252').decode(await response.arrayBuffer());
        // The page of a song is large, and only these rows are of interest
        if (isDetails) { text = (text.match(/SongDetailRow"><span>[^]*?<\\/strong>/g) || []).join('\\n'); }
        answers.push({id: id, isOk: true, text: text});
      }).catch(() => answers.push({id: id, isOk: false, text: ''}));
    },
    take: () => { const taken = answers; answers = []; return JSON.stringify(taken); }
  };
})();
"""


class InnariSite(QtCore.QObject):
    """
    Asks the site, and gives the answers to functions
    """
    def __init__(self, parent=None):
        super().__init__(parent)
        self.page = None
        self.is_ready = False
        self.last_id = 0
        # The function and the end of the time for every question
        self.waiting = {}
        # What was asked before the page was there
        self.questions = []
        self.poll_timer = QtCore.QTimer(self, interval=POLL_TIME)
        self.poll_timer.timeout.connect(self.on_poll)

    def ask(self, name, parameters, function, is_details=False):
        """
        Ask for something

        :param name: The name of the page
        :param parameters: Its parameters
        :param function: It is called with the text of the answer, or with None if there is none
        :param is_details: Only get the rows with the details of a song
        """
        self.last_id += 1
        self.waiting[self.last_id] = function, time.monotonic() + MAX_TIME
        # Without a name this is the page of a song
        address = f'{name or "./"}?{urlencode(parameters)}'
        question = f'window.openlpSite.ask({self.last_id}, {json.dumps(address)}, {json.dumps(is_details)})'
        if self.is_ready:
            self.page.runJavaScript(question, WORLD)
        else:
            self.questions.append(question)
            self._open()
        self.poll_timer.start()

    def close(self):
        """
        Forget everything. None of the functions is called any more.
        """
        self.poll_timer.stop()
        self.waiting.clear()
        self.questions.clear()
        self.is_ready = False
        if self.page is not None:
            self.page.deleteLater()
            self.page = None

    def _open(self):
        """
        Open a small page of the site, because only from there it can be asked with the login
        """
        if self.page is not None:
            return
        browser = get_web_browser()
        self.page = BrowserPage(browser.profile, browser)
        self.page.setAudioMuted(True)
        self.page.loadFinished.connect(self.on_load_finished)
        self.page.load(QtCore.QUrl(PAGE_URL))

    @QtCore.Slot(bool)
    def on_load_finished(self, is_ok):
        """
        The page is there, or it can not be reached
        """
        if self.page is None or self.sender() not in (None, self.page):
            return
        if not is_ok:
            functions = [function for function, _ in self.waiting.values()]
            self.close()
            for function in functions:
                function(None)
            return
        self.is_ready = True
        self.page.runJavaScript(SCRIPT, WORLD)
        questions, self.questions = self.questions, []
        for question in questions:
            self.page.runJavaScript(question, WORLD)

    def on_poll(self):
        """
        Fetch the answers
        """
        if self.is_ready:
            self.page.runJavaScript('window.openlpSite ? window.openlpSite.take() : "[]"', WORLD, self.on_answers)
        now = time.monotonic()
        for question_id in [key for key, (_, end) in self.waiting.items() if end < now]:
            self._answer(question_id, None)

    def on_answers(self, text):
        """
        The page has given its answers

        :param text: The answers, as JSON
        """
        try:
            answers = [(answer['id'], answer['text'] if answer['isOk'] else None) for answer in json.loads(text)]
        except (KeyError, TypeError, ValueError):
            return
        for question_id, answer in answers:
            self._answer(question_id, answer)

    def _answer(self, question_id, text):
        """
        Give an answer to who has asked for it
        """
        function, _ = self.waiting.pop(question_id, (None, None))
        if not self.waiting:
            self.poll_timer.stop()
        if function:
            function(text)
