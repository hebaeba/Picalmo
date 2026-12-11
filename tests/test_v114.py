"""BGM replacement, volume UI, persistence, undo and actual AAC gain."""
import copy, sys, tempfile, tkinter as tk
from pathlib import Path
from unittest.mock import patch
import numpy as np
from PIL import Image
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import engine as E
import Picalmo as G

def walk(w):
    for x in w.winfo_children():
        yield x
        yield from walk(x)

def test():
    with tempfile.TemporaryDirectory() as td:
        d=Path(td)
        a,b,c=[d/f'{n}.wav' for n in ('旧曲','新曲','短い曲')]
        for path,seconds,freq in [(a,3,440),(b,4,550),(c,.1,660)]:
            E.run([E.binary('ffmpeg'),'-v','error','-f','lavfi','-i',f'sine=frequency={freq}:duration={seconds}',str(path)])
        image=d/'写真.png';Image.new('RGB',(320,160),'#445566').save(image)
        p=E.default_project();p.update(audio=str(a),audio_length=3,end=3,fade_out=0,width=320,height=160,fps=24)
        s=E.scene([E.photo(image),E.photo(image)]);s['photos'][0]['caption']='写真字幕';s['group_captions']=[dict(E.new_caption(),caption='境界字幕')];s['pauses']=[{'pos':.5,'sec':.2}];p['scenes']=[s,E.scene([E.photo(image)])];p['scenes'][1]['transition_sec']=.2
        p['markers']=[{'time':1,'name':'節目'}]
        root=tk.Tk();app=G.App(root);app.p=copy.deepcopy(p);app.selected=1;app.history.reset(p,1);app.refresh();root.update()
        dialog=app.change_bgm();root.update();assert dialog.audio_only
        with patch.object(G.fd,'askopenfilename',return_value=str(b)):dialog.choose()
        next(x for x in walk(dialog.w) if isinstance(x,G.ttk.Button) and x.cget('text')=='50%').invoke()
        assert dialog.v['volume'].get()=='50' and dialog.gain.get()==50
        dialog.ok();root.update();q=copy.deepcopy(app.p)
        assert q['audio']==str(b) and E.duration(q)==4 and q['volume']==50 and q['scenes']==p['scenes'] and q['markers']==p['markers'] and app.selected==1
        assert E.plan(q)[1]==96 and '音量 50%' in app.bgm.get()
        app.undo();assert app.p==p;app.redo();assert app.p==q
        app.file=str(d/'test.psm')
        with patch.object(G.fd,'asksaveasfilename',return_value=app.file):app.save()
        assert E.open_project(app.file)==q
        dialog=app.change_bgm();assert float(dialog.v['volume'].get())==50;dialog.w.destroy()
        # Too short: do not change any settings even if dialog remains open.
        dialog=app.change_bgm()
        with patch.object(G.fd,'askopenfilename',return_value=str(c)):dialog.choose()
        with patch.object(G.mb,'showerror') as error:dialog.ok();assert error.called
        assert app.p==q;dialog.w.destroy()
        # All fixed: ask before releasing locks; refusing leaves project unchanged.
        fixed=copy.deepcopy(p);plan,_=E.plan(fixed)
        for s,r in zip(fixed['scenes'],plan):s.update(fixed=True,seconds=r['frames']/fixed['fps'])
        app.p=fixed;app.refresh();dialog=app.change_bgm()
        with patch.object(G.fd,'askopenfilename',return_value=str(b)):dialog.choose()
        with patch.object(G.mb,'askyesno',return_value=False) as ask:dialog.ok();assert ask.called
        assert app.p==fixed
        with patch.object(G.mb,'askyesno',return_value=True):dialog.ok()
        assert all(not s['fixed'] for s in app.p['scenes']) and E.plan(app.p)[1]==96
        root.destroy()
        # Compare actual decoded MP4 audio at 50% and 100%, excluding encoder edges.
        def rms(gain):
            r=copy.deepcopy(q);r['volume']=gain;out=d/f'{gain}.mp4';E.export(r,out)
            raw=E.run([E.binary('ffmpeg'),'-v','error','-ss','0.5','-i',str(out),'-t','2','-vn','-f','f32le','-'])
            x=np.frombuffer(raw,dtype='<f4');return np.sqrt(np.mean(x*x))
        ratio=rms(50)/rms(100);assert .48<ratio<.52,ratio
        print(f'PASS: replacement, 50% preset, PSM save, undo/redo, captions, duration, fixed timing confirmation, rejection, actual AAC amplitude ratio {ratio:.3f}')
if __name__=='__main__':test()
