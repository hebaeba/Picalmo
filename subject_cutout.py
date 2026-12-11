"""Click-seeded foreground selection and full-resolution mask corrections."""
from language import translate as _tr
import heapq
import math
import tkinter as tk
from tkinter import ttk

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter

from size_slider import SizeSlider
from region_tools import ToolWindow


def subject_mask(source, point):
    """Grow competing regions from the clicked pixel and the image perimeter.

    Strong colour boundaries cost more to cross than many similar pixels.
    The limited working grid keeps memory independent of camera resolution.
    """
    if not source.getpixel(point)[3]:
        raise ValueError(_tr('透明部分ではなく、残したい被写体の内側をクリックしてください。', 'Click inside the subject you want to keep.'))
    small = source.copy() if max(source.size)<=384 else source.resize(
        tuple(max(1,round(v*384/max(source.size))) for v in source.size),Image.Resampling.BILINEAR)
    w,h = small.size
    sx,sy = (min(n-1,int((p+.5)*n/original)) for p,n,original in zip(point,small.size,source.size))
    pixels = np.asarray(small.filter(ImageFilter.GaussianBlur(.65)),dtype=np.float32)
    # Squared edge weights let the region follow clothing and surface texture.
    right = (1 + np.sum(np.diff(pixels,axis=1)**2,axis=2)).tolist()
    down = (1 + np.sum(np.diff(pixels,axis=0)**2,axis=2)).tolist()
    distance = [math.inf]*(w*h)
    labels = bytearray(w*h)
    queue = []
    def seed(i,label):
        distance[i] = 0
        labels[i] = label
        heapq.heappush(queue,(0,i))
    def extend(j,cost,label):
        if cost<distance[j]:
            distance[j] = cost
            labels[j] = label
            heapq.heappush(queue,(cost,j))
    for y in range(h):
        for x in (range(w) if y in (0,h-1) else (0,w-1)):
            if (x-sx)**2+(y-sy)**2>max(2,min(w,h)*.05)**2:
                seed(y*w+x,0)
    seed(sy*w+sx,255)
    while queue:
        cost,i = heapq.heappop(queue)
        if cost!=distance[i]:
            continue
        y,x = divmod(i,w)
        label = labels[i]
        if x:
            extend(i-1,cost+right[y][x-1],label)
        if x+1<w:
            extend(i+1,cost+right[y][x],label)
        if y:
            extend(i-w,cost+down[y-1][x],label)
        if y+1<h:
            extend(i+w,cost+down[y][x],label)
    region = np.frombuffer(labels,dtype=np.uint8).reshape(h,w)>0
    if min(w,h)>=8:
        region = expand_subject(small,region,sx,sy)
    return Image.fromarray(region.astype(np.uint8)*255).resize(source.size,Image.Resampling.BILINEAR)


def expand_subject(image,seed,sx,sy):
    """Recover differently coloured parts using local foreground/background colour statistics."""
    rgb = np.asarray(image.convert('RGB'),dtype=np.int32)//16
    codes = rgb[:,:,0]*256 + rgb[:,:,1]*16 + rgb[:,:,2]
    h,w = codes.shape
    y,x = np.ogrid[:h,:w]
    radius = ((x-sx)/(.46*w))**2 + ((y-sy)/(.52*h))**2
    # Estimate colours from the neighbourhood of the click and distant background.
    near = (radius<.8) | seed
    far = (radius>1.25) & ~seed
    if not far.any():
        return seed
    def histogram(area):
        counts = np.bincount(codes[area],minlength=4096).reshape(16,16,16).astype(float)
        padded = np.pad(counts,1)
        smooth = counts.copy()
        for axis in range(3):
            for side in (0,2):
                slices = [slice(1,17)]*3
                slices[axis] = slice(side,side+16)
                smooth += .25*padded[tuple(slices)]
        return (smooth.ravel()+.2)/(smooth.sum()+819.2)
    odds = histogram(near)[codes]/histogram(far)[codes]
    candidate = ((odds>1.8) & (radius<2.6)) | seed
    field = Image.fromarray(candidate.astype(np.uint8)*255).copy()
    ImageDraw.floodfill(field,(sx,sy),128)
    return np.asarray(field)==128


def cutout(source,mask):
    alpha = ImageChops.multiply(source.getchannel('A'),mask)
    box = alpha.getbbox()
    if box is None:
        raise ValueError(_tr('残す部分がありません。「追加」で被写体を指定してください。', 'Nothing selected. Use Add to mark the subject.'))
    result = source.crop(box)
    result.putalpha(alpha.crop(box))
    return result


