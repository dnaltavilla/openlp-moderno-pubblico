# flake8: noqa
"""recvcheck.py <name part> <seconds> <out prefix>: receive an NDI source and report every second"""
import sys, time, numpy as np
from cyndilib.finder import Finder; from cyndilib.receiver import Receiver; from cyndilib.video_frame import VideoFrameSync; from cyndilib.wrapper import RecvColorFormat, RecvBandwidth
f=Finder(); f.open(); t=time.time()
while not (x:=[n for n in f.get_source_names() if sys.argv[1] in n]) and time.time()-t<20: time.sleep(.1)
if not x: print('NOSOURCE'); sys.exit()
r=Receiver(color_format=RecvColorFormat.BGRX_BGRA, bandwidth=RecvBandwidth.highest); v=VideoFrameSync(); r.frame_sync.set_video_frame(v); r.set_source(f.get_source(x[0])); t=time.time(); last=None; k=0; fr=0; ts=0
while time.time()-t<float(sys.argv[2]):
    r.frame_sync.capture_video()
    if v.xres:
        if v.get_timestamp_posix()!=ts: ts=v.get_timestamp_posix(); fr+=1
        a=np.array(memoryview(v),dtype=np.uint8).reshape(v.yres,v.get_line_stride()//4,4); al=a[...,3]>128; ys=np.where(al.any(1))[0]
        s=(v.xres,v.yres,int(al.mean()*1000),(int(ys[0]*100//v.yres),int(ys[-1]*100//v.yres)) if len(ys) else None)
        if s!=last: print(round(time.time()-t,1),s,flush=True); last=s
    time.sleep(.02)
print('frames',fr)
from PySide6 import QtGui
if v.xres: QtGui.QImage(a.copy().tobytes(),v.xres,v.yres,v.get_line_stride(),QtGui.QImage.Format.Format_ARGB32).save(sys.argv[3])
