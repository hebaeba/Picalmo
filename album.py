"""Portable, offline HTML photo/video albums. Originals are never modified."""
from language import CURRENT, translate as _tr
import uuid
import copy, datetime as dt, html, json, os, re, shutil, subprocess, tempfile
from pathlib import Path
from urllib.parse import quote
from PIL import Image, ImageOps, ImageDraw
import engine as E
from project_language import convert_options

IMAGE_EXT={'.jpg','.jpeg','.png','.bmp','.tif','.tiff','.webp','.gif','.ico','.avif','.heic','.heif'}
VIDEO_EXT={'.mp4','.m4v','.mov','.avi','.mkv','.webm','.wmv','.mpg','.mpeg','.mts','.m2ts','.3gp','.flv','.vob','.ts','.asf'}
SORTS=[_tr('手動順', 'Manual order'),_tr('保存年月日順', 'File date'),_tr('撮影年月日順', 'Date taken')]

def folder_name(name):
    name=name.strip()
    if not name or name in ('.','..') or name.endswith('.') or any(c in '<>:"/\\|?*' or ord(c)<32 for c in name):raise ValueError(_tr('フォルダー名に使用できる名前を入力してください。', 'Enter a valid folder name.'))
    if name.split('.')[0].upper() in {'CON','PRN','AUX','NUL',*[f'COM{i}' for i in range(1,10)],*[f'LPT{i}' for i in range(1,10)]}:raise ValueError(_tr('Windowsで予約されている名前です。', 'This name is reserved by Windows.'))
    return name

def default_album():
    return {'version':1,'title':_tr('新しいアルバム', 'New album'),'thumb_width':240,'thumb_height':180,'sort':SORTS[0],'descending':False,'items':[],'cover_bg':'#153b43','subtitle':'','compression':None}

def date_value(value):
    if not value:return ''
    s=str(value).strip().replace('\x00','')
    for pattern in ('%Y:%m:%d %H:%M:%S','%Y-%m-%d %H:%M:%S'):
        try:return dt.datetime.strptime(s[:19],pattern).isoformat(timespec='seconds')
        except ValueError:pass
    try:return dt.datetime.fromisoformat(s.replace('Z','+00:00')).replace(tzinfo=None).isoformat(timespec='seconds')
    except ValueError:return ''

def video_info(path):
    d=json.loads(E.run([E.binary('ffprobe'),'-v','error','-show_streams','-show_format','-of','json',str(path)]))
    s=next((x for x in d.get('streams',[]) if x.get('codec_type')=='video' and not x.get('disposition',{}).get('attached_pic')),None)
    if not s:raise ValueError(_tr('動画トラックがありません。', 'No video track found.'))
    tags={k.lower():v for k,v in d.get('format',{}).get('tags',{}).items()}
    tags.update({k.lower():v for k,v in s.get('tags',{}).items()})
    capture=next((v for k in ('com.apple.quicktime.creationdate','creation_time','date') if (v:=date_value(tags.get(k)))), '')
    return s,capture

def inspect(path):
    p=Path(path).resolve(); modified=dt.datetime.fromtimestamp(p.stat().st_mtime).isoformat(timespec='seconds')
    if p.suffix.lower() in VIDEO_EXT:
        s,capture=video_info(p); kind='video'
    else:
        with Image.open(p) as im:
            exif=im.getexif(); sub=exif.get_ifd(34665) if 34665 in exif else {}
            capture=next((v for x in (sub.get(36867),exif.get(36867),sub.get(36868),exif.get(36868)) if (v:=date_value(x))), '')
            im.load()
        kind='image'
    return {'path':str(p),'name':p.name,'kind':kind,'modified':modified,'captured':capture}

def ordered(p):
    items=list(p['items']); mode=p['sort']
    if mode==SORTS[0]:return items
    key='modified' if mode==SORTS[1] else 'captured'
    known=[i for i in items if i.get(key)]; unknown=[i for i in items if not i.get(key)]
    return sorted(known,key=lambda i:i[key],reverse=p['descending'])+unknown

