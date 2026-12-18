"""Picalmo: project timing, image rendering and FFmpeg export."""
from language import translate as _tr
import bisect, copy, json, math, os, shutil, subprocess, sys, tempfile
from pathlib import Path
from collections import OrderedDict
from project_language import convert_scenes
from transitions import shatter, reveal
import numpy as np
import slide_layout
from PIL import Image, ImageOps, ImageDraw, ImageFont
import cv2

BASE=Path(sys.executable if getattr(sys,'frozen',False) else __file__).resolve().parent
FLAGS=getattr(subprocess,'CREATE_NO_WINDOW',0)
EFFECTS=[_tr('なし', 'None'),_tr('フェード', 'Fade'),_tr('クロスフェード', 'Crossfade'),_tr('プッシュ', 'Push'),_tr('ワイプ', 'Wipe'),_tr('ディゾルブ', 'Dissolve'),_tr('グリッター', 'Glitter'),_tr('スイッチ', 'Cut'),_tr('ズーム', 'Zoom'),_tr('パン', 'Pan'),_tr('回転', 'Rotate'),_tr('スライド', 'Slide'),_tr('暗転', 'Fade to black')]
DIRS=[_tr('左', 'Left'),_tr('右', 'Right'),_tr('上', 'Up'),_tr('下', 'Down')]
SPLIT = _tr('スプリット', 'Split')
COVER = _tr('カバー', 'Cover')
CRASH = _tr('クラッシュ', 'Crash')
EFFECTS.extend([SPLIT, COVER, CRASH])
NO_SCAN = _tr('スキャン無し', 'No scan')
SCAN_DIRECTIONS = [_tr('左→右', 'Left to right'), _tr('右→左', 'Right to left'),
                   _tr('上→下', 'Top to bottom'), _tr('下→上', 'Bottom to top'), NO_SCAN]
MOVE = _tr("移動", "Move")
STILL = _tr("静止", "Still")
MODES=[_tr('スキャン', 'Scan'),_tr('写真（ズーム・パン）', 'Photo (zoom and pan)'),MOVE]
FITS=[_tr('切り抜き', 'Crop'),_tr('全体表示（単色）', 'Fit (solid background)'),_tr('全体表示（ぼかし）', 'Fit (blurred background)')]

def binary(name):
    for p in (BASE/'ffmpeg'/ (name+'.exe'),BASE/'ffmpeg'/name,BASE/(name+'.exe')):
        if p.is_file(): return str(p)
    p=shutil.which(name)
    if p:return p
    raise RuntimeError(f"{name}{_tr(' が見つかりません。ffmpeg フォルダーを確認してください。', ' was not found. Check the ffmpeg folder.')}")

def run(args):
    p=subprocess.run(args,stdout=subprocess.PIPE,stderr=subprocess.PIPE,creationflags=FLAGS)
    if p.returncode: raise RuntimeError(p.stderr.decode('utf-8','replace')[-3000:])
    return p.stdout

def probe(path):
    d=json.loads(run([binary('ffprobe'),'-v','error','-show_streams','-show_format','-of','json',str(path)]))
    a=next((s for s in d.get('streams',[]) if s['codec_type']=='audio'),None)
    if not a:raise ValueError(_tr('音声トラックがありません。', 'No audio track found.'))
    for x in (a.get('duration'),d.get('format',{}).get('duration')):
        try:
            t=float(x)
            if math.isfinite(t) and t>0:return t
        except (ValueError,TypeError):pass
    raise ValueError(_tr('BGM の長さを取得できません。', 'Could not determine the audio duration.'))

def waveform(path,start,duration):
    b=run([binary('ffmpeg'),'-v','error','-ss',str(start),'-i',path,'-t',str(duration),'-vn','-ac','1','-ar','2000','-f','f32le','-'])
    a=np.frombuffer(b,dtype='<f4'); chunks=np.array_split(a,400)
    return [float(np.max(np.abs(x))) if len(x) else 0 for x in chunks]

def default_project():
    return {'version':1,'audio':'','audio_length':0.,'start':0.,'end':0.,'volume':100.,'fade_in':0.,'fade_out':3.,'width':1000,'height':320,'fps':60,'quality':18,'background':'#000000','gap':0,'scenes':[],'markers':[]}

