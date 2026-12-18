"""Local, offline repairs and aligned clone painting."""
import tkinter as tk
from tkinter import ttk
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageChops
from language import translate as tr
from region_tools import ToolWindow


def smooth_fill(patch,mask):
    # Multiscale normalized convolution. Hidden pixels never enter the average.
    known=ImageChops.multiply(patch.getchannel('A'),ImageChops.invert(mask))
    if not known.getbbox():
        raise ValueError(tr('補うための背景を残してください。','Leave some background outside the selection.'))
    weighted=Image.merge('RGB',tuple(ImageChops.multiply(c,known) for c in patch.split()[:3]))
    small=None
    levels=[]
    while True:
        levels.append((weighted,known))
        if known.size==(1,1):
            break
        size=tuple((n+1)//2 for n in known.size)
        known=known.resize(size,Image.Resampling.BOX)
        weighted=weighted.resize(size,Image.Resampling.BOX)
    for rgb,alpha in reversed(levels):
        a=alpha.filter(ImageFilter.BoxBlur(2))
        w=np.asarray(a,dtype=np.float32)/255
        colors=[]
        for band in rgb.split():
            v=np.asarray(band.filter(ImageFilter.BoxBlur(2)),dtype=np.float32)
            colors.append(Image.fromarray(np.clip(v/np.maximum(w,.001),0,255).astype('uint8')))
        fill=Image.merge('RGB',colors)
        if small is not None:
            fill=Image.composite(fill,small.resize(a.size,Image.Resampling.BILINEAR),
                                 a.point([min(255,i*8) for i in range(256)]))
        small=fill
    return small


def find_patch(image,mask,box):
    # Score nearby translations on a small working copy. Reject overlap again at full size.
    l,t,r,b=box
    w,h=r-l,b-t
    size=tuple(max(1,round(n*min(1,320/max(image.size)))) for n in image.size)
    rgb=np.asarray(image.convert('RGB').resize(size),dtype=np.int16)
    missing=np.asarray(mask.resize(size,Image.Resampling.BOX))>0
    if not missing.any():
        return None
    ring=np.asarray(Image.fromarray(missing).convert('L').filter(ImageFilter.MaxFilter(9)))>0
    y,x=np.where(ring & ~missing)
    if not len(x):
        return None
    stride=max(1,len(x)//400)
    x,y=x[::stride],y[::stride]
    ref=rgb[y,x]
    candidates=[]
    step=max(1,round(max(w,h)/12))
    for dy in sorted(set(range(-t,image.height-b+1,step))|{0,-h,h}):
        if dy < -t or b+dy>image.height:continue
        for dx in sorted(set(range(-l,image.width-r+1,step))|{0,-w,w}):
            if dx < -l or r+dx>image.width or (not dx and not dy):continue
            if abs(dx)<w*.35 and abs(dy)<h*.35:continue
            xx=x+round(dx*size[0]/image.width)
            yy=y+round(dy*size[1]/image.height)
            valid=(xx>=0)&(xx<size[0])&(yy>=0)&(yy<size[1])
            if valid.sum()<.55*len(x):continue
            diff=np.abs(rgb[yy[valid],xx[valid]]-ref[valid])
            score=diff.mean()+8*(1-valid.mean())+3*(abs(dx)+abs(dy))/max(image.size)
            candidates.append((score,dx,dy))
    region=mask.crop(box)
    for _,dx,dy in sorted(candidates)[:200]:
        src=(l+dx,t+dy,r+dx,b+dy)
        if not ImageChops.multiply(mask.crop(src),region).getbbox():
            sample=image.crop(src)
            if sample.getchannel('A').getextrema()[0]==255:
                return sample.convert('RGB')
    return None


def remove_object(image,selection,texture=True):
    bounds=selection.getbbox()
    if not bounds:
        raise ValueError(tr('消す場所を塗ってください。','Paint over the object first.'))
    l,t,r,b=bounds
    margin=max(36,2*max(r-l,b-t))
    area=(max(0,l-margin),max(0,t-margin),min(image.width,r+margin),min(image.height,b+margin))
    patch=image.crop(area)
    mask=selection.crop(area)
    box=mask.getbbox()
    sample=find_patch(patch,mask,box) if texture else None
    if sample is None:
        fill=smooth_fill(patch,mask).crop(box)
    else:
        # Feather inside the selected edge toward a locally estimated background.
        edge=mask.filter(ImageFilter.GaussianBlur(2)).crop(box)
        fill=Image.composite(sample,smooth_fill(patch,mask).crop(box),edge)
    fill.putalpha(image.getchannel('A').crop(bounds))
    result=image.copy()
    result.paste(fill,bounds,selection.crop(bounds))
    return result


def stroke(size,a,b,width):
    radius=width//2
    box=(max(0,min(a[0],b[0])-radius),max(0,min(a[1],b[1])-radius),
         min(size[0],max(a[0],b[0])+radius+1),min(size[1],max(a[1],b[1])+radius+1))
    x,y,r,s=box
    mask=Image.new('L',(r-x,s-y))
    draw=ImageDraw.Draw(mask)
    points=[(i-x,j-y) for i,j in (a,b)]
    draw.line(points,255,width=width)
    if width>1:
        for u,v in points:
            draw.ellipse((u-radius,v-radius,u-radius+width-1,v-radius+width-1),255)
    return box,mask


def clone(image,original,offset,box,mask,opacity):
    dx,dy=offset
    l,t,r,b=box
    bounds=max(l,-dx),max(t,-dy),min(r,image.width-dx),min(b,image.height-dy)
    x,y,u,v=bounds
    if x>=u or y>=v:return
    sample=original.crop((x+dx,y+dy,u+dx,v+dy))
    weight=mask.crop((x-l,y-t,u-l,v-t))
    if opacity!=100:
        weight=weight.point([round(i*opacity/100) for i in range(256)])
    image.paste(sample,bounds,weight)


class Brush(ToolWindow):
    def __init__(self,editor,copying=False):
        self.copying=copying
        self.work=editor.image
        self.mark=Image.new('L',self.work.size)
        self.previous=self.anchor=self.offset=self.last=None
        self.changed=False
        self.erase=False
        super().__init__(editor,tr('複製ブラシ','Clone brush') if copying else tr('不要物の消去','Remove object'),
            tr('Ctrl＋クリックで複製元を指定し、別の場所をドラッグします。','Ctrl-click the source, then drag over the destination.') if copying else
            tr('消したい部分を少し広めに塗り、「消去を試す」で結果を確認します。','Paint just beyond the edges, then preview the repair.'))
        self.width=tk.IntVar(self.win,32)
        tk.Scale(self.row,from_=1,to=400,length=185,orient='horizontal',label=tr('太さ (px)','Size (px)'),variable=self.width).pack(side='left')
        if copying:
            self.opacity=tk.IntVar(self.win,100)
            tk.Scale(self.row,from_=1,to=100,length=135,orient='horizontal',label=tr('不透明度 (%)','Opacity (%)'),variable=self.opacity).pack(side='left')
            self.choosing=False
            self.button(tr('複製元を指定','Pick source'),self.pick,self.row)
        else:
            self.method=self.choice([tr('周囲の模様','Texture'),tr('滑らか','Smooth')])
            self.erase=tk.BooleanVar(self.win,False)
            ttk.Checkbutton(self.row,text=tr('塗り直し（除外）','Erase mask'),variable=self.erase).pack(side='left')
            self.button(tr('消去を試す','Preview removal'),self.repair)
        self.button(tr('取り消す','Undo'),self.undo)
        self.button(tr('元に戻る','Reset'),self.reset)
        self.button(tr('決定','Apply'),self.finish)
        self.c.bind('<Motion>',self.cursor)
        self.c.bind('<Leave>',lambda e:self.c.delete('pointer'))
        self.win.bind('<Control-z>',lambda e:self.undo())

    def pick(self):
        self.choosing=True
        self.hint.set(tr('複製元をクリックしてください。','Click the source.'))

    def cursor(self,e):
        self.c.delete('pointer')
        rad=self.width.get()*self.s/2
        for off,color in [((0,0),'white'),(self.offset,'#4dffee')]:
            if off is None:continue
            x,y=e.x+off[0]*self.s,e.y+off[1]*self.s
            self.c.create_oval(x-rad,y-rad,x+rad,y+rad,outline=color,tags='pointer')
        if self.anchor and not self.offset:
            x,y=self.canvas_xy(*self.anchor)
            self.c.create_line(x-9,y,x+9,y,fill='cyan',width=2,tags='pointer')
            self.c.create_line(x,y-9,x,y+9,fill='cyan',width=2,tags='pointer')

    def render(self):
        self.c.delete('all')
        self.photos.clear()
        self.geometry((0,0,*self.work.size))
        self.show_visible(self.work)
        if not self.copying:
            box=self.mark.getbbox()
            if box:
                mask=self.mark.crop(box)
                layer=Image.new('RGBA',mask.size,'#ff403e')
                layer.putalpha(mask.point([i//2 for i in range(256)]))
                self.show_visible(layer,*box[:2])

    def checkpoint(self):
        self.previous=(self.work,self.mark,self.changed)

    def undo(self):
        if self.previous:
            self.work,self.mark,self.changed=self.previous
            self.previous=None
            self.last=None
            self.render()

    def reset(self):
        self.work=self.source
        self.mark=Image.new('L',self.work.size)
        self.previous=self.anchor=self.offset=self.last=None
        self.changed=False
        self.render()

    def pixel(self,e):
        x,y=self.point(e)
        return min(x,self.source.width-1),min(y,self.source.height-1)

    def press(self,e):
        if not self.in_image(e):return
        point=self.pixel(e)
        if self.copying:
            if self.choosing or e.state & 4:
                self.choosing=False
                self.anchor=point
                self.offset=None
                self.cursor(e)
                self.hint.set(tr('複製先をドラッグします。水色の枠が複製元です。','Drag to paint. Cyan shows the source.'))
                return
            if not self.anchor:
                self.pick()
                return
            if self.offset is None:
                self.offset=tuple(a-b for a,b in zip(self.anchor,point))
        self.checkpoint()
        if self.copying:self.work=self.work.copy()
        else:self.mark=self.mark.copy()
        self.last=point
        self.motion(e)

    def motion(self,e):
        if self.last is None:return
        point=self.pixel(e)
        box,mask=stroke(self.source.size,self.last,point,self.width.get())
        if self.copying:
            clone(self.work,self.previous[0],self.offset,box,mask,self.opacity.get())
            self.changed=True
        else:
            self.mark.paste(0 if self.erase.get() else 255,box,mask)
        self.last=point
        self.render()
        self.cursor(e)

    def release(self,e):
        if self.last and self.pixel(e)!=self.last:self.motion(e)
        self.last=None

    def repair(self):
        result=remove_object(self.work,self.mark,self.method.get()==tr('周囲の模様','Texture'))
        self.checkpoint()
        self.work=result
        self.changed=True
        self.mark=Image.new('L',self.work.size)
        self.render()

    def finish(self):
        if self.mark.getbbox():self.repair()
        if self.changed:self.commit(self.work)