def save(path,p):
    target=Path(path); d=copy.deepcopy(p)
    convert_options(d, ('sort',), saving=True)
    for i in d['items']:
        try:i['path']=os.path.relpath(i['path'],target.resolve().parent)
        except ValueError:pass # different Windows drive
    with tempfile.NamedTemporaryFile(mode='w',encoding='utf-8',dir=target.resolve().parent,delete=False) as f:
        temp=Path(f.name);json.dump(d,f,ensure_ascii=False,indent=2)
    try:os.replace(temp,target)
    finally:temp.unlink(missing_ok=True)

def load(path):
    path=Path(path).resolve(); p=json.loads(path.read_text(encoding='utf-8'))
    if p.get('version')!=1 or not isinstance(p.get('items'),list):raise ValueError(_tr('アルバム形式が正しくありません。', 'Invalid album file.'))
    q=default_album();q.update({key:p[key] for key in q if key in p})
    convert_options(q, ('sort',), saving=False)
    if q['sort'] not in SORTS or not all(80<=int(q[k])<=600 for k in ('thumb_width','thumb_height')):raise ValueError(_tr('アルバム設定が不正です。', 'Invalid album settings.'))
    for i in q['items']:
        if i.get('kind') not in ('image','video'):raise ValueError(_tr('素材の種類が不正です。', 'Invalid media type.'))
        if i.get('rotation',0) not in (0,90,180,270):raise ValueError(_tr('画像の回転角度が不正です。', 'Invalid rotation angle.'))
        i['path']=str((path.parent/i['path']).resolve())
    return q

def image_full(path):
    with Image.open(path) as im:return ImageOps.exif_transpose(im).convert('RGBA')

def thumbnail(path,kind,size,rotation=0,mirror=False):
    if kind=='video':
        data=E.run([E.binary('ffmpeg'),'-v','error','-i',str(path),'-map','0:V:0','-frames:v','1','-vf',f'scale={size[0]}:{size[1]}:force_original_aspect_ratio=decrease','-f','image2pipe','-vcodec','png','-threads','1','-'])
        import io
        with Image.open(io.BytesIO(data)) as im:result=im.convert('RGBA')
    else:
        result=image_full(path)
        if rotation:result=result.rotate(-rotation,expand=True)
        if mirror:result=ImageOps.mirror(result)
    result.thumbnail(size,Image.Resampling.LANCZOS)
    return result

