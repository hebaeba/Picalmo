"""Interactive image tools. Previews use a bounded display-sized copy."""
from language import translate as _tr
import math
import shutil
import tempfile
import tkinter as tk
from pathlib import Path
from types import SimpleNamespace
from tkinter import ttk, filedialog as fd, messagebox as mb, colorchooser

from PIL import Image, ImageTk
import image_ops
import region_ops as ops
from window_positions import remember, editor_anchor


class ToolWindow:
    def __init__(self,editor,title,instructions):
        self.editor = editor
        self.source = editor.image
        self.win = tk.Toplevel(editor.root)
        self.win.title(title)
        self.win.transient(editor.root)
        self.win.grab_set()
        self.win.geometry(f'{min(900,self.win.winfo_screenwidth()-40)}x{min(650,self.win.winfo_screenheight()-90)}')
        remember(self.win,title,anchor=editor_anchor(editor.root))
        self.row = ttk.Frame(self.win,padding=5)
        self.row.pack(fill='x')
        self.hint = tk.StringVar(self.win,instructions)
        ttk.Label(self.win,textvariable=self.hint,padding=(8,3),wraplength=760).pack(fill='x')
        self.bottom = ttk.Frame(self.win,padding=6)
        self.bottom.pack(side='bottom',fill='x')
        ttk.Button(self.bottom,text=_tr('閉じる', 'Close'),command=self.win.destroy).pack(side='right')
        self.c = tk.Canvas(self.win,bg='#576169',highlightthickness=0,cursor='crosshair')
        self.c.pack(fill='both',expand=True)
        self.c.bind('<Configure>',lambda e:self.render())
        self.c.bind('<ButtonPress-1>',self.press)
        self.c.bind('<B1-Motion>',self.motion)
        self.c.bind('<ButtonRelease-1>',self.release)
        self.win.bind('<Escape>',lambda e:self.win.destroy())
        self.photos = []
        self.preview_cache = {}
        self.start = None
        self.center = (.5,.5)
        self.zoom = 100
        self.pan_start = None
        self.view_size = self.source.size
        view = ttk.Frame(self.win,padding=(8,2))
        view.pack(before=self.c,fill='x')
        ttk.Label(view,text=_tr('表示倍率', 'Zoom level')).pack(side='left')
        self.zoom_var = tk.DoubleVar(self.win,100)
        ttk.Scale(view,from_=25,to=800,variable=self.zoom_var,command=self.change_zoom,length=190).pack(side='left')
        self.zoom_label = ttk.Label(view,text='100%',width=6)
        self.zoom_label.pack(side='left')
        ttk.Label(view,text=_tr('右ドラッグで移動', 'Right-drag to pan')).pack(side='left')
        for sequence in ('<MouseWheel>','<Button-4>','<Button-5>'):
            self.c.bind(sequence,self.wheel)
        self.c.bind('<ButtonPress-3>',self.begin_pan)
        self.c.bind('<B3-Motion>',self.pan)
        self.c.bind('<ButtonRelease-3>',lambda e:setattr(self,'pan_start',None))

    def update_view(self):
        self.zoom_var.set(self.zoom)
        self.zoom_label.configure(text=f'{self.zoom}%')
        self.render()

    def change_zoom(self,value,anchor=None):
        new = max(25,min(800,round(float(value))))
        if getattr(self,'last',None) is not None:
            self.zoom_var.set(self.zoom)
            return
        if anchor and hasattr(self,'s'):
            ax,ay = anchor
            factor = 1-self.zoom/new
            w,h = self.view_size
            cx,cy = self.center
            self.center = (cx+(ax-self.c.winfo_width()/2)*factor/(self.s*w),
                           cy+(ay-self.c.winfo_height()/2)*factor/(self.s*h))
        self.zoom = new
        self.update_view()

    def wheel(self,event):
        if getattr(event,"state",0) & 0x100:
            return "break"
        sign = 1 if getattr(event,'num',None)==4 or getattr(event,'delta',0)>0 else -1
        self.change_zoom(self.zoom*1.15**sign,(event.x,event.y))
        return 'break'

    def begin_pan(self,event):
        if not (getattr(event,'state',0) & 0x100) and getattr(self,'last',None) is None:
            self.pan_start = event.x,event.y,self.center

    def pan(self,event):
        if self.pan_start:
            x,y,(cx,cy) = self.pan_start
            self.center = (cx+(x-event.x)/(self.s*self.view_size[0]),
                           cy+(y-event.y)/(self.s*self.view_size[1]))
            self.render()

    def button(self,text,func,parent=None):
        b = ttk.Button(parent or self.bottom,text=text,command=lambda:self.safe(func))
        b.pack(side='left',padx=2)
        return b

    def safe(self,func):
        try:
            func()
        except (ValueError,OSError,MemoryError,RuntimeError) as exc:
            mb.showerror(_tr('画像編集', 'Image Editor'),str(exc),parent=self.win)

    def choice(self,items,change=None,width=None):
        v = tk.StringVar(self.win,items[0])
        combo = ttk.Combobox(self.row,textvariable=v,values=items,width=width or max(10,max(map(len,items))*2),
                             state='readonly')
        combo.pack(side='left',padx=3)
        if change:
            combo.bind('<<ComboboxSelected>>',lambda e:change())
        return v

    def geometry(self,box):
        l,t,r,b = box
        cw,ch = max(1,self.c.winfo_width()),max(1,self.c.winfo_height())
        w,h = self.view_size = (r-l,b-t)
        self.fit_scale = min(max(1,cw-12)/w,max(1,ch-12)/h,1)
        self.s = self.fit_scale*self.zoom/100
        def origin(length,viewport,center):
            if length<=viewport:
                return (viewport-length)/2
            return min(0,max(viewport-length,viewport/2-center*length))
        left = origin(w*self.s,cw,self.center[0])
        top = origin(h*self.s,ch,self.center[1])
        self.x,self.y = left-l*self.s,top-t*self.s
        self.center = ((cw/2-left)/(w*self.s),(ch/2-top)/(h*self.s))

    def show_visible(self,image,x=0,y=0,extent=None):
        # Sample only the visible rectangle, including at maximum zoom.
        w,h = extent or image.size
        ox,oy = self.canvas_xy(x,y)
        cw,ch = self.c.winfo_width(),self.c.winfo_height()
        l,t = max(0.,-ox/self.s),max(0.,-oy/self.s)
        r,b = min(w,(cw-ox)/self.s),min(h,(ch-oy)/self.s)
        if l>=r or t>=b:
            return
        bounds = (l*image.width/w,t*image.height/h,r*image.width/w,b*image.height/h)
        size = max(1,round((r-l)*self.s)),max(1,round((b-t)*self.s))
        self.show(image.resize(size,Image.Resampling.BILINEAR,box=bounds,reducing_gap=2),x+l,y+t)

    def canvas_xy(self,x,y):
        return self.x+x*self.s,self.y+y*self.s

    def point(self,event,inside=True):
        x,y = round((event.x-self.x)/self.s),round((event.y-self.y)/self.s)
        if inside:
            x,y = max(0,min(self.source.width,x)),max(0,min(self.source.height,y))
        return x,y

    def in_image(self,event):
        x,y = self.point(event,False)
        return 0<=x<=self.source.width and 0<=y<=self.source.height

    def preview(self,image):
        w,h = image.size
        size = max(1,round(w*self.fit_scale)),max(1,round(h*self.fit_scale))
        immutable = image is self.source or image is getattr(self,'other',None)
        if immutable:
            cached = self.preview_cache.get(id(image))
            if cached is not None and cached.size == size:
                return cached
        result = image.resize(size,Image.Resampling.BILINEAR,reducing_gap=2)
        if immutable:
            self.preview_cache[id(image)] = result
        return result

    def show(self,im,x=0,y=0):
        photo = ImageTk.PhotoImage(im,master=self.win)
        self.photos.append(photo)
        self.c.create_image(*self.canvas_xy(x,y),image=photo,anchor='nw')

    def render(self):
        self.c.delete('all')
        self.photos.clear()
        self.geometry((0,0,*self.source.size))
        self.show_visible(self.source)

    def commit(self,image):
        self.editor.commit(image)
        self.win.destroy()

    def press(self,event): pass
    def motion(self,event): pass
    def release(self,event): pass


