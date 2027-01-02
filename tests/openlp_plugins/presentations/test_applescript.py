"""
Tests for the search of the applications which show presentations on a Mac
"""
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest
from PySide6 import QtGui

from openlp.plugins.presentations.lib import applescriptbasecontroller, keynotecontroller, powerpointmaccontroller


BASE = 'openlp.plugins.presentations.lib.applescriptbasecontroller'
CONTROLLERS = [(keynotecontroller, 'KeynoteController', '10.0', '14.4'),
               (powerpointmaccontroller, 'PowerPointMacController', '14.7.7', '16.93.1')]


@pytest.fixture
def mac():
    """
    A Mac without applications. Set the version to install one.
    """
    kit = MagicMock()
    workspace = kit.NSWorkspace.sharedWorkspace.return_value

    def install(version):
        workspace.URLForApplicationWithBundleIdentifier_.return_value = 'file:///App.app' if version else None
        kit.NSBundle.bundleWithURL_.return_value.objectForInfoDictionaryKey_.return_value = version

    install(None)
    script = SimpleNamespace(AppleScript=MagicMock(), ScriptError=type('ScriptError', (Exception,), {}))
    with patch.dict(sys.modules, {'AppKit': kit}), patch(f'{BASE}.is_macosx', return_value=True), \
            patch(f'{BASE}.APPLESCRIPT_AVAILABLE', True), \
            patch.object(applescriptbasecontroller, 'applescript', script, create=True), \
            patch.object(keynotecontroller, 'applescript', script), \
            patch.object(powerpointmaccontroller, 'applescript', script), \
            patch(f'{BASE}.PresentationController.__init__', return_value=None):
        yield SimpleNamespace(install=install, script=script)


@pytest.mark.parametrize('module, name, old, new', CONTROLLERS)
def test_missing_application(mac, module, name, old, new):
    """
    No script may name a missing application, as macOS would ask where it is and OpenLP would not start
    """
    controller = getattr(module, name)(MagicMock())
    assert controller.check_available() is False
    scripts = [call.args[0] for call in mac.script.AppleScript.call_args_list]
    assert scripts == [applescriptbasecontroller.DEFAULT_APPLESCRIPT]


@pytest.mark.parametrize('module, name, old, new', CONTROLLERS)
def test_versions(mac, module, name, old, new):
    """
    Only the versions which can be controlled are used
    """
    mac.install(old)
    assert getattr(module, name)(MagicMock()).check_available() is False
    mac.install(new)
    assert getattr(module, name)(MagicMock()).check_available() is True


@pytest.mark.parametrize('module, name, old, new', CONTROLLERS)
def test_script_error(mac, module, name, old, new):
    """
    An application which does not know the script is not used, and OpenLP starts
    """
    mac.install(new)
    mac.script.AppleScript.side_effect = [MagicMock(), mac.script.ScriptError('unknown word')]
    assert getattr(module, name)(MagicMock()).check_available() is False


@pytest.fixture
def document(mac, tmp_path, settings):
    """
    A presentation of PowerPoint. The folders are made by the controller in the real program.
    """
    path = tmp_path / 'Slides.pptx'
    path.write_bytes(b'slides')
    controller = SimpleNamespace(applescript=MagicMock(), thumbnail_folder=tmp_path / 'thumbnails',
                                 temp_folder=tmp_path / 'temp', thumbnail_prefix='slide', remove_doc=MagicMock())
    return powerpointmaccontroller.PowerPointMacDocument(controller, path)


def _export(pages):
    """
    What PowerPoint does for the script: it saves a PDF file, the titles and the notes
    """
    def call(name, *parameters):
        if name != 'create_thumbs':
            return
        folder = Path(parameters[1])
        (folder / 'tmp.pdf').write_bytes(b'')
        if pages:
            writer = QtGui.QPdfWriter(str(folder / 'tmp.pdf'))
            painter = QtGui.QPainter(writer)
            for page in range(pages):
                if page:
                    writer.newPage()
                painter.fillRect(0, 0, 2000, 2000, QtGui.QColor('red'))
            painter.end()
        (folder / 'titles.txt').write_text('One\n')
        (folder / 'slideNotes1.txt').write_text('A note')
    return call


def test_powerpoint_slides(document):
    """
    The slides are counted, also when they were exported earlier, and nothing of the user is closed
    """
    script = document.controller.applescript.call
    script.side_effect = _export(3)

    assert document.load_presentation() and document.get_slide_count() == 3
    picture = QtGui.QImage(str(document.get_thumbnail_path(3, True)))
    assert max(picture.width(), picture.height()) == 1280
    assert picture.pixelColor(picture.width() // 2, picture.height() - 2).name() == '#ffffff'
    document.close_presentation()

    again = type(document)(document.controller, document.file_path)
    assert again.load_presentation() and again.get_slide_count() == 3
    assert again.is_blank() is False
    again.close_presentation()
    assert [call.args[0] for call in script.call_args_list] == ['create_thumbs']


def test_powerpoint_without_slides(document):
    """
    An export which did not work does not hold OpenLP, and the next one starts again
    """
    script = document.controller.applescript.call
    script.side_effect = _export(0)
    assert not document.load_presentation() and document.get_slide_count() == 0
    script.side_effect = _export(2)
    assert document.load_presentation() and document.get_slide_count() == 2


def test_keynote_slides(document):
    """
    Keynote has names of its own for the pictures
    """
    def call(name, *parameters):
        for number in range(1, 13):
            (Path(parameters[1]) / f'folder.{number:03d}.png').write_bytes(b'')

    document.controller.applescript.call.side_effect = call
    for _ in range(2):
        keynote = keynotecontroller.KeynoteDocument(document.controller, document.file_path)
        assert keynote.load_presentation() and keynote.get_slide_count() == 12
        assert keynote.get_thumbnail_path(10, True) and keynote.is_blank() is False


def test_close_shown_presentation(document):
    """
    What OpenLP has opened is closed again, once
    """
    script = document.controller.applescript.call
    with patch(f'{BASE}.ScreenList'):
        document.start_presentation()
    document.close_presentation()
    document.close_presentation()
    assert [call.args[0] for call in script.call_args_list] == ['start_presentation', 'close_presentation']
