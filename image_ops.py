"""Pixel operations for the still-image workspace. All documents are RGBA."""
from language import translate as _tr
import io
import math
import os
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont, ImageOps


def read_image(path):
    with Image.open(path) as source:
        return ImageOps.exif_transpose(source).convert('RGBA')


def adjust(image, values, preview_scale=1):
    brightness, contrast, blur, sharpness, softness = values[:5]
    alpha = image.getchannel('A')
    rgb = image.convert('RGB')
    if len(values)>5 and values[5]:
        # Lift shadows with a luminance mask. Leave the brightest quarter unchanged.
        strength=values[5]/100
        mask=rgb.convert('L').point([round(255*strength*max(0,1-i/192)**1.45) for i in range(256)])
        curve=[round(255*(i/255)**0.52) for i in range(256)]
        rgb=Image.composite(rgb.point(curve*3),rgb,mask)
    for factor, enhancer in ((brightness, ImageEnhance.Brightness),
                             (contrast, ImageEnhance.Contrast),
                             (sharpness, ImageEnhance.Sharpness)):
        if factor != 100:
            rgb = enhancer(rgb).enhance(factor / 100)
    if blur:
        rgb = rgb.filter(ImageFilter.GaussianBlur(blur * preview_scale))
    if softness:
        soft = rgb.filter(ImageFilter.GaussianBlur(4 * preview_scale))
        rgb = Image.blend(rgb, soft, softness / 100)
    rgb.putalpha(alpha)
    return rgb


def target_size(original, unit, width, height, keep_ratio):
    w, h = original
    if unit == '%':
        scale = float(width) / 100
        if not math.isfinite(scale) or scale <= 0:
            raise ValueError(_tr('倍率には正の数を指定してください。', 'Enter a positive scale.'))
        w, h = w * scale, h * scale
    else:
        width, height = int(width), int(height)
        if min(width,height) < 1:
            raise ValueError(_tr('縦横のサイズには正の整数を指定してください。', 'Enter positive integer dimensions.'))
        if keep_ratio:
            scale = min(width/w, height/h)
            w, h = w * scale, h * scale
        else:
            w, h = width, height
    result = max(1,round(w)), max(1,round(h))
    if Image.MAX_IMAGE_PIXELS and math.prod(result) > Image.MAX_IMAGE_PIXELS:
        raise ValueError(_tr('出力サイズが大きすぎます。幅・高さまたは倍率を小さくしてください。', 'Output too large. Reduce the dimensions or scale.'))
    return result


def rotate(image, clockwise):
    angle = float(clockwise)
    if not math.isfinite(angle):
        raise ValueError(_tr('回転角度を数値で指定してください。', 'Enter a numeric rotation angle.'))
    return image.rotate(-angle % 360, Image.Resampling.BICUBIC, expand=True,
                        fillcolor=(0,0,0,0))