class JoinWindow(ToolWindow):
    def __init__(self,editor,other):
        self.other = other
        self.pos = (editor.image.width+12,0)
        self.snap = None
        self.side = None
        super().__init__(editor,_tr('画像合成', 'Join images'),_tr('追加画像（青枠）をドラッグして元画像の辺に接触させてください。緑枠になった位置で合成できます。', 'Drag the blue frame against an edge of the original. A green frame shows where the images will join.'))
        self.apply = self.button(_tr('合成を確定', 'Apply join'),self.finish)
        self.apply.configure(state='disabled')

    def render(self):
        self.c.delete('all')
        self.photos.clear()
        w,h = self.source.size
        a,b = self.other.size
        self.geometry((-a-16,-b-16,w+a+16,h+b+16))
        self.show_visible(self.source)
        self.show_visible(self.other,*self.pos)
        x,y = self.pos
        self.c.create_rectangle(*self.canvas_xy(x,y),*self.canvas_xy(x+a,y+b),
                                outline='#58fa92' if self.side else '#4acbff',width=3)

    def press(self,event):
        px,py = self.point(event,False)
        x,y = self.pos
        if x<=px<=x+self.other.width and y<=py<=y+self.other.height:
            self.start = px-x,py-y

    def motion(self,event):
        if self.start is None: return
        px,py = self.point(event,False)
        x,y = px-self.start[0],py-self.start[1]
        w,h = self.source.size
        a,b = self.other.size
        candidates = []
        if -b<y<h:
            candidates.extend([(abs(x+a),'left',y),(abs(x-w),'right',y)])
        if -a<x<w:
            candidates.extend([(abs(y+b),'top',x),(abs(y-h),'bottom',x)])
        self.side = None
        self.pos = x,y
        if candidates:
            distance,side,offset = min(candidates)
            if distance*self.s<=18:
                self.side,self.snap = side,offset
                self.pos = ops.join_position(self.source.size,self.other.size,side,offset)
        self.apply.configure(state='normal' if self.side else 'disabled')
        self.render()

    def release(self,event):
        self.motion(event)
        self.start = None

    def finish(self):
        if self.side:
            self.commit(ops.join(self.source,self.other,self.side,self.snap))


