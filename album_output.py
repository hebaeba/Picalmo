"""Publish the HTML album, its offline PDF resources and the initial PDF together."""
from language import translate as _tr
import base64
import io
import json
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

import album
import engine


def white(image):
    result = Image.new('RGB',image.size,'white')
    result.paste(image,mask=image.getchannel('A'))
    return result


def write_outputs(project, folder, name, progress, cancelled):
    items = album.ordered(project)
    title = project['title']
    font_path = engine.default_font()
    font = ImageFont.truetype(font_path,32) if font_path else ImageFont.load_default(size=32)
    assets = folder/'pdf-images.js'
    pdf = folder/(name+'.pdf')
    total = len(items)
    # A4 at 150 dpi. The same 90% print scale is used by the HTML view.
    scale = 150 / 96 * .9
    card_w = round(int(project['thumb_width']) * scale)
    card_h = round(int(project['thumb_height']) * scale)
    gap = 20
    columns = max(1, (1100 + gap) // (card_w + gap))
    left = (1240 - columns * card_w - (columns - 1) * gap) // 2
    sheet = None
    pages_written = 0
    with assets.open('w',encoding='ascii') as stream:
        stream.write('window.albumPdfImages = [\n')
        for idx,item in enumerate(items):
            if cancelled(): raise InterruptedError(_tr('中止しました。', 'Cancelled.'))
            if item['kind']=='video':
                with Image.open(folder/'thumbs'/f'{idx+1:05d}.png') as video:
                    im = white(video.convert('RGBA'))
            else:
                im = white(album.thumbnail(item['path'],'image',(1120,740),item.get('rotation',0)))
            jpeg = io.BytesIO()
            im.save(jpeg,'JPEG',quality=87)
            encoded = base64.b64encode(jpeg.getvalue()).decode('ascii')
            stream.write((',' if idx else '')+json.dumps('data:image/jpeg;base64,'+encoded)+'\n')
            col = idx % columns
            if sheet is None:
                sheet = Image.new('RGB',(1240,1754),'white')
                y = 70
                if pages_written == 0:
                    draw = ImageDraw.Draw(sheet)
                    width = max(1,draw.textlength(title,font=font))
                    heading = font
                    if width>1100 and font_path:
                        heading = ImageFont.truetype(font_path,max(1,int(32*1100/width)))
                    draw.text((620,y),title,font=heading,fill='#222222',anchor='mt')
                    y += 80
            im.thumbnail((card_w,card_h),Image.Resampling.LANCZOS)
            x = left + col * (card_w + gap)
            sheet.paste(im,(x+(card_w-im.width)//2,y+(card_h-im.height)//2))
            if col == columns-1 or idx+1 == total:
                y += card_h + gap
                if y+card_h > 1684 or idx+1 == total:
                    sheet.save(pdf,format='PDF',resolution=150,append=pages_written>0,title=title,quality=89)
                    pages_written += 1
                    sheet = None
            progress(total+idx+1,2*total)
        stream.write('];\n')
    script = Path(__file__).with_name(_tr('album_pdf_browser.js','album_pdf_browser.en.js'))
    (folder/'album-pdf.js').write_bytes(script.read_bytes())
    index = folder/'index.html'
    html = index.read_text(encoding='utf-8')
    (folder/'club.css').write_text('/* Optional album styles */\n',encoding='utf-8')
    html = html.replace('</head>', '  <link rel="stylesheet" href="club.css">\n</head>', 1)
    html = html.replace('<body>\n<header>', '<body>\n<!-- Custom header -->\n<header id="title">', 1)
    html = html.replace('<span id="note-status"', _tr('<button id="print-album" type="button">アルバムを印刷</button>\n  <button id="save-pdf" type="button">PDFに保存</button>\n  <span id="note-status"', '<button id="print-album" type="button">Print album</button>\n  <button id="save-pdf" type="button">Save as PDF</button>\n  <span id="note-status"'),1) if 'id="print-album"' not in html else html
    html = html.replace('</body>', '<script src="album-pdf.js"></script>\n</body>', 1)
    index.write_text(html,encoding='utf-8')


def export(project,target,progress,cancelled):
    target=Path(target).resolve()
    if target.exists():raise FileExistsError(_tr('同名のフォルダーがあります。', 'A folder with this name exists.'))
    with tempfile.TemporaryDirectory(prefix='.photoscan-',dir=target.parent) as tmp:
        folder=Path(tmp)/target.name
        album.export(project,folder,lambda i,n:progress(i,2*n),cancelled)
        write_outputs(project,folder,target.name,progress,cancelled)
        if cancelled():raise InterruptedError(_tr('中止しました。', 'Cancelled.'))
        if target.exists():raise FileExistsError(_tr('同名のフォルダーがあります。', 'A folder with this name exists.'))
        folder.rename(target)
    return target/'index.html'