def shape(image, box, kind, fill, outline, thickness):
    result = image.copy()
    x, y, right, bottom = box
    right -= 1
    bottom -= 1
    draw = ImageDraw.Draw(result)
    points = (x,y,right,bottom)
    if kind == _tr('三角', 'Triangle'):
        points = [((x+right)//2,y),(right,bottom),(x,bottom)]
    painter = {_tr('正方形', 'Square'):draw.rectangle,_tr('正円', 'Circle'):draw.ellipse,_tr('四角', 'Rectangle'):draw.rectangle,_tr('円・楕円', 'Ellipse'):draw.ellipse,_tr('三角', 'Triangle'):draw.polygon}[kind]
    painter(points,fill=fill,outline=outline,width=thickness)
    return result


FORMATS = {'.png':'PNG','.jpg':'JPEG','.jpeg':'JPEG','.gif':'GIF','.webp':'WEBP'}


def suggested_path(path):
    path = Path(path)
    number = 1
    while True:
        proposal = path.with_name(f'{path.stem}({number}){path.suffix}')
        if not proposal.exists():
            return proposal
        number += 1


def encode(image, path, fmt, compression=None):
    alpha = image.getchannel('A')
    transparent = alpha.getextrema()[0] < 255
    options = {}
    if fmt=='JPEG':
        if transparent:
            raise ValueError(_tr('透明部分があります。PNG・GIF・WebPを選んでください。', 'Transparency detected. Choose PNG, GIF or WebP.'))
        image = image.convert('RGB')
        options['quality'] = 95 if compression is None else 100-compression
    elif fmt=='GIF':
        # GIF has binary transparency. Reserve palette index 255 for transparent pixels.
        image = image.convert('RGB').quantize(colors=255 if transparent else 256)
        if transparent:
            image.paste(255, mask=alpha.point(lambda v: 255 if v<128 else 0))
            options.update(transparency=255,optimize=False)
    elif fmt=='WEBP':
        options['lossless'] = compression is None
        if compression is not None:
            options['quality'] = 100-compression
    image.save(path,format=fmt,**options)


def encode_bytes(image,fmt,compression):
    stream = io.BytesIO()
    encode(image,stream,fmt,compression)
    return stream.getvalue()


def save_image(image,path,overwrite=False,*,encoded=None):
    path = Path(path)
    fmt = FORMATS.get(path.suffix.lower())
    if not fmt:
        raise ValueError(_tr('PNG、JPEG、GIF、WebPのいずれかを指定してください。', 'Choose PNG, JPEG, GIF or WebP.'))
    with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as stream:
        temp = Path(stream.name)
    try:
        if encoded is None:
            encode(image,temp,fmt)
        else:
            temp.write_bytes(encoded)
        if overwrite:
            os.replace(temp,path)
        else:
            # Reserve the destination atomically, including on drives without hard links.
            with path.open('xb'):
                pass
            try:
                os.replace(temp,path)
            except OSError:
                path.unlink(missing_ok=True)
                raise
    finally:
        temp.unlink(missing_ok=True)


def linked_size(original,axis,value):
    w,h=original
    value=int(value)
    if value<1:
        raise ValueError(_tr('幅・高さには正の整数を指定してください。', 'Enter positive integers for width and height.'))
    if axis=='w':
        return value,max(1,round(value*h/w))
    return max(1,round(value*w/h)),value


def oriented_size(path):
    """Dimensions after the same EXIF correction as read_image."""
    with Image.open(path) as source:
        w,h = source.size
        return (h,w) if source.getexif().get(274,1) in (5,6,7,8) else (w,h)


def quarter_turn(image, turns):
    """Clockwise quarter turns; no resampling or transparent margins."""
    method = {1:Image.Transpose.ROTATE_270,2:Image.Transpose.ROTATE_180,
              3:Image.Transpose.ROTATE_90}.get(turns % 4)
    return image.transpose(method) if method is not None else image


def batch_size(original, args, axis=None):
    unit,width,height,keep_ratio = args
    if unit == 'px' and axis:
        if axis == 'long':
            axis = 'w' if original[0]>=original[1] else 'h'
            value = width
        else:
            value = width if axis=='w' else height
        return target_size(original,'px',*linked_size(original,axis,value),False)
    return target_size(original,unit,width,height,keep_ratio)


def prepare_batch_image(path, turns, args, axis=None):
    image = quarter_turn(read_image(path),turns)
    size = batch_size(image.size,args,axis)
    return image if image.size == size else image.resize(size,Image.Resampling.LANCZOS)


def text_stamp(text,font_path,size,fill,outline,stroke):
    font = ImageFont.truetype(font_path,size) if font_path else ImageFont.load_default(size=size)
    measuring = ImageDraw.Draw(Image.new('L',(1,1)))
    l,t,r,b = measuring.multiline_textbbox((0,0),text,font=font,stroke_width=stroke)
    size = target_size((1,1),'px',max(1,r-l),max(1,b-t),False)
    stamp = Image.new('RGBA',size)
    ImageDraw.Draw(stamp).multiline_text((-l,-t),text,font=font,fill=fill,stroke_width=stroke,stroke_fill=outline)
    return stamp