class SplitWindow(ToolWindow):
    def __init__(self,editor):
        self.axes = {}
        self.drag_axis = None
        super().__init__(editor,_tr('画像分割', 'Split image'),_tr('縦線と横線を個別に選び、それぞれドラッグして位置を決めます。', 'Select each divider separately and drag it into place.'))
        self.enabled = {}
        self.switches = {}
        self.positions = {}
        both_available = min(self.source.size) > 1
        for axis,label,length,color in [('x',_tr('縦線', 'Vertical line'),self.source.width,'#9debf0'),
                                        ('y',_tr('横線', 'Horizontal line'),self.source.height,'#ffdc82')]:
            active = tk.BooleanVar(self.win,both_available)
            self.enabled[axis] = active
            self.positions[axis] = length//2
            if both_available:
                self.axes[axis] = length//2
            switch = tk.Checkbutton(self.row,variable=active,indicatoron=False,
                                    selectcolor=color,foreground='#172128',
                                    font=('Meiryo UI',12,'bold'),width=12,pady=5,
                                    state='normal' if length>1 else 'disabled',
                                    command=lambda key=axis:self.toggle(key))
            switch.pack(side='left',padx=5)
            self.switches[axis] = switch
            switch.configure(text=label+('　ON' if both_available else '　OFF'))
        self.save_button = self.button(_tr('分割してPNG保存', 'Split and save as PNG'),self.export)
        self.save_button.configure(state='normal' if self.axes else 'disabled')

    def toggle(self,axis):
        active = self.enabled[axis].get()
        if active:
            self.axes[axis] = self.positions[axis]
        else:
            self.positions[axis] = self.axes.pop(axis)
        label = _tr('縦線', 'Vertical line') if axis=='x' else _tr('横線', 'Horizontal line')
        self.switches[axis].configure(text=label+('　ON' if active else '　OFF'))
        self.save_button.configure(state='normal' if self.axes else 'disabled')
        self.guides()

    def cuts(self):
        return [self.axes['x']] if 'x' in self.axes else [], [self.axes['y']] if 'y' in self.axes else []

    def guides(self):
        self.c.delete('lines')
        w,h=self.source.size
        for axis,pos in self.axes.items():
            if axis=='x':
                ends=(self.canvas_xy(pos,0),self.canvas_xy(pos,h))
                hx,hy=self.canvas_xy(pos,h*.18)
            else:
                ends=(self.canvas_xy(0,pos),self.canvas_xy(w,pos))
                hx,hy=self.canvas_xy(w*.18,pos)
            color='#17eaf5' if axis=='x' else '#ffd960'
            self.c.create_line(*ends[0],*ends[1],fill=color,width=2,tags='lines')
            self.c.create_rectangle(hx-5,hy-5,hx+5,hy+5,fill=color,tags='lines')
        self.hint.set(f"{_tr('縦線は左右、横線は上下へドラッグ\u3000分割結果：', 'Drag the vertical line sideways or the horizontal line up/down. Pieces: ')}{2 ** len(self.axes)}{_tr('枚', ' photos')}"
                      if self.axes else _tr('分割する線を選択してください。', 'Select a divider.'))
    def render(self):
        super().render()
        self.guides()
    def press(self,e):
        if not self.in_image(e): return
        x,y=self.point(e)
        distances=[(abs(pos-(x if axis=='x' else y))*self.s,axis) for axis,pos in self.axes.items()]
        if distances and min(distances)[0]<=14:
            self.drag_axis=min(distances)[1]
    def motion(self,e):
        if self.drag_axis:
            x,y=self.point(e)
            pos,length=(x,self.source.width) if self.drag_axis=='x' else (y,self.source.height)
            self.axes[self.drag_axis]=max(1,min(length-1,pos))
            self.guides()
    def release(self,e):
        self.motion(e)
        self.drag_axis=None
    def export(self):
        boxes=ops.split_boxes(self.source.size,*self.cuts())
        if len(boxes)<2: raise ValueError(_tr('分割する境界を指定してください。', 'Set a split boundary.'))
        folder=fd.askdirectory(parent=self.win,title=_tr('分割画像を保存する親フォルダー', 'Choose a parent folder for the split images'))
        if not folder: return
        stem=self.editor.path.stem if self.editor.path else _tr('画像', 'Image')
        dest=Path(folder)/(stem+_tr('（分割）', ' (split)'))
        n=1
        while dest.exists():
            dest=Path(folder)/f"{stem}{_tr('（分割）(', ' (split) (')}{n})"
            n+=1
        stage=Path(tempfile.mkdtemp(dir=folder,prefix='.photoscan-'))
        try:
            for i,box in enumerate(boxes,1):
                self.source.crop(box).save(stage/f'{stem}({i}).png')
            stage.rename(dest)
        finally:
            if stage.exists(): shutil.rmtree(stage)
        self.win.destroy()
        self.editor.hint.set(f"{len(boxes)}{_tr(' 枚保存しました：', ' images saved: ')}{dest}")


