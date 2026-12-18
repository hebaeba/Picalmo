"""Per-instance recovery journal. The manifest is replaced only after every PNG is closed."""
import copy
import datetime
import json
import os
import tempfile
import uuid
import weakref
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tkinter import messagebox as mb
from PIL import Image
import engine
from language import translate as tr
from project_language import convert_options,convert_scenes

INTERVAL=30000


def lock(folder):
    handle=(folder/'active.lock').open('a+b')
    try:
        handle.seek(0)
        if os.name=='nt':
            import msvcrt
            msvcrt.locking(handle.fileno(),msvcrt.LK_NBLCK,1)
        else:
            import fcntl
            fcntl.flock(handle,fcntl.LOCK_EX|fcntl.LOCK_NB)
    except OSError:
        handle.close()
        return None
    return handle


def discard(folder,handle):
    try:
        (folder/'state.json').unlink(missing_ok=True)
        (folder/'state.tmp').unlink(missing_ok=True)
        for p in folder.glob('pixels-*.png'):
            p.unlink(missing_ok=True)
    finally:
        handle.close()
    try:
        (folder/'active.lock').unlink(missing_ok=True)
        folder.rmdir()
    except OSError:
        pass


def collect(app):
    state={'version':1,'tab':app.tabs.index('current'),'images':[]}
    images=[]
    docs=app.documents
    for key in docs.book.tabs():
        editor=docs.editors.get(key)
        if not editor or not editor.dirty or editor.image is None:
            continue
        info={'name':editor.path.name if editor.path else editor.document_name.removesuffix('（復元）').removesuffix(' (recovered)'),'active':key==docs.book.select()}
        for field in ('image','original'):
            img=getattr(editor,field)
            if img is not None:
                info[field]=len(images)
                images.append(img)
        state['images'].append(info)
    album=app.album_window
    data=copy.deepcopy(album.p)
    data.update(title=album.title.get(),sort=album.sort.get(),descending=album.desc.get())
    for field,value in [('thumb_width',album.tw.get()),('thumb_height',album.th.get())]:
        if value.isdecimal() and 80<=int(value)<=600:data[field]=int(value)
    if data!=album.saved:
        convert_options(data,('sort',),saving=True)
        state['album']=data
    if app.p!=app.history.saved:
        state['slide']=copy.deepcopy(app.p)
        convert_scenes(state['slide'],saving=True)
        state['selected']=app.selected
    return state,images


class Journal:
    def __init__(self,folder):
        self.folder=folder
        self.cache={}
        self.last=None

    def write(self,state,images):
        used={}
        for info in state['images']:
            for field in ('image','original'):
                if field not in info:continue
                img=images[info[field]]
                key=id(img)
                item=used.get(key) or self.cache.get(key)
                if not item or item[0]() is not img or not (self.folder/item[1]).is_file():
                    name='pixels-'+uuid.uuid4().hex+'.png'
                    with (self.folder/name).open('xb') as out:
                        img.save(out,format='PNG',compress_level=1)
                        out.flush()
                        os.fsync(out.fileno())
                    item=(weakref.ref(img),name)
                used[key]=item
                info[field]=item[1]
        manifest=self.folder/'state.json'
        if not images and 'album' not in state and 'slide' not in state:
            manifest.unlink(missing_ok=True)
            self.last=None
        elif self.last!=state:
            temp=self.folder/'state.tmp'
            with temp.open('w',encoding='utf-8') as out:
                json.dump(state,out,ensure_ascii=False)
                out.flush()
                os.fsync(out.fileno())
            os.replace(temp,manifest)
            self.last=state
        self.cache=used
        names={item[1] for item in used.values()}
        for p in self.folder.glob('pixels-*.png'):
            if p.name not in names:p.unlink(missing_ok=True)