CSS = '''* {
  box-sizing: border-box;
}

body {
  margin: 0;
  font: 16px system-ui,sans-serif;
  background: #f5f6f8;
  color: #20242a;
}

#photos { scroll-margin-top: 100px; }

header {
  position: sticky;
  top: 0;
  background: #fff;
  padding: 14px 24px;
  border-bottom: 1px solid #ddd;
  z-index: 2;
}

h1 {
  font-size: 1.45rem;
  margin: 0 0 5px;
  overflow-wrap: anywhere;
}

a {
  color: #245b91;
}

main {
  padding: 20px;
  max-width: 1600px;
  margin: auto;
}

.gallery {
  display: flex;
  flex-wrap: wrap;
  align-items: flex-start;
  gap: 14px;
}

.card {
  min-width: 0;
  background: #fff;
  border: 1px solid #d9dfe5;
  border-radius: 8px;
  padding: 8px;
}

.thumb {
  display: flex;
  align-items: center;
  justify-content: center;
  height: var(--height);
  background: #edf0f3;
  position: relative;
}

.thumb img {
  max-width: 100%;
  max-height: 100%;
  object-fit: contain;
}

.badge {
  position: absolute;
  bottom: 5px;
  right: 5px;
  background: #26384b;
  color: white;
  padding: 3px 8px;
  border-radius: 4px;
}

.note,.thumb {
  width: var(--width);
  max-width: calc(100vw - 64px);
}

.note {
  display: block;
  margin-top: 8px;
  padding: 4px;
  font: inherit;
  line-height: 1.4;
  resize: both;
  min-width: 4em;
  min-height: 1.4em;
}

.meta {
  font-size: .83rem;
  color: #555;
}

button {
  font: inherit;
  cursor: pointer;
  padding: 5px 10px;
}

footer {
  text-align: center;
  padding: 16px;
  color: #666;
}

#note-status {
  display: block;
}

.gallery {
  justify-content: center;
}

.viewer {
  position: fixed;
  inset: 0;
  display: grid;
  place-items: center;
  margin: 0;
  padding: 0;
  max-width: none;
  background: #151515;
}

.viewer > img,
.viewer > svg,
.viewer > video {
  display: block;
  width: 100%;
  height: 100%;
  min-height: 0;
  min-width: 0;
  object-fit: contain;
}

#photo-playback {
  position: fixed;
  z-index: 10;
  top: max(10px, env(safe-area-inset-top));
  left: 50%;
  transform: translateX(-50%);
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 6px;
  border: 1px solid #ffffff80;
  background: #142326f5;
  border-radius: 10px;
  box-shadow: 0 2px 8px #0006;
  white-space: nowrap;
}
#photo-playback button,
#photo-playback select {
  font: 600 16px system-ui, sans-serif;
  border: 0;
  color: #142326;
  background: #fff;
  border-radius: 5px;
  padding: 7px 10px;
  cursor: pointer;
}
#photo-playback button:enabled {
  background: #a5eed0;
}
#photo-playback button:disabled,
#photo-playback select:disabled {
  background: #d0d8da;
  color: #455258;
  opacity: 1;
  cursor: default;
}
#photo-playback button:enabled:hover {
  background: #cdffea;
}
@media (max-width: 500px) {
  #photo-playback {
    top: max(56px, env(safe-area-inset-top));
    gap: 3px;
    padding: 4px;
  }
  #photo-playback button,
  #photo-playback select {
    font-size: 14px;
    padding: 6px;
  }
}

.viewer.actual {
  display: block;
  overflow: auto;
}

.viewer.actual > img,
.viewer.actual > svg {
  width: auto;
  height: auto;
  margin: auto;
}

.control {
  position: fixed;
  display: grid;
  place-items: center;
  width: clamp(44px, 5vw, 64px);
  height: clamp(44px, 5vw, 64px);
  padding: 7px;
  border: 0;
  background: transparent;
  color: white;
  filter: drop-shadow(0 1px 2px #333);
}

.control:hover,
.control:focus-visible {
  background: #0008;
  border-radius: 5px;
}

.control svg {
  width: 100%;
  height: 100%;
  fill: white;
  stroke: #222;
  stroke-width: 1;
}

.grid-link {
  top: 4px;
  left: 4px;
}

.exit {
  top: 4px;
  right: 4px;
}

.previous,
.next {
  top: 50%;
  transform: translateY(-50%);
}

.previous {
  left: 4px;
}

.next {
  right: 4px;
}

.options {
  position: fixed;
  left: 8px;
  bottom: 8px;
  padding: 4px 10px;
  border-radius: 4px;
  background: #000b;
  color: white;
}

.options a {
  color: white;
}

.video-options {
  bottom: 64px;
}
'''
NOTES_JS = r"""const gallery = document.querySelector('.gallery');
let viewerWindow = null;
gallery.addEventListener('click', event => {
  const thumb = event.target.closest('a.thumb');
  if (!thumb || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
  if (viewerWindow && !viewerWindow.closed) {
    viewerWindow.location = thumb.href;
    viewerWindow.focus();
  } else {
    viewerWindow = window.open(thumb.href, '_blank');
  }
  if (viewerWindow) event.preventDefault();
});
window.addEventListener('message', event => {
  if (!viewerWindow || event.source !== viewerWindow) return;
  if (location.protocol !== 'file:' && event.origin !== location.origin) return;
  const data = event.data || {};
  if (data.action === 'grid-link') {
    const thumb = document.getElementById(data.item);
    if (thumb?.matches('a.thumb')) thumb.focus();
  } else if (data.action === 'exit') {
    location.replace('finished.html');
    window.close();
  }
});
const notes = Array.from(gallery.querySelectorAll('textarea'));
const status = document.querySelector('#note-status');
const key = i => 'Picalmo:' + gallery.dataset.album + ':' + i;
notes.forEach((note, i) => {
  try {
    const draft = localStorage.getItem(key(i));
    if (draft !== null) note.value = draft;
  } catch {}
  if (note.value) note.rows = Math.min(6, Math.max(1, note.value.split('\n').length, Math.ceil(note.scrollHeight/24)));
  note.addEventListener('input', () => {
    try {
      localStorage.setItem(key(i), note.value);
    } catch {
      status.textContent = '記入内容を残すには「記入内容を含めて保存」を押してください。';
    }
  });
});
document.querySelector('#save-notes').addEventListener('click', () => {
  const copy = document.documentElement.cloneNode(true);
  copy.querySelectorAll('textarea').forEach((field,i) => {
    field.textContent = notes[i].value;
  });
  copy.querySelector('.gallery').dataset.album = gallery.dataset.album.split('.')[0] + '.' + Date.now();
  copy.querySelector('#note-status').textContent = '';
  const blob = new Blob(['<!doctype html>\n', copy.outerHTML], {type:'text/html;charset=utf-8'});
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = 'index.html';
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 60000);
  status.textContent = 'ダウンロードしたHTMLをアルバムの index.html として保存してください。';
});
"""
if CURRENT == 'en':
    NOTES_JS = NOTES_JS.replace(
        "      status.textContent = '記入内容を残すには「記入内容を含めて保存」を押してください。';\n",
        "      status.textContent = 'To keep your notes, choose Save with notes.';\n",
    )
    NOTES_JS = NOTES_JS.replace(
        "  status.textContent = 'ダウンロードしたHTMLをアルバムの index.html として保存してください。';\n",
        "  status.textContent = 'Save the downloaded HTML in the album folder as  index.html .';\n",
    )

