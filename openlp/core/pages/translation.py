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
The page of the theme wizard with the style of the translation
"""
from PySide6 import QtCore, QtGui, QtWidgets

from openlp.core.common.i18n import translate
from openlp.core.pages.fontselect import FontSelectPage


class TranslationPage(FontSelectPage):
    """
    The font of the translation, which can be the one of the text, and where it is
    """
    def setup_ui(self):
        """
        Set up the UI
        """
        super().setup_ui()
        self.main_style = ('Arial', '#FFFFFF', 40, False, False)
        self.own_font_check_box = QtWidgets.QCheckBox(self)
        self.layout.addWidget(self.own_font_check_box, 5, 0, 1, 4)
        self.position_label = QtWidgets.QLabel(self)
        self.position_label.setAlignment(QtCore.Qt.AlignmentFlag.AlignRight | QtCore.Qt.AlignmentFlag.AlignVCenter)
        self.layout.addWidget(self.position_label, 6, 0)
        self.position_combo_box = QtWidgets.QComboBox(self)
        self.position_combo_box.addItems(['', ''])
        self.position_label.setBuddy(self.position_combo_box)
        self.layout.addWidget(self.position_combo_box, 6, 1)
        self.gap_label = QtWidgets.QLabel(self)
        self.gap_label.setAlignment(QtCore.Qt.AlignmentFlag.AlignRight | QtCore.Qt.AlignmentFlag.AlignVCenter)
        self.layout.addWidget(self.gap_label, 6, 2)
        self.gap_spinbox = QtWidgets.QSpinBox(self)
        self.gap_spinbox.setRange(0, 300)
        self.gap_spinbox.setSingleStep(10)
        self.gap_spinbox.setSuffix(' %')
        self.gap_label.setBuddy(self.gap_spinbox)
        self.layout.addWidget(self.gap_spinbox, 6, 3)
        # This is not exact, but it is enough to compare the two styles
        self.sample_label = QtWidgets.QLabel(self)
        self.sample_label.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        self.sample_label.setStyleSheet('background-color: #333; padding: 8px;')
        self.layout.addWidget(self.sample_label, 7, 0, 1, 4)
        self.own_font_check_box.toggled.connect(self.update_state)
        self.position_combo_box.currentIndexChanged.connect(self.update_sample)
        self.gap_spinbox.valueChanged.connect(self.update_sample)
        for signal in (self.font_name_changed, self.font_color_changed, self.is_bold_changed, self.is_italic_changed,
                       self.font_size_changed):
            signal.connect(self.update_sample)

    def __init__(self, parent=None):
        """
        Constructor
        """
        super().__init__(parent)
        self.disable_features(FontSelectPage.Outline, FontSelectPage.Shadow, FontSelectPage.Wrap)
        self.update_state()

    def retranslate_ui(self):
        """
        Translate the UI
        """
        super().retranslate_ui()
        self.own_font_check_box.setText(translate('OpenLP.TranslationPage', 'Choose the font of the translation'))
        self.own_font_check_box.setToolTip(translate('OpenLP.TranslationPage', 'Otherwise it is the one of the text, '
                                                     'smaller and in italics'))
        self.position_label.setText(translate('OpenLP.TranslationPage', 'Position:'))
        self.position_combo_box.setItemText(0, translate('OpenLP.TranslationPage', 'Below the whole text'))
        self.position_combo_box.setItemText(1, translate('OpenLP.TranslationPage', 'Below every line'))
        self.gap_label.setText(translate('OpenLP.TranslationPage', 'Space above:'))
        self.gap_spinbox.setToolTip(translate('OpenLP.TranslationPage', 'The space between the text and its '
                                              'translation. 100 % is as high as the letters of the translation.'))

    @property
    def has_own_font(self):
        """
        Does the translation have its own font?
        """
        return self.own_font_check_box.isChecked()

    @has_own_font.setter
    def has_own_font(self, has_own_font):
        self.own_font_check_box.setChecked(has_own_font)
        self.update_state()

    @property
    def is_below_line(self):
        """
        Is the translation below every line?
        """
        return self.position_combo_box.currentIndex() == 1

    @is_below_line.setter
    def is_below_line(self, is_below_line):
        self.position_combo_box.setCurrentIndex(int(is_below_line))

    @property
    def gap(self):
        """
        The space above the translation, in percent of the size of its font
        """
        return self.gap_spinbox.value()

    @gap.setter
    def gap(self, gap):
        self.gap_spinbox.setValue(gap)

    def set_main_style(self, name, color, size, is_bold, is_italic):
        """
        Set the style of the text, to compare the translation with it
        """
        self.main_style = (name, color, size, is_bold, is_italic)
        self.update_sample()

    def update_state(self):
        """
        The font can only be changed if the translation has its own
        """
        for widget in (self.font_name_combobox, self.font_color_button, self.style_bold_button,
                       self.style_italic_button, self.font_size_spinbox, self.line_spacing_spinbox,
                       self.letter_spacing_spinbox):
            widget.setEnabled(self.has_own_font)
        self.update_sample()

    def update_sample(self, *_):
        """
        Show how the translation looks next to the text
        """
        main_size = self.main_style[2]
        style = (self.font_name, self.font_color, self.font_size, self.is_bold, self.is_italic) if self.has_own_font \
            else (self.main_style[0], self.main_style[1], main_size * 0.7, False, True)
        # The bigger one is always as big in the sample
        scale = 18 / max(main_size, style[2], 1)

        def get_html(text, name, color, size, is_bold, is_italic):
            """Make the HTML of a line"""
            return f'<span style="font-family: \'{name}\'; color: {QtGui.QColor(color).name()}; font-size: ' \
                f'{max(4, round(size * scale))}pt; font-weight: {700 if is_bold else 400}; font-style: ' \
                f'{"italic" if is_italic else "normal"}">{text}</span>'

        lines = ['Santo, santo, santo', 'è il Signore'], ['Holy, holy, holy', 'is the Lord']
        texts = [get_html(line, *self.main_style) for line in lines[0]]
        # A paragraph is the only thing with a margin in a label
        gap = round(style[2] * scale * self.gap / 100 * 96 / 72)
        translations = [get_html(line, *style) for line in lines[1]]
        if self.is_below_line:
            blocks = [block for pair in zip(texts, translations) for block in pair]
        else:
            blocks = ['<br>'.join(texts), '<br>'.join(translations)]
        self.sample_label.setText(''.join(
            f'<p style="margin-top: {gap * (index % 2)}px; margin-bottom: 0">{block}</p>'
            for index, block in enumerate(blocks)))
