"""Album mixed-media export and output-size-first slideshow flow."""
import copy, os, sys, tempfile, tkinter as tk
from pathlib import Path
from unittest.mock import patch
from PIL import Image
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import Picalmo as G
import engine as E
import album as A

def test():
    with tempfile.TemporaryDirectory() as d:
        d=Path(d);items=[]
        for j,(name,size,date) in enumerate([('横 & 写真.jpg',(800,200),'2026:01:02 10:00:00'),('縦.jpg',(200,800),'2025:01:01 09:00:00'),('不明.tiff',(120,80),None)]):
            path=d/name;im=Image.new('RGB',size,'#447799');ex=Image.Exif()
            if date:ex[36867]=date
            im.save(path,exif=ex);os.utime(path,(1700000000+j*100,1700000000+j*100));items.append(A.inspect(path))
        video=d/'動画.avi';E.run([E.binary('ffmpeg'),'-v','error','-f','lavfi','-i','testsrc2=size=160x120:rate=10:duration=1','-c:v','mpeg4',str(video)]);items.append(A.inspect(video))
        p=A.default_album();p.update(title='旅行 <写真> & 動画',items=items,sort=A.SORTS[2]);assert A.ordered(p)[:2]==[items[1],items[0]] and A.ordered(p)[2:]==items[2:]
        p['descending']=True;assert A.ordered(p)[:2]==items[:2] and A.ordered(p)[2:]==items[2:]
        p['sort']=A.SORTS[1];p['descending']=False;assert A.ordered(p)==items
        p['sort']=A.SORTS[0];p['items']=items[::-1];project=d/'編集中.psa';A.save(project,p);assert A.load(project)==p
        dest=d/'公開用';out=A.export(p,dest);assert out.is_file();index=out.read_text();assert '旅行 &lt;写真&gt; &amp; 動画' in index and index.index('動画.avi')<index.index('縦.jpg');assert '<video' in (dest/'item-00001.html').read_text();assert '原寸 / 画面に収める' in (dest/'item-00002.html').read_text();assert (dest/'media/00002.png').is_file()
        for j,i in enumerate(p['items'],1):
            assert (dest/'originals'/f'{j:05d}{Path(i["path"]).suffix}').read_bytes()==Path(i['path']).read_bytes()
            with Image.open(dest/'thumbs'/f'{j:05d}.png') as im:assert im.width<=240 and im.height<=180
        assert A.load(dest/'album.psa')['items'][0]['name']=='動画.avi'
        assert A.video_info(dest/'media/00001.mp4')[0]['codec_name']=='h264'
        try:A.export(p,dest);raise AssertionError('overwrite')
        except FileExistsError:pass
        try:A.export(p,d/'中止',cancel=lambda:True);raise AssertionError('cancel')
        except InterruptedError:assert not (d/'中止').exists()
        root=tk.Tk();app=G.App(root);root.update();old=copy.deepcopy(app.p);o=G.OutputDialog(app);o.v['width'].set(1920);o.v['height'].set(1080);o.v['fps'].set(30)
        with patch.object(G,'AudioDialog',wraps=G.AudioDialog) as call:o.ok();assert call.call_args.kwargs['initial']['width']==1920;dialog=call.return_value
        # Get a fresh audio dialog with chosen output; cancel leaves current project intact.
        for w in root.winfo_children():
            if isinstance(w,tk.Toplevel):w.destroy()
        assert app.p==old
        a=G.AudioDialog(app,True,initial=o.p);audio=d/'bgm.wav';E.run([E.binary('ffmpeg'),'-v','error','-f','lavfi','-i','sine=duration=2',str(audio)])
        with patch.object(G.fd,'askopenfilename',return_value=str(audio)):a.choose()
        a.ok();assert app.p['width']==1920 and app.p['height']==1080 and app.p['fps']==30 and E.duration(app.p)==2
        app.album();aw=app.album_window;aw.add_paths([x['path'] for x in items]);root.update();assert len(aw.tree.get_children())==4;aw.reorder(0,3);assert aw.p['items'][-1]['name']==items[0]['name'];aw.sort.set(A.SORTS[2]);aw.resort();assert aw.view[0]['name']==items[1]['name'];assert app.p['width']==1920
        aw.w.destroy();root.destroy();print('PASS: mixed album, dates, sort, original copies, thumbnails, video conversion, HTML, project, cancel, GUI and new slideshow order')
if __name__=='__main__':test()
