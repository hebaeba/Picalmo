"""Multiple image-anchored captions, with scrollable strip preview."""
from language import translate as _tr
import copy
import tkinter as tk
from font_picker import FontPicker
from tkinter import ttk, messagebox as mb, colorchooser
from PIL import Image, ImageTk
import engine as E

class ExtraCaptionDialog:
    def __init__(self, app, group, photo_index, helpers):
        modal, var, field, button, num, integer = helpers
        self.app=app;self.scene=app.current();self.group=group;self.photo_index=photo_index;self.index=None
        self.target=self.scene if group else self.scene['photos'][photo_index]
        self.key='group_captions' if group else 'extra_captions'
        self.items=copy.deepcopy(self.target.get(self.key,[]));self.loading=False;self.pending=None;self.drag=None;self.bg_key=None;self.layers={};self.shapes={}
        self.w=w=modal(app.root,_tr('グループ字幕 — 写真の境界をまたぐ', 'Group captions across photos') if group else _tr('写真の追加字幕 — 複数の字幕', 'Additional photo captions'));w.geometry('1050x700');w.minsize(850,600)
        self.w.protocol('WM_DELETE_WINDOW',self.close)
        p=app.p;s=copy.deepcopy(self.scene)
        if group:
            s['group_captions']=[]
            self.base=Image.fromarray(E.build_scene(s,p)).copy()
        else:
            a=s['photos'][photo_index];self.base=E.load_photo(a)
            if s['mode']!=E.MODES[1]:self.base=self.base.resize(E.sheet_photo_size(s,p,photo_index),Image.Resampling.LANCZOS)
            E.caption(self.base,a,self.caption_scale(s,p,self.base.size))
        self.scale=self.caption_scale(s,p,self.base.size)
        l=ttk.Frame(w,padding=8);l.pack(side='left',fill='both',expand=True)
        r=ttk.Frame(w,padding=8);r.pack(side='right',fill='y')
        ttk.Label(l,text=_tr('字幕を直接つかんでドラッグ。複数の字幕を自由に配置し、最後に全字幕を確定。空白クリックでは字幕は移動しません。', 'Drag captions to position them. Apply all captions when finished.'),wraplength=650).pack(anchor='w')
        top=ttk.Frame(l);top.pack(fill='x',pady=4)
        self.zoom=var('100%' if group and s['mode']==E.MODES[0] and not E.stationary(s) else _tr('全体表示', 'Fit'))
        ttk.Label(top,text=_tr('表示倍率', 'Zoom level')).pack(side='left');z=ttk.Combobox(top,textvariable=self.zoom,values=[_tr('全体表示', 'Fit'),'25%','50%','100%','150%','200%'],state='readonly',width=12);z.pack(side='left',padx=3)
        z.bind('<<ComboboxSelected>>',lambda _:self.schedule(True))
        self.boundaries=[];self.photo_ranges=[]
        self.vertical = s['mode']==E.MODES[0] and E.vertical(s)
        self.coord = 'cy' if self.vertical else 'cx'
        self.length = self.base.height if self.vertical else self.base.width
        if group and s['mode']==E.MODES[0] and not E.stationary(s):
            _,_,widths=E.dimensions(s,p);pos=0
            for i,ww in enumerate(widths):
                self.photo_ranges.append((pos,pos+ww));pos+=ww
                if i<len(widths)-1:self.boundaries.append(pos+p['gap']/2);pos+=p['gap']
        if self.boundaries:
            self.boundary=var(str(min((photo_index or 0)+1,len(self.boundaries))))
            ttk.Label(top,text=_tr('写真境界（上から）','Photo boundary (from top)') if self.vertical else _tr('写真境界（左から）', 'Photo boundary (from left)')).pack(side='left',padx=(8,0));ttk.Combobox(top,textvariable=self.boundary,values=[str(i+1) for i in range(len(self.boundaries))],state='readonly',width=4).pack(side='left')
            button(top,_tr('選択字幕を境界へ移動', 'Move caption to boundary'),self.at_boundary).pack(side='left',padx=3)
        if self.photo_ranges:
            rangebox=ttk.LabelFrame(l,text=_tr('写真の範囲を指定して字幕を配置', 'Place caption across a photo range'),padding=4);rangebox.pack(fill='x',pady=(0,4))
            rr=ttk.Frame(rangebox);rr.pack(fill='x')
            first=min((photo_index or 0)+1,len(self.photo_ranges));self.range_start=var(first);self.range_end=var(first)
            choices=[str(i+1) for i in range(len(self.photo_ranges))]
            ttk.Label(rr,text=_tr('開始写真', 'First photo')).pack(side='left');a=ttk.Combobox(rr,textvariable=self.range_start,values=choices,state='readonly',width=4);a.pack(side='left',padx=3)
            ttk.Label(rr,text=_tr('終了写真', 'Last photo')).pack(side='left');b=ttk.Combobox(rr,textvariable=self.range_end,values=choices,state='readonly',width=4);b.pack(side='left',padx=3)
            a.bind('<<ComboboxSelected>>',lambda _:self.range_start_changed())
            rr=ttk.Frame(rangebox);rr.pack(fill='x',pady=(3,0))
            button(rr,_tr('指定範囲に新しい字幕を追加', 'Add caption to range'),self.add_at_range).pack(side='left',padx=(0,3))
            button(rr,_tr('選択字幕を指定範囲へ移動', 'Move selected caption to range'),self.move_to_range).pack(side='left')
            ttk.Label(rangebox,text=_tr('追加 → 右欄に文章を入力。次の範囲を選び、再び追加。', 'Choose Add, enter text on the right, then select the next range.'),wraplength=570).pack(anchor='w',pady=(3,0))
        cf=ttk.Frame(l);cf.pack(fill='both',expand=True);cf.rowconfigure(0,weight=1);cf.columnconfigure(0,weight=1)
        self.canvas=c=tk.Canvas(cf,bg='#1a222a',highlightthickness=0);c.grid(row=0,column=0,sticky='nsew');sx=ttk.Scrollbar(cf,orient='horizontal',command=c.xview);sx.grid(row=1,column=0,sticky='ew');sy=ttk.Scrollbar(cf,orient='vertical',command=c.yview);sy.grid(row=0,column=1,sticky='ns');c.configure(xscrollcommand=sx.set,yscrollcommand=sy.set)
        c.bind('<Configure>',lambda _:self.schedule());c.bind('<Button-1>',self.click);c.bind('<B1-Motion>',self.drag_motion);c.bind('<ButtonRelease-1>',self.drag_end);c.bind('<Shift-MouseWheel>',lambda e:c.xview_scroll(-1 if e.delta>0 else 1,'units'))
        ttk.Label(l,text=_tr('字幕一覧（選択して編集）', 'Captions (select to edit)')).pack(anchor='w',pady=(8,2))
        lf=ttk.Frame(l);lf.pack(fill='x');self.listbox=lb=tk.Listbox(lf,height=5,exportselection=False);lb.pack(side='left',fill='x',expand=True);ls=ttk.Scrollbar(lf,command=lb.yview);ls.pack(side='right',fill='y');lb.configure(yscrollcommand=ls.set);lb.bind('<<ListboxSelect>>',self.select)
        buttons=ttk.Frame(l);buttons.pack(fill='x',pady=4)
        for name,cb in [(_tr('新しい字幕を追加', 'Add caption'),self.add),(_tr('複製', 'Duplicate'),self.duplicate),(_tr('削除', 'Remove'),self.delete),('↑',lambda:self.move(-1)),('↓',lambda:self.move(1))]:button(buttons,name,cb).pack(side='left',padx=3)
        ttk.Label(r,text=_tr('字幕（複数行可）', 'Caption (multiple lines allowed)')).pack(anchor='w');self.txt=tk.Text(r,width=30,height=5,wrap='word',undo=True);self.txt.pack(fill='x',pady=4);self.txt.bind('<<Modified>>',self.modified)
        if app.fonts is None:app.fonts=E.font_paths()
        self.fonts={_tr('標準フォント（メイリオ等）', 'Default font'):''}|app.fonts
        for a in self.items:
            if a['font'] and a['font'] not in self.fonts.values():self.fonts[a['font']]=a['font']
        self.fv=var(next(iter(self.fonts)));ttk.Label(r,text=_tr('フォント', 'Font')).pack(anchor='w');cb=FontPicker(r,self.fv,self.fonts);cb.pack(fill='x',pady=4)
        d=E.new_caption();self.v={k:var(d[k]) for k in ('font_size','stroke','cx','cy','color','outline')};self.checks={k:tk.BooleanVar(value=d[k]) for k in ('visible','bold','italic')}
        f=ttk.Frame(r);f.pack(fill='x');f.columnconfigure(1,weight=1)
        for n,(k,label) in enumerate([('font_size',_tr('文字サイズ (px)', 'Text size (px)')),('stroke',_tr('輪郭の太さ (px)', 'Outline width (px)')),('cx',_tr('横位置 0～1', 'Horizontal position (0–1)')),('cy',_tr('縦位置 0～1', 'Vertical position (0–1)'))]):field(f,label,self.v[k],n,width=12)
        for n,(k,label) in enumerate([('color',_tr('文字色', 'Text color')),('outline',_tr('輪郭色', 'Outline color'))],4):
            button(f,label,lambda k=k:self.color(k)).grid(row=n,column=0,sticky='ew',pady=3);ttk.Label(f,textvariable=self.v[k]).grid(row=n,column=1,sticky='w')
        rr=ttk.Frame(r);rr.pack(fill='x',pady=4)
        for k,label in [('visible',_tr('表示', 'Visible')),('bold',_tr('太字', 'Bold')),('italic',_tr('斜体', 'Italic'))]:ttk.Checkbutton(rr,text=label,variable=self.checks[k]).pack(side='left')
        self.info=var('');ttk.Label(r,textvariable=self.info,wraplength=260,foreground='#176b63').pack(fill='x',pady=5)
        button(r,_tr('全字幕を確定（すべて適用）', 'Apply all captions'),self.ok).pack(fill='x',pady=6);button(r,_tr('キャンセル', 'Cancel'),self.close).pack(fill='x')
        ttk.Label(r,text=_tr('グループ字幕は連結全体に固定されます。\n写真の追加字幕は写真の中に固定されます。\n適用後はメイン画面で Ctrl+Z が使えます。', 'Group captions stay on the panorama. Photo captions stay on the photo. Undo in the main window after applying.'),wraplength=260).pack(anchor='w',pady=10)
        self.num=num;self.integer=integer
        for v in [self.fv,*self.v.values(),*self.checks.values()]:v.trace_add('write',lambda *_:self.schedule())
        if self.items:self.load(0)
        else:self.add()
        self.schedule(True)
    @staticmethod
    def caption_scale(s,p,size):
        if s['mode']!=E.MODES[1]:return 1.
        return 1/E.camera_scale(s,p,*size)
    def color(self,k):
        v=colorchooser.askcolor(self.v[k].get(),parent=self.w)[1]
        if v:self.v[k].set(v)
    def modified(self,e):
        if self.txt.edit_modified():self.txt.edit_modified(False);self.schedule()
    def collect(self):
        if self.index is None:return
        d=copy.deepcopy(self.items[self.index]);d['caption']=self.txt.get('1.0','end-1c');d['font']=self.fonts[self.fv.get()]
        for k,lo,hi in [('font_size',1,300),('stroke',0,30)]:d[k]=self.integer(self.v[k],lo,hi)
        for k in ('cx','cy'):d[k]=self.num(self.v[k],0,1)
        for k in ('color','outline'):d[k]=self.v[k].get()
        for k in self.checks:d[k]=self.checks[k].get()
        self.items[self.index]=d
    def valid(self):
        try:self.collect();return True
        except Exception as e:mb.showerror(_tr('字幕設定', 'Caption settings'),str(e),parent=self.w);return False
    def item_label(self,i,a):
        return f'{i+1:02d}  X={a["cx"]*self.base.width:.0f}px  '+('' if a['visible'] else _tr('[非表示] ', '[Hidden] '))+(a['caption'].replace('\n',' / ')[:70] or _tr('（空の字幕）', '(empty caption)'))
    def fill(self):
        self.listbox.delete(0,'end')
        for i,a in enumerate(self.items):self.listbox.insert('end',self.item_label(i,a))
        if self.index is not None:self.listbox.selection_set(self.index);self.listbox.see(self.index)
    def load(self,i,center=True):
        self.loading=True;self.index=i;d=self.items[i] if i is not None else E.new_caption()
        self.txt.delete('1.0','end');self.txt.insert('1.0',d['caption']);self.txt.edit_reset();self.txt.edit_modified(False)
        self.fv.set(next(k for k,v in self.fonts.items() if v==d['font']))
        for k,v in self.v.items():v.set(d[k])
        for k,v in self.checks.items():v.set(d[k])
        self.fill();self.loading=False;self.schedule(center)
    def select(self,e):
        if self.loading or not self.listbox.curselection():return
        i=self.listbox.curselection()[0]
        if i==self.index:return
        if self.valid():self.load(i)
        else:self.fill()
    def add(self):
        if not self.valid():return
        a=E.new_caption()
        if self.index is not None:
            for k in a:
                if k!='caption':a[k]=self.items[self.index][k]
        elif self.boundaries:a[self.coord]=self.boundaries[min(self.photo_index or 0,len(self.boundaries)-1)]/self.length
        if hasattr(self,'rect'):
            ox,oy,ww,hh=self.rect;c=self.canvas
            a['cx']=max(0,min(1,(c.canvasx(c.winfo_width()/2)-ox)/ww))
        self.items.append(a);self.load(len(self.items)-1)
    def duplicate(self):
        if self.index is None or not self.valid():return
        self.items.insert(self.index+1,copy.deepcopy(self.items[self.index]));self.load(self.index+1)
    def delete(self):
        if self.index is None:return
        self.items.pop(self.index);self.load(min(self.index,len(self.items)-1) if self.items else None)
    def move(self,d):
        if self.index is None or not self.valid():return
        i=self.index;j=i+d
        if 0<=j<len(self.items):self.items[i],self.items[j]=self.items[j],self.items[i];self.load(j)
    def range_start_changed(self):
        if int(self.range_start.get())>int(self.range_end.get()):self.range_end.set(self.range_start.get())
    def range_center(self):
        a,b=int(self.range_start.get()),int(self.range_end.get())
        if not 1<=a<=b<=len(self.photo_ranges):
            mb.showerror(_tr('写真範囲', 'Photo range'),_tr('開始写真から終了写真までを昇順で選択してください。', 'Select the first and last photo in ascending order.'),parent=self.w);return None
        return (self.photo_ranges[a-1][0]+self.photo_ranges[b-1][1])/2/self.length
    def add_at_range(self):
        x=self.range_center()
        if x is None or not self.valid():return
        # Reuse only a completely empty initial draft; never replace an existing caption.
        if self.index is not None and not self.items[self.index]['caption']:
            self.items[self.index][self.coord]=x;self.load(self.index)
        else:
            self.add();self.items[self.index][self.coord]=x;self.load(self.index)
        self.txt.focus_set()
    def move_to_range(self):
        x=self.range_center()
        if x is None:return
        if self.index is None:self.add()
        self.v[self.coord].set(f'{x:.10f}');self.schedule(True)
    def at_boundary(self):
        if self.index is None:self.add()
        self.v[self.coord].set(f'{self.boundaries[int(self.boundary.get())-1]/self.length:.8f}');self.schedule(True)
    def schedule(self,center=False):
        if self.loading:return
        self.center_next=getattr(self,'center_next',False) or center
        if self.pending is None:self.pending=self.w.after_idle(self.draw)
    def draw(self):
        self.pending=None;center=getattr(self,'center_next',False);self.center_next=False
        if self.drag is not None:return
        try:
            self.collect();c=self.canvas;im=self.base
            cw=max(2,c.winfo_width());ch=max(2,c.winfo_height());z=self.zoom.get();sc=min(cw/im.width,ch/im.height) if z==_tr('全体表示', 'Fit') else int(z[:-1])/100
            sc=min(sc,24000/im.width,5000/im.height,(24_000_000/(im.width*im.height))**.5)
            ww=max(1,round(im.width*sc));hh=max(1,round(im.height*sc));ox=max(0,(cw-ww)//2);oy=max(0,(ch-hh)//2);self.rect=(ox,oy,ww,hh)
            bg_key=(ww,hh)
            if bg_key!=self.bg_key:
                self.preview=ImageTk.PhotoImage(im.resize((ww,hh),Image.Resampling.LANCZOS));self.bg_key=bg_key;self.layers.clear()
            c.delete('all');c.create_image(ox,oy,image=self.preview,anchor='nw');c.configure(scrollregion=(0,0,max(cw,ww),max(ch,hh)))
            for boundary in self.boundaries:
                fraction = boundary/self.length
                if self.vertical:
                    y = oy+fraction*hh
                    c.create_line(ox,y,ox+ww,y,fill='#ffcb63',dash=(3,5))
                else:
                    x = ox+fraction*ww
                    c.create_line(x,oy,x,oy+hh,fill='#ffcb63',dash=(3,5))
            sx,sy=ww/im.width,hh/im.height;self.shapes={};used=set()
            for i,a in enumerate(self.items):
                if not a['visible'] or not a['caption']:continue
                key=tuple(a[k] for k in E.new_caption() if k not in ('cx','cy'))
                if key not in self.layers:
                    layer=E.caption_layer(a,self.scale)
                    if layer is None:continue
                    lw,lh=layer.size;layer=layer.resize((max(1,round(lw*sx)),max(1,round(lh*sy))),Image.Resampling.LANCZOS)
                    self.layers[key]=ImageTk.PhotoImage(layer)
                used.add(key);tile=self.layers[key];x=ox+ww*a['cx'];y=oy+hh*a['cy']
                tag=f'caption-{i}';c.create_image(x,y,image=tile,tags=(tag,));r=c.bbox(tag)
                self.shapes[i]=(r,tag)
            self.layers={k:v for k,v in self.layers.items() if k in used}
            if self.index is not None:
                a=self.items[self.index];label=self.item_label(self.index,a)
                if self.listbox.get(self.index)!=label:
                    scroll=self.listbox.yview()[0];self.listbox.delete(self.index);self.listbox.insert(self.index,label);self.listbox.selection_clear(0,'end');self.listbox.selection_set(self.index);self.listbox.yview_moveto(scroll);self.listbox.see(self.index)
                x=ox+ww*a['cx'];y=oy+hh*a['cy'];self.marker(x,y)
                if center:c.xview_moveto(max(0,(x-cw/2)/max(cw,ww)));c.yview_moveto(max(0,(y-ch/2)/max(ch,hh)))
                self.info.set(f"{_tr('字幕 ', 'Caption ')}{self.index + 1} / {len(self.items)}  |  X={a['cx'] * im.width:.1f}px")
            else:self.info.set(_tr('字幕を追加してください。', 'Add a caption first.'))
        except Exception as e:self.info.set(str(e))
    def marker(self,x,y):
        c=self.canvas;c.delete('marker')
        if self.index in self.shapes:
            r,tag=self.shapes[self.index];r=c.bbox(tag)
            if r:c.create_rectangle(r[0]-3,r[1]-3,r[2]+3,r[3]+3,outline='#ef5c42',width=2,tags='marker')
        c.create_line(x-5,y,x+5,y,fill='#ef5c42',width=2,tags='marker');c.create_line(x,y-5,x,y+5,fill='#ef5c42',width=2,tags='marker')
    def click(self,e):
        if not hasattr(self,'rect') or not self.valid():return
        c=self.canvas;px,py=c.canvasx(e.x),c.canvasy(e.y);ox,oy,w,h=self.rect
        hits=[i for i,(r,tag) in self.shapes.items() if r[0]-5<=px<=r[2]+5 and r[1]-5<=py<=r[3]+5]
        if not hits:return
        i=self.index if self.index in hits else hits[-1]
        if i!=self.index:self.load(i,center=False)
        a=self.items[i];x=ox+w*a['cx'];y=oy+h*a['cy'];self.drag=(i,px-x,py-y);self.drag_moved=False
        self.marker(x,y)
    def drag_motion(self,e):
        if self.drag is None:return
        c=self.canvas;i,dx,dy=self.drag;ox,oy,w,h=self.rect;self.drag_moved=True
        # Scroll near either horizontal edge to reach off-screen positions.
        if e.x<20:c.xview_scroll(-2,'units')
        elif e.x>c.winfo_width()-20:c.xview_scroll(2,'units')
        x=max(ox,min(ox+w,c.canvasx(e.x)-dx));y=max(oy,min(oy+h,c.canvasy(e.y)-dy));a=self.items[i]
        a['cx']=(x-ox)/w;a['cy']=(y-oy)/h
        if i in self.shapes:
            _,tag=self.shapes[i];c.coords(tag,x,y)
        self.marker(x,y)
    def drag_end(self,e):
        if self.drag is None:return
        if self.drag_moved:self.drag_motion(e)
        i,_,_=self.drag;self.drag=None;a=self.items[i]
        self.loading=True;self.v['cx'].set(f'{a["cx"]:.10f}');self.v['cy'].set(f'{a["cy"]:.10f}');self.loading=False
        self.schedule()
    def close(self):
        if self.pending is not None:self.w.after_cancel(self.pending);self.pending=None
        self.w.destroy()
    def ok(self):
        if not self.valid():return
        try:
            # Empty rows are discarded; verify actual rendering before committing.
            items=[copy.deepcopy(a) for a in self.items if a['caption']]
            im=self.base.copy()
            for a in items:E.caption(im,a,self.scale)
            self.target[self.key]=items;self.app.refresh()
            if self.photo_index is not None:self.app.photos.selection_set(str(self.photo_index))
            self.close()
        except Exception as e:mb.showerror(_tr('字幕設定', 'Caption settings'),str(e),parent=self.w)
