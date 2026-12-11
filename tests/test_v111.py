"""Regression: six independent captions on a 12-photo strip, plus undo and export."""
import sys,tempfile
from pathlib import Path
import numpy as np
from PIL import Image
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import engine as E
from Picalmo import App,modal,var,field,button,num,integer
from extra_captions import ExtraCaptionDialog
import tkinter as tk

def test():
    with tempfile.TemporaryDirectory() as td:
        d=Path(td); widths=[340,460,500,320,390,430,370,490,400,350,550,410];photos=[]
        for i,w in enumerate(widths):
            f=d/f'{i}.png';Image.new('RGB',(w,320),(40+i,60+i,80+i)).save(f);photos.append(E.photo(f))
        audio=d/'a.wav';E.run([E.binary('ffmpeg'),'-v','error','-y','-f','lavfi','-i','sine=duration=3',str(audio)])
        p=E.default_project();p.update(audio=str(audio),audio_length=3,end=3,fps=24,gap=6,fade_out=0);p['scenes']=[E.scene(photos)]
        root=tk.Tk();app=App(root);app.p=p;app.history.reset(p);app.refresh();root.update()
        helpers=(modal,var,field,button,num,integer)
        dlg=ExtraCaptionDialog(app,True,0,helpers);root.update()
        ranges=[(1,2),(3,4),(5,5),(6,8),(9,9),(10,11)];centers=[]
        for i,(a,b) in enumerate(ranges):
            dlg.range_start.set(str(a));dlg.range_end.set(str(b));dlg.add_at_range();root.update()
            dlg.txt.insert('1.0',f'CAPTION {i+1}');dlg.v['font_size'].set('32');root.update()
            assert len(dlg.items)==i+1,(i,len(dlg.items))
            x=(sum(widths[:a-1])+6*(a-1)+sum(widths[:b])+6*(b-1))/2;centers.append(x)
            assert abs(dlg.items[i]['cx']*dlg.base.width-x)<1e-5
            assert dlg.listbox.get(i).endswith(f'CAPTION {i+1}')
        dlg.ok();root.update();s=app.p['scenes'][0];assert len(s['group_captions'])==6
        assert [a['caption'] for a in s['group_captions']]==[f'CAPTION {i}' for i in range(1,7)]
        base=E.build_scene(s,p,False);full=E.build_scene(s,p);diff=np.any(base!=full,axis=2)
        for x in centers:assert diff[:,int(x)-80:int(x)+80].sum()>100
        assert not diff[:,sum(widths[:-1])+6*11:].any()
        dlg=ExtraCaptionDialog(app,True,0,helpers);root.update();assert len(dlg.items)==6
        dlg.listbox.selection_clear(0,'end');dlg.listbox.selection_set(3);dlg.select(None);root.update();assert dlg.txt.get('1.0','end-1c')=='CAPTION 4'
        dlg.txt.delete('1.0','end');dlg.txt.insert('1.0','REVISED');root.update();dlg.ok();root.update()
        assert app.p['scenes'][0]['group_captions'][3]['caption']=='REVISED';assert len(app.p['scenes'][0]['group_captions'])==6
        app.undo();root.update();assert app.p['scenes'][0]['group_captions'][3]['caption']=='CAPTION 4'
        app.undo();root.update();assert not app.p['scenes'][0]['group_captions'];app.redo();root.update();assert len(app.p['scenes'][0]['group_captions'])==6
        E.save_project(app.p,d/'test.psm');q=E.open_project(d/'test.psm');assert len(q['scenes'][0]['group_captions'])==6
        E.export(q,d/'out.mp4');assert (d/'out.mp4').stat().st_size>0
        root.destroy();print('PASS: 12 photos, 6 captions, unequal widths, gaps, independent positions, GUI editing, undo/redo, project reload, MP4')
if __name__=='__main__':test()