class CurlWindow(ToolWindow):
    def __init__(self,editor):
        self.corner=self.end=None
        super().__init__(editor,_tr('ページカール', 'Page curl'),_tr('四隅の白い点をつかみ、画像の内側へドラッグしてください。', 'Drag a white corner toward the center.'))
        self.backdrop=tk.StringVar(self.win,_tr('透明', 'Transparent'))
        self.color='#ffffff'
        for value in (_tr('透明', 'Transparent'),_tr('色付き', 'Solid color')):
            ttk.Radiobutton(self.row,text=value,variable=self.backdrop,value=value,command=self.render).pack(side='left')
        self.swatch=tk.Button(self.row,text=_tr('下地の色', 'Background color'),bg=self.color,command=self.choose_backdrop)
        self.swatch.pack(side='left')
        self.button(_tr('めくりを確定', 'Apply curl'),self.finish)
    def choose_backdrop(self):
        value=colorchooser.askcolor(self.color,parent=self.win,title=_tr('めくった部分の下地色', 'Color behind curled corner'))[1]
        if value:
            self.color=value
            self.backdrop.set(_tr('色付き', 'Solid color'))
            self.swatch.configure(bg=value)
            self.render()
    def background(self):
        return self.color if self.backdrop.get()==_tr('色付き', 'Solid color') else None
    def render(self):
        self.c.delete('all')
        self.photos.clear()
        self.geometry((0,0,*self.source.size))
        im=self.preview(self.source)
        if self.corner and self.end:
            sx,sy=im.width/self.source.width,im.height/self.source.height
            transform=lambda p:(round(p[0]*sx),round(p[1]*sy))
            im=ops.page_curl(im,transform(self.corner),transform(self.end),self.background())
        self.show_visible(im,extent=self.source.size)
        for point in self.corners():
            x,y=self.canvas_xy(*point)
            self.c.create_oval(x-5,y-5,x+5,y+5,fill='white',outline='#005866',width=2)
    def corners(self):
        w,h=self.source.size
        return [(0,0),(w,0),(0,h),(w,h)]
    def press(self,e):
        nearest=min(self.corners(),key=lambda p:math.dist(self.canvas_xy(*p),(e.x,e.y)))
        if math.dist(self.canvas_xy(*nearest),(e.x,e.y))<=30:
            self.start=self.corner=nearest
            self.end=None
    def motion(self,e):
        if self.start is not None:
            self.end=self.point(e)
            self.render()
    def release(self,e):
        self.motion(e)
        self.start=None
    def finish(self):
        if not self.end or self.end==self.corner: raise ValueError(_tr('画像の角を内側へドラッグしてください。', 'Drag a corner inward.'))
        self.commit(ops.page_curl(self.source,self.corner,self.end,self.background()))


