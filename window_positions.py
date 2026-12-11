"""Remember one small coordinate pair per application dialog."""
import json
import os
import re
import tempfile
from pathlib import Path

CONFIG = Path(os.environ.get('APPDATA') or Path.home()/'.config')/'PhotoScanMovie'/'windows.json'


def position_at(window,anchor):
    window.geometry(f'+{anchor.winfo_rootx()}+{anchor.winfo_rooty()}')


def editor_anchor(parent):
    anchor=getattr(parent._root(),'_image_dialog_anchor',None)
    return anchor if anchor is not None and anchor.winfo_ismapped() else None


def remember(window, title, anchor=None):
    if anchor is not None:
        position_at(window,anchor)
        return window
    key = title.split(' — ')[0]
    def load():
        try:
            data = json.loads(CONFIG.read_text(encoding='utf-8'))
            return data if isinstance(data, dict) else {}
        except (ValueError,OSError):
            return {}

    pair = load().get(key)
    last = None
    restoring = True
    def restore():
        nonlocal restoring
        if isinstance(pair,list) and len(pair)==2 and all(type(v) is int for v in pair):
            x,y = pair
            # Keep the title bar reachable when the display configuration changes.
            x = max(0,min(x,window.winfo_screenwidth()-min(window.winfo_reqwidth(),240)))
            y = max(0,min(y,window.winfo_screenheight()-80))
            window.geometry(f'+{x}+{y}')
        restoring = False

    def moved(event):
        nonlocal last
        if event.widget is window and not restoring and window.state()=='normal':
            pos = re.search(r'([+-]\d+)([+-]\d+)$',window.geometry())
            if pos:
                last = [int(pos[1]),int(pos[2])]

    def closed(event):
        if event.widget is not window or last is None or last==pair:
            return
        tmp = None
        try:
            CONFIG.parent.mkdir(parents=True,exist_ok=True)
            data = load()
            data[key] = last
            with tempfile.NamedTemporaryFile(mode='w',encoding='utf-8',dir=CONFIG.parent,delete=False) as stream:
                tmp = Path(stream.name)
                json.dump(data,stream,ensure_ascii=False)
            os.replace(tmp,CONFIG)
        except OSError:
            pass
        finally:
            if tmp:
                tmp.unlink(missing_ok=True)
    window.after_idle(restore)
    window.bind('<Configure>',moved,add='+')
    window.bind('<Destroy>',closed,add='+')
    return window
