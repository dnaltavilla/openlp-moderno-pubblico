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
The :mod:`~openlp.core.widgets.logo` module shows the logo over what the audience sees, and lets the user place it
"""
from pathlib import Path

from PySide6 import QtCore, QtGui, QtWidgets

from openlp.core.common import get_images_filter
from openlp.core.common.i18n import UiStrings, translate
from openlp.core.common.registry import Registry
from openlp.core.lib.logo import LEAST_WIDTH, MOST_WIDTH, PROJECTOR, check_place, get_logo, get_rect, load_picture
from openlp.core.ui import HideMode
from openlp.core.ui.icons import UiIcons
from openlp.core.widgets.dialogs import FileDialog
from openlp.core.widgets.partsplacer import PartsPlacer
from openlp.core.widgets.stylegallery import paint_scene

PREVIEW_WIDTH = 400


class LogoOverlay(QtWidgets.QWidget):
    """
    The logo over a window. Whatever is below it gets the clicks.
    """
    def __init__(self, parent, name=PROJECTOR):
        """
        :param parent: The window
        :param name: Whose logo it is
        """
        super().__init__(parent)
        self.name = name
        self.logo = None
        self.picture = QtGui.QImage()
        self.is_wanted = True
        self.setAttribute(QtCore.Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setAttribute(QtCore.Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setFocusPolicy(QtCore.Qt.FocusPolicy.NoFocus)
        self.hide()
        self.load()

    def get_area(self):
        """
        Get the place of the whole screen
        """
        return QtCore.QRect(QtCore.QPoint(0, 0), self.parentWidget().size())

    def load(self):
        """
        The user has chosen another logo or another place
        """
        self.logo = get_logo(Registry().get('settings'), self.name)
        self.picture = load_picture(self.logo)
        self.update_place()

    def set_wanted(self, is_wanted):
        """
        Show it, or hide it together with what is below it
        """
        self.is_wanted = is_wanted
        self.update_place()
        if self.name == PROJECTOR and self.parentWidget():
            Registry().execute('projector_logo_changed')

    def is_possible(self):
        """
        Is there nothing else which shows it at the same place?
        """
        return self.is_wanted

    def follow(self):
        """
        Hide together with the screen. A video hides the page which is above it, but not the logo.
        """
        for name, function in self._get_functions():
            Registry().register_function(name, function)

    def stop_following(self):
        """
        The window is closed
        """
        for name, function in self._get_functions():
            Registry().remove_function(name, function)

    def _get_functions(self):
        return (('live_display_hide', self.on_hide), ('live_display_show', self.on_show), ('logo_changed', self.load))

    def on_hide(self, mode=HideMode.Screen):
        """
        The screen is hidden. With only the theme the logo stays.
        """
        self.set_wanted(mode == HideMode.Theme)

    def on_show(self):
        """
        The screen is there again
        """
        self.set_wanted(True)

    def update_place(self):
        """
        Go to the right place on a screen which can have another size now
        """
        area = self.get_area()
        is_visible = self.is_possible() and not self.picture.isNull() and not area.isEmpty()
        if is_visible:
            rect = get_rect(self.logo, self.picture.size(), area.size()).toRect()
            self.setGeometry(rect.translated(area.topLeft()))
        self.setVisible(is_visible)
        if is_visible:
            self.raise_()
            self.update()

    def paintEvent(self, event):
        """
        Draw the logo
        """
        ratio = self.devicePixelRatioF()
        small = self.picture.scaled(self.size() * ratio, QtCore.Qt.AspectRatioMode.IgnoreAspectRatio,
                                    QtCore.Qt.TransformationMode.SmoothTransformation)
        painter = QtGui.QPainter(self)
        painter.setOpacity(self.logo['opacity'] / 100)
        painter.drawImage(QtCore.QRectF(self.rect()), small)
        painter.end()


class LogoWindow(LogoOverlay):
    """
    The logo over a window which is drawn by the graphics card, where nothing else can be drawn
    """
    def __init__(self, get_screen):
        """
        :param get_screen: A function which gets the place of the screen
        """
        self.get_screen = get_screen
        super().__init__(None)
        self.setWindowFlags(QtCore.Qt.WindowType.FramelessWindowHint | QtCore.Qt.WindowType.Tool |
                            QtCore.Qt.WindowType.WindowStaysOnTopHint |
                            QtCore.Qt.WindowType.WindowTransparentForInput |
                            QtCore.Qt.WindowType.WindowDoesNotAcceptFocus)
        self.setAttribute(QtCore.Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setAttribute(QtCore.Qt.WidgetAttribute.WA_QuitOnClose, False)
        Registry().register_function('logo_changed', self.load)
        Registry().register_function('projector_logo_changed', self.update_place)

    def remove(self):
        """
        It is not needed any more
        """
        Registry().remove_function('logo_changed', self.load)
        Registry().remove_function('projector_logo_changed', self.update_place)
        self.close()
        self.deleteLater()

    def is_possible(self):
        """
        While the page with the slides is on the screen it has the logo, and it is above this one
        """
        live_controller = Registry().get('live_controller')
        display = live_controller.display if live_controller else None
        return self.is_wanted and not (display and display.logo and display.logo.is_wanted)

    def get_area(self):
        """
        Get the place of the whole screen
        """
        return self.get_screen()

    def load(self):
        """
        It is not shown before somebody asks for it
        """
        if self.logo is None:
            self.is_wanted = False
        super().load()


class LogoPlacer(PartsPlacer):
    """
    Shows a screen on which the logo can be moved and resized. It keeps its shape.
    """
    def __init__(self, parent=None):
        super().__init__(parent)
        self.logo_size = QtCore.QSize()
        self.screen_size = QtCore.QSize(1920, 1080)

    def change(self, grip, place, x, y, is_snapping=False):
        """
        Move the logo, or change its size from one of its sides
        """
        if grip == (0, 0):
            old = self.places[0]
            self.blockSignals(True)
            super().change(grip, place, x, y, is_snapping)
            self.blockSignals(False)
            self.places[0], new = old, self.places[0]
            result = [new[0], new[1], place[2], place[3]]
        else:
            left, top, width, height = place
            shape = width / height if height else 1
            wanted = width + x * grip[0] if grip[0] else width + y * grip[1] * shape
            # The opposite side stays where it is
            most = 100 - left if grip[0] >= 0 else left + width
            most = min(most, (100 - top if grip[1] >= 0 else top + height) * shape)
            new_width = min(max(wanted, LEAST_WIDTH), most)
            result = [left + (width - new_width if grip[0] < 0 else 0),
                      top + ((width - new_width) / shape if grip[1] < 0 else 0), new_width]
        result = check_place(*result[:3], self.logo_size, self.screen_size)
        if result != self.places[0]:
            self.places[0] = result
            self.places_changed.emit()
        self.update()


class LogoWidget(QtWidgets.QWidget):
    """
    The options of a logo
    """
    def __init__(self, name, parent=None):
        """
        :param name: Whose logo it is
        :param parent: The parent widget
        """
        super().__init__(parent)
        self.name = name
        self.path = ''
        self.is_loading = False
        layout = QtWidgets.QVBoxLayout(self)
        self.enabled_check_box = QtWidgets.QCheckBox(translate('OpenLP.LogoWidget', 'Show a logo'), self)
        self.choose_button = QtWidgets.QPushButton(
            UiIcons().picture, translate('OpenLP.LogoWidget', 'Choose the Picture...'), self)
        row = QtWidgets.QHBoxLayout()
        row.addWidget(self.enabled_check_box)
        row.addStretch()
        row.addWidget(self.choose_button)
        layout.addLayout(row)
        self.placer = LogoPlacer(self)
        self.placer.setAccessibleName(translate('OpenLP.LogoWidget', 'Place of the logo'))
        layout.addWidget(self.placer, 0, QtCore.Qt.AlignmentFlag.AlignHCenter)
        self.help_label = QtWidgets.QLabel(self)
        self.help_label.setWordWrap(True)
        layout.addWidget(self.help_label)
        grid = QtWidgets.QGridLayout()
        self.spin_boxes = {}
        for index, (key, text, least, most) in enumerate((
                ('left', translate('OpenLP.LogoWidget', 'From the left:'), 0, 100),
                ('top', translate('OpenLP.LogoWidget', 'From the top:'), 0, 100),
                ('width', translate('OpenLP.LogoWidget', 'Width:'), LEAST_WIDTH, MOST_WIDTH),
                ('opacity', translate('OpenLP.LogoWidget', 'Opacity:'), 5, 100))):
            spin_box = QtWidgets.QDoubleSpinBox(self)
            spin_box.setRange(least, most)
            spin_box.setDecimals(0 if key == 'opacity' else 1)
            spin_box.setSuffix(' %')
            spin_box.valueChanged.connect(self.on_value_changed)
            label = QtWidgets.QLabel(text, self)
            label.setBuddy(spin_box)
            grid.addWidget(label, 0, index)
            grid.addWidget(spin_box, 1, index)
            self.spin_boxes[key] = spin_box
        layout.addLayout(grid)
        layout.addStretch()
        self.picture = QtGui.QImage()
        self.enabled_check_box.toggled.connect(self.on_enabled)
        self.choose_button.clicked.connect(self.on_choose_clicked)
        self.placer.places_changed.connect(self.on_place_changed)

    def get_logo(self):
        """
        Get what the user has chosen
        """
        left, top, width, _ = self.placer.places[0] if self.placer.places else \
            [self.spin_boxes[key].value() for key in ('left', 'top', 'width')] + [0]
        return {'enabled': self.enabled_check_box.isChecked() and bool(self.path), 'path': self.path, 'left': left,
                'top': top, 'width': width, 'opacity': round(self.spin_boxes['opacity'].value())}

    def load(self, logo, screen_size):
        """
        Show the settings

        :param logo: The settings of the logo
        :param QtCore.QSize screen_size: The size of the screen
        """
        self.placer.screen_size = screen_size
        self.is_loading = True
        self.path = logo['path'] if Path(logo['path']).is_file() else ''
        self.enabled_check_box.setChecked(logo['enabled'] and bool(self.path))
        self.is_loading = False
        self.set_picture(logo)

    def set_picture(self, logo):
        """
        Show a logo at its place

        :param logo: The settings of the logo
        """
        self.picture = load_picture({**logo, 'enabled': True, 'path': self.path})
        if self.picture.isNull():
            self.path = ''
        self.placer.logo_size = self.picture.size()
        self.set_values(check_place(logo['left'], logo['top'], logo['width'], self.placer.logo_size,
                                    self.placer.screen_size), logo['opacity'])

    def set_values(self, place, opacity):
        """
        Show another place

        :param place: The left, the top, the width and the height in percent
        :param opacity: The opacity in percent
        """
        self.is_loading = True
        for key, value in zip(('left', 'top', 'width', 'opacity'), (*place[:3], opacity)):
            self.spin_boxes[key].setValue(value)
        self.is_loading = False
        is_on = self.enabled_check_box.isChecked() and bool(self.path)
        self.placer.set_places([place], is_on)
        for spin_box in self.spin_boxes.values():
            spin_box.setEnabled(is_on)
        self.help_label.setText(
            translate('OpenLP.LogoWidget', 'Drag the logo to move it, or its corners to change its size.') if is_on else
            translate('OpenLP.LogoWidget', 'The logo stays over songs, pictures and videos. It disappears together '
                                           'with the screen.'))
        self.draw()

    def draw(self):
        """
        Draw the screen with the logo
        """
        ratio = self.devicePixelRatioF()
        size = QtCore.QSizeF(self.placer.screen_size)
        size.scale(PREVIEW_WIDTH * ratio, PREVIEW_WIDTH * 9 / 16 * ratio, QtCore.Qt.AspectRatioMode.KeepAspectRatio)
        image = QtGui.QImage(size.toSize(), QtGui.QImage.Format.Format_RGB32)
        painter = QtGui.QPainter(image)
        painter.setRenderHint(QtGui.QPainter.RenderHint.SmoothPixmapTransform)
        paint_scene(painter, QtCore.QRectF(image.rect()))
        if self.placer.is_active and not self.picture.isNull():
            rect = get_rect(self.get_logo(), self.picture.size(), image.size()).toRect()
            painter.setOpacity(self.spin_boxes['opacity'].value() / 100)
            painter.drawImage(rect, self.picture.scaled(rect.size(), QtCore.Qt.AspectRatioMode.IgnoreAspectRatio,
                                                        QtCore.Qt.TransformationMode.SmoothTransformation))
        painter.end()
        pixmap = QtGui.QPixmap.fromImage(image)
        pixmap.setDevicePixelRatio(ratio)
        self.placer.set_picture(pixmap)

    def on_enabled(self, is_enabled):
        """
        Without a picture there is nothing to show, so the user is asked for one
        """
        if self.is_loading:
            return
        if is_enabled and not self.path:
            self.on_choose_clicked()
            if not self.path:
                self.enabled_check_box.setChecked(False)
                return
        self.set_values(self.placer.places[0], self.spin_boxes['opacity'].value())

    def on_choose_clicked(self):
        """
        Let the user choose a picture
        """
        path, _ = FileDialog.getOpenFileName(self, translate('OpenLP.LogoWidget', 'Choose the Picture'), None,
                                             f'{get_images_filter()};;{UiStrings().AllFiles} (*)')
        if not path:
            return
        old_path, self.path = self.path, str(path)
        logo = {**self.get_logo(), 'path': str(path)}
        if load_picture({**logo, 'enabled': True}).isNull():
            self.path = old_path
            QtWidgets.QMessageBox.warning(self, translate('OpenLP.LogoWidget', 'Logo'),
                                          translate('OpenLP.LogoWidget', 'This picture can not be read.'))
            return
        self.is_loading = True
        self.enabled_check_box.setChecked(True)
        self.is_loading = False
        self.set_picture(logo)

    def on_place_changed(self):
        """
        The logo was moved with the mouse or with the keys
        """
        self.set_values(self.placer.places[0], self.spin_boxes['opacity'].value())

    def on_value_changed(self):
        """
        The user has written a number
        """
        if self.is_loading:
            return
        self.set_values(check_place(*(self.spin_boxes[key].value() for key in ('left', 'top', 'width')),
                                    self.placer.logo_size, self.placer.screen_size),
                        self.spin_boxes['opacity'].value())