class SelectionWindow(ToolWindow):
    def clear(self):
        self.points=[]
        self.start=None
        self.c.delete('selection')
    def render(self):
        super().render()
        self.draw()
    def draw(self):
        self.c.delete('selection')
        if len(self.points)<2: return
        coords=[coord for point in self.points for coord in self.canvas_xy(*point)]
        options=dict(outline='#10efff',width=2,dash=(5,2),tags='selection')
        if self.kind.get()==_tr('自由選択', 'Freehand'):
            self.c.create_polygon(*coords,fill='',**options)
        elif self.kind.get() in (_tr('四角', 'Rectangle'),_tr('正方形', 'Square')):
            self.c.create_rectangle(*coords,**options)
        else:
            self.c.create_oval(*coords,**options)
    def press(self,e):
        if self.in_image(e):
            self.start=self.point(e)
            self.points=[self.start,self.start]
            self.draw()
    def motion(self,e):
        if self.start is None: return
        p=self.point(e)
        if self.kind.get()==_tr('自由選択', 'Freehand'):
            if p!=self.points[-1]: self.points.append(p)
        else:
            if self.kind.get() in (_tr('正方形', 'Square'),_tr('正円', 'Circle')):
                x,y=self.start
                dx,dy=p[0]-x,p[1]-y
                side=min(max(abs(dx),abs(dy)),self.source.width-x if dx>=0 else x,
                         self.source.height-y if dy>=0 else y)
                p=x+(side if dx>=0 else -side),y+(side if dy>=0 else -side)
            self.points=[self.start,p]
        self.draw()
    def release(self,e):
        self.motion(e)
        self.start=None


