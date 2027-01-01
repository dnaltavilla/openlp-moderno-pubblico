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
Short messages in a corner of the main window, which go away by themselves. They are for what the user only has to know;
problems and decisions stay where they belong.
"""
from PySide6 import QtCore, QtWidgets

from openlp.core.common.i18n import translate
from openlp.core.ui.icons import UiIcons

# How long a message stays, in milliseconds
SHOW_TIME = 5000
MARGIN = 16
MOST_WIDTH = 380


class Toast(QtWidgets.QFrame):
    """
    One message. It is a part of the window, so the audience never sees it.
    """
    closed = QtCore.Signal()

    def __init__(self, parent, text):
        """
        :param parent: The main window
        :param text: The message
        """
        super().__init__(parent)
        self.setObjectName('toast')
        # Not all the platforms draw the background of a frame which lies above others
        self.setAttribute(QtCore.Qt.WidgetAttribute.WA_StyledBackground)
        layout = QtWidgets.QHBoxLayout(self)
        layout.setContentsMargins(14, 8, 8, 8)
        self.label = QtWidgets.QLabel(text, self)
        # It can have the name of a device, which somebody else has written
        self.label.setTextFormat(QtCore.Qt.TextFormat.PlainText)
        self.label.setWordWrap(True)
        layout.addWidget(self.label, 1)
        self.close_button = QtWidgets.QToolButton(self)
        self.close_button.setIcon(UiIcons().close)
        self.close_button.setAutoRaise(True)
        self.close_button.setFocusPolicy(QtCore.Qt.FocusPolicy.NoFocus)
        self.close_button.setToolTip(translate('OpenLP.Toasts', 'Close'))
        self.close_button.setAccessibleName(self.close_button.toolTip())
        self.close_button.clicked.connect(self.closed)
        layout.addWidget(self.close_button, 0, QtCore.Qt.AlignmentFlag.AlignTop)
        self.timer = QtCore.QTimer(self, singleShot=True, interval=SHOW_TIME)
        self.timer.timeout.connect(self.closed)
        self.timer.start()

    def enterEvent(self, event):
        """
        Who is reading it has time
        """
        self.timer.stop()
        super().enterEvent(event)

    def leaveEvent(self, event):
        """
        It goes away later
        """
        self.timer.start()
        super().leaveEvent(event)


class Toasts(QtCore.QObject):
    """
    Shows the messages one above the other
    """
    def __init__(self, window):
        """
        :param window: The main window
        """
        super().__init__(window)
        self.window = window
        self.toasts = {}
        window.installEventFilter(self)

    def show(self, text):
        """
        Show a message. The same one is never there twice, it only stays longer.

        :param text: The message
        """
        if text in self.toasts:
            self.toasts[text].timer.start()
            return
        toast = self.toasts[text] = Toast(self.window, text)
        toast.closed.connect(lambda: self.remove(text))
        self.place()
        toast.show()

    def remove(self, text):
        """
        Take a message away

        :param text: The message
        """
        toast = self.toasts.pop(text, None)
        if toast:
            toast.hide()
            toast.deleteLater()
            self.place()

    def place(self):
        """
        Put them in the lower right corner, above the status bar
        """
        bar = self.window.statusBar()
        bottom = self.window.height() - MARGIN - (bar.height() if bar.isVisible() else 0)
        for toast in reversed(self.toasts.values()):
            width = min(MOST_WIDTH, toast.sizeHint().width(), max(120, self.window.width() - 2 * MARGIN))
            height = max(toast.minimumSizeHint().height(), toast.heightForWidth(width))
            toast.setGeometry(self.window.width() - width - MARGIN, bottom - height, width, height)
            toast.raise_()
            bottom -= height + 8

    def eventFilter(self, window, event):
        """
        They stay in the corner
        """
        if event.type() == QtCore.QEvent.Type.Resize and self.toasts:
            self.place()
        return super().eventFilter(window, event)
