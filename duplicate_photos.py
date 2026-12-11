"""Review visually matching still photos before numbering the originals."""
from language import translate as _tr
import math
import os
import tkinter as tk
from dataclasses import dataclass
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

import numpy as np
from PIL import Image, ImageOps, ImageTk

from window_positions import editor_anchor, remember


@dataclass(eq=False)
class Photo:
    path: Path
    stamp: tuple
    size: tuple
    thumbnail: Image.Image
    signature: np.ndarray


def stamp(path):
    st = path.stat()
    return st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns


def file_contents(image):
    count = getattr(image, 'n_frames', 1)
    if image.format == 'MPO' and count > 1:
        # Camera JPEGs can embed large display thumbnails in an MP Index.
        # A separately photographed view (e.g. stereo) is still a real frame.
        entries = getattr(image, 'mpinfo', {}).get(0xB002, [])
        types = [entry.get('Attribute', {}).get('MPType', '') for entry in entries]
        if (len(types) == count and not types[0].startswith('Large Thumbnail')
                and all(kind.startswith('Large Thumbnail') for kind in types[1:])):
            return None
    if count > 1:
        unit = _tr('ページ', ' pages') if image.format == 'TIFF' else _tr('枚', ' frames')
        return count, unit
    return None


def inspect_photo(path):
    version = stamp(path)
    with Image.open(path) as raw:
        contents = file_contents(raw)
        if contents:
            count, unit = contents
            raise ValueError(f"{_tr('この', 'This ')}{raw.format}{_tr('ファイルには', ' file contains ')}{count}{unit}{_tr('の画像が入っています。照合の対象は1ファイルに画像1枚のものです。', '. Comparison requires one main image per file.')}")
        image = ImageOps.exif_transpose(raw)
        size = image.size
        image.thumbnail((160, 112), Image.Resampling.LANCZOS)
        image = image.convert('RGBA')
    # Premultiplied channels ignore invisible RGB and retain differences in alpha.
    sample = image.convert('RGBa').resize((32, 32), Image.Resampling.BILINEAR)
    if stamp(path) != version:
        raise ValueError(_tr('読み込み中にファイルが変更されました', 'The file changed while it was being read'))
    return Photo(path, version, size, image, np.asarray(sample, dtype=np.float32))


def matches(a, b):
    ratio = (a.size[0] / a.size[1]) / (b.size[0] / b.size[1])
    if abs(math.log(ratio)) > .045:
        return False
    delta = a.signature - b.signature
    return float(np.sqrt(np.mean(delta[:, :, :3]**2))) <= 9 and float(np.abs(delta[:, :, 3]).mean()) <= 4


def groups_for(photos):
    groups = []
    for photo in photos:
        for group in groups:
            if all(matches(photo, other) for other in group):
                group.append(photo)
                break
        else:
            groups.append([photo])
    return [group for group in groups if len(group) >= 2]


def numbered_path(photo, number):
    return photo.path.with_name(f'{photo.path.stem}_{number:02d}{photo.path.suffix}')


def move_new(src, dst):
    if os.name == 'nt':
        os.rename(src, dst)  # Windows fails if the destination exists.
    else:
        os.link(src, dst)
        try:
            src.unlink()
        except OSError:
            dst.unlink()
            raise


def rename_photos(plan):
    for photo, dst in plan:
        if stamp(photo.path) != photo.stamp:
            raise ValueError(f"{_tr('確認後に変更されています。画像を選び直してください。\n', 'Changed after comparison. Select the images again.\n')}{photo.path}")
        if os.path.lexists(dst):
            raise ValueError(f"{_tr('同じ名前のファイルがあります。\n', 'A file with the same name exists.\n')}{dst}")
    moved = []
    try:
        for photo, dst in plan:
            move_new(photo.path, dst)
            moved.append((photo, dst))
    except OSError as exc:
        remaining = []
        for photo, dst in reversed(moved):
            try:
                move_new(dst, photo.path)
            except OSError:
                remaining.append(str(dst))
        if remaining:
            raise OSError(_tr('元の名前に戻せなかったファイルがあります。\n', 'Could not restore some original filenames.\n')+'\n'.join(remaining)) from exc
        raise