class PaintWindow(SelectionWindow):
    def __init__(self,editor):
        self.work=editor.image.copy()
        self.changed=False
        self.previous_stroke=self.next_stroke=None
        self.color='#ffffff'
        self.region=None
        self.points=[]
        self.selecting=False
        self.saved_outline=None
        super().__init__(editor,_tr('塗りつぶし・消しゴム', 'Fill and erase'),'')
        self.kind=tk.StringVar(self.win,_tr('四角', 'Rectangle'))
        area_row=ttk.Frame(self.win,padding=4)
        area_row.pack(fill='x',before=self.c)
        ttk.Label(area_row,text=_tr('作業領域', 'Working area')).pack(side='left',padx=3)
        for shape in (_tr('四角', 'Rectangle'),_tr('正方形', 'Square'),_tr('円・楕円', 'Ellipse'),_tr('正円', 'Circle'),_tr('自由選択', 'Freehand')):
            self.button(shape,lambda shape=shape:self.begin_selection(shape),area_row)
        self.button(_tr('領域を解除', 'Clear area'),self.clear_region,area_row)
        fill = _tr('塗りつぶし', 'Fill')
        erase = _tr('消しゴム', 'Eraser')
        self.tool = self.choice([fill, erase], width=10)
        self.action=self.choice([_tr('ペン', 'Brush'),_tr('同じ色の連続領域', 'Contiguous color'),_tr('画像全体', 'Whole image'),_tr('作業領域全体', 'Entire working area')],self.operation_changed, width=21)
        ttk.Label(self.row,text=_tr('ペン径 (px)', 'Brush diameter (px)')).pack(side='left')
        self.diameter=tk.StringVar(self.win,'20')
        ttk.Spinbox(self.row,from_=1,to=2000,textvariable=self.diameter,width=6).pack(side='left')
        ttk.Radiobutton(self.row, text=_tr('色', 'Color'), variable=self.tool,
                        value=fill).pack(side='left', padx=(8, 0))
        self.swatch = tk.Button(self.row, width=3, bg=self.color, command=self.choose_color)
        self.swatch.pack(side='left', padx=3)
        ttk.Radiobutton(self.row, text=_tr('透過', 'Transparent'), variable=self.tool,
                        value=erase).pack(side='left', padx=3)
        self.undo_btn=self.button(_tr('取り消す (Ctrl+Z)', 'Undo (Ctrl+Z)'),self.undo_stroke)
        self.undo_btn.configure(state='disabled')
        self.win.bind('<Control-z>',lambda e:self.undo_stroke())
        self.redo_btn=self.button(_tr('やり直す (Ctrl+Y)', 'Redo (Ctrl+Y)'),self.redo_stroke,area_row)
        self.redo_btn.configure(state='disabled')
        self.win.bind('<Control-y>',lambda e:self.redo_stroke())
        self.apply_button=self.button(_tr('一括適用', 'Apply to area'),self.all_pixels)
        self.button(_tr('編集を確定', 'Apply edits'),self.finish)
        self.sync_controls()

    def sync_controls(self):
        action=self.action.get()
        ready=action==_tr('画像全体', 'Whole image') or (action==_tr('作業領域全体', 'Entire working area') and self.region is not None)
        self.apply_button.configure(state='normal' if ready and not self.selecting else 'disabled')
        if self.selecting:
            self.hint.set(f"{_tr('画像上をドラッグして作業領域（', 'Drag on the image to define the area (')}{self.kind.get()}{_tr('）を指定します。', ').')}")
        elif action in (_tr('画像全体', 'Whole image'),_tr('作業領域全体', 'Entire working area')):
            self.hint.set(f"{_tr('「一括適用」で', 'Apply to area processes ')}{action}{_tr('を処理します。', '.')}" if ready else _tr('形を選んで画像上に作業領域を指定してください。', 'Choose a shape and define the working area on the image.'))
        else:
            self.hint.set((_tr('作業領域内', 'inside the working area') if self.region else _tr('画像上', 'on the image'))+(_tr('をドラッグしてください。', ': drag.') if action==_tr('ペン', 'Brush') else _tr('をクリックしてください。', ': click.')))

    def begin_selection(self,shape):
        if not self.selecting:
            self.saved_outline=self.kind.get(),self.points
        self.selecting=True
        self.start=None
        self.kind.set(shape)
        self.points=[]
        self.draw()
        self.sync_controls()

    def clear_region(self):
        if self.region is not None:
            self.checkpoint(copy_pixels=False)
        self.region=self.saved_outline=None
        self.selecting=False
        self.clear()
        self.sync_controls()

    def operation_changed(self):
        if self.selecting:
            self.kind.set(self.saved_outline[0])
            self.points=self.saved_outline[1]
            self.saved_outline=None
            self.selecting=False
            self.start=None
            self.draw()
        if self.action.get()==_tr('作業領域全体', 'Entire working area') and self.region is None:
            self.begin_selection(self.kind.get())
        else:
            self.sync_controls()

    def choose_color(self):
        value=colorchooser.askcolor(self.color,parent=self.win)[1]
        if value:
            self.color=value
            self.swatch.configure(bg=value)
            self.tool.set(_tr('塗りつぶし', 'Fill'))

    def render(self):
        self.c.delete('all')
        self.photos.clear()
        self.geometry((0,0,*self.source.size))
        self.show_visible(self.work)
        self.c.create_rectangle(*self.canvas_xy(0,0),*self.canvas_xy(*self.source.size),outline='white')
        self.draw()
    def pixel(self,e):
        x,y=self.point(e)
        return min(self.work.width-1,x),min(self.work.height-1,y)
    def apply(self,points):
        mode,action = self.tool.get(),self.action.get()
        region=None if action==_tr('画像全体', 'Whole image') else self.region
        operation=_tr('画像全体', 'Whole image') if action==_tr('作業領域全体', 'Entire working area') else action
        ops.paint_area(self.work,region,mode,operation,points,self.pen,self.color)
        self.changed=True
        self.render()
    def stroke_state(self,copy_pixels=False):
        outline=self.saved_outline if self.selecting else (self.kind.get(),self.points)
        return (self.work.copy() if copy_pixels else self.work,self.changed,self.region,outline)

    def restore_stroke(self,state):
        self.work,self.changed,self.region,(kind,points)=state
        self.kind.set(kind)
        self.points=list(points)
        self.selecting=False
        self.saved_outline=self.start=None
        self.sync_controls()
        self.render()

    def redo_stroke(self):
        if self.next_stroke is not None:
            self.previous_stroke=self.stroke_state()
            self.restore_stroke(self.next_stroke)
            self.next_stroke=None
            self.redo_btn.configure(state='disabled')
            self.undo_btn.configure(state='normal')
        return 'break'

    def checkpoint(self,copy_pixels=True):
        self.next_stroke=None
        self.redo_btn.configure(state='disabled')
        self.previous_stroke=self.stroke_state(copy_pixels)
        self.undo_btn.configure(state='normal')

    def undo_stroke(self):
        if self.previous_stroke is not None:
            self.next_stroke=self.stroke_state()
            self.restore_stroke(self.previous_stroke)
            self.previous_stroke=None
            self.redo_btn.configure(state='normal')
            self.undo_btn.configure(state='disabled')
        return 'break'
    def all_pixels(self):
        if self.selecting or self.action.get() not in (_tr('画像全体', 'Whole image'),_tr('作業領域全体', 'Entire working area')):
            return
        if self.action.get()==_tr('作業領域全体', 'Entire working area') and self.region is None:
            return
        self.pen=1
        self.checkpoint()
        self.apply([])
    def press(self,e):
        if self.selecting:
            return super().press(e)
        if not self.in_image(e) or self.action.get() in (_tr('画像全体', 'Whole image'),_tr('作業領域全体', 'Entire working area')): return
        try:
            self.pen=int(self.diameter.get()) if self.action.get()==_tr('ペン', 'Brush') else 1
            if not 1<=self.pen<=2000: raise ValueError
        except ValueError:
            mb.showerror(_tr('ペン径', 'Brush diameter'),_tr('1～2000pxを指定してください。', 'Enter 1–2000 px.'),parent=self.win)
            return
        point=self.pixel(e)
        self.checkpoint()
        self.apply([point])
        self.start=point if self.action.get()==_tr('ペン', 'Brush') else None
    def motion(self,e):
        if self.selecting:
            return super().motion(e)
        if self.start is not None:
            point=self.pixel(e)
            if point!=self.start:
                self.apply([self.start,point])
                self.start=point
    def release(self,e):
        if self.selecting:
            if self.start is None:
                return
            super().release(e)
            try:
                new_region=ops.selection_shape(self.source,self.kind.get(),self.points)
                self.checkpoint(copy_pixels=False)
                self.region=new_region
            except ValueError:
                self.points=[]
                self.draw()
                self.hint.set(_tr('範囲が小さすぎます。もう一度ドラッグしてください。', 'Selection too small. Drag again.'))
                return
            self.selecting=False
            self.saved_outline=None
            self.sync_controls()
            return
        if self.start is not None:
            self.motion(e)
            self.start=None
            self.render()
    def finish(self):
        if self.changed: self.commit(self.work)
        else: self.win.destroy()


