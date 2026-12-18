"""Photo replacement, cover rendering and optional compression of exported copies."""
import io
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont, ImageTk, ImageOps
import album
import engine
from language import translate as tr
from window_positions import remember


def selected(ui):
    rows=ui.tree.selection()
    if len(rows)!=1 or ui.view[int(rows[0])]['kind']!='image':
        raise ValueError(tr('写真を１枚選択してください。','Select one photo.'))
    return int(rows[0])


def replace_photo(ui):
    k=selected(ui)
    path=filedialog.askopenfilename(parent=ui.w,filetypes=[(tr('写真','Photos'),' '.join('*'+x for x in sorted(album.IMAGE_EXT)))])
    if not path:return
    item=album.inspect(path)
    album.thumbnail(path,'image',(128,92))
    old=ui.view[k]
    items=list(ui.view)
    items[k]={**old,**item,'rotation':0,'mirror':False}
    ui.p.update(items=items,sort=album.SORTS[0])
    ui.sort.set(album.SORTS[0])
    ui.thumbnails.clear()
    ui.refresh(k)


def cover_photo(item):
    return album.thumbnail(item['path'],'image',(1100,1250),item.get('rotation',0),item.get('mirror',False))


def cover_page(photo,title,subtitle,bg):
    page=Image.new('RGB',(1240,1754),bg)
    page.paste(photo,((1240-photo.width)//2,710-photo.height//2),photo)
    draw=ImageDraw.Draw(page)
    font_path=engine.default_font()
    for line,y,px in [(title,1440,72),(subtitle,1550,38)]:
        if not line:continue
        while True:
            f=ImageFont.truetype(font_path,px) if font_path else ImageFont.load_default(size=px)
            if draw.textlength(line,font=f)<=1110 or px<=10:break
            px-=2
        color='#202a31' if page.convert('L').getpixel((0,0))>150 else 'white'
        draw.text((620,y),line,font=f,anchor='mm',fill=color)
    return page


def get_cover(project):
    for item in project['items']:
        if item.get('cover') and item['kind']=='image':
            return cover_page(cover_photo(item),project['title'],project.get('subtitle',''),project.get('cover_bg','#153b43'))


def popup(ui,title):
    w=tk.Toplevel(ui.w)
    w.title(title)
    w.transient(ui.app.root)
    w.grab_set()
    w.bind('<Escape>',lambda _:w.destroy())
    remember(w,title)
    f=ttk.Frame(w,padding=12)
    f.pack()
    return w,f


def edit_cover(ui):
    from image_editor import swatch
    k=selected(ui)
    photo=cover_photo(ui.view[k])
    w,f=popup(ui,tr('表紙の作成','Create cover'))
    preview=ttk.Label(f)
    preview.pack()
    title=tk.StringVar(w,ui.title.get())
    subtitle=tk.StringVar(w,ui.p.get('subtitle',''))
    for label,v in [(tr('題名','Title'),title),(tr('副題・日付など','Subtitle or date'),subtitle)]:
        ttk.Label(f,text=label).pack(anchor='w')
        ttk.Entry(f,textvariable=v,width=42).pack(fill='x')
    row=ttk.Frame(f)
    row.pack(pady=6)
    color=swatch(row,tr('背景色','Background'),ui.p.get('cover_bg','#153b43'))
    def update(*_):
        im=cover_page(photo,title.get()[:100],subtitle.get()[:100],color.get())
        im.thumbnail((255,360))
        preview.photo=ImageTk.PhotoImage(im,master=w)
        preview.configure(image=preview.photo)
    for v in (title,subtitle,color):v.trace_add('write',update)
    update()
    def save():
        if not title.get().strip() or max(len(title.get()),len(subtitle.get()))>100:
            return messagebox.showerror('Picalmo',tr('題名を入力し、各欄を100文字以内にしてください。','Enter a title and use up to 100 characters per field.'),parent=w)
        for i in ui.view:i.pop('cover',None)
        ui.view[k]['cover']=True
        ui.title.set(title.get().strip())
        ui.p.update(title=ui.title.get(),subtitle=subtitle.get().strip(),cover_bg=color.get())
        ui.refresh(k)
        w.destroy()
    ttk.Button(row,text=tr('決定','Apply'),command=save,style='Accent.TButton').pack(side='right',padx=6)


def clear_cover(ui):
    for i in ui.view:i.pop('cover',None)
    ui.refresh()


def export_photo(src,folder,prefix,options):
    """Return the path of a smaller still image, or None to copy the source."""
    if not options:return None
    limit=int(options['limit'])
    level=int(options['level'])
    if not 0<=limit<=32768 or not 1<=level<=99:
        raise ValueError(tr('一括圧縮の設定を確認してください。','Check compression settings.'))
    with Image.open(src) as im:
        if getattr(im,'is_animated',False) or getattr(im,'n_frames',1)>1:return None
        image=ImageOps.exif_transpose(im).convert('RGBA')
    resize=limit and max(image.size)>limit
    if resize:image.thumbnail((limit,limit),Image.Resampling.LANCZOS)
    data=io.BytesIO()
    if image.getchannel('A').getextrema()[0]<255:
        ext='.png'
        image.save(data,'PNG',optimize=True)
    else:
        ext='.jpg'
        image.convert('RGB').save(data,'JPEG',quality=100-level,optimize=True)
    if not resize and data.tell()>=src.stat().st_size:return None
    target=folder/(prefix+ext)
    target.write_bytes(data.getbuffer())
    return target


def compression(ui):
    opt=ui.p.get('compression') or {}
    w,f=popup(ui,tr('写真の一括圧縮','Compress photos'))
    enabled=tk.BooleanVar(w,True)
    ttk.Checkbutton(f,text=tr('アルバム作成時に写真のコピーを一括圧縮','Compress photo copies when creating the album'),variable=enabled).pack(anchor='w')
    level=tk.IntVar(w,opt.get('level',15))
    tk.Scale(f,variable=level,from_=1,to=99,orient='horizontal',length=330,
             label=tr('JPEG 圧縮率（左が高画質）','JPEG compression (left = high quality)')).pack(fill='x',pady=8)
    limit=tk.StringVar(w,str(opt.get('limit',1920)))
    ttk.Label(f,text=tr('長辺の上限（px、0 は元のサイズ）','Maximum long edge (px, 0 keeps dimensions)')).pack(anchor='w')
    ttk.Combobox(f,values=(0,1280,1920,2560,3840),textvariable=limit).pack(anchor='w')
    ttk.Label(f,text=tr('元ファイルは変更しません。透過はPNGで保持し、動画・複数コマ画像はそのままコピーします。','Source files stay intact. Transparency uses PNG. Videos and multi-frame files are copied unchanged.'),wraplength=335).pack(pady=10)
    def apply():
        if enabled.get() and (not limit.get().isdecimal() or len(limit.get())>5 or int(limit.get())>32768):
            return messagebox.showerror('Picalmo',tr('0～32768で指定してください。','Enter 0–32768.'),parent=w)
        ui.p['compression']=dict(limit=int(limit.get()),level=level.get()) if enabled.get() else None
        mark_compression(ui)
        ui.status.set(tr('一括圧縮：有効','Compression on') if enabled.get() else tr('一括圧縮：無効','Compression off'))
        w.destroy()
    ttk.Button(f,text=tr('決定','Apply'),command=apply,style='Accent.TButton').pack(anchor='e')


def install(ui,parent):
    b=ttk.Menubutton(parent,style='Flat.TMenubutton',text=tr('写真・表紙','Photos / Cover'))
    menu=tk.Menu(b,tearoff=False)
    def run(fn):
        if not ui.guard():return
        try:fn(ui)
        except Exception as e:messagebox.showerror('Picalmo',str(e),parent=ui.w)
    for name,fn in [(tr('写真の差し換え','Replace photo'),replace_photo),
                    (tr('表紙の作成','Create cover'),edit_cover),
                    (tr('表紙を解除','Remove cover'),clear_cover),
                    (tr('写真の一括圧縮','Compress photos'),compression)]:
        menu.add_command(label=name,command=lambda f=fn:run(f))
    b.configure(menu=menu)
    b.pack(side='left',padx=3)
    ui.photo_menu=b
    ui.buttons.append(b)


def mark_compression(ui):
    label=tr('写真・表紙','Photos / Cover')
    if ui.p.get('compression'):
        label+=tr('（圧縮あり）',' (compressed)')
    ui.photo_menu.configure(text=label)
    ui.summary()
