"""Still export and sampled H.264 size estimation."""
import copy
import queue
import tempfile
import threading
import subprocess
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
from PIL import Image
import engine
from language import translate as tr


def save_frame(project,n,path):
    out=Path(path)
    formats={'.jpg':'JPEG','.jpeg':'JPEG','.png':'PNG'}
    if out.suffix.lower() not in formats:
        raise ValueError(tr('PNGまたはJPEGを指定してください。','Choose PNG or JPEG.'))
    if any(out.resolve()==Path(i['path']).resolve() for s in project['scenes'] for i in s['photos'] if i.get('path')):
        raise ValueError(tr('素材への上書きはできません。','Cannot overwrite a source photo.'))
    render=engine.Renderer(project)
    im=Image.fromarray(render.frame(n))
    im.save(out,format=formats[out.suffix.lower()],quality=95)


def still(app):
    if not app.guard():return
    if not app.renderer:
        return messagebox.showinfo('Picalmo',tr('プレビューを表示してください。','Set up a preview first.'),parent=app.root)
    app.stop()
    n=app.frame
    path=filedialog.asksaveasfilename(parent=app.root,initialfile=f'frame-{n:06d}',defaultextension='.png',
                                      filetypes=[('PNG','*.png'),('JPEG','*.jpg *.jpeg')])
    if path:
        try:
            save_frame(app.p,n,path)
            app.status.set(tr('静止画を保存しました：','Saved frame: ')+path)
        except Exception as e:messagebox.showerror('Picalmo',str(e),parent=app.root)


def sample_frames(total,fps):
    # Keep motion within each segment intact for the inter-frame encoder.
    length=max(1,min(72,round(fps*1.5)))
    if total<=3*length:return range(total)
    return [n for i in range(3) for n in range((i*total)//3+(total//3-length)//2,
                                               (i*total)//3+(total//3-length)//2+length)]


def estimate(p,progress,cancelled):
    r=engine.Renderer(p)
    fps=p['fps']
    frames=sample_frames(r.total,fps)
    with tempfile.TemporaryDirectory() as d, tempfile.TemporaryFile() as log:
        out=Path(d)/'sample.mp4'
        cmd=[engine.binary('ffmpeg'),'-v','error','-f','rawvideo','-pix_fmt','rgb24',
             '-s',f'{r.ow}x{r.oh}','-r',str(fps),'-i','-','-an','-c:v','libx264',
             '-preset','fast','-crf',str(p['quality']),'-pix_fmt','yuv420p',str(out)]
        with subprocess.Popen(cmd,stdin=subprocess.PIPE,stderr=log,stdout=subprocess.DEVNULL,
                              creationflags=engine.FLAGS) as proc:
            try:
                for k,n in enumerate(frames):
                    if cancelled():raise InterruptedError
                    proc.stdin.write(r.frame(n).tobytes())
                    progress(k+1,len(frames))
                proc.stdin.close()
                if proc.wait():raise BrokenPipeError
            except BrokenPipeError:
                log.seek(0)
                raise RuntimeError(log.read().decode('utf-8','replace')[-1200:])
            finally:
                if proc.poll() is None:proc.kill()
        video=out.stat().st_size*r.total/len(frames)
        audio=0
        if p.get('audio'):
            if cancelled():raise InterruptedError
            seconds=r.total/fps
            span=min(seconds,12)
            offset=p['start']+(seconds-span)/2
            sample=Path(d)/'audio.m4a'
            engine.run([engine.binary('ffmpeg'),'-v','error','-nostdin','-ss',str(offset),
                        '-t',str(span),'-i',p['audio'],'-map','0:a:0','-vn',
                        '-af',f"volume={p['volume']/100}",'-c:a','aac','-b:a','192k',str(sample)])
            audio=sample.stat().st_size*seconds/span
        return round(video+audio)


def predict(app,modal):
    if not app.guard():return
    if not app.renderer:
        return messagebox.showinfo('Picalmo',tr('プレビューを表示してください。','Set up a preview first.'),parent=app.root)
    app.stop()
    project=copy.deepcopy(app.p)
    title=tr('出力容量の予測','Estimate file size')
    win=modal(app.root,title)
    f=ttk.Frame(win,padding=16)
    f.pack()
    label=ttk.Label(f,text=tr('試しに圧縮しています…','Encoding samples…'),style='Heading.TLabel')
    label.pack()
    bar=ttk.Progressbar(f,length=340)
    bar.pack(pady=10)
    ttk.Label(f,wraplength=340,text=tr('映像の一部を出力設定で圧縮し、BGMがあれば音声分を加算します。動きや場面の違いで実際の容量と差が出ます。',
        'Samples use the output settings. Music is included when present. Actual size varies with motion and scene detail.')).pack()
    q=queue.Queue()
    stop=threading.Event()
    def close():
        stop.set()
        win.destroy()
    win.protocol('WM_DELETE_WINDOW',close)
    cancel=ttk.Button(f,text=tr('中止','Cancel'),command=close)
    cancel.pack(pady=6)
    def worker():
        try:q.put(('ok',estimate(project,lambda i,n:q.put(('progress',100*i/n)),stop.is_set)))
        except InterruptedError:pass
        except Exception as e:q.put(('error',str(e)))
    def poll():
        while not q.empty():
            kind,value=q.get_nowait()
            if kind=='progress':
                bar.configure(value=value)
                continue
            if kind=='ok':
                unit=f'{value/1e6:,.2f} MB' if value>=1000000 else f'{value/1000:,.1f} kB'
                label.configure(text=tr('予測容量：約 ','Estimated size: ')+unit)
                app.status.set(label.cget('text'))
            else:label.configure(text=value,wraplength=340)
            cancel.configure(text=tr('閉じる','Close'))
            return
        win.after(100,poll)
    threading.Thread(target=worker,daemon=True).start()
    win.after(100,poll)
