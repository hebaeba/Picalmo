"""Native print layout, in millimetres relative to the printable area."""
from language import translate as _tr
from dataclasses import dataclass
import math
from pathlib import Path
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
from PIL import Image, ImageTk, ImageDraw, ImageFont
import image_ops
from size_slider import SizeSlider
from win_printer import Printer
from window_positions import remember, editor_anchor, position_at


@dataclass(eq=False)
class Picture:
    name: str
    preview: Image.Image
    source: object
    aspect: float
    x: float
    y: float
    width: float

    @property
    def height(self):
        return self.width/self.aspect

    def fit_width(self,area):
        return min(area[0],area[1]*self.aspect)

    def place(self,x,y,area):
        def clamp(value,limit):
            return max(min(0,limit),min(max(0,limit),value))
        self.x = clamp(x,area[0]-self.width)
        self.y = clamp(y,area[1]-self.height)

    def paint(self,page,scale,full):
        image = self.preview
        if full:
            image = image_ops.read_image(self.source) if isinstance(self.source,Path) else self.source
        # Render only the intersection with the page, including for oversized photos.
        x,y = round(self.x*scale),round(self.y*scale)
        w,h = max(1,round(self.width*scale)),max(1,round(self.height*scale))
        l,t,r,b = max(0,-x),max(0,-y),min(w,page.width-x),min(h,page.height-y)
        if r<=l or b<=t:
            return
        crop = (l*image.width/w,t*image.height/h,min(image.width,r*image.width/w),min(image.height,b*image.height/h))
        im = image.resize((r-l,b-t),Image.Resampling.LANCZOS,box=crop)
        page.paste(im,(x+l,y+t),im.getchannel('A'))


def scaled_width(value,unit,fit):
    value=float(value)
    width=value*fit/100 if unit=='%' else value
    if not math.isfinite(width) or not .1<=width<=5000:
        raise ValueError(_tr('印刷幅が0.1～5000 mmになる値を指定してください。', 'Enter a print width between 0.1 and 5000 mm.'))
    return width