class CopyWindow(SelectionWindow):
    def __init__(self,editor):
        self.points=[]
        super().__init__(editor,_tr('領域コピー', 'Copy selection'),_tr('範囲をドラッグしてコピー、または「画像全体をコピー」を選択します。自由選択はマウスを離すと輪郭が閉じます。', 'Drag a selection to copy, or choose Copy whole image. Release to close a freehand outline.'))
        self.kind=self.choice([_tr('四角', 'Rectangle'),_tr('正方形', 'Square'),_tr('円・楕円', 'Ellipse'),_tr('正円', 'Circle'),_tr('自由選択', 'Freehand')],self.clear)
        self.destination = tk.StringVar(self.win,'app')
        ttk.Label(self.row,text=_tr('コピー先：', 'Copy to: ')).pack(side='left',padx=(12,0))
        for text,value in [(_tr('アプリ内', 'Picalmo'),'app'),(_tr('Windowsクリップボード', 'Windows clipboard'),'clipboard')]:
            ttk.Radiobutton(self.row,text=text,value=value,variable=self.destination).pack(side='left',padx=3)
        self.button(_tr('コピー', 'Copy'),self.finish)
        self.button(_tr('画像全体をコピー', 'Copy whole image'),self.copy_all)
    def finish(self):
        if len(self.points)<2: raise ValueError(_tr('コピーする範囲を指定してください。', 'Select an area to copy.'))
        self.copy(ops.selection(self.source,self.kind.get(),self.points))
    def copy_all(self):
        self.copy(self.source.copy())
    def copy(self,image):
        destination = self.destination.get()
        self.editor.copy_to(image,destination)
        self.win.destroy()
        label = _tr('クリップボード', 'Clipboard') if destination == 'clipboard' else _tr('アプリ内', 'Application')
        self.editor.hint.set(f"{label}{_tr('にコピーしました。「貼り付け」で配置できます。', ' copied. Choose Paste to position it.')}")

class AreaDialog(SelectionWindow):
    def __init__(self,parent,image,accept):
        self.points = []
        super().__init__(SimpleNamespace(root=parent,image=image),_tr('作業領域', 'Working area'),_tr('形を選び、画像上でドラッグして範囲を指定してください。', 'Choose a shape and drag on the image to mark an area.'))
        self.kind = self.choice([_tr('四角', 'Rectangle'),_tr('正方形', 'Square'),_tr('円・楕円', 'Ellipse'),_tr('正円', 'Circle'),_tr('自由選択', 'Freehand')],self.clear)
        def apply():
            if len(self.points)<2:
                raise ValueError(_tr('作業領域をドラッグしてください。', 'Drag to define the working area.'))
            accept(ops.selection_shape(self.source,self.kind.get(),self.points),self.kind.get(),list(self.points))
            self.win.destroy()
        self.button(_tr('この領域を使う', 'Use this area'),apply)
        self.win.bind('<Destroy>',lambda e:parent.grab_set() if e.widget is self.win and parent.winfo_exists() else None,add='+')


