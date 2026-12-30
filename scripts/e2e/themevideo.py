# flake8: noqa
"""themevideo.py <repo> <video> [folder for pictures]: a video as the background of a theme"""
import sys; sys.path.insert(0, __file__.replace('\\','/').rsplit('/',1)[0]); import boot
VIDEO = sys.argv[2]
def scenario(check, spin, root):
    import time
    from pathlib import Path
    from PySide6 import QtCore, QtGui
    from PySide6.QtMultimedia import QMediaPlayer
    from openlp.core.common.registry import Registry
    from openlp.core.common.enum import ServiceItemType
    from openlp.core.lib.theme import Theme
    from openlp.core.lib.serviceitem import ServiceItem
    from openlp.core.ui import HideMode
    r = Registry(); live = r.get('live_controller'); tm = r.get('theme_manager')
    def theme(name):
        t = Theme(); t.theme_name = name; t.background_type = 'video'; t.background_source = Path(VIDEO); t.background_filename = tm.theme_path / name / 'bg.mp4'
        tm.save_theme(t); return t
    theme('Mare'); tm.load_themes(); tm.update_preview_images(['Mare']); spin(500)
    p = QtGui.QImage(str(tm.theme_path / 'Mare.png')); c = p.pixelColor(20, 20); print('INFO thumb', c.name(), p.size()); check('the picture shows the video', c.blue() > 80, c.name())
    if len(sys.argv) > 3: p.save(f'{sys.argv[3]}/themevideo.png')
    def song(title):
        x = ServiceItem(); x.name = 'custom'; x.title = title; x.add_icon(); x.add_from_text('Testo ' + title); x.add_from_text('Due'); x.theme = 'Mare'
        from openlp.core.lib import ItemCapabilities; x.add_capability(ItemCapabilities.ProvidesOwnTheme); return x
    def playing(): return live.media_player.media_player.playbackState() == QMediaPlayer.PlaybackState.PlayingState and live.media_widget.isVisible()
    a, b = song('A'), song('B')
    live.add_service_item(a); spin(1300); check('first one plays', playing(), live.media_player.media_player.mediaStatus())
    live.add_service_item(b); spin(1300); check('another one with the same video plays', playing(), live.media_player.media_player.mediaStatus())
    live.add_service_item(b); spin(1300); check('the same one again', playing())
    plain = song('C'); plain.theme = 'Default'; live.add_service_item(plain); spin(2900); check('no video without that theme', not live.media_widget.isVisible())
    live.add_service_item(a); spin(1300); check('and back', playing())
    live.set_hide_mode(HideMode.Blank); spin(100); seen = [live.media_widget.isVisible()]; spin(1300); seen.append(live.media_widget.isVisible()); check('black: the video goes after the page is black', seen == [True, False], seen)
    live.set_hide_mode(None); spin(150); check('it comes back', playing())
    live.set_hide_mode(HideMode.Screen); spin(1500); check('desktop', not live.media_widget.isVisible()); live.set_hide_mode(None); spin(600); check('and back again', playing())
    live.set_hide_mode(HideMode.Blank); spin(1200); live.add_service_item(b); spin(1500); check('black stays black', not live.media_widget.isVisible()); live.set_hide_mode(None); spin(800); check('then it plays', playing())
    live.add_service_item(a); spin(800); live.preview_display.grab().save(f'{sys.argv[3]}/themevideo_preview.png') if len(sys.argv) > 3 else None
    c = live.preview_display.grab().toImage().pixelColor(5, 5); check('the preview shows the picture', c.blue() > 80, c.name())
boot.run(sys.argv[1], scenario, {'core/display on monitor': True}, timeout=100)
