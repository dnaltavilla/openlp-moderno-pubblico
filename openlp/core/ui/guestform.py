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
The window with the link for the guests
"""
from functools import partial

import qrcode
from PySide6 import QtCore, QtGui, QtWidgets

from openlp.core.common.i18n import translate
from openlp.core.common.mixins import RegistryProperties
from openlp.core.common.registry import Registry
from openlp.core.lib.screenshare import get_addresses
from openlp.core.lib.guests import NO_BIBLE
from openlp.core.lib.translation import get_language_name


def make_qr_code(text, size):
    """
    Make the picture of a QR code

    :param text: What it contains
    :param size: About how many pixels wide it is
    """
    code = qrcode.QRCode(border=4)
    code.add_data(text)
    matrix = code.get_matrix()
    image = QtGui.QImage(len(matrix), len(matrix), QtGui.QImage.Format.Format_RGB32)
    for y, line in enumerate(matrix):
        for x, is_black in enumerate(line):
            image.setPixel(x, y, 0xff000000 if is_black else 0xffffffff)
    scale = max(1, size // len(matrix))
    return image.scaled(len(matrix) * scale, len(matrix) * scale)


class GuestForm(QtWidgets.QDialog, RegistryProperties):
    """
    Switches the page of the guests on, and shows how to get there. The main window can be used in the meantime.
    """
    def __init__(self, parent=None):
        """
        Constructor
        """
        super().__init__(parent, QtCore.Qt.WindowType.WindowSystemMenuHint | QtCore.Qt.WindowType.WindowTitleHint |
                         QtCore.Qt.WindowType.WindowCloseButtonHint)
        self.setObjectName('guest_form')
        self.manager = Registry().get('guest_manager')
        self.setWindowTitle(translate('OpenLP.GuestForm', 'Translation for the Guests'))
        layout = QtWidgets.QVBoxLayout(self)
        help_label = QtWidgets.QLabel(translate(
            'OpenLP.GuestForm', 'The guests follow the live text on their phones, in the language they choose. They '
            'have to be in the same Wi-Fi network. From this page nobody can control OpenLP.'), self)
        help_label.setWordWrap(True)
        layout.addWidget(help_label)
        self.enabled_check_box = QtWidgets.QCheckBox(
            translate('OpenLP.GuestForm', 'Switch on the page for the guests'), self)
        layout.addWidget(self.enabled_check_box)
        self.state_label = QtWidgets.QLabel(self)
        self.state_label.setWordWrap(True)
        layout.addWidget(self.state_label)
        self.link_widget = QtWidgets.QWidget(self)
        link_layout = QtWidgets.QVBoxLayout(self.link_widget)
        link_layout.setContentsMargins(0, 0, 0, 0)
        self.qr_label = QtWidgets.QLabel(self.link_widget)
        self.qr_label.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        link_layout.addWidget(self.qr_label)
        self.address_combo_box = QtWidgets.QComboBox(self.link_widget)
        self.address_combo_box.setToolTip(translate(
            'OpenLP.GuestForm', 'If this computer is in more than one network, choose the one of the guests'))
        link_layout.addWidget(self.address_combo_box)
        button_layout = QtWidgets.QHBoxLayout()
        self.copy_button = QtWidgets.QPushButton(translate('OpenLP.GuestForm', 'Copy link'), self.link_widget)
        button_layout.addWidget(self.copy_button)
        self.save_button = QtWidgets.QPushButton(translate('OpenLP.GuestForm', 'Save QR code...'), self.link_widget)
        self.save_button.setToolTip(translate('OpenLP.GuestForm', 'Save a picture to print, or to show it on a slide'))
        button_layout.addWidget(self.save_button)
        link_layout.addLayout(button_layout)
        layout.addWidget(self.link_widget)
        self.languages_label = QtWidgets.QLabel(self)
        self.languages_label.setWordWrap(True)
        layout.addWidget(self.languages_label)
        self.bibles_group = QtWidgets.QGroupBox(translate('OpenLP.GuestForm', 'Bible verses'), self)
        self.bibles_group.setToolTip(translate(
            'OpenLP.GuestForm', 'When a Bible is live, the guests see the same verses in the Bible of their language'))
        self.bibles_layout = QtWidgets.QFormLayout(self.bibles_group)
        self.bible_combo_boxes = {}
        layout.addWidget(self.bibles_group)
        button_box = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.StandardButton.Close, self)
        self.languages_button = button_box.addButton(translate('OpenLP.GuestForm', 'Languages...'),
                                                     QtWidgets.QDialogButtonBox.ButtonRole.ActionRole)
        button_box.rejected.connect(self.reject)
        layout.addWidget(button_box)
        self.setMinimumWidth(420)
        self.enabled_check_box.clicked.connect(self.manager.set_enabled)
        self.address_combo_box.currentIndexChanged.connect(self.update_qr_code)
        self.copy_button.clicked.connect(self.on_copy_clicked)
        self.save_button.clicked.connect(self.on_save_clicked)
        self.languages_button.clicked.connect(self.on_languages_clicked)
        self.manager.state_changed.connect(self.update_state)

    def showEvent(self, event):
        """
        The network could be another one than the last time
        """
        port = self.settings.value('guests/port')
        self.address_combo_box.clear()
        self.address_combo_box.addItems([f'http://{address}:{port}/' for address in get_addresses()])
        self.load_bibles()
        self.update_state()
        super().showEvent(event)

    def load_bibles(self):
        """
        Show which Bible every language uses
        """
        while self.bibles_layout.rowCount():
            self.bibles_layout.removeRow(0)
        self.bible_combo_boxes = {}
        bibles = self.manager.get_bibles()
        for code, names in sorted(bibles.get_choices().items() if bibles else []):
            combo_box = QtWidgets.QComboBox(self.bibles_group)
            for name in names:
                combo_box.addItem(name, name)
            combo_box.addItem(translate('OpenLP.GuestForm', 'Translate the text'), NO_BIBLE)
            combo_box.setCurrentIndex(max(0, combo_box.findData(bibles.get_bible_name(code) or NO_BIBLE)))
            combo_box.setSizeAdjustPolicy(QtWidgets.QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
            combo_box.setMinimumContentsLength(24)
            combo_box.activated.connect(partial(self.on_bible_chosen, code))
            self.bibles_layout.addRow(get_language_name(code), combo_box)
            self.bible_combo_boxes[code] = combo_box
        self.bibles_group.setVisible(bool(self.bible_combo_boxes))

    def on_bible_chosen(self, code, _index):
        """
        Use another Bible for a language

        :param code: The code of the language
        """
        self.settings.setValue('guests/bibles', {**self.settings.value('guests/bibles'),
                                                 code: self.bible_combo_boxes[code].currentData()})
        self.manager.update_languages()

    def update_state(self):
        """
        Show what is going on
        """
        is_running = self.manager.is_running
        self.enabled_check_box.setChecked(self.settings.value('guests/enabled'))
        self.link_widget.setVisible(is_running and self.address_combo_box.count() > 0)
        if self.manager.error:
            text = translate('OpenLP.GuestForm', 'The page could not be started: {error}').format(
                error=self.manager.error)
        elif not is_running:
            text = ''
        elif not self.address_combo_box.count():
            text = translate('OpenLP.GuestForm', 'This computer is not in a network.')
        else:
            guests = self.manager.guests
            text = translate('OpenLP.GuestForm', 'Guests connected: {count}').format(count=sum(guests.values()))
            names = [f'{get_language_name(code)} {count}' for code, count in guests.most_common() if code]
            if names:
                text += f' ({", ".join(names)})'
        self.state_label.setText(text)
        self.state_label.setVisible(bool(text))
        languages = self.manager.get_languages()
        if languages:
            self.languages_label.setText(translate('OpenLP.GuestForm', 'Languages: {languages}').format(
                languages=', '.join(get_language_name(code) for code in languages)))
        else:
            self.languages_label.setText(translate(
                'OpenLP.GuestForm', 'There are no languages yet. Press "Languages..." to tick them and to download '
                'their packages.'))
        self.fit_height()

    def fit_height(self):
        """
        Make the window as high as what is in it. Qt's adjustSize never makes a window higher than two thirds of the
        screen: on a small one this is less than what is in it, and what was at the bottom before stays visible there.
        """
        self.layout().activate()
        width = max(self.width(), self.minimumWidth())
        self.resize(width, max(self.minimumSizeHint().height(), self.layout().totalHeightForWidth(width)))

    def update_qr_code(self):
        """
        Show the code of the chosen address
        """
        address = self.address_combo_box.currentText()
        self.qr_label.setPixmap(QtGui.QPixmap.fromImage(make_qr_code(address, 260)) if address else QtGui.QPixmap())

    def on_copy_clicked(self):
        """
        Copy the link
        """
        QtWidgets.QApplication.clipboard().setText(self.address_combo_box.currentText())

    def on_save_clicked(self):
        """
        Save the code as a picture
        """
        path, _ = QtWidgets.QFileDialog.getSaveFileName(self, translate('OpenLP.GuestForm', 'Save QR code'),
                                                        'openlp-guests.png', 'PNG (*.png)')
        if path and not make_qr_code(self.address_combo_box.currentText(), 1000).save(path, 'PNG'):
            self.main_window.error_message(self.windowTitle(),
                                           translate('OpenLP.GuestForm', 'The picture could not be saved.'))

    def on_languages_clicked(self):
        """
        Open the settings of the translation
        """
        form = Registry().get('settings_form')
        form.exec(form.translation_tab.tab_title_visible)


def show_guest_form():
    """
    Show the window. There is only one.
    """
    form = Registry().get('guest_form') if Registry().has('guest_form') else None
    if form is None:
        form = GuestForm(Registry().get('main_window'))
        Registry().register('guest_form', form)
    form.show()
    form.raise_()
    form.activateWindow()
    return form
