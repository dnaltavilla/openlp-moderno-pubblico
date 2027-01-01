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
Translates in the background, one thing after the other
"""
import json
import logging
import time
from collections import deque
from pathlib import Path

from PySide6 import QtCore, QtWidgets

from openlp.core.common.i18n import LanguageManager, translate
from openlp.core.common.mixins import LogMixin, RegistryProperties
from openlp.core.common.registry import RegistryBase
from openlp.core.lib import hebrew, translation
from openlp.core.threading import ThreadWorker, is_thread_finished, run_thread
from openlp.core.ui.notices import show_beside, tell

log = logging.getLogger(__name__)

TRANSLATE_THREAD = 'translate'
VERSIONS_THREAD = 'translation_versions'
DOWNLOAD_THREAD = 'translation_download'
# If a translation in the background has failed it is not tried again for this time, in seconds
RETRY_TIME = 60


class TranslationWorker(ThreadWorker):
    """
    Translates some slides
    """
    # The error, or an empty text
    finished = QtCore.Signal(str)

    def __init__(self, service, store, slides, sources, target, glossary=()):
        """
        :param service: The service which translates
        :param store: Where the translations are saved
        :param slides: The lines of every slide
        :param sources: The language of every slide
        :param target: The language of the translation
        :param glossary: The words of the user
        """
        super().__init__()
        self.service = service
        self.store = store
        self.slides = slides
        self.sources = sources
        self.target = target
        self.glossary = glossary

    def start(self):
        """
        Translate, and save the result
        """
        error = ''
        try:
            store = translation.TranslationStore(self.store.path)
            corrected = store.get_corrected_lines(self.target)
            translations = translation.translate_song(self.service, self.slides, self.sources, self.target,
                                                      self.glossary, corrected)
            # The cache of the store belongs to the GUI thread
            store.save(zip(self.slides, translations), self.target, self.service.name)
        except translation.TranslationError as translation_error:
            error = str(translation_error)
        except Exception as unexpected_error:
            log.exception('Unable to translate')
            error = str(unexpected_error) or type(unexpected_error).__name__
        self.finished.emit(error)
        self.quit.emit()


class VersionsWorker(ThreadWorker):
    """
    Translates a slide in different ways
    """
    # The versions, and the error or an empty text
    finished = QtCore.Signal(list, str)

    def __init__(self, services, lines, source, target):
        """
        :param services: The services which translate
        :param lines: The lines of the slide
        :param source: Its language
        :param target: The language of the translation
        """
        super().__init__()
        self.arguments = (services, lines, source, target)

    def start(self):
        """
        Translate
        """
        versions, error = [], ''
        try:
            versions = translation.get_versions(*self.arguments)
        except translation.TranslationError as translation_error:
            error = str(translation_error)
        except Exception as unexpected_error:
            log.exception('Unable to translate')
            error = str(unexpected_error) or type(unexpected_error).__name__
        self.finished.emit(versions, error)
        self.quit.emit()


class TranslationManager(QtCore.QObject, RegistryBase, LogMixin, RegistryProperties):
    """
    Knows which translations there are, and makes the missing ones
    """
    # A language package was downloaded or removed
    packages_changed = QtCore.Signal()
    # There are new translations, or they have been corrected
    translations_changed = QtCore.Signal()

    def __init__(self, parent=None):
        """
        Constructor
        """
        super().__init__(parent)
        self._store = None
        self.jobs = deque()
        self.current_job = None
        self.deepl_key = None
        self.versions_found = None
        self.attempts = {}
        self.progress_dialog = None
        # The languages whose last translation has failed, and the ones for which the user was asked for the package
        self.failed_languages = set()
        self.asked_languages = set()
        self.package_boxes = {}
        self.next_timer = QtCore.QTimer(self, interval=20, singleShot=True)
        self.next_timer.timeout.connect(self._go_on)

    @property
    def store(self):
        """
        The translations which have been made. It is only opened when it is needed.
        """
        if self._store is None:
            self._store = translation.TranslationStore()
        return self._store

    def get_source_language(self, slides):
        """
        Find out the language of a text

        :param slides: The lines of every slide
        """
        languages = self.get_source_languages(slides or [[]])
        return max(languages, key=languages.count)

    def get_source_languages(self, slides):
        """
        Find out the language of every slide

        :param slides: The lines of every slide
        """
        default = self.settings.value('translation/source') or LanguageManager.get_language()[:2]
        result = translation.detect_languages(slides, default)
        chosen = [self.store.get_source(lines) if lines else None for lines in slides]
        # A Hebrew song can have verses in another language, which are not taken for Hebrew
        others = [source == hebrew.CODE and language != source and bool(translation.detect_other_language(lines))
                  for lines, source, language in zip(slides, chosen, result)]
        if all(others):
            # The user knows better
            others = [False] * len(slides)
        return [source if source and not is_other else language
                for source, is_other, language in zip(chosen, others, result)]

    @staticmethod
    def _get_pairs(slides, sources, language):
        """
        The packages which are needed for some slides

        :param slides: The lines of every slide
        :param sources: The languages of the slides
        :param language: The language of the translation
        """
        needed = {source for lines, source in zip(slides, sources)
                  if translation.needs_service(lines, source, language)}
        return list(dict.fromkeys(pair for source in dict.fromkeys(sources) if source in needed
                                  for pair in translation.get_route(source, language)))

    def get_translations(self, slides, language):
        """
        Get the translations which have already been made

        :param slides: The lines of every slide
        :param language: The code of the language
        :return: A dictionary with the lines by the key of the slide
        """
        if not language:
            return {}
        result = {translation.get_key(lines): self.store.get(lines, language) for lines in slides}
        return {key: lines for key, lines in result.items() if lines}

    def get_service(self, name=None):
        """
        Get the service which translates

        :param name: The name of the service, or None for the one of the settings
        """
        name = name or self.settings.value('translation/service')
        if name == 'mymemory':
            return translation.MyMemoryService()
        if name == 'deepl':
            return translation.DeepLService(self.get_deepl_key())
        return translation.LocalService()

    def get_deepl_key(self):
        """
        Get the key of the user
        """
        if self.deepl_key is None:
            self.deepl_key = translation.unprotect(self.settings.value('translation/deepl api key'))
        return self.deepl_key

    def set_deepl_key(self, key):
        """
        Save the key of the user, encrypted. Where this is not possible, it is only kept until OpenLP is closed.

        :param key: The key
        """
        self.deepl_key = key
        self.settings.setValue('translation/deepl api key', translation.protect(key))

    def get_glossary(self):
        """
        Get the words of the user

        :return: Lists with the language of the translation or an empty text, what is replaced and the new text
        """
        try:
            entries = json.loads(self.settings.value('translation/glossary') or '[]')
            return [[str(part) for part in entry] for entry in entries if len(entry) == 3 and entry[1]]
        except (TypeError, ValueError):
            self.log_error('The words for the translation are damaged')
            return []

    def set_glossary(self, entries):
        """
        Save the words of the user. The translations with words which have changed will be made again.

        :param entries: The new words, like get_glossary
        """
        old_entries = self.get_glossary()
        self.settings.setValue('translation/glossary', json.dumps(entries, ensure_ascii=False))
        for entry in [entry for entry in old_entries + entries if (entry in old_entries) != (entry in entries)]:
            self.store.forget_word(entry[0], entry[1])
            if entry in old_entries and entry[2]:
                # What was written by it has to go too
                self.store.forget_word(entry[0], entry[2] if entry[0] else entry[1])
        self.translations_changed.emit()

    def get_problem(self, slides, language):
        """
        Find out why a text can not be translated without asking anything

        :param slides: The lines of every slide
        :param language: The code of the language
        :return: "same-language", "package-missing", or None if it can be translated
        """
        if all(self.store.get(lines, language) for lines in slides):
            return None
        sources = self.get_source_languages(slides)
        if all(source == language for source in sources):
            return 'same-language'
        if self.get_service().name == 'local' and \
                not self._has_packages(self._get_pairs(slides, sources, language)):
            return 'package-missing'
        return None

    @staticmethod
    def _has_packages(pairs):
        """
        Can these packages be used?
        """
        return translation.is_local_available() and not translation.get_download_size(pairs) and \
            all(translation.is_installed(pair) for pair in pairs)

    def is_translating(self, language):
        """
        Is something which the user waits for being translated into this language?
        """
        return any(job[2] == language and not job[5] for job in [*self.jobs, self.current_job] if job)

    def translate_slides(self, slides, language, on_ready, is_quiet=False, service_name=None):
        """
        Translate what has not been translated yet

        :param slides: The lines of every slide
        :param language: The code of the language
        :param on_ready: Called without parameters when all the translations are there
        :param is_quiet: Do not ask or tell anything if it does not work
        :param service_name: The service to use, or None for the one of the settings
        """
        # The language of a slide can only be known with the rest of the song
        all_sources = self.get_source_languages(slides)
        missing = [(lines, source) for lines, source in zip(slides, all_sources)
                   if not self.store.get(lines, language)]
        if not missing:
            on_ready()
            return
        missing, sources = [lines for lines, _ in missing], [source for _, source in missing]
        if all(source == language for source in all_sources):
            if not is_quiet:
                self.main_window.toasts.show(
                    translate('OpenLP.TranslationManager', 'This text is already in this language: {language}').format(
                        language=translation.get_language_name(language)))
            return
        service = self.get_service(service_name)
        if service.name == 'local':
            pairs = self._get_pairs(missing, sources, language)
            if not self._has_packages(pairs):
                if not is_quiet:
                    self._ask_for_package(slides, language, on_ready, pairs)
                return
        job = (missing, sources, language, service, on_ready, is_quiet)
        if any(waiting[:3] == job[:3] and is_quiet for waiting in [*self.jobs, self.current_job] if waiting):
            return
        # What the user waits for comes before what is prepared for later
        if is_quiet:
            self.jobs.append(job)
        else:
            self.jobs.appendleft(job)
            self.main_window.show_status_message(translate('OpenLP.TranslationManager', 'Translating...'))
        self._start_next_job()

    def find_versions(self, slides, index, language, on_found):
        """
        Translate a slide in different ways

        :param slides: The lines of every slide, as the language can only be known with the whole song
        :param index: The slide
        :param language: The language of the translation
        :param on_found: Called with the versions, and with the error or an empty text
        :return: False if something else is being translated
        """
        if self.current_job or not is_thread_finished(VERSIONS_THREAD):
            return False
        services = [self.get_service()]
        if services[0].name != 'local' and translation.is_local_available():
            services.append(translation.LocalService())
        self.versions_found = on_found
        worker = VersionsWorker(services, slides[index], self.get_source_languages(slides)[index], language)
        run_thread(worker, VERSIONS_THREAD, queued_connections=[(worker.finished, self._on_versions_found)])
        return True

    @QtCore.Slot(list, str)
    def _on_versions_found(self, versions, error):
        """
        The versions are there
        """
        self.versions_found(versions, error)

    def prepare(self, item, languages):
        """
        Translate an item in the background, once for every language. The signal tells when something is ready.

        :param item: The service item, or None
        :param languages: The codes of the languages
        """
        # A Bible in the language of a guest is better, but they only ask for this when there is none
        if not languages or not translation.can_translate(item, ('songs', 'custom', 'bibles')):
            return
        slides = translation.get_slides(item)
        for code in languages:
            key = (translation.get_key([line for lines in slides for line in lines]), code)
            if time.monotonic() - self.attempts.get(key, -RETRY_TIME) >= RETRY_TIME:
                self.attempts[key] = time.monotonic()
                self.translate_slides(slides, code, lambda: None, is_quiet=True)

    def _start_next_job(self):
        """
        Translate the next text, if nothing else is being translated
        """
        if self.current_job or not self.jobs:
            return
        self.current_job = self.jobs.popleft()
        slides, sources, language, service, _, _ = self.current_job
        # Some of it could be there in the meantime
        missing = [(lines, source) for lines, source in zip(slides, sources) if not self.store.get(lines, language)]
        if not missing:
            self._on_finished('')
            return
        slides, sources = zip(*missing)
        worker = TranslationWorker(service, self.store, slides, sources, language, self.get_glossary())
        run_thread(worker, TRANSLATE_THREAD, can_start=False, queued_connections=[(worker.finished, self._on_finished)])
        # The slides come first
        self.application.worker_threads[TRANSLATE_THREAD]['thread'].start(QtCore.QThread.Priority.LowestPriority)

    @QtCore.Slot(str)
    def _on_finished(self, error):
        """
        A text has been translated

        :param error: What went wrong, or an empty text
        """
        _, _, language, _, on_ready, is_quiet = self.current_job
        if TRANSLATE_THREAD in self.application.worker_threads:
            # The next one can start when the thread is gone
            self.next_timer.start()
        else:
            self.current_job = None
            QtCore.QTimer.singleShot(0, self._start_next_job)
        if error:
            self.log_error(f'Translation into {language} failed: {error}')
            self.main_window.show_status_message(translate('OpenLP.TranslationManager', 'The translation has failed.'))
            self.failed_languages.add(language)
            if not is_quiet:
                tell('translation-failed', error=error)
            return
        self.failed_languages.discard(language)
        if not is_quiet:
            self.main_window.show_status_message(translate('OpenLP.TranslationManager', 'The translation is ready.'))
        self.translations_changed.emit()
        on_ready()

    def _go_on(self):
        """
        Start the next job once the thread of the last one is gone
        """
        if TRANSLATE_THREAD in self.application.worker_threads:
            self.next_timer.start()
        else:
            self.current_job = None
            self._start_next_job()

    def _ask_for_package(self, slides, language, on_ready, pairs):
        """
        The language package is missing: download it, or use the internet this time
        """
        self.asked_languages.add(language)
        if language in self.package_boxes:
            # It is still waiting for an answer
            self.package_boxes[language].raise_()
            return
        size = translation.get_download_size(pairs) // 1000000
        name = translation.get_language_name(language)
        box = QtWidgets.QMessageBox(QtWidgets.QMessageBox.Icon.Question,
                                    translate('OpenLP.TranslationManager', 'Translation'), '', parent=self.main_window)
        roles = QtWidgets.QMessageBox.ButtonRole
        download_button = None
        if translation.is_local_available() and size:
            box.setText(translate('OpenLP.TranslationManager', 'The language package to translate into {language} has '
                                  'not been downloaded yet.\n\nIt is about {size} MB and has to be downloaded once. '
                                  'Then you can translate without a connection.').format(language=name, size=size))
            download_button = box.addButton(translate('OpenLP.TranslationManager', 'Download'), roles.AcceptRole)
        else:
            box.setText(translate('OpenLP.TranslationManager', 'This text can not be translated into {language} on '
                                  'this computer.').format(language=name))
        online_button = box.addButton(translate('OpenLP.TranslationManager', 'Use the internet this time'),
                                      roles.ActionRole)
        box.setInformativeText(translate('OpenLP.TranslationManager', 'If you use the internet, the words are sent to '
                                         'MyMemory, a free service which does not need an account.'))
        box.addButton(QtWidgets.QMessageBox.StandardButton.Cancel)
        self.package_boxes[language] = box

        def on_clicked(button):
            """Do what the user has chosen"""
            if button is online_button:
                self.translate_slides(slides, language, on_ready, service_name='mymemory')
            elif button is download_button:
                self.download(pairs, lambda: self.translate_slides(slides, language, on_ready))

        box.buttonClicked.connect(on_clicked)
        box.finished.connect(lambda: self.package_boxes.pop(language, None))
        # The live controls can be used in the meantime
        show_beside(box)

    def download(self, pairs, on_ready=None):
        """
        Download language packages

        :param pairs: The packages, like ["it-en"]
        :param on_ready: Called when they are there
        """
        if DOWNLOAD_THREAD in self.application.worker_threads:
            self.main_window.toasts.show(
                translate('OpenLP.TranslationManager', 'Another language package is being downloaded.'))
            return
        self.progress_dialog = QtWidgets.QProgressDialog(
            translate('OpenLP.TranslationManager', 'Downloading the language package...'),
            translate('OpenLP.TranslationManager', 'Cancel'), 0, 100,
            QtWidgets.QApplication.activeModalWidget() or self.main_window)
        self.progress_dialog.setWindowTitle(translate('OpenLP.TranslationManager', 'Translation'))
        self.progress_dialog.setMinimumDuration(0)
        self.progress_dialog.setAutoClose(False)
        self.progress_dialog.setAutoReset(False)
        worker = translation.PackageDownloadWorker(pairs)
        self.progress_dialog.canceled.connect(worker.stop, QtCore.Qt.ConnectionType.DirectConnection)
        self.on_downloaded = on_ready
        run_thread(worker, DOWNLOAD_THREAD, queued_connections=[
            (worker.progress, self.progress_dialog.setValue), (worker.finished, self._on_download_finished)])
        self.progress_dialog.show()

    @QtCore.Slot(bool)
    def _on_download_finished(self, is_ready):
        """
        The packages have been downloaded

        :param is_ready: They are ready to be used
        """
        was_canceled = self.progress_dialog.wasCanceled()
        self.progress_dialog.canceled.disconnect()
        self.progress_dialog.close()
        self.progress_dialog.deleteLater()
        self.progress_dialog = None
        self.packages_changed.emit()
        if is_ready:
            if self.on_downloaded:
                self.on_downloaded()
        elif not was_canceled:
            self.main_window.error_message(
                translate('OpenLP.TranslationManager', 'Translation'),
                translate('OpenLP.TranslationManager', 'The language package could not be downloaded. Check the '
                          'connection and the free space, and try again.'))

    def get_languages(self):
        """
        The languages of the menu: the ones the user has ticked, and the usual one for the songs in other languages
        """
        languages = list(self.settings.value('translation/languages'))
        usual_language = self.get_source_language([])
        if usual_language not in languages and usual_language in translation.get_languages():
            languages.append(usual_language)
        return languages

    def get_installed_languages(self):
        """
        The languages which can be translated without a connection, from the language of the songs. That language itself
        is there when songs in English can be translated into it.
        """
        source = self.get_source_language([])
        folder = Path(translation.get_packages_path())
        if not folder.is_dir():
            return []
        return [code for code in translation.get_languages()
                if all(translation.is_installed(pair) for pair in translation.get_package_route(source, code))]