def photo(path,crop=None):
    with Image.open(path) as raw:
        im=ImageOps.exif_transpose(raw); w,h=im.size
    if crop:
        x,y,r,b=map(int,crop)
        if not (0<=x<r<=w and 0<=y<b<=h):raise ValueError(_tr('画像の分割位置が範囲外です。', 'Split position outside image.'))
        w,h=r-x,b-y
    return {'path':str(Path(path).resolve()),'crop':crop,'w':w,'h':h,'caption':'','font':'','font_size':24,'color':'#ffffff','outline':'#000000','stroke':2,'cx':.5,'cy':.90,'visible':True,'bold':False,'italic':False,'extra_captions':[]}

def scene(photos,name=None,mode=None):
    return {'name':name or (Path(photos[0]['path']).stem if len(photos)==1 else f"{len(photos)}{_tr('枚連結', ' joined photos')}"),'photos':photos,'mode':mode or (MODES[0] if len(photos)>1 else MODES[1]),'fixed':False,'seconds':6.,'weight':1.,'direction':_tr('左→右', 'Left to right'),'head':0.,'tail':0.,'pauses':[],'transition':_tr('クロスフェード', 'Crossfade'),'transition_sec':1.,'transition_dir':_tr('左', 'Left'),'fit':FITS[0],'begin':[.5,.5,1.0,0.0],'finish':[.5,.5,1.35,0.0],'ease':False,'group_captions':[]}

def vertical(scene):
    return scene['direction'] in SCAN_DIRECTIONS[2:4]

def stationary(scene):
    return scene['mode'] == MODES[0] and scene['direction'] == NO_SCAN

def sheet_mode(scene):
    return stationary(scene) or scene['mode']==MOVE

def sheet_photo_size(scene,project,index):
    if sheet_mode(scene):
        _,boxes = slide_layout.layout(scene,project,scene['mode']==MOVE)
        return boxes[index][2:]
    photo = scene['photos'][index]
    return scan_size(scene,project,photo['w'],photo['h'])

def hold_frames(scene, fps):
    holds = round(scene['head']*fps) + round(scene['tail']*fps)
    if scene['mode'] == MODES[0] and not stationary(scene):
        holds += sum(round(pause['sec']*fps) for pause in scene['pauses'])
    return holds

def scan_size(scene, project, width, height):
    if vertical(scene):
        return project['width'], max(1, round(height * project['width'] / width))
    return max(1, round(width * project['height'] / height)), project['height']

def dimensions(s,p):
    if s['mode']==MODES[0]:
        axis = int(vertical(s))
        lengths = [scan_size(s,p,x['w'],x['h'])[axis] for x in s['photos']]
        total = sum(lengths) + max(0,len(lengths)-1)*p['gap']
        if axis:
            return p['width'], total, lengths
        return total, p['height'], lengths
    x=s['photos'][0];return x['w'],x['h'],[x['w']]

def scan_geometry(s,p):
    w,h,lengths = dimensions(s,p)
    if vertical(s):
        return h,p['height'],lengths
    return w,p['width'],lengths

def camera_size(s,p):
    width,height = p['width'],p['height']
    if s.get('circle'):
        return (min(width,height),)*2
    return width,height

def camera_scale(s,p,w,h):
    width,height = camera_size(s,p)
    return (max if s['fit']==FITS[0] else min)(width/w,height/h)

def duration(p):
    if p.get('auto_duration'):
        if not p['scenes']:
            return 0.
        try:
            return plan(p)[1]/p['fps']
        except ValueError:
            # Allow timing edits even if a locked scene has become too short.
            return 0.
    return float(p['end'])-float(p['start'])

def time_ready(p):
    if p.get('auto_duration'):
        return not p['audio'] and 0 < p.get('seconds_per_photo',6.) <= 86400
    D=duration(p)
    return math.isfinite(D) and D>0 and round(D*int(p['fps']))>=1

