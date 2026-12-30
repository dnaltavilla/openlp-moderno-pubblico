# flake8: noqa
"""ndisend.py <name> <seconds>: send a test picture and a tone over NDI, like OBS does"""
import sys, time, numpy as np
from fractions import Fraction
from cyndilib.wrapper.ndi_structs import FourCC
from cyndilib.video_frame import VideoSendFrame
from cyndilib.audio_frame import AudioSendFrame
from cyndilib.sender import Sender
name, secs = sys.argv[1], float(sys.argv[2])
s = Sender(name); v = VideoSendFrame(); v.set_resolution(1280, 720); v.set_frame_rate(Fraction(25, 1)); v.set_fourcc(FourCC.BGRX); s.set_video_frame(v)
a = AudioSendFrame(); a.sample_rate = 48000; a.num_channels = 2; a.set_max_num_samples(1920); s.set_audio_frame(a); s.open()
pic = np.zeros((720, 1280, 4), np.uint8); pic[:] = (0, 0, 200, 255); t0 = time.time(); n = 0
while time.time() - t0 < secs:
    f = pic.copy(); x = (n * 10) % 1200; f[:, x:x + 80] = (0, 255, 0, 255)
    w = (np.sin(2 * np.pi * 440 * (np.arange(1920) + n * 1920) / 48000) * .1).astype(np.float32)
    s.write_video_and_audio(f.reshape(-1), np.stack([w, w])); n += 1; time.sleep(max(0, t0 + n / 25 - time.time()))
s.close()
