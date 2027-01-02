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
This module is for controlling keynote.
"""
import logging
try:
    import applescript
except ImportError:
    applescript = None

from openlp.plugins.presentations.lib.applescriptbasecontroller import AppleScriptBaseController, \
    AppleScriptBaseDocument, get_application_version

from PySide6.QtPdf import QPdfDocument
from PySide6.QtCore import Qt
from PySide6.QtGui import QImage, QPainter

log = logging.getLogger(__name__)


POWERPOINT_MAC_APPLESCRIPT = """
on start_application()
    tell application "Microsoft PowerPoint"
        launch
        -- Wait for powerpoint to start
        tell application "System Events"
            repeat while true
                set PowerPointUp to (count of (every process whose name is "Microsoft PowerPoint")) > 0
                if PowerPointUp then
                    exit repeat
                else
                    delay 0.2
                end if
            end repeat
        end tell
    end tell
end start_application

-- helper function to write text to files
on write_file(fileName, theData)
    set fileDescriptor to open for access the fileName with write permission
    write theData to fileDescriptor as «class utf8»
    close access fileDescriptor
end write_file

-- helper function to create empty file
on create_empty_file(f)
    write_file(f, "")
    return (POSIX path of f) as POSIX file
end create_empty_file

on create_thumbs(documentName, outputPath)
    -- With a file instead of a name the system lets PowerPoint read it, without asking the user
    set documentFile to POSIX file documentName
    tell application "Microsoft PowerPoint"
        -- Open document
        try
            open documentFile
        on error
            open documentName
        end try
        -- wait for document to load, but not for ever, as PowerPoint may ask something
        set waitCount to 0
        repeat until document window 1 exists
            set waitCount to waitCount + 1
            if waitCount > 200 then error "PowerPoint did not open the file"
            delay 0.2
        end repeat
        -- Export slides to jpg
        --save active presentation in outputPath as save as PNG
        -- Export slides to pdf
        save active presentation in my create_empty_file(outputPath & "/tmp.pdf") as save as PDF
        -- Get the Presentation Notes and slide title
        set the slideTitles to ""
        -- The slides are there already, so that a problem with the notes does not matter
        try
        set titleTypes to {placeholder type title placeholder, placeholder type center title placeholder, ¬
            placeholder type vertical title placeholder}
        repeat with tSlide in (get slides of active presentation)
            -- Only handle non-hidden slides
            if hidden of slide show transition of tSlide is false then
                --text = slide.Shapes.Title.TextFrame.TextRange.Text
                -- Get the title of the current slide
                repeat with currentShape in (get shapes of tSlide)
                    tell currentShape to if has text frame then tell its text frame to if has text then
                        set aType to placeholder type of currentShape
                        if aType is not missing value and aType is in titleTypes then
                            set slideTitles to slideTitles & (content of its text range) & return
                            exit repeat
                        end if
                    end if
                end repeat
                set the noteText to ""
                repeat with t_shape in (get shapes of notes page of tSlide)
                    tell t_shape to if has text frame then tell its text frame to if has text then
                        -- get the note of this slide
                        set the noteText to (content of its text range)
                        exit repeat
                    end if
                end repeat
                -- Save note to file
                set noteFilename to outputPath & "/slideNotes" & (slide index of tSlide as string) & ".txt"
                my write_file(noteFilename, noteText)
            end if
        end repeat
        -- Save the titles to file
        set titlesFilename to outputPath & "/titles.txt"
        my write_file(titlesFilename, slideTitles)
        end try
        close active presentation
    end tell
end create_thumbs

on close_presentation()
    tell application "Microsoft PowerPoint"
        -- close presentation
        close active presentation
        -- Hide powerpoint
        tell application "System Events"
            set visible of application process "Microsoft PowerPoint" to false
        end tell
    end tell
end close_presentation

on start_presentation(documentName, new_top, new_left_pos, new_width, new_height, fullscreen)
    tell application "Microsoft PowerPoint"
        -- Open document
        open documentName
        -- wait for document to load
        repeat until document window 1 exists
            delay 0.2
        end repeat
        -- disable presenter console
        set showpresenterview of slide show settings of active presentation to 0
        -- set presentation to show presentation in window
        set show type of slide show settings of active presentation to slide show type window
        -- start presentation
        run slide show slide show settings of active presentation
        -- set the size and postion on presentation window
        set top of slide show window of active presentation to new_top
        set left position of slide show window of active presentation to new_left_pos
        if fullscreen is true then
            -- put it in fullscreen mode
            tell application "System Events" to tell process "Microsoft PowerPoint"
                set value of attribute "AXFullScreen" of front window to true
            end tell
        else
            set height of slide show window of active presentation to new_height
            set width of slide show window of active presentation to new_width
        end if
        -- move to the front
        activate
    end tell
end start_presentation

on stop_presentation()
    tell application "Microsoft PowerPoint"
        -- stop presenting - self.presentation.SlideShowWindow.View.Exit()
        exit slide show slide show view of slide show window 1
        -- close presentation
        close active presentation
        -- Hide powerpoint
        tell application "System Events"
            set visible of application process "Microsoft PowerPoint" to false
        end tell
    end tell
end stop_presentation

on is_loaded(documentPath)
    tell application "Microsoft PowerPoint"
        return (full name of active presentation is (documentPath as string))
    end tell
end is_loaded