def esc(s):return html.escape(str(s),quote=True)
def page(title, body):
    return f"""{_tr('<!doctype html>\n<html lang="ja">\n<head>\n  <meta charset="utf-8">\n  <meta name="viewport" content="width=device-width, initial-scale=1">\n  <title>', '<!doctype html>\n<html lang="en">\n<head>\n  <meta charset="utf-8">\n  <meta name="viewport" content="width=device-width, initial-scale=1">\n  <title>')}{esc(title)}</title>\n  <link rel="stylesheet" href="style.css?v=108">\n</head>\n<body>\n{body}\n</body>\n</html>\n"""

ICONS = {
    'grid-link': 'M2 2h12v12H2z M18 2h12v12H18z M2 18h12v12H2z M18 18h12v12H18z',
    'exit': 'M3 6l3-3 10 10L26 3l3 3-10 10 10 10-3 3-10-10L6 29l-3-3 10-10z',
    'previous': 'M29 1Q14 16 29 31L3 16z',
    'next': 'M3 1Q18 16 3 31l26-15z',
}

def viewer_link(action, title, url):
    return f"""  <a class="control {action}" href="{url}" title="{title}" aria-label="{title}">
    <svg viewBox="0 0 32 32" aria-hidden="true">
      <path d="{ICONS[action]}"/>
    </svg>
  </a>"""

VIEWER_JS = r"""const play = document.querySelector('#play');
const pause = document.querySelector('#pause');
const interval = document.querySelector('#interval');
const nextPhoto = document.querySelector('.next');
if (play && !play.disabled) {
  const incoming = location.hash.slice(1);
  let timer = null;
  let interacted = false;
  const resume = [...interval.options].some(o => o.value === incoming);
  if (resume) interval.value = incoming;
  function setRunning(active) {
    clearTimeout(timer);
    timer = null;
    play.disabled = active;
    pause.disabled = !active;
    if (active && nextPhoto) {
      timer = setTimeout(() => {
        location.replace(nextPhoto.href + '#' + interval.value);
      }, Number(interval.value) * 1000);
    }
  }
  play.addEventListener('click', () => {
    interacted = true;
    if (nextPhoto) setRunning(true);
    else location.replace(play.dataset.first + '#' + interval.value);
  });
  pause.addEventListener('click', () => {
    interacted = true;
    setRunning(false);
  });
  interval.addEventListener('change', () => {
    interacted = true;
    setRunning(timer !== null);
  });
  window.addEventListener('pagehide', () => setRunning(false));
  window.addEventListener('load', () => {
    if (!interacted && resume && nextPhoto) setRunning(true);
  });
  document.querySelector('#zoom')?.addEventListener('click', () => {
    interacted = true;
    setRunning(false);
  });
}

const back = document.querySelector('.grid-link');
for (const action of ['grid-link', 'exit']) {
  document.querySelector('.' + action).addEventListener('click', event => {
    if (!window.opener || window.opener.closed) return;
    event.preventDefault();
    window.opener.postMessage({action, item: back.hash.slice(1)}, '*');
    window.opener.focus();
    window.close();
    if (!window.closed) location.replace(event.currentTarget.href);
  });
}
document.addEventListener('keydown', event => {
  if (event.altKey || event.ctrlKey || event.metaKey || event.shiftKey) return;
  if (event.target.closest('video, input, textarea, select')) return;
  const action = {ArrowLeft: '.previous', ArrowRight: '.next', Escape: '.grid-link'}[event.key];
  if (action) {
    event.preventDefault();
    document.querySelector(action)?.click();
  }
});
document.querySelector('#zoom')?.addEventListener('click', () => {
  const viewer = document.querySelector('.viewer');
  const actual = viewer.classList.toggle('actual');
  const media = viewer.firstElementChild;
  if (media.tagName.toLowerCase() === 'svg') {
    media.style.width = actual ? media.getAttribute('width') + 'px' : '';
    media.style.height = actual ? media.getAttribute('height') + 'px' : '';
  }
});
"""

