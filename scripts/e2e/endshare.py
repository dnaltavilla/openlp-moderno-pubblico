# flake8: noqa
"""endshare.py <repo> [ways]: a device shares its screen as a video and ends in different ways. Its last picture must not stay. At most three ways at a time."""
import sys, os, io, random, threading, time, ssl, socket, ctypes; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import boot
PORT = boot.PORT; WAYS = (sys.argv[2] if len(sys.argv) > 2 else 'stop,vanish,back').split(',')
def make():
    import av,numpy as np
    from fractions import Fraction
    out=io.BytesIO(); chunks=[]
    class W(io.RawIOBase):
        def writable(self): return True
        def write(self,b): chunks.append(bytes(b)); return len(b)
    c=av.open(W(),'w',format='matroska',options={'live':'1','cluster_time_limit':'100'})
    v=c.add_stream('libx264',rate=30,options={'tune':'zerolatency','g':'30','preset':'ultrafast'}); v.width,v.height,v.pix_fmt=1280,720,'yuv420p'
    a=c.add_stream('aac',rate=48000); a.layout='stereo'
    marks=[]
    for n in range(240):
        im=np.zeros((720,1280,3),np.uint8); im[:,(n*8)%1200:(n*8)%1200+80]=(0,200,0); im[::16,:,0]=random.randrange(255)
        for p in v.encode(av.VideoFrame.from_ndarray(im,format='rgb24')): c.mux(p)
        if n%2==0:
            f=av.AudioFrame.from_ndarray((np.sin(np.arange(3200)/20)*3000).astype(np.int16).reshape(1,-1)*np.ones((1,1),np.int16) if False else np.zeros((1,6400),np.int16),format='s16',layout='stereo'); f.sample_rate=48000; f.pts=n//2*3200
            for p in a.encode(f): c.mux(p)
        marks.append(len(chunks))
    return chunks,marks
