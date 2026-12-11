"""Save-as / named bundles / toolbar / effect tooltips / manual browser dispatch."""
import copy, sys, tempfile, tkinter as tk
from pathlib import Path
from unittest.mock import patch
from PIL import Image
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import Picalmo as G
import engine as E

def test():
    with tempfile.TemporaryDirectory() as td:
        d=Path(td);audio=d/'BGM.wav';E.run([E.binary('ffmpeg'),'-v','error','-f','lavfi','-i','sine=duration=2',str(audio)])
        photo=d/'写真.png';Image.new('RGB',(350,160),'#456789').save(photo)
        p=E.default_project();p.update(audio=str(audio),audio_length=2,end=2,width=320,height=160,fps=24,fade_out=0,volume=50)
        p['scenes']=[E.scene([E.photo(photo)])];p['scenes'][0]['group_captions']=[dict(E.new_caption(),caption='字幕')]
        root=tk.Tk();app=G.App(root);app.p=copy.deepcopy(p);app.history.reset(p);app.refresh();root.update()
        a=d/'旧名.psm';b=d/'新しい名前.psm'
        with patch.object(G.fd,'asksaveasfilename',return_value=str(a)) as dialog:
            app.save();assert dialog.call_args.kwargs['initialfile']=='Picalmo.psm'
        assert E.open_project(a)==p
        with patch.object(G.fd,'asksaveasfilename',return_value=str(b)) as dialog:
            app.save();assert dialog.call_args.kwargs['initialfile']==a.name and dialog.call_args.kwargs['confirmoverwrite']
        assert app.file==str(b) and E.open_project(b)==p and E.open_project(a)==p
        with patch.object(G.fd,'asksaveasfilename',return_value=''):app.save()
        assert app.file==str(b)
        (d/'既存').mkdir();(d/'既存'/'keep.txt').write_text('keep')
        with patch.object(G.fd,'askdirectory',return_value=str(d)),patch.object(G.sd,'askstring',side_effect=['既存','悪い/名前','秋の旅行.psm']) as name,patch.object(G.mb,'showerror') as error,patch.object(G.mb,'showinfo'):
            app.bundle();assert name.call_count==3 and error.call_count==2
        assert (d/'既存'/'keep.txt').read_text()=='keep'
        target=d/'秋の旅行'/'秋の旅行.psm';q=E.open_project(target);assert q['volume']==50 and q['scenes'][0]['group_captions']==p['scenes'][0]['group_captions']
        assert Path(q['audio']).parent==target.parent/'assets' and Path(q['scenes'][0]['photos'][0]['path']).read_bytes()==photo.read_bytes()
        assert app.file==str(b) and app.p==p
        # cancel after parent selection creates nothing
        with patch.object(G.fd,'askdirectory',return_value=str(d)),patch.object(G.sd,'askstring',return_value=None):app.bundle()
        assert not (d/b.stem).exists()
        # Slideshow toolbar and persistent tab order.
        app.tabs.select(app.slide_page);root.update();bar=app.slide_page.winfo_children()[0];labels=[str(x.cget('text')).partition('\n')[0] for x in bar.winfo_children() if isinstance(x,G.ttk.Button)]
        assert labels[labels.index('保存')+1]=='素材一括保存',labels
        assert [app.tabs.tab(page,'text') for page in app.tabs.tabs()]==['画像編集','アルバム','スライドショウ']
        assert set(G.EFFECT_HELP)==set(E.EFFECTS)
        t=app.effect_tooltip
        for effect in E.EFFECTS:
            app.v['transition'].set(effect);t.key=effect;t.show(effect,50,50);root.update();assert G.EFFECT_HELP[effect] in t.window.winfo_children()[0].cget('text');t.leave()
        # Native ttk list item hover path.
        root.tk.call('ttk::combobox::Post',app.effect_combo._w);root.update();lb=t.dropdown
        bbox=root.tk.splitlist(root.tk.call(lb,'bbox',4));t.list_motion(int(bbox[1])+1);assert t.key==E.EFFECTS[4];root.after(500,root.quit);root.mainloop();assert t.window is not None;root.tk.call('ttk::combobox::Unpost',app.effect_combo._w);root.update();assert t.window is None
        with patch.object(G.webbrowser,'open_new_tab',return_value=True) as browser:app.manual();assert browser.call_args.args[0]==(E.BASE/'Slideshow.html').resolve().as_uri()
        with patch.object(G.webbrowser,'open_new_tab',return_value=False),patch.object(G.mb,'showerror') as error:app.manual();assert error.called
        root.destroy()
        E.export(q,d/'test.mp4');assert (d/'test.mp4').stat().st_size>0
        print('PASS: save-as, cancel, named bundle, existing data, toolbar/menu, all 13 tooltips, dropdown hover, browser dispatch, MP4')
if __name__=='__main__':test()
