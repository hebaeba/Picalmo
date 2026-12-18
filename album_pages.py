"""Shared pagination of photos and their descriptions, in millimetres."""
from PIL import Image,ImageOps,ImageDraw,ImageFont
import engine,album

def font(px):
    face=engine.default_font()
    return ImageFont.truetype(face,max(1,round(px))) if face else ImageFont.load_default(size=max(1,round(px)))

def wrap(value,face,width):
    if not value:return []
    lines=[]
    for para in value.expandtabs(4).split('\n'):
        line=''
        for ch in para:
            if line and face.getlength(line+ch)>width:
                lines.append(line);line=''
            line+=ch
        lines.append(line)
    return lines

def layout(project,area,pdf=False):
    w,h=area
    items=album.ordered(project)
    margin=min(11.8 if pdf else 5,w/10,h/10)
    limit=h-margin
    size=min(3.5,w/12,h/18)
    step=size*1.5
    gap=3.4
    heading=min(13,h/6)
    factor=25.4/96*(.9 if pdf else 1)
    cw=min(w-2*margin,project['thumb_width']*factor)
    ch=min(h-heading-2*margin-step-1,project['thumb_height']*factor)
    cols=max(1,int((w-2*margin+gap)/(cw+gap)))
    left=(w-cols*cw-(cols-1)*gap)/2
    pages=[None] if any(i.get('cover') and i['kind']=='image' for i in items) else []
    first=len(pages)
    face=font(size*10)
    def new():
        pages.append([])
        if not pdf or len(pages)==first+1:
            pages[-1].append(('title',w/2,margin,w-2*margin,heading,project['title']))
            return margin+heading
        return margin
    y=new()
    for i in range(0,len(items),cols):
        row=items[i:i+cols]
        notes=[wrap(item.get('description',''),face,cw*9.6) for item in row]
        lines=max(map(len,notes))
        if y+ch+(1+lines*step if lines else 0)>limit and any(a[0] in ('image','note') for a in pages[-1]):y=new()
        for j,item in enumerate(row):
            pages[-1].append(('image',left+j*(cw+gap),y,cw,ch,item))
        y+=ch
        if lines:y+=1
        for k in range(lines):
            if y+step>limit:y=new()
            for j,block in enumerate(notes):
                if k<len(block):pages[-1].append(('note',left+j*(cw+gap)+cw/2,y,cw,size,block[k]))
            y+=step
        y+=gap
    return pages

def render(project,page,area,scale,cancelled=lambda:False):
    sheet=Image.new('RGB',tuple(max(1,round(v*scale)) for v in area),'white')
    if page is None:
        from album_tools import get_cover
        cover=ImageOps.contain(get_cover(project),sheet.size)
        sheet.paste(cover,((sheet.width-cover.width)//2,(sheet.height-cover.height)//2))
        return sheet
    draw=ImageDraw.Draw(sheet)
    faces={}
    for kind,x,y,w,h,value in page:
        if cancelled():raise InterruptedError()
        x,y,w,h=[round(i*scale) for i in (x,y,w,h)]
        if kind=='image':
            im=album.thumbnail(value['path'],value['kind'],(max(1,w),max(1,h)),value.get('rotation',0),value.get('mirror',False))
            sheet.paste(im,(x+(w-im.width)//2,y+(h-im.height)//2),im)
        elif value:
            px=max(1,round(h*.40)) if kind=='title' else max(1,h)
            if px not in faces:faces[px]=font(px)
            face=faces[px]
            width=face.getlength(value)
            if width>w:face=font(px*w/width)
            draw.text((x,y),value,font=face,fill='#202b30',anchor='mt')
    return sheet