def plan(p):
    W,H,F=int(p['width']),int(p['height']),int(p['fps'])
    automatic = p.get('auto_duration',False)
    D = 0 if automatic else duration(p)
    if W<2 or H<2 or W%2 or H%2 or F<=0 or not time_ready(p):raise ValueError(_tr('出力サイズは正の偶数、時間と fps は正の値にしてください。', 'Set positive even output dimensions, a positive duration and frame rate.'))
    if p['audio'] and (p['start']<0 or p['end']>p['audio_length']+.001):raise ValueError(_tr('BGM の使用範囲が不正です。', 'Invalid audio range.'))
    ss=p['scenes']; N=len(ss); total=max(1,round(D*F))
    if not N:raise ValueError(_tr('写真を登録してください。', 'Add photos first.'))
    overlaps=[0]+[max(0,round(s['transition_sec']*F)) if s['transition'] not in (_tr('なし', 'None'),_tr('スイッチ', 'Cut')) else 0 for s in ss[1:]]
    mins=[]; baselines=[]; weights=[]; fixed=[]
    for i,s in enumerate(ss):
        if not s['photos']:raise ValueError(_tr('空のグループがあります。', 'A group has no photos.'))
        if s['mode']==MODES[1] and len(s['photos'])!=1:raise ValueError(_tr('写真モードは1枚のみです。', 'Photo mode accepts one photo per scene.'))
        still = hold_frames(s,F)
        minlen=max(still+2,overlaps[i]+(overlaps[i+1] if i+1<N else 0)+1)
        mins.append(minlen);baselines.append(still+1)
        dist = 0
        if s['mode']==MODES[0] and not stationary(s):
            length, viewport, _ = scan_geometry(s,p)
            dist = max(0,length-viewport) or W*.15
        weights.append(max(0.0001,float(s['weight'])) * (dist or W*.8))
        fixed.append(round(s['seconds']*F) if s['fixed'] else None)
        if fixed[-1] is not None and fixed[-1]<minlen:raise ValueError(f"{s['name']}{_tr('：固定時間が停止・切替時間に対して短すぎます。', ': fixed duration too short for holds and transitions.')}")
        if automatic and not s['fixed']:
            base = p.get('seconds_per_photo',6.)
            moving = round(base*len(s['photos'])*s['weight']*F)
            fixed[-1] = max(minlen,still+moving)
    if automatic:
        total = sum(fixed)-sum(overlaps)
    avail=total+sum(overlaps); lens=[f if f is not None else m for f,m in zip(fixed,mins)]
    left=avail-sum(lens); auto=[i for i,x in enumerate(fixed) if x is None]
    if left<0:raise ValueError(_tr('動画全体の時間に対して固定時間・停止・切替時間が長すぎます。', 'Fixed durations, pauses and transitions exceed the total duration.'))
    if not auto and left:raise ValueError(_tr('全素材が時間固定です。動画全体の時間と一致するよう調整してください。', 'All durations are locked. Adjust them to match the total duration.'))
    if auto:
        # Distribute moving frames by travel distance (equal speed at equal weight).
        # Minimum lengths caused by transition overlaps are handled before proportional allocation.
        remaining=avail-sum(x for x in fixed if x is not None);active=auto[:];assigned={}
        while active:
            spare=remaining-sum(baselines[i] for i in active);z=sum(weights[i] for i in active)
            shares={i:baselines[i]+spare*weights[i]/z for i in active}
            constrained=[i for i in active if shares[i]<mins[i]]
            if not constrained:
                ints={i:int(shares[i]) for i in active}
                for i in sorted(active,key=lambda i:shares[i]-ints[i],reverse=True)[:remaining-sum(ints.values())]:ints[i]+=1
                assigned.update(ints);break
            for i in constrained:assigned[i]=mins[i];remaining-=mins[i];active.remove(i)
        for i,k in assigned.items():lens[i]=k
    out=[]; start=0
    for i,s in enumerate(ss):
        if i:start-=overlaps[i]
        out.append({'start':start,'end':start+lens[i],'frames':lens[i],'overlap':overlaps[i]});start+=lens[i]
    assert start==total
    return out,total

def font_paths():
    dirs=[Path(os.environ.get('WINDIR','C:/Windows'))/'Fonts',Path(os.environ.get('LOCALAPPDATA',''))/'Microsoft/Windows/Fonts',Path('/usr/share/fonts/truetype'),Path(os.environ.get('WINDIR','C:/Windows'))/'Fonts/segoeui.ttf',Path('/usr/share/fonts/opentype')]
    d={}
    for root in dirs:
        if not root.is_dir():continue
        for f in root.rglob('*'):
            if f.suffix.lower() not in ('.ttf','.ttc','.otf'):continue
            try:
                ff=ImageFont.truetype(str(f),16); family,style=ff.getname(); d[f'{family} / {style} ({f.name})']=str(f)
            except Exception:pass
    return dict(sorted(d.items(),key=lambda x:x[0].lower()))