def scenario(check,spin,root):
    import requests,urllib3; urllib3.disable_warnings()
    from PySide6 import QtCore,QtMultimedia
    from openlp.core.common.registry import Registry
    from openlp.core.ui import HideMode
    chunks,marks=make()
    r=Registry(); mw=r.get('main_window'); live=r.get('live_controller'); mw.show(); mw.tools_screen_share_item.trigger(); form=r.get('screen_share_form'); U=f'http://127.0.0.1:{PORT}/api/v2/'
    beat=[time.monotonic(),0]; t=QtCore.QTimer(); t.timeout.connect(lambda: beat.__setitem__(0,time.monotonic())); t.start(5)
    def watch():
        while True: beat[1]=max(beat[1],time.monotonic()-beat[0]); time.sleep(.005)
    threading.Thread(target=watch,daemon=True).start()
    def wait(f,ms=12000):
        d=QtCore.QDeadlineTimer(ms)
        while not f() and not d.hasExpired(): spin(30)
        return f()
    class Device:
        def __init__(s): s.end=s.silent=False; s.token=None; threading.Thread(target=s.go,daemon=True).start()
        def post(s,a,**k): return requests.post(f"https://127.0.0.1:{s.port}/{a}",json=k,verify=False,timeout=10).json()
        def go(s):
            H={'Authorization':requests.post(U+'core/login',json={'username':'openlp','password':'prova-e2e','remember':True}).json()['token']}; s.key=H
            sh=requests.post(U+'presenter/share',headers=H).json(); s.port=sh['port']; s.token=s.post('request',ticket=sh['ticket'],name='Tablet',kind='video')['token']
            threading.Thread(target=s.poll,daemon=True).start()
            c=ssl.create_default_context(); c.check_hostname=False; c.verify_mode=ssl.CERT_NONE; s.sock=c.wrap_socket(socket.create_connection(('127.0.0.1',s.port)))
            s.sock.sendall(f'POST /stream HTTP/1.1\r\nHost: x\r\nX-OpenLP-Token: {s.token}\r\nConnection: close\r\n\r\n'.encode()); s.sock.recv(200); b=time.monotonic(); i=0
            try:
                for n,m in enumerate(marks):
                    if s.end: return
                    s.sock.sendall(b''.join(chunks[i:m])); i=m; time.sleep(max(0,b+n/30-time.monotonic()))
            except OSError as e: print('   sender',e)
        def poll(s):
            while not s.silent:
                try: a=s.post('status',token=s.token,numbers={'pictures':30,'lost':0,'bitrate':1})
                except Exception: return
                if a.get('state')=='stopped': return
                time.sleep(1)
    u=ctypes.windll.user32
    def seen():
        w=form.streamer
        on=bool(w and w.isVisible() and not w.testAttribute(QtCore.Qt.WidgetAttribute.WA_DontShowOnScreen)) 
        return on, bool(w and os.environ.get('E2E_QPA') and u.IsWindowVisible(int(w.winId()))), live.get_hide_mode(), live.displays[0].hide_mode, live.displays[0].isVisible()
    for way in WAYS:
        d=Device(); ok=wait(lambda: form.live_item is not None and form.streamer and form.streamer.has_started); spin(1200); print(way,'live',ok,seen(),flush=True); beat[1]=0; t0=time.monotonic()
        if way.startswith('pause'): form.set_paused(True); spin(400)
        if way.endswith('stop'): d.end=d.silent=True; d.post('stop',token=d.token); d.sock.close()
        if way=='stoplate': d.end=True; d.sock.close(); spin(700); d.silent=True; d.post('stop',token=d.token)
        if way=='suspend':
            from openlp.core.api.devicelist import DevicesForm
            w=DevicesForm(form); w.show(); next(i for i in w.device_list.get_items() if i.data(0,0x100)==d.key['Authorization'].split('.')[0]).setSelected(True); w.device_list.suspend_button.click(); w.close()
        if way=='vanish': d.end=d.silent=True; d.sock.close()
        if way in('halfopen','back'): d.end=d.silent=True
        if way=='hidefirst': d.end=d.silent=True; spin(500); live.set_hide_mode(HideMode.Blank); spin(400); print('   hidden by the user',seen())
        if way=='songfirst':
            from openlp.core.lib.serviceitem import ServiceItem
            i=ServiceItem(None); i.name='songs'; i.title='Canto'; i.add_from_text('Canto','v1'); d.end=d.silent=True; spin(500); live.add_service_item(i); spin(600); print('   song',seen())
        gone=wait(lambda: not seen()[0],22000); took=time.monotonic()-t0; spin(500); s=seen(); print(f'   {way}: gone {gone} after {took:.1f} s, {s}, longest still {beat[1]*1000:.0f} ms, state {form.status_label.text()!r} sharer {form.sharer}',flush=True)
        check(f'{way}: nothing stays',gone and took<(8 if way in ('vanish','halfopen','back') else 2),took)
        wait(lambda: form.sharer is None or way=='back',20000); spin(100)
        if way!='back': check('   it is told once, and nothing offers to show it again',[t for t in mw.toasts.toasts]==([] if way=='songfirst' else [form.tr('The sharing has ended.')]) and live.hidden_bar.isHidden(),(list(mw.toasts.toasts),live.hidden_label.text())); way=='stop' and mw.grab().save(os.path.join(os.environ.get('TEMP','.'),'share_ended.png')); wait(lambda: not mw.toasts.toasts,7000); check('   the message goes away',not mw.toasts.toasts)
        if way in('stop','hidefirst'):
            from openlp.core.lib.serviceitem import ServiceItem
            i=ServiceItem(None); i.name='songs'; i.title='Canto dopo'; i.add_from_text('Canto','v1'); live.add_service_item(i); spin(600); check('   the next song is seen, if the user has not hidden the screen',(live.get_hide_mode() is None)==(way=='stop'),live.get_hide_mode())
        if way=='suspend': again=[]; threading.Thread(target=lambda: again.append(requests.post(U+'presenter/share',headers=d.key)),daemon=True).start(); wait(lambda: again); check('   and it can not begin again',again and again[0].status_code==403,again); d.end=d.silent=True; spin(2500); check('   nothing comes back',not seen()[0] and form.sharer is None,seen())
        if way=='back': d.silent=False; threading.Thread(target=d.poll,daemon=True).start(); check('   comes back',wait(lambda: seen()[0],4000),seen()); print('   back',seen(),form.status_label.text()); d.silent=True
        wait(lambda: form.sharer is None,20000); live.set_hide_mode(None); spin(300)
boot.run(sys.argv[1],scenario,{'core/display on monitor':True,'core/screen share port':PORT+5,'api/port':PORT,'api/websocket port':PORT+1,'api/password':'prova-e2e','api/authentication enabled':True,'api/ip address':'127.0.0.1'},timeout=100,web=True,qpa=os.environ.get('E2E_QPA','offscreen'))
