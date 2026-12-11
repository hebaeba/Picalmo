"""Direct manipulation of multiple captions and one-shot apply/cancel."""
import sys,tempfile,copy
from pathlib import Path
from types import SimpleNamespace
from PIL import Image
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import engine as E
from Picalmo import App,modal,var,field,button,num,integer
from extra_captions import ExtraCaptionDialog
import tkinter as tk

def test():
    with tempfile.TemporaryDirectory() as td:
        d=Path(td);photos=[]
        for i in range(12):
            f=d/f'{i}.png';Image.new('RGB',(450,320),(40+i,60+i,80+i)).save(f);photos.append(E.photo(f))
        p=E.default_project();p.update(audio=str(d/'a.wav'),audio_length=3,end=3,fps=24,fade_out=0);E.run([E.binary('ffmpeg'),'-v','error','-y','-f','lavfi','-i','sine=duration=3',p['audio']]);p['scenes']=[E.scene(photos)]
        root=tk.Tk();app=App(root);app.p=p;app.history.reset(p);app.refresh();root.update()
        helpers=(modal,var,field,button,num,integer);dlg=ExtraCaptionDialog(app,True,0,helpers);root.update()
        dlg.zoom.set('全体表示');dlg.schedule();root.update()
        for i,(a,b) in enumerate([(1,2),(3,4),(5,5),(6,8),(9,9),(10,11)]):
            dlg.range_start.set(str(a));dlg.range_end.set(str(b));dlg.add_at_range();dlg.txt.insert('1.0',f'Caption {i+1}');dlg.v['font_size'].set('90');root.update()
        assert len(dlg.shapes)==6
        old=copy.deepcopy(dlg.items);c=dlg.canvas;bg=dlg.preview
        # Direct selection of a non-selected caption; move only that object.
        for i in (1,3,0,5,2,4):
            r,tag=dlg.shapes[i];x=(r[0]+r[2])/2-c.canvasx(0);y=(r[1]+r[3])/2-c.canvasy(0)
            c.event_generate('<Button-1>',x=int(x),y=int(y));root.update();assert dlg.index==i and dlg.drag is not None
            c.event_generate('<B1-Motion>',x=int(x+3),y=int(y-8));root.update();assert dlg.preview is bg
            c.event_generate('<ButtonRelease-1>',x=int(x+3),y=int(y-8));root.update();assert dlg.items[i]['cy']<old[i]['cy'];assert dlg.drag is None
        assert [a['caption'] for a in dlg.items]==[a['caption'] for a in old]
        before=copy.deepcopy(dlg.items);c.event_generate('<Button-1>',x=2,y=2);c.event_generate('<ButtonRelease-1>',x=2,y=2);root.update();assert dlg.items==before
        dlg.ok();root.update();assert app.p['scenes'][0]['group_captions']==before
        app.undo();root.update();assert not app.p['scenes'][0]['group_captions'];app.redo();root.update();assert app.p['scenes'][0]['group_captions']==before
        dlg=ExtraCaptionDialog(app,True,0,helpers);root.update();dlg.delete();dlg.close();root.update();assert app.p['scenes'][0]['group_captions']==before
        E.save_project(app.p,d/'test.psm');q=E.open_project(d/'test.psm');assert q['scenes'][0]['group_captions']==before;E.export(q,d/'out.mp4');assert (d/'out.mp4').stat().st_size>0
        root.destroy();print('PASS v1.1.2: six individual canvas drags, cached background, blank click, batch apply, undo/redo, cancel, project reload and export')
if __name__=='__main__':test()
