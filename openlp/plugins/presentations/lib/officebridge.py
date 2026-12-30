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
Controls LibreOffice Impress. This file is not a part of the program: the Python of LibreOffice runs it in a process of
its own, as only that one can talk with LibreOffice. So it needs nothing but the standard library, and a LibreOffice
which hangs or closes does not take OpenLP with it.

Every line of the input is a request, every line of the output its answer, both in JSON:
``{"id": 1, "method": "open", "arguments": {...}}`` and ``{"id": 1, "result": ...}`` or ``{"id": 1, "error": "..."}``.
"""
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import uno
from com.sun.star.beans import PropertyValue

NOTES_SHAPE = 'com.sun.star.presentation.NotesShape'
TITLE_SHAPE = 'com.sun.star.presentation.TitleTextShape'
TEXT_SERVICE = 'com.sun.star.drawing.Text'


def make_property(name, value):
    """
    Make a property as LibreOffice wants it
    """
    result = PropertyValue()
    result.Name = name
    result.Value = value
    return result


class Bridge(object):
    """
    One LibreOffice with a profile of its own, which does not touch the one of the user
    """
    def __init__(self, program_path, profile_path):
        self.program_path = Path(program_path)
        self.profile_path = Path(profile_path)
        self.process = None
        self.context = None
        self.desktop = None
        self.documents = {}
        self.last_number = 0

    def connect(self):
        """
        Start LibreOffice, and wait until it answers
        """
        if self.desktop:
            try:
                self.desktop.getCurrentFrame()
                return
            except Exception:
                # It was closed or has crashed
                self.desktop = None
                self.documents.clear()
        self.profile_path.mkdir(parents=True, exist_ok=True)
        pipe = f'openlp-{os.getpid()}-{int(time.time())}'
        name = 'soffice.exe' if sys.platform == 'win32' else 'soffice'
        self.process = subprocess.Popen(
            [str(self.program_path / name), f'-env:UserInstallation={self.profile_path.as_uri()}', '--invisible',
             '--norestore', '--nologo', '--nodefault', '--nofirststartwizard', '--nolockcheck',
             f'--accept=pipe,name={pipe};urp;StarOffice.ComponentContext'],
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        local = uno.getComponentContext()
        resolver = local.ServiceManager.createInstanceWithContext('com.sun.star.bridge.UnoUrlResolver', local)
        end = time.monotonic() + 90
        while True:
            try:
                self.context = resolver.resolve(f'uno:pipe,name={pipe};urp;StarOffice.ComponentContext')
                break
            except Exception:
                if time.monotonic() > end:
                    raise RuntimeError('LibreOffice does not start')
                time.sleep(0.2)
        self.desktop = self.create('com.sun.star.frame.Desktop')
        self.configure()

    def create(self, service):
        """
        Create a service of LibreOffice
        """
        return self.context.ServiceManager.createInstanceWithContext(service, self.context)

    def configure(self):
        """
        The view for the presenter is on the tablet, and must not cover a screen of this computer
        """
        provider = self.create('com.sun.star.configuration.ConfigurationProvider')
        view = provider.createInstanceWithArguments(
            'com.sun.star.configuration.ConfigurationUpdateAccess',
            (make_property('nodepath', 'org.openoffice.Office.Impress'),))
        view.setHierarchicalPropertyValue('Misc/Start/EnablePresenterScreen', False)
        view.commitChanges()

    def open(self, path):
        """
        Open a presentation, without its macros

        :return: Its number, and what is written on the slides
        """
        self.connect()
        document = self.desktop.loadComponentFromURL(Path(path).as_uri(), '_blank', 0, (
            make_property('Hidden', True), make_property('ReadOnly', True), make_property('MacroExecutionMode', 0),
            make_property('UpdateDocMode', 0)))
        if document is None or not document.supportsService('com.sun.star.presentation.PresentationDocument'):
            if document is not None:
                document.close(True)
            raise ValueError('This is not a presentation')
        self.last_number += 1
        self.documents[self.last_number] = document
        pages = document.getDrawPages()
        slides = [pages.getByIndex(index) for index in range(pages.getCount())]
        return {'document': self.last_number, 'count': len(slides),
                'titles': [self.get_text(slide, lambda shape: shape.getShapeType() == TITLE_SHAPE) for slide in slides],
                'texts': [self.get_text(slide) for slide in slides],
                'notes': [self.get_text(slide.getNotesPage(), lambda shape: shape.getShapeType() == NOTES_SHAPE)
                          for slide in slides]}

    @staticmethod
    def get_text(page, test=None):
        """
        Get the text of the shapes of a page
        """
        shapes = [page.getByIndex(index) for index in range(page.getCount())]
        return '\n'.join(shape.getString() for shape in shapes
                         if shape.supportsService(TEXT_SERVICE) and (test is None or test(shape))).strip()

    def export(self, document, folder, width):
        """
        Save a picture of every slide, as it is when all its animations have ended

        :return: The paths
        """
        pages = self.documents[document].getDrawPages()
        paths = []
        for index in range(pages.getCount()):
            page = pages.getByIndex(index)
            path = Path(folder) / f'{index + 1}.png'
            graphic_filter = self.create('com.sun.star.drawing.GraphicExportFilter')
            graphic_filter.setSourceDocument(page)
            size = (make_property('PixelWidth', width), make_property('PixelHeight', width * page.Height // page.Width))
            graphic_filter.filter((make_property('URL', path.as_uri()), make_property('MediaType', 'image/png'),
                                   make_property('FilterData', uno.Any('[]com.sun.star.beans.PropertyValue', size))))
            paths.append(str(path))
        return paths

    def start(self, document, display=0):
        """
        Start to present

        :param display: The number of the screen from 1, or 0 for the one which the presentation wants
        """
        model = self.documents[document]
        presentation = model.getPresentation()
        if presentation.isRunning():
            return self.get_state(document)
        presentation.Display = display
        presentation.IsAlwaysOnTop = True
        # In a window it can hang for a minute
        presentation.IsFullScreen = True
        presentation.IsMouseVisible = False
        # It has to stay at the end, and not to go away or to start again
        presentation.IsEndless = False
        window = model.getCurrentController().getFrame().getContainerWindow()
        window.setVisible(True)
        presentation.start()
        end = time.monotonic() + 15
        while presentation.getController() is None:
            if time.monotonic() > end:
                raise RuntimeError('The presentation does not start')
            time.sleep(0.05)
        window.setVisible(False)
        return self.get_state(document)

    def get_control(self, document):
        """
        Get what moves the slides, or None if it is not running
        """
        model = self.documents.get(document)
        control = model.getPresentation().getController() if model else None
        return control if control and control.isRunning() else None

    def get_state(self, document):
        """
        Get where the presentation is
        """
        control = self.get_control(document)
        if control is None:
            return {'is_running': False, 'slide': 0, 'is_paused': False}
        return {'is_running': True, 'slide': control.getCurrentSlideIndex() + 1, 'is_paused': control.isPaused()}

    def goto(self, document, slide):
        """
        Show a slide, from 1
        """
        self.get_control(document).gotoSlideIndex(slide - 1)
        return self.get_state(document)

    def next(self, document):
        """
        Go on with the next animation, or the next slide. The last slide stays.
        """
        control = self.get_control(document)
        was_paused = control.isPaused()
        is_last = control.getCurrentSlideIndex() + 1 == self.documents[document].getDrawPages().getCount()
        control.gotoNextEffect()
        is_at_end = False
        if is_last and not was_paused:
            # LibreOffice shows a black page after the end, as a pause
            time.sleep(0.1)
            if not control.isRunning() or control.isPaused():
                control.gotoPreviousEffect()
                is_at_end = True
        return {**self.get_state(document), 'is_at_end': is_at_end}

    def previous(self, document):
        """
        Go back one animation or slide
        """
        control = self.get_control(document)
        is_first = control.getCurrentSlideIndex() == 0
        control.gotoPreviousEffect()
        return {**self.get_state(document), 'is_at_end': is_first and control.getCurrentSlideIndex() == 0}

    def blank(self, document):
        """
        Make the screen black
        """
        self.get_control(document).blankScreen(0)
        return self.get_state(document)

    def resume(self, document):
        """
        Go on after a pause
        """
        self.get_control(document).resume()
        return self.get_state(document)

    def stop(self, document):
        """
        Take the presentation away from the screen
        """
        if document in self.documents:
            self.documents[document].getPresentation().end()

    def close(self, document):
        """
        Close the file
        """
        model = self.documents.pop(document, None)
        if model:
            model.getPresentation().end()
            model.close(True)

    def quit(self):
        """
        Close everything
        """
        for document in list(self.documents):
            try:
                self.close(document)
            except Exception:
                pass
        if self.desktop:
            try:
                self.desktop.terminate()
            except Exception:
                # The answer is lost, as it has closed
                pass
        if self.process:
            try:
                self.process.wait(10)
            except subprocess.TimeoutExpired:
                self.process.kill()


def main():
    """
    Answer until the input ends, which also happens when OpenLP closes in an unexpected way
    """
    sys.stdin.reconfigure(encoding='utf-8')
    sys.stdout.reconfigure(encoding='utf-8')
    bridge = Bridge(sys.argv[1], sys.argv[2])
    methods = ('connect', 'open', 'export', 'start', 'get_state', 'goto', 'next', 'previous', 'blank', 'resume',
               'stop', 'close')
    try:
        for line in sys.stdin:
            request = json.loads(line)
            answer = {'id': request['id']}
            try:
                if request['method'] not in methods:
                    raise ValueError('Unknown method')
                answer['result'] = getattr(bridge, request['method'])(**request['arguments'])
            except Exception as error:
                answer['error'] = f'{type(error).__name__}: {error}'
            print(json.dumps(answer), flush=True)
    finally:
        bridge.quit()


if __name__ == '__main__':
    main()
