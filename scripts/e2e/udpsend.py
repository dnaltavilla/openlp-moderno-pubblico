# flake8: noqa
"""Send a synthetic MPEG-TS (H264+AAC) stream over UDP as OBS does. udpsend.py port seconds"""
import av, sys, time, numpy as np
from fractions import Fraction
port, secs = int(sys.argv[1]), float(sys.argv[2])
o = av.open(f'udp://127.0.0.1:{port}?pkt_size=1316', 'w', format='mpegts')
v = o.add_stream('libx264', rate=25, options={'preset':'ultrafast','tune':'zerolatency','g':'25'}); v.width, v.height, v.pix_fmt = 640, 360, 'yuv420p'
a = o.add_stream('aac', rate=48000); a.layout = 'stereo'
t0 = time.time(); n = 0; an = 0
while time.time() - t0 < secs:
    f = np.zeros((360, 640, 3), np.uint8); f[:, :, 0] = 200; f[:, (n*8) % 600:(n*8) % 600 + 40, 1] = 255
    fr = av.VideoFrame.from_ndarray(f, 'rgb24'); fr.pts = n; fr.time_base = Fraction(1, 25); [o.mux(p) for p in v.encode(fr)]
    while an < (n + 1) * 1920:
        s = (np.sin(2*np.pi*440*(np.arange(1024)+an)/48000)*3000).astype(np.int16); af = av.AudioFrame.from_ndarray(np.repeat(s, 2).reshape(1, -1), 's16', 'stereo'); af.rate = 48000; af.pts = an; an += 1024; [o.mux(p) for p in a.encode(af)]
    n += 1; time.sleep(max(0, t0 + n/25 - time.time()))