class WorkArea:
    def __init__(self,parent,image,changed):
        self.region = None
        self.row = row = ttk.Frame(parent)
        row.pack(fill='x',padx=6,pady=2)
        label = tk.StringVar(row,_tr('画像全体', 'Whole image'))
        self.kind,self.points=_tr('画像全体', 'Whole image'),()
        past=future=None
        def current():
            return self.region,self.kind,self.points
        def apply_area(region,kind,points=()):
            self.region,self.kind,self.points = region,kind,points
            label.set(kind)
            changed()
        def update():
            undo.configure(state='normal' if past is not None else 'disabled')
            redo.configure(state='normal' if future is not None else 'disabled')
        def set_area(region,kind,points=()):
            nonlocal past,future
            past,future=current(),None
            apply_area(region,kind,points)
            update()
        def step(back):
            nonlocal past,future
            target=past if back else future
            if target is not None:
                past,future=(None,current()) if back else (current(),None)
                apply_area(*target)
                update()
        ttk.Button(row,text=_tr('作業領域…', 'Working area…'),command=lambda:AreaDialog(parent,image(),set_area)).pack(side='left')
        ttk.Label(row,textvariable=label).pack(side='left',padx=6)
        ttk.Button(row,text=_tr('画像全体に戻す', 'Use whole image'),command=lambda:set_area(None,_tr('画像全体', 'Whole image'))).pack(side='left')

        undo=ttk.Button(row,text=_tr('取り消す', 'Undo'),command=lambda:step(True))
        redo=ttk.Button(row,text=_tr('やり直す', 'Redo'),command=lambda:step(False))
        for button in (undo,redo):
            button.pack(side='left',padx=2)
        update()

    def blend(self,original,edited,original_size):
        if self.region is None:
            return edited
        box,mask = self.region
        w,h = original_size
        left,top,right,bottom = [round(v*s) for v,s in zip(box,(original.width/w,original.height/h)*2)]
        if right<=left or bottom<=top:
            return original
        box = left,top,right,bottom
        result = original.copy()
        result.paste(edited.crop(box),box,mask.resize((right-left,bottom-top),Image.Resampling.NEAREST))
        return result


class MosaicWindow(SelectionWindow):
    def __init__(self,editor):
        self.points=[]
        self.regions=[]
        super().__init__(editor,_tr('モザイク','Mosaic'),_tr(
            '隠したい場所をドラッグします。続けて複数箇所を指定できます。','Drag over each area to pixelate. You can select several areas.'))
        self.kind=self.choice([_tr('四角','Rectangle'),_tr('正方形','Square'),_tr('円・楕円','Ellipse'),
                               _tr('正円','Circle'),_tr('自由選択','Freehand')],self.clear)
        self.size=tk.IntVar(self.win,24)
        tk.Scale(self.row,from_=2,to=160,orient='horizontal',length=250,variable=self.size,
                 label=_tr('ブロックの大きさ (px)','Block size (px)'),command=lambda _:self.render()).pack(side='left')
        self.button(_tr('取り消す','Undo'),self.undo)
        self.button(_tr('決定','Apply'),self.finish)

    def undo(self):
        if self.regions:
            self.regions.pop()
            self.render()

    def release(self,event):
        if self.start is None:
            return
        super().release(event)
        try:
            self.regions.append(ops.selection_shape(self.source,self.kind.get(),self.points))
        except ValueError:
            self.win.bell()
        self.clear()
        self.render()

    def patches(self):
        for box,mask in self.regions:
            patch=self.source.crop(box)
            size=tuple(max(1,round(x/self.size.get())) for x in patch.size)
            reduced=patch.convert('RGB').resize(size,Image.Resampling.BOX)
            mosaic=reduced.resize(patch.size,Image.Resampling.NEAREST)
            mosaic.putalpha(patch.getchannel('A'))
            yield box,mask,mosaic

    def render(self):
        super().render()
        for (x,y,_,_),mask,patch in self.patches():
            from PIL import ImageChops
            patch.putalpha(ImageChops.multiply(mask,patch.getchannel('A')))
            self.show_visible(patch,x,y)
        self.draw()

    def finish(self):
        if not self.regions:
            self.win.bell()
            return
        result=self.source.copy()
        for box,mask,patch in self.patches():
            result.paste(patch,box,mask)
        self.commit(result)
