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
The :mod:`~openlp.plugins.songs.lib.ocr` module reads the text of an image. The recognition is done on this computer by
RapidOCR, an optional dependency whose models are part of the package: no image is ever sent anywhere.
"""
import logging
import re
from importlib.util import find_spec
from statistics import median
from threading import Lock

from PySide6 import QtCore, QtGui

from openlp.core.threading import ThreadWorker
from openlp.plugins.songs.lib.textcleanup import CHORD_WORD, NEUTRAL_WORD

log = logging.getLogger(__name__)

# Below this score (from 0 to 1) a line is pointed out to the user
DOUBTFUL_SCORE = 0.96
MAX_IMAGE_SIDE = 4000
# From here on (from 0 to 255) a text has a colour, and is not only a dark or a light grey
LEAST_COLOUR = 70
# How different the hues of the same ink can be, in degrees
SAME_HUE = 25
_engine = None
# A phone can send a photo while another image is being read
_engine_lock = Lock()


class OcrError(Exception):
    """
    The image could not be read
    """


def is_available():
    """
    Check if the OCR engine is installed, without loading it
    """
    return find_spec('rapidocr') is not None and find_spec('onnxruntime') is not None


def _get_engine():
    """
    Load the OCR engine the first time it is needed
    """
    global _engine
    if _engine is None:
        from rapidocr import RapidOCR
        _engine = RapidOCR()
    return _engine


def _image_to_array(image):
    """
    Convert an image to the BGR array that the engine needs
    """
    import numpy

    if max(image.width(), image.height()) > MAX_IMAGE_SIDE:
        image = image.scaled(MAX_IMAGE_SIDE, MAX_IMAGE_SIDE, QtCore.Qt.AspectRatioMode.KeepAspectRatio,
                             QtCore.Qt.TransformationMode.SmoothTransformation)
    # Transparent parts would otherwise become black, as the text usually is
    background = QtGui.QImage(image.size(), QtGui.QImage.Format.Format_RGB888)
    background.fill(QtCore.Qt.GlobalColor.white)
    painter = QtGui.QPainter(background)
    painter.drawImage(0, 0, image)
    painter.end()
    array = numpy.frombuffer(background.constBits(), numpy.uint8)
    array = array.reshape(background.height(), background.bytesPerLine())[:, :background.width() * 3]
    return array.reshape(background.height(), background.width(), 3)[:, :, ::-1].copy()


def _get_hue(array, box):
    """
    Get the colour of the letters in a part of the image

    :param array: The image, as BGR
    :param box: The left, top, right and bottom edge
    :return: The hue in degrees, or None when the letters are black, white or grey
    """
    import numpy

    left, top, right, bottom = (max(0, int(edge)) for edge in box[:4])
    pixels = array[top:bottom + 1, left:right + 1].reshape(-1, 3).astype(int)
    if not len(pixels):
        return None
    # Most of it is paper, and the ink is what is most different from it
    difference = numpy.abs(pixels - numpy.median(pixels, axis=0)).sum(axis=1)
    blue, green, red = pixels[difference >= numpy.percentile(difference, 92)].mean(axis=0)
    if max(red, green, blue) - min(red, green, blue) < LEAST_COLOUR:
        return None
    return QtGui.QColor(int(red), int(green), int(blue)).hue()


def _are_chords(text):
    """
    Is there nothing but chords? In their own colour "La La" and "Re" are chords too.
    """
    return all(CHORD_WORD.fullmatch(word) or NEUTRAL_WORD.fullmatch(word) for word in text.split()) and \
        any(CHORD_WORD.fullmatch(word) for word in text.split())


def find_coloured_chords(texts, hues):
    """
    Many sheets have the chords in a colour of their own, mostly in red. Then it is certain what is a chord.

    :param texts: The pieces of text
    :param hues: Their colours, from _get_hue
    :return: The set of the numbers of the pieces which are chords
    """
    are_chords = [_are_chords(text) for text in texts]
    for hue in dict.fromkeys(hue for hue in hues if hue is not None):
        same = {index for index, other in enumerate(hues)
                if other is not None and min((hue - other) % 360, (other - hue) % 360) <= SAME_HUE}
        chords = {index for index in same if are_chords[index]}
        # There have to be words in another colour, or the colour does not say anything
        has_words = any(index not in same and not are_chords[index] for index in range(len(texts)))
        if len(chords) >= 3 and len(chords) >= len(same) * 0.6 and has_words:
            # The rest is a heading or a remark, or a chord which could not be read well
            return chords | {index for index in same if re.match(r'\(?(?:Do|Re|Mi|Fa|Sol|La|Si|[A-G])[#b\d]',
                                                                 texts[index])}
    return set()


def _split_columns(boxes):
    """
    Split the boxes in columns, from left to right. A column has at least two lines, and nothing crosses the space
    between two columns apart from a heading above them.

    :param boxes: A list of (left, top, right, bottom, text)
    """
    if len(boxes) < 4:
        return [boxes]
    width = max(box[2] for box in boxes) - min(box[0] for box in boxes)
    line_height = median(box[3] - box[1] for box in boxes)
    for start in sorted({box[0] for box in boxes})[1:]:
        right = [box for box in boxes if box[0] >= start]
        if len(right) < 2:
            break
        top = min(box[1] for box in right)
        crossing = [box for box in boxes if box[0] < start < box[2] + line_height]
        left = [box for box in boxes if box[0] < start and box not in crossing]
        if len(left) < 2 or any(box[3] > top + line_height / 2 for box in crossing):
            continue
        # The columns are side by side, and not a few words at the end of some lines
        overlap = min(max(box[3] for box in left), max(box[3] for box in right)) - \
            max(min(box[1] for box in left), top)
        height = max(box[3] for box in boxes) - min(box[1] for box in boxes)
        if overlap > height * 0.3 and max(box[2] - box[0] for box in right) > width * 0.15:
            return [crossing + left] + _split_columns(right)
    return [boxes]


def _join_column(boxes):
    """
    Put the pieces of a column together: pieces side by side are one line, and a larger space starts a new paragraph
    """
    def is_chord(box):
        return len(box) > 5 and box[5]

    lines = []
    for box in sorted(boxes, key=lambda box: (box[1] + box[3]) / 2):
        middle = (box[1] + box[3]) / 2
        if lines and lines[-1][0][1] < middle < lines[-1][0][3]:
            lines[-1].append(box)
        else:
            lines.append([box])
    centers = [median((box[1] + box[3]) / 2 for box in line) for line in lines]
    distances = [second - first for first, second in zip(centers, centers[1:])]
    # The chords are often closer to the words below them than to the ones above
    are_chords = [all(map(is_chord, line)) for line in lines]
    after_words = [distance for distance, *kinds in zip(distances, are_chords, are_chords[1:])
                   if kinds == [False, True]]

    def is_far(index):
        """
        Does a paragraph start here? The usual distance is among the smallest ones, as there are more lines than
        paragraphs.
        """
        is_after_words = are_chords[index] and not are_chords[index - 1] and len(after_words) > 1
        usual = sorted(after_words if is_after_words else distances)
        return distances[index - 1] > usual[len(usual) // 4] * 1.4

    widths = [(box[2] - box[0]) / len(box[4]) for box in boxes if len(box[4]) > 5 and not is_chord(box)]
    start, letter_width = min(box[0] for box in boxes), median(widths) if widths else 0
    text = ''
    for index, line in enumerate(lines):
        if index:
            text += '\n\n' if is_far(index) else '\n'
        if letter_width and are_chords[index]:
            # The spaces tell that these are no words, and above which word every chord is
            chords = ''
            for box in sorted(line):
                chords = chords.ljust(max(round((box[0] - start) / letter_width), len(chords) + 2)) + box[4]
            text += chords
        else:
            # A chord beside words, like at the end of a line, does not belong to them
            text += ' '.join(box[4] for box in sorted(line) if not is_chord(box))
    return text


def layout_text(boxes):
    """
    Rebuild the text from the position of its pieces

    :param boxes: A list of (left, top, right, bottom, text), and True after it when it is known to be a chord
    """
    return '\n\n'.join(_join_column(column) for column in _split_columns(boxes) if column)


def get_rows(boxes):
    """
    Get the rows of a list from the position of its pieces. What is in the same row belongs together, also when there is
    a wide space, as between the number and the title of a song.

    :param boxes: A list of (left, top, right, bottom, text)
    """
    rows = []
    for box in sorted(boxes, key=lambda box: (box[1] + box[3]) / 2):
        middle = (box[1] + box[3]) / 2
        if rows and rows[-1][0][1] < middle < rows[-1][0][3]:
            rows[-1].append(box)
        else:
            rows.append([box])
    return '\n'.join(' '.join(box[4] for box in sorted(row)) for row in rows)


def clean_punctuation(text):
    """
    The model also knows Chinese, and sometimes it uses the wide punctuation, which contains its own space
    """
    text = re.sub('[\uff01-\uff5e]', lambda match: chr(ord(match.group()) - 0xfee0) + ' ', text.strip())
    # In capital letters the last one with an accent is often taken for a small one
    text = re.sub(r'\b([A-Z\u00c0-\u00dd]{2,})([\u00e0\u00e8\u00e9\u00ec\u00f2\u00f9])(?!\w)',
                  lambda match: match.group().upper(), text)
    return re.sub(r' +', ' ', re.sub(r' (?=[!?,.:;)])', '', text)).strip()


def read_image(image, is_list=False):
    """
    Read the text of an image. This takes about a second, and the first time also the engine has to be loaded.

    :param image: A QImage
    :param is_list: Every row is a thing of its own, as in the plan of a service
    :raises OcrError: The engine failed
    :return: A tuple with the text and the list of the lines which may be wrong
    """
    if image.isNull():
        raise OcrError('The image is empty')
    try:
        array = _image_to_array(image)
        with _engine_lock:
            result = _get_engine()(array)
        if result is None or result.boxes is None or result.txts is None:
            return '', []
        boxes = [(min(point[0] for point in box), min(point[1] for point in box), max(point[0] for point in box),
                  max(point[1] for point in box), clean_punctuation(text))
                 for box, text in zip(result.boxes, result.txts) if text.strip()]
        if is_list:
            return get_rows(boxes), []
        chords = find_coloured_chords([box[4] for box in boxes], [_get_hue(array, box) for box in boxes])
        boxes = [(*box, index in chords) for index, box in enumerate(boxes)]
        doubtful = [clean_punctuation(text) for text, score in zip(result.txts, result.scores)
                    if float(score) < DOUBTFUL_SCORE]
    except Exception as error:
        # The engine and its libraries can raise anything, but a bad image must never close OpenLP
        log.exception('Could not read the image')
        raise OcrError(str(error)) from error
    return layout_text(boxes), doubtful


class OcrWorker(ThreadWorker):
    """
    Reads an image without blocking the user interface
    """
    finished = QtCore.Signal(str, list)
    failed = QtCore.Signal(str)

    def __init__(self, image, is_list=False):
        super().__init__()
        self.is_list = is_list
        self.image = image

    def start(self):
        """
        Read the image
        """
        try:
            self.finished.emit(*read_image(self.image, self.is_list))
        except OcrError as error:
            self.failed.emit(str(error))
        self.quit.emit()
