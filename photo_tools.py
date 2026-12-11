"""Photo corrections and interactive tools for the image editor."""
from language import translate as _tr
import math
import tkinter as tk
from tkinter import ttk

import numpy as np
from PIL import Image, ImageDraw, ImageOps, ImageFilter
from region_tools import ToolWindow
from region_ops import transform_area

RATIOS = {_tr('自由', 'Free'): None, _tr('L判', 'L print'): 127/89, _tr('2L判', '2L print'): 178/127, _tr('はがき', 'Postcard'): 148/100,
          _tr('正方形', 'Square'): 1, '16:9': 16/9}


def ratio_box(start, end, ratio, size):
    x, y = start
    dx, dy = end[0]-x, end[1]-y
    if ratio:
        width = min(max(abs(dx), abs(dy)*ratio), size[0]-x if dx >= 0 else x,
                    (size[1]-y if dy >= 0 else y)*ratio)
        dx = round(width) * (1 if dx >= 0 else -1)
        dy = round(width/ratio) * (1 if dy >= 0 else -1)
    return min(x,x+dx), min(y,y+dy), max(x,x+dx), max(y,y+dy)


def correct_color(image, automatic, sample):
    if not automatic and sample is None:
        return image
    rgb = image.convert('RGB')
    alpha = image.getchannel('A')
    if sample:
        mean = sum(sample)/3
        channels = [channel.point([min(255, round(v*mean/max(1,ref))) for v in range(256)])
                    for channel, ref in zip(rgb.split(), sample)]
        rgb = Image.merge('RGB', channels)
    if automatic:
        rgb = ImageOps.autocontrast(rgb, cutoff=0.5, mask=alpha, preserve_tone=sample is not None)
    rgb.putalpha(alpha)
    return rgb


def straighten(image, angle, trim):
    result = image.rotate(angle, Image.Resampling.BICUBIC, expand=True)
    if trim and abs(angle)>1e-8:
        # Largest centered rectangle of the original aspect ratio inside the rotation.
        a = math.radians(angle)
        c, s = abs(math.cos(a)), abs(math.sin(a))
        w,h = image.size
        factor = min(w/(w*c+h*s), h/(w*s+h*c))
        nw,nh = max(1,int(w*factor)), max(1,int(h*factor))
        x,y = (result.width-nw)//2,(result.height-nh)//2
        result = result.crop((x,y,x+nw,y+nh))
    return result


class StraightenWindow(ToolWindow):
    def __init__(self,editor,area=None):
        self.area=area
        self.points=[]
        self.active=None
        super().__init__(editor,_tr('線を引いて傾き補正', 'Straighten with a line'),_tr('水平または垂直にしたい辺に沿ってドラッグしてください。', 'Drag along an edge that should be horizontal or vertical.'))
        self.axis=self.choice([_tr('水平にする', 'Make horizontal'),_tr('垂直にする', 'Make vertical')])
        self.trim=self.choice([_tr('余白を自動で切り抜く', 'Auto-crop margins'),_tr('余白を透明で残す', 'Keep transparent margins')])
        self.button(_tr('指定を取り消す', 'Undo selection'),self.clear)
        self.apply=self.button(_tr('補正を確定', 'Apply correction'),self.finish)
        self.apply.configure(state='disabled')

    def clear(self):
        self.points.clear()
        self.active = None
        self.render()

    def render(self):
        super().render()
        pts = [self.canvas_xy(*point) for point in self.points]
        if len(pts)>1:
            self.c.create_line(*pts,fill='#00ffff',width=2)
        for i,(x,y) in enumerate(pts,1):
            self.c.create_oval(x-4,y-4,x+4,y+4,fill='white')
            self.c.create_text(x+9,y+9,text=str(i),fill='#ffde00')
        self.apply.configure(state='normal' if len(pts)==2 else 'disabled')

    def press(self,event):
        if not self.in_image(event):
            return
        pt = self.point(event)
        self.points=[pt,pt]
        self.active=1
        self.render()

    def motion(self,event):
        if self.active is not None:
            self.points[self.active] = self.point(event)
            self.render()

    def release(self,event):
        self.motion(event)
        self.active = None

    def finish(self):
        (x,y),(u,v) = self.points
        if math.hypot(u-x,v-y)<2:
            raise ValueError(_tr('基準となる線を引いてください。', 'Draw a reference line.'))
        angle = math.degrees(math.atan2(v-y,u-x))
        if self.axis.get()==_tr('垂直にする', 'Make vertical'):
            angle -= 90
        angle = (angle+90)%180-90
        result = transform_area(self.source,self.area,lambda im:straighten(im,angle,self.trim.get().startswith(_tr('余白を自動', 'Auto-crop'))))
        self.commit(result)


