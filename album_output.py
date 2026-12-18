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
    assets = folder/'pdf-images.js'
    pdf = folder/(name+'.pdf')
    total = len(items)
    with assets.open('w',encoding='ascii') as stream:
        stream.write('window.albumPdfImages = [\n')
        for idx,item in enumerate(items):
            if cancelled(): raise InterruptedError(_tr('中止しました。', 'Cancelled.'))
            if item['kind']=='video':
                with Image.open(folder/'thumbs'/f'{idx+1:05d}.png') as video:
                    im = white(video.convert('RGBA'))
            else:
                im = white(album.thumbnail(item['path'],'image',(1120,740),item.get('rotation',0),item.get('mirror',False)))
            jpeg = io.BytesIO()
            im.save(jpeg,'JPEG',quality=87)
            encoded = base64.b64encode(jpeg.getvalue()).decode('ascii')
            stream.write((',' if idx else '')+json.dumps('data:image/jpeg;base64,'+encoded)+'\n')
            progress(total+(idx+1)//2,2*total)
        stream.write('];\n')
    import album_pages
    # Reuse already rendered video thumbnails when composing the PDF.
    printable=dict(project,items=[dict(item,path=str(folder/'thumbs'/f'{i+1:05d}.png'),kind='image')
                    if item['kind']=='video' else item for i,item in enumerate(items)],sort=album.SORTS[0])
    area=(210,297)
    pages=album_pages.layout(printable,area,True)
    for n,page in enumerate(pages):
        if cancelled():raise InterruptedError(_tr('中止しました。','Cancelled.'))
        sheet=album_pages.render(printable,page,area,150/25.4,cancelled)
        sheet.save(pdf,format='PDF',resolution=150,append=n>0,title=title,quality=89)
        progress(total+total//2+round((total-total//2)*(n+1)/len(pages)),2*total)
    script = Path(__file__).with_name(_tr('album_pdf_browser.js','album_pdf_browser.en.js'))
    (folder/'album-pdf.js').write_bytes(script.read_bytes())
    index = folder/'index.html'
    html = index.read_text(encoding='utf-8')
    html = html.replace('<body>\n<header>', '<body>\n<header id="title">', 1)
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
