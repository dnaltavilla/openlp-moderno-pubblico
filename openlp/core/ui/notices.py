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
The :mod:`~openlp.core.ui.notices` module tells the user of the computer why something from a phone or a tablet did not
work, with a button which opens the place where it can be solved.
"""
import logging

from PySide6 import QtCore, QtGui, QtWidgets
from shiboken6 import isValid

from openlp.core.api import access
from openlp.core.api.devices import forget_device, get_name, rename_device
from openlp.core.common.i18n import translate
from openlp.core.common.mixins import RegistryProperties
from openlp.core.common.registry import Registry
from openlp.core.display.screens import ScreenList

log = logging.getLogger(__name__)

# What macOS answers when the user has not allowed to control another program, and where that is changed
NOT_ALLOWED = '-1743'
AUTOMATION_URL = 'x-apple.systempreferences:com.apple.preference.security?Privacy_Automation'
LIBRE_OFFICE_URL = 'https://www.libreoffice.org/download/'
# How often it is looked if a window can be shown, in milliseconds
WAIT_TIME = 1000
# How often it is looked if a device still waits for an answer, in milliseconds
ANSWER_TIME = 500


def tell(code, **values):
    """
    Show a notice on the computer. This can be called from every thread.

    :param code: The code of the notice
    :param values: What belongs to it, for example the name of a plugin
    """
    if Registry().has('notices'):
        Registry().get('notices').requested.emit(code, values)


def is_in_the_way():
    """
    Would a window be seen by the audience? The user has another window than the ones of OpenLP in front.
    """
    controller = Registry().get('live_controller')
    if len(ScreenList()) > 1 or QtWidgets.QApplication.activeWindow() is not None or not controller or \
            not controller.service_item or controller.get_hide_mode() is not None:
        return False
    return controller.is_office_show(controller.service_item) or \
        any(display.is_display and display.isVisible() for display in controller.displays)


class BlockedWindowHelper(QtCore.QObject):
    """
    Keeps a window usable while another one, like the settings, blocks all the others. It is then in front of that one,
    which waits for it. Without such a window it does not stop anything.
    """
    def __init__(self, box):
        """
        :param box: The window
        """
        super().__init__(box)
        self.setObjectName('blocked_window_helper')
        self.box = box
        self.blocker = None
        box.installEventFilter(self)

    def show(self):
        """
        Show the window in front of the one which blocks the others, if there is one
        """
        blocker = QtWidgets.QApplication.activeModalWidget()
        if blocker is not None and blocker is not self.box:
            self._set_blocker(blocker)
            self.box.hide()
            self.box.setWindowModality(QtCore.Qt.WindowModality.ApplicationModal)
        self.box.show()

    def _set_blocker(self, blocker):
        """
        Watch the window which blocks the others
        """
        if self.blocker is not None and isValid(self.blocker):
            self.blocker.removeEventFilter(self)
        self.blocker = blocker
        if blocker is not None:
            blocker.installEventFilter(self)

    def _on_blocked(self):
        """
        Another window has been opened after this one
        """
        blocker = QtWidgets.QApplication.activeModalWidget()
        # Two of these windows wait for each other in the right order
        if not self.box.isVisible() or blocker is None or blocker.findChild(BlockedWindowHelper):
            return
        parent = blocker
        while parent is not None:
            if parent is self.box:
                # This window has opened it, and waits for it
                return
            parent = parent.parent()
        self.show()

    def _on_unblocked(self):
        """
        The other window has gone by itself, so this one must not stop anything any more
        """
        if self.blocker is None or isValid(self.blocker) and self.blocker.isVisible():
            return
        self._set_blocker(None)
        if self.box.isVisible():
            self.box.hide()
            self.box.setWindowModality(QtCore.Qt.WindowModality.NonModal)
            self.show()

    def eventFilter(self, watched, event):
        """
        Find out when the window is blocked, and when it is not any more
        """
        if watched is self.box and event.type() == QtCore.QEvent.Type.WindowBlocked:
            QtCore.QTimer.singleShot(0, self, self._on_blocked)
        elif watched is self.blocker and event.type() == QtCore.QEvent.Type.Hide:
            QtCore.QTimer.singleShot(0, self, self._on_unblocked)
        return False


def show_beside(box):
    """
    Show a window without stopping anything. With only one screen it never covers what the audience sees: it waits until
    the user is back at the window of OpenLP.

    :param box: The window, whose parent is the main window
    """
    box.setModal(False)
    box.setAttribute(QtCore.Qt.WidgetAttribute.WA_DeleteOnClose)
    box.setAttribute(QtCore.Qt.WidgetAttribute.WA_ShowWithoutActivating)
    timer = QtCore.QTimer(box, interval=WAIT_TIME)
    helper = BlockedWindowHelper(box)

    def show():
        """Show it, if nothing is in its way"""
        if is_in_the_way():
            timer.start()
            return
        timer.stop()
        helper.show()

    timer.timeout.connect(show)
    show()


class DeviceNameForm(QtWidgets.QDialog):
    """
    A device has logged in for the first time. The user gives it a name, or sends it away.
    """
    def __init__(self, parent, device_id, name, settings):
        """
        :param parent: The main window
        :param device_id: The id of the device
        :param name: Its name until now, which is the one of the phone if the app has told it
        :param settings: The settings of OpenLP
        """
        super().__init__(parent)
        self.device_id = device_id
        self.settings = settings
        self.setWindowTitle(translate('OpenLP.DeviceNameForm', 'New device'))
        layout = QtWidgets.QVBoxLayout(self)
        self.label = QtWidgets.QLabel(translate(
            'OpenLP.DeviceNameForm', 'A new device has logged in to the web remote and will be remembered. Give it a '
            'name which you recognize.'), self)
        self.label.setWordWrap(True)
        layout.addWidget(self.label)
        name_layout = QtWidgets.QFormLayout()
        self.name_edit = QtWidgets.QLineEdit(name, self)
        self.name_edit.setMaxLength(80)
        self.name_edit.setMinimumWidth(320)
        self.name_edit.selectAll()
        name_layout.addRow(translate('OpenLP.DeviceNameForm', '&Name:'), self.name_edit)
        layout.addLayout(name_layout)
        self.ask_check_box = QtWidgets.QCheckBox(
            translate('OpenLP.DeviceNameForm', '&Ask for the name of every new device'), self)
        self.ask_check_box.setChecked(settings.value('api/ask device name'))
        layout.addWidget(self.ask_check_box)
        self.button_box = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.StandardButton.Save, self)
        self.later_button = self.button_box.addButton(translate('OpenLP.DeviceNameForm', '&Leave it as it is'),
                                                      QtWidgets.QDialogButtonBox.ButtonRole.RejectRole)
        self.remove_button = self.button_box.addButton(translate('OpenLP.DeviceNameForm', '&Remove this device'),
                                                       QtWidgets.QDialogButtonBox.ButtonRole.DestructiveRole)
        self.remove_button.setToolTip(translate('OpenLP.DeviceNameForm', 'It has to log in again.'))
        layout.addWidget(self.button_box)
        self.button_box.accepted.connect(self.accept)
        self.button_box.rejected.connect(self.reject)
        self.remove_button.clicked.connect(self.on_remove_clicked)

    def on_remove_clicked(self):
        """
        The device is not known
        """
        forget_device(self.device_id)
        self.reject()

    def accept(self):
        """
        Keep the name
        """
        rename_device(self.device_id, self.name_edit.text())
        super().accept()

    def done(self, result):
        """
        However the window is closed, the choice about the next devices is kept
        """
        self.settings.setValue('api/ask device name', self.ask_check_box.isChecked())
        super().done(result)


class AccessRequestForm(QtWidgets.QDialog):
    """
    A device wants to be let in. The user compares the number and decides.
    """
    def __init__(self, parent, access_request):
        """
        :param parent: The main window
        :param access_request: The request of the device
        """
        super().__init__(parent)
        self.request_id = access_request.id
        self.setWindowTitle(translate('OpenLP.AccessRequestForm', 'Request for access'))
        layout = QtWidgets.QVBoxLayout(self)
        self.label = QtWidgets.QLabel(translate(
            'OpenLP.AccessRequestForm', 'A device asks to use the web remote. Allow it only if it shows this number:'),
            self)
        self.label.setWordWrap(True)
        layout.addWidget(self.label)
        self.number_label = QtWidgets.QLabel(access_request.number, self)
        self.number_label.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        font = self.number_label.font()
        font.setPointSizeF(max(24.0, font.pointSizeF() * 2.6))
        font.setBold(True)
        self.number_label.setFont(font)
        layout.addWidget(self.number_label)
        name_layout = QtWidgets.QFormLayout()
        self.name_edit = QtWidgets.QLineEdit(access_request.name, self)
        self.name_edit.setMaxLength(80)
        self.name_edit.setMinimumWidth(320)
        name_layout.addRow(translate('OpenLP.DeviceNameForm', '&Name:'), self.name_edit)
        name_layout.addRow(translate('OpenLP.AccessRequestForm', 'Address:'),
                           QtWidgets.QLabel(access_request.address, self))
        layout.addLayout(name_layout)
        self.hint_label = QtWidgets.QLabel(translate(
            'OpenLP.AccessRequestForm', 'It will be able to control the projection, change songs and send files, and '
            'it will be remembered. You can remove it in the settings of the remote interface.'), self)
        self.hint_label.setWordWrap(True)
        layout.addWidget(self.hint_label)
        self.button_box = QtWidgets.QDialogButtonBox(self)
        self.allow_button = self.button_box.addButton(translate('OpenLP.AccessRequestForm', '&Allow'),
                                                      QtWidgets.QDialogButtonBox.ButtonRole.AcceptRole)
        self.refuse_button = self.button_box.addButton(translate('OpenLP.AccessRequestForm', '&Refuse'),
                                                       QtWidgets.QDialogButtonBox.ButtonRole.RejectRole)
        # The key for the next slide must not let anybody in
        self.allow_button.setAutoDefault(False)
        self.refuse_button.setDefault(True)
        self.refuse_button.setFocus()
        layout.addWidget(self.button_box)
        self.button_box.accepted.connect(self.accept)
        self.button_box.rejected.connect(self.reject)
        self.timer = QtCore.QTimer(self, interval=ANSWER_TIME)
        self.timer.timeout.connect(self.check_request)
        self.timer.start()

    def check_request(self):
        """
        The window goes away when the device does not wait any more
        """
        if access.find_waiting(self.request_id) is None:
            self.reject()

    def done(self, result):
        """
        However the window is closed, the device gets an answer. Only the button lets it in.
        """
        self.timer.stop()
        access.decide(self.request_id, result == QtWidgets.QDialog.DialogCode.Accepted, self.name_edit.text())
        super().done(result)


class Notices(QtCore.QObject, RegistryProperties):
    """
    Shows the notices. The same one is never there twice.
    """
    requested = QtCore.Signal(str, dict)

    def __init__(self, parent):
        """
        :param parent: The main window
        """
        super().__init__(parent)
        self.boxes = {}
        # Who has not logged in could ask for these again and again
        self.told_once = set()
        self.new_devices = []
        self.access_requests = []
        self.requested.connect(self.on_requested, QtCore.Qt.ConnectionType.QueuedConnection)

    def get_notice(self, code, values):
        """
        Get what a notice says and what its button does

        :param code: The code of the notice
        :param values: What belongs to it
        :return: The text, the text of the button and its function. The last two can be None.
        """
        if code == 'plugin-off':
            plugin = Registry().get('plugin_manager').get_plugin_by_name(values['plugin'])
            name = plugin.name_strings['singular'] if plugin else values['plugin']
            return translate('OpenLP.Notices', 'A connected device needs the plugin "{name}", which is switched off. '
                             'Choose it in the plugin manager and tick "Active".').format(name=name), \
                translate('OpenLP.Notices', 'Open the plugin manager'), \
                lambda: self.main_window.show_plugin(values['plugin'])
        if code == 'no-office':
            return translate('OpenLP.Notices', 'A PowerPoint file can not be shown, as neither PowerPoint nor '
                             'LibreOffice was found on this computer. LibreOffice is free. Start OpenLP again after '
                             'you have installed it.'), \
                translate('OpenLP.Notices', 'Open the page of LibreOffice'), \
                lambda: QtGui.QDesktopServices.openUrl(QtCore.QUrl(LIBRE_OFFICE_URL))
        if code == 'office-failed' and NOT_ALLOWED in values['reason']:
            return translate('OpenLP.Notices', 'A PowerPoint file could not be opened, as macOS does not allow OpenLP '
                             'to control PowerPoint. Open the system '
                             'settings, Privacy & Security, Automation, and switch on PowerPoint below OpenLP. '
                             'Then choose the file again.'), \
                translate('OpenLP.Notices', 'Open the system settings'), \
                lambda: QtGui.QDesktopServices.openUrl(QtCore.QUrl(AUTOMATION_URL))
        if code == 'office-failed':
            return translate('OpenLP.Notices', 'A PowerPoint file could not be opened on this computer. Look whether '
                             'PowerPoint or the system asks for a permission, allow it and choose the file again.\n\n'
                             '{reason}').format(reason=values['reason']), None, None
        if code == 'default-password':
            return translate('OpenLP.Notices', 'A connected device wants to change songs or to present files. This is '
                             'only possible with a password of your own: choose it in the settings of the remote '
                             'interface.'), \
                translate('OpenLP.Notices', 'Choose a password'), lambda: self.open_settings('api_tab')
        if code == 'no-language':
            return translate('OpenLP.Notices', 'A connected device wants a translation, but no language has been '
                             'chosen for it. Tick the languages in the settings.'), \
                translate('OpenLP.Notices', 'Choose the languages'), lambda: self.open_settings('translation_tab')
        if code == 'translation-failed':
            return translate('OpenLP.Notices', 'The translation has failed:\n{error}\n\nCheck the connection, or '
                             'choose another service in the settings.').format(error=values['error']), \
                translate('OpenLP.Notices', 'Open the settings'), lambda: self.open_settings('translation_tab')
        if code == 'not-live':
            return translate('OpenLP.Notices', 'What a connected device has chosen did not go live. Its file could '
                             'have been moved or deleted, or the program which shows it is missing. Try it here, to '
                             'see the reason.'), None, None
        if code == 'screen-share':
            return translate('OpenLP.Notices', 'A connected device wants to share its screen, but this computer can '
                             'not receive it. Look at the address and the port in the window which presents the '
                             'screen.'), \
                translate('OpenLP.Notices', 'Open the window'), self.main_window.tools_screen_share_item.trigger
        return None, None, None

    @QtCore.Slot(str, dict)
    def on_requested(self, code, values):
        """
        Show a notice

        :param code: The code of the notice
        :param values: What belongs to it
        """
        if code == 'new-device':
            self.ask_device_name(values['device'])
            return
        if code == 'access-request':
            self.ask_for_access(values['request'])
            return
        key = (code, values.get('plugin'))
        if key in self.boxes or key in self.told_once:
            return
        if code == 'default-password':
            self.told_once.add(key)
        text, button_text, action = self.get_notice(code, values)
        if not text:
            log.warning('There is no notice %s', code)
            return
        box = QtWidgets.QMessageBox(QtWidgets.QMessageBox.Icon.Information,
                                    translate('OpenLP.Notices', 'Remote devices') if code != 'translation-failed' else
                                    translate('OpenLP.Notices', 'Translation'), text, parent=self.main_window)
        button = box.addButton(button_text, QtWidgets.QMessageBox.ButtonRole.AcceptRole) if button_text else None
        box.addButton(QtWidgets.QMessageBox.StandardButton.Close)
        self.boxes[key] = box

        def on_finished():
            """The user has read it"""
            self.boxes.pop(key, None)
            if button and box.clickedButton() is button:
                # First this window goes away
                QtCore.QTimer.singleShot(0, action)

        box.finished.connect(on_finished)
        show_beside(box)

    def ask_for_access(self, request_id):
        """
        Let the user decide if a device can come in. With more of them there is one window after the other.

        :param request_id: The id of the request
        """
        if any(code == 'access-request' for code, _ in self.boxes):
            self.access_requests.append(request_id)
            return
        access_request = access.find_waiting(request_id)
        if access_request is None:
            # It has gone in the meantime
            self.ask_next_access()
            return
        form = AccessRequestForm(self.main_window, access_request)
        self.boxes['access-request', request_id] = form

        def on_finished():
            """The next one"""
            self.boxes.pop(('access-request', request_id), None)
            self.ask_next_access()

        form.finished.connect(on_finished)
        show_beside(form)
        QtWidgets.QApplication.alert(self.main_window)

    def ask_next_access(self):
        """
        Go on with the devices which have asked in the meantime
        """
        if self.access_requests:
            self.ask_for_access(self.access_requests.pop(0))

    def ask_device_name(self, device_id):
        """
        Let the user give a name to a new device. With more of them there is one window after the other.

        :param device_id: The id of the device
        """
        if any(code == 'new-device' for code, _ in self.boxes):
            self.new_devices.append(device_id)
            return
        name = get_name(device_id)
        if name is None:
            # It has gone in the meantime
            self.ask_next_device()
            return
        form = DeviceNameForm(self.main_window, device_id, name, self.settings)
        self.boxes['new-device', device_id] = form

        def on_finished():
            """The next one"""
            self.boxes.pop(('new-device', device_id), None)
            self.ask_next_device()

        form.finished.connect(on_finished)
        show_beside(form)

    def ask_next_device(self):
        """
        Go on with the devices which have come in the meantime, if the user still wants to be asked
        """
        if not self.settings.value('api/ask device name'):
            self.new_devices.clear()
        if self.new_devices:
            self.ask_device_name(self.new_devices.pop(0))

    def open_settings(self, name):
        """
        Open the settings at the right page

        :param name: The name of the tab in the form
        """
        self.settings_form.exec(getattr(self.settings_form, name).tab_title_visible)