def heal_stroke(image, points, diameter):
    """Fill a local brush mask from nearby unmasked pixels at increasing radii."""
    pad = 3*diameter+4
    xs,ys = zip(*points)
    box = (max(0,min(xs)-pad), max(0,min(ys)-pad),
           min(image.width,max(xs)+pad+1), min(image.height,max(ys)+pad+1))
    patch = image.crop(box)
    mask = Image.new('L',patch.size)
    draw = ImageDraw.Draw(mask)
    line = [(x-box[0],y-box[1]) for x,y in points]
    if len(line)>1:
        draw.line(line,fill=255,width=diameter,joint='curve')
    r = (diameter-1)/2
    for x,y in (line[0],line[-1]):
        draw.ellipse((x-r,y-r,x+r,y+r),fill=255)
        draw.point((x,y),fill=255)
    target = np.asarray(mask)>0
    alpha = np.asarray(patch.getchannel('A'))
    valid = (~target) & (alpha>0)
    if not valid.any():
        return
    rgb = np.array(patch.convert('RGB'))
    weights = Image.fromarray(valid.astype('uint8')*255)
    colors = Image.fromarray(rgb * valid[:,:,None])
    remaining = target.copy()
    for radius in (max(2,diameter//3),diameter,2*diameter):
        weight = np.asarray(weights.filter(ImageFilter.BoxBlur(radius)))
        use = remaining & (weight>12)
        if use.any():
            color = np.asarray(colors.filter(ImageFilter.BoxBlur(radius)))
            rgb[use] = np.clip(color[use].astype(float)*255/weight[use,None],0,255)
            remaining[use] = False
        if not remaining.any():
            break
    fixed = Image.fromarray(rgb)
    fixed.putalpha(patch.getchannel('A'))
    image.paste(fixed,box)


class RepairWindow(ToolWindow):
    def __init__(self,editor):
        super().__init__(editor,_tr('ごみ・傷の修復', 'Remove dust and scratches'),_tr('点状のごみはクリック、細い傷は傷に沿ってドラッグしてください。', 'Click a speck or drag along a scratch.'))
        self.work = self.source.copy()
        self.points = []
        self.previous = None
        self.size = tk.IntVar(self.win,12)
        ttk.Label(self.row,text=_tr('筆の直径（px）', 'Brush diameter (px)')).pack(side='left')
        tk.Scale(self.row,from_=1,to=120,orient='horizontal',variable=self.size).pack(side='left')
        self.button(_tr('ひと筆戻す', 'Undo stroke'),self.undo_stroke)
        self.button(_tr('修復を確定', 'Apply repair'),lambda:self.commit(self.work))

    def render(self):
        self.c.delete('all')
        self.photos.clear()
        self.geometry((0,0,*self.work.size))
        self.show_visible(self.work)

    def undo_stroke(self):
        if self.previous:
            self.work,self.previous = self.previous,None
            self.render()

    def press(self,event):
        if self.in_image(event):
            self.points=[self.point(event)]
            self.motion(event)

    def motion(self,event):
        if self.points:
            pt = self.point(event)
            self.c.create_line(*self.canvas_xy(*self.points[-1]),*self.canvas_xy(*pt),
                               fill='#36dfff',width=max(2,self.size.get()*self.s),capstyle='round')
            self.points.append(pt)

    def release(self,event):
        if self.points:
            self.points.append(self.point(event))
            self.previous = self.work.copy()
            heal_stroke(self.work,self.points,self.size.get())
            self.points.clear()
            self.render()


def tilt_plane(image, horizontal, vertical):
    """Project a tilted photo plane, centred and fully inside its original canvas."""
    if not (horizontal or vertical):
        return image
    w,h=image.size
    # Homogeneous coordinates in units of half-width and half-height. Limit the
    # perspective terms so that even the nearest corner stays in front of the eye.
    dx,dy=math.sin(horizontal)*.38,math.sin(vertical)*.38
    norm=np.array([[2/w,0,-1],[0,2/h,-1],[0,0,1]])
    project=np.array([[math.cos(horizontal),0,0],[0,math.cos(vertical),0],[-dx,-dy,1]])
    matrix=np.linalg.inv(norm)@project@norm
    corners=matrix@np.array([[0,w,w,0],[0,0,h,h],[1,1,1,1]])
    xs,ys=corners[:2]/corners[2]
    factor=min(w/(xs.max()-xs.min()),h/(ys.max()-ys.min()))
    center=np.array([[factor,0,(w-factor*(xs.max()+xs.min()))/2],
                     [0,factor,(h-factor*(ys.max()+ys.min()))/2],[0,0,1]])
    inverse=np.linalg.inv(center@matrix)
    coeff=(inverse/inverse[2,2]).flatten()[:8]
    return image.transform((w,h),Image.Transform.PERSPECTIVE,coeff,Image.Resampling.BICUBIC)


class PerspectiveWindow(ToolWindow):
    def __init__(self,editor):
        self.angles=(0.,0.)
        super().__init__(editor,_tr('台形補正', 'Perspective correction'),_tr('画像の上で押し、手前に起こしたい方向へドラッグします。マウスを離してから再調整できます。', 'Drag on the image toward you to tilt it. Release to adjust again.'))
        self.button(_tr('最初の角度に戻す', 'Reset angle'),self.reset)
        self.button(_tr('決定', 'OK'),lambda:self.commit(tilt_plane(self.source,*self.angles)))

    def reset(self):
        self.start=None
        self.angles=(0.,0.)
        self.render()

    def render(self):
        self.c.delete('all')
        self.photos.clear()
        self.geometry((0,0,*self.source.size))
        self.show_visible(tilt_plane(self.preview(self.source),*self.angles),extent=self.source.size)
        x0,y0=self.canvas_xy(0,0)
        x1,y1=self.canvas_xy(*self.source.size)
        for i in range(1,5):
            x=x0+(x1-x0)*i/5
            y=y0+(y1-y0)*i/5
            self.c.create_line(x,y0,x,y1,fill='#aab5ba',dash=(2,5))
            self.c.create_line(x0,y,x1,y,fill='#aab5ba',dash=(2,5))

    def press(self,event):
        if self.in_image(event):
            self.start=(event.x,event.y,*self.angles)

    def motion(self,event):
        if self.start is None:
            return
        x,y,a,b=self.start
        def limit(v):
            return max(-1.05,min(1.05,v))
        self.angles=(limit(a+2*(event.x-x)/(self.source.width*self.s)),
                     limit(b+2*(event.y-y)/(self.source.height*self.s)))
        self.render()

    def release(self,event):
        self.motion(event)
        self.start=None
