"""Non-scaling canvas changes and local red-eye correction."""
import tkinter as tk
from tkinter import ttk, messagebox
import numpy as np
from PIL import Image
from language import translate as tr
from region_tools import ToolWindow


def canvas_image(source, size, anchor, color):
    w,h=size
    if not (1<=w<=32768 and 1<=h<=32768 and w*h<=80000000):
        raise ValueError(tr('各辺1～32768 px、合計8000万画素以内で指定してください。',
                            'Use 1–32768 px per side and up to 80 megapixels.'))
    result=Image.new('RGBA',size,color)
    x=(w-source.width)*(anchor%3)//2
    y=(h-source.height)*(anchor//3)//2
    result.paste(source,(x,y))
    return result


def canvas_dialog(editor):
    from image_editor import dialog,swatch
    source=editor.image
    title=tr('キャンバスサイズ変更','Canvas size')
    win=dialog(editor.root,title)
    panel=ttk.Frame(win,padding=14)
    panel.pack()
    def row():
        f=ttk.Frame(panel)
        f.pack(fill='x',pady=5)
        return f
    ttk.Label(row(),text=tr('現在のサイズ','Current size')+f'   {source.width} × {source.height} px').pack()
    sizes=row()
    dims=[]
    for name,value in zip([tr('横幅','Width'),tr('高さ','Height')],source.size):
        ttk.Label(sizes,text=name+' (px)').pack(side='left',padx=4)
        v=tk.StringVar(win,str(value))
        ttk.Entry(sizes,textvariable=v,width=8).pack(side='left')
        dims.append(v)
    ttk.Label(row(),text=tr('元画像の固定位置','Anchor for original image')).pack()
    anchor=tk.IntVar(win,4)
    grid=ttk.Frame(panel)
    grid.pack()
    for n,symbol in enumerate('↖↑↗←●→↙↓↘'):
        tk.Radiobutton(grid,indicatoron=False,selectcolor='#a7e3cd',text=symbol,
                       width=4,variable=anchor,value=n).grid(row=n//3,column=n%3)
    fill=row()
    clear=tk.BooleanVar(win,True)
    ttk.Checkbutton(fill,text=tr('余白を透過','Transparent margins'),variable=clear).pack(side='left',padx=6)
    color=swatch(fill,tr('背景色','Background'),'#ffffff')
    color.trace_add('write',lambda *_:clear.set(False))
    def apply():
        try:
            if not all(v.get().strip().isdecimal() for v in dims):
                raise ValueError(tr('整数を入力してください。','Enter whole numbers.'))
            size=tuple(int(v.get()) for v in dims)
            if min(size)>0 and any(a<b for a,b in zip(size,source.size)):
                if not messagebox.askyesno(title,tr('枠からはみ出す部分を切り取りますか？',
                                                       'Crop pixels outside the new canvas?'),parent=win):return
            editor.commit(canvas_image(source,size,anchor.get(),(0,0,0,0) if clear.get() else color.get()))
            win.destroy()
        except (MemoryError,ValueError,OverflowError) as e:
            messagebox.showerror(title,str(e) or tr('メモリ不足','Insufficient memory'),parent=win)
    buttons=row()
    ttk.Button(buttons,text=tr('決定','Apply'),command=apply,style='Accent.TButton').pack(side='right')
    ttk.Button(buttons,text=tr('閉じる','Close'),command=win.destroy).pack(side='right',padx=6)
    win.bind('<Escape>',lambda _:win.destroy())


def correct_eye(im,box,strength):
    tile=im.crop(box)
    w,h=tile.size
    px=np.array(tile)
    y,x=np.ogrid[:h,:w]
    radius=((x+.5-w/2)/(w/2))**2+((y+.5-h/2)/(h/2))**2
    r,g,b=px[:,:,:3].astype('float32').transpose(2,0,1)
    excess=r-np.maximum(g,b)
    factor=np.clip((excess-12-.16*r)/42,0,1)*np.clip((1-radius)*6,0,1)
    px[:,:,0]=np.rint(r-(r-(g+b)/2)*factor*strength/100)
    return Image.fromarray(px)


class RedEye(ToolWindow):
    def __init__(self,editor):
        self.work=editor.image.copy()
        self.changes=[]
        super().__init__(editor,tr('赤目補正','Red-eye correction'),
            tr('片目ずつ、赤い瞳を囲むようにドラッグします。ホイールで拡大できます。',
               'Drag around each red pupil separately. Use the wheel to zoom.'))
        self.strength=tk.IntVar(self.win,100)
        tk.Scale(self.row,from_=1,to=100,orient='horizontal',variable=self.strength,
                 length=220,label=tr('補正の強さ (%)','Strength (%)')).pack(side='left')
        self.button(tr('取り消す','Undo'),self.undo)
        self.button(tr('決定','Apply'),lambda:self.commit(self.work) if self.changes else self.win.destroy())

    def render(self):
        self.c.delete('all')
        self.photos.clear()
        self.geometry((0,0,*self.work.size))
        self.show_visible(self.work)

    def press(self,event):
        if self.in_image(event):self.start=self.point(event)

    def motion(self,event):
        if self.start:
            self.c.delete('eye')
            self.c.create_oval(*self.canvas_xy(*self.start),*self.canvas_xy(*self.point(event)),
                               outline='#8affdb',width=2,tags='eye')

    def release(self,event):
        if not self.start:return
        x,y=self.start
        self.start=None
        a,b=self.point(event)
        self.c.delete('eye')
        if a==x or b==y:return
        box=min(a,x),min(b,y),max(a,x),max(b,y)
        def apply():
            if abs(a-x)*abs(b-y)>4000000:
                raise ValueError(tr('瞳の周囲だけを囲んでください。','Select only the pupil.'))
            result=correct_eye(self.work,box,self.strength.get())
            self.changes.append((box,self.work.crop(box)))
            self.work.paste(result,box)
            self.render()
        self.safe(apply)

    def undo(self):
        if self.changes:
            box,old=self.changes.pop()
            self.work.paste(old,box)
            self.render()