on is_active()
    tell application "Microsoft PowerPoint"
        -- when the presentation window is out of focus it is paused, so check for both paused and running
        return (slide state of slide show view of slide show window of active presentation is ¬
            slide show state running) ¬
            or (slide state of slide show view of slide show window of active presentation is ¬
            slide show state paused)
    end tell
end is_active

on next_slide()
    tell application "Microsoft PowerPoint"
        --activate
        -- self.presentation.SlideShowWindow.View.Next()
        go to next slide slide show view of slide show window 1
        -- Print(?) slide number
        -- slide number of slide of slideshow view of slide show window of active presentation
    end tell
end next_slide

on previous_slide()
    tell application "Microsoft PowerPoint"
        --activate
        go to previous slide slide show view of slide show window 1
        -- Print(?) slide number
        -- self.presentation.SlideShowWindow.View.Slide.SlideNumber
        -- slide number of slide of view of slide show window of active presentation
    end tell
end previous_slide

on goto_slide(slideNumber)
    tell application "Microsoft PowerPoint"
        activate
        -- self.presentation.SlideShowWindow.View.GotoSlide(slideNumber)
        --go to slide slideNumber of slide show window of active presentation
        -- there seems to be no applescipt-way of going to a specific slide, so send keystroke
        tell application "System Events"
            keystroke (slideNumber as string)
            key code 36
        end tell
    end tell
end goto_slide

on get_current_slide()
    tell application "Microsoft PowerPoint"
        --activate
        -- Print(?) slide number
        return slide number of slide of slide show view of slide show window of active presentation
    end tell
end get_current_slide

on blank()
    tell application "Microsoft PowerPoint"
        --activate
        -- self.presentation.SlideShowWindow.View.State = 3
        --set state of slide of view of slide show window of active presentation to 3
        set slide state of slide show view of slide show window 1 to slide show state black screen
    end tell
end blank

on unblank()
    tell application "Microsoft PowerPoint"
        --activate
        -- self.presentation.SlideShowWindow.View.State = 1
        set slide state of slide show view of slide show window 1 to slide show state running
    end tell
end unblank
"""


class PowerPointMacController(AppleScriptBaseController):
    """
    Class to control interactions with a Powerpoint for Mac.
    As well as triggering the correct activities based on the users input.
    """
    log.info('PowerPointMacController loaded')
    base_class = False

    def __init__(self, plugin):
        """
        Initialise the class
        """
        log.debug('Initialising')
        super(PowerPointMacController, self).__init__(plugin, 'PowerPointMac', PowerPointMacDocument)
        self.compiled = False
        self.version = get_application_version('com.microsoft.PowerPoint')
        # Powerpoint 2016 or above
        if self.version >= (15,):
            # Compiled script expected to be set by subclasses
            try:
                self.applescript = applescript.AppleScript(POWERPOINT_MAC_APPLESCRIPT)
                self.compiled = True
            except applescript.ScriptError as error:
                log.warning('Powerpoint cannot be used: %s', error)
            self.supports = ['ppt', 'pps', 'pptx', 'ppsx', 'pptm']
            self.also_supports = ['odp']

    def check_available(self):
        """
        Program is able to run on this machine.
        """
        return self.compiled


class PowerPointMacDocument(AppleScriptBaseDocument):
    """
    Class which holds information and controls a single presentation.
    """

    def __init__(self, controller, document_path):
        """
        Constructor, store information about the file and initialise.

        :param controller:
        :param pathlib.Path document_path: Path to the document to load
        :rtype: None
        """
        log.debug('Init Presentation Applescript')
        super().__init__(controller, document_path)
        self.presentation_loaded = False

    def load_presentation(self):
        ret = super().load_presentation()
        if ret:
            # we make powerpoint export to PDF and then convert the pdf to thumbnails
            pdf_file = self.get_thumbnail_folder() / 'tmp.pdf'
            # if the pdf file does not exists anymore it is assume the convertion has been done
            if not pdf_file.exists():
                return True
            self.presentation_loaded = self._save_pages(pdf_file)
            pdf_file.unlink()
            return self.presentation_loaded
        return ret

    def _save_pages(self, pdf_file):
        """
        Make the pictures of the slides, which are also the ones for the audience when another device presents them

        :param pdf_file: The PDF file which PowerPoint saved
        :return: Whether there are slides
        """
        log.debug('converting pdf to png thumbnails using QPdf')
        pdf_doc = QPdfDocument(None)
        # The file is empty when PowerPoint was not allowed to write it
        error = pdf_doc.load(str(pdf_file))
        if error != QPdfDocument.Error.None_:
            log.error('The file of PowerPoint can not be read: %s', error)
            self.problem = 'PowerPoint did not save the slides'
            return False
        for number in range(pdf_doc.pageCount()):
            size = pdf_doc.pagePointSize(number).scaled(1280, 1280, Qt.AspectRatioMode.KeepAspectRatio).toSize()
            picture = pdf_doc.render(number, size)
            # The background is transparent where the page is white
            image = QImage(picture.size(), QImage.Format.Format_RGB32)
            image.fill(Qt.GlobalColor.white)
            painter = QPainter(image)
            painter.drawImage(0, 0, picture)
            painter.end()
            image.save(str(self.get_thumbnail_path(number + 1)), 'PNG')
        count = pdf_doc.pageCount()
        pdf_doc.close()
        return count > 0