def show_skipped_photo(parent, path, reason):
    preview = tk.Toplevel(parent)
    preview.title(_tr('照合できなかった画像', 'Images not compared'))
    preview.transient(parent)
    panel = ttk.Frame(preview, padding=12)
    panel.pack(fill='both', expand=True)
    ttk.Label(panel, text=path.name, wraplength=380).pack(anchor='w')
    caption = ''
    try:
        with Image.open(path) as raw:
            contents = file_contents(raw)
            if contents:
                count, unit = contents
                caption = _tr(f'このファイルの{count}{unit}のうち、1{unit}目を表示しています。',
                              f'Showing the first of {count}{unit} in this file.')
            raw.seek(0)
            raw.thumbnail((240, 240), Image.Resampling.LANCZOS)
            image = ImageOps.exif_transpose(raw).convert('RGBA')
            image.thumbnail((240, 180), Image.Resampling.LANCZOS)
        thumb = ImageTk.PhotoImage(image, master=preview)
        picture = ttk.Label(panel, image=thumb)
        picture.image = thumb
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
        picture = ttk.Label(panel, text=_tr('このファイルのサムネイルを表示できません。', 'Thumbnail unavailable.'))
    picture.pack(pady=10)
    if caption and getattr(picture, "image", None):
        ttk.Label(panel, text=caption).pack(anchor="w")
    ttk.Label(panel, text=f"{_tr('照合できなかった理由：', 'Reason: ')}{reason}", wraplength=380).pack(anchor='w')

    def close():
        preview.destroy()
        if parent.winfo_viewable():
            parent.grab_set()
            parent.focus_set()
    button = ttk.Button(panel, text=_tr('閉じる', 'Close'), command=close)
    button.pack(anchor='e', pady=(8, 0))
    preview.protocol('WM_DELETE_WINDOW', close)
    preview.bind('<Escape>', lambda event:close())
    preview.grab_set()
    button.focus_set()


