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
The :mod:`~openlp.core.widgets.docks` module contains a customised base dock widget and dock widgets
"""
import logging

from PySide6 import QtCore, QtGui, QtWidgets

from openlp.core.common.i18n import translate
from openlp.core.lib import build_icon
from openlp.core.lib.plugin import StringContent
from openlp.core.ui.icons import UiIcons


log = logging.getLogger(__name__)
# How narrow a panel can become, and how wide it is the first time
MINIMUM_WIDTH = 150
DEFAULT_WIDTH = 300
ICON_SIZE = 18


class DockTitle(QtWidgets.QLabel):
    """
    A title which is cut off when there is no room, so that it does not decide how narrow the panel can be
    """
    def is_shown(self):
        """
        Is it needed? When the panel shares its place with others, its name is already in the tab above.
        """
        dock = getattr(self.parent(), 'dock', None)
        window = dock.parent() if dock else None
        return not (isinstance(window, QtWidgets.QMainWindow) and not dock.isFloating() and
                    any(not other.isHidden() for other in window.tabifiedDockWidgets(dock)))

    def minimumSizeHint(self):
        return QtCore.QSize(20, super().minimumSizeHint().height())

    def paintEvent(self, event):
        if not self.is_shown():
            return
        painter = QtGui.QPainter(self)
        painter.setPen(self.palette().color(QtGui.QPalette.ColorRole.WindowText))
        rect = self.rect()
        dock = getattr(self.parent(), 'dock', None)
        if dock and not dock.windowIcon().isNull():
            size = QtCore.QSize(ICON_SIZE, ICON_SIZE)
            dock.windowIcon().paint(painter, QtCore.QRect(QtCore.QPoint(0, (rect.height() - ICON_SIZE) // 2), size))
            rect.setLeft(ICON_SIZE + 8)
        text = self.fontMetrics().elidedText(self.text(), QtCore.Qt.TextElideMode.ElideRight, rect.width())
        painter.drawText(rect, QtCore.Qt.AlignmentFlag.AlignLeft | QtCore.Qt.AlignmentFlag.AlignVCenter, text)


class DockTitleBar(QtWidgets.QWidget):
    """
    The title of a panel, with the buttons to detach and to close it. The panel is moved by dragging the title.
    """
    def __init__(self, dock):
        """
        :param dock: The panel
        """
        super().__init__(dock)
        self.dock = dock
        self.setObjectName('dock_title_bar')
        layout = QtWidgets.QHBoxLayout(self)
        layout.setContentsMargins(8, 3, 4, 3)
        layout.setSpacing(2)
        self.title_label = DockTitle(dock.windowTitle(), self)
        self.title_label.setObjectName('dock_title')
        layout.addWidget(self.title_label, 1)
        self.float_button = self._add_button(layout, lambda: dock.setFloating(not dock.isFloating()))
        self.close_button = self._add_button(layout, dock.close)
        self.close_button.setIcon(UiIcons().panel_close)
        dock.windowTitleChanged.connect(self.title_label.setText)
        dock.featuresChanged.connect(self.update_buttons)
        dock.topLevelChanged.connect(self.update_buttons)
        self.update_buttons()

    def _add_button(self, layout, function):
        """
        Create one of the buttons
        """
        button = QtWidgets.QToolButton(self)
        button.setObjectName('dock_button')
        button.setAutoRaise(True)
        button.setIconSize(QtCore.QSize(16, 16))
        button.setFixedSize(26, 24)
        button.setFocusPolicy(QtCore.Qt.FocusPolicy.TabFocus)
        button.clicked.connect(function)
        layout.addWidget(button)
        return button

    def paintEvent(self, event):
        """
        A bar like the ones of the library. Without a title only the buttons are there.
        """
        if self.title_label.is_shown():
            option = QtWidgets.QStyleOption()
            option.initFrom(self)
            self.style().drawPrimitive(QtWidgets.QStyle.PrimitiveElement.PE_Widget, option, QtGui.QPainter(self), self)

    def update_buttons(self, *args):
        """
        Show what can be done now. When the panels are locked there is nothing to do.
        """
        features = self.dock.features()
        self.float_button.setVisible(bool(features & QtWidgets.QDockWidget.DockWidgetFeature.DockWidgetFloatable))
        self.close_button.setVisible(bool(features & QtWidgets.QDockWidget.DockWidgetFeature.DockWidgetClosable))
        is_floating = self.dock.isFloating()
        self.float_button.setIcon(UiIcons().panel_dock if is_floating else UiIcons().panel_float)
        texts = {self.float_button: translate('OpenLP.DockWidget', 'Put it back in the window') if is_floating else
                 translate('OpenLP.DockWidget', 'Open in its own window'),
                 self.close_button: translate('OpenLP.DockWidget', 'Close')}
        for button, text in texts.items():
            button.setToolTip(text)
            button.setAccessibleName(text)


class OpenLPDockWidget(QtWidgets.QDockWidget):
    """
    Custom DockWidget class to handle events
    """
    # The user has closed it. It is not sent when it is only behind another panel.
    closed = QtCore.Signal()
    resized = QtCore.Signal()

    def __init__(self, parent=None, name=None, icon=None):
        """
        Initialise the DockWidget
        """
        log.debug('Initialise the %s widget' % name)
        super(OpenLPDockWidget, self).__init__(parent)
        if name:
            self.setObjectName(name)
        if icon:
            self.setWindowIcon(build_icon(icon))
        self.setTitleBarWidget(DockTitleBar(self))
        # What is inside can still ask for more
        self.setMinimumWidth(MINIMUM_WIDTH)

    def resizeEvent(self, event):
        """
        Tell that the panels are somewhere else
        """
        super().resizeEvent(event)
        self.resized.emit()

    def closeEvent(self, event):
        """
        Tell that it has been closed
        """
        super().closeEvent(event)
        if event.isAccepted():
            self.closed.emit()

    def paintEvent(self, event):
        """
        A detached panel needs a border, as it has none from the system
        """
        super().paintEvent(event)
        if self.isFloating():
            painter = QtGui.QPainter(self)
            painter.setPen(self.palette().color(QtGui.QPalette.ColorRole.Mid))
            painter.drawRect(self.rect().adjusted(0, 0, -1, -1))


class MediaDockManager(object):
    """
    Provide a repository for MediaManagerItems
    """
    def __init__(self, media_dock):
        """
        Initialise the media dock
        """
        self.media_dock = media_dock

    def add_item_to_dock(self, media_item):
        """
        Add a MediaManagerItem to the dock
        If the item has been added before, it's silently skipped

        :param media_item: The item to add to the dock
        """
        visible_title = media_item.plugin.get_string(StringContent.VisibleName)
        log.debug('Inserting %s dock' % visible_title['title'])
        match = False
        for dock_index in range(self.media_dock.count()):
            if self.media_dock.widget(dock_index).settings_section == media_item.plugin.name:
                match = True
                break
        if not match:
            self.media_dock.addItem(media_item, media_item.plugin.icon, visible_title['title'])

    def remove_dock(self, media_item):
        """
        Removes a MediaManagerItem from the dock

        :param media_item: The item to add to the dock
        """
        visible_title = media_item.plugin.get_string(StringContent.VisibleName)
        log.debug('remove %s dock' % visible_title['title'])
        for dock_index in range(self.media_dock.count()):
            if self.media_dock.widget(dock_index):
                if self.media_dock.widget(dock_index).settings_section == media_item.plugin.name:
                    self.media_dock.widget(dock_index).setVisible(False)
                    self.media_dock.removeItem(dock_index)
