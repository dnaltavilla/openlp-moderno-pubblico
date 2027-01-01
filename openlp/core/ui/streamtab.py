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
The settings of the livestream
"""
import copy
import html
from functools import partial

from PySide6 import QtCore, QtGui, QtWidgets

from openlp.core.common.i18n import translate
from openlp.core.common.registry import Registry
from openlp.core.lib import ndi, translation
from openlp.core.lib.fonts import get_available_font
from openlp.core.lib.settingstab import SettingsTab
from openlp.core.lib.textoutput import LEAST_SIDE, MOST_SIDE, OPTIONS, RESOLUTIONS, blend, break_lines, check_place, \
    draw, get_places, get_size, get_step_rows, get_style, is_placed, load_styles, split_lines
from openlp.core.ui.icons import UiIcons
from openlp.core.ui.streammanager import KINDS, MOST_OUTPUTS, SHARED_OPTIONS, get_bible_style, get_outputs, \
    save_outputs
from openlp.core.widgets.buttons import ColorButton
from openlp.core.widgets.comboboxes import FontComboBox
from openlp.core.widgets.partsplacer import PartsPlacer
from openlp.core.widgets.stylegallery import CHOICE_SIZE, CHOICE_ZOOM, PictureChoice, StyleGallery, make_picture, \
    paint_scene
from openlp.core.widgets.wheelguard import WheelGuard

PREVIEW_WIDTH = 480
SAMPLE = (['Santo, santo, santo', 'è il Signore Dio', 'tutta la terra', 'canta la tua gloria'],
          ['Holy, holy, holy', 'is the Lord God', 'all the earth', 'sings your glory'],
          ['Canto di esempio', '© Autore'])
# Psalm 23 in two translations which anybody can use: the Riveduta of 1927 and the King James Version
BIBLE_VERSES = (
    ("L'Eterno è il mio pastore, nulla mi manca.", 'The LORD is my shepherd; I shall not want.'),
    ('Egli mi fa giacere in verdeggianti paschi, mi guida lungo le acque chete.',
     'He maketh me to lie down in green pastures: he leadeth me beside the still waters.'),
    ("Egli mi ristora l'anima, mi conduce per sentieri di giustizia, per amor del suo nome.",
     "He restoreth my soul: he leadeth me in the paths of righteousness for his name's sake."),
    ("Quand'anche camminassi nella valle dell'ombra della morte, io non temerei male alcuno, perché tu sei con me.",
     'Yea, though I walk through the valley of the shadow of death, I will fear no evil: for thou art with me.'),
    ('Tu apparecchi davanti a me la mensa al cospetto dei miei nemici; tu ungi il mio capo con olio.',
     'Thou preparest a table before me in the presence of mine enemies: thou anointest my head with oil.'),
    ("Certo, beni e benignità m'accompagneranno tutti i giorni della mia vita.",
     'Surely goodness and mercy shall follow me all the days of my life.'))
# What is easier to understand with a picture of every choice
PICTURES = ['content', 'translation_position', 'parts_layout', 'align', 'valign', 'band']
# The effects which are switched on and off. Their size is zero when they are off.
SWITCHED = ['outline', 'shadow']
SUFFIXES = {
    'fade': ' ms', **dict.fromkeys((
        'line_spacing', 'translation_size', 'footer_size', 'shadow_opacity', 'band_opacity', 'margin_left',
        'margin_right', 'margin_top', 'margin_bottom', 'parts_gap'), ' %'),
    **dict.fromkeys(('max_lines', 'parts', 'parts_from', 'parts_first'), '')}


# How long a text stays in the example of the movement, in milliseconds
MOVEMENT_PAUSE = 1100


def get_sample(style, is_bible):
    """
    Get a text for the examples. When the style divides the text it is long enough for it.

    :param style: The style
    :param is_bible: A verse of the Bible, or a song
    :return: The lines, their translation and the footer
    """
    if not is_bible:
        lines, translated, footer = SAMPLE
        if style['parts'] > 1:
            count = max(len(lines), style['parts_from'], style['parts'])
            lines, translated = ((texts * count)[:count] for texts in (lines, translated))
        return lines, translated, footer
    # In a long text the psalm starts again
    for count in range(2, 60):
        verses = [BIBLE_VERSES[index % len(BIBLE_VERSES)] for index in range(count)]
        lines, translated = break_lines(*([' '.join(texts)] for texts in zip(*verses)), style, get_size(style))
        if style['parts'] < 2 or len(lines) >= style['parts']:
            break
    return lines, translated, [f'Salmi 23:1-{min(count, len(BIBLE_VERSES))}']


def get_presets():
    """
    The styles which are always there
    """
    return {
        translate('OpenLP.StreamTab', 'Two lines at the bottom'): {},
        translate('OpenLP.StreamTab', 'Two lines on a band'): {
            'band': 'wide', 'outline': 0, 'shadow': 0, 'margin_bottom': 0, 'size': 58},
        translate('OpenLP.StreamTab', 'Two lines in a box'): {
            'band': 'text', 'outline': 0, 'shadow': 0, 'band_opacity': 75, 'size': 56},
        translate('OpenLP.StreamTab', 'One line with the translation'): {
            'content': 'both', 'max_lines': 1, 'size': 60, 'band': 'text', 'outline': 0, 'shadow': 0},
        translate('OpenLP.StreamTab', 'Whole verse in the center'): {
            'max_lines': 0, 'valign': 'middle', 'size': 80, 'outline': 3},
        translate('OpenLP.StreamTab', 'Small, on the left'): {
            'align': 'left', 'size': 44, 'bold': False, 'margin_bottom': 8},
        translate('OpenLP.StreamTab', 'Yellow, like at the cinema'): {
            'color': '#ffe14d', 'size': 60, 'outline': 5, 'shadow': 0},
        translate('OpenLP.StreamTab', 'Dark letters on white'): {
            'band': 'text', 'band_color': '#ffffff', 'band_opacity': 90, 'color': '#14202b', 'outline': 0, 'shadow': 0,
            'size': 54, 'translation_color': '#2b62ad'},
        translate('OpenLP.StreamTab', 'At the top'): {'valign': 'top', 'size': 58},
        translate('OpenLP.StreamTab', 'Half above, half below'): {
            'parts': 2, 'parts_from': 2, 'parts_layout': 'edges', 'max_lines': 0, 'size': 58},
        translate('OpenLP.StreamTab', 'Two columns'): {
            'parts': 2, 'parts_from': 2, 'parts_layout': 'columns', 'max_lines': 0, 'size': 48, 'band': 'wide',
            'outline': 0, 'shadow': 0, 'margin_bottom': 0},
        translate('OpenLP.StreamTab', 'Text and translation, line by line'): {
            'content': 'both', 'translation_position': 'line', 'size': 52, 'band': 'text', 'outline': 0, 'shadow': 0}}


class PageTabs(QtWidgets.QTabWidget):
    """
    Pages which are only as high as what is in them, so that nothing empty has to be scrolled
    """
    def __init__(self, parent=None):
        """
        Constructor
        """
        super().__init__(parent)
        self.setSizePolicy(QtWidgets.QSizePolicy.Policy.Expanding, QtWidgets.QSizePolicy.Policy.Fixed)
        self.currentChanged.connect(self.updateGeometry)

    def get_height(self, width=None):
        """
        How high the page which is open has to be, with the names of the pages

        :param width: The width, or None for the one it has now
        """
        page = self.currentWidget()
        if not page:
            return self.tabBar().sizeHint().height()
        # Long texts need more lines when there is less room
        height = max(page.sizeHint().height(), page.minimumSizeHint().height(),
                     page.heightForWidth((width or self.width()) - 8))
        return height + self.tabBar().sizeHint().height() + 8

    def heightForWidth(self, width):
        """
        Qt would take the highest of all the pages
        """
        return self.get_height(width)

    def event(self, event):
        """
        Something in the page has another size now
        """
        if event.type() == QtCore.QEvent.Type.LayoutRequest:
            self.updateGeometry()
        return super().event(event)

    def resizeEvent(self, event):
        """
        The texts have more or less room
        """
        super().resizeEvent(event)
        if event.oldSize().width() != event.size().width():
            self.updateGeometry()

    def sizeHint(self):
        """
        The width of the widest page, the height of this one
        """
        return QtCore.QSize(super().sizeHint().width(), self.get_height())

    def minimumSizeHint(self):
        """
        It is never cut
        """
        return QtCore.QSize(super().minimumSizeHint().width(), self.get_height())


class SizeChooser(QtWidgets.QWidget):
    """
    The size of the picture: a usual one, or any other
    """
    changed = QtCore.Signal()

    def __init__(self, first=None, parent=None):
        """
        Constructor

        :param first: The name of the empty choice, or None without it
        """
        super().__init__(parent)
        layout = QtWidgets.QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.combo_box = QtWidgets.QComboBox(self)
        if first:
            self.combo_box.addItem(first, '')
        for value, text in zip(RESOLUTIONS, (
                translate('OpenLP.StreamTab', 'HD'), translate('OpenLP.StreamTab', 'Full HD (recommended)'),
                translate('OpenLP.StreamTab', '2K'), translate('OpenLP.StreamTab', '4K'),
                translate('OpenLP.StreamTab', 'Vertical, for phones'), translate('OpenLP.StreamTab', 'Square'))):
            self.combo_box.addItem(f'{text}: {value.replace("x", " × ")}', value)
        self.combo_box.addItem(translate('OpenLP.StreamTab', 'Custom...'), 'custom')
        layout.addWidget(self.combo_box, 1)
        self.custom_widget = QtWidgets.QWidget(self)
        custom_layout = QtWidgets.QHBoxLayout(self.custom_widget)
        custom_layout.setContentsMargins(0, 0, 0, 0)
        self.spin_boxes = []
        for text, value in ((translate('OpenLP.StreamTab', 'Width:'), 1920),
                            (translate('OpenLP.StreamTab', 'Height:'), 1080)):
            label = QtWidgets.QLabel(text, self.custom_widget)
            spin_box = QtWidgets.QSpinBox(self.custom_widget)
            spin_box.setRange(LEAST_SIDE, MOST_SIDE)
            spin_box.setSingleStep(2)
            spin_box.setSuffix(' px')
            spin_box.setValue(value)
            # While somebody writes a number it is not ready
            spin_box.setKeyboardTracking(False)
            label.setBuddy(spin_box)
            spin_box.valueChanged.connect(self.changed)
            custom_layout.addWidget(label)
            custom_layout.addWidget(spin_box)
            self.spin_boxes.append(spin_box)
        layout.addWidget(self.custom_widget)
        self.custom_widget.hide()
        self.combo_box.currentIndexChanged.connect(self.on_chosen)

    def on_chosen(self):
        """
        The user has chosen another one
        """
        self.custom_widget.setVisible(self.combo_box.currentData() == 'custom')
        self.changed.emit()

    @property
    def value(self):
        """
        The size, for example "1920x1080". Only even numbers can be sent.
        """
        value = self.combo_box.currentData()
        return 'x'.join(str(box.value() // 2 * 2) for box in self.spin_boxes) if value == 'custom' else value

    @value.setter
    def value(self, value):
        """
        Show a size
        """
        index = self.combo_box.findData(value)
        if index < 0:
            for spin_box, side in zip(self.spin_boxes, value.split('x')):
                spin_box.setValue(int(side))
            index = self.combo_box.findData('custom')
        self.combo_box.setCurrentIndex(index)


class OutputWidget(QtWidgets.QWidget):
    """
    The settings of one output
    """
    def __init__(self, parent=None):
        """
        Constructor
        """
        super().__init__(parent)
        self.styles = {}
        self.is_loading = False
        self.widgets = {}
        # The boxes of the effects, and the sizes which they had before
        self.switches = {}
        self.last_sizes = {}
        self.labels = self.get_labels()
        layout = QtWidgets.QVBoxLayout(self)
        form = QtWidgets.QFormLayout()
        self.enabled_check_box = QtWidgets.QCheckBox(translate('OpenLP.StreamTab', 'Send this output'), self)
        form.addRow(self.enabled_check_box)
        self.name_edit = QtWidgets.QLineEdit(self)
        form.addRow(translate('OpenLP.StreamTab', 'Name of the source:'), self.name_edit)
        self.kind_combo_box = QtWidgets.QComboBox(self)
        for kind, text in zip(KINDS, (
                translate('OpenLP.StreamTab', 'Only the text, with its own style'),
                translate('OpenLP.StreamTab', 'The slides, with the text in the lower part'),
                translate('OpenLP.StreamTab', 'The slides, as in the theme'))):
            self.kind_combo_box.addItem(text, kind)
        form.addRow(translate('OpenLP.StreamTab', 'What it shows:'), self.kind_combo_box)
        self.hide_check_box = QtWidgets.QCheckBox(
            translate('OpenLP.StreamTab', 'Hide it together with the screen'), self)
        form.addRow(self.hide_check_box)
        self.status_label = QtWidgets.QLabel(self)
        self.status_label.setWordWrap(True)
        layout.addLayout(form)
        layout.addWidget(self.status_label)
        self.bible_check_box = QtWidgets.QCheckBox(
            translate('OpenLP.StreamTab', 'The verses of the Bible have their own look'), self)
        self.bible_check_box.setToolTip(translate(
            'OpenLP.StreamTab', 'The songs and all the other texts keep theirs. The output changes by itself, '
            'depending on what is live.'))
        layout.addWidget(self.bible_check_box)
        # Which one of the two looks is shown here
        self.is_bible = False
        self.other_style = None
        # Without an own look yet, the one of the Bible follows the one of the songs
        self.has_own_bible_style = False
        self.side_widget = QtWidgets.QWidget(self)
        side_layout = QtWidgets.QHBoxLayout(self.side_widget)
        side_layout.setContentsMargins(0, 0, 0, 0)
        side_layout.addWidget(QtWidgets.QLabel(translate('OpenLP.StreamTab', 'Now you change the look of:'),
                                               self.side_widget))
        self.side_buttons = QtWidgets.QButtonGroup(self)
        sides = [translate('OpenLP.StreamTab', 'Songs and other texts'),
                 translate('OpenLP.StreamTab', 'Bible verses')]
        for number, text in enumerate(sides):
            button = QtWidgets.QPushButton(text, self.side_widget)
            button.setCheckable(True)
            button.setAutoDefault(False)
            self.side_buttons.addButton(button, number)
            side_layout.addWidget(button)
        side_layout.addStretch()
        layout.addWidget(self.side_widget)
        self.stack = QtWidgets.QStackedWidget(self)
        layout.addWidget(self.stack, 1)
        self.stack.addWidget(self._create_text_page())
        self.stack.addWidget(self._create_slide_page())
        self.kind_combo_box.currentIndexChanged.connect(self.on_kind_changed)
        self.bible_check_box.toggled.connect(self.on_bible_toggled)
        self.side_buttons.idClicked.connect(self.show_side)
        self.on_kind_changed(0)

    def on_kind_changed(self, index):
        """
        The text and the slides have other options
        """
        self.stack.setCurrentIndex(min(index, 1))
        has_bible = self.bible_check_box.isChecked()
        self.side_widget.setVisible(index == 0 and has_bible)
        self.bible_theme_combo_box.setEnabled(has_bible)

    def on_bible_toggled(self, is_checked):
        """
        Give the Bible its own look, or not
        """
        self.on_kind_changed(self.kind_combo_box.currentIndex())
        if self.is_loading:
            return
        if is_checked and not self.has_own_bible_style:
            self.has_own_bible_style = True
            self.other_style = get_bible_style(self.get_style())
        # It is what the user wants to change now
        self.show_side(int(is_checked))

    def show_side(self, side):
        """
        Show the look of the songs or the one of the Bible

        :param side: 0 for the songs, 1 for the Bible
        """
        self.side_buttons.button(side).setChecked(True)
        if bool(side) == self.is_bible:
            return
        style = self.get_style()
        # The size and the speed belong to the output
        other = {**self.other_style, **{name: style[name] for name in SHARED_OPTIONS}}
        self.is_bible, self.other_style, self.style_name = bool(side), style, ''
        self.set_style(other)

    def get_styles(self):
        """
        Get the look of the songs and the one of the Bible
        """
        style = self.get_style()
        text_style, bible_style = (self.other_style, style) if self.is_bible else (style, self.other_style)
        text_style = get_style({**text_style, **{name: style[name] for name in SHARED_OPTIONS}})
        if not self.has_own_bible_style:
            bible_style = None
        return text_style, get_bible_style(text_style, bible_style)

    @staticmethod
    def get_labels():
        """
        The names of the options, and of their choices
        """
        return {
            'content': (translate('OpenLP.StreamTab', 'Show:'), [
                translate('OpenLP.StreamTab', 'Original text'),
                translate('OpenLP.StreamTab', 'Translation'),
                translate('OpenLP.StreamTab', 'Both')]),
            'language': (translate('OpenLP.StreamTab', 'Language of the translation:'), None),
            'translation_position': (translate('OpenLP.StreamTab', 'Position of the translation:'), [
                translate('OpenLP.StreamTab', 'Below the whole text'),
                translate('OpenLP.StreamTab', 'Below every line')]),
            'max_lines': (translate('OpenLP.StreamTab', 'Lines shown together:'), None),
            'overflow': (translate('OpenLP.StreamTab', 'If there are more lines:'), [
                translate('OpenLP.StreamTab', 'Go on with the next ones when you press the arrow'),
                translate('OpenLP.StreamTab', 'Put lines together')]),
            'long_lines': (translate('OpenLP.StreamTab', 'If a line is too long:'), [
                translate('OpenLP.StreamTab', 'Make it smaller'),
                translate('OpenLP.StreamTab', 'Start a new line')]),
            'uppercase': (translate('OpenLP.StreamTab', 'Capital letters'), None),
            'footer': (translate('OpenLP.StreamTab', 'Show title, authors and copyright'), None),
            'parts': (translate('OpenLP.StreamTab', 'Parts of the text:'), None),
            'parts_from': (translate('OpenLP.StreamTab', 'Divide only texts with at least:'), None),
            'parts_layout': (translate('OpenLP.StreamTab', 'Where the parts are:'), [
                translate('OpenLP.StreamTab', 'Top and bottom'),
                translate('OpenLP.StreamTab', 'One below the other'),
                translate('OpenLP.StreamTab', 'Side by side'),
                translate('OpenLP.StreamTab', 'Placed by hand')]),
            'parts_first': (translate('OpenLP.StreamTab', 'Lines in the first part:'), None),
            'parts_gap': (translate('OpenLP.StreamTab', 'Space between the parts:'), None),
            'font': (translate('OpenLP.StreamTab', 'Font:'), None),
            'font_style': (translate('OpenLP.StreamTab', 'Font style:'), None),
            'size': (translate('OpenLP.StreamTab', 'Size:'), None),
            'bold': (translate('OpenLP.StreamTab', 'Bold'), None),
            'italic': (translate('OpenLP.StreamTab', 'Italics'), None),
            'color': (translate('OpenLP.StreamTab', 'Color:'), None),
            'line_spacing': (translate('OpenLP.StreamTab', 'Line spacing:'), None),
            'translation_size': (translate('OpenLP.StreamTab', 'Size of the translation:'), None),
            'translation_color': (translate('OpenLP.StreamTab', 'Color of the translation:'), None),
            'translation_italic': (translate('OpenLP.StreamTab', 'Translation in italics'), None),
            'footer_size': (translate('OpenLP.StreamTab', 'Size of title and authors:'), None),
            'align': (translate('OpenLP.StreamTab', 'Alignment:'), [
                translate('OpenLP.StreamTab', 'Left'),
                translate('OpenLP.StreamTab', 'Center'),
                translate('OpenLP.StreamTab', 'Right')]),
            'valign': (translate('OpenLP.StreamTab', 'Height on the screen:'), [
                translate('OpenLP.StreamTab', 'Top'),
                translate('OpenLP.StreamTab', 'Middle'),
                translate('OpenLP.StreamTab', 'Bottom')]),
            'margin_left': (translate('OpenLP.StreamTab', 'Left margin:'), None),
            'margin_right': (translate('OpenLP.StreamTab', 'Right margin:'), None),
            'margin_top': (translate('OpenLP.StreamTab', 'Top margin:'), None),
            'margin_bottom': (translate('OpenLP.StreamTab', 'Bottom margin:'), None),
            'outline': (translate('OpenLP.StreamTab', 'Outline'), None),
            'outline_color': (translate('OpenLP.StreamTab', 'Color of the outline:'), None),
            'shadow': (translate('OpenLP.StreamTab', 'Shadow'), None),
            'shadow_color': (translate('OpenLP.StreamTab', 'Color of the shadow:'), None),
            'shadow_opacity': (translate('OpenLP.StreamTab', 'Opacity of the shadow:'), None),
            'band': (translate('OpenLP.StreamTab', 'Behind the text:'), [
                translate('OpenLP.StreamTab', 'Nothing'),
                translate('OpenLP.StreamTab', 'Box around the text'),
                translate('OpenLP.StreamTab', 'Band across the picture')]),
            'band_color': (translate('OpenLP.StreamTab', 'Color of the band:'), None),
            'band_opacity': (translate('OpenLP.StreamTab', 'Opacity of the band:'), None),
            'band_padding': (translate('OpenLP.StreamTab', 'Space around the text:'), None),
            'band_radius': (translate('OpenLP.StreamTab', 'Round corners:'), None),
            'background': (translate('OpenLP.StreamTab', 'Background:'), [
                translate('OpenLP.StreamTab', 'Transparent'),
                translate('OpenLP.StreamTab', 'Color, for programs without transparency')]),
            'background_color': (translate('OpenLP.StreamTab', 'Color of the background:'), None),
            'resolution': (translate('OpenLP.StreamTab', 'Size of the output:'), None),
            'rate': (translate('OpenLP.StreamTab', 'Pictures per second:'), None),
            'fade': (translate('OpenLP.StreamTab', 'Fade:'), None)
        }

    def _create_text_page(self):
        """
        The options of the text, with the preview
        """
        page = QtWidgets.QWidget(self)
        layout = QtWidgets.QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        size_layout = QtWidgets.QHBoxLayout()
        size_label = QtWidgets.QLabel(self.labels['resolution'][0], page)
        size_layout.addWidget(size_label)
        self.widgets['resolution'] = SizeChooser(parent=page)
        size_label.setBuddy(self.widgets['resolution'].combo_box)
        self.widgets['resolution'].changed.connect(self.on_option_changed)
        size_layout.addWidget(self.widgets['resolution'], 1)
        layout.addLayout(size_layout)
        self.preview_label = PartsPlacer(page)
        self.preview_label.setAccessibleName(translate('OpenLP.StreamTab', 'Preview'))
        self.preview_label.places_changed.connect(self.on_places_changed)
        layout.addWidget(self.preview_label)
        # While the page with the movement is open, the example goes from a text to the next one all the time
        self.movement_timer = QtCore.QTimer(self, timerType=QtCore.Qt.TimerType.PreciseTimer)
        self.movement_timer.timeout.connect(self.show_movement)
        self.movement_time = QtCore.QElapsedTimer()
        self.movement_pictures = []
        # The places which the user has drawn. They stay here while there are fewer parts or another position.
        self.places = []
        place_layout = QtWidgets.QHBoxLayout()
        parts_label = QtWidgets.QLabel(self.labels['parts'][0], page)
        place_layout.addWidget(parts_label)
        self.widgets['parts'] = QtWidgets.QSpinBox(page)
        self.widgets['parts'].setRange(*OPTIONS['parts'][1])
        self.widgets['parts'].setSpecialValueText(translate('OpenLP.StreamTab', '1 (not divided)'))
        self.widgets['parts'].valueChanged.connect(self.on_option_changed)
        parts_label.setBuddy(self.widgets['parts'])
        place_layout.addWidget(self.widgets['parts'])
        self.place_button = QtWidgets.QPushButton(UiIcons().move_free, '', page)
        self.place_button.clicked.connect(self.on_place_clicked)
        place_layout.addWidget(self.place_button)
        place_layout.addStretch()
        layout.addLayout(place_layout)
        self.place_label = QtWidgets.QLabel(page)
        self.place_label.setWordWrap(True)
        layout.addWidget(self.place_label)
        layout.addWidget(self._create_font_row(page))
        self.gallery = StyleGallery((
            translate('OpenLP.StreamTab', 'Choose a style: click on an example'),
            translate('OpenLP.StreamTab', 'My styles'),
            translate('OpenLP.StreamTab', 'You have not saved a style yet. Change what you want in the other pages, '
                      'then press "Save as my style".')), SAMPLE[:2], page)
        self.gallery.style_chosen.connect(self.on_style_chosen)
        style_layout = QtWidgets.QHBoxLayout()
        self.style_label = QtWidgets.QLabel(page)
        self.style_label.setWordWrap(True)
        style_layout.addWidget(self.style_label, 1)
        self.update_button = QtWidgets.QPushButton(page)
        self.save_button = QtWidgets.QPushButton(translate('OpenLP.StreamTab', 'Save as my style...'), page)
        self.rename_button = QtWidgets.QPushButton(translate('OpenLP.StreamTab', 'Rename...'), page)
        self.delete_button = QtWidgets.QPushButton(translate('OpenLP.StreamTab', 'Delete'), page)
        for button in (self.update_button, self.save_button, self.rename_button, self.delete_button):
            style_layout.addWidget(button)
        layout.addLayout(style_layout)
        # The style from which the user has started
        self.style_name = ''
        # The examples and the options are beside each other, so that the preview above is always near
        tabs = self.option_tabs = PageTabs(page)
        tabs.addTab(self.gallery, translate('OpenLP.StreamTab', 'Styles'))
        groups = [
            (translate('OpenLP.StreamTab', 'Text'), ('content', 'footer'), ('outline', 'shadow_opacity')),
            (translate('OpenLP.StreamTab', 'Split text'), ('parts_from', 'parts_gap')),
            (translate('OpenLP.StreamTab', 'Lines and translation'), ('line_spacing', 'footer_size')),
            (translate('OpenLP.StreamTab', 'Position'), ('align', 'margin_bottom')),
            (translate('OpenLP.StreamTab', 'Background'), ('band', 'background_color')),
            (translate('OpenLP.StreamTab', 'Movement'), ('rate', 'fade'))]
        names = list(OPTIONS)
        for title, *ranges in groups:
            content = QtWidgets.QWidget(tabs)
            grid = QtWidgets.QGridLayout(content)
            group_names = [name for first, last in ranges
                           for name in names[names.index(first):names.index(last) + 1]]
            # The pictures need the whole width
            pictures = [name for name in group_names if name in PICTURES]
            for index, name in enumerate(pictures):
                self._add_option(content, grid, index, 0, name)
            group_names = [name for name in group_names if name not in PICTURES]
            half = (len(group_names) + 1) // 2 if len(group_names) > 5 else len(group_names)
            for index, name in enumerate(group_names):
                self._add_option(content, grid, len(pictures) + index % half, index // half * 2, name)
            grid.setRowStretch(len(pictures) + half, 1)
            grid.setColumnStretch(1, 1)
            grid.setColumnStretch(3, 1 if half < len(group_names) else 0)
            grid.setHorizontalSpacing(12)
            tabs.addTab(content, title)
            if 'fade' in group_names:
                self.movement_page = content
                label = QtWidgets.QLabel(translate(
                    'OpenLP.StreamTab', 'The example above goes on by itself, so you can see the change.'), content)
                label.setWordWrap(True)
                grid.addWidget(label, len(pictures) + half, 0, 1, 4, QtCore.Qt.AlignmentFlag.AlignTop)
        layout.addWidget(tabs)
        layout.addStretch(1)
        tabs.currentChanged.connect(self.update_choices)
        tabs.currentChanged.connect(self.update_movement)
        self.update_button.clicked.connect(self.on_update_clicked)
        self.rename_button.clicked.connect(self.on_rename_clicked)
        self.save_button.clicked.connect(self.on_save_clicked)
        self.delete_button.clicked.connect(self.on_delete_clicked)
        return page

    def _create_font_row(self, page):
        """
        The font is what is changed most often, so it is always visible, whatever style is chosen
        """
        box = QtWidgets.QGroupBox(translate('OpenLP.StreamTab', 'Font'), page)
        grid = QtWidgets.QGridLayout(box)
        for index, name in enumerate(('font', 'font_style', 'size', 'color')):
            self._add_option(box, grid, index // 2, index % 2 * 2, name)
        for index, name in enumerate(('bold', 'italic')):
            self._add_option(box, grid, index, 4, name)
        self.widgets['font'].setToolTip(translate('OpenLP.StreamTab', 'All the fonts which are on this computer'))
        grid.setColumnStretch(1, 3)
        grid.setColumnStretch(3, 2)
        grid.setHorizontalSpacing(12)
        self.fill_font_styles()
        return box

    def fill_font_styles(self, *_):
        """
        Offer the styles which the font has. The one which was chosen stays when the new font has it too.
        """
        widget = self.widgets['font_style']
        old_style = widget.currentData()
        with QtCore.QSignalBlocker(widget):
            widget.clear()
            widget.addItem(translate('OpenLP.StreamTab', 'Normal'), '')
            for name in QtGui.QFontDatabase.styles(
                    get_available_font(self.widgets['font'].currentFont().family())):
                widget.addItem(name, name)
            widget.setCurrentIndex(max(0, widget.findData(old_style)))

    def _add_option(self, parent, grid, row, column, name):
        """
        Add the widget which fits to an option
        """
        default, limits = OPTIONS[name]
        text, choices = self.labels[name]
        if isinstance(default, bool):
            widget = QtWidgets.QCheckBox(text, parent)
            widget.toggled.connect(self.on_option_changed)
            grid.addWidget(widget, row, column, 1, 2)
            self.widgets[name] = widget
            return
        if name in PICTURES:
            widget = PictureChoice(parent)
            for value, choice in zip(limits, choices):
                widget.addItem(choice, value)
            widget.currentIndexChanged.connect(self.on_option_changed)
            grid.addWidget(QtWidgets.QLabel(text, parent), row, column)
            grid.addWidget(widget, row, column + 1, 1, 3)
            self.widgets[name] = widget
            return
        if limits == 'color':
            widget = ColorButton(parent)
            widget.colorChanged.connect(self.on_option_changed)
        elif name == 'font':
            widget = FontComboBox(parent)
            widget.setSizeAdjustPolicy(QtWidgets.QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
            widget.setMinimumContentsLength(12)
            # First the styles of the new font, as they belong to what is drawn then
            widget.currentFontChanged.connect(self.fill_font_styles)
            widget.currentFontChanged.connect(self.on_option_changed)
        elif isinstance(limits, tuple):
            widget = QtWidgets.QSpinBox(parent)
            widget.setRange(*limits)
            widget.setSuffix(SUFFIXES.get(name, ' px'))
            widget.setSingleStep(50 if name == 'fade' else 1)
            if name in ('max_lines', 'parts_first'):
                widget.setSpecialValueText(translate('OpenLP.StreamTab', 'All') if name == 'max_lines' else
                                           translate('OpenLP.StreamTab', 'As in the other ones'))
            elif name == 'parts_from':
                widget.setSuffix(translate('OpenLP.StreamTab', ' lines'))
            widget.valueChanged.connect(self.on_option_changed)
        else:
            widget = QtWidgets.QComboBox(parent)
            # Long names do not make the whole window wider
            widget.setSizeAdjustPolicy(QtWidgets.QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
            widget.setMinimumContentsLength(8)
            if name == 'font_style':
                # They depend on the font
                pass
            elif name == 'language':
                widget.addItem(translate('OpenLP.StreamTab', 'The one chosen for the song'), '')
                for code in translation.get_languages():
                    widget.addItem(translation.get_language_name(code), code)
            else:
                for index, value in enumerate(limits):
                    widget.addItem(choices[index] if choices else str(value), value)
            widget.currentIndexChanged.connect(self.on_option_changed)
        if name in SWITCHED:
            label = self.switches[name] = QtWidgets.QCheckBox(text, parent)
            label.toggled.connect(partial(self.on_switch_toggled, name))
        else:
            label = QtWidgets.QLabel(text, parent)
            label.setBuddy(widget)
        grid.addWidget(label, row, column)
        grid.addWidget(widget, row, column + 1)
        self.widgets[name] = widget

    def on_switch_toggled(self, name, is_checked):
        """
        An effect is switched on or off. Its size is kept for when it is switched on again.

        :param name: The name of the option
        :param is_checked: Whether the text has it
        """
        widget = self.widgets[name]
        if not is_checked:
            self.last_sizes[name] = widget.value() or self.last_sizes.get(name)
            widget.setValue(0)
        elif not widget.value():
            widget.setValue(self.last_sizes.get(name) or OPTIONS[name][0])

    def _create_slide_page(self):
        """
        The options of the slides
        """
        page = QtWidgets.QWidget(self)
        form = QtWidgets.QFormLayout(page)
        form.setContentsMargins(0, 0, 0, 0)
        self.theme_combo_box = QtWidgets.QComboBox(page)
        form.addRow(translate('OpenLP.StreamTab', 'Theme:'), self.theme_combo_box)
        self.bible_theme_combo_box = QtWidgets.QComboBox(page)
        form.addRow(translate('OpenLP.StreamTab', 'Theme of the Bible verses:'), self.bible_theme_combo_box)
        self.slide_size = SizeChooser(translate('OpenLP.StreamTab', 'The same as the screen'), page)
        form.addRow(self.labels['resolution'][0], self.slide_size)
        self.transparent_check_box = QtWidgets.QCheckBox(
            translate('OpenLP.StreamTab', 'Transparent background'), page)
        self.transparent_check_box.setToolTip(translate(
            'OpenLP.StreamTab', 'The program which receives it can put the text over the camera.'))
        form.addRow(self.transparent_check_box)
        self.shadow_check_box = QtWidgets.QCheckBox(translate('OpenLP.StreamTab', 'Shadow of the text'), page)
        self.shadow_check_box.setToolTip(translate(
            'OpenLP.StreamTab', 'Without it, this output has no shadow even if the theme has one.'))
        form.addRow(self.shadow_check_box)
        info_label = QtWidgets.QLabel(translate(
            'OpenLP.StreamTab', 'This also shows pictures, but it needs more memory and processor than only the text.'),
            page)
        info_label.setWordWrap(True)
        form.addRow(info_label)
        return page

    def get_style(self):
        """
        Get the style from the widgets
        """
        style = {}
        for name, widget in self.widgets.items():
            if isinstance(widget, QtWidgets.QCheckBox):
                style[name] = widget.isChecked()
            elif isinstance(widget, QtWidgets.QSpinBox):
                style[name] = widget.value()
            elif isinstance(widget, QtWidgets.QFontComboBox):
                style[name] = widget.currentFont().family()
            elif isinstance(widget, (QtWidgets.QComboBox, PictureChoice)):
                style[name] = widget.currentData()
            elif isinstance(widget, SizeChooser):
                style[name] = widget.value
            else:
                style[name] = widget.color
        style['parts_places'] = self.places
        return get_style(style)

    def set_style(self, style):
        """
        Show a style in the widgets
        """
        self.is_loading = True
        style = get_style(style)
        self.places = style.pop('parts_places')
        for name, value in style.items():
            widget = self.widgets[name]
            if isinstance(widget, QtWidgets.QCheckBox):
                widget.setChecked(value)
            elif isinstance(widget, QtWidgets.QSpinBox):
                widget.setValue(value)
            elif isinstance(widget, QtWidgets.QFontComboBox):
                widget.setCurrentFont(QtGui.QFont(value))
            elif isinstance(widget, (QtWidgets.QComboBox, PictureChoice)):
                widget.setCurrentIndex(max(0, widget.findData(value)))
            elif isinstance(widget, SizeChooser):
                widget.value = value
            else:
                widget.color = value
        self.is_loading = False
        self.on_option_changed()

    def on_option_changed(self, *_):
        """
        Something is different: show how it looks, and which options have an effect
        """
        if self.is_loading:
            return
        style = self.get_style()
        has_translation = style['content'] != 'original'
        for name, switch in self.switches.items():
            with QtCore.QSignalBlocker(switch):
                switch.setChecked(style[name] > 0)
        for names, is_enabled in (
                (('language',), has_translation),
                (('translation_position', 'translation_size', 'translation_color', 'translation_italic'),
                 style['content'] == 'both'),
                (('parts_from', 'parts_layout', 'parts_first'), style['parts'] > 1),
                (('parts_gap',), style['parts'] > 1 and style['parts_layout'] != 'free'),
                (('bold', 'italic'), not style['font_style']),
                (('overflow',), style['max_lines'] > 0), (('footer_size',), style['footer']),
                (('outline', 'outline_color'), style['outline'] > 0),
                (('shadow', 'shadow_color', 'shadow_opacity'), style['shadow'] > 0),
                (('band_color', 'band_opacity', 'band_padding'), style['band'] != 'none'),
                (('band_radius',), style['band'] == 'text'),
                (('background_color',), style['background'] == 'color')):
            for name in names:
                self.widgets[name].setEnabled(is_enabled)
        is_free, is_one = is_placed(style), style['parts'] == 1
        self.preview_label.set_places(get_places(style) if is_free else [], is_free)
        if is_one:
            self.place_button.setText(translate('OpenLP.StreamTab', 'Use the Margins Again') if is_free else
                                      translate('OpenLP.StreamTab', 'Place the Text by Hand'))
        else:
            self.place_button.setText(translate('OpenLP.StreamTab', 'Reset the Places') if is_free else
                                      translate('OpenLP.StreamTab', 'Place the Parts by Hand'))
        self.place_label.setText(translate(
            'OpenLP.StreamTab', 'Drag a part to move it, or its edges to change its size. Shorter texts are not '
            'divided: "Position" is for them.') if is_free and not is_one else translate(
            'OpenLP.StreamTab', 'Drag the text to move it, or its edges to change its size. The arrow keys move it '
            'a little.') if is_free else '')
        self.place_label.setVisible(is_free)
        self.update_preview(style)
        self.update_choices()
        self.gallery.set_font(style['font'], style['font_style'])
        # The size belongs to the output, so with another one it is still the same style
        name = next((name for name, other in self.gallery.styles.items()
                     if {**other, 'resolution': style['resolution']} == style), '')
        self.style_name = name or self.style_name
        self.gallery.set_current(name)
        is_own = self.style_name in self.styles
        if name:
            text = translate('OpenLP.StreamTab', 'Style: {name}').format(name=f'<b>{html.escape(name)}</b>')
        elif self.style_name in self.gallery.styles:
            text = translate('OpenLP.StreamTab', 'You have changed {name}.').format(
                name=f'<b>{html.escape(self.style_name)}</b>')
        else:
            text = translate('OpenLP.StreamTab', 'This style has no name yet.')
        self.style_label.setText(text)
        self.update_button.setText(translate('OpenLP.StreamTab', 'Save the changes'))
        self.update_button.setVisible(is_own and not name)
        self.rename_button.setVisible(is_own)
        self.delete_button.setVisible(is_own)

    def update_choices(self, *_):
        """
        Draw what every choice of the visible page would look like
        """
        page = self.option_tabs.currentWidget()
        style = self.get_style()
        for name in PICTURES:
            widget = self.widgets[name]
            if not page.isAncestorOf(widget):
                continue
            # Two lines are enough here, and without the parts it is clearer
            base = {**style, 'max_lines': 2, 'resolution': '1920x1080'}
            if name == 'parts_layout':
                base.update(parts=max(2, style['parts']), parts_from=2, max_lines=0)
                if style['parts'] < 2 or not style['parts_places']:
                    base['parts_places'] = [[4, 8, 44, 34], [52, 58, 44, 34]]
            else:
                base['parts'] = 1
            if name == 'translation_position':
                base['content'] = 'both'

            def show(value, name=name, base=base):
                """Draw one of the choices"""
                other = get_style({**base, name: value})
                lines, translated, _ = get_sample(other, self.is_bible)
                return make_picture(other, lines, translated, CHOICE_SIZE, self.devicePixelRatioF(),
                                    CHOICE_ZOOM if name != 'parts_layout' else 1.4)

            widget.show_pictures(show)

    def on_places_changed(self):
        """
        The user has moved a part
        """
        # The ones which are not used now stay as they are
        self.places = [*self.preview_label.places, *self.places[len(self.preview_label.places):]]
        self.on_option_changed()

    def on_place_clicked(self):
        """
        Let the user place the parts on the picture, or put them back
        """
        layout_widget = self.widgets['parts_layout']
        is_one = self.widgets['parts'].value() == 1
        if self.preview_label.is_active:
            self.places = []
            if is_one:
                layout_widget.setCurrentIndex(0)
            self.on_option_changed()
            return
        self.is_loading = True
        if is_one:
            # About where the text is now
            style = self.get_style()
            width, height = 100 - style['margin_left'] - style['margin_right'], 36
            top = {'top': style['margin_top'], 'middle': (100 - height) / 2,
                   'bottom': 100 - height - style['margin_bottom']}[style['valign']]
            self.places = [check_place([style['margin_left'], top, width, height])]
        layout_widget.setCurrentIndex(layout_widget.findData('free'))
        self.is_loading = False
        self.on_option_changed()
        self.preview_label.setFocus()

    def update_preview(self, style):
        """
        Draw the example, over something like the picture of the camera
        """
        size = get_size(style)
        ratio = self.devicePixelRatioF()
        size.scale(round(PREVIEW_WIDTH * ratio), round(PREVIEW_WIDTH * 9 / 16 * ratio),
                   QtCore.Qt.AspectRatioMode.KeepAspectRatio)
        picture = QtGui.QImage(size, QtGui.QImage.Format.Format_RGB32)
        painter = QtGui.QPainter(picture)
        paint_scene(painter, QtCore.QRectF(picture.rect()))
        painter.end()
        lines, translated, footer = get_sample(style, self.is_bible)
        steps = len(split_lines(lines, style))
        # Two texts, one after the other. Without a second step the same lines come in another order.
        texts = [get_step_rows(lines, translated, style)]
        texts.append(get_step_rows(lines, translated, style, 1) if steps > 1 else
                     get_step_rows(lines[::-1], translated[::-1], style))
        self.movement_pictures = [picture, *(draw(rows, footer, style, size) for rows in texts)]
        self.show_picture(self.movement_pictures[1])
        self.update_movement()
        self.preview_label.setToolTip(translate(
            'OpenLP.StreamTab', 'An example with a slide of {lines} lines, which is shown in {count} steps').format(
                lines=len(lines), count=steps))

    def show_picture(self, text):
        """
        Show the example with a text

        :param text: The picture of the text
        """
        picture = self.movement_pictures[0].copy()
        painter = QtGui.QPainter(picture)
        painter.drawImage(0, 0, text)
        painter.end()
        pixmap = QtGui.QPixmap.fromImage(picture)
        pixmap.setDevicePixelRatio(self.devicePixelRatioF())
        self.preview_label.set_picture(pixmap)

    def update_movement(self, *_):
        """
        Start the movement from the beginning, or stop it when nobody looks at it
        """
        if self.option_tabs.currentWidget() is self.movement_page and self.movement_pictures and self.isVisible():
            self.movement_time.start()
            self.movement_timer.start(round(1000 / self.widgets['rate'].currentData()))
        elif self.movement_timer.isActive():
            self.movement_timer.stop()
            self.show_picture(self.movement_pictures[1])

    def show_movement(self):
        """
        Show the example as it is in this moment: it changes as in the output, then it stays for a while
        """
        fade = self.widgets['fade'].value()
        turn, elapsed = divmod(self.movement_time.elapsed(), fade + MOVEMENT_PAUSE)
        first, second = self.movement_pictures[1:] if turn % 2 == 0 else self.movement_pictures[:0:-1]
        # It begins with the pause
        elapsed -= MOVEMENT_PAUSE
        self.show_picture(first if elapsed < 0 else blend(first, second, elapsed / fade if fade else 1))

    def showEvent(self, event):
        """
        Go on with the movement
        """
        super().showEvent(event)
        self.update_movement()

    def hideEvent(self, event):
        """
        Nobody looks at the movement
        """
        super().hideEvent(event)
        self.update_movement()

    def set_styles(self, styles):
        """
        Fill the list of the styles

        :param styles: The ones which the user has saved
        """
        self.styles = styles
        self.gallery.set_styles(get_presets(), dict(sorted(styles.items())))

    def on_style_chosen(self, name):
        """
        Use a style. The size of the output stays as it is.
        """
        self.style_name = name
        self.set_style({**self.gallery.styles[name], 'resolution': self.widgets['resolution'].value})

    def ask_for_name(self, title, name):
        """
        Ask how a style is called

        :param title: The title of the question
        :param name: What is written there at the beginning
        :return: The name, or an empty text if there is none
        """
        new_name, is_accepted = QtWidgets.QInputDialog.getText(
            self, title, translate('OpenLP.StreamTab', 'Name of the style:'), text=name)
        new_name = new_name.strip()
        if not is_accepted or not new_name or new_name == name:
            return ''
        if new_name in get_presets() or new_name in self.styles:
            Registry().get('main_window').information_message(
                title, translate('OpenLP.StreamTab', 'There is already a style with this name. Choose another one.'))
            return ''
        return new_name

    def on_save_clicked(self):
        """
        Save the style with a name
        """
        name = self.ask_for_name(translate('OpenLP.StreamTab', 'Save as my style'), '')
        if name:
            # The styles belong to all the outputs
            self.styles[name] = self.get_style()
            self.style_name = name
            self.styles_changed()

    def on_update_clicked(self):
        """
        Save the changes in the style from which they started
        """
        self.styles[self.style_name] = self.get_style()
        self.styles_changed()

    def on_rename_clicked(self):
        """
        Give another name to a style of the user
        """
        name = self.ask_for_name(translate('OpenLP.StreamTab', 'Rename the style'), self.style_name)
        if name:
            self.styles[name] = self.styles.pop(self.style_name)
            self.style_name = name
            self.styles_changed()

    def on_delete_clicked(self):
        """
        Delete the chosen style. The output keeps its look.
        """
        self.styles.pop(self.style_name, None)
        self.styles_changed()

    def styles_changed(self):
        """
        Replaced by the tab, which has more outputs
        """

    def load(self, output, theme_names):
        """
        Show the settings of the output

        :param output: The settings
        :param theme_names: The names of the themes
        """
        self.enabled_check_box.setChecked(output['enabled'])
        self.name_edit.setText(output['name'])
        self.kind_combo_box.setCurrentIndex(KINDS.index(output['kind']))
        self.hide_check_box.setChecked(output['hide'])
        self.transparent_check_box.setChecked(output['transparent'])
        self.shadow_check_box.setChecked(output['shadow'])
        for combo_box, theme in ((self.theme_combo_box, output['theme']),
                                 (self.bible_theme_combo_box, output['bible_theme'])):
            combo_box.clear()
            combo_box.addItem(translate('OpenLP.StreamTab', 'The same as the screen'), '')
            for name in theme_names:
                combo_box.addItem(name, name)
            combo_box.setCurrentIndex(max(0, combo_box.findData(theme)))
        self.slide_size.value = output['size']
        self.style_name = ''
        self.is_loading = True
        self.bible_check_box.setChecked(output['has_bible_style'])
        self.is_loading = False
        self.on_kind_changed(self.kind_combo_box.currentIndex())
        self.is_bible, self.other_style = False, output['bible_style']
        self.has_own_bible_style = output['has_bible_style'] or \
            output['bible_style'] != get_bible_style(output['style'])
        self.side_buttons.button(0).setChecked(True)
        self.set_style(output['style'])

    def get_output(self):
        """
        Get the settings
        """
        style, bible_style = self.get_styles()
        return {'enabled': self.enabled_check_box.isChecked(), 'name': self.name_edit.text().strip() or 'OpenLP',
                'kind': self.kind_combo_box.currentData(), 'theme': self.theme_combo_box.currentData(),
                'transparent': self.transparent_check_box.isChecked(),
                'shadow': self.shadow_check_box.isChecked(), 'hide': self.hide_check_box.isChecked(),
                'size': self.slide_size.value, 'style': style,
                'has_bible_style': self.bible_check_box.isChecked(), 'bible_style': bible_style,
                'bible_theme': self.bible_theme_combo_box.currentData()}

    def update_status(self):
        """
        Tell whether the output works
        """
        manager = Registry().get('stream_manager')
        if not self.enabled_check_box.isChecked():
            message = translate('OpenLP.StreamTab', 'This output is off and does not need anything.')
        elif not ndi.load_library():
            message = translate('OpenLP.StreamTab', 'NDI cannot be used on this computer: {error}').format(
                error=ndi.get_error())
        else:
            output = manager.get_output(self.name_edit.text().strip()) if manager else None
            if output is None:
                message = translate('OpenLP.StreamTab', 'The output starts when the settings are saved.')
            elif output.error:
                message = translate('OpenLP.StreamTab', 'The output does not work: {error}').format(error=output.error)
            else:
                message = translate('OpenLP.StreamTab', 'The output is active. Receiving programs: {count}').format(
                    count=output.sender.get_connections())
        self.status_label.setText(message)


class ObsWidget(QtWidgets.QScrollArea):
    """
    What has to be installed for OBS Studio, and how the text is added there
    """
    def __init__(self, parent=None):
        """
        Constructor
        """
        super().__init__(parent)
        self.setWidgetResizable(True)
        self.setFrameShape(QtWidgets.QFrame.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.label = QtWidgets.QLabel(self)
        self.label.setObjectName('obs_label')
        self.label.setWordWrap(True)
        self.label.setTextFormat(QtCore.Qt.TextFormat.RichText)
        self.label.setTextInteractionFlags(QtCore.Qt.TextInteractionFlag.TextBrowserInteraction)
        self.label.setOpenExternalLinks(True)
        self.label.setAlignment(QtCore.Qt.AlignmentFlag.AlignTop)
        self.label.setMargin(12)
        self.setWidget(self.label)

    def set_names(self, names):
        """
        Write the instructions

        :param names: The names of the outputs
        """
        def link(url, text):
            """Make a link"""
            return f'<a href="{url}">{text}</a>'

        steps = [
            translate('OpenLP.StreamTab', '{obs}, version 31.1.1 or newer.').format(
                obs=link('https://obsproject.com/download', 'OBS Studio')),
            translate('OpenLP.StreamTab', '{plugin}, the free plugin which adds NDI to OBS. It was called "obs-ndi" '
                      'before.').format(plugin=link('https://distroav.org/download', 'DistroAV')),
            translate('OpenLP.StreamTab', 'NDI Runtime, version 6.3 or newer: {windows} or {macos}.').format(
                windows=link('https://ndi.link/NDIRedistV6', 'Windows'),
                macos=link('https://ndi.link/NDIRedistV6Apple', 'macOS')),
            translate('OpenLP.StreamTab', 'Restart the computer, or at least OBS.')]
        use = [
            translate('OpenLP.StreamTab', 'Here, switch on "Send this output" and save the settings.'),
            translate('OpenLP.StreamTab', 'In OBS add a source, "NDI Source", over the camera.'),
            translate('OpenLP.StreamTab', 'As the name of the source choose the one which ends with: {names}').format(
                names=', '.join(f'<b>({html.escape(name)})</b>' for name in names)),
            translate('OpenLP.StreamTab', 'The background is transparent: no chroma key is needed.')]
        problems = [
            translate('OpenLP.StreamTab', 'Both computers have to be in the same network, better with a cable.'),
            translate('OpenLP.StreamTab', 'If the source does not appear, the firewall of the computer with OpenLP has '
                      'to allow OpenLP in private networks.'),
            translate('OpenLP.StreamTab', 'OpenLP itself does not need anything else, as it already has NDI.')]
        command = 'winget install --exact --id DistroAV.DistroAV'
        self.label.setText(''.join([
            f'<h3>{translate("OpenLP.StreamTab", "1. What to install on the computer with OBS")}</h3>',
            '<ol>', *(f'<li>{step}</li>' for step in steps), '</ol>',
            '<p>', translate('OpenLP.StreamTab', 'On Windows this command in the terminal installs the plugin and what '
                             'it needs:'), f'<br><code>{command}</code></p>',
            f'<h3>{translate("OpenLP.StreamTab", "2. How to add the text in OBS")}</h3>',
            '<ol>', *(f'<li>{step}</li>' for step in use), '</ol>',
            f'<h3>{translate("OpenLP.StreamTab", "If it does not work")}</h3>',
            '<ul>', *(f'<li>{step}</li>' for step in problems), '</ul>']))


class StreamTab(SettingsTab):
    """
    Choose what the livestream shows
    """
    def __init__(self, parent):
        """
        Constructor
        """
        self.icon_path = UiIcons().network_stream
        super().__init__(parent, 'Stream', translate('OpenLP.StreamTab', 'Livestream (NDI)'))

    def setup_ui(self):
        """
        Set up the UI
        """
        self.setObjectName('StreamTab')
        layout = QtWidgets.QVBoxLayout(self)
        count_layout = QtWidgets.QHBoxLayout()
        self.add_button = QtWidgets.QPushButton(UiIcons().add, translate('OpenLP.StreamTab', 'Add an output'), self)
        self.add_button.clicked.connect(self.on_add_clicked)
        count_layout.addWidget(self.add_button)
        self.remove_button = QtWidgets.QPushButton(
            UiIcons().delete, translate('OpenLP.StreamTab', 'Remove this output'), self)
        self.remove_button.clicked.connect(self.on_remove_clicked)
        count_layout.addWidget(self.remove_button)
        count_layout.addStretch()
        layout.addLayout(count_layout)
        self.tabs = PageTabs(self)
        layout.addWidget(self.tabs)
        layout.addStretch(1)
        self.output_widgets = []
        self.theme_names = []
        self.wheel_guard = WheelGuard(self)
        self.obs_widget = ObsWidget(self.tabs)
        self.tabs.addTab(self.obs_widget, translate('OpenLP.StreamTab', 'What OBS needs'))
        self.tabs.currentChanged.connect(self.update_count)
        self.wheel_guard.protect(self)
        self.status_timer = QtCore.QTimer(self, interval=1000)
        self.status_timer.timeout.connect(self.update_status)

    def retranslate_ui(self):
        """
        Translate the UI
        """
        self.tab_title_visible = translate('OpenLP.StreamTab', 'Livestream (NDI)')

    def resizeEvent(self, event=None):
        """
        There are no columns in this tab
        """
        QtWidgets.QWidget.resizeEvent(self, event)

    def showEvent(self, event):
        """
        Follow the state of the outputs
        """
        super().showEvent(event)
        self.update_status()
        self.status_timer.start()

    def hideEvent(self, event):
        """
        Nobody is looking at the state
        """
        super().hideEvent(event)
        self.status_timer.stop()

    def set_count(self, count):
        """
        Have as many outputs as this. New ones are at the end.
        """
        while len(self.output_widgets) > count:
            self._remove_output(len(self.output_widgets) - 1)
        while len(self.output_widgets) < count:
            widget = OutputWidget(self.tabs)
            widget.styles_changed = self.on_styles_changed
            self.tabs.insertTab(len(self.output_widgets), widget, '')
            self.output_widgets.append(widget)
            widget.name_edit.textChanged.connect(self.update_names)
            self.wheel_guard.protect(widget)
        self.update_count()

    def _remove_output(self, index):
        """
        Remove the page of an output
        """
        widget = self.output_widgets.pop(index)
        self.tabs.removeTab(self.tabs.indexOf(widget))
        widget.deleteLater()

    def update_count(self, *_):
        """
        The numbers of the outputs, and whether there can be more or less
        """
        for index, widget in enumerate(self.output_widgets):
            self.tabs.setTabText(self.tabs.indexOf(widget), translate('OpenLP.StreamTab', 'Output {number}').format(
                number=index + 1))
        self.add_button.setEnabled(len(self.output_widgets) < MOST_OUTPUTS)
        self.remove_button.setEnabled(len(self.output_widgets) > 1 and
                                      self.tabs.currentWidget() in self.output_widgets)

    def on_add_clicked(self):
        """
        Add an output, which looks like the last one and is on
        """
        output = self.output_widgets[-1].get_output()
        names = [widget.name_edit.text().strip() for widget in self.output_widgets]
        number = len(names) + 1
        while f'OpenLP {number}' in names:
            number += 1
        styles = self.output_widgets[0].styles
        self.set_count(len(names) + 1)
        widget = self.output_widgets[-1]
        widget.set_styles(styles)
        widget.load({**output, 'enabled': True, 'name': f'OpenLP {number}'}, self.theme_names)
        self.tabs.setCurrentWidget(widget)
        self.update_names()

    def on_remove_clicked(self):
        """
        Remove the output which is visible. Nothing is lost before the settings are saved.
        """
        if len(self.output_widgets) > 1 and self.tabs.currentWidget() in self.output_widgets:
            self._remove_output(self.output_widgets.index(self.tabs.currentWidget()))
            self.update_count()
            self.update_names()

    def update_status(self):
        """
        Show whether the outputs work
        """
        if self.tabs.currentWidget() in self.output_widgets:
            self.tabs.currentWidget().update_status()

    def update_names(self, *_):
        """
        The instructions have the names of the sources
        """
        self.obs_widget.set_names([widget.name_edit.text().strip() or 'OpenLP' for widget in self.output_widgets])

    def on_styles_changed(self):
        """
        A style was saved or deleted: all the outputs can use the same ones
        """
        for widget in self.output_widgets:
            widget.set_styles(widget.styles)
            widget.on_option_changed()

    def load(self):
        """
        Load the settings
        """
        theme_manager = Registry().get('theme_manager')
        theme_names = self.theme_names = sorted(theme_manager.get_theme_names()) if theme_manager else []
        styles = load_styles(self.settings.value('core/ndi styles'))
        outputs = get_outputs(self.settings)
        is_first = not self.output_widgets
        self.set_count(len(outputs))
        if is_first:
            # The instructions were there before
            self.tabs.setCurrentIndex(0)
        for widget, output in zip(self.output_widgets, outputs):
            widget.set_styles(styles)
            widget.load(output, theme_names)
        self.update_names()

    def save(self):
        """
        Save the settings. The outputs only start again if something is different.
        """
        self.settings.setValue('core/ndi styles', self.output_widgets[0].styles)
        old_outputs = copy.deepcopy(get_outputs(self.settings))
        save_outputs(self.settings, [widget.get_output() for widget in self.output_widgets])
        if get_outputs(self.settings) != old_outputs:
            self.settings_form.register_post_process('config_stream_changed')