def default_font():
    for f in [Path(os.environ.get('WINDIR','C:/Windows'))/'Fonts/meiryo.ttc',Path(os.environ.get('WINDIR','C:/Windows'))/'Fonts/YuGothM.ttc',Path(os.environ.get('WINDIR','C:/Windows'))/'Fonts/segoeui.ttf',Path('/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc'),Path('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf')]:
        if f.exists():return str(f)
    return ''

def load_photo(x):
    if x.get('card'):
        w,h=x['w'],x['h']
        image=Image.new('RGB',(w,h),x['paper'])
        path=x.get('face','')
        if not Path(path).is_file():path=default_font()
        draw=ImageDraw.Draw(image)
        size=max(1,round(h*x['size_percent']/100))
        for _ in range(5):
            font=ImageFont.truetype(path,size) if path else ImageFont.load_default(size=size)
            spacing=max(1,size//4)
            box=draw.multiline_textbbox((0,0),x['text'],font=font,spacing=spacing,align='center')
            ratio=min(.92*w/max(1,box[2]-box[0]),.88*h/max(1,box[3]-box[1]))
            if ratio>=1 or size==1:break
            size=max(1,int(size*ratio))
        draw.multiline_text(((w-box[0]-box[2])/2,(h-box[1]-box[3])/2),x['text'],
                            font=font,fill=x['ink'],spacing=spacing,align='center')
        return image
    with Image.open(x['path']) as im:
        im=ImageOps.exif_transpose(im).convert('RGB')
        if x['crop']: im=im.crop(tuple(x['crop']))
        return im.copy()

def new_caption():
    return {'caption':'','font':'','font_size':24,'color':'#ffffff','outline':'#000000','stroke':2,'cx':.5,'cy':.90,'visible':True,'bold':False,'italic':False}

def caption_layer(x,scale=1.):
    if not x['visible'] or not x['caption']:return None
    size=max(1,round(x['font_size']*scale)); stroke=max(0,round(x['stroke']*scale)); path=x['font'] or default_font()
    try:font=ImageFont.truetype(path,size) if path else ImageFont.load_default(size=size)
    except OSError:raise ValueError(_tr('字幕フォントがありません：', 'Caption font missing: ')+path)
    # Draw text on transparent layer to support simulated italic / bold for any chosen face.
    dr=ImageDraw.Draw(Image.new('RGB',(1,1))); box=dr.multiline_textbbox((0,0),x['caption'],font=font,stroke_width=stroke,align='center',spacing=max(1,size//5))
    pad=stroke+4; bw=max(1,math.ceil(box[2]-box[0]+2*pad)); bh=max(1,math.ceil(box[3]-box[1]+2*pad))
    layer=Image.new('RGBA',(bw,bh)); draw=ImageDraw.Draw(layer)
    opts=dict(font=font,fill=x['color'],stroke_width=stroke,stroke_fill=x['outline'],align='center',spacing=max(1,size//5))
    pos=(pad-box[0],pad-box[1]);draw.multiline_text(pos,x['caption'],**opts)
    if x['bold']:draw.multiline_text((pos[0]+max(1,size//30),pos[1]),x['caption'],**opts)
    if x['italic']:
        k=.2;layer=layer.transform((bw+math.ceil(bh*k),bh),Image.Transform.AFFINE,(1,k,-bh*k,0,1,0),Image.Resampling.BICUBIC)
    return layer

def caption(im,x,scale=1.):
    layer=caption_layer(x,scale)
    if layer is not None:
        X=round(im.width*x['cx']-layer.width/2);Y=round(im.height*x['cy']-layer.height/2)
        im.paste(layer,(X,Y),layer)
    return im

def rgb(color):return tuple(int(color[i:i+2],16) for i in (1,3,5))

def build_scene(s,p,with_caption=True):
    if sheet_mode(s):
        size, boxes = slide_layout.layout(s,p,s['mode']==MOVE)
        canvas = Image.new('RGB', size, p['background'])
        for photo,(x,y,w,h) in zip(s['photos'],boxes):
            image = load_photo(photo)
            if image.size != (w,h):
                image = image.resize((w,h), Image.Resampling.LANCZOS)
            if with_caption:
                for item in [photo,*photo.get('extra_captions',[])]:
                    caption(image,item)
            canvas.paste(image,(x,y))
        if with_caption:
            for item in s.get('group_captions',[]):
                caption(canvas,item)
        return np.asarray(canvas)
    w,h,widths=dimensions(s,p)
    if s['mode']==MODES[0]:
        canvas=Image.new('RGB',(w,h),p['background']);x0=0
        for a,ww in zip(s['photos'],widths):
            size = (w,ww) if vertical(s) else (ww,h)
            im=load_photo(a).resize(size,Image.Resampling.LANCZOS)
            if with_caption:
                caption(im,a)
                for extra in a.get('extra_captions',[]):caption(im,extra)
            canvas.paste(im,(0,x0) if vertical(s) else (x0,0)); x0+=ww+p['gap']
        if with_caption:
            for extra in s.get('group_captions',[]):caption(canvas,extra)
        return np.asarray(canvas)
    a=s['photos'][0]; im=load_photo(a)
    # Font size refers to output pixels at zoom 1 (relative to chosen fit).
    scale=camera_scale(s,p,w,h)
    if with_caption:
        caption(im,a,1/scale)
        for extra in a.get('extra_captions',[]):caption(im,extra,1/scale)
        for extra in s.get('group_captions',[]):caption(im,extra,1/scale)
    return np.asarray(im)

def smooth(x):return x*x*(3-2*x)
def motion(s,p,n,local):
    if stationary(s):
        return 0.
    F=p['fps']; head=round(s['head']*F);tail=round(s['tail']*F)
    if s['mode']==MOVE:
        points = s.get('route') or slide_layout.photo_points(s,p,s.get('route_circle',False))
        progress = min(1,max(0,(local-head)/max(1,n-head-tail-1)))
        return slide_layout.position(points,progress)
    if s['mode']==MODES[0]:
        length,viewport,widths=scan_geometry(s,p)
        dist=max(0,length-viewport); points=[]; off=0
        for j,ww in enumerate(widths):
            pos=min(dist,max(0,off+ww/2-viewport/2));off+=ww+p['gap']
            for a in s['pauses']:
                if int(a.get('photo',-1))==j:points.append((pos,round(a['sec']*F)))
        for a in s['pauses']:
            if 'pos' in a:points.append((min(dist,max(0,a['pos']*dist)),round(a['sec']*F)))
        rev=s['direction'] in SCAN_DIRECTIONS[1::2]
        if rev: points=[(dist-x,d) for x,d in points]
        points.sort(); moving=max(1,n-head-tail-sum(d for x,d in points)-1); clock=max(0,local-head); prev=0.;elapsed=0
        for pos,hold in points+[(dist,0)]:
            dur=(pos-prev)/dist*moving if dist else 0
            if clock<=elapsed+dur and dur>0:
                q=(clock-elapsed)/dur;q=smooth(q) if s['ease'] else q;v=prev+(pos-prev)*q;return dist-v if rev else v
            elapsed+=dur
            if clock<=elapsed+hold:return dist-pos if rev else pos
            elapsed+=hold;prev=pos
        return 0. if rev else float(dist)
    q=min(1,max(0,(local-head)/max(1,n-head-tail-1)));q=smooth(q) if s['ease'] else q
    return [a+(b-a)*q for a,b in zip(s['begin'],s['finish'])]

class Renderer:
    def __init__(self,p,preview_width=None):
        self.p=copy.deepcopy(p); self.plan,self.total=plan(self.p);self.starts=[x['start'] for x in self.plan]
        self.w=p['width']; self.h=p['height']; self.ow=min(self.w,preview_width or self.w);self.oh=max(1,round(self.h*self.ow/self.w));self.cache=OrderedDict();self.masks={}
    def src(self,i):
        if i not in self.cache:
            s=self.p['scenes'][i]
            arr=build_scene(s,self.p)
            if s['mode']==MOVE:
                arr = Image.fromarray(arr)
                if not s.get('route'):
                    s['route'] = slide_layout.photo_points(s,self.p,s.get('route_circle',False))
            elif stationary(s) and (self.ow,self.oh)!=(self.w,self.h):
                arr = np.asarray(Image.fromarray(arr).resize((self.ow,self.oh),Image.Resampling.LANCZOS))
            self.cache[i]=arr
            while len(self.cache)>2:self.cache.popitem(last=False)
        self.cache.move_to_end(i); return self.cache[i]
    def clip(self,i,frame):
        s=self.p['scenes'][i]; rec=self.plan[i];local=max(0,min(rec['frames']-1,frame-rec['start']));im=self.src(i);ow,oh=self.ow,self.oh
        if s['mode']==MOVE:
            point = motion(s,self.p,rec['frames'],local)
            return np.asarray(slide_layout.render(im,point,(ow,oh),self.p['background'],s.get('route_circle',False)))
        h,w=im.shape[:2]
        if stationary(s):
            return im
        m=motion(s,self.p,rec['frames'],local);bg=rgb(self.p['background']); fx=ow/self.w;fy=oh/self.h
        if s['mode']==MODES[0]:
            x,y = (0,m) if vertical(s) else (m,0)
            if w < self.w:x=(w-self.w)/2
            if h < self.h:y=(h-self.h)/2
            mat=np.array([[fx,0,-x*fx],[0,fy,-y*fy]],np.float32)
            return cv2.warpAffine(im,mat,(ow,oh),flags=cv2.INTER_LINEAR,borderMode=cv2.BORDER_CONSTANT,borderValue=bg)
        cx,cy,z,angle=m;fit=s['fit'];base=camera_scale(s,self.p,w,h);scale=base*max(.02,z);a=math.radians(angle);c=math.cos(a)*scale;si=math.sin(a)*scale
        # Clamp the unrotated crop center to image bounds in fill mode.
        if fit==FITS[0] and abs(angle)%360<.001:
            view_w,view_h=camera_size(s,self.p)
            hw=view_w/(2*scale);hh=view_h/(2*scale);cx=min(max(cx,hw/w),1-hw/w) if 2*hw<=w else .5;cy=min(max(cy,hh/h),1-hh/h) if 2*hh<=h else .5
        mat=np.array([[c*fx,-si*fx,(self.w/2-c*cx*w+si*cy*h)*fx],[si*fy,c*fy,(self.h/2-si*cx*w-c*cy*h)*fy]],np.float32)
        out=cv2.warpAffine(im,mat,(ow,oh),flags=cv2.INTER_LINEAR,borderMode=cv2.BORDER_CONSTANT,borderValue=bg)
        if fit==FITS[2]:
            key=('blur',i,ow,oh)
            if key not in self.masks:
                thumb=cv2.resize(im,(max(1,round(w*max(ow/w,oh/h))),max(1,round(h*max(ow/w,oh/h)))),interpolation=cv2.INTER_AREA); yy=(thumb.shape[0]-oh)//2;xx=(thumb.shape[1]-ow)//2
                self.masks[key]=cv2.GaussianBlur(thumb[yy:yy+oh,xx:xx+ow],(0,0),max(3,oh*.07))
                if len(self.masks)>30:self.masks.pop(next(iter(self.masks)))
            # Inverse mapping determines valid pixels without allocating an original-size mask every frame.
            inv=cv2.invertAffineTransform(mat); xx,yy=np.meshgrid(np.arange(ow,dtype=np.float32),np.arange(oh,dtype=np.float32));sx=inv[0,0]*xx+inv[0,1]*yy+inv[0,2];sy=inv[1,0]*xx+inv[1,1]*yy+inv[1,2];mask=(sx>=0)&(sx<w)&(sy>=0)&(sy<h)
            out=np.where(mask[:,:,None]>0,out,self.masks[key])
        if s.get('circle'):
            if 'circle' not in self.masks:
                yy,xx=np.ogrid[:oh,:ow]
                self.masks['circle'] = (xx+.5-ow/2)**2 + (yy+.5-oh/2)**2 > (min(ow,oh)/2)**2
            out[self.masks['circle']] = bg
        return out
    def frame(self,n):
        n=min(self.total-1,max(0,int(n)));i=bisect.bisect_right(self.starts,n)-1;r=self.plan[i];b=self.clip(i,n);o=r['overlap']
        if i and o and n<r['start']+o:
            a=self.clip(i-1,n);q=(n-r['start'])/max(1,o-1);s=self.p['scenes'][i]
            direction = s['transition_dir']
            if s['transition']==COVER and s['direction'] != NO_SCAN:
                direction = dict(zip(SCAN_DIRECTIONS[:4], [DIRS[1],DIRS[0],DIRS[3],DIRS[2]]))[s['direction']]
            return self.transition(a,b,q,s['transition'],direction)
        return b
    def transition(self,a,b,t,e,d):
        if t<=0:return a
        if t>=1:return b
        if e==CRASH:
            return shatter(a,b,t)
        if e in (COVER,SPLIT):
            return reveal(a,b,t,d,e==COVER)
        h,w=a.shape[:2]; black=np.zeros_like(a)
        if e==_tr('クロスフェード', 'Crossfade'):return cv2.addWeighted(a,1-t,b,t,0)
        if e in (_tr('暗転', 'Fade to black'),_tr('フェード', 'Fade')):
            bg=black if e==_tr('暗転', 'Fade to black') else np.full_like(a,255)
            return cv2.addWeighted(a,1-2*t,bg,2*t,0) if t<.5 else cv2.addWeighted(bg,2-2*t,b,2*t-1,0)
        if e in (_tr('ディゾルブ', 'Dissolve'),_tr('グリッター', 'Glitter')):
            key=('noise',h,w,e)
            if key not in self.masks:
                self.masks[key]=np.random.default_rng(31415).random((h,w),dtype=np.float32) if e==_tr('ディゾルブ', 'Dissolve') else cv2.resize(np.random.default_rng(31415).random((max(1,h//5),max(1,w//5)),dtype=np.float32),(w,h),interpolation=cv2.INTER_NEAREST)
            m=self.masks[key];out=np.where((m<t)[:,:,None],b,a)
            if e==_tr('グリッター', 'Glitter'):out[(m>=t)&(m<t+.055)&(m<.99)]=[255,244,190]
            return out
        if e==_tr('スイッチ', 'Cut'):return a if t<.5 else b
        if e in (_tr('ワイプ', 'Wipe'),_tr('プッシュ', 'Push'),_tr('スライド', 'Slide'),_tr('パン', 'Pan')):
            # Transform into canonical direction (new picture enters from right).
            vertical=d in (_tr('上', 'Up'),_tr('下', 'Down')); flip=d in (_tr('右', 'Right'),_tr('下', 'Down')); aa=a.transpose(1,0,2) if vertical else a;bb=b.transpose(1,0,2) if vertical else b
            if flip:aa=aa[:,::-1];bb=bb[:,::-1]
            L=aa.shape[1];k=min(L,max(0,round(t*L)));out=aa.copy()
            if k:
                if e==_tr('ワイプ', 'Wipe'):out[:,:k]=bb[:,:k]
                elif e==_tr('プッシュ', 'Push'):out[:,:L-k]=aa[:,k:];out[:,L-k:]=bb[:,:k]
                elif e==_tr('パン', 'Pan'):out[:,:L-k]=aa[:,k:];out[:,L-k:]=bb[:,:k];out=cv2.addWeighted(out,.85,cv2.addWeighted(aa,1-t,bb,t,0),.15,0)
                else:out[:,L-k:]=bb[:,:k]
            if flip:out=out[:,::-1]
            return np.ascontiguousarray(out.transpose(1,0,2) if vertical else out)
        if e in (_tr('ズーム', 'Zoom'),_tr('回転', 'Rotate')):
            ang=(1-t)*(-90 if d in (_tr('左', 'Left'),_tr('上', 'Up')) else 90) if e==_tr('回転', 'Rotate') else 0
            M=cv2.getRotationMatrix2D((w/2,h/2),ang,max(.1,t) if e==_tr('ズーム', 'Zoom') else .7+.3*t)
            rot=cv2.warpAffine(b,M,(w,h));mask=cv2.warpAffine(np.full((h,w),255,np.uint8),M,(w,h));mix=cv2.addWeighted(a,1-t,rot,t,0)
            return np.where((mask>0)[:,:,None],mix,a)
        return b

def export(p,path,progress=lambda i,n:None,cancel=lambda:False,preview_width=None):
    r=Renderer(p,preview_width);F=p['fps'];D=r.total/F;path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    if r.ow%2 or r.oh%2:raise ValueError(_tr('出力サイズは偶数が必要です。', 'Output dimensions must be even.'))
    if any(path.resolve()==Path(x).resolve() for x in [p['audio']]+[x['path'] for s in p['scenes'] for x in s['photos']]):raise ValueError(_tr('素材ファイルへの上書きはできません。', 'Cannot overwrite a source file.'))
    ffmpeg=binary('ffmpeg');fd,tmpname=tempfile.mkstemp(prefix='.psm-',suffix='.mp4',dir=path.parent);os.close(fd);tmp=Path(tmpname); af=[f'volume={p["volume"]/100}',f'apad=whole_dur={D}',f'atrim=duration={D}']
    if p['fade_in']>0:af.append(f'afade=t=in:d={min(D,p["fade_in"])}')
    if p['fade_out']>0:
        fo=min(D,p['fade_out']);af.append(f'afade=t=out:st={D-fo}:d={fo}')
    cmd=[ffmpeg,'-hide_banner','-loglevel','error','-y','-f','rawvideo','-pix_fmt','rgb24','-s',f'{r.ow}x{r.oh}','-r',str(F),'-i','-']
    if p['audio']:
        cmd+=['-ss',str(p['start']),'-t',str(duration(p)),'-i',p['audio'],'-map','0:v:0','-map','1:a:0','-af',','.join(af),'-c:a','aac','-b:a','192k']
    else:
        cmd+=['-map','0:v:0','-an']
    cmd+=['-c:v','libx264','-preset','fast','-crf',str(p['quality']),'-pix_fmt','yuv420p','-t',str(D),'-movflags','+faststart',str(tmp)]
    proc=None
    try:
        with tempfile.TemporaryFile() as err:
            proc=subprocess.Popen(cmd,stdin=subprocess.PIPE,stdout=subprocess.DEVNULL,stderr=err,creationflags=FLAGS)
            try:
                for n in range(r.total):
                    if cancel():raise InterruptedError(_tr('中止しました。', 'Cancelled.'))
                    proc.stdin.write(np.ascontiguousarray(r.frame(n)).tobytes())
                    if n%max(1,F//4)==0:progress(n,r.total)
                proc.stdin.close();code=proc.wait()
                if code:err.seek(0);raise RuntimeError(err.read().decode('utf-8','replace')[-4000:])
            except BrokenPipeError:
                proc.wait();err.seek(0);raise RuntimeError(err.read().decode('utf-8','replace')[-4000:])
        os.replace(tmp,path);progress(r.total,r.total)
    finally:
        if proc is not None and proc.poll() is None:
            proc.kill();proc.wait()
        if tmp.exists():tmp.unlink()

def save_project(p,path,relative=True):
    path=Path(path).resolve();d=copy.deepcopy(p)
    convert_scenes(d, saving=True)
    if relative:
        for x,k in [(d,'audio')]+[(x,'path') for s in d['scenes'] for x in s['photos']]:
            if not x[k]:continue
            try:x[k]=os.path.relpath(x[k],path.parent)
            except ValueError:pass
    path.write_text(json.dumps(d,ensure_ascii=False,indent=2),encoding='utf-8')

def open_project(path):
    path=Path(path).resolve();p=json.loads(path.read_text(encoding='utf-8'))
    if p.get('version')!=1:raise ValueError(_tr('未対応のプロジェクト形式です。', 'Unsupported project format.'))
    convert_scenes(p, saving=False)
    for x,k in [(p,'audio')]+[(x,'path') for s in p['scenes'] for x in s['photos']]:
        if x[k]:x[k]=str((path.parent/x[k]).resolve())
    return p

def bundle_project(p,folder,project_name='project.psm'):
    folder=Path(folder);folder.mkdir(parents=True,exist_ok=True);assets=folder/'assets';assets.mkdir(exist_ok=True);d=copy.deepcopy(p);copied={}
    for x,k in [(d,'audio')]+[(x,'path') for s in d['scenes'] for x in s['photos']]:
        if not x[k]:continue
        src=Path(x[k]).resolve()
        if src not in copied:
            dest=assets/f'{len(copied)+1:03d}_{src.name}'
            while dest.exists():dest=dest.with_name('_'+dest.name)
            shutil.copy2(src,dest);copied[src]=str(dest.resolve())
        x[k]=copied[src]
    target=folder/project_name;save_project(d,target);return target
