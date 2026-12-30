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
The :mod:`listpreviewwidget` is a widget that lists the slides in the slide controller.
It is based on a QTableWidget but represents its contents in list form.
"""
from pathlib import Path

from PySide6 import QtCore, QtGui, QtWidgets

from openlp.core.common.i18n import UiStrings
from openlp.core.common.mixins import RegistryProperties
from openlp.core.common.platform import is_win
from openlp.core.common.registry import Registry
from openlp.core.lib.serviceitem import ItemCapabilities, ServiceItem
from openlp.core.widgets.layouts import AspectRatioLayout
from openlp.core.widgets.slideeditor import SlideEditor, save_without_editor
from openlp.core.widgets.verseprogress import PROGRESS_ROLE, STEP_ROLE, ProgressDelegate, VerseHeader, \
    draw_rail_joint, get_progress_text, goes_on


SCROLL_HINT = {
    0: QtWidgets.QAbstractItemView.ScrollHint.EnsureVisible,
    1: QtWidgets.QAbstractItemView.ScrollHint.PositionAtTop,
    2: QtWidgets.QAbstractItemView.ScrollHint.PositionAtCenter,
    3: QtWidgets.QAbstractItemView.ScrollHint.PositionAtBottom
}

# So near to the edge of a list it goes on while something is dragged
SCROLL_MARGIN = 24


def handle_mime_data_urls(mime_data):
    """
    Process the data from a drag and drop operation.

    :param QtCore.QMimeData mime_data: The mime data from the drag and drop opperation.
    :return: A list of file paths that were dropped
    :rtype: list[Path]
    """
    file_paths = []
    for url in mime_data.urls():
        local_path = Path(url.toLocalFile())
        if local_path.is_file():
            file_paths.append(local_path)
        elif local_path.is_dir():
            for path in local_path.iterdir():
                file_paths.append(path)
    return file_paths


def remove_url_prefix(filename):
    """
    Remove the "file://" URL prefix

    :param str filename: The filename that may have a file URL prefix
    :returns str: The file name without the file URL prefix
    """
    return filename.replace('file://', '')


class ListPreviewWidget(QtWidgets.QTableWidget, RegistryProperties):
    """
    A special type of QTableWidget which lists the slides in the slide controller

    :param parent:
    :param screen_ratio:
    """
    resize_event = QtCore.Signal()

    def __init__(self, parent, screen_ratio):
        """
        Initializes the widget to default state.

        An empty ``ServiceItem`` is used by default. replace_service_manager_item() needs to be called to make this
        widget display something.
        """
        super().__init__(parent)
        self._setup(screen_ratio)

    def _setup(self, screen_ratio):
        """
        Set up the widget
        """
        self.setColumnCount(1)
        self.horizontalHeader().setVisible(False)
        self.setColumnWidth(0, self.parent().width())
        self.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectionBehavior.SelectRows)
        self.setSelectionMode(QtWidgets.QAbstractItemView.SelectionMode.SingleSelection)
        self.setEditTriggers(QtWidgets.QAbstractItemView.EditTrigger.NoEditTriggers)
        self.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setAlternatingRowColors(True)
        self.setItemDelegate(ProgressDelegate(self))
        self.setVerticalHeader(VerseHeader(self))
        self.verticalHeader().show()
        # Initialize variables.
        self.chosen_slide = None
        self.service_item = ServiceItem()
        self.screen_ratio = screen_ratio
        self.auto_row_height = 100
        # The editor of the text, and the row where it is
        self.editor = None
        self.editor_row = -1
        # Connect signals
        self.verticalHeader().sectionResized.connect(self.row_resized)

    def resizeEvent(self, event):
        """
        Overloaded method from QTableWidget. Will recalculate the layout.
        """
        super().resizeEvent(event)
        self.__recalculate_layout()
        self.resize_event.emit()

    def __recalculate_layout(self):
        """
        Recalculates the layout of the table widget. It will set height and width
        of the table cells. QTableWidget does not adapt the cells to the widget size on its own.
        """
        self.setColumnWidth(0, self.viewport().width())
        if self.service_item:
            # Sort out songs, bibles, etc.
            if self.service_item.is_text():
                self.resizeRowsToContents()
            # Sort out image heights.
            else:
                height = self.viewport().width() // self.screen_ratio
                max_img_row_height = self.settings.value('advanced/slide max height')
                # Adjust for row height cap if in use.
                if isinstance(max_img_row_height, int):
                    if 0 < max_img_row_height < height:
                        height = max_img_row_height
                    elif max_img_row_height < 0:
                        # If auto setting, show that number of slides, or if the resulting slides too small, 100px.
                        # E.g. If setting is -4, 4 slides will be visible, unless those slides are < 100px high.
                        self.auto_row_height = max(self.viewport().height() / (-1 * max_img_row_height), 100)
                        height = min(height, self.auto_row_height)
                # Apply new height to slides
                for slide_index in range(len(self.service_item.slides)):
                    self.setRowHeight(slide_index, int(height))

    def mousePressEvent(self, event):
        """
        The right button only opens the menu. The selected slide is the one on the screen, and has to stay selected.
        """
        if event.button() == QtCore.Qt.MouseButton.RightButton:
            event.accept()
            return
        super().mousePressEvent(event)

    def start_editing(self, row, text, save):
        """
        Edit the text of a slide right in the list

        :param row: The row of the slide
        :param text: The text to edit, which is the one of the complete verse
        :param save: Called with the new text. Returns an error message, or None when the text has been saved.
        :return: The editor
        """
        self.stop_editing()
        editor = SlideEditor(text, save, self)
        self.editor, self.editor_row = editor, row
        # Otherwise Qt selects the next slide when the focus leaves the editor
        self.setTabKeyNavigation(False)
        editor.finished.connect(self.stop_editing)
        editor.height_changed.connect(self._resize_editor_row)
        self.setCellWidget(row, 0, editor)
        self._resize_editor_row()
        # The label of the hint only knows its width now
        QtCore.QTimer.singleShot(0, editor, self._resize_editor_row)
        editor.text_edit.setFocus()
        return editor

    def finish_editing(self):
        """
        Save what has been typed, before something else is edited

        :return: False if it could not be saved and the editor is still open
        """
        if self.editor:
            self.editor.on_save()
        return self.editor is None

    def stop_editing(self):
        """
        Show the slide again, instead of its editor
        """
        editor, row = self.editor, self.editor_row
        self.editor, self.editor_row = None, -1
        if editor:
            editor.is_finished = True
            has_focus = editor.text_edit.hasFocus()
            if has_focus:
                self.setFocus()
            # It is only deleted later
            editor.hide()
            self.setTabKeyNavigation(True)
            self.removeCellWidget(row, 0)
            self.resizeRowToContents(row)

    def _resize_editor_row(self):
        """
        Show all of the text while it is typed
        """
        if self.editor:
            self.setRowHeight(self.editor_row, self.editor.sizeHint().height())
            self.scrollTo(self.model().index(self.editor_row, 0))

    def paintEvent(self, event):
        """
        Overloaded method from QTableWidget. The parts of a verse have no line of the grid between them.
        """
        super().paintEvent(event)
        painter = None
        for row in range(max(0, self.rowAt(0)), self.rowCount()):
            bottom = self.rowViewportPosition(row) + self.rowHeight(row) - 1
            if bottom > self.viewport().height():
                break
            if goes_on(self.model().index(row, 0).data(PROGRESS_ROLE)):
                painter = painter or QtGui.QPainter(self.viewport())
                color = QtGui.QPalette.ColorRole.Base
                painter.fillRect(QtCore.QRect(0, bottom, self.viewport().width(), 1), self.palette().color(color))
                draw_rail_joint(painter, self.palette(), bottom)
        if painter:
            painter.end()

    def _get_slide_name(self, row):
        """
        Get what tells a slide from the others: the item, and the verse
        """
        slides = self.service_item.display_slides if self.service_item and self.service_item.is_text() else []
        if not 0 <= row < len(slides):
            return None
        return self.service_item.name, self.service_item.edit_id, slides[row]['verse']

    def row_resized(self, row, old_height, new_height):
        """
        Will scale non-image slides.
        """
        # Only for non-text slides when row height cap in use
        max_img_row_height = self.settings.value('advanced/slide max height')
        if self.service_item.is_text() or not isinstance(max_img_row_height, int) or max_img_row_height == 0:
            return
        # Get and validate label widget containing slide & adjust max width
        try:
            self.cellWidget(row, 0).children()[1].setMaximumWidth(new_height * self.screen_ratio)
        except Exception:
            return

    def screen_size_changed(self, screen_ratio):
        """
        This method is called whenever the live screen size changes, which then makes a layout recalculation necessary

        :param screen_ratio: The new screen ratio
        """
        self.screen_ratio = screen_ratio
        self.__recalculate_layout()

    def clear_list(self):
        """
        Clear the preview list
        :return:
        """
        if self.editor:
            editor_state = self.editor.take_state()
            self.editor, self.editor_row = None, -1
            if editor_state:
                QtCore.QTimer.singleShot(0, lambda: save_without_editor(editor_state))
        self.setRowCount(0)
        self.clear()

    def replace_service_item(self, service_item, width, slide_number):
        """
        Replace the current preview items with the ones in service_item and display the given slide

        :param service_item: The service item to insert
        :param width: The width of the column
        :param slide_number: The slide number to pre-select
        """
        # The list can be filled again while the user types, for example because a translation is ready
        editor_row, editor_slide = self.editor_row, self._get_slide_name(self.editor_row)
        editor_state = self.editor.take_state() if self.editor else None
        self.editor, self.editor_row = None, -1
        self.service_item = service_item
        self.setRowCount(0)
        self.clear_list()
        row = 0
        text = []
        slides = self.service_item.display_slides if self.service_item.is_text() else self.service_item.slides
        for slide_index, slide in enumerate(slides):
            self.setRowCount(self.slide_count() + 1)
            item = QtWidgets.QTableWidgetItem()
            slide_height = 0
            if self.service_item.is_text():
                if slide['verse']:
                    # These tags are already translated.
                    verse_def = slide['verse']
                    verse_def = '%s%s' % (verse_def[0], verse_def[1:])
                    two_line_def = '%s\n%s' % (verse_def[0], verse_def[1:])
                    row = two_line_def
                else:
                    row += 1
                translation = slide.get('translation')
                item.setText(f"{slide['text']}\n\n{translation}" if translation else slide['text'])
                if 'progress' in slide:
                    item.setData(PROGRESS_ROLE, (slide['part'], slide['parts'], slide['progress']))
                    item.setToolTip(get_progress_text(slide['part'], slide['parts']))
            else:
                label = QtWidgets.QLabel()
                label.setContentsMargins(4, 4, 4, 4)
                label.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
                if not self.service_item.is_media():
                    label.setScaledContents(True)
                if self.service_item.is_command():
                    if self.service_item.is_capable(ItemCapabilities.HasThumbnails):
                        pixmap = QtGui.QPixmap(str(slide['thumbnail']))
                    else:
                        if isinstance(slide['image'], QtGui.QIcon):
                            pixmap = slide['image'].pixmap(QtCore.QSize(32, 32))
                        else:
                            pixmap = QtGui.QPixmap(str(slide['image']))
                else:
                    pixmap = QtGui.QPixmap(str(slide['path']))
                if pixmap.height() > 0:
                    pixmap_ratio = pixmap.width() / pixmap.height()
                else:
                    pixmap_ratio = 1
                label.setPixmap(pixmap)
                container = QtWidgets.QWidget()
                layout = AspectRatioLayout(container, pixmap_ratio)
                layout.setContentsMargins(0, 0, 0, 0)
                layout.addWidget(label)
                container.setLayout(layout)
                slide_height = width // self.screen_ratio
                max_img_row_height = self.settings.value('advanced/slide max height')
                if isinstance(max_img_row_height, int):
                    if 0 < max_img_row_height < slide_height:
                        slide_height = max_img_row_height
                    elif max_img_row_height < 0:
                        # If auto setting, show that number of slides, or if the resulting slides too small, 100px.
                        # E.g. If setting is -4, 4 slides will be visible, unless those slides are < 100px high.
                        self.auto_row_height = max(self.viewport().height() / (-1 * max_img_row_height), 100)
                        slide_height = min(slide_height, self.auto_row_height)
                self.setCellWidget(slide_index, 0, container)
                row += 1
            # The parts of a verse have its name only once
            text.append('' if slide.get('part', 1) > 1 else str(row))
            self.setItem(slide_index, 0, item)
            if slide_height:
                # First set the height to 1 and then to the right height. This makes the item display correctly.
                # If this is not done, sometimes the image item is displayed as blank.
                self.setRowHeight(slide_index, 1)
                self.setRowHeight(slide_index, int(slide_height))
        self.setVerticalHeaderLabels(text)
        if self.service_item.is_text():
            self.resizeRowsToContents()
        self.setColumnWidth(0, self.viewport().width())
        self.change_slide(slide_number)
        if editor_state:
            if editor_slide == self._get_slide_name(editor_row):
                self.start_editing(editor_row, editor_state['text'], editor_state['save']).restore_state(editor_state)
            else:
                QtCore.QTimer.singleShot(0, lambda: save_without_editor(editor_state))

    def choose_slide(self, slide):
        """
        The user has clicked a slide, so the list does not scroll on to the next one

        :param slide: The row
        """
        self.chosen_slide = slide

    def change_slide(self, slide):
        """
        Switches to the given row.
        """
        if slide != self.chosen_slide:
            self.chosen_slide = None
        # Retrieve setting. A slide which the user has clicked is where the user is looking, so the list stays there.
        auto_scrolling = self.settings.value('advanced/autoscrolling') if self.chosen_slide is None else \
            {'dist': 0, 'pos': 0}
        # Check if auto-scroll disabled (None) and validate value as dict containing 'dist' and 'pos'
        # 'dist' represents the slide to scroll to relative to the new slide (-1 = previous, 0 = current, 1 = next)
        # 'pos' represents the vert position of of the slide (0 = in view, 1 = top, 2 = middle, 3 = bottom)
        if not (isinstance(auto_scrolling, dict) and 'dist' in auto_scrolling and 'pos' in auto_scrolling and
                isinstance(auto_scrolling['dist'], int) and isinstance(auto_scrolling['pos'], int)):
            self.selectRow(slide)
            return
        # prevent scrolling past list bounds
        scroll_to_slide = slide + auto_scrolling['dist']
        if scroll_to_slide < 0:
            scroll_to_slide = 0
        if scroll_to_slide >= self.slide_count():
            scroll_to_slide = self.slide_count() - 1
        # Scroll to item if possible.
        self.scrollToItem(self.item(scroll_to_slide, 0), SCROLL_HINT[auto_scrolling['pos']])
        self.selectRow(slide)

    def set_step(self, row, text):
        """
        Show which lines of a slide are in the livestream

        :param row: The number of the slide
        :param text: What to show, or an empty text
        """
        for number in range(self.rowCount()):
            item = self.item(number, 0)
            wanted = text if number == row else ''
            if item and (item.data(STEP_ROLE) or '') != wanted:
                item.setData(STEP_ROLE, wanted)

    def current_slide_number(self):
        """
        Returns the position of the currently active item. Will return -1 if the widget is empty.
        """
        return super(ListPreviewWidget, self).currentRow()

    def slide_count(self):
        """
        Returns the number of slides this widget holds.
        """
        return super(ListPreviewWidget, self).rowCount()


class ListWidgetWithDnD(QtWidgets.QListWidget):
    """
    Provide a list widget to store objects and handle drag and drop events
    """
    # Items of this list were dropped on another one of it, see activate_item_drops
    items_dropped = QtCore.Signal(QtWidgets.QListWidgetItem)

    def __init__(self, parent=None, name=''):
        """
        Initialise the list widget
        """
        super().__init__(parent)
        self.mime_data_text = name
        self.accepts_files = False
        self.accepts_items = False
        self.press_position = None
        self.target_item = None
        self.no_results_text = UiStrings().NoResults
        self.setSpacing(1)
        self.setSelectionMode(QtWidgets.QAbstractItemView.SelectionMode.ExtendedSelection)
        self.setAlternatingRowColors(True)
        self.setContextMenuPolicy(QtCore.Qt.ContextMenuPolicy.CustomContextMenu)

    def activateDnD(self):
        """
        Activate DnD of widget
        """
        self.accepts_files = True
        self.setAcceptDrops(True)
        self.setDragDropMode(QtWidgets.QAbstractItemView.DragDropMode.DragDrop)
        Registry().register_function(('%s_dnd' % self.mime_data_text), self.parent().handle_mime_data)

    def activate_item_drops(self):
        """
        Items can be dropped on another item of this list
        """
        self.accepts_items = True
        self.setAcceptDrops(True)
        self.setDragDropMode(QtWidgets.QAbstractItemView.DragDropMode.DragDrop)

    def _get_target(self, event):
        """
        Get the item where the selected ones can be dropped, or None. A click with an unsteady hand is no drop.
        """
        if not self.accepts_items or event.source() is not self:
            return None
        position = event.position().toPoint()
        if self.press_position is not None and \
                (position - self.press_position).manhattanLength() < 2 * QtWidgets.QApplication.startDragDistance():
            return None
        item = self.itemAt(position)
        return item if item is not None and not item.isSelected() else None

    def _set_target(self, item):
        """
        Show where the items would be dropped
        """
        if item is not self.target_item:
            self.target_item = item
            self.viewport().update()

    def clear(self, search_while_typing=False):
        """
        Re-implement clear, so that we can customise feedback when using 'Search as you type'

        :param search_while_typing: True if we want to display the customised message
        :return: None
        """
        if search_while_typing:
            self.no_results_text = UiStrings().ShortResults
        else:
            self.no_results_text = UiStrings().NoResults
        self.target_item = None
        super().clear()

    def mouseMoveEvent(self, event):
        """
        Drag and drop event does not care what data is selected as the recipient will use events to request the data
        move just tell it what plugin to call
        """
        if event.buttons() != QtCore.Qt.MouseButton.LeftButton:
            event.ignore()
            return
        if not self.selectedItems():
            event.ignore()
            return
        self.press_position = event.position().toPoint()
        drag = QtGui.QDrag(self)
        mime_data = QtCore.QMimeData()
        drag.setMimeData(mime_data)
        mime_data.setText(self.mime_data_text)
        drag.exec(QtCore.Qt.DropAction.CopyAction)

    def dragEnterEvent(self, event):
        """
        When something is dragged into this object, check if you should be able to drop it in here.
        """
        if self.accepts_files and event.mimeData().hasUrls() or self.accepts_items and event.source() is self:
            event.accept()
        else:
            event.ignore()

    def dragMoveEvent(self, event):
        """
        Make an object droppable, and set it to copy the contents of the object, not move it.
        """
        self._set_target(self._get_target(event))
        if self.accepts_files and event.mimeData().hasUrls() or self.target_item is not None:
            event.setDropAction(QtCore.Qt.DropAction.CopyAction)
            event.accept()
        else:
            event.ignore()
        if self.accepts_items and event.source() is self:
            # Go on with the list when the mouse is at its edge
            height, y = self.viewport().height(), event.position().y()
            step = -1 if y < SCROLL_MARGIN else 1 if y > height - SCROLL_MARGIN else 0
            self.verticalScrollBar().setValue(self.verticalScrollBar().value() + step)

    def dragLeaveEvent(self, event):
        """
        The items are not dropped here
        """
        self._set_target(None)
        event.accept()

    def dropEvent(self, event):
        """
        Receive drop event check if it is a file and process it if it is.

        :param event:  Handle of the event pint passed
        """
        target = self._get_target(event)
        self._set_target(None)
        if self.accepts_files and event.mimeData().hasUrls():
            event.setDropAction(QtCore.Qt.DropAction.CopyAction)
            event.accept()
            file_paths = handle_mime_data_urls(event.mimeData())
            Registry().execute('{mime_data}_dnd'.format(mime_data=self.mime_data_text),
                               {'file_paths': file_paths})
        elif target is not None:
            event.setDropAction(QtCore.Qt.DropAction.CopyAction)
            event.accept()
            # The mouse is only free again after the drag, and then a question can be asked
            QtCore.QTimer.singleShot(0, self, lambda: self.items_dropped.emit(target))
        else:
            event.ignore()

    def allItems(self):
        """
        An generator to list all the items in the widget

        :return: a generator
        """
        for row in range(self.count()):
            yield self.item(row)

    def paintEvent(self, event):
        """
        Re-implement paintEvent so that we can add 'No Results' text when the listWidget is empty.

        :param event: A QPaintEvent
        :return: None
        """
        super().paintEvent(event)
        if self.target_item is not None:
            painter = QtGui.QPainter(self.viewport())
            painter.setPen(QtGui.QPen(self.palette().highlight().color(), 2))
            painter.drawRect(self.visualItemRect(self.target_item).adjusted(1, 1, -1, -1))
            painter.end()
        if not self.count():
            viewport = self.viewport()
            painter = QtGui.QPainter(viewport)
            font = QtGui.QFont()
            font.setItalic(True)
            painter.setFont(font)
            painter.drawText(QtCore.QRect(0, 0, viewport.width(), viewport.height()),
                             (QtCore.Qt.AlignmentFlag.AlignHCenter | QtCore.Qt.TextFlag.TextWordWrap),
                             self.no_results_text)


class TreeWidgetWithDnD(QtWidgets.QTreeWidget):
    """
    Provide a tree widget to store objects and handle drag and drop events
    """
    def __init__(self, parent=None, name=''):
        """
        Initialise the tree widget
        """
        super(TreeWidgetWithDnD, self).__init__(parent)
        self.mime_data_text = name
        self.allow_internal_dnd = False
        self.header().close()
        self.default_indentation = self.indentation()
        self.setIndentation(0)
        self.setAnimated(True)

    def activateDnD(self):
        """
        Activate DnD of widget
        """
        self.setAcceptDrops(True)
        self.setDragDropMode(QtWidgets.QAbstractItemView.DragDropMode.DragDrop)
        Registry().register_function(('%s_dnd' % self.mime_data_text), self.parent().handle_mime_data)
        Registry().register_function(('%s_dnd_internal' % self.mime_data_text), self.parent().dnd_move_internal)

    def mouseMoveEvent(self, event):
        """
        Drag and drop event does not care what data is selected as the recipient will use events to request the data
        move just tell it what plugin to call

        :param event: The event that occurred
        """
        if event.buttons() != QtCore.Qt.MouseButton.LeftButton:
            event.ignore()
            return
        if not self.selectedItems():
            event.ignore()
            return
        drag = QtGui.QDrag(self)
        mime_data = QtCore.QMimeData()
        drag.setMimeData(mime_data)
        mime_data.setText(self.mime_data_text)
        drag.exec(QtCore.Qt.DropAction.CopyAction)

    def dragEnterEvent(self, event):
        """
        Receive drag enter event, check if it is a file or internal object and allow it if it is.

        :param event:  The event that occurred
        """
        if event.mimeData().hasUrls():
            event.accept()
        elif self.allow_internal_dnd:
            event.accept()
        else:
            event.ignore()

    def dragMoveEvent(self, event):
        """
        Receive drag move event, check if it is a file or internal object and allow it if it is.

        :param event: The event that occurred
        """
        QtWidgets.QTreeWidget.dragMoveEvent(self, event)
        if event.mimeData().hasUrls():
            event.setDropAction(QtCore.Qt.DropAction.CopyAction)
            event.accept()
        elif self.allow_internal_dnd:
            event.setDropAction(QtCore.Qt.DropAction.CopyAction)
            event.accept()
        else:
            event.ignore()

    def dropEvent(self, event):
        """
        Receive drop event, check if it is a file or internal object and process it if it is.

        :param event: Handle of the event pint passed
        """
        # If we are on Windows, OpenLP window will not be set on top. For example, user can drag images to Library and
        # the folder stays on top of the group creation box. This piece of code fixes this issue.
        if is_win():
            self.setWindowState(self.windowState() & ~QtCore.Qt.WindowState.WindowMinimized |
                                QtCore.Qt.WindowState.WindowActive)
            self.setWindowState(QtCore.Qt.WindowState.WindowNoState)
        if event.mimeData().hasUrls():
            event.setDropAction(QtCore.Qt.DropAction.CopyAction)
            event.accept()
            file_paths = handle_mime_data_urls(event.mimeData())
            Registry().execute('%s_dnd' % self.mime_data_text,
                               {'file_paths': file_paths, 'target': self.itemAt(event.pos())})
        elif self.allow_internal_dnd:
            event.setDropAction(QtCore.Qt.DropAction.CopyAction)
            event.accept()
            Registry().execute('%s_dnd_internal' % self.mime_data_text, self.itemAt(event.pos()))
        else:
            event.ignore()

    # Convenience methods for emulating a QListWidget. This helps keeping MediaManagerItem simple.
    def addItem(self, item):
        self.addTopLevelItem(item)

    def count(self):
        return self.topLevelItemCount()

    def item(self, index):
        return self.topLevelItem(index)
