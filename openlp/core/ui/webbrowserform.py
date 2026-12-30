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
The web browser of OpenLP, to take songs and images from the web.
"""
import json
import logging

from PySide6 import QtCore, QtWebChannel, QtWebEngineCore, QtWebEngineWidgets, QtWidgets

from openlp.core.common.applocation import AppLocation
from openlp.core.common.i18n import LanguageManager, translate
from openlp.core.common.mixins import RegistryProperties
from openlp.core.common.registry import Registry
from openlp.core.lib.webimport import IMAGE_BUTTON_SCRIPT, LOW_RESOLUTION_WIDTH, TEXT_SCRIPT, WebImageWorker
from openlp.core.threading import is_thread_finished, run_thread
from openlp.core.ui.icons import UiIcons
from openlp.core.widgets.dialogs import fit_to_screen

log = logging.getLogger(__name__)

INNARI_URL = 'https://innari.it/innari/'
# Innari.it also searches in the words of the songs when this option is on. It is set once: after that the site
# remembers what the user has chosen.
INNARI_SEARCH_SCRIPT = """
if (/^(www\\.)?innari\\.it$/.test(location.hostname)) {
  try {
    if (!localStorage.getItem('openlpSearchInWords')) {
      localStorage.setItem('openlpSearchInWords', '1');
      document.cookie = 'cercaNelCorpo=true; path=/; max-age=31536000; SameSite=Lax';
      const last = JSON.parse(localStorage.getItem('innari2026LastSearch') || 'null');
      if (last && last.settings) {
        last.settings.body = true;
        localStorage.setItem('innari2026LastSearch', JSON.stringify(last));
      }
    }
  } catch (error) { /* The user can still choose it in the page */ }
}
"""
IMAGE_SEARCH_URL = 'https://www.google.com/search'
IMAGE_THREAD = 'web_image'
SCRIPT_WORLD = QtWebEngineCore.QWebEngineScript.ScriptWorldId.ApplicationWorld


def get_image_search_url(text, is_free_only):
    """
    Get the address of an image search

    :param text: What to search for
    :param is_free_only: Only look for images with a Creative Commons licence
    """
    query = QtCore.QUrlQuery()
    query.addQueryItem('udm', '2')
    query.addQueryItem('q', QtCore.QUrl.toPercentEncoding(text).data().decode())
    if is_free_only:
        query.addQueryItem('tbs', 'il:cl')
    url = QtCore.QUrl(IMAGE_SEARCH_URL)
    url.setQuery(query)
    return url


def get_web_browser():
    """
    Get the browser without showing it
    """
    form = Registry().get('web_browser_form') if Registry().has('web_browser_form') else None
    if form is None:
        form = WebBrowserForm(Registry().get('main_window'))
        Registry().register('web_browser_form', form)
    return form


def open_web_browser(url=None, is_image_search=False):
    """
    Show the browser. There is only one, and it stays open beside OpenLP.

    :param url: The page to open
    :param is_image_search: Put the cursor in the image search
    """
    form = get_web_browser()
    form.show()
    form.raise_()
    form.activateWindow()
    if url:
        form.web_view.load(QtCore.QUrl(url))
    if is_image_search:
        form.search_edit.setFocus()
        form.search_edit.selectAll()
    return form


class PageBridge(QtCore.QObject):
    """
    The only thing the script in the pages can call
    """
    image_requested = QtCore.Signal(list, str)

    @QtCore.Slot(str, str)
    def import_image(self, sources, name):
        """
        Ask to import an image

        :param sources: The addresses of the image, as JSON
        :param name: The description of the image
        """
        try:
            sources = json.loads(sources)
        except ValueError:
            return
        if isinstance(sources, list):
            self.image_requested.emit([source for source in sources if isinstance(source, str)], name)


class BrowserPage(QtWebEngineCore.QWebEnginePage):
    """
    A page which only opens web addresses
    """
    def acceptNavigationRequest(self, url, navigation_type, is_main_frame):
        return not is_main_frame or url.scheme() in ('http', 'https', 'about')

    def javaScriptConsoleMessage(self, level, message, line_number, source_id):
        """
        The messages of the web sites are of no use in the log
        """


class BrowserView(QtWebEngineWidgets.QWebEngineView):
    """
    Opens the links for a new window in this one
    """
    def createWindow(self, window_type):
        return self


class WebBrowserForm(QtWidgets.QWidget, RegistryProperties):
    """
    A simple browser with buttons to import what is on the page
    """
    def __init__(self, parent=None):
        super().__init__(parent, QtCore.Qt.WindowType.Window)
        self.setup_profile()
        self.setup_ui()

    def setup_profile(self):
        """
        Set up a browser profile of its own, so that the logins last but have nothing to do with the display of OpenLP
        """
        folder = str(AppLocation.get_directory(AppLocation.CacheDir) / 'web_browser')
        self.profile = QtWebEngineCore.QWebEngineProfile('openlp_browser', self)
        self.profile.setPersistentStoragePath(folder)
        self.profile.setCachePath(folder)
        self.profile.setPersistentCookiesPolicy(
            QtWebEngineCore.QWebEngineProfile.PersistentCookiesPolicy.ForcePersistentCookies)
        channel_file = QtCore.QFile(':/qtwebchannel/qwebchannel.js')
        channel_file.open(QtCore.QIODevice.OpenModeFlag.ReadOnly)
        channel_script = channel_file.readAll().data().decode()
        channel_file.close()
        script = QtWebEngineCore.QWebEngineScript()
        script.setName('openlp_images')
        script.setWorldId(SCRIPT_WORLD)
        script.setInjectionPoint(QtWebEngineCore.QWebEngineScript.InjectionPoint.DocumentReady)
        script.setSourceCode(channel_script + IMAGE_BUTTON_SCRIPT % {
            'label': json.dumps('+ ' + translate('OpenLP.WebBrowserForm', 'Import'))})
        self.profile.scripts().insert(script)
        script = QtWebEngineCore.QWebEngineScript()
        script.setName('innari_search')
        script.setInjectionPoint(QtWebEngineCore.QWebEngineScript.InjectionPoint.DocumentCreation)
        script.setSourceCode(INNARI_SEARCH_SCRIPT)
        self.profile.scripts().insert(script)

    def setup_ui(self):
        """
        Create the widgets
        """
        self.setObjectName('web_browser_form')
        self.setWindowTitle(translate('OpenLP.WebBrowserForm', 'Web Browser'))
        fit_to_screen(self, QtCore.QSize(1100, 760))
        layout = QtWidgets.QVBoxLayout(self)
        self.bridge = PageBridge(self)
        self.bridge.image_requested.connect(self.on_image_requested)
        self.channel = QtWebChannel.QWebChannel(self)
        self.channel.registerObject('openlp', self.bridge)
        self.web_view = BrowserView(self)
        page = BrowserPage(self.profile, self.web_view)
        page.setWebChannel(self.channel, SCRIPT_WORLD)
        self.web_view.setPage(page)
        address_layout = QtWidgets.QHBoxLayout()
        for action, text in (
                (QtWebEngineCore.QWebEnginePage.WebAction.Back, translate('OpenLP.WebBrowserForm', 'Back')),
                (QtWebEngineCore.QWebEnginePage.WebAction.Forward, translate('OpenLP.WebBrowserForm', 'Forward')),
                (QtWebEngineCore.QWebEnginePage.WebAction.Reload, translate('OpenLP.WebBrowserForm', 'Reload'))):
            button = QtWidgets.QToolButton(self)
            page.action(action).setText(text)
            button.setDefaultAction(page.action(action))
            address_layout.addWidget(button)
        self.address_edit = QtWidgets.QLineEdit(self)
        self.address_edit.setObjectName('address_edit')
        self.address_edit.setPlaceholderText(translate('OpenLP.WebBrowserForm', 'Web address'))
        address_layout.addWidget(self.address_edit, 1)
        self.innari_button = QtWidgets.QPushButton('Innari.it', self)
        address_layout.addWidget(self.innari_button)
        # Its songs are in Italian
        self.innari_button.setVisible(LanguageManager.get_language().lower().startswith('it'))
        self.menu_button = QtWidgets.QToolButton(self)
        self.menu_button.setIcon(UiIcons().settings)
        self.menu_button.setToolTip(translate('OpenLP.WebBrowserForm', 'Options'))
        self.menu_button.setPopupMode(QtWidgets.QToolButton.ToolButtonPopupMode.InstantPopup)
        menu = QtWidgets.QMenu(self.menu_button)
        self.forget_action = menu.addAction(translate('OpenLP.WebBrowserForm', 'Log out of all sites'))
        self.menu_button.setMenu(menu)
        address_layout.addWidget(self.menu_button)
        layout.addLayout(address_layout)
        import_layout = QtWidgets.QHBoxLayout()
        self.search_edit = QtWidgets.QLineEdit(self)
        self.search_edit.setObjectName('image_search_edit')
        self.search_edit.setClearButtonEnabled(True)
        self.search_edit.setPlaceholderText(translate('OpenLP.WebBrowserForm', 'Search images with Google'))
        import_layout.addWidget(self.search_edit, 1)
        self.search_button = QtWidgets.QPushButton(translate('OpenLP.WebBrowserForm', 'Search'), self)
        self.search_button.setIcon(UiIcons().search)
        import_layout.addWidget(self.search_button)
        self.free_check_box = QtWidgets.QCheckBox(translate('OpenLP.WebBrowserForm', 'Creative Commons only'), self)
        self.free_check_box.setToolTip(translate(
            'OpenLP.WebBrowserForm', 'Only images whose site says that they have a Creative Commons licence. Check the '
            'licence on the site.'))
        import_layout.addWidget(self.free_check_box)
        import_layout.addStretch()
        self.song_button = QtWidgets.QPushButton(
            translate('OpenLP.WebBrowserForm', 'Create a song from the text'), self)
        self.song_button.setIcon(UiIcons().music)
        self.song_button.setToolTip(translate('OpenLP.WebBrowserForm', 'Uses the text you selected in the page. On '
                                              'Innari.it, without a selection, it uses the open song.'))
        import_layout.addWidget(self.song_button)
        layout.addLayout(import_layout)
        layout.addWidget(self.web_view, 1)
        self.status_label = QtWidgets.QLabel(translate(
            'OpenLP.WebBrowserForm', 'Move the mouse over an image to import it. Only use songs and images you have '
            'the right to use.'), self)
        self.status_label.setObjectName('status_label')
        self.status_label.setWordWrap(True)
        layout.addWidget(self.status_label)
        self.web_view.urlChanged.connect(self.on_url_changed)
        self.web_view.titleChanged.connect(self.on_title_changed)
        self.web_view.loadFinished.connect(self.on_load_finished)
        self.address_edit.returnPressed.connect(self.on_address_entered)
        self.innari_button.clicked.connect(self.on_innari_clicked)
        self.forget_action.triggered.connect(self.on_forget_triggered)
        self.search_edit.returnPressed.connect(self.on_search)
        self.search_button.clicked.connect(self.on_search)
        self.song_button.clicked.connect(self.on_song_clicked)

    def on_url_changed(self, url):
        """
        Show the address of the page, so that the user always knows which site this is
        """
        self.address_edit.setText('' if url.scheme() == 'about' else url.toDisplayString())
        self.address_edit.setCursorPosition(0)

    def on_title_changed(self, title):
        """
        Show the title of the page
        """
        name = translate('OpenLP.WebBrowserForm', 'Web Browser')
        self.setWindowTitle(f'{title} - {name}' if title else name)

    def on_load_finished(self, is_ok):
        """
        Tell when a page cannot be opened
        """
        if not is_ok:
            self.status_label.setText(translate('OpenLP.WebBrowserForm', 'The page could not be opened. Check the '
                                                'address and the internet connection.'))

    def on_address_entered(self):
        """
        Open the address the user typed
        """
        url = QtCore.QUrl.fromUserInput(self.address_edit.text().strip())
        if url.scheme() == 'http' and not self.address_edit.text().strip().lower().startswith('http:'):
            url.setScheme('https')
        if url.isValid() and url.scheme() in ('http', 'https'):
            self.web_view.load(url)
            self.web_view.setFocus()

    def on_innari_clicked(self):
        """
        Open innari.it
        """
        self.web_view.load(QtCore.QUrl(INNARI_URL))

    def on_forget_triggered(self):
        """
        Forget the logins and everything else the sites have stored
        """
        self.profile.cookieStore().deleteAllCookies()
        self.profile.clearHttpCache()
        self.status_label.setText(translate('OpenLP.WebBrowserForm', 'You are logged out of all sites.'))
        self.web_view.reload()

    def on_search(self):
        """
        Search for images
        """
        text = self.search_edit.text().strip()
        if text:
            self.web_view.load(get_image_search_url(text, self.free_check_box.isChecked()))

    @QtCore.Slot(list, str)
    def on_image_requested(self, sources, name):
        """
        Import an image

        :param sources: The addresses of the image, starting from the best one
        :param name: The description of the image
        """
        if Registry().get('images') is None:
            self.status_label.setText(translate('OpenLP.WebBrowserForm', 'The images plugin is disabled.'))
            return
        if not is_thread_finished(IMAGE_THREAD):
            self.status_label.setText(translate('OpenLP.WebBrowserForm', 'Wait for the previous image to be imported.'))
            return
        self.status_label.setText(translate('OpenLP.WebBrowserForm', 'Importing the image...'))
        worker = WebImageWorker(sources, name, AppLocation.get_section_data_path('images') / 'web',
                                self.web_view.url().toString(), self.profile.httpUserAgent())
        run_thread(worker, IMAGE_THREAD, queued_connections=[(worker.finished, self.on_image_saved),
                                                             (worker.failed, self.on_image_failed)])

    @QtCore.Slot(str, int)
    def on_image_saved(self, path, width):
        """
        Add an image which was saved to the library

        :param path: The path of the image
        :param width: The width of the image
        """
        is_new = Registry().get('images').add_web_image(path)
        if not is_new:
            message = translate('OpenLP.WebBrowserForm', 'This image is already in the library.')
        elif width < LOW_RESOLUTION_WIDTH:
            message = translate('OpenLP.WebBrowserForm', 'Image imported, but it is only {width} pixels wide and may '
                                'look blurred. Click the image to open the larger one, then import that.')
        else:
            message = translate('OpenLP.WebBrowserForm',
                                'Image imported: you find it in the "Web" folder of the images.')
        self.status_label.setText(message.format(width=width))

    @QtCore.Slot(str)
    def on_image_failed(self, reason):
        """
        Tell why an image was not imported

        :param reason: The code of the reason
        """
        self.status_label.setText({
            'network': translate('OpenLP.WebBrowserForm', 'The site did not give the image. Try another one.'),
            'size': translate('OpenLP.WebBrowserForm', 'The image is too large.'),
            'disk': translate('OpenLP.WebBrowserForm', 'The image could not be saved on this computer.')
        }.get(reason, translate('OpenLP.WebBrowserForm', 'This image cannot be imported.')))

    def on_song_clicked(self):
        """
        Get the text of the page
        """
        self.web_view.page().runJavaScript(TEXT_SCRIPT, SCRIPT_WORLD, self.on_text_received)

    def on_text_received(self, result):
        """
        Show the text in the form which creates songs

        :param result: The text and the title, as JSON
        """
        try:
            data = json.loads(result)
            text, title = data['text'], data['title']
        except (KeyError, TypeError, ValueError):
            text, title = '', ''
        songs = Registry().get('songs')
        if songs is None:
            self.status_label.setText(translate('OpenLP.WebBrowserForm', 'The songs plugin is disabled.'))
        elif not text:
            self.status_label.setText(translate('OpenLP.WebBrowserForm',
                                                'Select the text of the song in the page first.'))
        elif songs.import_text(text, title, self, self.web_view.url().toString()):
            self.status_label.setText(translate('OpenLP.WebBrowserForm', 'Song saved.'))
