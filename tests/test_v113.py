"""Multi-split, subtitle geometry, timing, UI and undo regression."""
import sys,tempfile,copy
from pathlib import Path
from PIL import Image
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import engine as E
from group_split import split_group
from Picalmo import App
import Picalmo as GUI
import tkinter as tk

def test():
    with tempfile.TemporaryDirectory() as td:
        d=Path(td); photos=[]
        for i in range(20):
            f=d/f'{i}.png';Image.new('RGB',(260+i*7,320),(40+i,60+i,80+i)).save(f);a=E.photo(f);a['caption']=f'P{i}';a['extra_captions']=[dict(E.new_caption(),caption=f'X{i}',cy=.2)];photos.append(a)
        p=E.default_project();p.update(audio=str(d/'a.wav'),audio_length=6,end=6,fps=24,fade_out=0,gap=5);E.run([E.binary('ffmpeg'),'-v','error','-y','-f','lavfi','-i','sine=duration=6',p['audio']]);s=E.scene(photos);p['scenes']=[s]
        W,H,widths=E.dimensions(s,p);starts=[0]
        for ww in widths:starts.append(starts[-1]+ww+p['gap'])
        cuts=[4,10,16];bounds=[0]+cuts+[20]
        for j,(a,b) in enumerate(zip(bounds,bounds[1:])):
            s['group_captions'].append(dict(E.new_caption(),caption=f'Keep {j}',cx=(starts[a]+starts[b]-p['gap'])/2/W,cy=.55,font_size=36,color='#ffff00'))
        for k in cuts:s['group_captions'].append(dict(E.new_caption(),caption='Crossing caption',cx=(starts[k]-2.5)/W,cy=.4,font_size=36))
        s['pauses']=[{'photo':2,'sec':.1},{'photo':11,'sec':.2},{'pos':.8,'sec':.1}];s['head']=.1;s['tail']=.2
        original=copy.deepcopy(p);q,r=split_group(p,0,cuts);assert p==original and r['kept']==4 and len(r['dropped'])==3 and r['photo_captions']==40
        assert [len(t['photos']) for t in q['scenes']]==[4,6,6,4]
        assert [a for t in q['scenes'] for a in t['photos']]==photos
        clean=copy.deepcopy(s);clean['group_captions']=clean['group_captions'][:4];old=E.build_scene(clean,p)
        for i,t in enumerate(q['scenes']):
            assert t['group_captions'][0]['caption']==f'Keep {i}'
            assert np.array_equal(E.build_scene(t,q),old[:,starts[bounds[i]]:starts[bounds[i+1]]-p['gap']])
        assert q['scenes'][2]['pauses'][0]['photo']==1
        assert sum(len(t['pauses']) for t in q['scenes'])==3
        assert E.plan(q)[1]==144
        assert [len(t['photos']) for t in split_group(p,0,[10])[0]['scenes']]==[10,10]
        assert len(split_group(p,0,list(range(1,20)))[0]['scenes'])==20
        fixed=copy.deepcopy(p);fixed['scenes'][0].update(fixed=True,seconds=6,direction='右→左');f,_=split_group(fixed,0,cuts);assert E.plan(f)[1]==144;assert f['scenes'][0]['photos'][0]==photos[16];assert f['scenes'][0]['head']==.1 and f['scenes'][-1]['tail']==.2
        # UI: select three boundaries, verify confirmation, undo/redo, save and export.
        root=tk.Tk();app=App(root);app.p=p;app.history.reset(p);app.refresh();root.update()
        w=app.split_dialog();root.update()
        def walk(x):
            for y in x.winfo_children():yield y;yield from walk(y)
        lb=next(x for x in walk(w) if isinstance(x,tk.Listbox));
        for k in cuts:lb.selection_set(k-1)
        lb.event_generate('<<ListboxSelect>>');root.update()
        GUI.mb.askyesno=lambda *a,**k:True
        next(x for x in walk(w) if isinstance(x,GUI.ttk.Button) and x.cget('text')=='分割を実行').invoke();root.update()
        assert app.p==q;app.undo();root.update();assert app.p==original;app.redo();root.update();assert app.p==q
        E.save_project(q,d/'split.psm');assert E.open_project(d/'split.psm')==q
        E.export(q,d/'split.mp4');assert (d/'split.mp4').stat().st_size>0
        root.destroy();print('PASS: 20 photos, 2/4/20 groups, exact caption pixels, dropped crossing captions, pauses, fixed and reverse scan, UI, undo/redo, reload, export')
if __name__=='__main__':test()
