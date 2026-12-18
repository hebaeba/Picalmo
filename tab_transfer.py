"""Transfer photo sources between workspaces without altering the source document."""
from pathlib import Path
import tempfile
import tkinter as tk
from tkinter import ttk, filedialog, messagebox as mb
from PIL import Image, ImageOps
import album as A
import engine as E
from language import translate as tr


def menu(parent, commands):
    button = ttk.Menubutton(parent,text=tr('他のタブへ','Send to'))
    popup = tk.Menu(button,tearoff=False)
    for label,command in commands:
        popup.add_command(label=label,command=command)
    button.configure(menu=popup)
    button.pack(side='left',padx=3)
    return button


def transformed(item):
    return any(item.get(k) for k in ('rotation','mirror','crop','pixels','card'))


def pixels(item):
    if item.get('card'):
        return E.load_photo(item).convert('RGBA')
    if 'pixels' in item:
        return item['pixels']
    image = A.image_full(item['path'])
    if item.get('crop'):
        image = image.crop(item['crop'])
    if item.get('rotation'):
        image = image.rotate(-item['rotation'],expand=True)
    return ImageOps.mirror(image) if item.get('mirror') else image


def paths(root,items):
    """Persist only unsaved or transformed pixels. Project paths must survive exit."""
    folder = None
    created = []
    result = []
    try:
        for i,item in enumerate(items,1):
            if not transformed(item):
                path = Path(item['path'])
                if not path.is_file():
                    raise FileNotFoundError(str(path))
            else:
                if folder is None:
                    parent = filedialog.askdirectory(parent=root,title=tr(
                        '編集結果のPNGコピーを保存する場所（専用フォルダーを作成）',
                        'Choose where to keep PNG copies in a new folder'))
                    if not parent:
                        return []
                    folder = Path(tempfile.mkdtemp(prefix='Picalmo-',dir=parent))
                stem = Path(item.get('path') or 'image').stem
                path = folder / f'{i:04d}-{stem}.png'
                created.append(path)
                pixels(item).save(path,format='PNG')
            result.append(str(path))
    except Exception:
        for p in created:
            p.unlink(missing_ok=True)
        if folder:
            folder.rmdir()
        raise
    return result


def transfer(app,source,target,new_slides,selected=False):
    root = app.root
    album = app.album_window
    title = tr('他のタブへ','Send to')
    try:
        if not app.guard() or not album.guard():
            return
        if target=='slide' and app.slide_settings is not None:
            app.tabs.select(app.slide_page)
            mb.showinfo(title,tr('開いている設定を完了してから、もう一度追加してください。',
                                 'Finish the open settings before adding photos.'),parent=root)
            return
        if source=='editor':
            editor=app.image_editor
            if editor.image is None:
                return
            if editor.wheel_percent!=100 or editor.mode:
                mb.showinfo(title,tr('作業中の編集やサイズ変更を確定するか、取り消してから追加してください。',
                                     'Apply or cancel pending edits and resizing first.'),parent=root)
                return
            item={'path':editor.path}
            if editor.dirty or not editor.path or not Path(editor.path).is_file():
                item['pixels']=editor.image
            items=[item]
        elif source=='album':
            items=[album.view[i] for i in sorted(map(int,album.tree.selection()))] if selected else album.view
        elif target=='editor':
            photo=app.current_photo()[1]
            items=[photo] if photo else []
        else:
            items=[p for scene in app.p['scenes'] for p in scene['photos']]
        photos=[i for i in items if i.get('kind')!='video']
        if not photos:
            mb.showinfo(title,tr('対象の写真がありません。','No photos to transfer.'),parent=root)
            return
        if len(photos)!=len(items) and not mb.askyesno(title,tr('動画を除き、写真だけを送りますか？',
                                                               'Skip videos and send only photos?'),parent=root):
            return
        app.stop()
        if target=='editor':
            if len(photos)>=10 and not mb.askyesno(title,tr('同時に多数の画像を処理すると速度が遅くなります。続けますか？',
                                                           'Opening many photos may slow down editing. Continue?'),parent=root):
                return
            app.tabs.select(app.image_page)
            for item in photos:
                if item.get('card'):
                    size=item['w'],item['h']
                else:
                    with Image.open(item['path']) as im:size=im.size
                if not app.documents.capacity(size):return
                app.documents.show_image(pixels(item),None if transformed(item) else Path(item['path']))
            return
        if target=='album' and album.view and source=='slide':
            if not mb.askyesno(title,tr('現在のアルバムの末尾に手動順で追加しますか？',
                                        'Append to the current album in manual order?'),parent=root):
                return
        if target=='slide' and app.p['scenes'] and source=='album':
            if not mb.askyesno(title,tr('現在のスライドショウの末尾に追加しますか？',
                                        'Append to the current slideshow?'),parent=root):
                return
        files=paths(root,photos)
        if not files:
            return
        if target=='album':
            entries=[A.inspect(path) for path in files]
            if source=='slide':
                album.p['items']=list(album.view)
                album.p['sort']=A.SORTS[0]
                album.sort.set(A.SORTS[0])
            album.p['items'].extend(entries)
            album.refresh()
            first=next(i for i,x in enumerate(album.view) if x is entries[0])
            album.tree.selection_set(str(first))
            album.tree.see(str(first))
            app.tabs.select(app.album_page)
        else:
            entries=[E.photo(path) for path in files]
            app.tabs.select(app.slide_page)
            if not E.time_ready(app.p):
                new_slides(app,entries)
                return
            append_slides(app,entries)
    except (ValueError,OSError,RuntimeError,MemoryError) as error:
        mb.showerror(title,str(error),parent=root)


def append_slides(app,entries):
    scenes=[app.new_scene([item]) for item in entries]
    app.selected=len(app.p['scenes'])
    app.p['scenes'].extend(scenes)
    app.refresh(jump=True)