def export(p,target,progress=lambda *_:None,cancel=lambda:False):
    """Publish into a new directory, only after all assets have succeeded."""
    target=Path(target).resolve()
    if target.exists():raise FileExistsError(_tr('同名フォルダーが既にあります。別の名前にしてください。', 'A folder with this name exists. Choose another.'))
    items=ordered(p)
    if not items:raise ValueError(_tr('素材を登録してください。', 'Add media first.'))
    if not p['title'].strip():raise ValueError(_tr('題名を入力してください。', 'Enter an album title.'))
    w,h=(int(p[k]) for k in ('thumb_width','thumb_height'))
    if not 80<=w<=600 or not 80<=h<=600:raise ValueError(_tr('縮小表示サイズは80～600pxです。', 'Thumbnail size must be 80–600 px.'))
    tmp=Path(tempfile.mkdtemp(prefix='.psm-album-',dir=target.parent))
    try:
        for folder in ('originals','thumbs','media'):(tmp/folder).mkdir()
        (tmp/'style.css').write_text(CSS,encoding='utf-8'); cards=[]; q=copy.deepcopy(p);q['items']=[];q['sort']=SORTS[0]
        import album_tools
        import base64,io
        cover=album_tools.get_cover(p)
        q['compression']=None
        n=len(items)
        first_photo=next((k for k,item in enumerate(items,1) if item['kind']=='image'),None)
        for j,i in enumerate(items,1):
            if cancel():raise InterruptedError(_tr('中止しました。', 'Cancelled.'))
            src=Path(i['path']);prefix=f'{j:05d}';suffix=src.suffix.lower()
            if not re.fullmatch(r'\.[a-z0-9]{1,8}',suffix):suffix='.bin'
            reduced=album_tools.export_photo(src,tmp/'originals',prefix,p.get('compression')) if i['kind']=='image' else None
            if reduced:suffix=reduced.suffix
            original=f'originals/{prefix}{suffix}'
            if not reduced:shutil.copy2(src,tmp/original)
            thumb=f'thumbs/{prefix}.png';thumbnail(src,i['kind'],(w,h),i.get('rotation',0),i.get('mirror',False)).save(tmp/thumb)
            media=original; name=i.get('name',src.name); viewer=f'item-{prefix}.html'; label=_tr('動画', 'Video') if i['kind']=='video' else _tr('画像', 'Image')
            if i['kind']=='video':
                # All video formats get a browser-friendly playback copy; keep source separately.
                media=f'media/{prefix}.mp4'
                args=[E.binary('ffmpeg'),'-v','error','-nostdin','-y','-i',str(src),'-map','0:V:0','-map','0:a:0?','-vf','scale=trunc(iw/2)*2:trunc(ih/2)*2','-c:v','libx264','-preset','fast','-crf','20','-pix_fmt','yuv420p','-c:a','aac','-movflags','+faststart',str(tmp/media)]
                proc=subprocess.Popen(args,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,creationflags=E.FLAGS)
                try:
                    while proc.poll() is None:
                        if cancel():raise InterruptedError(_tr('中止しました。', 'Cancelled.'))
                        try:proc.wait(.2)
                        except subprocess.TimeoutExpired:pass
                    if proc.returncode:raise RuntimeError(f"{_tr('動画の変換に失敗しました: ', 'Video conversion failed: ')}{name}")
                finally:
                    if proc.poll() is None:proc.kill();proc.wait()
                content=f'<video controls playsinline preload="metadata" poster="{thumb}" src="{media}"></video>'
            else:
                # Use the original browser-supported image where possible, preserving animation.
                # Other formats (and EXIF orientation) can use a full-resolution PNG copy.
                if suffix not in ('.jpg','.jpeg','.png','.webp','.gif','.bmp','.avif'):
                    media=f'media/{prefix}.png';image_full(src).save(tmp/media)
                rotation = i.get('rotation',0)
                content=f'<img id="full" src="{media}" alt="{esc(name)}">'
                if rotation or i.get("mirror"):
                    # Keep animated images live by rotating the browser's image element.
                    with Image.open(tmp/media) as im:
                        iw, ih = im.size
                        if im.getexif().get(274,1) in (5,6,7,8):
                            iw, ih = ih, iw
                    sw, sh = (ih,iw) if rotation in (90,270) else (iw,ih)
                    flip = f"translate({sw} 0) scale(-1 1) " if i.get("mirror") else ""
                    tx, ty = {0:(0,0),90:(ih,0),180:(iw,ih),270:(0,iw)}[rotation]
                    content = (f'<svg id="full" role="img" aria-label="{esc(name)}" width="{sw}" height="{sh}" '
                               f'viewBox="0 0 {sw} {sh}">\n    <image href="{media}" width="{iw}" height="{ih}" '
                               f'transform="{flip}translate({tx} {ty}) rotate({rotation})"/>\n  </svg>')
            anchor = f'photo-{prefix}'
            links = [viewer_link('grid-link',_tr('閲覧しているアルバムに戻る', 'Return to album'),f'index.html#{anchor}'),
                     viewer_link('exit',_tr('アルバム終了', 'Exit album'),'finished.html')]
            if j > 1:
                links.append(viewer_link('previous',_tr('前の素材（←）', 'Previous (←)'),f'item-{j-1:05d}.html'))
            if j < n:
                links.append(viewer_link('next',_tr('次の素材（→）', 'Next (→)'),f'item-{j+1:05d}.html'))
            zoom = _tr('<button id="zoom" type="button">原寸 / 画面に収める</button>', '<button id="zoom" type="button">Actual size / Fit to screen</button>') if i['kind']=='image' else ''
            options = 'options video-options' if i['kind']=='video' else 'options'
            dates = f"{_tr('撮影：', 'Taken: ')}{esc(i.get('captured') or _tr('不明', 'Unknown'))}{_tr('\u3000更新：', ' · Modified: ')}{esc(i.get('modified') or _tr('不明', 'Unknown'))}"
            if i['kind']=='image':
                play = _tr('▶ 自動送り','▶ Play')
                pause = _tr('Ⅱ 一時停止','Ⅱ Pause')
                interval = _tr('表示時間','Interval')
                unit = _tr('秒',' s')
                choices = ''.join(f'<option value="{v}"{" selected" if v==5 else ""}>{v}{unit}</option>' for v in (3,5,8,10,15))
                disabled = ' disabled' if j==n and first_photo==j else ''
                hint = (_tr('先頭の写真から再生','Play from first photo') if j==n else play)
                if disabled:
                    hint = _tr('次の写真がありません','No next photo')
                links.append(f"""  <div id="photo-playback" role="group" aria-label="{play}">
    <button type="button" id="play" title="{hint}" data-first="item-{first_photo:05d}.html"{disabled}>{play}</button>
    <button type="button" id="pause" disabled>{pause}</button>
    <select id="interval" aria-label="{interval}"{disabled}>{choices}</select>
  </div>""")
            controls = '\n'.join(links)
            body = f'''<main class="viewer">\n  {content}{_tr('\n</main>\n<nav aria-label="アルバムの操作">\n', '\n</main>\n<nav aria-label="Album navigation">\n')}{controls}\n</nav>\n<details class="{options}">\n  <summary>{j} / {n}</summary>\n  <p>{esc(name)}</p>\n  <p>{dates}</p>\n  {zoom}\n  <a href="{original}" download="{esc(name)}{_tr('">元ファイルを保存</a>\n</details>\n<script src="viewer.js?v=106"></script>', '">Save original file</a>\n</details>\n<script src="viewer.js?v=106"></script>')}'''
            if reduced:
                download=esc(Path(name).stem+suffix)
                body=body.replace(f'download="{esc(name)}"',f'download="{download}"').replace(
                    _tr('元ファイルを保存','Save original file'),_tr('圧縮画像を保存','Save compressed image'))
            (tmp/viewer).write_text(page(name,body),encoding='utf-8')
            badge = _tr('<span class="badge">▶ 動画</span>', '<span class="badge">▶ Video</span>') if i['kind']=='video' else ''
            cards.append(f'''    <article class="card">\n      <a class="thumb" id="{anchor}" href="{viewer}" target="_blank" rel="noopener">\n        <img loading="lazy" src="{thumb}" alt="{esc(name)}">\n        {badge}\n      </a>\n      <textarea class="note" rows="1" aria-label="{j}{_tr('番目の素材のメモ"></textarea>\n    </article>', ': Notes"></textarea>\n    </article>')}''')
            description=i.get('description','')
            if description:
                cards[-1]=cards[-1].replace('</textarea>',esc(description)+'</textarea>',1)
            q['items'].append(dict(i,path=str(tmp/original),name=Path(name).stem+suffix if reduced else name));progress(j,n)
        if cancel():raise InterruptedError(_tr('中止しました。', 'Cancelled.'))
        gallery = '\n'.join(cards)
        body = f"""<header>\n  <h1>{esc(p['title'])}</h1>\n  <div class="meta">{n}{_tr('点・', ' items · ')}{esc(p['sort'])}{_tr('\u3000縮小画像をクリックすると別画面で表示</div>\n</header>\n<main>\n  <div class="gallery" data-album="', ' · Click a thumbnail to open the viewer</div>\n</header>\n<main>\n  <div class="gallery" data-album="')}{uuid.uuid4().hex}" style="--width: {w}px; --height: {h}px">\n{gallery}{_tr('\n  </div>\n</main>\n<footer>\n  <button id="save-notes" type="button">記入内容を含めて保存</button>\n  <span id="note-status" role="status"></span>\n</footer>\n<script src="notes.js"></script>', '\n  </div>\n</main>\n<footer>\n  <button id="save-notes" type="button">Save with notes</button>\n  <span id="note-status" role="status"></span>\n</footer>\n<script src="notes.js"></script>')}"""
        if cover:
            data=io.BytesIO()
            cover.save(data,'JPEG',quality=91)
            uri=base64.b64encode(data.getvalue()).decode('ascii')
            poster=f'<a href="#photos"><img id="album-cover" alt="{esc(p["title"])}" style="display:block;margin:16px auto;max-width:96%;max-height:80vh" src="data:image/jpeg;base64,{uri}"></a>\n'
            body=body.replace('<main>', '<main>\n'+poster,1).replace('<div class="gallery"','<div id="photos" class="gallery"',1)
        (tmp/'viewer.js').write_text(VIEWER_JS,encoding='utf-8')
        (tmp/'finished.html').write_text(page(p['title'],_tr('<main>\n  <p>アルバムの閲覧を終了しました。この画面を閉じてください。</p>\n</main>', '<main>\n  <p>You have finished viewing the album. You can close this page.</p>\n</main>')),encoding='utf-8')
        (tmp/'notes.js').write_text(NOTES_JS,encoding='utf-8')
        (tmp/'index.html').write_text(page(p['title'],body),encoding='utf-8');save(tmp/'album.psa',q)
        if target.exists():raise FileExistsError(_tr('同名フォルダーが作成されました。', 'A folder with this name was created.'))
        tmp.rename(target);return target/'index.html'
    finally:
        if tmp.exists():shutil.rmtree(tmp,ignore_errors=True)
