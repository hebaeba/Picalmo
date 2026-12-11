"""RGBA editing primitives for joining, dividing, folding, painting and selection."""
from language import translate as _tr
import math
from PIL import Image, ImageChops, ImageColor, ImageDraw, ImageOps

from image_ops import target_size


def join_position(size, other, side, offset):
    w,h = size
    a,b = other
    if side in ('left','right'):
        return (-a if side=='left' else w, max(1-b,min(h-1,offset)))
    return (max(1-a,min(w-1,offset)), -b if side=='top' else h)


def join(image, other, side, offset):
    x,y = join_position(image.size,other.size,side,offset)
    l,t = min(x,0),min(y,0)
    w,h = max(image.width,x+other.width)-l,max(image.height,y+other.height)-t
    target_size((1,1),'px',w,h,False)
    result = Image.new('RGBA',(w,h))
    result.paste(image,(-l,-t))
    result.paste(other,(x-l,y-t))
    return result


def split_boxes(size, xc, yc):
    w,h = size
    xs = [0,*sorted({x for x in xc if 0<x<w}),w]
    ys = [0,*sorted({y for y in yc if 0<y<h}),h]
    return [(l,t,r,b) for t,b in zip(ys,ys[1:]) for l,r in zip(xs,xs[1:])]


def selection_shape(image,kind,points):
    if kind==_tr('自由選択', 'Freehand'):
        if len(set(points)) < 3:
            raise ValueError(_tr('輪郭をドラッグで囲んでください。', 'Drag around the outline.'))
        xs,ys = zip(*points)
        box = min(xs),min(ys),min(image.width,max(xs)+1),min(image.height,max(ys)+1)
    else:
        (x,y),(r,b) = points
        box = min(x,r),min(y,b),max(x,r),max(y,b)
    l,t,r,b = box
    if r<=l or b<=t:
        raise ValueError(_tr('選択範囲を広げてください。', 'Enlarge the selection.'))
    mask = Image.new('L',(r-l,b-t),255 if kind in (_tr('四角', 'Rectangle'),_tr('正方形', 'Square')) else 0)
    draw = ImageDraw.Draw(mask)
    if kind in (_tr('円・楕円', 'Ellipse'),_tr('正円', 'Circle')):
        draw.ellipse((0,0,r-l-1,b-t-1),fill=255)
    elif kind==_tr('自由選択', 'Freehand'):
        draw.polygon([(x-l,y-t) for x,y in points],fill=255)
    return box,mask


def selection(image,kind,points):
    box,mask = selection_shape(image,kind,points)
    part = image.crop(box)
    part.putalpha(ImageChops.multiply(part.getchannel('A'),mask))
    return part


def paint(image, mode, action, points, diameter, color):
    """Modify a private working image, never the editor's source image."""
    ink = (0,0,0,0) if mode==_tr('消しゴム', 'Eraser') else ImageColor.getcolor(color,'RGBA')
    if action==_tr('画像全体', 'Whole image'):
        image.paste(ink,(0,0,*image.size))
    elif action==_tr('同じ色の連続領域', 'Contiguous color'):
        ImageDraw.floodfill(image,points[0],ink)
    else:
        draw = ImageDraw.Draw(image)
        if len(points)>1:
            draw.line(points,fill=ink,width=diameter,joint='curve')
        for x,y in (points[0],points[-1]):
            if diameter==1:
                draw.point((x,y),fill=ink)
            else:
                l,t = x-diameter//2,y-diameter//2
                draw.ellipse((l,t,l+diameter-1,t+diameter-1),fill=ink)


