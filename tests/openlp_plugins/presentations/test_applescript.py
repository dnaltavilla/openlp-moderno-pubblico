"""
Tests for the search of the applications which show presentations on a Mac
"""
import sys
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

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
