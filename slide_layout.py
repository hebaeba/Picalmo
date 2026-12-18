"""Photo sheets and normalized camera paths shared by preview and export."""
import math
from statistics import median
from PIL import Image, ImageDraw


def layout(scene, project, moving):
    photos = scene['photos']
    count = len(photos)
    width, height = project['width'], project['height']
    if moving and count == 1:
        w,h = photos[0]['w'],photos[0]['h']
        return (w,h), [(0,0,w,h)]
    typical = median(photo['w']/photo['h'] for photo in photos)
    # Favor large thumbnails and penalize empty cells in the final row.
    def score(cols):
        rows = math.ceil(count/cols)
        return min(width/cols/typical, height/rows), -rows*cols
    columns = max(range(1,count+1),key=score)
    rows = math.ceil(count/columns)
    if moving:
        # Keep useful detail at each stop without allocating an unbounded panorama.
        scale = min(1, math.sqrt(16000000/(width*height*rows*columns)))
        width = max(columns,round(width*scale*columns))
        height = max(rows,round(height*scale*rows))
    cell_w,cell_h = width/columns,height/rows
    gap = min(project['gap'], min(cell_w,cell_h)*.5)
    boxes = []
    for i,photo in enumerate(photos):
        row,col = divmod(i,columns)
        occupied = min(columns,count-row*columns)
        cx = (col+.5+(columns-occupied)/2)*cell_w
        cy = (row+.5)*cell_h
        factor = min((cell_w-gap*(columns>1))/photo['w'],
                     (cell_h-gap*(rows>1))/photo['h'])
        w,h = max(1,round(photo['w']*factor)),max(1,round(photo['h']*factor))
        boxes.append((round(cx-w/2),round(cy-h/2),w,h))
    return (width,height), boxes


def frame_ratio(project, circle):
    return 1 if circle else project['width']/project['height']


def constrain(point, size, ratio):
    # Centers and widths are stored relative to the sheet, independent of preview size.
    x,y,width = point
    limit = min(1,ratio*size[1]/size[0])
    width = max(limit/100,min(width,limit))
    height = width*size[0]/(ratio*size[1])
    return [max(width/2,min(1-width/2,x)),max(height/2,min(1-height/2,y)),width]


def photo_points(scene,project,circle):
    size,boxes = layout(scene,project,True)
    ratio = frame_ratio(project,circle)
    points = []
    for x,y,w,h in boxes:
        width = min(w,h*ratio)
        points.append([(x+w/2)/size[0],(y+h/2)/size[1],width/size[0]])
    if len(points)==1:
        x,y,w = points[0]
        points.append([x,y,w*.7])
    return points


def position(points, progress):
    # Pause briefly at each photo and ease into the next one.
    location = progress*(len(points)-1)
    index = min(int(location),len(points)-2)
    fraction = max(0,min(1,(location-index-.15)/.7))
    fraction = fraction*fraction*(3-2*fraction)
    return [a+(b-a)*fraction for a,b in zip(points[index],points[index+1])]


def render(sheet, point, size, background, circle, mask=None):
    w,h = size
    target = (min(w,h),)*2 if circle else size
    ratio = target[0]/target[1]
    x,y,width = constrain(point,sheet.size,ratio)
    cx,cy = x*sheet.width,y*sheet.height
    dx = width*sheet.width/2
    dy = dx/ratio
    crop = sheet.transform(target,Image.Transform.EXTENT,(cx-dx,cy-dy,cx+dx,cy+dy),
                           Image.Resampling.BILINEAR)
    if not circle:
        return crop
    frame = Image.new('RGB',size,background)
    if mask is None:
        mask = Image.new('L',target)
        ImageDraw.Draw(mask).ellipse((0,0,target[0]-1,target[1]-1),fill=255)
    frame.paste(crop,((w-target[0])//2,(h-target[1])//2),mask)
    return frame
