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
Prepares the translations for the guests, and sends the live slide to them
"""
import logging
from collections import Counter

from PySide6 import QtCore

from openlp.core.common.mixins import LogMixin, RegistryProperties
from openlp.core.common.registry import Registry, RegistryBase
from openlp.core.lib import translation
from openlp.core.lib.guests import GuestWorker, get_row_words, make_message
from openlp.core.threading import run_thread

log = logging.getLogger(__name__)

GUEST_THREAD = 'guest_server'


class GuestManager(QtCore.QObject, RegistryBase, LogMixin, RegistryProperties):
    """
    Nothing of this runs unless the user has switched it on
    """
    # Started, stopped, failed, or another number of guests
    state_changed = QtCore.Signal()

    def __init__(self, parent=None):
        """
        Constructor
        """
        super().__init__(parent)
        self.worker = None
        self.is_running = False
        self.error = ''
        self.guests = Counter()
        self.languages = []
        self.is_wanted = False
        self.publish_timer = QtCore.QTimer(self, interval=0, singleShot=True)
        self.publish_timer.timeout.connect(self.publish)
        self.prepare_timer = QtCore.QTimer(self, interval=400, singleShot=True)
        self.prepare_timer.timeout.connect(self.prepare)
        self.start_timer = QtCore.QTimer(self, interval=50, singleShot=True)
        self.start_timer.timeout.connect(self._start)

    def bootstrap_completion(self):
        """
        Everything is there: start, if the user wants it
        """
        self.live_controller.slidecontroller_changed.connect(self.on_slide_changed)
        self.service_manager.servicemanager_changed.connect(self.on_service_changed)
        manager = Registry().get('translation_manager')
        manager.packages_changed.connect(self.update_languages)
        manager.translations_changed.connect(self.on_slide_changed)
        Registry().register_function('live_display_hide', self.on_slide_changed)
        Registry().register_function('live_display_show', self.on_slide_changed)
        Registry().register_function('translation_config_updated', self.update_languages)
        Registry().register_function('bibles_load_list', self.update_languages)
        if Registry().has('bible_plugin'):
            Registry().get('bible_plugin').other_bibles.changed.connect(self.on_bibles_changed)
        if self.settings.value('guests/enabled') and not Registry().get_flag('no_web_server'):
            self.start()

    def set_enabled(self, is_enabled):
        """
        Switch the page of the guests on or off, also for the next time

        :param is_enabled: It is on
        """
        self.settings.setValue('guests/enabled', is_enabled)
        if is_enabled:
            self.start()
        else:
            self.stop()

    def start(self):
        """
        Start the server
        """
        self.is_wanted = True
        self.error = ''
        self._start()

    def _start(self):
        """
        Start the server as soon as the last one is gone
        """
        if not self.is_wanted or self.worker:
            return
        if GUEST_THREAD in self.application.worker_threads:
            self.start_timer.start()
            return
        self.languages = self.get_languages()
        self.worker = GuestWorker(self.settings.value('guests/port'), self.get_message())
        run_thread(self.worker, GUEST_THREAD, queued_connections=[
            (self.worker.started, self.on_started), (self.worker.failed, self.on_failed),
            (self.worker.guests_changed, self.on_guests_changed)])
        self.prepare_timer.start()

    def stop(self):
        """
        Stop the server
        """
        self.is_wanted = False
        if self.worker:
            self.worker.stop()
        self.worker = None
        self.is_running = False
        self.guests = Counter()
        self.state_changed.emit()

    @QtCore.Slot()
    def on_started(self):
        """
        The guests can connect
        """
        self.is_running = self.worker is not None
        self.state_changed.emit()

    @QtCore.Slot(str)
    def on_failed(self, error):
        """
        The server does not work

        :param error: The reason
        """
        self.error = error
        self.worker = None
        self.is_running = False
        self.guests = Counter()
        self.state_changed.emit()

    @QtCore.Slot(object)
    def on_guests_changed(self, guests):
        """
        Somebody has come, gone or chosen another language

        :param guests: How many guests there are for every language
        """
        if not self.worker:
            return
        has_new_languages = set(guests) - set(self.guests)
        self.guests = guests
        self.state_changed.emit()
        if has_new_languages:
            self.prepare()

    @staticmethod
    def get_bibles():
        """
        Get what finds the live verses in the Bibles of other languages, or None if the Bibles are not used
        """
        plugin = Registry().get('bible_plugin') if Registry().has('bible_plugin') else None
        return plugin.other_bibles if plugin and plugin.is_active() else None

    def on_bibles_changed(self):
        """
        A chapter of another Bible has arrived, or it could not be downloaded
        """
        if self.worker:
            self.publish_timer.start()
            self.prepare_timer.start()

    def get_languages(self):
        """
        The languages the guests can choose: the ones with a translation, and the ones with a Bible
        """
        languages = self.get_translation_languages()
        bibles = self.get_bibles()
        source = Registry().get('translation_manager').get_source_language([])
        return languages + [code for code in sorted(bibles.get_choices() if bibles else {})
                            if code not in languages and code != source and bibles.get_bible_name(code)]

    def get_translation_languages(self):
        """
        The languages the user has ticked which can be used now
        """
        manager = Registry().get('translation_manager')
        languages = manager.get_languages()
        if self.settings.value('translation/service') == 'local':
            installed = manager.get_installed_languages()
            return [code for code in languages if code in installed]
        source = manager.get_source_language([])
        return [code for code in languages if code != source]

    def update_languages(self):
        """
        The settings have changed
        """
        if self.worker:
            Registry().get('translation_manager').attempts.clear()
            self.languages = self.get_languages()
            self.publish()
            self.prepare()
        self.state_changed.emit()

    def on_slide_changed(self, *_):
        """
        There is another slide live, or it is hidden
        """
        if self.worker:
            self.publish_timer.start()

    def on_service_changed(self):
        """
        Something was added to the service
        """
        if self.worker:
            self.prepare_timer.start()

    def get_message(self):
        """
        Make the message with the live slide
        """
        codes = list(self.languages)
        languages = [[code, translation.get_language_name(code)] for code in codes]
        item = self.live_controller.service_item
        if not item or not item.is_text() or self.live_controller.get_hide_mode() is not None:
            return make_message('', languages)
        rows = get_row_words(item)
        row = self.live_controller.selected_row or 0
        if not 0 <= row < len(rows):
            return make_message('', languages)
        words, lines, first = rows[row]
        translations, notes = {}, {}
        manager = Registry().get('translation_manager')
        source = manager.get_source_language(translation.get_slides(item))
        bibles = self.get_bibles() if item.name == 'bibles' else None
        if item.name == 'bibles' and isinstance(item.data_string, dict):
            source = item.data_string.get('language') or source
        if bibles:
            usual = manager.get_source_language([])
            if usual != source and usual not in codes and bibles.get_bible_name(usual):
                # The Bible is in another language than usual, and most guests speak the usual one
                codes.append(usual)
                languages.append([usual, translation.get_language_name(usual)])
            for code in codes:
                found = bibles.get_text(item, row, code) if code != source else None
                if found:
                    translations[code], notes[code] = found
        if lines:
            key = translation.get_key(lines)
            for code in codes:
                if code in translations or code == source and bibles:
                    continue
                translated = manager.get_translations([lines], code).get(key)
                if translated:
                    translations[code] = [line for text in translated[first:first + len(words)]
                                          for line in text.split('\n')]
                    if item.name == 'bibles':
                        notes[code] = ''
        return make_message(item.title, languages, words, translations, source, notes)

    def publish(self):
        """
        Send the live slide to the guests
        """
        if not self.worker:
            return
        message = self.get_message()
        if message != self.worker.message:
            self.worker.publish(message)
        self._prepare_item(self.live_controller.service_item)

    def prepare(self):
        """
        Translate what is live and in the service, so that it is ready when it is shown
        """
        if not self.worker:
            return
        self._prepare_item(self.live_controller.service_item)
        for entry in self.service_manager.service_items:
            self._prepare_item(entry['service_item'])

    def _prepare_item(self, item):
        """
        Translate an item in the background, once for every language

        :param item: The service item
        """
        # What is sent to a service has a limit, so it is only done for somebody who is there
        is_local = self.settings.value('translation/service') == 'local'
        codes = [code for code in self.languages if is_local or self.guests[code]]
        bibles = self.get_bibles() if item and item.name == 'bibles' else None
        if bibles:
            # A real Bible is better than a translation. One from the internet is only asked for somebody who is there.
            there = {code for code in {*codes, *self.guests}
                     if code and (self.guests[code] or not bibles.is_online(code)) and bibles.prepare(item, code)}
            codes = [code for code in codes if code not in there]
        translated = self.get_translation_languages()
        Registry().get('translation_manager').prepare(item, [code for code in codes if code in translated])
