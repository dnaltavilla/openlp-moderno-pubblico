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
Test reading the text of images
"""
import pytest
from PySide6 import QtCore, QtGui

from openlp.plugins.songs.lib import ocr
from openlp.plugins.songs.lib.ocr import clean_punctuation, layout_text, read_image
from openlp.plugins.songs.lib.textstructure import parse_text


def box(left, top, text, width=300, height=30):
    """A piece of text"""
    return (left, top, left + width, top + height, text)


def test_layout_lines_and_paragraphs():
    """Test that pieces on the same line are joined, and that larger spaces separate the paragraphs"""
    boxes = [box(0, 80, 'seconda riga'), box(60, 42, 'Prima', 200), box(0, 40, '1)', 40), box(0, 170, 'Coro:'),
             box(0, 210, 'Alleluia'), box(0, 250, 'amen')]
    assert layout_text(boxes) == '1) Prima\nseconda riga\n\nCoro:\nAlleluia\namen'


def test_layout_columns():
    """Test that columns are read one after the other, below the title which is above both"""
    boxes = [box(100, 0, 'Titolo', 500)]
    for index in range(4):
        boxes += [box(0, 60 + index * 40, f'a{index}'), box(400, 62 + index * 40, f'b{index}')]
    assert layout_text(boxes) == 'Titolo\n\na0\na1\na2\na3\n\nb0\nb1\nb2\nb3'


def test_layout_indented_lines_are_not_a_column():
    """Test that an indented chorus stays where it is"""
    boxes = [box(0, 0, 'a'), box(0, 40, 'b'), box(80, 80, 'c'), box(80, 120, 'd'), box(0, 160, 'e')]
    assert layout_text(boxes) == 'a\nb\nc\nd\ne'


def test_layout_empty():
    """Test that an image without text gives no text"""
    assert layout_text([]) == ''


def test_read_image_errors(monkeypatch, qapp):
    """Test that any failure of the engine is reported in the same way"""
    def fail():
        raise RuntimeError('broken')
    monkeypatch.setattr(ocr, '_get_engine', fail)
    image = QtGui.QImage(10, 10, QtGui.QImage.Format.Format_RGB32)
    for bad_image in (image, QtGui.QImage()):
        with pytest.raises(ocr.OcrError):
            read_image(bad_image)


@pytest.mark.skipif(not ocr.is_available(), reason='The OCR engine is not installed')
@pytest.mark.parametrize('foreground, background', [('black', 'white'), ('white', '#102030'), ('black', 'transparent')])
def test_read_image(foreground: str, background: str, qapp):
    """Test the real engine with an image of a hymn"""
    text = '1) Perché la Tua bontà è grande,\ncosì io canterò a Te.\n\nCoro: Alleluia, alleluia!'
    image = QtGui.QImage(800, 260, QtGui.QImage.Format.Format_ARGB32)
    image.fill(QtGui.QColor(background))
    font = QtGui.QFont('Arial')
    font.setPixelSize(34)
    if QtGui.QFontInfo(font).family() != 'Arial':
        # The offscreen platform does not find the fonts of the system
        QtGui.QFontDatabase.addApplicationFont('C:/Windows/Fonts/arial.ttf')
    if not QtGui.QFontDatabase.families():
        pytest.skip('There are no fonts to draw with')
    painter = QtGui.QPainter(image)
    painter.setFont(font)
    painter.setPen(QtGui.QColor(foreground))
    painter.drawText(QtCore.QRectF(30, 20, 740, 230), 0, text)
    painter.end()
    result, doubtful = read_image(image)
    assert (result, doubtful) == (text, [])


@pytest.mark.parametrize('text, expected', [
    ('CORO\uff1aALLELUIA\uff0cALLELUIA\uff01', 'CORO: ALLELUIA, ALLELUIA!'),
    (' Verso 1: a, b (c) ', 'Verso 1: a, b (c)'),
    ('Coro\uff1a a', 'Coro: a')])
def test_clean_punctuation(text, expected):
    """Test that the wide punctuation is replaced, and the rest does not change"""
    assert clean_punctuation(text) == expected


@pytest.mark.parametrize('texts, hues, expected', [
    # Everything in red is a chord, also what could be a word. The heading and the misread chord are told apart.
    (['Do#m7', 'La La', 'Re', 'Tu sei la luce', 'Rit.', 'Fa#rn'], [4, 5, 358, None, 4, 4], {0, 1, 2, 5}),
    # The words have the same colour
    (['Do#m7', 'La La', 'Re', 'Tu sei la luce'], [4, 4, 4, 4], set()),
    # It is the refrain which is red
    (['Tu sei la luce', 'La', 'Io canto a Te', 'Gloria'], [None, 4, 4, 4], set()),
    # Without any colour
    (['Do#m7', 'La La', 'Re', 'Tu sei la luce'], [None] * 4, set())])
def test_coloured_chords(texts, hues, expected):
    """Test that chords are found by their colour"""
    assert ocr.find_coloured_chords(texts, hues) == expected


def test_layout_chords():
    """Test that the chords which are known are at their place, and can not be taken for words"""
    boxes = [(*box(0, 0, 'Re', 20), True), (*box(200, 0, 'La', 20), True), (*box(0, 40, 'Tu sei la luce', 140), False)]
    text = layout_text(boxes)
    assert text == '  Re                La\nTu sei la luce'
    assert parse_text(text).sections[0].text == 'Tu sei la luce'


@pytest.mark.skipif(not ocr.is_available(), reason='The OCR engine is not installed')
def test_read_red_chords(qapp):
    """Test a sheet with red chords in two lines above the words"""
    image = QtGui.QImage(800, 620, QtGui.QImage.Format.Format_RGB32)
    image.fill(QtGui.QColor('white'))
    if QtGui.QFontInfo(QtGui.QFont('Arial')).family() != 'Arial':
        QtGui.QFontDatabase.addApplicationFont('C:/Windows/Fonts/arial.ttf')
    if not QtGui.QFontDatabase.families():
        pytest.skip('There are no fonts to draw with')
    font = QtGui.QFont('Arial')
    font.setPixelSize(30)
    painter = QtGui.QPainter(image)
    painter.setFont(font)
    words = ['Tu sei la luce del mondo', 'e canto per sempre a Te', 'con tutto il mio cuore']
    # The chords are closer to the words below them, and this is no reason for a new verse
    for index, line in enumerate(words):
        top = 50 + index * 180
        painter.setPen(QtGui.QColor('#df4639'))
        painter.drawText(60, top, 'Fa#m')
        painter.drawText(300, top, 'Mi')
        painter.drawText(70, top + 50, 'Re')
        painter.drawText(300, top + 50, 'Re')
        painter.setPen(QtGui.QColor('black'))
        painter.drawText(20, top + 100, line)
    painter.end()
    song = parse_text(read_image(image)[0])
    assert [section.text for section in song.sections] == ['\n'.join(words)]
