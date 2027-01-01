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
The :mod:`~openlp.core.ui.screenshareform` module contains the window which accepts the screens of other computers, and
the one which shows them to the audience.
"""
import html
import json
import logging
import time
import uuid

from PySide6 import QtCore, QtGui, QtMultimedia, QtMultimediaWidgets, QtWidgets

from openlp.core.api import pairing
from openlp.core.api.devicelist import DevicesForm
from openlp.core.api.devices import get_name
from openlp.core.common.applocation import AppLocation
from openlp.core.common.i18n import translate
from openlp.core.common.mixins import RegistryProperties
from openlp.core.common.enum import PluginStatus
from openlp.core.common.platform import is_macosx, is_win
from openlp.core.common.registry import Registry
from openlp.core.display.screens import ScreenList, has_audience_screen
from openlp.core.lib import ItemCapabilities, presenter, screenshare
from openlp.core.lib.programsound import ProgramSound
from openlp.core.lib.serviceitem import ServiceItem
from openlp.core.threading import run_thread
from openlp.core.ui import HideMode
from openlp.core.ui.guestform import make_qr_code
from openlp.core.ui.icons import UiIcons
from openlp.core.widgets.dialogs import create_scroll_area, fit_to_screen
from openlp.core.widgets.logo import LogoWindow
from openlp.core.widgets.outputbox import OutputBox
from openlp.core.widgets.wheelguard import WheelGuard
from openlp.plugins.presentations.lib.officeclient import OfficeDownloadWorker

log = logging.getLogger(__name__)

ITEM_NAME = 'screenshare'
UXPLAY_URL = 'https://github.com/FDH2/UxPlay'
# The settings of Windows for receiving a screen
PROJECT_URL = 'ms-settings:project'
# A free driver, with the MIT license, for computers without another monitor
VIRTUAL_DISPLAY_URL = 'https://github.com/VirtualDrivers/Virtual-Display-Driver'
# How old a code can be before the window shows another one, in seconds. It works for longer.
CODE_AGE = 150
# How long the code in a copied link works, in seconds
LINK_TIME = 900
# How much of a video the player reads to know what is in it, in bytes
PROBE_SIZE = 100000
# How often the previews get a picture of a screen which comes as a web page, in milliseconds
VIEW_TIME = 33
# After this time without a device the window tells what could be wrong, in seconds
HELP_TIME = 45

# Nothing is loaded from here: only a page with a secure address may choose an output for the sound
RECEIVER_ADDRESS = 'https://openlp.invalid/'
# The page tells what happens by changing its title
RECEIVER_PAGE = r'''<!DOCTYPE html><meta charset="utf-8">
<style>html, body { margin: 0; height: 100%; background: #000; overflow: hidden }
video, canvas { width: 100%; height: 100%; object-fit: contain }
/* What is wholly covered is not drawn, and then there would be a black moment when it goes on */
canvas { background: #000; inset: 0; opacity: .999; position: absolute }
[hidden] { display: none }</style>
<video id="video" autoplay muted playsinline></video><canvas id="kept" hidden></canvas>
<script>
'use strict';
const video = document.getElementById('video'), kept = document.getElementById('kept');
let isFrozen = false, peer = null, count = 0, answer = '', buffer = 500, numbers = null, before = null;
function tell(text) { document.title = text + '|' + (++count); }
// Without this the sound of a video arrives in mono
function addStereo(sdp) {
  const found = /a=rtpmap:(\d+) opus\/48000\/2/i.exec(sdp);
  return found ? sdp.replace(`a=fmtp:${found[1]} `, `a=fmtp:${found[1]} stereo=1;sprop-stereo=1;`) : sdp;
}
// The sender takes the first one it has. Phones and computers have a chip for H264, the others need the processor.
const CODECS = ['video/h264', 'video/vp9', 'video/vp8'];
function preferCodecs(connection) {
  const all = RTCRtpReceiver.getCapabilities('video').codecs;
  const place = codec => (CODECS.indexOf(codec.mimeType.toLowerCase()) + 1) || CODECS.length + 1;
  connection.getTransceivers().filter(one => one.receiver.track.kind === 'video').forEach(one => {
    try { one.setCodecPreferences([...all].sort((a, b) => place(a) - place(b))); } catch (error) { /* Any */ }
  });
}
// A connection starts with 300 kbit/s and takes up to a minute to find out that there is much more in a local network
function addSpeed(sdp) {
  const speed = 'x-google-start-bitrate=12000;x-google-max-bitrate=40000';
  const isVideo = number => new RegExp(`^a=rtpmap:${number} (?:H264|VP8|VP9|AV1)/`, 'im').test(sdp);
  return sdp.split('\r\n').map(line => {
    const codec = /^a=rtpmap:(\d+) /.exec(line), values = /^a=fmtp:(\d+) /.exec(line);
    if (codec && isVideo(codec[1]) && !sdp.includes(`a=fmtp:${codec[1]} `)) {
      return `${line}\r\na=fmtp:${codec[1]} ${speed}`;
    }
    // Level 4.2 is 1080p with 60 pictures. The one of the browser is only 720p, and some senders keep to it.
    return values && isVideo(values[1]) ?
      `${line.replace(/(profile-level-id=[0-9a-f]{4})(?:1f|0d|1e|28)/i, '$12a')};${speed}` : line;
  }).join('\r\n');
}
// The picture and the sound wait this long, together. What the network loses or delays arrives in the meantime.
function setBuffer(length) {
  buffer = length;
  if (!peer) { return; }
  peer.getReceivers().forEach(one => {
    if ('jitterBufferTarget' in one) { one.jitterBufferTarget = buffer; } else { one.playoutDelayHint = buffer / 1000; }
  });
}
// What arrives: pictures and Mbit in a second, how many of 100 packets were lost, and the size of the picture
async function countNumbers() {
  const mine = peer;
  if (!mine || mine.connectionState !== 'connected') { numbers = before = null; return; }
  // A connection can forget it when it begins
  setBuffer(buffer);
  const now = {time: performance.now(), pictures: 0, bytes: 0, lost: 0, packets: 0, frozen: 0, waited: 0, shown: 0};
  let size = [0, 0];
  (await mine.getStats()).forEach(one => {
    if (one.type !== 'inbound-rtp') { return; }
    now.bytes += one.bytesReceived || 0;
    if (one.kind !== 'video') { return; }
    Object.assign(now, {pictures: one.framesDecoded || 0, lost: one.packetsLost || 0, packets: one.packetsReceived || 0,
      frozen: one.totalFreezesDuration || 0, waited: one.jitterBufferDelay || 0,
      shown: one.jitterBufferEmittedCount || 0});
    size = [one.frameWidth || 0, one.frameHeight || 0];
  });
  if (mine !== peer) { return; }
  if (before) {
    const seconds = (now.time - before.time) / 1000, lost = Math.max(0, now.lost - before.lost);
    const all = lost + now.packets - before.packets;
    numbers = {pictures: Math.round((now.pictures - before.pictures) / seconds), width: size[0], height: size[1],
      speed: (now.bytes - before.bytes) * 8 / 1e6 / seconds, lost: all > 0 ? lost * 100 / all : 0,
      delay: Math.round((now.waited - before.waited) * 1000 / Math.max(1, now.shown - before.shown)),
      is_frozen: now.frozen - before.frozen > .2};
  }
  before = now;
}
setInterval(() => { countNumbers().catch(() => { numbers = null; }); }, 1000);
// How loud it is, or -1 without sound
function getLevel() {
  const all = peer ? peer.getReceivers().filter(one => one.track.kind === 'audio') : [];
  if (!all.length || !video.srcObject || !video.srcObject.getAudioTracks().length) { return -1; }
  return Math.max(0, ...all.map(one => one.getSynchronizationSources().map(source => source.audioLevel || 0)).flat());
}
// The sound comes out of the output with this name, or of the one of the system
async function setOutput(name) {
  try {
    const all = name ? await navigator.mediaDevices.enumerateDevices() : [];
    const found = all.find(one => one.kind === 'audiooutput' && !['default', 'communications'].includes(one.deviceId) &&
      one.label.startsWith(name));
    await video.setSinkId(found ? found.deviceId : '');
  } catch (error) { tell('output-error'); }
}
function closePeer() {
  if (peer) { peer.close(); }
  peer = null;
  video.srcObject = null;
}
// While it is paused the last picture is over the video, also when the device connects again. The video itself goes on:
// after a pause its clock sometimes stays where it is, although the pictures arrive.
function setFrozen(frozen) {
  if (frozen === isFrozen) { return; }
  isFrozen = frozen;
  if (isFrozen) {
    kept.width = video.videoWidth || 16;
    kept.height = video.videoHeight || 9;
    if (video.videoWidth) { kept.getContext('2d').drawImage(video, 0, 0); }
  }
  kept.hidden = !isFrozen;
}
async function takeOffer(sdp) {
  closePeer();
  const mine = peer = new RTCPeerConnection({ iceServers: [] });
  mine.ontrack = event => {
    video.srcObject = event.streams[0];
    setBuffer(buffer);
  };
  mine.onconnectionstatechange = () => { if (mine === peer) { setBuffer(buffer); tell(mine.connectionState); } };
  try {
    await mine.setRemoteDescription({ type: 'offer', sdp: sdp });
    preferCodecs(mine);
    const mineAnswer = await mine.createAnswer();
    await mine.setLocalDescription({ type: 'answer', sdp: addStereo(mineAnswer.sdp) });
    if (mine.iceGatheringState !== 'complete') {
      await Promise.race([new Promise(done => {
        mine.onicegatheringstatechange = () => { if (mine.iceGatheringState === 'complete') { done(); } };
      }), new Promise(done => setTimeout(done, 3000))]);
    }
    if (mine === peer) { answer = addSpeed(mine.localDescription.sdp); tell('answer'); }
  } catch (error) { if (mine === peer) { tell('error'); } }
}
</script>'''


class OutputWindow(QtWidgets.QWidget):
    """
    A window over the screen of the audience. Until the user shows it, it is not on any screen and has no sound.
    """
    # How loud it is, from 0 to 1, or -1 if it has no sound
    level_changed = QtCore.Signal(float)

    def __init__(self):
        """
        Create the window. It has no parent: the output must not go away together with another window.
        """
        super().__init__(None)
        self.setWindowFlags(QtCore.Qt.WindowType.FramelessWindowHint | QtCore.Qt.WindowType.Tool |
                            QtCore.Qt.WindowType.WindowStaysOnTopHint)
        if is_macosx():
            self.setAttribute(QtCore.Qt.WidgetAttribute.WA_MacAlwaysShowToolWindow, True)
        self.setAttribute(QtCore.Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setAttribute(QtCore.Qt.WidgetAttribute.WA_QuitOnClose, False)
        self.is_shown = False
        self.logo_window = None
        # With only one screen it is not shown, but whoever is there still wants to hear it
        self.is_heard = False
        self.volume = 1.0
        self.is_muted = False
        # The last picture stays, without sound
        self.is_frozen = False
        # The previews which get every picture, see show_frame
        self.viewers = []
        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

    def set_shown(self, is_shown):
        """
        Put it on the screen of the audience, or take it away
        """
        self.is_shown = self.is_heard = is_shown
        self.hide()
        self.setGeometry(ScreenList().current.display_geometry)
        # It has to be drawn also when it is not on a screen, for the preview
        self.setAttribute(QtCore.Qt.WidgetAttribute.WA_DontShowOnScreen, not is_shown)
        self.show()
        if is_shown:
            self.raise_()
        self.show_logo(is_shown)
        self.update_sound()

    def show_logo(self, is_shown):
        """
        Show the logo of the projector over this window, or take it away
        """
        if is_shown and self.logo_window is None:
            self.logo_window = LogoWindow(self.geometry)
        if self.logo_window:
            self.logo_window.set_wanted(is_shown)

    def closeEvent(self, event):
        """
        The logo goes away with the window
        """
        super().closeEvent(event)
        if self.logo_window:
            self.logo_window.remove()
            self.logo_window = None

    def set_live(self, is_shown):
        """
        It is live now: let the sound be heard, and put it on the screen of the audience if there is one

        :param is_shown: There is a screen for the audience
        """
        if is_shown:
            self.set_shown(True)
        else:
            if self.is_shown:
                self.set_shown(False)
            self.is_heard = True
            self.update_sound()

    def set_sound(self, volume, is_muted):
        """
        Set how loud it is while it is shown

        :param volume: From 0 to 1
        :param is_muted: Nothing is heard
        """
        self.volume, self.is_muted = volume, is_muted
        self.update_sound()

    def set_frozen(self, is_frozen):
        """
        Keep the last picture without sound, or go on with what arrives now
        """
        self.is_frozen = is_frozen
        self.update_sound()

    def is_silent(self):
        """
        May nothing be heard now?
        """
        return self.is_muted or self.is_frozen or not self.is_heard

    def update_sound(self):
        """
        Let the sound be as it should be now
        """

    def check_level(self):
        """
        Find out how loud it is. The signal tells it.
        """

    # Can it give every picture to a preview? If not, somebody has to ask with get_picture.
    has_frames = False

    def show_frame(self, frame):
        """
        Show a new picture in the previews too. The graphics card draws it, so this costs almost nothing.

        :param QtMultimedia.QVideoFrame frame: The picture
        """
        for viewer in self.viewers:
            if viewer.isVisible():
                viewer.videoSink().setVideoFrame(frame)

    def get_picture(self):
        """
        What it shows now
        """
        return self.grab()


class CapturedWindow(OutputWindow):
    """
    Shows a window of another program or a whole screen of this computer. Programs play their sound by themselves, so
    only the volume of the program is changed.
    """
    # What does not work
    failed = QtCore.Signal(str)
    has_frames = True

    def __init__(self):
        """
        Create the window
        """
        super().__init__()
        self.program_sound = None
        self.setStyleSheet('background: black')
        self.label = QtWidgets.QLabel(self)
        self.label.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        self.label.setSizePolicy(QtWidgets.QSizePolicy.Policy.Ignored, QtWidgets.QSizePolicy.Policy.Ignored)
        self.layout().addWidget(self.label)
        self.capture = None
        self.session = QtMultimedia.QMediaCaptureSession(self)
        self.sink = QtMultimedia.QVideoSink(self)
        self.session.setVideoSink(self.sink)
        self.sink.videoFrameChanged.connect(self.on_frame)
        self.set_shown(False)

    def start(self, source):
        """
        Start to capture

        :param source: The window or the screen, from get_sources
        """
        if isinstance(source, QtGui.QScreen):
            self.capture = QtMultimedia.QScreenCapture(self)
            self.capture.setScreen(source)
            self.session.setScreenCapture(self.capture)
        else:
            self.capture = QtMultimedia.QWindowCapture(self)
            self.capture.setWindow(source)
            self.session.setWindowCapture(self.capture)
            self.program_sound = ProgramSound(source.description())
        self.capture.errorOccurred.connect(lambda _, text: self.failed.emit(text))
        self.capture.start()
        self.update_sound()

    def stop(self):
        """
        Stop to capture
        """
        if self.capture:
            self.capture.stop()
        self.label.clear()
        if self.program_sound:
            self.program_sound.restore()
        self.program_sound = None

    def update_sound(self):
        """
        Let the sound be as it should be now
        """
        if self.program_sound:
            level = self.program_sound.apply(self.volume, self.is_silent())
            self.level_changed.emit(-1 if level is None else level)

    def check_level(self):
        """
        Find out how loud it is. The program could just have started to play.
        """
        self.update_sound()

    @QtCore.Slot(QtMultimedia.QVideoFrame)
    def on_frame(self, frame):
        """
        There is a new picture
        """
        if self.is_frozen:
            return
        self.show_frame(frame)
        image = frame.toImage()
        if not image.isNull():
            size = self.size() * self.devicePixelRatio()
            pixmap = QtGui.QPixmap.fromImage(image.scaled(size, QtCore.Qt.AspectRatioMode.KeepAspectRatio,
                                                          QtCore.Qt.TransformationMode.SmoothTransformation))
            pixmap.setDevicePixelRatio(self.devicePixelRatio())
            self.label.setPixmap(pixmap)


class SharedScreenWindow(OutputWindow):
    """
    Receives the video of another device. It has no sound until it is shown.
    """
    answered = QtCore.Signal(str)
    # The state of the connection: "connected", "disconnected", "failed" or "error"
    state_changed = QtCore.Signal(str)
    # What arrives through the network, see countNumbers in the page. Empty without a connection.
    numbers_changed = QtCore.Signal(dict)

    def __init__(self):
        """
        Create the window
        """
        # Need to import this inline to get around a QtWebEngine issue
        from PySide6 import QtWebEngineCore, QtWebEngineWidgets
        super().__init__()
        self.web_view = QtWebEngineWidgets.QWebEngineView(self)
        self.web_view.setContextMenuPolicy(QtCore.Qt.ContextMenuPolicy.NoContextMenu)
        self.web_view.settings().setAttribute(
            QtWebEngineCore.QWebEngineSettings.WebAttribute.PlaybackRequiresUserGesture, False)
        self.layout().addWidget(self.web_view)
        self.web_view.titleChanged.connect(self.on_title_changed)
        # To know the names of the outputs a page needs this permission. It never asks for the microphone.
        address = QtCore.QUrl(RECEIVER_ADDRESS)
        self.web_view.page().profile().queryPermission(
            address, QtWebEngineCore.QWebEnginePermission.PermissionType.MediaAudioCapture).grant()
        # What was asked before the page was ready, or None. A device can come back as soon as OpenLP is open.
        self.waiting_scripts = []
        self.web_view.loadFinished.connect(self.on_loaded)
        self.web_view.setHtml(RECEIVER_PAGE, address)
        self.set_shown(False)

    def on_loaded(self):
        """
        The page is ready
        """
        scripts, self.waiting_scripts = self.waiting_scripts, None
        for script in scripts or []:
            self.web_view.page().runJavaScript(script)

    def run(self, script):
        """
        Tell something to the page, as soon as it is ready
        """
        if self.waiting_scripts is None:
            self.web_view.page().runJavaScript(script)
        else:
            self.waiting_scripts.append(script)

    def update_sound(self):
        """
        Let the sound be as it should be now
        """
        self.run(f'video.volume = {self.volume}; video.muted = {json.dumps(self.is_silent())}; 0')

    def set_frozen(self, is_frozen):
        """
        Keep the last picture without sound, or go on with what arrives now
        """
        super().set_frozen(is_frozen)
        self.run(f'setFrozen({json.dumps(is_frozen)}); 0')

    def check_level(self):
        """
        Find out how loud it is
        """
        self.web_view.page().runJavaScript(
            'getLevel()', lambda level: self.level_changed.emit(-1 if level is None else level))
        self.web_view.page().runJavaScript(
            'JSON.stringify(numbers)', lambda text: self.numbers_changed.emit(json.loads(text or 'null') or {}))

    def set_buffer(self, length):
        """
        Choose how long the picture and the sound wait for what the network delays

        :param length: In milliseconds
        """
        self.run(f'setBuffer({int(length)}); 0')

    def set_output(self, name):
        """
        Choose where the sound comes out

        :param name: The name of the output, or nothing for the one of the system
        """
        self.run(f'setOutput({json.dumps(name)}); 0')

    def take_offer(self, sdp):
        """
        Connect to a computer
        """
        self.run(f'takeOffer({json.dumps(sdp)}); 0')

    def disconnect_sharer(self):
        """
        Close the connection
        """
        self.run('closePeer(); 0')

    def on_title_changed(self, title):
        """
        The page has something to tell
        """
        message, separator, _ = title.partition('|')
        if separator and message == 'answer':
            self.web_view.page().runJavaScript('answer', self.answered.emit)
        elif separator:
            self.state_changed.emit(message)


class VideoWindow(OutputWindow):
    """
    Plays the video of another device with every picture which it has sent, a little later. WebRTC, which is used for
    everything else, throws pictures away as soon as they are late.
    """
    # The state of the connection: "connected", "disconnected" or "error"
    state_changed = QtCore.Signal(str)
    # What arrives, as in SharedScreenWindow
    numbers_changed = QtCore.Signal(dict)
    has_frames = True

    def __init__(self):
        """
        Create the window
        """
        super().__init__()
        self.setStyleSheet('background: black')
        self.video_widget = QtMultimediaWidgets.QVideoWidget(self)
        self.layout().addWidget(self.video_widget)
        self.stream = None
        self.frame = None
        # A picture of the video which is played now has arrived
        self.has_started = False
        self.video_widget.videoSink().videoFrameChanged.connect(self.on_frame)
        # Where the pictures go while it is paused. The player goes on, so that it is not late afterwards.
        self.hidden_sink = QtMultimedia.QVideoSink(self)
        self.hidden_sink.videoFrameChanged.connect(self.on_hidden_frame)
        self.buffer = 0.5
        # How much later than on the device it is seen, in seconds
        self.delay = 0
        self.pictures = 0
        self.last_numbers = None
        self.samples = None
        self.audio_output = QtMultimedia.QAudioOutput(self)
        self.audio_buffer = QtMultimedia.QAudioBufferOutput(self)
        self.audio_buffer.audioBufferReceived.connect(self.on_audio_buffer)
        self.player = None
        self.pause_timer = QtCore.QTimer(self)
        self.pause_timer.setSingleShot(True)
        self.pause_timer.timeout.connect(self.on_pause_ended)
        self.set_shown(False)

    def play(self, stream):
        """
        Play a new video

        :param stream: The VideoStream
        """
        self.close_stream(is_kept=self.is_frozen)
        self.stream = stream
        # A new one for every video: what was still on its way in the old one can not arrive here
        self.player = QtMultimedia.QMediaPlayer(self)
        options = QtMultimedia.QPlaybackOptions()
        # Otherwise it looks at up to five seconds before it begins. The first bytes already tell everything. The intent
        # for low latency is worse: it throws away what it has looked at, also the picture which all the others need.
        options.setProbeSize(PROBE_SIZE)
        self.player.setPlaybackOptions(options)
        self.player.setAudioOutput(self.audio_output)
        self.player.setAudioBufferOutput(self.audio_buffer)
        self.player.setVideoOutput(self.hidden_sink if self.is_frozen else self.video_widget)
        self.player.errorOccurred.connect(self.on_error)
        self.player.setSource(QtCore.QUrl(stream.url))
        self.player.play()

    def close_stream(self, is_kept=False):
        """
        Stop the video

        :param is_kept: The last picture stays. Otherwise it is forgotten.
        """
        self.pause_timer.stop()
        stream, self.stream = self.stream, None
        if stream:
            stream.close()
        if self.player:
            self.player.setVideoOutput(self.hidden_sink)
            self.player.stop()
            self.player.deleteLater()
            if is_kept:
                self.keep_picture()
        self.has_started = False
        self.player = self.samples = self.last_numbers = None
        if not is_kept:
            self.frame = None

    def set_frozen(self, is_frozen):
        """
        Keep the last picture without sound, or go on with what arrives now
        """
        super().set_frozen(is_frozen)
        if self.player:
            self.player.setVideoOutput(self.hidden_sink if is_frozen else self.video_widget)
        if is_frozen:
            self.keep_picture()

    def keep_picture(self):
        """
        Show the last picture again, as the player takes it away when it leaves
        """
        if self.frame is not None:
            self.video_widget.videoSink().setVideoFrame(self.frame)

    def disconnect_sharer(self):
        """
        Close the connection
        """
        self.close_stream()
        self.numbers_changed.emit({})

    @QtCore.Slot(QtMultimedia.QVideoFrame)
    def on_frame(self, frame):
        """
        A picture is shown
        """
        # What stood in the queue when the user has paused must not be seen either
        if self.is_frozen or not frame.isValid() or not self.stream or not self.stream.start_time:
            return
        self.frame = frame
        self.show_frame(frame)
        self.count_frame(frame)

    @QtCore.Slot(QtMultimedia.QVideoFrame)
    def on_hidden_frame(self, frame):
        """
        A picture arrives while it is paused
        """
        if frame.isValid() and self.stream and self.stream.start_time:
            self.count_frame(frame)

    def count_frame(self, frame):
        """
        Find out how it goes
        """
        is_first = not self.has_started
        self.has_started = True
        self.pictures += 1
        if frame.startTime() >= 0:
            self.delay = time.monotonic() - self.stream.start_time - frame.startTime() / 1e6
        if is_first:
            self.state_changed.emit('connected')

    @QtCore.Slot(QtMultimedia.QAudioBuffer)
    def on_audio_buffer(self, samples):
        """
        Some sound is played
        """
        self.samples = samples

    def on_error(self, error, text):
        """
        The player can not go on. When the connection has ended this is normal, and the device begins again.
        """
        if self.stream and not self.stream.is_closed and not self.has_started:
            log.error('The video can not be played: %s %s', error, text)
            self.state_changed.emit('error')

    def set_buffer(self, length):
        """
        Choose how much later than on the device it is seen

        :param length: In milliseconds
        """
        self.buffer = length / 1000

    def adjust(self):
        """
        Keep the delay which the user wants, without losing a picture: wait, or play a little faster
        """
        if not self.player or not self.has_started or self.pause_timer.isActive():
            return
        missing = self.buffer - self.delay
        if missing > 0.15:
            self.player.pause()
            self.pause_timer.start(int(missing * 1000))
        else:
            # Nobody hears this difference. After the network was away the delay gets normal again.
            is_late = missing < (-0.35 if self.player.playbackRate() > 1 else -0.8)
            self.player.setPlaybackRate(1.04 if is_late else 1.0)

    def on_pause_ended(self):
        """
        Now it is as late as the user wants
        """
        if self.player:
            self.player.play()

    def update_sound(self):
        """
        Let the sound be as it should be now
        """
        self.audio_output.setVolume(self.volume)
        self.audio_output.setMuted(self.is_silent())

    def set_output(self, name):
        """
        Choose where the sound comes out

        :param name: The name of the output, or nothing for the one of the system
        """
        devices = [device for device in QtMultimedia.QMediaDevices.audioOutputs()
                   if name and device.description().startswith(name)]
        self.audio_output.setDevice(devices[0] if devices else QtMultimedia.QMediaDevices.defaultAudioOutput())

    def check_level(self):
        """
        Find out how loud it is and how well it goes
        """
        self.adjust()
        self.level_changed.emit(get_level(self.samples))
        now = (time.monotonic(), self.pictures, self.stream.received if self.stream else 0)
        before, self.last_numbers = self.last_numbers, now
        if self.frame is None or not self.has_started:
            self.numbers_changed.emit({})
        elif before and now[0] - before[0] > 0.2:
            seconds = now[0] - before[0]
            self.numbers_changed.emit({
                'width': self.frame.width(), 'height': self.frame.height(),
                'pictures': round((now[1] - before[1]) / seconds),
                'speed': max(0, now[2] - before[2]) * 8 / 1e6 / seconds, 'lost': 0, 'delay': self.delay * 1000,
                # The device always sends some pictures, also when nothing moves
                'is_frozen': now[1] == before[1] and not self.pause_timer.isActive(), 'is_video': True})
        else:
            self.last_numbers = before or now

    def get_picture(self):
        """
        What it shows now. The widget itself is drawn by the graphics card, so nothing can be taken from it.
        """
        if self.frame is None:
            picture = QtGui.QPixmap(320, 180)
            picture.fill(QtCore.Qt.GlobalColor.black)
            return picture
        return QtGui.QPixmap.fromImage(self.frame.toImage())


def get_level(samples):
    """
    Find out how loud some sound is

    :param samples: The QAudioBuffer, or None
    :return: From 0 to 1, or -1 if there is no sound
    """
    types = {QtMultimedia.QAudioFormat.SampleFormat.Int16: ('h', 32768),
             QtMultimedia.QAudioFormat.SampleFormat.Int32: ('i', 2147483648),
             QtMultimedia.QAudioFormat.SampleFormat.Float: ('f', 1)}
    if samples is None or not samples.isValid() or samples.format().sampleFormat() not in types:
        return -1
    letter, largest = types[samples.format().sampleFormat()]
    values = memoryview(bytes(samples.constData())).cast(letter)
    return max(map(abs, values), default=0) / largest


class ChoiceButton(QtWidgets.QPushButton):
    """
    A large button with a title and an explanation
    """
    def __init__(self, icon, title, text, parent=None):
        """
        Create the button
        """
        super().__init__(parent)
        self.setAccessibleName(title)
        self.setAccessibleDescription(text)
        self.setAutoDefault(False)
        self.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)
        layout = QtWidgets.QHBoxLayout(self)
        layout.setContentsMargins(14, 10, 14, 10)
        layout.setSpacing(14)
        icon_label = QtWidgets.QLabel(self)
        icon_label.setPixmap(icon.pixmap(QtCore.QSize(32, 32)))
        layout.addWidget(icon_label)
        self.text_label = QtWidgets.QLabel(f'<b>{title}</b><br>{text}', self)
        self.text_label.setWordWrap(True)
        layout.addWidget(self.text_label, 1)
        for label in (icon_label, self.text_label):
            label.setAttribute(QtCore.Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setSizePolicy(QtWidgets.QSizePolicy.Policy.Expanding, QtWidgets.QSizePolicy.Policy.Minimum)

    def hasHeightForWidth(self):
        """
        The text needs more lines when there is less space
        """
        return True

    def heightForWidth(self, width):
        """
        As high as the text
        """
        return self.layout().totalHeightForWidth(width)

    def sizeHint(self):
        """
        Buttons do not ask their layout by themselves
        """
        return QtCore.QSize(420, self.heightForWidth(max(self.width(), 300)))

    def minimumSizeHint(self):
        """
        The text is never cut off
        """
        return QtCore.QSize(220, self.heightForWidth(max(self.width(), 300)))

    def resizeEvent(self, event):
        """
        The height depends on the width
        """
        super().resizeEvent(event)
        self.updateGeometry()


class ScreenShareForm(QtWidgets.QDialog, RegistryProperties):
    """
    The window for the operator. Requests are only possible while it is receiving.
    """
    def __init__(self, parent=None):
        """
        Create the window
        """
        super().__init__(parent, QtCore.Qt.WindowType.WindowSystemMenuHint | QtCore.Qt.WindowType.WindowTitleHint |
                         QtCore.Qt.WindowType.WindowCloseButtonHint)
        self.server = None
        # What is on the screen or could be: the video of another device, or a window of this computer
        self.window = None
        self.receiver = None
        self.streamer = None
        self.captured = None
        # Only the sound of the other device arrives, and what is live stays
        self.is_only_sound = False
        # The audience only sees the last picture
        self.is_paused = False
        self.captured_name = ''
        # The item in the live panel
        self.live_item = None
        self.is_trusted = False
        # Where a device which is remembered was when it began to share
        self.device_addresses = {}
        self.requests = {}
        # The token and the name of who was accepted
        self.sharer = None
        self.offer_id = 0
        self.is_connected = False
        # What the user wants to show: one of the keys of get_choices, or None
        self.kind = None
        self.sources = []
        # The codes which let in a device, and when they were made
        self.codes = ('', '')
        self.code_time = self.wait_time = 0
        self.setup_ui()
        self.wheel_guard = WheelGuard(self)
        self.wheel_guard.protect(self)
        self.preview_timer = QtCore.QTimer(self)
        self.preview_timer.setInterval(500)
        self.preview_count = 0
        self.preview_timer.timeout.connect(self.update_preview)
        # For what does not tell its pictures: the previews ask for them
        self.view_timer = QtCore.QTimer(self)
        self.view_timer.setInterval(VIEW_TIME)
        self.view_timer.timeout.connect(self.update_view)
        self.sound_timer = QtCore.QTimer(self)
        self.sound_timer.setInterval(1000)
        self.sound_timer.timeout.connect(self.check_level)
        self.watch_timer = QtCore.QTimer(self)
        self.watch_timer.setInterval(1000)
        self.watch_timer.timeout.connect(self.on_watch)
        # The device tells nothing any more, so the audience does not see its last picture
        self.is_away = False
        self.device_timer = QtCore.QTimer(self)
        self.device_timer.setInterval(1000)
        self.device_timer.timeout.connect(self.update_devices)
        self.ask_timer = QtCore.QTimer(self)
        self.ask_timer.setSingleShot(True)
        self.ask_timer.setInterval(HELP_TIME * 1000)
        self.ask_timer.timeout.connect(self.on_nobody_came)
        self.download = None
        Registry().register_function('device_suspended', self.on_device_suspended)
        for name in ('start', 'stop', 'blank', 'unblank', 'interrupt', 'attempt_screenshot'):
            Registry().register_function(f'{ITEM_NAME}_{name}', getattr(self, f'on_live_{name}'))
        self.update_state()

    def setup_ui(self):
        """
        Create the widgets
        """
        self.setObjectName('screen_share_form')
        self.is_closing = False
        self.setWindowTitle(translate('OpenLP.ScreenShareForm', 'Present from Another Device'))
        fit_to_screen(self, QtCore.QSize(580, 680))
        main_layout = QtWidgets.QVBoxLayout(self)
        title_layout = QtWidgets.QHBoxLayout()
        self.back_button = QtWidgets.QPushButton(UiIcons().arrow_left, translate('OpenLP.ScreenShareForm', '&Back'),
                                                 self)
        title_layout.addWidget(self.back_button)
        self.title_label = QtWidgets.QLabel(self)
        font = self.title_label.font()
        font.setPointSizeF(font.pointSizeF() * 1.25)
        font.setBold(True)
        self.title_label.setFont(font)
        self.title_label.setWordWrap(True)
        title_layout.addWidget(self.title_label, 1)
        main_layout.addLayout(title_layout)
        self.pages = QtWidgets.QStackedWidget(self)
        main_layout.addWidget(self.pages, 1)
        self.choice_page = create_scroll_area(self._create_choice_page())
        self.device_page = create_scroll_area(self._create_device_page())
        self.guest_page = create_scroll_area(self._create_guest_page())
        self.window_page = create_scroll_area(self._create_window_page())
        for page in (self.choice_page, self.device_page, self.guest_page, self.window_page):
            self.pages.addWidget(page)

        # What is common to all of them
        # The same, as smooth as for the audience
        self.preview_video = QtMultimediaWidgets.QVideoWidget(self)
        self.preview_video.setFixedHeight(180)
        self.preview_video.setAccessibleName(translate('OpenLP.ScreenShareForm', 'Preview'))
        self.preview_video.hide()
        main_layout.addWidget(self.preview_video)
        main_layout.addWidget(self._create_sound_row())
        self.output_box = OutputBox(self)
        self.output_box.changed.connect(self.on_output_changed)
        main_layout.addWidget(self.output_box)
        self.sound_help_label = QtWidgets.QLabel(self)
        self.sound_help_label.setWordWrap(True)
        main_layout.addWidget(self.sound_help_label)
        main_layout.addWidget(self._create_network_row())
        self.output_box.hide()
        self.sound_help_label.hide()
        self.state_label = QtWidgets.QLabel(self)
        self.state_label.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        main_layout.addWidget(self.state_label)
        self.status_label = QtWidgets.QLabel(self)
        self.status_label.setTextFormat(QtCore.Qt.TextFormat.PlainText)
        self.status_label.setWordWrap(True)
        # A long text would be cut, because the window does not get higher by itself
        self.status_label.setMinimumHeight(self.status_label.fontMetrics().lineSpacing() * 2)
        main_layout.addWidget(self.status_label)
        action_layout = QtWidgets.QHBoxLayout()
        self.show_button = QtWidgets.QPushButton(UiIcons().live, '', self)
        self.show_button.setCheckable(True)
        self.disconnect_button = QtWidgets.QPushButton(translate('OpenLP.ScreenShareForm', '&Disconnect'), self)
        self.pause_button = QtWidgets.QPushButton(UiIcons().pause, '', self)
        self.pause_button.setCheckable(True)
        self.pause_button.setToolTip(translate('OpenLP.ScreenShareForm', 'The audience keeps seeing the last picture, '
                                               'without sound.'))
        action_layout.addWidget(self.show_button, 1)
        action_layout.addWidget(self.pause_button)
        action_layout.addWidget(self.disconnect_button)
        main_layout.addLayout(action_layout)
        for button in self.findChildren(QtWidgets.QPushButton):
            button.setAutoDefault(False)
        self.back_button.clicked.connect(lambda: self.show_kind(None))
        self.receive_button.clicked.connect(self.on_receive_clicked)
        self.request_list.currentRowChanged.connect(lambda: self.update_state())
        self.accept_button.clicked.connect(lambda: self.on_decide(True))
        self.reject_button.clicked.connect(lambda: self.on_decide(False))
        self.show_button.clicked.connect(self.on_show_clicked)
        self.pause_button.clicked.connect(self.set_paused)
        self.disconnect_button.clicked.connect(self.on_disconnect_clicked)
        self.refresh_button.clicked.connect(self.update_windows)
        self.capture_button.clicked.connect(self.on_capture_clicked)
        self.office_button.clicked.connect(self.on_office_clicked)
        self.show_kind(None)

    @staticmethod
    def get_choices():
        """
        What can be shown

        :return: A dictionary with the icon, the title, a description and the steps
        """
        scan = translate('OpenLP.ScreenShareForm', 'Connect the device to the same network as this computer, and scan '
                         'this code with its camera.')
        choices = {
            'file': (UiIcons().presentation,
                     translate('OpenLP.ScreenShareForm', 'A PowerPoint file, a PDF or pictures'),
                     translate('OpenLP.ScreenShareForm', 'From a tablet, a phone or another computer. The device shows '
                               'the notes and the next slide, and controls the slides and their videos.'),
                     [scan, translate('OpenLP.ScreenShareForm', 'On the device press "Choose a file".'),
                      translate('OpenLP.ScreenShareForm', 'Press "Present": it goes live, and the device controls '
                                'it.')]),
            'screen': (UiIcons().player, translate('OpenLP.ScreenShareForm', 'The screen of an Android device or of '
                                                   'another computer'),
                       translate('OpenLP.ScreenShareForm', 'Everything which is on that screen, or only one app or '
                                 'window.'),
                       [scan, translate('OpenLP.ScreenShareForm', 'On the device press "Share the screen". Android '
                                        'needs the free app of OpenLP, which the page gives you the first time. On a '
                                        'computer choose the whole screen, the second screen or a window.'),
                        translate('OpenLP.ScreenShareForm', 'On Android choose "Video" when no frame may be lost, '
                                  '"Slides and texts" when it has to be quick, or "Only the sound".'),
                        translate('OpenLP.ScreenShareForm', 'It goes live as soon as it is connected. Here you can '
                                  'take it off.')]),
            'window': (UiIcons().desktop, translate('OpenLP.ScreenShareForm', 'A window or a second screen of this '
                                                    'computer'),
                       translate('OpenLP.ScreenShareForm', 'For example a browser, while you go on working with '
                                 'OpenLP.'),
                       [translate('OpenLP.ScreenShareForm', 'Choose the window or the screen. The one of the audience '
                                  'is not in the list.'),
                        translate('OpenLP.ScreenShareForm', 'Look at the preview, and then press "Go Live".')]),
            'ipad': (UiIcons().phone,
                     translate('OpenLP.ScreenShareForm', 'The screen of an iPad or iPhone'),
                     translate('OpenLP.ScreenShareForm', 'With AirPlay and a free program on this computer.'),
                     [translate('OpenLP.ScreenShareForm', 'Install the free program <a href="{url}">UxPlay</a> on this '
                                'computer and start it.').format(url=UXPLAY_URL),
                      translate('OpenLP.ScreenShareForm', 'On the iPad open the Control Center, Screen Mirroring, and '
                                'choose it.'),
                      translate('OpenLP.ScreenShareForm', 'Choose its window here, and press "Go Live".')]),
            'cast': (UiIcons().live,
                     translate('OpenLP.ScreenShareForm', 'The cast button of PowerPoint on Android'),
                     translate('OpenLP.ScreenShareForm', 'With the wireless display of Windows (Miracast). The device '
                               'keeps the notes for itself.'),
                     [translate('OpenLP.ScreenShareForm', 'Open <a href="{url}">Projecting to this PC</a> in the '
                                'settings of Windows. The first time it asks to add "Wireless Display". Then start '
                                'the app "Connect" or "Wireless Display" from there.').format(url=PROJECT_URL),
                      translate('OpenLP.ScreenShareForm', 'On the device open "Smart View", "Cast" or "Wireless '
                                'display", choose this computer, and start the slide show in PowerPoint.'),
                      translate('OpenLP.ScreenShareForm', 'Choose its window here, and press "Go Live".'),
                      translate('OpenLP.ScreenShareForm', 'Is this computer not in the list? Some devices, for example '
                                'the Pixel, only know Google Cast, which only works with devices certified by Google. '
                                'Then use the app of OpenLP: its button in the quick settings sends the screen while '
                                'PowerPoint is open.')]),
            'guest': (UiIcons().users, translate('OpenLP.ScreenShareForm', 'The computer of a guest'),
                      translate('OpenLP.ScreenShareForm', 'Guests do not get any other right, and you accept every '
                                'request.'), [])}
        if not is_win():
            del choices['cast']
        return choices

    def show_kind(self, kind):
        """
        Show the steps for what the user wants

        :param kind: One of the keys of get_choices, or None to choose again
        """
        self.kind = kind
        self.back_button.setVisible(kind is not None)
        page = {'file': self.device_page, 'screen': self.device_page, 'window': self.window_page,
                'ipad': self.window_page, 'cast': self.window_page,
                'guest': self.guest_page}.get(kind, self.choice_page)
        self.pages.setCurrentWidget(page)
        if kind is None:
            self.title_label.setText(translate('OpenLP.ScreenShareForm', 'What do you want to show?'))
            return
        _, title, _, steps = self.get_choices()[kind]
        self.title_label.setText(title)
        text = '<ol>' + ''.join(f'<li>{step}</li>' for step in steps) + '</ol>'
        if page is self.device_page:
            self.steps_label.setText(text)
            self.office_box.setVisible(kind == 'file')
            self.wait_time = time.monotonic()
            self.update_devices()
        elif page is self.window_page:
            self.window_steps_label.setText(text)
            self.window_help_label.setVisible(kind == 'window')
            self.update_windows()

    def _create_choice_page(self):
        """
        The first page, with everything which can be shown
        """
        page = QtWidgets.QWidget(self.pages)
        layout = QtWidgets.QVBoxLayout(page)
        self.choice_buttons = {}
        for kind, (icon, title, text, _) in self.get_choices().items():
            button = ChoiceButton(icon, title, text, page)
            button.clicked.connect(lambda _=False, kind=kind: self.show_kind(kind))
            layout.addWidget(button)
            self.choice_buttons[kind] = button
        layout.addStretch()
        return page

    def _create_sound_row(self):
        """
        The volume of what is shown
        """
        self.sound_row = QtWidgets.QWidget(self)
        layout = QtWidgets.QHBoxLayout(self.sound_row)
        layout.setContentsMargins(0, 0, 0, 0)
        self.mute_button = QtWidgets.QToolButton(self.sound_row)
        self.mute_button.setCheckable(True)
        self.volume_slider = QtWidgets.QSlider(QtCore.Qt.Orientation.Horizontal, self.sound_row)
        self.volume_slider.setRange(0, 100)
        self.volume_slider.setValue(100)
        self.volume_slider.setAccessibleName(translate('OpenLP.ScreenShareForm', 'Volume'))
        self.volume_slider.setToolTip(translate('OpenLP.ScreenShareForm', 'Volume'))
        self.sound_label = QtWidgets.QLabel(self.sound_row)
        layout.addWidget(self.mute_button)
        layout.addWidget(self.volume_slider, 1)
        layout.addWidget(self.sound_label)
        self.sound_row.hide()
        self.mute_button.toggled.connect(self.on_sound_changed)
        self.volume_slider.valueChanged.connect(self.on_sound_changed)
        self.on_sound_changed()
        return self.sound_row

    def _create_network_row(self):
        """
        How well the network works, and the buffer which hides its hiccups
        """
        self.network_row = QtWidgets.QWidget(self)
        layout = QtWidgets.QVBoxLayout(self.network_row)
        layout.setContentsMargins(0, 0, 0, 0)
        line = QtWidgets.QHBoxLayout()
        text = translate('OpenLP.ScreenShareForm', '&Buffer:')
        label = QtWidgets.QLabel(text, self.network_row)
        self.buffer_combo_box = QtWidgets.QComboBox(self.network_row)
        self.buffer_combo_box.setToolTip(translate(
            'OpenLP.ScreenShareForm', 'The picture and the sound wait this long, always together. A longer buffer '
            'hides more of the hiccups of the Wi-Fi, but what you do on the device is seen later.'))
        self.buffer_combo_box.setSizePolicy(QtWidgets.QSizePolicy.Policy.Ignored, QtWidgets.QSizePolicy.Policy.Fixed)
        seconds = translate('OpenLP.ScreenShareForm', '{number} seconds')
        for length, name in (
                (0, translate('OpenLP.ScreenShareForm', 'None (slides)')),
                (250, seconds.format(number=QtCore.QLocale().toString(0.25))),
                (500, translate('OpenLP.ScreenShareForm', '{number} seconds (recommended for videos)').format(
                    number=QtCore.QLocale().toString(0.5))),
                (1000, translate('OpenLP.ScreenShareForm', '1 second')),
                (2000, translate('OpenLP.ScreenShareForm', '2 seconds (weak Wi-Fi)'))):
            self.buffer_combo_box.addItem(name, length)
        row = self.buffer_combo_box.findData(self.settings.value('core/screen share buffer'))
        self.buffer_combo_box.setCurrentIndex(row if row >= 0 else 2)
        label.setBuddy(self.buffer_combo_box)
        line.addWidget(label)
        line.addWidget(self.buffer_combo_box, 1)
        layout.addLayout(line)
        self.network_label = QtWidgets.QLabel(self.network_row)
        self.network_label.setWordWrap(True)
        layout.addWidget(self.network_label)
        self.network_row.hide()
        self.buffer_combo_box.currentIndexChanged.connect(self.on_buffer_changed)
        return self.network_row

    def on_buffer_changed(self, *_):
        """
        Wait longer or shorter, also while something is live
        """
        length = self.buffer_combo_box.currentData()
        self.settings.setValue('core/screen share buffer', length)
        if self.server:
            self.server.delay = length / 1000
        for window in (self.receiver, self.streamer):
            if window:
                window.set_buffer(length)

    def is_device(self):
        """
        Is it another device, and not a window of this computer?
        """
        return self.window is not None and self.window in (self.receiver, self.streamer)

    def on_numbers_changed(self, numbers):
        """
        Tell how well the network works

        :param numbers: What the page of the receiver has counted, or nothing without a connection
        """
        self.network_row.setVisible(bool(numbers) and self.is_connected and self.is_device())
        if not numbers:
            return
        locale = QtCore.QLocale()
        speed, lost, delay = (locale.toString(float(value), 'f', 1)
                              for value in (numbers['speed'], numbers['lost'], numbers['delay'] / 1000))
        lost_pictures = 0
        if self.is_only_sound:
            text = translate('OpenLP.ScreenShareForm', '{speed} kbit/s, {lost} % of the packets lost, delay {delay} s')
            speed = locale.toString(round(numbers['speed'] * 1000))
        elif numbers.get('is_video'):
            text = translate('OpenLP.ScreenShareForm', '{width} × {height}, {pictures} frames per second, '
                             '{speed} Mbit/s, {lost_pictures} frames lost, delay {delay} s')
            lost_pictures = self.server.get_numbers(self.sharer[0]).get('lost', 0) if self.sharer else 0
        else:
            text = translate('OpenLP.ScreenShareForm', '{width} × {height}, {pictures} frames per second, '
                             '{speed} Mbit/s, {lost} % of the packets lost, delay {delay} s')
        text = text.format(width=numbers['width'], height=numbers['height'], pictures=numbers['pictures'], speed=speed,
                           lost=lost, delay=delay, lost_pictures=lost_pictures)
        # A still slide needs almost nothing, so only what gets lost or stops tells something about the network
        if not self.is_paused and (numbers['is_frozen'] or numbers['lost'] >= 3):
            advice = translate('OpenLP.ScreenShareForm', 'The network cannot keep up: choose a longer buffer, get '
                               'closer to the router or connect this computer with a cable.')
            text = f'{text}<br><b>{advice}</b>'
        self.network_label.setText(text)

    def on_sound_changed(self, *_):
        """
        Set the volume
        """
        is_muted = self.mute_button.isChecked()
        self.mute_button.setIcon(UiIcons().sound_off if is_muted else UiIcons().sound)
        text = translate('OpenLP.ScreenShareForm', 'Turn the sound on') if is_muted else \
            translate('OpenLP.ScreenShareForm', 'Mute')
        self.mute_button.setToolTip(text)
        self.mute_button.setAccessibleName(text)
        if self.window:
            self.window.set_sound(self.volume_slider.value() / 100, is_muted)

    def check_level(self):
        """
        Ask the window how loud it is
        """
        if self.window:
            self.window.check_level()

    def on_level_changed(self, level):
        """
        Show whether there is sound, so that it is clear when an app does not give it

        :param level: From 0 to 1, or -1 without sound
        """
        self.sound_row.setVisible(level >= 0 and self.window is not None)
        if level < 0.0005:
            text = translate('OpenLP.ScreenShareForm', 'Silence')
        elif self.window and self.window.is_heard:
            text = translate('OpenLP.ScreenShareForm', 'Sound is arriving')
        else:
            text = translate('OpenLP.ScreenShareForm', 'Sound is arriving, only heard when live')
        self.sound_label.setText(text)
        self.update_sound_help(level)

    def on_output_changed(self, name):
        """
        The sound has to come out of another output
        """
        for window in (self.receiver, self.streamer):
            if window:
                window.set_output(name)
        self.check_level()

    def update_sound_help(self, level):
        """
        Tell where the sound is heard, or why it is not. Programs of this computer choose their output by themselves.

        :param level: From 0 to 1, or -1 without sound
        """
        is_device = self.is_device()
        self.output_box.setVisible(is_device)
        self.sound_help_label.setVisible(is_device)
        if not is_device:
            return
        if level < 0:
            text = translate('OpenLP.ScreenShareForm', '<b>This device sends no sound.</b> To send it, share again '
                             'and choose "With the sound of this device".')
        elif self.mute_button.isChecked() or not self.volume_slider.value():
            text = translate('OpenLP.ScreenShareForm', '<b>Not heard:</b> the sound is off here.')
        elif not self.live_item and not self.window.is_heard:
            text = translate('OpenLP.ScreenShareForm', '<b>Not heard yet:</b> the sound starts when you press "Go '
                             'Live".')
        elif not self.window.is_heard:
            text = translate('OpenLP.ScreenShareForm', '<b>Not heard now:</b> the screen is hidden. Show it again to '
                             'hear the sound.')
        elif level < 0.0005:
            text = translate('OpenLP.ScreenShareForm', '<b>Only silence arrives.</b> Play something on the device. '
                             'Some apps do not let others send their sound.')
        else:
            text = translate('OpenLP.ScreenShareForm', '<b>It is heard from:</b> {name}').format(
                name=html.escape(self.output_box.get_name()))
        self.sound_help_label.setText(text)

    def start_sound(self):
        """
        Watch the sound of a new window. It starts at the volume which is set, and is not muted.
        """
        self.mute_button.setChecked(False)
        self.on_sound_changed()
        if self.is_device():
            self.output_box.load()
            self.window.set_output(self.output_box.combo_box.currentData())
            self.window.set_buffer(self.buffer_combo_box.currentData())
        self.sound_timer.start()
        self.check_level()

    def _create_guest_page(self):
        """
        For somebody without a password, who has to be accepted
        """
        page = QtWidgets.QWidget(self.pages)
        layout = QtWidgets.QVBoxLayout(page)
        self.receive_button = QtWidgets.QPushButton(page)
        self.receive_button.setCheckable(True)
        layout.addWidget(self.receive_button)
        self.help_label = QtWidgets.QLabel(page)
        self.help_label.setWordWrap(True)
        self.help_label.setTextInteractionFlags(QtCore.Qt.TextInteractionFlag.TextSelectableByMouse |
                                                QtCore.Qt.TextInteractionFlag.TextSelectableByKeyboard)
        layout.addWidget(self.help_label)
        self.request_list = QtWidgets.QListWidget(page)
        self.request_list.setAccessibleName(translate('OpenLP.ScreenShareForm', 'Requests'))
        self.request_list.setMaximumHeight(90)
        layout.addWidget(self.request_list)
        request_layout = QtWidgets.QHBoxLayout()
        self.accept_button = QtWidgets.QPushButton(translate('OpenLP.ScreenShareForm', '&Accept'), page)
        self.reject_button = QtWidgets.QPushButton(translate('OpenLP.ScreenShareForm', '&Reject'), page)
        request_layout.addWidget(self.accept_button)
        request_layout.addWidget(self.reject_button)
        layout.addLayout(request_layout)
        layout.addStretch()
        return page

    def _create_window_page(self):
        """
        Another program of this computer, which can also be one which receives the screen of an iPad
        """
        page = QtWidgets.QWidget(self.pages)
        layout = QtWidgets.QVBoxLayout(page)
        self.window_steps_label = QtWidgets.QLabel(page)
        self.window_steps_label.setWordWrap(True)
        self.window_steps_label.setOpenExternalLinks(True)
        layout.addWidget(self.window_steps_label)
        window_layout = QtWidgets.QHBoxLayout()
        self.window_combo_box = QtWidgets.QComboBox(page)
        self.window_combo_box.setAccessibleName(translate('OpenLP.ScreenShareForm', 'Window or screen'))
        self.window_combo_box.setSizePolicy(QtWidgets.QSizePolicy.Policy.Ignored, QtWidgets.QSizePolicy.Policy.Fixed)
        window_layout.addWidget(self.window_combo_box, 1)
        self.refresh_button = QtWidgets.QPushButton(translate('OpenLP.ScreenShareForm', 'Re&fresh'), page)
        window_layout.addWidget(self.refresh_button)
        layout.addLayout(window_layout)
        self.capture_button = QtWidgets.QPushButton(translate('OpenLP.ScreenShareForm', '&Show in the Preview'), page)
        layout.addWidget(self.capture_button)
        self.window_help_label = QtWidgets.QLabel(translate(
            'OpenLP.ScreenShareForm', '<b>A second screen only for what you want to show</b><br>Connect another '
            'monitor to this computer, and choose "Extend these displays" in the display settings of the system. Move '
            'there what everybody may see, and choose that screen here: the rest stays private. Without another '
            'monitor, Windows can have a virtual one with the free <a href="{url}">Virtual Display Driver</a>.'
            '<br><br><b>Android without the app</b><br>Windows can also receive the screen of many devices: Settings, '
            'System, Projecting to this PC. Then choose its window here. Windows plays its sound.').format(
                url=VIRTUAL_DISPLAY_URL), page)
        self.window_help_label.setOpenExternalLinks(True)
        self.window_help_label.setWordWrap(True)
        layout.addWidget(self.window_help_label)

        layout.addStretch()
        return page

    def _create_device_page(self):
        """
        The page for who can log in. It sends a file or the screen, and controls it.
        """
        page = QtWidgets.QWidget(self.pages)
        layout = QtWidgets.QVBoxLayout(page)
        self.steps_label = QtWidgets.QLabel(page)
        self.steps_label.setWordWrap(True)
        layout.addWidget(self.steps_label)
        self.qr_label = QtWidgets.QLabel(page)
        self.qr_label.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.qr_label)
        self.devices_label = QtWidgets.QLabel(page)
        self.devices_label.setTextFormat(QtCore.Qt.TextFormat.PlainText)
        self.devices_label.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        self.devices_label.setWordWrap(True)
        layout.addWidget(self.devices_label)
        self.manual_label = QtWidgets.QLabel(translate(
            'OpenLP.ScreenShareForm', 'Without a camera, write this address in the browser, and then the code:'), page)
        self.manual_label.setWordWrap(True)
        layout.addWidget(self.manual_label)

        self.address_combo_box = QtWidgets.QComboBox(page)
        self.address_combo_box.setAccessibleName(translate('OpenLP.ScreenShareForm', 'Address'))
        self.address_combo_box.setToolTip(translate(
            'OpenLP.ScreenShareForm', 'If this computer is in more than one network, choose the one of the tablet'))
        self.address_combo_box.currentIndexChanged.connect(self.update_qr_code)
        address_layout = QtWidgets.QHBoxLayout()
        self.address_combo_box.setSizePolicy(QtWidgets.QSizePolicy.Policy.Ignored, QtWidgets.QSizePolicy.Policy.Fixed)
        address_layout.addWidget(self.address_combo_box, 1)
        self.link_button = QtWidgets.QPushButton(UiIcons().copy, translate('OpenLP.ScreenShareForm', '&Copy the Link'),
                                                 page)
        self.link_button.setToolTip(translate(
            'OpenLP.ScreenShareForm', 'Send it only to whom may present. The link contains the code, so whoever opens '
            'it does not have to write anything. On Android it opens the app, if it is installed.'))
        self.link_button.clicked.connect(self.on_link_clicked)
        address_layout.addWidget(self.link_button)
        layout.addLayout(address_layout)
        self.code_label = QtWidgets.QLabel(page)
        self.code_label.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        self.code_label.setTextInteractionFlags(QtCore.Qt.TextInteractionFlag.TextSelectableByMouse)
        font = self.code_label.font()
        font.setPointSizeF(font.pointSizeF() * 1.8)
        font.setBold(True)
        self.code_label.setFont(font)
        layout.addWidget(self.code_label)
        self.login_label = QtWidgets.QLabel(page)
        self.login_label.setWordWrap(True)
        layout.addWidget(self.login_label)
        self.access_button = QtWidgets.QPushButton(UiIcons().users, translate('OpenLP.ScreenShareForm',
                                                                              'De&vices and Access...'), page)
        self.access_button.setToolTip(translate(
            'OpenLP.ScreenShareForm', 'Suspend a device which was let in, allow it again, rename it or remove it'))
        self.access_button.clicked.connect(self.on_access_clicked)
        layout.addWidget(self.access_button, 0, QtCore.Qt.AlignmentFlag.AlignLeft)
        self.office_box = QtWidgets.QWidget(page)
        layout.addWidget(self.office_box)
        page = self.office_box
        layout = QtWidgets.QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        self.office_label = QtWidgets.QLabel(page)
        self.office_label.setWordWrap(True)
        layout.addWidget(self.office_label)
        self.office_button = QtWidgets.QPushButton(page)
        layout.addWidget(self.office_button)
        self.office_progress = QtWidgets.QProgressBar(page)
        self.office_progress.hide()
        layout.addWidget(self.office_progress)
        page.parentWidget().layout().addStretch()
        return page.parentWidget()

    def showEvent(self, event):
        """
        The network and the password could be other ones than the last time
        """
        self.address_combo_box.clear()
        self.address_combo_box.addItems([f'http://{address}:{self.settings.value("api/port")}/presenter'
                                         for address in screenshare.get_addresses()])
        if self.address_combo_box.count():
            text = translate('OpenLP.ScreenShareForm', 'The code works once. The device is remembered. With "Devices '
                             'and Access" you can suspend or remove it.')
        else:
            text = translate('OpenLP.ScreenShareForm', 'This computer is not in a network.')
        self.login_label.setText(text)
        self.wait_time = time.monotonic()
        self.make_codes()
        self.update_windows()
        self.update_office()
        self.update_devices()
        self.device_timer.start()
        super().showEvent(event)

    def hideEvent(self, event):
        """
        Nobody can read the codes any more
        """
        self.device_timer.stop()
        super().hideEvent(event)

    def make_codes(self):
        """
        Make new codes. The last ones still work for some minutes, because somebody could be using them now.
        """
        self.codes = (pairing.create_code(), pairing.create_code(is_short=True))
        self.code_time = time.monotonic()
        self.update_qr_code()

    def update_qr_code(self, *_):
        """
        Show the code of the chosen address
        """
        address = self.address_combo_box.currentText()
        self.qr_label.setPixmap(QtGui.QPixmap.fromImage(make_qr_code(f'{address}#pair={self.codes[0]}', 220))
                                if address else QtGui.QPixmap())
        self.code_label.setText(f'{self.codes[1][:3]} {self.codes[1][3:]}' if address else '')
        self.manual_label.setVisible(bool(address))
        self.link_button.setEnabled(bool(address))

    def on_link_clicked(self):
        """
        Copy a link with a code of its own, because it could need some time to get to the device
        """
        code = pairing.create_code(duration=LINK_TIME)
        QtWidgets.QApplication.clipboard().setText(f'{self.address_combo_box.currentText()}#pair={code}')
        self.update_state(translate(
            'OpenLP.ScreenShareForm', 'Link copied. It works for one device, for {minutes} minutes.').format(
                minutes=LINK_TIME // 60))

    def update_devices(self):
        """
        Tell which devices have the page open, or what could be wrong if there is none
        """
        if time.monotonic() - self.code_time > CODE_AGE or not all(map(pairing.is_code_open, self.codes)):
            self.make_codes()
        if self.pages.currentWidget() is not self.device_page:
            return
        devices = pairing.get_seen_devices()
        if devices:
            self.wait_time = time.monotonic()
            text = translate('OpenLP.ScreenShareForm', '✔ Connected: {names}. Go on there.').format(
                names=', '.join(devices))
        elif time.monotonic() - self.wait_time < HELP_TIME:
            text = translate('OpenLP.ScreenShareForm', 'Waiting for a device…')
        else:
            text = translate(
                'OpenLP.ScreenShareForm', 'No device yet. If the page does not open: the device has to be in the same '
                'Wi-Fi, not in the one for guests and not with mobile data; if there are more addresses below, try '
                'another one; and the firewall of this computer has to allow OpenLP.')
        self.devices_label.setText(text)

    def on_nobody_came(self):
        """
        A device wanted to send its screen, but nothing has arrived
        """
        if not self.sharer:
            self.update_state(translate(
                'OpenLP.ScreenShareForm', 'The screen has not arrived yet. On Android install the app from the page, '
                'come back to the page and press "Open the app". If Samsung does not let you install it, switch off '
                'Auto Blocker for a moment: Settings, Security and privacy.'))

    def update_state(self, message=None):
        """
        Show what can be done now

        :param message: What happened, or None to keep the last message
        """
        is_receiving = self.server is not None
        is_receiving = is_receiving and self.server.is_open
        self.receive_button.setChecked(is_receiving)
        self.receive_button.setText(translate('OpenLP.ScreenShareForm', '&Stop Receiving') if is_receiving else
                                    translate('OpenLP.ScreenShareForm', '&Receive Screens'))
        if is_receiving:
            addresses = '<br>'.join(f'<b>https://{address}:{self.server.port}</b>'
                                    for address in screenshare.get_addresses() or ['127.0.0.1'])
            self.help_label.setText(translate(
                'OpenLP.ScreenShareForm', 'On the other computer, in the same network, open this address with the '
                'browser:<br>{addresses}<br>Code: <b>{code}</b><br><small>The first time the browser warns about the '
                'certificate, because this computer made it by itself: choose to continue. To be sure, compare the '
                'end of its SHA-256 fingerprint: {fingerprint}</small>').format(
                    addresses=addresses, code=self.server.code, fingerprint=self.server.fingerprint[-23:]))
        else:
            self.help_label.setText(translate(
                'OpenLP.ScreenShareForm', 'Show the screen or a window of another computer, e.g. a presentation. '
                'Nobody can ask until you press the button, and nothing is shown until you decide it. The video '
                'stays in the local network.'))
        has_request = self.request_list.currentRow() >= 0
        self.accept_button.setEnabled(has_request and self.sharer is None and self.captured is None)
        self.reject_button.setEnabled(has_request)
        is_shown = self.live_item is not None or self.is_only_sound and self.window.is_heard
        has_preview = self.window is not None and not self.is_only_sound
        self.preview_video.setVisible(has_preview)
        self.update_viewers()
        if not self.is_connected:
            self.network_row.hide()
        self.show_button.setEnabled(self.is_connected or is_shown)
        self.show_button.setChecked(is_shown)
        self.show_button.setText(translate('OpenLP.ScreenShareForm', '&Take off Live') if is_shown else
                                 translate('OpenLP.ScreenShareForm', '&Go Live'))
        has_source = self.sharer is not None or self.captured is not None
        self.disconnect_button.setEnabled(has_source)
        self.pause_button.setChecked(self.is_paused)
        self.pause_button.setText(translate('OpenLP.ScreenShareForm', '&Resume') if self.is_paused else
                                  translate('OpenLP.ScreenShareForm', '&Pause'))
        # The sound alone has its own button
        self.pause_button.setVisible(self.is_paused or has_source and self.is_connected and not self.is_only_sound)
        # Without anything to show the buttons would only be confusing
        for widget in (self.show_button, self.disconnect_button, self.state_label):
            widget.setVisible(has_source or is_shown)
        if is_shown and self.is_paused:
            text = translate('OpenLP.ScreenShareForm', 'PAUSED, with no sound') if self.is_only_sound else \
                translate('OpenLP.ScreenShareForm', 'PAUSED: the audience sees the last picture')
            color = '#6d5200'
        elif is_shown:
            text = translate('OpenLP.ScreenShareForm', 'SOUND LIVE: what is on the screen stays') \
                if self.is_only_sound else translate('OpenLP.ScreenShareForm', 'LIVE: the audience sees it')
            color = '#1e7a3c'
        elif self.is_connected:
            text, color = translate('OpenLP.ScreenShareForm', 'READY: only you see it'), '#2456a8'
        else:
            text, color = translate('OpenLP.ScreenShareForm', 'CONNECTING…'), '#6d5200'
        self.state_label.setText(text)
        self.state_label.setStyleSheet(
            f'background: {color}; color: white; border-radius: 6px; padding: 5px; font-weight: bold')
        if message is not None:
            self.status_label.setText(message)

    def on_receive_clicked(self):
        """
        Let guests ask, or not any more
        """
        if self.server and self.server.is_open:
            self.server.is_open = False
            for token in list(self.requests):
                self.server.decide(token, False)
                self.remove_request(token)
            if not self.sharer:
                self.stop()
            self.update_state('')
        elif self.start_server():
            self.server.is_open = True
            self.update_state(translate('OpenLP.ScreenShareForm', 'Waiting for requests.'))

    def start_server(self):
        """
        Start to receive. Guests are not allowed yet.

        :return: Whether it works
        """
        if self.server:
            return True
        server = screenshare.ShareServer(self.settings.value('core/screen share port'), self)
        server.is_open = False
        server.delay = self.buffer_combo_box.currentData() / 1000
        try:
            server.start()
        except Exception as error:
            log.exception('Unable to receive screens')
            self.update_state(translate('OpenLP.ScreenShareForm', 'It is not possible to receive: {error}').format(
                error=error))
            return False
        queued = QtCore.Qt.ConnectionType.QueuedConnection
        server.requested.connect(self.on_requested, queued)
        server.trusted.connect(self.on_trusted, queued)
        server.offered.connect(self.on_offered, queued)
        server.streamed.connect(self.on_streamed, queued)
        server.stopped.connect(self.on_sharer_stopped, queued)
        server.paused.connect(self.on_paused, queued)
        self.server = server
        if self.receiver is None:
            self.receiver = SharedScreenWindow()
            self.receiver.answered.connect(self.on_answered)
            self.receiver.state_changed.connect(self.on_state_changed)
            self.receiver.level_changed.connect(self.on_level_changed)
            self.receiver.numbers_changed.connect(self.on_numbers_changed)
        self.watch_timer.start()
        return True

    def on_watch(self):
        """
        Look after the devices. One which was switched off can not say that it has gone.
        """
        self.server.remove_old_sharers()
        if not self.sharer or not self.server:
            return
        is_away = self.server.is_silent(self.sharer[0])
        if is_away == self.is_away or is_away and self.is_paused:
            # While it is paused the audience is meant to see the last picture
            return
        self.is_away = is_away
        if not self.live_item or Registry().get('live_controller').get_hide_mode() is not None:
            return
        message = [Registry().get('live_controller').service_item, True, HideMode.Blank]
        if is_away:
            self.on_live_blank(message)
            self.update_state(translate(
                'OpenLP.ScreenShareForm', '{name} does not answer. It is shown again as soon as it is back.').format(
                    name=self.sharer[1]))
        else:
            self.on_live_unblank(message)
            self.update_state(translate('OpenLP.ScreenShareForm', '{name} is connected.').format(name=self.sharer[1]))

    def on_access_clicked(self):
        """
        Show the devices which were let in
        """
        form = DevicesForm(self)
        form.exec()
        form.deleteLater()

    def on_device_suspended(self, device_id):
        """
        The user has taken the access from a device. What it shares ends at once, and what it could still use, too.

        :param device_id: The id of the device
        """
        pairing.close_codes()
        if self.isVisible():
            self.make_codes()
        if not self.server:
            return
        self.server.forget_tickets()
        if self.sharer and (
                self.server.get_address(self.sharer[0]) == self.device_addresses.get(device_id, '') or
                self.sharer[1] == get_name(device_id)):
            self.close_connection()
            self.update_state('')

    def get_other_sharer(self, address):
        """
        Get the name of the device which is sharing now, if it is not the one with this address

        :param address: Who asks
        """
        if not self.sharer or not self.server or not (self.is_connected or self.live_item):
            return ''
        return '' if self.server.get_address(self.sharer[0]) == address else self.sharer[1]

    def create_ticket(self, device_name=''):
        """
        Let in a device which has logged in

        :param device_name: Its name, when it does not tell one
        :return: What it needs to connect, or None if it is not possible
        """
        if not self.start_server():
            return None
        if not self.sharer:
            self.update_state(translate('OpenLP.ScreenShareForm', 'A device wants to share something. Go on there.'))
            self.ask_timer.start()
        return {'ticket': self.server.create_ticket(device_name), 'port': self.server.port,
                'fingerprint': self.server.fingerprint.replace(':', '').lower(), 'stream': 1}

    @QtCore.Slot(str, str)
    def on_trusted(self, token, name):
        """
        A device which has logged in is there. It takes the place of the one before.
        """
        if not self.server:
            return
        self.close_connection(name)
        self.ask_timer.stop()
        self.sharer = (token, name)
        self.window = self.receiver
        self.is_trusted = True
        self.update_state(translate('OpenLP.ScreenShareForm', '{name} is choosing what to share.').format(name=name))

    def stop(self, is_closing=False):
        """
        Stop to receive, and disconnect everybody

        :param is_closing: OpenLP is closed. Whoever shares now goes on by itself when it is open again.
        """
        self.is_closing = is_closing
        self.watch_timer.stop()
        self.ask_timer.stop()
        if is_closing and self.server:
            # Before the connection is closed, as nobody has ended the sharing
            self.server.stop(is_closing=True)
            self.server.deleteLater()
            self.server = None
        self.close_connection()
        self.requests.clear()
        self.request_list.clear()
        if self.server:
            self.server.stop()
            self.server.deleteLater()
        self.server = None
        self.update_state('')

    def close_connection(self, replaced_by=''):
        """
        Forget who was accepted

        :param replaced_by: The name of who shares now instead. The other device tells it to its user.
        """
        was_live = self.live_item is not None
        if was_live:
            self.leave_live()
            if not replaced_by and not self.is_closing:
                self.main_window.toasts.show(translate('OpenLP.ScreenShareForm', 'The sharing has ended.'))
        self.forget_paused()
        self.set_paused(False)
        if self.sharer and self.server:
            self.server.disconnect_sharer(self.sharer[0], replaced_by)
        self.sharer = None
        self.is_connected = self.is_trusted = self.is_away = False
        self.preview_timer.stop()
        self.view_timer.stop()
        self.sound_timer.stop()
        for widget in (self.sound_row, self.output_box, self.sound_help_label):
            widget.hide()
        self.update_viewers(False)
        for window in (self.receiver, self.streamer):
            if window:
                window.disconnect_sharer()
        self.is_only_sound = False
        if self.captured:
            self.captured.stop()
            self.captured.deleteLater()
        self.captured = None
        for window in (self.receiver, self.streamer, self.window):
            if window and window.is_heard:
                window.set_shown(False)
        self.window = None

    @QtCore.Slot(str, str, str)
    def on_requested(self, token, name, address):
        """
        Somebody wants to share the screen
        """
        if not self.server:
            return
        self.requests[token] = name
        # The name was written by somebody else, so it is only shown as plain text
        item = QtWidgets.QListWidgetItem(f'{name} ({address})')
        item.setData(QtCore.Qt.ItemDataRole.UserRole, token)
        self.request_list.addItem(item)
        if self.request_list.currentRow() < 0:
            self.request_list.setCurrentRow(0)
        self.update_state(translate('OpenLP.ScreenShareForm', '{name} wants to share the screen.').format(name=name))
        QtWidgets.QApplication.alert(self)

    def on_decide(self, is_accepted):
        """
        Accept or reject the selected request
        """
        item = self.request_list.currentItem()
        if not item or not self.server or is_accepted and self.sharer:
            return
        token = item.data(QtCore.Qt.ItemDataRole.UserRole)
        name = self.requests[token]
        self.remove_request(token)
        self.server.decide(token, is_accepted)
        if is_accepted:
            self.sharer = (token, name)
            self.window = self.receiver
            self.update_state(translate('OpenLP.ScreenShareForm', '{name} is choosing what to share.').format(
                name=name))
        else:
            self.update_state('')

    def remove_request(self, token):
        """
        Remove a request from the list
        """
        self.requests.pop(token, None)
        for row in reversed(range(self.request_list.count())):
            if self.request_list.item(row).data(QtCore.Qt.ItemDataRole.UserRole) == token:
                self.request_list.takeItem(row)

    @QtCore.Slot(str, int, str)
    def on_offered(self, token, offer_id, sdp):
        """
        The other computer is ready to send
        """
        if self.sharer and self.sharer[0] == token:
            self.offer_id = offer_id
            self.is_only_sound = self.server.get_kind(token) == 'audio'
            self.window = self.receiver
            self.receiver.take_offer(sdp)

    @QtCore.Slot(str, object)
    def on_streamed(self, token, stream):
        """
        A video begins, or goes on after the connection was away
        """
        if not self.sharer or self.sharer[0] != token or stream.is_closed:
            return
        if self.streamer is None:
            self.streamer = VideoWindow()
            self.streamer.state_changed.connect(self.on_state_changed)
            self.streamer.level_changed.connect(self.on_level_changed)
            self.streamer.numbers_changed.connect(self.on_numbers_changed)
        if self.streamer.is_frozen != self.is_paused:
            self.streamer.set_frozen(self.is_paused)
        self.window = self.streamer
        self.streamer.set_buffer(self.buffer_combo_box.currentData())
        self.streamer.play(stream)

    def on_answered(self, sdp):
        """
        This computer is ready to receive
        """
        if self.sharer and self.server:
            self.server.set_answer(self.sharer[0], self.offer_id, sdp)

    def on_state_changed(self, state):
        """
        The connection changed
        """
        if not self.sharer or state not in ('connected', 'disconnected', 'failed', 'error'):
            return
        self.is_connected = state == 'connected'
        if self.is_connected:
            self.preview_timer.start()
            if not self.sound_timer.isActive():
                self.start_sound()
            message = translate('OpenLP.ScreenShareForm', '{name} is connected.')
        elif state == 'error':
            message = translate('OpenLP.ScreenShareForm', 'The video of {name} cannot be shown.')
        else:
            message = translate('OpenLP.ScreenShareForm', 'The connection with {name} is interrupted. It tries again '
                                                          'by itself.')
        self.update_state(message.format(name=self.sharer[1]))
        if self.is_connected and self.is_trusted and not self.live_item:
            # Only the first time: the operator could take it away
            self.is_trusted = False
            if self.is_only_sound:
                self.on_show_clicked()
            else:
                self.go_live()

    @QtCore.Slot(bool)
    def set_paused(self, is_paused):
        """
        Keep the last picture for the audience without sound, or go on. The device stays connected.

        :return: False when there is nothing which can be paused
        """
        if is_paused and (not self.window or not (self.is_connected or self.live_item)):
            self.update_state()
            return False
        if is_paused == self.is_paused:
            return True
        self.is_paused = is_paused
        for window in (self.receiver, self.streamer, self.captured):
            # Another one can take the place of this one while it is paused, after the network was away
            if window:
                window.set_frozen(is_paused)
        if self.sharer and self.server:
            self.server.set_paused(self.sharer[0], is_paused)
        live = Registry().get('live_controller')
        if live:
            live.set_frozen(is_paused)
        self.update_state()
        return True

    @QtCore.Slot(str, bool)
    def on_paused(self, token, is_paused):
        """
        The user of the other device wants to pause, or to go on
        """
        if self.sharer and self.sharer[0] == token:
            self.set_paused(is_paused)

    @QtCore.Slot(str)
    def on_sharer_stopped(self, token):
        """
        The other computer stopped
        """
        self.remove_request(token)
        message = None
        if self.sharer and self.sharer[0] == token:
            message = translate('OpenLP.ScreenShareForm', '{name} has stopped.').format(name=self.sharer[1])
            self.close_connection()
        self.update_state(message)

    def on_disconnect_clicked(self):
        """
        Stop the other computer
        """
        self.close_connection()
        self.update_state('')

    def on_show_clicked(self):
        """
        Show it to the audience, or not any more
        """
        if self.is_only_sound:
            # What is live stays as it is
            if self.window.is_heard:
                self.window.set_shown(False)
            else:
                self.window.set_live(False)
            self.check_level()
            self.update_state()
        elif self.live_item:
            self.leave_live()
            self.update_state()
        else:
            self.go_live()

    def go_live(self):
        """
        Send it to the live panel, as any other item
        """
        name = self.sharer[1] if self.sharer else self.captured_name
        item = ServiceItem()
        item.name = ITEM_NAME
        item.title = translate('OpenLP.ScreenShareForm', 'Screen: {name}').format(name=name)
        item.theme = -1
        for capability in (ItemCapabilities.ProvidesOwnDisplay, ItemCapabilities.CanEditTitle):
            item.add_capability(capability)
        # Every time it is a new one, or it would not start again
        item.add_from_command('', item.title, get_empty_picture(), file_hash=uuid.uuid4().hex)
        item.sha256_file_hash = uuid.uuid4().hex
        item.icon = UiIcons().desktop
        live = Registry().get('live_controller')
        live.add_service_item(item)
        if live.get_hide_mode() is not None:
            live.set_hide_mode(None)
        self.update_state()

    def leave_live(self):
        """
        Take it off the screen, and leave this black instead of the desktop
        """
        if self.window and self.window.is_heard:
            self.window.set_shown(False)
        self.live_item = None
        live = Registry().get('live_controller')
        if live.service_item and live.service_item.name == ITEM_NAME:
            # Who has hidden the screen wants it to stay like that, also for what comes next
            is_hidden_by_user = live.get_hide_mode() is not None
            live.set_hide_mode(HideMode.Blank)
            live.is_black_until_next = not is_hidden_by_user
            # The last picture would stay in the live panel
            live.show_picture(QtGui.QPixmap(str(get_empty_picture())), is_in_panel=True)

    @staticmethod
    def forget_paused():
        """
        There is nothing any more with which the user could go on
        """
        live = Registry().get('live_controller')
        if live and live.paused_item and live.paused_item.name == ITEM_NAME:
            live.forget_paused()

    def is_still_live(self):
        """
        Is it really what the live panel has now? Nothing else may cover the screen of the audience.
        """
        item = Registry().get('live_controller').service_item
        return bool(item) and item.name == ITEM_NAME and item.unique_identifier == self.live_item

    def is_output_possible(self):
        """
        Is there a screen for the audience? Otherwise it is only in the preview, as everything else.
        """
        return has_audience_screen(self.settings)

    def on_live_start(self, message):
        """
        The live panel wants to show it
        """
        item, is_live, hide_mode = message[:3]
        if not is_live or not self.window:
            return
        self.live_item = item.unique_identifier
        self.preview_timer.start()
        if hide_mode is None:
            self.on_live_unblank(message)
        else:
            Registry().execute('live_display_hide', hide_mode)
        self.update_state()

    def on_live_stop(self, message):
        """
        Something else is live. The device stays connected.
        """
        if message[1] and message[0].unique_identifier == self.live_item:
            self.live_item = None
            if self.window and self.window.is_heard:
                self.window.set_shown(False)
            self.update_state()

    def on_live_blank(self, message):
        """
        Hide it, and show what the user wants instead
        """
        if message[1]:
            Registry().execute('live_display_hide', message[2])
            if self.window and self.window.is_heard:
                self.window.set_shown(False)

    def on_live_interrupt(self, message):
        """
        Hide it until the user shows it again. The live panel says what the audience sees instead.
        """
        if message[1] and self.window and self.window.is_heard:
            self.window.set_shown(False)

    def on_live_unblank(self, message):
        """
        Show it again
        """
        if message[1] and self.window and self.live_item:
            self.window.set_live(self.is_output_possible())
            if self.is_output_possible():
                Registry().execute('live_display_hide', HideMode.Screen)
            else:
                self.status_label.setText(translate(
                    'OpenLP.ScreenShareForm', 'It is live, but the projector output is off: you can see it in the live '
                    'panel.') if not self.settings.value('core/projector output') else translate(
                    'OpenLP.ScreenShareForm', 'It is live, but there is only one screen: you can see it in the live '
                    'panel. Connect the projector to show it to the audience.'))
        elif message[1]:
            # There is nothing to show any more, and without this the audience would see the desktop
            Registry().execute('live_display_hide', HideMode.Blank)

    def on_live_attempt_screenshot(self, message):
        """
        The picture for the live panel and for the web remote
        """
        return (True, self.window.get_picture()) if self.window else (False, None)

    def update_windows(self):
        """
        List the screens and the windows of the other programs
        """
        current = self.window_combo_box.currentText()
        self.sources = get_sources(self.is_output_possible())
        if self.kind in ('ipad', 'cast'):
            self.sources = [(name, source) for name, source in self.sources if not isinstance(source, QtGui.QScreen)]
        self.window_combo_box.clear()
        self.window_combo_box.addItems([name for name, _ in self.sources])
        self.window_combo_box.setCurrentIndex(max(0, self.window_combo_box.findText(current)))
        self.capture_button.setEnabled(bool(self.sources))

    def on_capture_clicked(self):
        """
        Show a window or a screen of this computer in the preview
        """
        index = self.window_combo_box.currentIndex()
        if not 0 <= index < len(self.sources):
            return
        self.close_connection()
        self.captured = self.window = CapturedWindow()
        self.captured.failed.connect(self.on_capture_failed)
        self.captured.level_changed.connect(self.on_level_changed)
        self.captured_name, source = self.sources[index]
        self.captured.start(source)
        self.is_connected = True
        self.preview_timer.start()
        self.start_sound()
        self.update_state(
            translate('OpenLP.ScreenShareForm', 'This screen is ready.') if isinstance(source, QtGui.QScreen) else
            translate('OpenLP.ScreenShareForm', 'This window is ready. Do not minimize it.'))

    def on_capture_failed(self, text):
        """
        The window has closed, or can not be captured
        """
        if self.captured:
            self.close_connection()
            self.update_state(translate('OpenLP.ScreenShareForm', 'This window can not be shown: {error}').format(
                error=text))

    def update_office(self):
        """
        Tell whether PowerPoint files can be shown
        """
        is_ready = presenter.get_office_plugin() is not None
        is_downloading = self.download is not None
        self.office_progress.setVisible(is_downloading)
        self.office_button.setVisible(not is_ready)
        if is_ready:
            text = translate('OpenLP.ScreenShareForm', 'PowerPoint files are switched on, with animations and notes.')
        elif has_office_program():
            text = translate('OpenLP.ScreenShareForm', 'To show PowerPoint files switch them on here.')
            self.office_button.setText(translate('OpenLP.ScreenShareForm', 'Switch on PowerPoint Files'))
        elif is_win():
            text = translate('OpenLP.ScreenShareForm', 'To show PowerPoint files OpenLP needs LibreOffice, which is '
                             'free (360 MB to download, 1.2 GB on the disk).')
            self.office_button.setText(translate('OpenLP.ScreenShareForm', 'Cancel') if is_downloading else
                                       translate('OpenLP.ScreenShareForm', 'Download LibreOffice'))
        else:
            text = translate('OpenLP.ScreenShareForm', 'To show PowerPoint files install LibreOffice, and start '
                             'OpenLP again.')
            self.office_button.hide()
        self.office_label.setText(text)

    def on_office_clicked(self):
        """
        Get what PowerPoint files need, and switch them on
        """
        if self.download:
            self.download.stop()
        elif has_office_program():
            self.switch_on_office()
        else:
            self.download = OfficeDownloadWorker()
            self.download.progress.connect(self.office_progress.setValue)
            self.download.finished.connect(self.on_office_downloaded)
            self.office_progress.setValue(0)
            run_thread(self.download, 'office_download')
            self.update_office()

    def on_office_downloaded(self, is_ready):
        """
        The download has ended
        """
        is_cancelled = self.download and self.download.is_cancelled
        self.download = None
        if is_ready:
            self.switch_on_office()
        elif not is_cancelled:
            self.update_state(translate('OpenLP.ScreenShareForm', 'LibreOffice could not be downloaded. Try again.'))
        self.update_office()

    def switch_on_office(self):
        """
        Switch on the presentations. The program is searched again, as it could be new.
        """
        plugin = Registry().get('plugin_manager').get_plugin_by_name('presentations')
        self.application.set_busy_cursor()
        try:
            for controller in plugin.controllers.values():
                if not controller.available:
                    controller.available = None
            if plugin.is_active():
                Registry().execute('mediaitem_presentation_rebuild')
                Registry().execute('mediaitem_suffixes')
            else:
                plugin.toggle_status(PluginStatus.Active)
                plugin.app_startup()
        finally:
            self.application.set_normal_cursor()
        self.update_office()
        if presenter.get_office_plugin() is None:
            self.update_state(translate('OpenLP.ScreenShareForm', 'PowerPoint files could not be switched on.'))

    def update_viewers(self, is_wanted=True):
        """
        Let the previews get every picture: the one of this window and the one of the live panel

        :param is_wanted: False when nothing comes any more
        """
        live = Registry().get('live_controller')
        if not live:
            return
        is_wanted = is_wanted and self.window is not None and not self.is_only_sound
        video = live.show_video(is_wanted and self.live_item is not None and live.get_hide_mode() is None)
        for window in (self.receiver, self.streamer, self.captured):
            if window:
                window.viewers = [self.preview_video, *([video] if video else [])] \
                    if is_wanted and window is self.window else []
        if is_wanted and not self.window.has_frames:
            if not self.view_timer.isActive():
                self.view_timer.start()
        else:
            self.view_timer.stop()
        if not is_wanted:
            self.preview_video.videoSink().setVideoFrame(QtMultimedia.QVideoFrame())

    def update_preview(self):
        """
        Look what is live. The previews get every picture by themselves, and only the web pages need one from time to
        time.
        """
        if self.live_item and not self.is_still_live():
            log.warning('Something else is live, but nobody has told it')
            self.live_item = None
            if self.window and self.window.is_heard:
                self.window.set_shown(False)
            self.update_state()
        if not self.window or not (self.isVisible() or self.live_item):
            return
        self.update_viewers()
        self.preview_count += 1
        live = Registry().get('live_controller')
        # The web pages get a picture every second
        if self.live_item and self.preview_count % 2 == 0 and live.get_hide_mode() is None:
            live.show_picture(self.window.get_picture().scaled(
                QtCore.QSize(640, 360), QtCore.Qt.AspectRatioMode.KeepAspectRatio,
                QtCore.Qt.TransformationMode.SmoothTransformation))

    def update_view(self):
        """
        Give the previews what the window shows now
        """
        if self.window and any(viewer.isVisible() for viewer in self.window.viewers):
            self.window.show_frame(QtMultimedia.QVideoFrame(self.window.get_picture().toImage()))

    def done(self, result):
        """
        Without the window nobody else can ask to connect. Who is connected stays.
        """
        if self.server and self.server.is_open:
            self.on_receive_clicked()
        if not self.live_item and not self.sharer:
            self.stop()
        super().done(result)


def get_empty_picture():
    """
    Get the picture for the live panel while the screen is hidden

    :return: The path of a black picture
    """
    path = AppLocation.get_section_data_path('screenshare') / 'empty.png'
    if not path.is_file():
        image = QtGui.QImage(320, 180, QtGui.QImage.Format.Format_RGB32)
        image.fill(QtCore.Qt.GlobalColor.black)
        image.save(str(path))
    return path


def get_sources(has_audience):
    """
    Get what can be captured on this computer: the screens first, and then the windows of other programs

    :param has_audience: Is there a screen for the audience? It is not in the list, as it would show itself.
    :return: A list with the name and the screen or the window
    """
    audience = ScreenList().current.raw_screen if has_audience else None
    sources = []
    for number, screen in enumerate(QtGui.QGuiApplication.screens(), 1):
        if screen != audience:
            size = screen.size() * screen.devicePixelRatio()
            sources.append((translate('OpenLP.ScreenShareForm', 'Screen {number} ({width} × {height})').format(
                number=number, width=size.width(), height=size.height()), screen))
    own_titles = {widget.windowTitle() for widget in QtWidgets.QApplication.topLevelWidgets()}
    return sources + [(window.description(), window) for window in QtMultimedia.QWindowCapture.capturableWindows()
                      if window.description().strip() and window.description() not in own_titles]


def has_office_program():
    """
    Is there a program for PowerPoint files?
    """
    manager = Registry().get('plugin_manager')
    plugin = manager.get_plugin_by_name('presentations') if manager else None
    if not plugin:
        return False
    for controller in plugin.controllers.values():
        if 'pptx' in controller.supports + controller.also_supports:
            if not controller.available:
                # It could have been installed in the meantime
                controller.available = None
            if controller.is_available():
                return True
    return False


def get_screen_share_form():
    """
    Get the window, which is created the first time
    """
    form = Registry().get('screen_share_form') if Registry().has('screen_share_form') else None
    if form is None:
        form = ScreenShareForm(Registry().get('main_window'))
        Registry().register('screen_share_form', form)
    return form


def show_screen_share_form():
    """
    Show the window. There is only one.
    """
    form = get_screen_share_form()
    form.show()
    form.raise_()
    form.activateWindow()
    return form
