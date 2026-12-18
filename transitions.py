"""RGB frame transitions. All motion depends only on normalized frame time."""
import math
import random
import numpy as np
from PIL import Image, ImageDraw
from language import translate as tr


def reveal(previous, following, t, direction, roll):
    # Work along the horizontal axis, rolling toward the right.
    vertical = direction in (tr('上', 'Up'), tr('下', 'Down'))
    reverse = direction in (tr('上', 'Up'), tr('左', 'Left'))
    if vertical:
        previous = previous.swapaxes(0, 1)
        following = following.swapaxes(0, 1)
    if reverse:
        previous = previous[:, ::-1]
        following = following[:, ::-1]
    width = previous.shape[1]
    out = following.copy()
    if roll:
        edge = round(width * t)
        out[:, edge:] = previous[:, edge:]
        # A curved reflection of the lifted edge, shaded across the cylinder.
        radius = min(edge, width-edge, max(1, round(width*.047)))
        if radius:
            x = np.linspace(-1, 1, 2*radius, dtype=np.float32)
            source = edge-1 - np.rint((np.arcsin(x)/np.pi+.5)*(radius-1)).astype(int)
            shade = .42 + .52*np.sqrt(1-x*x)
            shine = 78*np.exp(-((x+.3)/.27)**2)
            strip = previous[:, source]*shade[None,:,None] + shine[None,:,None]
            out[:, edge-radius:edge+radius] = np.minimum(255,strip)
    else:
        shift = round(width*t/2)
        half = width//2
        if shift < half:
            out[:, :half-shift] = previous[:, shift:half]
        if half+shift < width:
            out[:, half+shift:] = previous[:, half:width-shift]
    if reverse:
        out = out[:, ::-1]
    if vertical:
        out = out.swapaxes(0, 1)
    return np.ascontiguousarray(out)


def shards(width, height):
    rng = random.Random(1741)
    cols, rows = (8,5) if width >= height else (5,8)
    def vertex(i,n,size):
        offset = rng.uniform(-.32,.32) if 0 < i < n else 0
        return round((i+offset)*(size-1)/n)
    grid = [[(vertex(i,cols,width),vertex(j,rows,height)) for i in range(cols+1)]
            for j in range(rows+1)]
    for j in range(rows):
        for i in range(cols):
            a,b = grid[j][i:i+2]
            c,d = grid[j+1][i:i+2]
            triangles = ((a,b,c),(b,c,d)) if rng.random()<.5 else ((a,b,d),(a,c,d))
            for points in triangles:
                x = sum(p[0] for p in points)/3/width-.5
                y = sum(p[1] for p in points)/3/height-.5
                angle = math.atan2(y,x)+rng.uniform(-.42,.42)
                yield points, math.hypot(x,y), angle, rng.uniform(1.5,2.2), rng.uniform(-135,135)


def shatter(previous, following, t):
    height,width = previous.shape[:2]
    original = Image.fromarray(previous)
    pieces = shards(width,height)
    if t < .24:
        result = original.copy()
        pen = ImageDraw.Draw(result)
        stroke = max(1,round(min(width,height)/650))
        for points,distance,*_ in pieces:
            if distance < t*3:
                pen.line((*points,points[0]),fill='#18202a',width=stroke*2)
                pen.line((*points,points[0]),fill='#edf6ff',width=stroke)
        return np.asarray(result)
    result = Image.fromarray(following)
    progress = (t-.24)/.76
    for points,distance,angle,speed,spin in pieces:
        xs,ys = zip(*points)
        left,top = min(xs),min(ys)
        box = (left,top,max(xs)+1,max(ys)+1)
        travel = progress**1.45*speed
        dx = round(width*math.cos(angle)*travel)
        dy = round(height*(math.sin(angle)*travel+.26*progress**2))
        if left+dx>=width or top+dy>=height or box[2]+dx<=0 or box[3]+dy<=0:
            continue
        piece = original.crop(box)
        mask = Image.new('L',piece.size)
        ImageDraw.Draw(mask).polygon([(x-left,y-top) for x,y in points],fill=255,outline=0)
        piece.putalpha(mask)
        rotated = piece.rotate(spin*progress, resample=Image.Resampling.BILINEAR, expand=True)
        x = left+dx - (rotated.width-piece.width)//2
        y = top+dy - (rotated.height-piece.height)//2
        result.paste(rotated,(x,y),rotated)
    return np.asarray(result)