def open_duplicates(editor):
    files = filedialog.askopenfilenames(parent=editor.root, title=_tr('照合する写真を複数選択', 'Select photos to compare'),
        filetypes=[(_tr('画像', 'Image'),'*.jpg *.jpeg *.png *.bmp *.webp *.tif *.tiff *.gif'),(_tr('すべて', 'All files'),'*')])
    if not files:
        return
    paths = sorted(set(map(Path, files)), key=lambda p:str(p).casefold())
    if len(paths)<2:
        messagebox.showinfo(_tr('同一画像の抽出', 'Find matching images'),_tr('2枚以上の画像を選んでください。', 'Select at least two images.'),parent=editor.root)
        return
    win = tk.Toplevel(editor.root)
    win.title(_tr('同一画像の抽出', 'Find matching images'))
    win.transient(editor.root)
    win.geometry(f'{min(830,win.winfo_screenwidth()-40)}x{min(600,win.winfo_screenheight()-90)}')
    remember(win,_tr('同一画像の抽出', 'Find matching images'),anchor=editor_anchor(editor.root))
    win.grab_set()
    status = tk.StringVar(win)
    ttk.Label(win,textvariable=status,padding=6).pack(fill='x')
    bottom = ttk.Frame(win,padding=6)
    bottom.pack(side='bottom',fill='x')
    ttk.Button(bottom,text=_tr('閉じる', 'Close'),command=win.destroy).pack(side='right')
    body = ttk.Frame(win)
    body.pack(fill='both',expand=True)
    canvas = tk.Canvas(body,highlightthickness=0)
    scrollbar = ttk.Scrollbar(body,orient='vertical',command=canvas.yview)
    scrollbar.pack(side='right',fill='y')
    canvas.configure(yscrollcommand=scrollbar.set)
    canvas.pack(fill='both',expand=True)
    grid = ttk.Frame(canvas)
    canvas.create_window(0,0,window=grid,anchor='nw')
    grid.bind('<Configure>',lambda e:canvas.configure(scrollregion=canvas.bbox('all')))
    win.bind('<MouseWheel>',lambda e:canvas.yview_scroll(-1 if e.delta>0 else 1,'units'))
    photos, skipped, choices = [], [], []
    def apply():
        plan = []
        for number, group in enumerate(choices,1):
            selected = [photo for photo, checked in group if checked.get()]
            if len(selected)>=2:
                plan.extend((photo,numbered_path(photo,number)) for photo in selected)
        if not plan:
            return messagebox.showinfo(_tr('同一画像の抽出', 'Find matching images'),_tr('同じ組で2枚以上にチェックしてください。', 'Select at least two images in the same group.'),parent=win)
        if not messagebox.askyesno(_tr('番号を付ける', 'Number files'),f"{len(plan)}{_tr('枚の元ファイル名を変更しますか？', ' original files will be renamed. Continue?')}",parent=win):
            return
        try:
            rename_photos(plan)
        except (OSError,ValueError) as exc:
            return messagebox.showerror(_tr('同一画像の抽出', 'Find matching images'),str(exc),parent=win)
        for photo,dst in plan:
            if editor.path == photo.path:
                editor.path = dst
                editor.display()
        messagebox.showinfo(_tr('同一画像の抽出', 'Find matching images'),f"{len(plan)}{_tr('枚のファイル名に組番号を付けました。', ' filenames updated with group numbers.')}",parent=win)
        win.destroy()

    def review():
        groups = groups_for(photos)
        count = sum(map(len,groups))
        status.set(f"{_tr('選択 ', 'Selected: ')}{len(paths)}{_tr('件\u3000照合済み ', ' · Compared: ')}{len(photos)}{_tr('件\u3000照合対象外・読込不可 ', ' · Skipped or unreadable: ')}{len(skipped)}{_tr('件\u3000候補 ', ' · Candidates: ')}{len(groups)}{_tr('組・', ' groups / ')}{count}{_tr('枚', ' photos')}")
        for number, group in enumerate(groups,1):
            frame = ttk.LabelFrame(grid,text=f"{_tr('組 ', 'Group ')}{number:02d}  （{len(group)}{_tr('枚）', ' images)')}",padding=4)
            frame.pack(anchor='w',fill='x',pady=2)
            row = []
            choices.append(row)
            cols = max(1,min(4,(canvas.winfo_width()-20)//182))
            for i, photo in enumerate(group):
                checked = tk.BooleanVar(win,True)
                row.append((photo,checked))
                thumb = ImageTk.PhotoImage(photo.thumbnail,master=win)
                card = ttk.Frame(frame,width=176)
                card.grid(row=i//cols,column=i%cols,sticky='nw',padx=2)
                check = ttk.Checkbutton(card,image=thumb,variable=checked)
                check.image = thumb
                check.pack(anchor='w')
                ttk.Label(card,text=f'{photo.path.name}\n→ {numbered_path(photo,number).name}',wraplength=168).pack(anchor='w')
        if groups:
            ttk.Button(bottom,text=_tr('番号を付ける', 'Number files'),command=apply).pack(side='right',padx=5)
        if skipped:
            frame = ttk.LabelFrame(grid, text=_tr('照合できなかった画像', 'Images not compared'), padding=6)
            frame.pack(anchor='w', fill='x', pady=4)
            ttk.Label(frame, text=_tr('ファイル名をクリックすると縮小画像を表示します。', 'Click a filename to see its thumbnail.')).pack(anchor='w')
            for path, reason in skipped:
                row = ttk.Frame(frame)
                row.pack(anchor='w', pady=2)
                ttk.Button(row, text=path.name,
                           command=lambda p=path,r=reason:show_skipped_photo(win,p,r)).pack(side='left')
                ttk.Label(row, text=reason, wraplength=320).pack(side='left', padx=5)
    pending = None
    def scan(i=0):
        nonlocal pending
        pending = None
        if i==len(paths):
            review()
            return
        status.set(f"{_tr('画像を照合中\u3000', 'Comparing images: ')}{i + 1} / {len(paths)}{_tr(' 枚', ' images')}")
        try:
            photos.append(inspect_photo(paths[i]))
        except (OSError,ValueError,SyntaxError,Image.DecompressionBombError) as exc:
            skipped.append((paths[i],str(exc)))
        pending = win.after(1,lambda:scan(i+1))
    def stop(event):
        if event.widget is win and pending is not None:
            win.after_cancel(pending)
    win.bind('<Destroy>',stop,add='+')
    pending = win.after_idle(scan)
