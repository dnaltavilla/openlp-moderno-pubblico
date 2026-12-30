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
Test the form which creates a song from a text or an image
"""
from unittest.mock import MagicMock, patch

import pytest
from PySide6 import QtCore, QtGui, QtWidgets

from openlp.core.common.settings import Settings
from openlp.core.db.manager import DBManager
from openlp.plugins.songs.forms.textimportform import TextImportForm
from openlp.plugins.songs.lib.db import Song, init_schema
from openlp.plugins.songs.lib.openlyricsxml import SongXML

FORM = 'openlp.plugins.songs.forms.textimportform'
BUTTON = QtWidgets.QMessageBox.StandardButton


@pytest.fixture()
def form(settings: Settings, temp_folder: str):
    """A form with a real and empty database"""
    manager = DBManager('songs', init_schema, db_file_path=f'{temp_folder}/songs.sqlite')
    yield TextImportForm(None, manager, lambda text: True)
    manager.session.close()
    manager.session.get_bind().dispose()


def get_songs(form):
    """The songs in the database"""
    form.manager.session.expire_all()
    return form.manager.get_all_objects(Song)


def test_text_is_shown_and_saved_only_on_request(form: TextImportForm):
    """Test the normal way from the text to the song"""
    form.set_text('Titolo\n\n1) Uno\n\nCoro: Due\n\nCoro')
    assert form.title_edit.text() == 'Titolo'
    assert form.verses_edit.toPlainText() == '[Verse 1]\nUno\n\n[Chorus 1]\nDue'
    assert get_songs(form) == []
    form.authors_edit.setText('Anna, Bruno')
    form.accept()
    song, = get_songs(form)
    assert form.result() == QtWidgets.QDialog.DialogCode.Accepted
    assert (song.id, song.title, song.verse_order) == (form.saved_song_id, 'Titolo', 'v1 c1 c1')
    assert [author.display_name for author in song.authors] == ['Anna', 'Bruno']


def test_user_changes_are_kept(form: TextImportForm):
    """Test that the verses the user corrected are only replaced after a confirmation"""
    form.set_text('Titolo\n\n1) Uno')
    form.title_edit.setText('Mio')
    form.title_edit.textEdited.emit('Mio')
    form.verses_edit.setPlainText('[Verse 1]\nCorretto')
    form.set_text('Altro\n\n1) Uno\n\n2) Due')
    assert (form.title_edit.text(), form.verses_edit.toPlainText()) == ('Mio', '[Verse 1]\nCorretto')
    with patch(f'{FORM}.QtWidgets.QMessageBox.question', side_effect=[BUTTON.No, BUTTON.Yes]):
        form.on_parse_clicked()
        assert 'Corretto' in form.verses_edit.toPlainText()
        form.on_parse_clicked()
    assert (form.title_edit.text(), form.verses_edit.toPlainText()) == ('Mio', '[Verse 1]\nUno\n\n[Verse 2]\nDue')


@pytest.mark.parametrize('title, verses', [('', '[Verse 1]\nUno'), ('Titolo', ''), ('Titolo', 'Senza\n[Verse 1]\nUno')])
@patch(f'{FORM}.critical_error_message_box')
def test_errors_keep_the_form_open(mocked_message_box: MagicMock, title: str, verses: str, form: TextImportForm):
    """Test that nothing is saved nor lost when something is wrong"""
    form.title_edit.setText(title)
    form.verses_edit.setPlainText(verses)
    form.accept()
    mocked_message_box.assert_called_once()
    assert form.result() != QtWidgets.QDialog.DialogCode.Accepted
    assert (get_songs(form), form.verses_edit.toPlainText()) == ([], verses)


def test_existing_song_is_not_overwritten(form: TextImportForm):
    """Test that a song with the same title is left alone"""
    form.set_text('Titolo\n\n1) Uno')
    form.accept()
    form.verses_edit.setPlainText('[Verse 1]\nDiverso')
    with patch(f'{FORM}.QtWidgets.QMessageBox.question', side_effect=[BUTTON.No, BUTTON.Yes]):
        form.accept()
        assert len(get_songs(form)) == 1
        form.accept()
    assert [SongXML().get_verses(song.lyrics)[0][1] for song in get_songs(form)] == ['Uno', 'Diverso']


@pytest.mark.parametrize('answer, is_closed', [(BUTTON.Cancel, False), (BUTTON.Discard, True)])
def test_reject_asks(answer: BUTTON, is_closed: bool, form: TextImportForm):
    """Test that closing the form does not lose a song by accident"""
    form.set_text('1) Uno')
    closed = MagicMock()
    form.rejected.connect(closed)
    with patch(f'{FORM}.QtWidgets.QMessageBox.question', return_value=answer):
        form.reject()
    assert closed.called is is_closed


def test_paste(form: TextImportForm):
    """Test that text is preferred to its own picture, while a picture on its own is read"""
    form.read_image = MagicMock()
    form.source_edit.image_received.disconnect()
    form.source_edit.image_received.connect(form.read_image)
    data = QtCore.QMimeData()
    data.setImageData(QtGui.QImage(5, 5, QtGui.QImage.Format.Format_RGB32))
    form.source_edit.insertFromMimeData(data)
    form.read_image.assert_called_once()
    data.setText('1) Uno')
    form.source_edit.insertFromMimeData(data)
    form.read_image.assert_called_once()
    assert form.source_edit.toPlainText() == '1) Uno'


@patch(f'{FORM}.is_available', MagicMock(return_value=True))
@patch(f'{FORM}.is_thread_finished', MagicMock(return_value=True))
@patch(f'{FORM}.run_thread')
def test_read_images(mocked_run_thread: MagicMock, form: TextImportForm):
    """Test that images are read one at a time, are added to the text, and that the song cannot be saved meanwhile"""
    image = QtGui.QImage(5, 5, QtGui.QImage.Format.Format_RGB32)
    form.set_text('1) Uno')
    form.read_image(image)
    form.read_image(image)
    assert mocked_run_thread.call_count == 1
    assert not form.save_button.isEnabled()
    form.on_image_read('2) Due', ['2) Due'])
    assert mocked_run_thread.call_count == 2
    form.on_image_failed('broken')
    assert form.save_button.isEnabled()
    assert form.source_edit.toPlainText() == '1) Uno\n\n2) Due'
    assert form.verses_edit.toPlainText() == '[Verse 1]\nUno\n\n[Verse 2]\nDue'
    form.read_image(QtGui.QImage())
    assert mocked_run_thread.call_count == 2
