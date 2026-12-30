"""
Test the pictures of the videos
"""
import os
from unittest.mock import patch

import pytest
from PySide6 import QtGui

from openlp.core.lib import videostill


@pytest.fixture()
def video(tmp_path):
    """Something which looks like a video, and a folder for the pictures"""
    path = tmp_path / 'sfondo.mp4'
    path.write_bytes(b'video')
    with patch.object(videostill.AppLocation, 'get_directory', return_value=tmp_path / 'cache'):
        yield path


def test_changed_video_gets_another_picture(video):
    """A video which was replaced must not keep the picture of the old one"""
    before = videostill._get_still_path(video)
    assert videostill._get_still_path(video) == before
    os.utime(video, ns=(1, 1))
    assert videostill._get_still_path(video) != before


def test_get_video_still(video):
    """Only a picture which is there is returned"""
    assert videostill.get_video_still(video) is None
    path = videostill._get_still_path(video)
    path.parent.mkdir(parents=True)
    path.write_bytes(b'jpg')
    assert videostill.get_video_still(video) == path


def test_brightness():
    """A black picture is not taken for a theme"""
    image = QtGui.QImage(64, 36, QtGui.QImage.Format.Format_RGB32)
    image.fill(QtGui.QColor('black'))
    assert videostill._get_brightness(image) < videostill.MIN_BRIGHTNESS
    image.fill(QtGui.QColor('white'))
    assert videostill._get_brightness(image) > 250
