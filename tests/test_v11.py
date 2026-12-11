"""History, captions, legacy project, and GUI smoke test (optional --gui)."""
import copy,json,sys,tempfile
from pathlib import Path
from PIL import Image
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import engine as E
from history import History

def test():
    with tempfile.TemporaryDirectory() as td:
        d=Path(td);paths=[]
        for i,col in enumerate(['#334455','#667788']):
            path=d/f'{i}.png';Image.new('RGB',(450,320),col).save(path);paths.append(path)
        audio=d/'a.wav';E.run([E.binary('ffmpeg'),'-v','error','-y','-f','lavfi','-i','sine=duration=2',str(audio)])
        p=E.default_project();p.update(audio=str(audio),audio_length=2,end=2,fps=24,width=600,fade_out=0);s=E.scene([E.photo(x) for x in paths]);p['scenes']=[s]
        h=History(p);assert not h.dirty
        base=E.build_scene(s,p).copy();a=E.new_caption();a.update(caption='CROSS BOUNDARY',font_size=35,cx=.5,cy=.5);s['group_captions']=[a];assert h.record(p);assert h.dirty
        im=E.build_scene(s,p);diff=np.any(im!=base,axis=2);assert diff[:,:450].sum()>100 and diff[:,450:].sum()>100
        b=E.new_caption();b.update(caption='SECOND',cx=.5,cy=.2);s['photos'][0]['extra_captions']=[b];assert h.record(p);assert np.any(E.build_scene(s,p)[:,:450]!=im[:,:450]);assert np.array_equal(E.build_scene(s,p)[:,450:],im[:,450:]);h.mark_saved();assert not h.dirty
        old,_=h.undo();assert h.dirty and old['scenes'][0]['photos'][0]['extra_captions']==[];assert h.redo()[0]==p and not h.dirty
        old,_=h.undo();old['scenes'][0]['name']='branch';h.record(old);assert h.redo() is None
        for i in range(110):old['scenes'][0]['name']=str(i);h.record(old)
        assert len(h.past)==100
        q=d/'new.psm';E.save_project(p,q);assert E.open_project(q)==p
        legacy=copy.deepcopy(p);legacy['scenes'][0].pop('group_captions');[x.pop('extra_captions') for x in legacy['scenes'][0]['photos']];E.save_project(legacy,d/'legacy.psm');assert E.open_project(d/'legacy.psm')==legacy;assert np.array_equal(E.build_scene(legacy['scenes'][0],legacy),base)
        r=E.Renderer(p);assert r.total==48;assert r.frame(0).shape==(320,600,3);E.export(p,d/'out.mp4');assert (d/'out.mp4').stat().st_size>0
        if '--gui' in sys.argv:
            import tkinter as tk
            from Picalmo import App,modal,var,field,button,num,integer
            from extra_captions import ExtraCaptionDialog
            root=tk.Tk();app=App(root);app.p=copy.deepcopy(legacy);app.history.reset(app.p);app.refresh();root.update()
            dlg=ExtraCaptionDialog(app,True,0,(modal,var,field,button,num,integer));root.update();dlg.txt.insert('1.0','Cross boundary');dlg.at_boundary();root.update();assert dlg.items[0]['cx']==.5;dlg.add();dlg.txt.insert('1.0','Second line');root.update();dlg.ok();root.update();assert len(app.p['scenes'][0]['group_captions'])==2;app.undo();root.update();assert not app.p['scenes'][0].get('group_captions');app.redo();root.update();assert len(app.p['scenes'][0]['group_captions'])==2
            dlg=ExtraCaptionDialog(app,False,0,(modal,var,field,button,num,integer));root.update();dlg.txt.insert('1.0','Photo extra');dlg.ok();root.update();assert len(app.p['scenes'][0]['photos'][0]['extra_captions'])==1;app.undo();root.update();assert not app.p['scenes'][0]['photos'][0].get('extra_captions');app.redo();root.update();assert len(app.p['scenes'][0]['photos'][0]['extra_captions'])==1
            dlg=ExtraCaptionDialog(app,True,0,(modal,var,field,button,num,integer));root.update();dlg.delete();dlg.close();root.update();assert len(app.p['scenes'][0]['group_captions'])==2
            root.destroy()
        print('PASS v1.1: history (100, redo, saved state, branch), cross-boundary pixels, extra captions, legacy project, save, MP4'+(', GUI apply/cancel/undo/redo' if '--gui' in sys.argv else ''))
if __name__=='__main__':test()
