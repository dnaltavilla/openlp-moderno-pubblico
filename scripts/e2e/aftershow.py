# flake8: noqa
"""aftershow.py <repo> <file.pptx>: a song goes live after a real PowerPoint presentation which ended in every way. Use it with hidden.py"""
import sys, os, time, threading; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import boot
F = sys.argv[2]; PORT = boot.PORT
def scenario(check,spin,root):
    import requests
    from pathlib import Path
    from PySide6 import QtGui
    from openlp.core.common.registry import Registry
    from openlp.core.lib.theme import Theme
    from openlp.core.lib.serviceitem import ServiceItem
    from openlp.core.ui import HideMode
    r=Registry(); tm=r.get('theme_manager'); live=r.get('live_controller'); U=f'http://127.0.0.1:{PORT}/api/v2/'
    im=QtGui.QImage(1900,1000,QtGui.QImage.Format.Format_RGB888); im.fill(QtGui.QColor(20,60,200))
    t=Theme(); t.theme_name='A'; t.background_type='image'; d=Path(tm.theme_path)/'A'; d.mkdir(parents=True,exist_ok=True); t.background_filename=d/'s.png'; im.save(str(t.background_filename)); (d/'A.json').write_text(t.export_theme(tm.theme_path),encoding='utf-8'); tm.load_themes(); tm.global_theme='A'; r.get('settings').setValue('themes/global theme','A')
    def http(method,path,**k):
        res={}; th=threading.Thread(target=lambda: res.update(r=requests.request(method,U+path,timeout=60,**k))); th.start()
        while th.is_alive(): spin(10)
        return res['r']
    H={'Authorization':http('POST','core/login',json={'username':'openlp','password':'prova-e2e'}).json()['token']}
    ident=http('POST','presenter/',headers=H,files={'files':(os.path.basename(F),open(F,'rb'))}).json()['id']
    def song(n):
        i=ServiceItem(None); i.name='songs'; i.title=f'Canto {n}'
        for v in (1,2,3): i.add_from_text(f'Canto {n} riga\nseconda riga {v}',f'v{v}')
        return i
    def look(x):
        q=x.grab().toImage(); c=q.pixelColor(q.width()//2,q.height()//9); white=sum(q.pixelColor(a,b).red()>150 for a in range(0,q.width(),3) for b in range(0,q.height(),3)); return c.getRgb()[:3],white
    def state(n): 
        x=live.displays[0]; return {'mode':live.get_hide_mode(),'inter':live.is_interrupted,'vis':x.isVisible(),'disp':look(x),'prev':look(live.preview_display),'rows':live.preview_widget.slide_count(),'title':live.service_item.title,'bar':[a.text() for a in live.song_menu.menu().actions()]}
    bad=[]
    def verify(name,n):
        # Black is what the user wants, so it stays
        black=name.startswith('black'); s=state(n); ok=s['mode']==(HideMode.Blank if black else None) and s['vis'] and all(s[k][0][2]>120 and s[k][0][0]<60 and s[k][1]>3 for k in (('prev',) if black else ('disp','prev'))) and s['rows']==3 and s['title']==f'Canto {n}'; print('ok ' if ok else 'BAD',name,s,flush=True); ok or bad.append(name)
    live.add_service_item(song(0)); spin(1200); verify('first',0)
    ways={'direct':lambda:None,'end':lambda:live.set_interrupted(True),'black':lambda:live.set_hide_mode(HideMode.Blank),'closed':lambda:live.close_presentation(),'desktop':lambda:live.set_hide_mode(HideMode.Screen),'next':lambda:live.on_slide_selected_next()}
    n=0
    for name,f in ways.items():
        for wait in (1500,0):
            n+=1; http('POST',f'presenter/{ident}/live',headers=H); spin(1800); f(); spin(wait); live.add_service_item(song(n)); spin(1300); verify(f'{name} {wait}',n); name=='black' and live.set_hide_mode(None)
    check('songs are right after a presentation',not bad,bad); http('DELETE',f'presenter/{ident}',headers=H)
boot.run(sys.argv[1],scenario,{'core/display on monitor':True,'themes/theme level':1,'presentations/status':1,'api/port':PORT,'api/websocket port':PORT+1,'api/password':'prova-e2e','api/authentication enabled':True,'api/ip address':'127.0.0.1'},timeout=100,web=True,qpa=os.environ.get('E2E_QPA','offscreen'))