class PrintWindow:
    def __init__(self,root,image=None,name='',album=None):
        self.printer=Printer(root.winfo_id())
        try:
            if not (self.printer.setup(default=True) or self.printer.setup()):
                self.printer.close()
                return
            self.build(root,image,name,album)
        except Exception:
            self.printer.close()
            if hasattr(self,'win') and self.win.winfo_exists():
                self.win.destroy()
            raise

    def build(self,root,image,name,album):
        self.album=album
        self.pictures=[]
        self.selected=None
        self.page=0
        self.drag=None
        self.win=tk.Toplevel(root)
        self.win.title(_tr('印刷', 'Print'))
        self.win.transient(root)
        self.win.geometry(f'{min(960,root.winfo_screenwidth()-32)}x{min(700,root.winfo_screenheight()-85)}')
        remember(self.win,_tr('印刷', 'Print'),anchor=editor_anchor(root))
        self.win.grab_set()
        self.printer.owner=self.win.winfo_id()
        self.win.bind('<Destroy>',lambda e:self.printer.close() if e.widget is self.win else None,add='+')
        bar=ttk.Frame(self.win,padding=5)
        bar.pack(fill='x')
        def button(parent,text,cmd):
            b=ttk.Button(parent,text=text,command=cmd)
            b.pack(side='left',padx=2)
            return b
        button(bar,_tr('プリンター設定', 'Printer setup'),self.setup)
        self.printer_label=ttk.Label(bar)
        self.printer_label.pack(side='left',padx=5)
        self.print_btn=ttk.Button(bar,text=_tr('印刷', 'Print'),command=self.print_job)
        self.print_btn.pack(side='right')
        self.status=tk.StringVar(self.win)
        ttk.Label(self.win,textvariable=self.status).pack(side='bottom',pady=3)
        body=ttk.Frame(self.win)
        body.pack(fill='both',expand=True)
        side=ttk.Frame(body,padding=5)
        side.pack(side='left',fill='y')
        self.canvas=tk.Canvas(body,bg='#586168',highlightthickness=0)
        self.canvas.pack(side='right',fill='both',expand=True)
        if album is None:
            self.previous_layout=None
            self.typing_start=None
            history=ttk.Frame(side)
            history.pack(fill='x',pady=3)
            self.undo_btn=button(history,_tr('取り消す', 'Undo'),self.undo_layout)
            self.reset_btn=button(history,_tr('元に戻る', 'Revert to original'),self.reset_layout)
            ttk.Button(side,text=_tr('画像を追加（複数可）', 'Add images'),command=self.add_files).pack(fill='x')
            self.list=tk.Listbox(side,width=24,height=10,selectmode=tk.EXTENDED,exportselection=False)
            self.list.pack(fill='both',expand=True)
            self.list.bind('<<ListboxSelect>>',self.choose)
            ttk.Label(side,text=_tr('Ctrlで個別選択、Shiftで範囲選択', 'Ctrl-click for individual images; Shift-click for a range')).pack()
            ttk.Button(side,text=_tr('全選択', 'Select all'),command=self.select_all).pack(fill='x')
            self.list.bind('<Control-a>',lambda e:self.select_all())
            self.batch_button=ttk.Button(side,text=_tr('選択画像のサイズを一括指定', 'Set size for selected images'),command=self.batch_sizes)
            self.batch_button.pack(fill='x')
            ttk.Button(side,text=_tr('用紙から除外', 'Remove from sheet'),command=self.remove).pack(fill='x')
            self.width_label=ttk.Label(side,text=_tr('選択画像の印刷幅', 'Print width of selection'))
            self.width_label.pack(anchor='w',pady=(10,0))
            fields=ttk.Frame(side)
            fields.pack(fill='x')
            self.value=tk.StringVar(self.win)
            self.entry=ttk.Entry(fields,textvariable=self.value,width=10)
            self.entry.pack(side='left')
            self.entry.bind('<FocusOut>',lambda e:setattr(self,'typing_start',None))
            self.unit=tk.StringVar(self.win,'mm')
            unit=ttk.Combobox(fields,textvariable=self.unit,values=('mm','%'),width=4,state='readonly')
            unit.pack(side='left')
            unit.bind('<<ComboboxSelected>>',lambda e:self.sync_value())
            self.slider=SizeSlider(side,self.value,210,minimum=.1,decimals=1)
            self.slider.pack(fill='x',pady=3)
            for event in ('<ButtonPress-1>','<ButtonRelease-1>'):
                self.slider.bind(event,lambda e:setattr(self,'typing_start',None),add='+')
            self.loading=False
            self.valid_width=True
            self.value.trace_add('write',lambda *_:self.resize())
            ttk.Label(side,text=_tr('100%＝写真全体が収まる最大寸法', '100% fits the whole photo'),wraplength=180).pack()
            ttk.Button(side,text=_tr('全体を入れる', 'Fit photo'),command=self.fit).pack(fill='x')
            ttk.Button(side,text=_tr('用紙いっぱい', 'Fill page'),command=self.cover).pack(fill='x')
            self.canvas.bind('<Button-1>',self.press)
            self.canvas.bind('<B1-Motion>',self.motion)
            self.canvas.bind('<ButtonRelease-1>',self.release)
            if image is not None:
                self.add(image,name or _tr('編集中の画像', 'Image being edited'),image)
            self.sync_value()
            self.initial_layout=self.snapshot()
        else:
            button(side,_tr('前のページ', 'Previous page'),lambda:self.turn(-1))
            button(side,_tr('次のページ', 'Next page'),lambda:self.turn(1))
        self.canvas.bind('<Configure>',lambda e:self.draw())
        self.draw()

    def snapshot(self):
        # Keep image references; a layout edit never changes their pixels.
        rows=tuple((p,p.x,p.y,p.width) for p in self.pictures)
        return rows,tuple(self.list.curselection())

    def record(self,before):
        if before[0]!=self.snapshot()[0]:
            self.previous_layout=before

    def restore_layout(self,state):
        rows,indices=state
        self.pictures=[row[0] for row in rows]
        for p,x,y,width in rows:
            p.width=width
            p.place(x,y,self.printer.area)
        self.selected=indices[0] if indices else None
        self.refresh_list()
        for i in indices:
            self.list.selection_set(i)
        self.drag=None
        self.sync_value()
        self.draw()

    def undo_layout(self):
        if self.previous_layout is not None:
            before,self.previous_layout=self.previous_layout,None
            self.restore_layout(before)

    def reset_layout(self):
        before=self.snapshot()
        self.restore_layout(self.initial_layout)
        self.record(before)
        self.draw()

    def add(self,im,name,source):
        area=self.printer.area
        aspect=im.width/im.height
        preview=im.copy()
        preview.thumbnail((960,960))
        width=min(area[0],area[1]*aspect)*(1 if not self.pictures else .5)
        obj=Picture(name,preview,source,aspect,(area[0]-width)/2,(area[1]-width/aspect)/2,width)
        self.pictures.append(obj)
        self.selected=len(self.pictures)-1
        self.refresh_list()
        self.sync_value()

    def add_files(self):
        errors=[]
        before=self.snapshot()
        first=len(self.pictures)
        files = filedialog.askopenfilenames(parent=self.win,title=_tr('印刷する画像を選択', 'Choose images to print'),filetypes=[
                (_tr('画像', 'Image'),'*.png *.jpg *.jpeg *.tif *.tiff *.bmp *.gif *.webp'),(_tr('すべて', 'All files'),'*')])
        for file in files:
            try:
                self.add(image_ops.read_image(file),Path(file).name,Path(file))
            except (ValueError,OSError) as exc:
                errors.append(f'{Path(file).name}：{exc}')
        if len(self.pictures)>first+1:
            self.list.selection_set(first,'end')
            self.choose(None)
        self.record(before)
        self.draw()
        if errors:
            messagebox.showerror(_tr('印刷', 'Print'),'\n'.join(errors),parent=self.win)

    def remove(self):
        if self.selected is not None:
            before=self.snapshot()
            for index in reversed(self.list.curselection()):
                del self.pictures[index]
            self.selected=min(self.selected,len(self.pictures)-1) if self.pictures else None
            self.refresh_list()
            self.sync_value()
            self.record(before)
            self.draw()

    def refresh_list(self):
        self.list.delete(0,'end')
        for p in self.pictures:
            self.list.insert('end',p.name)
        if self.selected is not None:
            self.list.selection_set(self.selected)
            self.list.see(self.selected)

    def choose(self,event):
        indices=self.list.curselection()
        self.selected=indices[0] if indices else None
        self.sync_value()
        self.draw()

    def select_all(self):
        self.list.selection_set(0,'end')
        self.choose(None)
        return 'break'

    def batch_sizes(self):
        indices=self.list.curselection()
        if not indices:
            return
        dialog=tk.Toplevel(self.win)
        anchor=editor_anchor(self.win)
        if anchor is not None:
            position_at(dialog,anchor)
        dialog.title(_tr('印刷サイズの一括指定', 'Batch print size'))
        dialog.transient(self.win)
        dialog.grab_set()
        panel=ttk.Frame(dialog,padding=12)
        panel.pack()
        ttk.Label(panel,text=f"{_tr('選択した ', 'Selected: ')}{len(indices)}{_tr(' 枚の印刷幅', ' images, print width')}").grid(row=0,column=0,columnspan=2)
        unit=tk.StringVar(dialog,self.unit.get())
        first=self.pictures[indices[0]]
        initial=first.width if unit.get()=='mm' else 100*first.width/first.fit_width(self.printer.area)
        value=tk.StringVar(dialog,f'{initial:.4f}'.rstrip('0').rstrip('.'))
        field=ttk.Entry(panel,textvariable=value,width=12)
        field.grid(row=1,column=0,pady=5)
        chooser=ttk.Combobox(panel,textvariable=unit,values=('mm','%'),state='readonly',width=5)
        chooser.grid(row=1,column=1)
        slider=SizeSlider(panel,value,self.slider.upper,minimum=.1,decimals=1)
        slider.grid(row=2,column=0,columnspan=2,sticky='ew')
        ttk.Label(panel,text=_tr('100%＝各写真の全体が印刷可能範囲に収まる最大寸法', '100% fits each entire photo inside the printable area.')).grid(row=3,column=0,columnspan=2)
        before=self.snapshot()
        prior_undo=self.previous_layout
        def preview(*_):
            try:
                self.set_widths(indices,value.get(),unit.get(),before)
            except ValueError:
                return False
            self.sync_value()
            self.draw()
            return True
        def switch_unit(event):
            slider.upper=200 if unit.get()=='%' else self.printer.area[0]
            width=first.width
            value.set(f'{(width if unit.get()=="mm" else 100*width/first.fit_width(self.printer.area)):.4f}')
        def finish():
            dialog.destroy()
            self.win.grab_set()
        def close():
            self.previous_layout=prior_undo
            self.restore_layout(before)
            finish()
        def apply():
            if not preview():
                return messagebox.showwarning(_tr('印刷', 'Print'),_tr('全画像の印刷幅が0.1～5000 mmに収まる数値を指定してください。', 'All print widths must be between 0.1 and 5000 mm.'),parent=dialog)
            self.record(before)
            self.draw()
            finish()
        value.trace_add('write',preview)
        chooser.bind('<<ComboboxSelected>>',switch_unit)
        ttk.Button(panel,text=_tr('適用', 'Apply'),command=apply).grid(row=4,column=0,pady=5)
        ttk.Button(panel,text=_tr('キャンセル', 'Cancel'),command=close).grid(row=4,column=1)
        dialog.protocol('WM_DELETE_WINDOW',close)
        dialog.bind('<Return>',lambda e:apply())
        dialog.bind('<Escape>',lambda e:close())
        field.focus_set()
        field.selection_range(0,'end')

    def sync_value(self):
        self.typing_start=None
        self.loading=True
        multi=len(self.list.curselection())>1
        state='normal' if self.selected is not None else 'disabled'
        self.entry.configure(state=state)
        self.slider.configure(state=state)
        self.slider.upper=200 if self.unit.get()=='%' else max(1,self.printer.area[0])
        self.width_label.configure(text=f"{_tr('選択した', 'Selected: ')}{len(self.list.curselection())}{_tr('枚の印刷幅（先頭の値を表示）', ' images; width shown for the first')}" if multi else _tr('選択画像の印刷幅', 'Print width of selection'))
        text=''
        if self.selected is not None:
            p=self.pictures[self.selected]
            v=p.width if self.unit.get()=='mm' else 100*p.width/p.fit_width(self.printer.area)
            text=f'{v:.2f}'.rstrip('0').rstrip('.')
        self.value.set(text)
        self.loading=False
        self.valid_width=True

    def set_widths(self,indices,value,unit,before):
        area=self.printer.area
        widths=[scaled_width(value,unit,self.pictures[i].fit_width(area)) for i in indices]
        for i,width in zip(indices,widths):
            p,x,y,_=before[0][i]
            p.width=width
            p.place(x,y,area)

    def resize(self):
        if self.loading or self.selected is None:
            return
        if self.typing_start is None:
            self.typing_start=self.snapshot()
        try:
            self.set_widths(self.list.curselection(),self.value.get(),self.unit.get(),self.typing_start)
            self.record(self.typing_start)
            self.valid_width=True
        except ValueError:
            self.valid_width=False
        self.draw()

    def fit(self,cover=False):
        if self.selected is not None:
            before=self.snapshot()
            w,h=self.printer.area
            for index in self.list.curselection():
                p=self.pictures[index]
                p.width=(max if cover else min)(w,h*p.aspect)
                p.x,p.y=(w-p.width)/2,(h-p.height)/2
            self.sync_value()
            self.record(before)
            self.draw()

    def cover(self):
        self.fit(True)

    def setup(self):
        try:
            if self.printer.setup():
                for p in self.pictures:
                    p.place(p.x,p.y,self.printer.area)
                if self.album is None:
                    self.sync_value()
                    self.refresh_list()
                self.page=0
                self.draw()
        except OSError as exc:
            messagebox.showerror(_tr('印刷', 'Print'),str(exc),parent=self.win)

    def point(self,e):
        return ((e.x-self.left)/self.scale,(e.y-self.top)/self.scale)

    def corners(self,p):
        aw,ah=self.printer.area
        for sx in (-1,1):
            for sy in (-1,1):
                x=max(0,p.x) if sx<0 else min(aw,p.x+p.width)
                y=max(0,p.y) if sy<0 else min(ah,p.y+p.height)
                yield self.left+x*self.scale,self.top+y*self.scale,sx,sy

    def press(self,e):
        self.drag=None
        x,y=self.point(e)
        order=list(reversed(range(len(self.pictures))))
        if self.selected is not None:
            order.remove(self.selected)
            order.insert(0,self.selected)
        for i in order:
            p=self.pictures[i]
            cx,cy,sx,sy=min(self.corners(p),key=lambda corner:math.hypot(e.x-corner[0],e.y-corner[1]))
            if abs(cx-e.x)<=6 and abs(cy-e.y)<=6:
                anchor_x=p.x+(p.width if sx<0 else 0)
                anchor_y=p.y+(p.height if sy<0 else 0)
                self.drag=('size',x,y,sx,sy,anchor_x,anchor_y,p.width)
            elif p.x<=x<=p.x+p.width and p.y<=y<=p.y+p.height:
                self.drag=('move',x-p.x,y-p.y)
            else:
                continue
            self.gesture_start=self.snapshot()
            self.selected=i
            self.refresh_list()
            self.sync_value()
            self.draw()
            return

    def motion(self,e):
        if self.drag is None:
            return
        x,y=self.point(e)
        p=self.pictures[self.selected]
        if self.drag[0]=='size':
            _,start_x,start_y,sx,sy,anchor_x,anchor_y,width=self.drag
            slope=1/p.aspect
            delta=((x-start_x)*sx+(y-start_y)*sy*slope)/(1+slope*slope)
            p.width=max(.1,min(5000,width+delta))
            p.place(anchor_x-(p.width if sx<0 else 0),anchor_y-(p.height if sy<0 else 0),self.printer.area)
            self.sync_value()
        else:
            _,offset_x,offset_y=self.drag
            p.place(x-offset_x,y-offset_y,self.printer.area)
        self.draw()

    def release(self,e):
        if self.drag is not None:
            self.motion(e)
            self.drag=None
            self.record(self.gesture_start)
            self.gesture_start=None
            self.draw()

    def turn(self,delta):
        self.page=max(0,min(self.count-1,self.page+delta))
        self.draw()

    def render(self,page,scale,full):
        w,h=self.printer.area
        sheet=Image.new('RGB',(max(1,round(w*scale)),max(1,round(h*scale))),'white')
        if self.album is None:
            for p in self.pictures:
                p.paint(sheet,scale,full)
            self.count=1
        else:
            import album
            import engine
            project=self.album
            items=album.ordered(project)
            margin=min(5,w/10,h/10)
            title_h=min(12,h/5)
            cw=min(w-2*margin,project['thumb_width']*25.4/96)
            ch=min(h-title_h-2*margin,project['thumb_height']*25.4/96)
            cols=max(1,int((w-2*margin+3)//(cw+3)))
            rows=max(1,int((h-title_h-2*margin+3)//(ch+3)))
            capacity=cols*rows
            self.count=max(1,math.ceil(len(items)/capacity))
            font_path=engine.default_font()
            font=ImageFont.truetype(font_path,max(8,round(4*scale))) if font_path else ImageFont.load_default()
            ImageDraw.Draw(sheet).text((sheet.width/2,margin*scale),project['title'],font=font,fill='black',anchor='mt')
            for n,item in enumerate(items[page*capacity:(page+1)*capacity]):
                box=max(1,round(cw*scale)),max(1,round(ch*scale))
                im=album.thumbnail(item['path'],item['kind'],box,item.get('rotation',0))
                x=(w-(cols*cw+(cols-1)*3))/2+(n%cols)*(cw+3)
                y=margin+title_h+(n//cols)*(ch+3)
                sheet.paste(im,(round((x+cw/2)*scale-im.width/2),round((y+ch/2)*scale-im.height/2)),im)
        return sheet

    def draw(self):
        pw,ph=self.printer.paper
        aw,ah=self.printer.area
        self.printer_label.configure(text=f"{self.printer.name}{_tr('\u3000用紙 ', ' · Paper ')}{pw:.1f} × {ph:.1f} mm")
        c=self.canvas
        cw,ch=c.winfo_width(),c.winfo_height()
        if cw<30 or ch<30:
            return
        self.scale=min((cw-16)/pw,(ch-16)/ph)
        ox,oy=(cw-pw*self.scale)/2,(ch-ph*self.scale)/2
        self.left=ox+self.printer.offset[0]*self.scale
        self.top=oy+self.printer.offset[1]*self.scale
        c.delete('all')
        c.create_rectangle(ox,oy,ox+pw*self.scale,oy+ph*self.scale,fill='#eeeeee')
        try:
            self.photo=ImageTk.PhotoImage(self.render(self.page,self.scale,False),master=self.win)
        except (OSError,ValueError,RuntimeError) as exc:
            self.print_btn.configure(state='disabled')
            self.status.set(str(exc))
            return
        c.create_image(self.left,self.top,anchor='nw',image=self.photo)
        if self.selected is not None:
            p=self.pictures[self.selected]
            c.create_rectangle(self.left+max(0,p.x)*self.scale,self.top+max(0,p.y)*self.scale,
                               self.left+min(aw,p.x+p.width)*self.scale,self.top+min(ah,p.y+p.height)*self.scale,
                               outline='#008ca1',width=2)
            for x,y,_,_ in self.corners(p):
                c.create_rectangle(x-4,y-4,x+4,y+4,outline='#006d81',fill='white')
        if self.album is None:
            self.undo_btn.configure(state='normal' if self.previous_layout is not None else 'disabled')
            self.reset_btn.configure(state='normal' if self.snapshot()[0]!=self.initial_layout[0] else 'disabled')
            self.batch_button.configure(state='normal' if self.list.curselection() else 'disabled')
        ready=self.album is not None or bool(self.pictures) and self.valid_width
        self.print_btn.configure(state='normal' if ready else 'disabled')
        self.status.set(f"{self.page + 1} / {self.count}{_tr(' ページ', ' pages')}" if self.album else
                        _tr('四隅の白い点をドラッグして拡大・縮小、画像の内側をドラッグして移動します。', 'Drag a white corner to resize or drag inside the image to move.'))

    def print_job(self):
        try:
            scale=min(300/25.4,5000/max(self.printer.area))
            self.printer.print_pages(self.album['title'] if self.album else 'Picalmo',
                                     (self.render(i,scale,True) for i in range(self.count)))
            self.status.set(_tr('プリンターに送りました。', 'Sent to printer.'))
        except (OSError,RuntimeError,ValueError) as exc:
            messagebox.showerror(_tr('印刷', 'Print'),str(exc),parent=self.win)