class SubjectWindow(ToolWindow):
    def __init__(self,editor):
        self.mask = None
        self.last = None
        self.previous = None
        self.center = (.5,.5)
        self.zoom = 100
        self.pan_start = None
        self.warning = _tr('自動選択は正確でない場合があります。輪郭を確認してください。', 'Automatic selection may be inaccurate. Check the outline.')
        super().__init__(editor,_tr('被写体切り抜き', 'Cut out subject'),self.warning+_tr(' 残したい被写体の内側をクリックしてください。', ' Click inside the subject you want to keep.'))
        self.mode = tk.StringVar(self.win,_tr('被写体を選び直す', 'Reselect subject'))
        for text in (_tr('被写体を選び直す', 'Reselect subject'),_tr('追加', 'Add'),_tr('除外', 'Exclude')):
            ttk.Radiobutton(self.row,text=text,value=text,variable=self.mode).pack(side='left')
        ttk.Label(self.row,text=_tr('筆の太さ（画面上のpx）', 'Brush width (screen px)')).pack(side='left',padx=(10,2))
        self.brush = tk.StringVar(self.win,'18')
        SizeSlider(self.row,self.brush,80).pack(side='left')
        valid = self.win.register(lambda text:text=='' or (len(text)<=2 and text.isascii() and text.isdigit() and 1<=int(text)<=80))
        field = ttk.Entry(self.row,textvariable=self.brush,width=4,validate='key',validatecommand=(valid,'%P'))
        field.pack(side='left')
        field.bind('<FocusOut>',lambda e:self.brush.set(self.brush.get() or '18'))
        self.undo_button = self.button(_tr('取り消す', 'Undo'),self.undo)
        self.reset_button = self.button(_tr('元に戻る', 'Revert to original'),self.reset)
        self.apply = self.button(_tr('切り抜きを確定', 'Apply cutout'),lambda:self.commit(cutout(self.source,self.mask)))
        self.win.bind('<Control-z>',lambda e:self.undo())
        self.refresh_controls()

    def refresh_controls(self):
        self.apply.configure(state='normal' if self.mask is not None else 'disabled')
        self.reset_button.configure(state='normal' if self.mask is not None or self.zoom!=100 else 'disabled')
        self.undo_button.configure(state='normal' if self.previous is not None else 'disabled')
        self.hint.set(self.warning+(_tr(' 明るい部分が残ります。「追加」「除外」で調整します。', ' Bright areas are kept. Refine with Add and Exclude.') if self.mask is not None
                                   else _tr(' 残したい被写体の内側をクリックしてください。', ' Click inside the subject you want to keep.')))

    def remember_edit(self,copy_mask=False,view=False):
        mask = self.mask.copy() if copy_mask else self.mask
        self.previous = mask,self.mode.get(),(self.zoom,self.center) if view else None

    def undo(self):
        if self.previous is None:
            return
        self.mask,mode,view = self.previous
        self.last = self.previous = None
        self.mode.set(mode)
        if view:
            self.zoom,self.center = view
        self.update_view()

    def reset(self):
        self.remember_edit(view=True)
        self.mask = self.last = None
        self.mode.set(_tr('被写体を選び直す', 'Reselect subject'))
        self.zoom,self.center = 100,(.5,.5)
        self.update_view()

    def update_view(self):
        self.zoom_var.set(self.zoom)
        self.zoom_label.configure(text=f'{self.zoom}%')
        self.refresh_controls()
        self.render()

    def render(self):
        self.c.delete('all')
        self.photos.clear()
        cw,ch = max(1,self.c.winfo_width()),max(1,self.c.winfo_height())
        w,h = self.source.size
        self.geometry((0,0,w,h))
        # Only render pixels currently visible, even at maximum magnification.
        bounds = (max(0,-self.x/self.s),max(0,-self.y/self.s),
                  min(w,(cw-self.x)/self.s),min(h,(ch-self.y)/self.s))
        l,t,r,b = bounds
        size = max(1,round((r-l)*self.s)),max(1,round((b-t)*self.s))
        photo = self.source.resize(size,Image.Resampling.BILINEAR,box=bounds)
        if self.mask is None:
            self.show(photo,l,t)
            return
        photo = photo.convert('RGB')
        mask = self.mask.resize(size,Image.Resampling.BILINEAR,box=bounds)
        dark = Image.blend(photo,Image.new('RGB',size,'#142333'),.73)
        shown = Image.composite(photo,dark,mask)
        edge = ImageChops.subtract(mask.filter(ImageFilter.MaxFilter(3)),mask.filter(ImageFilter.MinFilter(3)))
        shown.paste('#53ffbd',(0,0,*size),edge)
        self.show(shown,l,t)

    def pixel(self,event):
        x,y = self.point(event)
        return min(self.source.width-1,x),min(self.source.height-1,y)

    def press(self,event):
        if not self.in_image(event):
            return
        point = self.pixel(event)
        if self.mask is None or self.mode.get()==_tr('被写体を選び直す', 'Reselect subject'):
            def select():
                mask = subject_mask(self.source,point)
                self.remember_edit()
                self.mask = mask
                self.mode.set(_tr('追加', 'Add'))
                self.refresh_controls()
                self.render()
            return self.safe(select)
        self.remember_edit(copy_mask=True)
        self.refresh_controls()
        self.last = point
        self.stroke(event)

    def stroke(self,event):
        if self.last is None:
            return
        point = self.pixel(event)
        add = self.mode.get()==_tr('追加', 'Add')
        width = max(1,round(int(self.brush.get() or 18)/self.s))
        ink = 255 if add else 0
        draw = ImageDraw.Draw(self.mask)
        draw.line([self.last,point],fill=ink,width=width)
        x,y = point
        l,t = x-width//2,y-width//2
        draw.ellipse((l,t,l+width-1,t+width-1),fill=ink)
        x0,y0 = self.canvas_xy(*self.last)
        x1,y1 = self.canvas_xy(*point)
        self.c.create_line(x0,y0,x1+.01,y1+.01,width=int(self.brush.get() or 18),capstyle='round',
                           fill='#49d59c' if add else '#ed7272')
        self.last = point

    def motion(self,event):
        self.stroke(event)

    def release(self,event):
        if self.last is not None:
            self.stroke(event)
            self.last = None
            self.render()