def page_curl(image,corner,end,background=None):
    """Fold the corner across the perpendicular bisector of its drag segment."""
    w,h = image.size
    cx,cy = corner
    dx,dy = end[0]-cx,end[1]-cy
    distance = math.hypot(dx,dy)
    if distance < 1:
        return image.copy()
    nx,ny = dx/distance,dy/distance
    half = distance/2
    def signed(p):
        return (p[0]-cx)*nx+(p[1]-cy)*ny-half
    rect = [(0,0),(w,0),(w,h),(0,h)]
    fold = []
    for a,b in zip(rect,rect[1:]+rect[:1]):
        u,v = signed(a),signed(b)
        if u<=0:
            fold.append(a)
        if (u<0<v) or (v<0<u):
            f = u/(u-v)
            fold.append((a[0]+f*(b[0]-a[0]),a[1]+f*(b[1]-a[1])))
    if len(fold)<3:
        return image.copy()
    face = [(x-2*signed((x,y))*nx,y-2*signed((x,y))*ny) for x,y in fold]
    out = image.copy()
    clear = ImageDraw.Draw(out)
    clear.polygon(fold,fill=ImageColor.getcolor(background,'RGBA') if background else (0,0,0,0))
    l = max(0,math.floor(min(x for x,y in face)))
    t = max(0,math.floor(min(y for x,y in face)))
    r = min(w,math.ceil(max(x for x,y in face))+1)
    b = min(h,math.ceil(max(y for x,y in face))+1)
    if l>=r or t>=b:
        return out
    size = (r-l,b-t)
    # Reflection is its own inverse; sample the source's ink and alpha for the underside.
    d = signed((l,t))
    affine = (1-2*nx*nx,-2*nx*ny,l-2*nx*d,-2*nx*ny,1-2*ny*ny,t-2*ny*d)
    underside = image.transform(size,Image.Transform.AFFINE,affine,Image.Resampling.BILINEAR)
    alpha = underside.getchannel('A')
    mask = Image.new('L',size)
    ImageDraw.Draw(mask).polygon([(x-l,y-t) for x,y in face],fill=255)
    underside = Image.blend(underside.convert('RGB'),Image.new('RGB',size,'#fff8ed'),.78)
    # A smooth shadow/highlight across the bend, using a 256-sample tonal ramp.
    ramp = Image.new('L',(256,1))
    ramp.putdata([round(197+53*math.sin(i/255*math.pi)-6*i/255) for i in range(256)])
    slope = 254/half
    shade = ramp.transform(size,Image.Transform.AFFINE,(nx*slope,ny*slope,d*slope,0,0,0.5),
                           Image.Resampling.BILINEAR,fillcolor=201)
    underside = ImageChops.multiply(underside,shade.convert('RGB')).convert('RGBA')
    underside.putalpha(ImageChops.multiply(mask,alpha))
    out.alpha_composite(underside,(l,t))
    return out

def transform_area(image,area,operation):
    if area is None:
        return operation(image)
    box,mask = area
    patch = image.crop(box)
    patch.putalpha(ImageChops.multiply(patch.getchannel('A'),mask))
    rotated = operation(patch)
    layer = Image.new('RGBA',patch.size)
    layer.paste(rotated,((patch.width-rotated.width)//2,(patch.height-rotated.height)//2))
    out = image.copy()
    out.paste(layer,box,mask)
    return out


def paint_area(image,area,mode,action,points,diameter,color):
    if area is None:
        paint(image,mode,action,points,diameter,color)
        return
    box,mask = area
    patch = image.crop(box)
    local = [(x-box[0],y-box[1]) for x,y in points]
    if action==_tr('同じ色の連続領域', 'Contiguous color'):
        x,y = local[0]
        if not (0<=x<mask.width and 0<=y<mask.height and mask.getpixel((x,y))):
            return
        # A binary mask limits flood connectivity as well as the output.
        seed = patch.getpixel((x,y))
        channels = [band.point([255 if v==target else 0 for v in range(256)])
                    for band,target in zip(patch.split(),seed)]
        connected = mask.copy()
        for channel in channels:
            connected = ImageChops.darker(connected,channel)
        ImageDraw.floodfill(connected,(x,y),128)
        ink = (0,0,0,0) if mode==_tr('消しゴム', 'Eraser') else ImageColor.getcolor(color,'RGBA')
        image.paste(ink,box,connected.point(lambda v:255 if v==128 else 0))
    else:
        paint(patch,mode,action,local,diameter,color)
        image.paste(patch,box,mask)