def restore(app,folder,state):
    if state['version']!=1:raise ValueError('Unknown recovery version')
    missing=[]
    selected=None
    for info in state['images']:
        def read(key):
            name=info[key]
            if Path(name).name!=name or not name.startswith('pixels-'):
                raise ValueError('Invalid recovery image')
            with Image.open(folder/name) as im:return im.convert('RGBA')
        image=read('image')
        app.documents.show_image(image)
        editor=app.image_editor
        editor.document_name=info['name']+tr('（復元）',' (recovered)')
        if info.get('original',info['image'])!=info['image']:
            editor.original=read('original')
        editor.display()
        if info.get('active'):selected=editor.page
    if selected:
        app.documents.book.select(selected)
        app.documents.activate()
    if 'album' in state:
        album=app.album_window
        album.p=state['album']
        convert_options(album.p,('sort',),saving=False)
        album.file=None
        album.sync()
        missing.extend(i['path'] for i in album.p['items'] if not Path(i['path']).is_file())
    if 'slide' in state:
        app.p=state['slide']
        convert_scenes(app.p,saving=False)
        app.selected=state['selected']
        app.file=None
        app.history.reset(engine.default_project())
        app.refresh()
        paths=[app.p['audio']]+[i['path'] for s in app.p['scenes'] for i in s['photos']]
        missing.extend(p for p in paths if p and not Path(p).is_file())
    tab=state['tab']
    if not (state['images'],'album' in state,'slide' in state)[tab]:
        tab=0 if state['images'] else 1 if 'album' in state else 2
    app.active_workspace=app.tabs.tabs()[tab]
    app.return_pages.clear()
    app.tabs.select(tab)
    if missing:
        mb.showwarning('Picalmo',tr('見つからない素材があります。元の場所に戻してください。','Restore missing files to their original locations.')+'\n'+'\n'.join(missing[:8]),parent=app.root)


class Recovery:
    def __init__(self,app):
        self.app=app
        self.executor=ThreadPoolExecutor(max_workers=1)
        self.pending=self.handle=self.job=None
        self.warned=False
        self.folder=None
        self.job=app.root.after_idle(self.start)

    def start(self):
        self.job=None
        try:
            root=Path(os.getenv('LOCALAPPDATA') or Path.home()/'.local/share')/'Picalmo'/'Recovery'
            root.mkdir(parents=True,exist_ok=True)
            for folder in sorted(root.glob('session-*'),key=lambda x:x.stat().st_mtime,reverse=True):
                if not folder.is_dir() or folder.is_symlink():continue
                handle=lock(folder)
                if handle is None:continue
                try:
                    path=folder/'state.json'
                    if not path.exists():
                        discard(folder,handle)
                        continue
                    state=json.loads(path.read_text(encoding='utf-8'))
                    stamp=datetime.datetime.fromtimestamp(path.stat().st_mtime).strftime('%Y-%m-%d %H:%M')
                    parts=[]
                    if state['images']:parts.append(tr('画像編集','Editor')+f" ({len(state['images'])})")
                    if 'album' in state:parts.append(tr('アルバム','Album'))
                    if 'slide' in state:parts.append(tr('スライドショウ','Slideshow'))
                    answer=mb.askyesnocancel(tr('作業の復元','Recover work'),stamp+'   '+' / '.join(parts)+'\n\n'+tr(
                        '前回の作業を復元しますか？\n「いいえ」で復元データを削除します。\n「キャンセル」で次回まで残します。',
                        'Recover unsaved work?\nNo deletes this backup. Cancel keeps it for later.'),parent=self.app.root)
                    if answer is None:break
                    if not answer:
                        discard(folder,handle)
                        continue
                    restore(self.app,folder,state)
                    self.folder,self.handle=folder,handle
                    break
                except Exception as error:
                    mb.showwarning('Picalmo',tr('復元できませんでした。データは保持します。','Could not restore. Backup retained.')+'\n'+str(error),parent=self.app.root)
                    break
                finally:
                    if handle is not self.handle:handle.close()
            if not self.folder:
                self.folder=Path(tempfile.mkdtemp(prefix='session-',dir=root))
                self.handle=lock(self.folder)
                if not self.handle:raise OSError('Recovery lock')
            self.journal=Journal(self.folder)
            self.job=self.app.root.after(INTERVAL,self.tick)
        except Exception as error:self.warn(error)

    def warn(self,error):
        if self.warned:return
        self.warned=True
        mb.showwarning('Picalmo',tr('自動保存できません。手動で保存してください。','Autosave failed. Save your work manually.')+'\n'+str(error),parent=self.app.root)

    def tick(self):
        self.job=None
        try:
            if self.pending is not None:
                if not self.pending.done():return
                self.pending.result()
                self.warned=False
            self.pending=self.executor.submit(self.journal.write,*collect(self.app))
        except Exception as error:
            self.pending=None
            self.warn(error)
        finally:self.job=self.app.root.after(INTERVAL,self.tick)

    def close(self):
        if self.job:self.app.root.after_cancel(self.job)
        self.executor.shutdown(wait=True)
        if self.handle:
            try:discard(self.folder,self.handle)
            except OSError:pass
