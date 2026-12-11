"""Silent slideshow, timing dialog, project/bundle and optional audio regression."""
import copy,json,sys,tempfile,tkinter as tk
from pathlib import Path
from unittest.mock import patch
from PIL import Image
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import Picalmo as G
import engine as E

def test():
    with tempfile.TemporaryDirectory() as temp:
        d=Path(temp);img=d/'photo.png';Image.new('RGB',(340,160),'#446688').save(img)
        root=tk.Tk();app=G.App(root);root.update()
        o=G.OutputDialog(app);o.v['width'].set(320);o.v['height'].set(160);o.v['fps'].set(24)
        with patch.object(G,'AudioDialog',wraps=G.AudioDialog) as call:o.ok();a=call.return_value
        # Obtain the real dialog instance via a factory on the new-project path.
        for w in root.winfo_children():
            if isinstance(w,tk.Toplevel):w.destroy()
        a=G.AudioDialog(app,True,initial=o.p);a.mode.set('manual');a.mode_changed();a.manual_seconds.set('2.5');a.ok();root.update()
        assert E.duration(app.p)==2.5 and not app.p['audio'] and app.need_audio() and app.p['width']==320
        assert all(str(b.cget('state'))=='normal' for b in app.add_buttons)
        app.p['scenes']=[E.scene([E.photo(img)]),E.scene([E.photo(img)])];app.p['scenes'][1]['transition_sec']=.2
        app.p['scenes'][0]['photos'][0]['caption']='caption';app.refresh();assert app.renderer.total==60
        with patch.object(G.subprocess,'Popen') as pop:app.start_audio(0,2);assert not pop.called
        old=copy.deepcopy(app.p);a=app.change_bgm();assert a.mode.get()=='manual';a.manual_seconds.set('3.25');a.ok();assert E.duration(app.p)==3.25 and app.p['scenes']==old['scenes'];app.undo();assert app.p==old;app.redo();assert E.duration(app.p)==3.25
        p=copy.deepcopy(app.p);path=d/'silent.psm';E.save_project(p,path);assert E.open_project(path)==p
        bundle=E.bundle_project(p,d/'bundle');q=E.open_project(bundle);assert not q['audio'] and len(list((bundle.parent/'assets').iterdir()))==1 and E.duration(q)==3.25
        out=d/'silent.mp4';E.export(q,out);info=json.loads(E.run([E.binary('ffprobe'),'-v','error','-show_streams','-of','json',str(out)]));assert len(info['streams'])==1;v=info['streams'][0];assert v['codec_type']=='video' and int(v['nb_frames'])==78 and float(v['duration'])==3.25
        audio=d/'bgm.wav';E.run([E.binary('ffmpeg'),'-v','error','-f','lavfi','-i','sine=duration=4',str(audio)])
        a=app.change_bgm();a.mode.set('audio');a.mode_changed()
        with patch.object(G.fd,'askopenfilename',return_value=str(audio)):a.choose()
        a.ok();assert app.p['audio']==str(audio) and E.duration(app.p)==4 and app.p['scenes']==p['scenes']
        a=app.change_bgm();a.mode.set('manual');a.mode_changed();a.manual_seconds.set('3');a.ok();assert not app.p['audio'] and E.duration(app.p)==3 and app.p['scenes']==p['scenes']
        a=app.change_bgm();a.manual_seconds.set('0')
        with patch.object(G.mb,'showerror') as err:a.ok();assert err.called
        assert E.duration(app.p)==3;a.w.destroy();root.destroy()
        print('PASS: silent mode UI, timing, captions, undo/redo, no audio preview, PSM, bundle, 78 frames / 3.25s without audio, adding/removing BGM, invalid time')
if __name__=='__main__':test()
