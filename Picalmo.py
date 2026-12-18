"""Picalmo v1.1 — Japanese desktop editor."""
from language import translate as _tr
import copy, json, math, os, queue, shutil, subprocess, sys, threading, time, traceback
from pathlib import Path
import tkinter as tk
from font_picker import FontPicker
import workspace_style as ws
import shortcuts
from tkinter import ttk, filedialog as fd, messagebox as mb, simpledialog as sd, colorchooser
from PIL import Image, ImageTk
try:
    from tkinterdnd2 import TkinterDnD, DND_FILES
except ImportError:
    TkinterDnD=None
import engine as E
from history import History
from extra_captions import ExtraCaptionDialog
from group_split import split_group
from move_dialog import MoveDialog
import slide_ui, tab_transfer, scene_batch, title_cards, recovery
from album_ui import AlbumWindow
from image_editor import ImageEditor
from editor_documents import Documents
from browser_file import open_html
from window_positions import remember
from output_controls import ScreenFrame, background_palette, help_on_hover

IMG=[(_tr('画像', 'Image'),'*.jpg *.jpeg *.png *.bmp *.tif *.tiff *.webp'),(_tr('すべて', 'All files'),'*')]
AUD=[(_tr('音声', 'Audio'),'*.mp3 *.wav *.m4a *.aac *.flac *.ogg *.wma *.mp4'),(_tr('すべて', 'All files'),'*')]

def fmt(t):
    return f'{int(t//60):02d}:{t%60:05.2f}'

def num(v,lo=0,hi=1e9):
    x=float(v.get() if hasattr(v,'get') else v)
    if not math.isfinite(x) or not lo<=x<=hi:raise ValueError(f"{lo} ～ {hi}{_tr(' の数値を入力してください。', ' requires a number.')}")
    return x

def integer(v,lo=0,hi=1e9):
    x=num(v,lo,hi)
    if x!=int(x):raise ValueError(_tr('整数を指定してください。', 'Enter a whole number.'))
    return int(x)

def var(v):return tk.StringVar(value=str(v))
def field(parent,label,v,row,choices=None, col=0,width=13):
    caption=ttk.Label(parent,text=label)
    caption.grid(row=row,column=col,sticky='w',padx=4,pady=3)
    e=ttk.Combobox(parent,textvariable=v,values=choices,state='readonly',width=width) if choices else ttk.Entry(parent,textvariable=v,width=width)
    tips = {'fps':_tr('1秒間に表示するコマ数です。数値が大きいほど動きが滑らかになり、作成時間が長くなります。', 'Frames per second. Higher values give smoother motion and take longer to render.'),
            _tr('CRF（小さいほど高画質）', 'CRF (lower = higher quality)'):_tr('H.264の画質設定（0～51）です。小さいほど高画質で、通常はファイルも大きくなります。', 'H.264 quality from 0 to 51. Lower values generally increase quality and file size.')}
    if label in tips:
        for widget in (caption,e): help_on_hover(widget,tips[label])
    e.grid(row=row,column=col+1,sticky='ew',padx=4,pady=3);return e

def button(parent,text,cmd,**kw):return ttk.Button(parent,text=text,command=cmd,**kw)

def modal(root,title):
    w=tk.Toplevel(root);w.title(title);w.transient(root);w.grab_set();w.geometry('+%d+%d'%(root.winfo_rootx()+35,root.winfo_rooty()+35));return remember(w,title)

EFFECT_HELP={
    E.SPLIT: _tr('中央から左右または上下に開きます。切替の向きで軸を選びます。', 'Open from the center along the selected transition axis.'),
    E.COVER: _tr('スキャン方向に前の写真を巻き取ります。「スキャン無し」では「切替の向き」を使います。', 'Roll up in the scan direction. No scan uses the transition direction.'),
    E.CRASH: _tr('前の写真にひびが入り、破片が飛び散ります。', 'The previous photo cracks and scatters into fragments.'),
    _tr('なし', 'None'):_tr('効果なし。前の映像から次の映像へ瞬時に切り替えます。', 'Switch instantly to the next scene.'),
    _tr('フェード', 'Fade'):_tr('前の映像が白画面へ徐々に変わり、そこから次の映像が現れます。', 'Fade to white and then reveal the next scene.'),
    _tr('クロスフェード', 'Crossfade'):_tr('前の映像が薄くなりながら、次の映像が重なって現れます。', 'Blend the previous scene into the next.'),
    _tr('プッシュ', 'Push'):_tr('次の映像が前の映像を画面外へ押し出します。方向を指定できます。', 'Push the previous scene out in the selected direction.'),
    _tr('ワイプ', 'Wipe'):_tr('境界線が移動し、前の映像を次の映像へ徐々に置き換えます。方向を指定できます。', 'Reveal the next scene along a moving edge.'),
    _tr('ディゾルブ', 'Dissolve'):_tr('細かなランダムな点で前の映像を次の映像に置き換えます。', 'Replace random pixels with the next scene.'),
    _tr('グリッター', 'Glitter'):_tr('きらめく粒を伴いながら次の映像へ切り替えます。', 'Reveal the next scene with sparkling particles.'),
    _tr('スイッチ', 'Cut'):_tr('瞬時に次の映像に切り替えます。切替時間の重複はありません。', 'Cut to the next scene without overlap.'),
    _tr('ズーム', 'Zoom'):_tr('次の映像が拡大しながら前の映像に重なります。', 'Zoom the new scene in over the previous one.'),
    _tr('パン', 'Pan'):_tr('押し出しとクロスフェードを組み合わせた移動効果です。方向を指定できます。', 'Combine a push with a crossfade in the selected direction.'),
    _tr('回転', 'Rotate'):_tr('次の映像が回転・拡大しながら重なります。方向により回転向きが変わります。', 'Rotate and enlarge the next scene in the selected direction.'),
    _tr('スライド', 'Slide'):_tr('次の映像が前の映像の上に滑り込みます。方向を指定できます。', 'Slide the next scene over the previous one.'),
    _tr('暗転', 'Fade to black'):_tr('前の映像が黒画面へ徐々に変わり、そこから次の映像が現れます。', 'Fade to black and then reveal the next scene.'),
}

class EffectTooltip:
    """Hover help for the selected effect, and (where Tk exposes it) each dropdown item."""
    def __init__(self,widget,variable,label=None):
        self.widget=widget;self.variable=variable;self.window=None;self.job=None;self.key=None;self.dropdown=None
        for w in (widget,label):
            if w is None:continue
            w.bind('<Enter>',self.enter,add='+');w.bind('<Leave>',self.leave,add='+')
            w.bind('<ButtonPress>',self.leave,add='+');w.bind('<Destroy>',self.leave,add='+')
        widget.bind('<<ComboboxSelected>>',self.leave,add='+')
        variable.trace_add('write',self.changed)
        # Native ttk popup listbox is an implementation detail. If unavailable,
        # selected-effect hover still works on every platform.
        try:
            t=widget.tk;pop=t.call('ttk::combobox::PopdownWindow',widget._w);lb=pop+'.f.l';self.dropdown=lb
            if not int(t.call('winfo','exists',lb)):return
            command=widget.register(self.list_motion);leave=widget.register(self.leave)
            t.call('bind',lb,'<Motion>','+'+command+' %y')
            for event in ('<Leave>','<ButtonRelease-1>','<Escape>','<Unmap>'):
                t.call('bind',lb,event,'+'+leave)
            t.call('bind',pop,'<Unmap>','+'+leave)
        except tk.TclError:self.dropdown=None
    def changed(self,*_):self.leave()
    def enter(self,event):
        w=event.widget
        self.schedule(self.variable.get(),w.winfo_rootx(),w.winfo_rooty()+w.winfo_height()+4)
    def list_motion(self,y):
        try:
            t=self.widget.tk;lb=self.dropdown;i=int(t.call(lb,'nearest',int(y)));box=t.call(lb,'bbox',i)
            if not box:return self.leave()
            _,by,_,bh=map(int,t.splitlist(box));y=int(y)
            if not by<=y<by+bh:return self.leave()
            name=str(t.call(lb,'get',i));x=int(t.call('winfo','rootx',lb))+int(t.call('winfo','width',lb))+8
            self.schedule(name,x,int(t.call('winfo','rooty',lb))+by)
        except (tk.TclError,ValueError,TypeError):self.leave()
    def schedule(self,name,x,y):
        if name==self.key:return
        self.leave()
        if name not in EFFECT_HELP:return
        self.key=name;self.job=self.widget.after(450,lambda:self.show(name,x,y))
    def show(self,name,x,y):
        self.job=None
        if name!=self.key:return
        w=tk.Toplevel(self.widget);self.window=w;w.withdraw();w.overrideredirect(True)
        try:w.attributes('-topmost',True)
        except tk.TclError:pass
        tk.Label(w,text=name+'\n'+EFFECT_HELP[name],justify='left',wraplength=300,bg='#fffbe5',fg='#222222',relief='solid',borderwidth=1,padx=8,pady=6).pack()
        w.update_idletasks();x=max(0,min(x,w.winfo_screenwidth()-w.winfo_reqwidth()-8));y=max(0,min(y,w.winfo_screenheight()-w.winfo_reqheight()-8));w.geometry(f'+{x}+{y}');w.deiconify()
    def leave(self,*_):
        if self.job is not None:
            try:self.widget.after_cancel(self.job)
            except tk.TclError:pass
            self.job=None
        if self.window is not None:
            try:self.window.destroy()
            except tk.TclError:pass
            self.window=None
        self.key=None

def bundle_name(name):
    name=name.strip()
    if name.lower().endswith('.psm'):name=name[:-4].rstrip()
    if not name or name in ('.','..') or name.endswith('.') or any(c in '<>:"/\\|?*' or ord(c)<32 for c in name):
        raise ValueError(_tr('フォルダー名に使用できる名前を入力してください。', 'Enter a valid folder name.'))
    if name.split('.')[0].upper() in {'CON','PRN','AUX','NUL',*[f'COM{i}' for i in range(1,10)],*[f'LPT{i}' for i in range(1,10)]}:
        raise ValueError(_tr('Windowsで予約されている名前は使用できません。', 'This name is reserved by Windows.'))
    return name

def settings_panel(app,title):
    """Place the settings inside the slideshow tab; keep other tabs accessible."""
    panel=ttk.Frame(app.slide_page,padding=12)
    panel.place(x=0,y=0,relwidth=1,relheight=1)
    panel.lift()
    app.slide_settings=panel
    def closed(event):
        if event.widget is panel and app.slide_settings is panel:
            app.slide_settings=None
    panel.bind('<Destroy>',closed)
    ttk.Label(panel,text=title,style='Heading.TLabel').pack(anchor='w',pady=(0,8))
    scroll=ttk.Scrollbar(panel,orient='vertical')
    scroll.pack(side='right',fill='y')
    canvas=tk.Canvas(panel,bg=ws.BASE,highlightthickness=0,yscrollcommand=scroll.set)
    canvas.pack(fill='both',expand=True)
    scroll.configure(command=canvas.yview)
    form=ttk.Frame(canvas,padding=12)
    canvas.create_window(0,0,anchor='nw',window=form)
    form.bind('<Configure>',lambda e:canvas.configure(scrollregion=canvas.bbox('all')))
    panel.focus_set()
    return panel,form


class OutputDialog:
    """Step 1 of a new slideshow: no audio or project edits until step 2 commits."""
    def __init__(self,app,incoming=None):
        self.incoming=incoming
        self.app=app
        self.w,f=settings_panel(app,_tr('1. 出力画面サイズ・動画設定', '1. Output size and video settings'))
        self.p=E.default_project()
        ttk.Label(f,text=_tr('最初に出力画面サイズを決めます。', 'Choose the output dimensions first.'),font=('TkDefaultFont',12,'bold')).grid(row=0,column=0,columnspan=4,sticky='w',pady=(0,10))
        self.v={k:var('' if k in ('width','height') else self.p[k]) for k in ('width','height','fps','quality','gap')};self.bg=var(self.p['background'])
        def setting(label, key, row, choices=None):
            entry = field(f, label, self.v[key], row, choices, width=10)
            entry.grid_configure(sticky='w')
            f.grid_slaves(row=row, column=0)[0].grid_configure(sticky='e')

        setting(_tr('横幅（px）', 'Width (px)'), 'width', 1)
        setting(_tr('高さ（px）', 'Height (px)'), 'height', 2)
        presets = ttk.Frame(f)
        presets.grid(row=3, column=1, sticky='w', padx=4, pady=(2, 8))
        button(presets, _tr('画面上で枠を指定…', 'Select frame on screen…'),
               lambda: ScreenFrame(self.w, self.v['width'], self.v['height'])).grid(row=0, column=0, sticky='ew')
        for i, (w, h) in enumerate([(1000,320),(1920,1080),(1280,720),(1080,1920),(1080,1080)], 1):
            button(presets, f'{w}×{h}', lambda w=w,h=h: (self.v['width'].set(w), self.v['height'].set(h))).grid(
                row=i//3, column=i%3, sticky='ew', padx=1, pady=1)
        setting('fps', 'fps', 4, [24,25,30,50,60])
        setting(_tr('CRF（小さいほど高画質）', 'CRF (lower = higher quality)'), 'quality', 5)
        setting(_tr('写真間の隙間（px）', 'Gap between photos (px)'), 'gap', 6)
        background_palette(f, 7, self.bg, col=0, label_anchor='e')
        actions = ttk.Frame(f)
        actions.grid(row=8, column=1, sticky='w', padx=4, pady=(12,0))
        button(actions, _tr('次へ：動画時間設定', 'Next: video duration'), self.ok, style='Accent.TButton').pack(side='left')
        button(actions, _tr('キャンセル', 'Cancel'), self.w.destroy).pack(side='left', padx=6)
    def ok(self):
        try:
            if not self.v['width'].get().strip() or not self.v['height'].get().strip():
                raise ValueError(_tr('画面上で枠を指定するか、横幅と高さを入力してください。', 'Draw a frame on screen or enter its width and height.'))
            for k,lo,hi in [('width',2,8192),('height',2,8192),('fps',1,120),('quality',0,51),('gap',0,1000)]:self.p[k]=integer(self.v[k],lo,hi)
            if self.p['width']%2 or self.p['height']%2:raise ValueError(_tr('横幅・高さは偶数にしてください。', 'Width and height must be even.'))
            self.p['background']=self.bg.get()
        except Exception as e:mb.showerror(_tr('設定エラー', 'Invalid setting'),str(e),parent=self.w);return
        self.w.destroy();AudioDialog(self.app,True,initial=self.p,incoming=self.incoming)

class AudioDialog:
    def __init__(self,app,new=False,audio_only=False,initial=None,incoming=None):
        self.incoming=incoming
        self.app=app;self.new=new;self.audio_only=audio_only and not new;self.p=copy.deepcopy(initial) if initial is not None else (E.default_project() if new else copy.deepcopy(app.p))
        title=_tr('2. BGM・動画時間設定', '2. Music and duration') if new else (_tr('BGM・時間・音量', 'Music and duration') if self.audio_only else _tr('BGM・動画出力設定', 'Audio and video settings'))
        self.w,f=settings_panel(app,title)
        self.path=var(self.p['audio']);self.length=self.p['audio_length'];self.info=var(_tr('音声ファイルを選択してください。', 'Select an audio file.') if not self.length else 'BGM：'+fmt(self.length));self.waves=[]
        ttk.Label(f,text=_tr('出力サイズを確定しました。動画全体の時間の決め方を選択します。', 'Output size set. Choose how to set the video duration.') if new else _tr('写真・字幕を保持したままBGM・時間・音量を変更できます。', 'Change music, duration and volume while keeping your photos and captions.'),font=('TkDefaultFont',11,'bold')).grid(row=0,column=0,columnspan=4,sticky='w',pady=(0,8))
        ttk.Entry(f,textvariable=self.path,state='readonly',width=53).grid(row=1,column=0,columnspan=3,sticky='ew',padx=4);button(f,_tr('BGMを選択…', 'Select music…') if new else _tr('BGMを変更…', 'Change music…'),self.choose).grid(row=1,column=3)
        ttk.Label(f,textvariable=self.info).grid(row=2,column=0,columnspan=4,sticky='w',pady=5)
        self.canvas=tk.Canvas(f,width=570,height=66,bg='#172531',highlightthickness=0);self.canvas.grid(row=3,column=0,columnspan=4,sticky='ew')
        self.v={k:var(self.p[k]) for k in ['start','end','volume','fade_in','fade_out','width','height','fps','quality','gap']}
        field(f,_tr('開始位置（秒）', 'Start (s)'),self.v['start'],4);field(f,_tr('終了位置（秒）', 'End (s)'),self.v['end'],4,col=2)
        field(f,_tr('音量（%）', 'Volume (%)'),self.v['volume'],5)
        presets=ttk.Frame(f);presets.grid(row=5,column=2,columnspan=2,sticky='w')
        for gain in (0,25,50,75,100):button(presets,f'{gain}%',lambda g=gain:self.v['volume'].set(str(g)),width=5).pack(side='left',padx=1)
        self.gain=tk.DoubleVar(value=float(self.p['volume']))
        ttk.Scale(f,from_=0,to=200,variable=self.gain,command=self.volume_slide).grid(row=6,column=0,columnspan=4,sticky='ew',padx=4)
        self.v['volume'].trace_add('write',self.volume_entry)
        field(f,_tr('音フェードイン（秒）', 'Audio fade-in (s)'),self.v['fade_in'],7);field(f,_tr('音フェードアウト（秒）', 'Audio fade-out (s)'),self.v['fade_out'],7,col=2)
        ttk.Label(f,text=_tr('100%＝元の音量、50%＝半分の振幅、0%＝無音。設定はPSM・MP4に反映。', '100% = original volume, 50% = half amplitude, 0% = silent. Used in the project and MP4.')).grid(row=8,column=0,columnspan=4,sticky='w',pady=4)
        self.bg=var(self.p['background'])
        if new:
            ttk.Label(f,text=f"{_tr('出力：', 'Output: ')}{self.p['width']}×{self.p['height']}px / {self.p['fps']}fps").grid(row=9,column=0,columnspan=4,sticky='w',pady=5)
        elif not self.audio_only:
            button(f,_tr('画面上で枠を指定…', 'Select frame on screen…'),lambda:ScreenFrame(self.w,self.v['width'],self.v['height'])).grid(row=14,column=0,columnspan=2,sticky='w')
            field(f,_tr('横幅（px）', 'Width (px)'),self.v['width'],9);field(f,_tr('高さ（px）', 'Height (px)'),self.v['height'],9,col=2)
            field(f,'fps',self.v['fps'],10,[24,25,30,50,60]);field(f,_tr('CRF（小さいほど高画質）', 'CRF (lower = higher quality)'),self.v['quality'],10,col=2)
            field(f,_tr('写真間の隙間（px）', 'Gap between photos (px)'),self.v['gap'],11);background_palette(f,11,self.bg)
        self.time=var('');ttk.Label(f,textvariable=self.time,font=('TkDefaultFont',14,'bold'),foreground='#176b63').grid(row=12,column=0,columnspan=4,pady=10)
        button(f,_tr('次へ：スキャン方向', 'Next: scan direction') if new else _tr('変更を適用', 'Apply changes'),self.ok,style='Accent.TButton').grid(row=13,column=0,columnspan=3,sticky='ew',pady=5);button(f,_tr('キャンセル', 'Cancel'),self.w.destroy).grid(row=13,column=3,sticky='ew')
        for k in ('start','end'):self.v[k].trace_add('write',lambda *_:self.draw())
        self.mode=var('auto' if self.p.get('auto_duration') else 'audio' if new or self.path.get() else 'manual')
        self.manual_seconds=var(E.duration(self.p) if E.duration(self.p)>0 else 60)
        self.audio_widgets=[]
        for child in f.grid_slaves():
            row=int(child.grid_info()['row'])
            if 1<=row<=8:self.audio_widgets.append(child)
            child.grid_configure(row=row+2)
        modes=ttk.Frame(f);modes.grid(row=0,column=0,columnspan=4,sticky='w')
        ttk.Radiobutton(modes,text=_tr('BGMを使用する（曲の長さ）', 'Use music duration'),variable=self.mode,value='audio',command=self.mode_changed).pack(side='left',padx=4)
        ttk.Radiobutton(modes,text=_tr('BGMなし（時間を指定）', 'No music (set duration)'),variable=self.mode,value='manual',command=self.mode_changed).pack(side='left',padx=4)
        ttk.Radiobutton(modes,text=_tr('素材に合わせて自動計算','Calculate from photos'),variable=self.mode,value='auto',command=self.mode_changed).pack(side='left',padx=4)
        self.base_seconds=var(self.p.get('seconds_per_photo',6))
        self.auto_row=ttk.Frame(f)
        self.auto_row.grid(row=1,column=0,columnspan=4,sticky='ew',pady=4)
        ttk.Label(self.auto_row,text=_tr('写真1枚あたりの秒数','Seconds per photo')).pack(side='left',padx=4)
        ttk.Entry(self.auto_row,textvariable=self.base_seconds,width=8).pack(side='left',padx=4)
        ttk.Label(self.auto_row,text=_tr('写真の追加・削除に合わせて合計時間が変わります。','Adding or removing photos changes the total.')).pack(side='left',padx=4)
        self.base_seconds.trace_add('write',lambda *_:self.draw())
        self.manual_row=ttk.Frame(f);self.manual_row.grid(row=1,column=0,columnspan=4,sticky='ew',pady=4)
        ttk.Label(self.manual_row,text=_tr('動画全体の時間（秒）', 'Total duration (s)')).pack(side='left',padx=4)
        self.manual_entry=ttk.Entry(self.manual_row,textvariable=self.manual_seconds,width=14);self.manual_entry.pack(side='left',padx=4)
        ttk.Label(self.manual_row,text=_tr('例：215秒＝3分35秒', 'Example: 215 s = 3 min 35 s')).pack(side='left',padx=4)
        self.manual_seconds.trace_add('write',lambda *_:self.draw())
        if self.length and self.path.get():self.load_wave()
        self.mode_changed()
    def mode_changed(self):
        manual=self.mode.get()=='manual'
        for child in self.audio_widgets:
            if self.mode.get()!='audio':child.grid_remove()
            else:child.grid()
        if self.mode.get()=='auto':self.auto_row.grid()
        else:self.auto_row.grid_remove()
        if manual:self.manual_row.grid()
        else:self.manual_row.grid_remove()
        self.draw()
    def volume_slide(self,value):
        self.v['volume'].set(str(round(float(value))))
    def volume_entry(self,*_):
        try:self.gain.set(num(self.v['volume'],0,200))
        except (ValueError,tk.TclError):pass
    def choose(self):
        path=fd.askopenfilename(parent=self.w,filetypes=AUD)
        if not path:return
        try:self.length=E.probe(path)
        except Exception as e:mb.showerror(_tr('BGM読込エラー', 'Could not load audio'),str(e),parent=self.w);return
        self.mode.set('audio');self.mode_changed();self.path.set(path);self.v['start'].set('0');self.v['end'].set(str(self.length))
        for k in ('fade_in','fade_out'):
            try:value=num(self.v[k],0,1e9)
            except ValueError:value=0
            self.v[k].set(str(min(value,self.length)))
        self.info.set('BGM：'+fmt(self.length));self.load_wave();self.draw()
    def load_wave(self):
        try:self.waves=E.waveform(self.path.get(),0,self.length)
        except Exception:self.waves=[]
    def draw(self):
        if hasattr(self,'mode') and self.mode.get()=='auto':
            try:
                project=dict(self.p,auto_duration=True,audio='',seconds_per_photo=num(self.base_seconds,.01,86400),fps=integer(self.v['fps'],1,120))
                seconds=E.plan(project)[1]/project['fps'] if project['scenes'] else 0.
                self.time.set(_tr('動画全体：','Total duration: ')+fmt(seconds)+_tr('（自動計算・BGMなし）',' (automatic, no music)'))
            except ValueError as error:
                self.time.set(str(error))
            return
        if hasattr(self,'mode') and self.mode.get()=='manual':
            try:t=num(self.manual_seconds,0,86400);self.time.set(_tr('動画全体：', 'Total duration: ')+fmt(t)+_tr('（%.3f秒）・BGMなし', ' (%.3f s) · No music')%t)
            except ValueError:self.time.set(_tr('時間を入力してください', 'Enter the duration'))
            return
        try:a=float(self.v['start'].get());b=float(self.v['end'].get());self.time.set(_tr('動画全体：', 'Total duration: ')+fmt(max(0,b-a))+_tr('（%.3f秒）', ' (%.3f s)')%max(0,b-a))
        except Exception:a=b=0;self.time.set(_tr('時間を入力してください', 'Enter the duration'))
        self.canvas.delete('all');w=570;h=66
        if self.length:
            self.canvas.create_rectangle(w*a/self.length,0,w*b/self.length,h,fill='#243f52',outline='')
            for i,x in enumerate(self.waves):
                xx=w*i/max(1,len(self.waves));amp=min(30, max(1,x*31));self.canvas.create_line(xx,33-amp,xx,33+amp,fill='#8bc4e8')
        self.canvas.create_line(0,33,w,33,fill='#688493')
    def ok(self):
        try:
            d=copy.deepcopy(self.p)
            d['auto_duration']=self.mode.get()=='auto'
            if d['auto_duration']:
                d.update(audio='',audio_length=0.,start=0.,end=0.,seconds_per_photo=num(self.base_seconds,.01,86400))
            elif self.mode.get()=='manual':
                d.update(audio='',audio_length=0.,start=0.,end=num(self.manual_seconds,.001,86400))
            else:
                if not self.path.get():raise ValueError(_tr('BGMを選択してください。', 'Select a music file.'))
                d['audio']=self.path.get();d['audio_length']=self.length;d['start']=num(self.v['start'],0,self.length);d['end']=num(self.v['end'],0,self.length+.000001)
                if E.duration(d)<=0:raise ValueError(_tr('終了位置は開始位置より後にしてください。', 'End time must be later than start time.'))
                for k,hi in [('volume',200),('fade_in',E.duration(d)),('fade_out',E.duration(d))]:d[k]=num(self.v[k],0,hi)
            for k,lo,hi in [('width',2,8192),('height',2,8192),('fps',1,120),('quality',0,51),('gap',0,1000)]:d[k]=integer(self.v[k],lo,hi)
            if d['width']%2 or d['height']%2:raise ValueError(_tr('H.264出力のため横幅・高さは偶数にしてください。', 'H.264 requires even width and height.'))
            if not E.time_ready(d):raise ValueError(_tr('動画時間は1フレーム以上にしてください。', 'Duration must be at least one frame.'))
            d['background']=self.bg.get()
            old=self.app.p
            timing_changed=any(d.get(k)!=old.get(k) for k in ('auto_duration','seconds_per_photo','audio','audio_length','start','end','width','height','fps','gap'))
            if d['scenes'] and timing_changed:
                try:E.plan(d)
                except ValueError as e:
                    # Keep the existing project intact unless the user explicitly releases fixed durations.
                    retry=copy.deepcopy(d)
                    for scene in retry['scenes']:scene['fixed']=False
                    try:E.plan(retry)
                    except ValueError:raise e
                    if not mb.askyesno(_tr('時間配分の確認', 'Check timing'),str(e)+_tr('\n全素材の時間固定を解除して再配分しますか？', '\nUnlock all scene durations and redistribute the time?'),parent=self.w):return
                    d=retry
            if self.new:
                self.choose_direction(d)
                return
            self.app.p=d;self.app.refresh();self.w.destroy()
            if not self.new and timing_changed and d['markers']:
                self.app.status.set(_tr('BGM・時間設定を変更しました。マーカーの時刻は維持しています。変更後の時間・曲に合わせて確認してください。', 'Timing updated. Marker times were preserved. Check them against the new music and duration.'))
        except Exception as e:mb.showerror(_tr('設定エラー', 'Invalid setting'),str(e),parent=self.w)

    def choose_direction(self, project):
        panel,form = settings_panel(self.app,_tr('3. スキャン方向', '3. Scan direction'))
        direction = var(project.get('default_direction',E.SCAN_DIRECTIONS[0]))
        ttk.Label(form,text=_tr('新しいグループの初期設定です。グループごとに変更できます。',
                                'Choose a default for new groups. You can change it for each group.')).pack(anchor='w')
        for label in E.SCAN_DIRECTIONS:
            ttk.Radiobutton(form,text=label,variable=direction,value=label).pack(anchor='w',pady=4)
        ttk.Label(form,text=_tr('「スキャン無し」は写真を画面内に並べて静止表示します。',
                                'No scan fits the photos into a still grid.')).pack(anchor='w',pady=6)

        def back():
            panel.destroy()
            self.app.slide_settings = self.w
            self.w.focus_set()

        def cancel():
            panel.destroy()
            self.w.destroy()

        def finish():
            project['default_direction'] = direction.get()
            self.app.file = None
            self.app.frame = self.app.selected = 0
            self.app.history.reset(E.default_project())
            self.app.p = project
            cancel()
            if self.incoming:
                tab_transfer.append_slides(self.app,self.incoming)
            else:
                self.app.refresh()

        row = ttk.Frame(form)
        row.pack(anchor='w',pady=8)
        button(row,_tr('確定して素材編集へ','Confirm and edit scenes'),finish,style='Accent.TButton').pack(side='left')
        button(row,_tr('戻る','Back'),back).pack(side='left',padx=6)
        button(row,_tr('キャンセル','Cancel'),cancel).pack(side='left')


class App:
    def __init__(self,root):
        self.root=root
        self.help_menus={}
        root.iconphoto(True,tk.PhotoImage(master=root,file=str(E.BASE/"Picalmo.png")))
        root.title('Picalmo v1.1')
        width = min(1360, max(480,root.winfo_screenwidth()-32))
        height = min(850, max(400,root.winfo_screenheight()-90))
        root.geometry(f'{width}x{height}')
        root.minsize(min(1000,width), min(640,height))
        self.p=E.default_project();self.file=None;self.selected=0;self.renderer=None;self.playing=False;self.audio_proc=None;self.frame=0;self.clock=0;self.range_end=None;self.render_busy=False;self.dirty=False;self._refreshing=False;self._seek=False;self.fonts=None;self.wave=[];self.last_image=None;self.export_cancel=None;self.wave_key=None
        self.history=History(self.p)
        ws.configure(root)
        self.tabs = ttk.Notebook(root,style='Workspace.TNotebook')
        self.tabs.pack(fill='both',expand=True)
        self.image_page = ttk.Frame(self.tabs)
        self.album_page = ttk.Frame(self.tabs)
        self.slide_page = ttk.Frame(self.tabs)
        for page,label in ((self.image_page,_tr('画像編集', 'Image Editor')),(self.album_page,_tr('アルバム', 'Album')),(self.slide_page,_tr('スライドショウ', 'Slideshow'))):
            self.tabs.add(page,text=label)
        self.logo=tk.PhotoImage(master=root,file=str(E.BASE/'Picalmo.png')).subsample(8)
        tk.Label(self.tabs,image=self.logo,bg='#192528').place(x=12,y=9)
        tk.Label(self.tabs,text='Picalmo',font=('Segoe UI',14,'bold'),bg='#192528',fg='white').place(x=51,y=10)
        from language import language_menu
        language_menu(self.tabs)
        self.documents = Documents(self,self.image_page,ImageEditor)
        self.album_window = AlbumWindow(self,self.album_page)
        slide_ui.build(self,modal,EffectTooltip,DND_FILES if TkinterDnD else None)
        self.slide_settings=None
        self.slide_start=ttk.Frame(self.slide_page,padding=(16,8))
        ttk.Label(self.slide_start,text=_tr('プレビュー', 'Preview'),style='Heading.TLabel').pack(anchor='w')
        timeline_start=ttk.Frame(self.slide_start,padding=8,style='Paper.TFrame')
        timeline_start.pack(side='bottom',fill='x',pady=(8,0))
        ttk.Label(timeline_start,text=_tr('タイムライン\u3000\u300000:00', 'Timeline    00:00'),style='Paper.TLabel').pack(anchor='w')
        stage=tk.Frame(self.slide_start,bg=ws.STAGE)
        stage.pack(side='left',expand=True,fill='both')
        ws.prompt(stage,_tr('出力画面のサイズを決定', 'Choose the output size'),_tr('端末画面上で枠をドラッグして指定できます。', 'Drag a frame on your screen to choose the dimensions.'),_tr('出力サイズを設定', 'Set output size'),self.new).place(relx=.5,rely=.5,anchor='center')
        side=ttk.Frame(self.slide_start,style='Paper.TFrame',padding=16)
        side.pack(side='right',fill='y',padx=(12,0))
        for title,detail in [(_tr('出力設定', 'Output settings'),_tr('横幅\u3000—\u3000×\u3000高さ\u3000—\u3000px', 'Width — × Height — px')),(_tr('背景色', 'Background'),'■　#000000'),(_tr('BGM・時間', 'Music and duration'),_tr('未設定', 'Not set')),(_tr('素材・グループ', 'Scenes and groups'),_tr('写真\u30000 枚', '0 photos'))]:
            ttk.Label(side,text=title,style='PanelTitle.TLabel').pack(anchor='w',pady=(8,3))
            ttk.Label(side,text=detail,style='Paper.TLabel').pack(anchor='w',pady=(0,14))
        root.protocol('WM_DELETE_WINDOW',self.close)
        self.key_buttons = {
            str(self.image_page):shortcuts.label_buttons(self.image_editor.single_panel,shortcuts.IMAGE),
            str(self.album_page):shortcuts.label_buttons(self.album_page,shortcuts.ALBUM),
            str(self.slide_page):shortcuts.label_buttons(self.slide_page,shortcuts.SLIDE),
        }
        self.documents.activate()
        shortcuts.bind_keys(root,self.dispatch_key)
        self.active_workspace=str(self.image_page)
        self.return_pages=[]
        self.tabs.bind('<<NotebookTabChanged>>',self.tab_changed)
        self.tabs.select(self.image_page)
        root.after(100,self.tick);self.refresh();self.dirty=False
        self.recovery=recovery.Recovery(self)

    def add_help(self, bar, page, manual, bindings):
        button = ttk.Menubutton(bar,style='Flat.TMenubutton',text=_tr('ヘルプ','Help'))
        menu = tk.Menu(button, tearoff=False)
        button.configure(menu=menu)
        button.pack(side='left', padx=3)
        def show_keys():
            from image_editor import dialog
            win = dialog(self.root, _tr('ショートカットキー — ', 'Keyboard shortcuts — ')+self.tabs.tab(page,'text'))
            for row,(label,key) in enumerate(bindings.items()):
                ttk.Label(win,text=label).grid(row=row,column=0,sticky='w',padx=10,pady=2)
                ttk.Label(win,text=key).grid(row=row,column=1,sticky='w',padx=10)
            ttk.Button(win,text=_tr('閉じる', 'Close'),command=win.destroy).grid(row=len(bindings),columnspan=2,pady=6)
            win.bind('<Escape>', lambda event:win.destroy())
        menu.add_command(label=_tr('説明書', 'Manual'), accelerator='F1', command=lambda:self.manual(manual))
        menu.add_command(label=_tr('ショートカットキー', 'Keyboard shortcuts'), accelerator='F2', command=show_keys)
        self.help_menus[str(page)] = button,menu

    def tab_changed(self,event):
        current=self.tabs.select()
        if current and current!=self.active_workspace:
            # Record manual switches and Send to, but never internal image tabs.
            self.return_pages=[page for page in self.return_pages if page!=current]
            self.return_pages.append(self.active_workspace)
            self.active_workspace=current
        if current==str(self.image_page):
            self.image_editor.update_finish_button()
        if current != str(self.slide_page) and self.playing:
            self.stop()

    def return_after_finish(self,page):
        if self.tabs.select()!=str(page):
            return
        self.tab_changed(None)
        if self.return_pages:
            # Consume the visit so the next Finish cannot bounce back to a cleared tab.
            self.active_workspace=self.return_pages.pop()
            self.tabs.select(self.active_workspace)
            self.tabs.focus_set()

    def dispatch_key(self,key,event):
        if self.root.grab_current() is not None:
            return
        page = self.tabs.select()
        if page in self.help_menus and key in ('F1','F2','Alt+H'):
            button, menu = self.help_menus[page]
            if key == 'Alt+H':
                menu.tk_popup(button.winfo_rootx(), button.winfo_rooty()+button.winfo_height())
            else:
                menu.invoke(0 if key=='F1' else 1)
            return 'break'
        if page==str(self.slide_page) and self.slide_settings is not None:
            return
        widget = event.widget
        if widget.winfo_class() in ('Entry','TEntry','Text','Spinbox','TSpinbox','TCombobox'):
            if key not in ('Ctrl+O','Ctrl+S','Ctrl+Shift+S','Ctrl+N','F1'):
                return
        page = self.tabs.select()
        bindings = self.key_buttons[page]
        if page==str(self.image_page):
            if self.image_editor.batch_panel is not None:
                if self.image_editor.busy:
                    return
                bindings=self.image_editor.batch_panel.shortcut_buttons
            if key=='Ctrl+S':
                key='Ctrl+Shift+S'
            if self.image_editor.batch_panel is not None and key=='Ctrl+Shift+S':
                self.image_editor.batch_actions['show_settings']()
                self.root.update_idletasks()
            if self.image_editor.batch_panel is None:
                key=shortcuts.IMAGE_ALIASES.get(key,key)
                if self.image_editor.menu_key(key):
                    return 'break'
        elif page==str(self.slide_page) and key=='Ctrl+Shift+Z':
            key='Ctrl+Y'
        if page==str(self.album_page) and key in self.album_window.keys:
            if self.album_window.guard():self.album_window.keys[key]()
            return 'break'
        if page==str(self.slide_page) and key in self.slide_keys:
            self.slide_keys[key]()
            return 'break'
        # Prefer an active tool's Enter action over the wheel resize action.
        for control in reversed(bindings.get(key,())):
            if control.winfo_ismapped() and str(control.cget('state'))!='disabled':
                control.invoke()
                return 'break'

    def history_status(self):
        self.dirty=self.history.dirty
        for b,enabled in ((self.undo_btn,self.history.past),(self.redo_btn,self.history.future)):
            state='normal' if enabled else 'disabled';b.configure(state=state)
    def record(self):
        self.history.record(self.p,self.selected);self.history_status()
    def restore(self,redo=False):
        if not self.guard():return
        self.record()
        result=self.history.redo() if redo else self.history.undo()
        if result is None:return
        self.p,self.selected=result;self.selected=max(0,min(self.selected,len(self.p['scenes'])-1));self.refresh(jump=True)
        self.status.set((_tr('やり直しました。', 'Redone.') if redo else _tr('元に戻しました。', 'Undone.'))+' '+self.status.get())
    def undo(self):self.restore()
    def redo(self):self.restore(True)
    def extra_caption(self,group):
        s=self.current();i,a=self.current_photo()
        if not s or (not group and a is None) or not self.guard():return
        self.stop();ExtraCaptionDialog(self,group,i,(modal,var,field,button,num,integer))
    def guard(self):
        if self.render_busy:mb.showinfo(_tr('出力中', 'Export in progress'),_tr('動画出力終了後に操作してください。', 'Wait for export to finish.'),parent=self.root);return False
        return True
    def need_audio(self):
        if not E.time_ready(self.p):mb.showinfo(_tr('動画時間設定', 'Video duration'),_tr('先に動画全体の時間を設定してください。', 'Set the total duration first.'),parent=self.root);return False
        return self.guard()
    def confirm(self):
        return not self.dirty or mb.askyesno(_tr('確認', 'Confirm'),_tr('保存していない変更を破棄しますか？', 'Discard unsaved changes?'),parent=self.root)
    def finish_slide(self):
        if not self.guard() or not self.confirm():
            return
        self.stop()
        self.p = E.default_project()
        self.file = self.last_image = None
        self.selected = self.frame = self.range_end = 0
        self.history.reset(self.p)
        self.pos.set(0)
        self.clock_label.set('00:00 / 00:00')
        self.prog.configure(value=0)
        self.export_label.set('')
        self.refresh()
        self.return_after_finish(self.slide_page)

    def send_to(self,source,target,selected=False):
        tab_transfer.transfer(self,source,target,OutputDialog,selected)

    def new(self):
        if self.guard() and self.confirm():self.stop();OutputDialog(self)
    def audio(self):
        if not E.time_ready(self.p):return self.new()
        if self.guard():self.stop();return AudioDialog(self)
    def change_bgm(self):
        if not E.time_ready(self.p):return self.new()
        if self.guard():self.stop();return AudioDialog(self,audio_only=True)
    def album(self):
        self.tabs.select(self.album_page)

    def manual(self, filename='Slideshow.html'):
        path=(E.BASE/_tr(filename, filename.replace('.html', '.en.html'))).resolve()
        if not path.is_file():
            mb.showerror(_tr('説明書', 'Manual'),f"{filename}{_tr(' が見つかりません。\n', ' could not be found.\n')}"+str(path),parent=self.root);return
        try:
            open_html(path)
        except Exception as e:
            mb.showerror(_tr('説明書', 'Manual'),str(e)+_tr('\nブラウザで次のファイルを開いてください。\n', '\nOpen this file in your browser:\n')+str(path),parent=self.root)
    def open(self):
        if not self.guard() or not self.confirm():return
        path=fd.askopenfilename(filetypes=[('Picalmo','*.psm'),(_tr('すべて', 'All files'),'*')]);
        if not path:return
        try:
            p=E.open_project(path);self.stop();self.p=p;self.file=path;self.selected=0;self.frame=0;self.history.reset(p);self.refresh()
        except Exception as e:mb.showerror(_tr('読込エラー', 'Could not open file'),str(e))
    def save(self,as_new=False):
        if not self.need_audio():return
        current=Path(self.file) if self.file else None
        initial_dir=current.parent if current else (E.BASE/'projects' if (E.BASE/'projects').is_dir() else Path.home())
        path=fd.asksaveasfilename(parent=self.root,title=_tr('プロジェクトを保存（名前を変更できます）', 'Save project as'),initialdir=str(initial_dir),initialfile=current.name if current else 'Picalmo.psm',defaultextension='.psm',filetypes=[('Picalmo','*.psm')],confirmoverwrite=True)
        if not path:return
        try:
            E.save_project(self.p,path);self.file=path;self.record();self.history.mark_saved();self.history_status();self.status.set(_tr('保存しました：', 'Saved: ')+path)
        except Exception as e:mb.showerror(_tr('保存エラー', 'Could not save'),str(e),parent=self.root)
    def bundle(self):
        if not self.need_audio():return
        current=Path(self.file) if self.file else None
        d=fd.askdirectory(parent=self.root,title=_tr('素材一括保存：保存先の親フォルダーを選択', 'Pack project: choose the parent folder'),initialdir=str(current.parent if current else (E.BASE/'projects' if (E.BASE/'projects').is_dir() else Path.home())))
        if not d:return
        suggested=current.stem if current else 'Picalmo_project'
        while True:
            name=sd.askstring(_tr('素材一括保存', 'Pack project'),_tr('保存するフォルダー名・PSM名を入力してください。\n例：秋の旅行 → 秋の旅行/秋の旅行.psm', 'Enter a folder and project name.\nExample: Autumn → Autumn/Autumn.psm'),initialvalue=suggested,parent=self.root)
            if name is None:return
            suggested=name
            try:
                name=bundle_name(name);target=Path(d)/name
                target.mkdir(exist_ok=False)
            except (ValueError,FileExistsError) as e:
                mb.showerror(_tr('保存エラー', 'Could not save'),_tr('同名のフォルダーまたはファイルが存在します。別の名前を指定してください。', 'A file or folder already has that name. Choose another.') if isinstance(e,FileExistsError) else str(e),parent=self.root);continue
            except OSError as e:
                mb.showerror(_tr('保存エラー', 'Could not save'),str(e),parent=self.root);return
            break
        try:
            p=E.bundle_project(self.p,target,project_name=name+'.psm')
        except Exception as e:
            # Only remove a directory created exclusively by this operation.
            shutil.rmtree(target,ignore_errors=True);mb.showerror(_tr('保存エラー', 'Could not save'),str(e),parent=self.root);return
        self.status.set(_tr('素材一括保存しました：', 'Project packed: ')+str(p));mb.showinfo(_tr('保存完了', 'Saved'),str(p),parent=self.root)
    def close(self):
        if self.render_busy:mb.showinfo(_tr('出力中', 'Export in progress'),_tr('中止してから終了してください。', 'Cancel the export before closing.'));return
        if not self.confirm():return
        if self.album_window.busy:
            mb.showinfo(_tr('アルバム作成中', 'Creating album'),_tr('作成を中止するか、完了してから終了してください。', 'Cancel album creation or wait for it to finish.'),parent=self.root)
            return
        if any(editor.busy for editor in self.documents.editors.values()):
            mb.showinfo(_tr('一括サイズ変更中', 'Batch resize in progress'),_tr('処理を中止するか、完了してから終了してください。', 'Cancel the operation or wait for it to finish.'),parent=self.root)
            return
        if not self.album_window.confirm() or not self.documents.confirm_all():return
        self.stop();self.recovery.close();self.root.destroy()
    def current(self):
        if 0<=self.selected<len(self.p['scenes']):return self.p['scenes'][self.selected]
    def current_photo(self):
        s=self.current();sel=self.photos.selection()
        if s and sel:return int(sel[0]),s['photos'][int(sel[0])]
        if s and s['photos']:return 0,s['photos'][0]
        return None,None
    def paths(self):
        files=list(fd.askopenfilenames(filetypes=IMG))
        return files
    def new_scene(self, photos, name=None, mode=None):
        scene = E.scene(photos,name,mode)
        scene['direction'] = self.p.get('default_direction',E.SCAN_DIRECTIONS[0])
        if scene['direction']==E.NO_SCAN:
            scene['mode'] = E.MODES[0]
        return scene

    def extend_group(self,scene,photos):
        if scene['photos'][0].get('card'):
            raise ValueError(_tr('タイトル・終了画面には写真を追加できません。','Use a separate scene for photos.'))
        scene['photos'].extend(photos)
        if scene['mode'] != E.MOVE:
            scene['mode'] = E.MODES[0]

    def drop_files(self,event,into_group=False):
        if not self.need_audio():return
        try:
            paths=[x for x in self.root.tk.splitlist(event.data) if Path(x).is_file()]
            if not paths:return
            photos=[E.photo(x) for x in paths]
            if into_group and self.current():
                self.extend_group(self.current(),photos)
            elif len(photos)>1 and mb.askyesno(_tr('写真登録', 'Add photos'),_tr('複数写真を1つの連結グループにしますか？\n「いいえ」で個別写真として登録。', 'Join the photos into one group?\nChoose No to add separate scenes.')):
                self.p['scenes'].append(self.new_scene(photos,mode=E.MODES[0]));self.selected=len(self.p['scenes'])-1
            else:
                self.p['scenes'].extend(self.new_scene([a]) for a in photos);self.selected=len(self.p['scenes'])-len(photos)
            self.refresh(jump=True)
        except Exception as e:mb.showerror(_tr('画像エラー', 'Image error'),str(e))
    def photo_drag_start(self,e):self.photo_drag_item=self.photos.identify_row(e.y)
    def photo_drag_end(self,e):
        a=getattr(self,'photo_drag_item','');b=self.photos.identify_row(e.y);s=self.current()
        if a and b and a!=b and s and self.guard():
            i,j=int(a),int(b);order=list(range(len(s['photos'])));order.insert(j,order.pop(i));s['photos']=[s['photos'][k] for k in order]
            for pause in s['pauses']:
                if 'photo' in pause:pause['photo']=order.index(pause['photo'])
            self.refresh(jump=True);self.photos.selection_set(str(j))
    def add_group(self):
        if not self.need_audio():return
        paths=self.paths()
        if paths:
            try:self.p['scenes'].append(self.new_scene([E.photo(x) for x in paths],mode=E.MODES[0]));self.selected=len(self.p['scenes'])-1;self.refresh(jump=True)
            except Exception as e:mb.showerror(_tr('画像エラー', 'Image error'),str(e))
    def add_single(self):
        if not self.need_audio():return
        paths=self.paths()
        if paths:
            try:
                new=[self.new_scene([E.photo(x)]) for x in paths];self.p['scenes'].extend(new);self.selected=len(self.p['scenes'])-len(new);self.refresh(jump=True)
            except Exception as e:mb.showerror(_tr('画像エラー', 'Image error'),str(e))
    def add_joined(self):
        if not self.need_audio():return
        path=fd.askopenfilename(filetypes=IMG)
        if not path:return
        try:
            a=E.photo(path);w,h=a['w'],a['h'];text=sd.askstring(_tr('連結済み画像の境界', 'Panorama boundaries'),f"{_tr('サイズ ', 'Size ')}{w}×{h}{_tr('px\n各写真の境界X座標をカンマで入力（例：450,900,1350）\n空欄なら1枚として使用。', 'px\nEnter photo boundary X coordinates, separated by commas (e.g. 450,900,1350). Leave blank for one photo.')}",parent=self.root)
            if text is None:return
            xs=[0]+[int(x.strip()) for x in text.replace('、',',').split(',') if x.strip()]+[w]
            if xs!=sorted(set(xs)):raise ValueError(_tr('境界は左から昇順に指定してください。', 'Enter the boundaries in ascending order from the left.'))
            self.p['scenes'].append(self.new_scene([E.photo(path,[x,0,y,h]) for x,y in zip(xs,xs[1:])],Path(path).stem,E.MODES[0]));self.selected=len(self.p['scenes'])-1;self.refresh(jump=True)
        except Exception as e:mb.showerror(_tr('画像エラー', 'Image error'),str(e))
    def add_to_group(self):
        s=self.current()
        if not s or not self.guard():return
        paths=self.paths()
        if paths:
            try:self.extend_group(s,[E.photo(x) for x in paths]);self.refresh(jump=True)
            except Exception as e:mb.showerror(_tr('画像エラー', 'Image error'),str(e))
    def move(self,d):
        if not self.guard():return
        i=self.selected;j=i+d;ss=self.p['scenes']
        if 0<=i<len(ss) and 0<=j<len(ss):ss[i],ss[j]=ss[j],ss[i];self.selected=j;self.refresh(jump=True)
    def drag_start(self,e):self.drag_item=self.tree.identify_row(e.y)
    def drag_end(self,e):
        a=getattr(self,'drag_item','');b=self.tree.identify_row(e.y)
        if a and b and a!=b and self.guard():
            ss=self.p['scenes'];i=int(a);j=int(b);ss.insert(j,ss.pop(i));self.selected=j;self.refresh(jump=True)
    def delete(self):
        if self.current() and self.guard() and mb.askyesno(_tr('素材削除', 'Remove scene'),_tr('選択素材をプロジェクトから削除しますか？ 元画像は残ります。', 'Remove the selected scene? The original files will be kept.')):
            self.p['scenes'].pop(self.selected);self.selected=max(0,min(self.selected,len(self.p['scenes'])-1));self.refresh(jump=True)
    def duplicate(self):
        if self.current() and self.guard():self.p['scenes'].insert(self.selected+1,copy.deepcopy(self.current()));self.selected+=1;self.refresh(jump=True)
    def split_dialog(self):
        s=self.current()
        if not s or not self.guard():return
        if s['mode']!=E.MODES[0] or len(s['photos'])<2:
            mb.showinfo(_tr('グループ分割', 'Split group'),_tr('2枚以上のスキャングループを選択してください。', 'Select a scan group with at least two photos.'),parent=self.root);return
        self.stop();w=modal(self.root,_tr('グループ分割', 'Split group'));w.geometry('760x530');w.minsize(620,420)
        n=len(s['photos']);index=self.selected
        ttk.Label(w,text=_tr('分割する写真の境界を選択（複数選択可）', 'Choose where to split the group (multiple allowed)'),style='Heading.TLabel').pack(anchor='w',padx=12,pady=(12,4))
        ttk.Label(w,text=_tr('例：20枚を10枚ずつ → 10 / 5・10・15を選択 → 4グループ', 'Example: split after photos 5, 10 and 15 for four groups of five.'),wraplength=700).pack(anchor='w',padx=12)
        f=ttk.Frame(w);f.pack(fill='both',expand=True,padx=12,pady=8)
        lb=tk.Listbox(f,selectmode='multiple',exportselection=False,height=12);sc=ttk.Scrollbar(f,command=lb.yview);lb.configure(yscrollcommand=sc.set);sc.pack(side='right',fill='y');lb.pack(side='left',fill='both',expand=True)
        for k in range(1,n):
            a,b=s['photos'][k-1:k+1];lb.insert('end',f"{k:02d}{_tr('枚目の後   ', ' — split after this photo   ')}{Path(a['path']).name}  ｜  {Path(b['path']).name}")
        row=ttk.Frame(w);row.pack(fill='x',padx=12);step=var(10)
        ttk.Label(row,text=_tr('指定枚数ごと：', 'Every N photos: ')).pack(side='left');ttk.Entry(row,textvariable=step,width=6).pack(side='left')
        def every():
            try:k=integer(step,1,n-1)
            except Exception as e:mb.showerror(_tr('分割位置', 'Split positions'),str(e),parent=w);return
            lb.selection_clear(0,'end')
            for i in range(k,n,k):lb.selection_set(i-1)
            update()
        button(row,_tr('選択する', 'Select'),every).pack(side='left',padx=5);button(row,_tr('選択解除', 'Deselect'),lambda:(lb.selection_clear(0,'end'),update())).pack(side='left')
        desc=var('');ttk.Label(w,textvariable=desc,wraplength=700,foreground='#155e75').pack(fill='x',padx=12,pady=8)
        def cuts():return [i+1 for i in lb.curselection()]
        def update(*_):
            b=[0]+cuts()+[n];desc.set(f"{len(b) - 1}{_tr('グループ：', 'Group: ')}"+' / '.join(f"{y - x}{_tr('枚', ' photos')}" for x,y in zip(b,b[1:])))
        lb.bind('<<ListboxSelect>>',update);update()
        ttk.Label(w,text=_tr('写真の字幕・書式を継承。分割境界をまたぐグループ字幕のみ削除します。新しい境界の切替は「なし」です。', 'Photo captions and styles are retained. Captions spanning a split are removed. New boundaries use no transition.'),wraplength=700).pack(fill='x',padx=12)
        def ok():
            try:q,report=split_group(self.p,index,cuts())
            except Exception as e:mb.showerror(_tr('分割できません', 'Cannot split'),str(e),parent=w);return
            msg=f"{report['groups']}{_tr('グループに分割します。\n引き継ぐグループ字幕：', ' groups.\nGroup captions retained: ')}{report['kept']}{_tr('件\n削除するグループ字幕：', '\nGroup captions removed: ')}{len(report['dropped'])}{_tr('件', ' entries')}"
            if report['dropped']:
                msg+=_tr('\n\n削除対象（最大10件）：\n', '\n\nTo remove (up to 10):\n')+'\n'.join(t.replace('\n',' / ')[:100] or _tr('（空欄）', ' (blank)') for t in report['dropped'][:10])
            if not mb.askyesno(_tr('分割の確認', 'Confirm split'),msg+_tr('\n\n実行しますか？（Ctrl+Zで元に戻せます）', '\n\nProceed? Press Ctrl+Z to undo.'),parent=w):return
            self.record();self.p=q;self.selected=index;w.destroy();self.refresh(jump=True)
        r=ttk.Frame(w);r.pack(fill='x',padx=12,pady=12);button(r,_tr('分割を実行', 'Split group now'),ok).pack(side='right',padx=4);button(r,_tr('キャンセル', 'Cancel'),w.destroy).pack(side='right')
        return w
    def move_photo(self,d):
        s=self.current();i,_=self.current_photo()
        if s and i is not None and self.guard() and 0<=i+d<len(s['photos']):
            j=i+d;s['photos'][i],s['photos'][j]=s['photos'][j],s['photos'][i]
            for a in s['pauses']:
                if a.get('photo')==i:a['photo']=j
                elif a.get('photo')==j:a['photo']=i
            self.refresh(jump=True);self.photos.selection_set(str(j))
    def delete_photo(self):
        s=self.current();i,_=self.current_photo()
        if s and i is not None and self.guard():
            if len(s['photos'])<=1:mb.showinfo(_tr('写真削除', 'Remove photo'),_tr('最後の写真は素材一覧から削除してください。', 'Remove the final photo from the scene list.'));return
            if not mb.askyesno(_tr('写真削除', 'Remove photo'),_tr('選択写真を削除しますか？ 元画像は残ります。', 'Remove this photo? The original file will be kept.')):return
            s['photos'].pop(i);s['pauses']=[a for a in s['pauses'] if a.get('photo')!=i]
            for a in s['pauses']:
                if a.get('photo',-1)>i:a['photo']-=1
            self.refresh(jump=True)
    def select(self,_=None):
        if self._refreshing:return
        sel=self.tree.selection()
        if not sel:return
        i=int(sel[0])
        if i==self.selected and getattr(self,'loaded_scene',None)==i:return
        self.selected=i;self.history.record(self.p,i);self.load_props();self.stop()
        if self.renderer:self.jump((self.renderer.plan[i]['start']+self.renderer.plan[i]['overlap'])/self.p['fps'])
    def direction_changed(self,event=None):
        if not self.current():
            return
        primary = E.STILL if self.v['direction'].get()==E.NO_SCAN else E.MODES[0]
        choices = [primary,E.MOVE]
        if len(self.current()['photos'])==1:
            choices.insert(1,E.MODES[1])
        self.mode_combo.configure(values=choices)
        if self.v['mode'].get() not in choices:
            self.v['mode'].set(primary)
        slide_ui.update(self)

    def load_props(self):
        s=self.current();self.loaded_scene=self.selected if s else None
        for row in self.photos.get_children():self.photos.delete(row)
        if not s:
            for v in self.v.values():v.set('')
            self.fixed.set(False);self.ease.set(False);slide_ui.update(self);return
        for k,v in self.v.items():v.set(s[k])
        self.direction_changed()
        self.fixed.set(s['fixed']);self.ease.set(s['ease']);slide_ui.update(self)
        for i,x in enumerate(s['photos']):self.photos.insert('','end',iid=str(i),text=f'{i+1:02d}  {(title_cards.label(x["card"]) if x.get("card") else Path(x["path"]).name)}',values=(x['caption'].replace('\n',' / ')+ (f' [+{len(x.get("extra_captions",[]))}]' if x.get('extra_captions') else ''),))
        if s['photos']:self.photos.selection_set('0')
    def read_scene(self):
        s=self.current()
        if not s or not self.guard():return False
        try:
            d=copy.deepcopy(s)
            for k in ('name','mode','direction','fit','transition','transition_dir'):d[k]=self.v[k].get()
            for k,lo in [('seconds',.01),('weight',.001),('head',0),('tail',0),('transition_sec',0)]:d[k]=num(self.v[k],lo,86400)
            d['fixed']=self.fixed.get();d['ease']=self.ease.get()
            if d['mode']==E.MODES[1] and len(d['photos'])!=1:raise ValueError(_tr('複数の写真はスキャンを使用してください。', 'Choose scan for multiple photos.'))
            if d['mode']==E.STILL:
                d['mode']=E.MODES[0]
            return d
        except Exception as e:mb.showerror(_tr('設定エラー', 'Invalid setting'),str(e));return False
    def commit_scene(self,scene):
        self.p['scenes'][self.selected]=scene
        self.refresh(jump=True)

    def apply(self):
        scene = self.read_scene()
        if not scene:
            return False
        self.commit_scene(scene)
        return True

    def equal_speed(self):
        if not self.guard():return
        for s in self.p['scenes']:
            if s['mode']==E.MODES[0]:s['fixed']=False;s['weight']=1.
        self.refresh(jump=True)
    def refresh(self,jump=False):
        for scene in self.p['scenes']:
            for photo in scene['photos']:
                if photo.get('card'):
                    photo.update(w=self.p['width'],h=self.p['height'])
        if E.time_ready(self.p) or self.p['scenes']:
            self.slide_start.pack_forget()
            self.main.pack(fill='both',expand=True)
        else:
            self.main.pack_forget()
            self.slide_start.pack(fill='both',expand=True)
        self.stop();self.record();self.renderer=None;self._refreshing=True
        self.bgm.set(f"{Path(self.p['audio']).name}  |  {fmt(max(0, E.duration(self.p)))}{_tr('  |  音量 ', '  ·  Volume ')}{self.p['volume']:g}%  |  {self.p['width']}×{self.p['height']} / {self.p['fps']}fps" if self.p['audio'] else (f"{_tr('自動計算 | ', 'Automatic · ') if self.p.get('auto_duration') else _tr('BGMなし | ', 'No music · ')}{fmt(E.duration(self.p))} | {self.p['width']}×{self.p['height']} / {self.p['fps']}fps" if E.time_ready(self.p) else _tr('動画時間未設定', 'Duration not set')))
        for b in self.add_buttons:b.configure(state='normal' if E.time_ready(self.p) else 'disabled')
        try:self.renderer=E.Renderer(self.p,preview_width=800);self.status.set(_tr('素材に合わせて自動計算（切替の重複を計算済み）','Calculated from photos, including transition overlap.') if self.p.get('auto_duration') else _tr('時間配分：指定時間と一致（切替の重複を計算済み）', 'Duration matches the target, including transition overlap.'))
        except Exception as e:self.status.set(str(e))
        self.next_cache={}
        for row in self.tree.get_children():self.tree.delete(row)
        for i,s in enumerate(self.p['scenes']):
            info=self.renderer.plan[i] if self.renderer else None;sec=f'{info["frames"]/self.p["fps"]:.2f}' if info else '—';end=fmt(info['end']/self.p['fps']) if info else '—';self.tree.insert('','end',iid=str(i),image=slide_ui.thumb(self,s),text=f' {i+1:02}  '+('◆ ' if s['fixed'] else '')+s['name']+(f"{_tr(' [字幕', ' [Caption ')}{len(s.get('group_captions', []))}]" if s.get('group_captions') else ''),values=(len(s['photos']),sec+_tr(' 秒',' s'),end))
        self.scenes_cache=self.next_cache
        if self.current():self.tree.selection_set(str(self.selected));self.tree.see(str(self.selected))
        self.load_props();self._refreshing=False
        key=(self.p['audio'],self.p['start'],self.p['end'])
        if key!=self.wave_key:
            self.wave_key=key;self.wave=[]
            if self.p['audio']:
                def work():
                    try:w=E.waveform(*[key[0],key[1],key[2]-key[1]])
                    except Exception:w=[]
                    # queue via main thread polling
                    self.wave_results.put((key,w))
                if not hasattr(self,'wave_results'):self.wave_results=queue.Queue()
                threading.Thread(target=work,daemon=True).start()
        if self.renderer:
            self.slider.configure(to=max(0,(self.renderer.total-1)/self.p['fps']));self.frame=min(self.frame,self.renderer.total-1)
            if jump and self.current():
                rec=self.renderer.plan[self.selected];self.frame=min(rec['end']-1,rec['start']+rec['overlap'])
        else:self.frame=0;self.slider.configure(to=1)
        self.show_frame();self.draw_timeline()
    def seek(self,value):
        if self._seek or not self.renderer:return
        self.frame=min(self.renderer.total-1,max(0,round(float(value)*self.p['fps'])));self.show_frame()
    def jump(self,t):
        self.stop()
        if self.renderer:self.frame=min(self.renderer.total-1,max(0,round(t*self.p['fps'])));self.show_frame()
    def show_frame(self):
        c=self.preview;c.delete('all');w=max(2,c.winfo_width());h=max(2,c.winfo_height())
        if not self.renderer:
            self.clock_label.set('00:00 / 00:00')
            c.create_text(w/2,h/2,text=_tr('写真を登録するとプレビューが表示されます', 'Add photos to see a preview.'),fill='#cbd5e1');return
        try:
            arr=self.renderer.frame(self.frame);im=Image.fromarray(arr);im.thumbnail((max(1,w-8),max(1,h-8)),Image.Resampling.BILINEAR);self.last_image=ImageTk.PhotoImage(im);c.create_image(w/2,h/2,image=self.last_image)
            self._seek=True;self.pos.set(self.frame/self.p['fps']);self._seek=False;self.clock_label.set(fmt(self.frame/self.p['fps'])+' / '+fmt(self.renderer.total/self.p['fps']))
            self.draw_timeline()
        except Exception as e:self.status.set(_tr('プレビューエラー：', 'Preview error: ')+str(e));self.stop()
    def draw_timeline(self):
        c=self.timeline;c.delete('all');w=max(1,c.winfo_width());D=max(.001,self.renderer.total/self.p['fps'] if self.renderer else E.duration(self.p))
        for i,v in enumerate(self.wave):
            x=i*w/max(1,len(self.wave));a=max(1,min(12,v*17));c.create_line(x,14-a,x,14+a,fill='#718c9b')
        if self.renderer:
            F=self.p['fps'];N=self.renderer.total
            for i,a in enumerate(self.renderer.plan):
                l=w*a['start']/N;r=w*a['end']/N;c.create_rectangle(l,29,r,48,fill=('#3b82a4' if i%2==0 else '#578b78'),outline='#eef2f4');
                if r-l>20:c.create_text((l+r)/2,38,text=str(i+1),fill='white')
            for m in self.p['markers']:
                x=m['time']/D*w;c.create_line(x,0,x,51,fill='#d97706',width=2)
            x=w*self.frame/N;c.create_line(x,0,x,51,fill='#b91c1c',width=2)
    def timeline_click(self,e):self.jump(max(0,e.x/max(1,self.timeline.winfo_width())*E.duration(self.p)))
    def start_audio(self,start,end):
        if not self.audio_on.get() or not self.p['audio']:return
        try:
            af=f'volume={self.p["volume"]/100}'
            self.audio_proc=subprocess.Popen([E.binary('ffplay'),'-hide_banner','-loglevel','error','-nodisp','-autoexit','-ss',str(self.p['start']+start),'-t',str(max(.01,end-start)),'-af',af,self.p['audio']],stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,creationflags=E.FLAGS)
        except Exception as e:self.status.set(_tr('BGMプレビュー：', 'Music preview: ')+str(e))
    def play(self):
        if not self.renderer:return
        self.stop()
        if self.frame>=self.renderer.total-1:self.frame=0
        self.range_end=self.renderer.total;self.loop_start=None;self.start_frame=self.frame;self.clock=time.monotonic();self.playing=True;self.start_audio(self.frame/self.p['fps'],self.range_end/self.p['fps'])
    def play_selected(self):
        if not self.renderer or not self.current():return
        self.stop();r=self.renderer.plan[self.selected];self.frame=r['start'];self.start_frame=self.frame;self.loop_start=self.frame;self.range_end=r['end'];self.clock=time.monotonic();self.playing=True;self.start_audio(self.frame/self.p['fps'],self.range_end/self.p['fps'])
    def stop(self):
        self.playing=False
        if self.audio_proc:
            try:
                if self.audio_proc.poll() is None:self.audio_proc.terminate()
                self.audio_proc.wait(timeout=.3)
            except Exception:
                try:self.audio_proc.kill()
                except Exception:pass
            self.audio_proc=None
    def tick(self):
        if hasattr(self,'wave_results'):
            while not self.wave_results.empty():
                key,w=self.wave_results.get()
                if key==self.wave_key:self.wave=w;self.draw_timeline()
        if self.playing and self.renderer:
            f=self.start_frame+int((time.monotonic()-self.clock)*self.p['fps'])
            if f>=self.range_end:
                loop=self.loop_start;end=self.range_end;self.stop()
                if loop is not None:self.frame=loop;self.start_frame=loop;self.clock=time.monotonic();self.range_end=end;self.loop_start=loop;self.playing=True;self.start_audio(loop/self.p['fps'],end/self.p['fps'])
                else:self.frame=end-1
            else:self.frame=f
            self.show_frame()
        self.root.after(45,self.tick)
    def add_marker(self):
        if not self.need_audio():return
        self.stop();t=self.frame/self.p['fps'];s=sd.askstring(_tr('音楽マーカー', 'Music marker'),f"{fmt(t)}{_tr(' の名前', ' name')}",initialvalue=_tr('切り替え', 'Transition'),parent=self.root)
        if s is not None:self.p['markers'].append({'time':t,'name':s});self.p['markers'].sort(key=lambda x:x['time']);self.record();self.draw_timeline()
    def markers(self):
        if not self.need_audio():return
        w=modal(self.root,_tr('マーカー一覧', 'Markers'));lb=tk.Listbox(w,width=55,height=12);lb.pack(fill='both',expand=True,padx=8,pady=8)
        def fill():
            lb.delete(0,'end')
            for m in self.p['markers']:lb.insert('end',fmt(m['time'])+'  '+m['name'])
        def jump():
            if lb.curselection():self.jump(self.p['markers'][lb.curselection()[0]]['time']);w.destroy()
        def delete():
            if lb.curselection():self.p['markers'].pop(lb.curselection()[0]);self.record();fill();self.draw_timeline()
        def align():
            # Current scene start is set by locking the preceding scene duration (relative to its start).
            if not lb.curselection() or not self.renderer or self.selected<1:return
            t=self.p['markers'][lb.curselection()[0]]['time'];i=self.selected;F=self.p['fps'];r=self.renderer.plan;ss=copy.deepcopy(self.p['scenes']);prev=r[i-1];needed=t-prev['start']/F+r[i]['overlap']/F
            if needed<=0:mb.showerror(_tr('設定エラー', 'Invalid setting'),_tr('前素材の開始より後の位置を指定してください。', 'Choose a time after the previous scene starts.'),parent=w);return
            # Lock all preceding lengths, then modify immediate previous one. Auto following scenes absorb change.
            for j in range(i):ss[j]['fixed']=True;ss[j]['seconds']=r[j]['frames']/F
            ss[i-1]['seconds']=needed;test=copy.deepcopy(self.p);test['scenes']=ss
            try:E.plan(test)
            except Exception as e:mb.showerror(_tr('設定エラー', 'Invalid setting'),str(e),parent=w);return
            self.p['scenes']=ss;self.refresh(jump=True);w.destroy()
        fill();r=ttk.Frame(w);r.pack(pady=5)
        for t,c in [(_tr('移動', 'Move'),jump),(_tr('削除', 'Remove'),delete),(_tr('選択素材の開始を合わせる', 'Align start of selected scene'),align)]:button(r,t,c).pack(side='left',padx=4)
    def export(self):
        if not self.guard() or not self.renderer:return
        self.stop();path=fd.asksaveasfilename(defaultextension='.mp4',filetypes=[('MP4','*.mp4')]);
        if not path:return
        p=copy.deepcopy(self.p);self.render_busy=True;self.outbutton.configure(state='disabled');self.export_cancel=threading.Event();q=queue.Queue();self.prog['value']=0;self.export_label.set(_tr('動画を作成中…', 'Rendering video…'))
        def work():
            try:E.export(p,path,lambda i,n:q.put(('progress',i,n)),self.export_cancel.is_set);q.put(('ok',path))
            except InterruptedError:q.put(('cancel',))
            except Exception as e:q.put(('error',str(e)))
        def poll():
            done=False
            while not q.empty():
                m=q.get()
                if m[0]=='progress':self.prog['value']=100*m[1]/m[2];self.export_label.set(f"{m[1]}/{m[2]}{_tr(' フレーム  (', ' frames (')}{100 * m[1] / m[2]:.1f}%)")
                else:
                    done=True;self.render_busy=False;self.outbutton.configure(state='normal');self.export_label.set(_tr('完了', 'Done') if m[0]=='ok' else _tr('中止', 'Cancel') if m[0]=='cancel' else _tr('エラー', 'Error'))
                    if m[0]=='ok':mb.showinfo(_tr('動画作成完了', 'Video exported'),m[1]);
                    if m[0]=='error':mb.showerror(_tr('動画作成エラー', 'Video export failed'),m[1])
            if not done:self.root.after(120,poll)
        threading.Thread(target=work,daemon=True).start();self.root.after(120,poll)
    def cancel_export(self):
        if self.render_busy:self.export_cancel.set();self.export_label.set(_tr('中止処理中…', 'Cancelling…'))
    def caption_dialog(self):
        s=self.current();i,a=self.current_photo()
        if not s or a is None or not self.guard():return
        self.stop();w=modal(self.root,_tr('字幕編集 — ', 'Edit caption — ')+Path(a['path']).name);w.geometry('850x630');d=copy.deepcopy(a)
        left=ttk.Frame(w,padding=8);left.pack(side='left',fill='both',expand=True);right=ttk.Frame(w,padding=8);right.pack(side='right',fill='y')
        c=tk.Canvas(left,bg=ws.STAGE,highlightthickness=0);c.pack(fill='both',expand=True)
        ttk.Label(left,text=_tr('画像上をクリックすると字幕の中心位置を移動できます。', 'Click the image to move the caption center.')).pack(anchor='w',pady=6)
        ttk.Label(right,text=_tr('字幕（複数行可）', 'Caption (multiple lines allowed)')).pack(anchor='w');txt=tk.Text(right,width=32,height=5,wrap='word',undo=True);txt.insert('1.0',a['caption']);txt.pack(fill='x',pady=4)
        if self.fonts is None:self.fonts=E.font_paths()
        fonts={_tr('標準フォント（メイリオ等）', 'Default font'):''}|self.fonts
        if a['font'] and a['font'] not in fonts.values():fonts[a['font']]=a['font']
        fv=var(next((k for k,v in fonts.items() if v==a['font']),next(iter(fonts))));ttk.Label(right,text=_tr('フォント', 'Font')).pack(anchor='w');cb=FontPicker(right,fv,fonts);cb.pack(fill='x',pady=4)
        v={k:var(a[k]) for k in ('font_size','stroke','cx','cy','color','outline')};checks={k:tk.BooleanVar(value=a[k]) for k in ('visible','bold','italic')}
        f=ttk.Frame(right);f.pack(fill='x');f.columnconfigure(1,weight=1)
        for n,(k,l) in enumerate([('font_size',_tr('文字サイズ (px)', 'Text size (px)')),('stroke',_tr('輪郭の太さ (px)', 'Outline width (px)')),('cx',_tr('横位置 0～1', 'Horizontal position (0–1)')),('cy',_tr('縦位置 0～1', 'Vertical position (0–1)'))]):field(f,l,v[k],n,width=10)
        def color(k):
            co=colorchooser.askcolor(v[k].get(),parent=w)[1]
            if co:v[k].set(co)
        for n,(k,l) in enumerate([('color',_tr('文字色', 'Text color')),('outline',_tr('輪郭色', 'Outline color'))],4):
            button(f,l,lambda k=k:color(k)).grid(row=n,column=0,sticky='ew',pady=2);ttk.Label(f,textvariable=v[k]).grid(row=n,column=1,sticky='w')
        rr=ttk.Frame(right);rr.pack(fill='x')
        for k,l in [('visible',_tr('表示', 'Visible')),('bold',_tr('太字', 'Bold')),('italic',_tr('斜体', 'Italic'))]:ttk.Checkbutton(rr,text=l,variable=checks[k],command=lambda:draw()).pack(side='left')
        original=E.load_photo(a);state={}
        def collect():
            d['caption']=txt.get('1.0','end-1c');d['font']=fonts[fv.get()]
            for k,lo,hi in [('font_size',1,300),('stroke',0,30)]:d[k]=integer(v[k],lo,hi)
            for k in ('cx','cy'):d[k]=num(v[k],0,1)
            for k in ('color','outline'):d[k]=v[k].get()
            for k in checks:d[k]=checks[k].get()
        def draw(*_):
            if not w.winfo_exists():return
            try:
                collect();im=original.copy()
                if s['mode']!=E.MODES[1]:
                    im=im.resize(E.sheet_photo_size(s,self.p,i),Image.Resampling.LANCZOS);E.caption(im,d)
                else:
                    sc=E.camera_scale(s,self.p,im.width,im.height);E.caption(im,d,1/sc)
                cw=max(10,c.winfo_width());ch=max(10,c.winfo_height());im.thumbnail((cw-10,ch-10));state['rect']=( (cw-im.width)/2,(ch-im.height)/2,im.width,im.height );state['img']=ImageTk.PhotoImage(im);c.delete('all');c.create_image(cw/2,ch/2,image=state['img'])
            except Exception:pass
        def click(e):
            if 'rect' in state:
                x,y,ww,hh=state['rect'];v['cx'].set(f'{min(1,max(0,(e.x-x)/ww)):.4f}');v['cy'].set(f'{min(1,max(0,(e.y-y)/hh)):.4f}')
        c.bind('<Configure>',draw);c.bind('<Button-1>',click);c.bind('<B1-Motion>',click);txt.bind('<KeyRelease>',draw);cb.bind('<<ComboboxSelected>>',draw)
        for x in v.values():x.trace_add('write',draw)
        def ok(all_style=False):
            try:
                collect()
                if all_style and not mb.askyesno(_tr('確認', 'Confirm'),_tr('文字内容を変えずに全写真へ書式を適用しますか？', 'Apply this style to every photo without changing the caption text?'),parent=w):return
                s['photos'][i]=copy.deepcopy(d)
                if all_style:
                    for ss in self.p['scenes']:
                        for p in ss['photos']:
                            for k in ('font','font_size','stroke','cx','cy','color','outline','bold','italic'):p[k]=d[k]
                self.refresh();self.photos.selection_set(str(i));w.destroy()
            except Exception as e:mb.showerror(_tr('字幕エラー', 'Caption error'),str(e),parent=w)
        button(right,_tr('この写真に適用', 'Apply to this photo'),ok).pack(fill='x',pady=6);button(right,_tr('全写真へ同じ書式を適用', 'Apply style to all photos'),lambda:ok(True)).pack(fill='x',pady=3);button(right,_tr('キャンセル', 'Cancel'),w.destroy).pack(fill='x',pady=3);w.after(100,draw)
    def all_captions(self):
        if not self.current() or not self.guard():return
        self.stop();w=modal(self.root,_tr('字幕一覧 — 全写真', 'Captions — all photos'));w.geometry('850x620');outer=ttk.Frame(w,padding=8);outer.pack(fill='both',expand=True);c=tk.Canvas(outer,highlightthickness=0);sb=ttk.Scrollbar(outer,orient='vertical',command=c.yview);c.configure(yscrollcommand=sb.set);sb.pack(side='right',fill='y');c.pack(fill='both',expand=True,side='left');f=ttk.Frame(c);wid=c.create_window(0,0,window=f,anchor='nw');f.bind('<Configure>',lambda _:c.configure(scrollregion=c.bbox('all')));c.bind('<Configure>',lambda e:c.itemconfigure(wid,width=e.width));f.columnconfigure(2,weight=1);items=[];n=0
        for j,s in enumerate(self.p['scenes']):
            ttk.Label(f,text=f'{j+1}. {s["name"]}',style='Heading.TLabel').grid(row=n,column=0,columnspan=3,sticky='w',pady=(9,3));n+=1
            for i,a in enumerate(s['photos']):
                v=var(a['caption'].replace('\n','\\n'));visible=tk.BooleanVar(value=a['visible']);ttk.Label(f,text=f'{i+1}. {Path(a["path"]).name}',width=32).grid(row=n,column=0,sticky='w',padx=4);ttk.Checkbutton(f,variable=visible).grid(row=n,column=1);ttk.Entry(f,textvariable=v).grid(row=n,column=2,sticky='ew',pady=2);items.append((a,v,visible));n+=1
        def save():
            for a,v,vis in items:a['caption']=v.get().replace('\\n','\n');a['visible']=vis.get()
            self.refresh();w.destroy()
        def paste():
            try:lines=w.clipboard_get().splitlines()
            except Exception:return
            if len(lines)!=len(items):mb.showerror(_tr('件数不一致', 'Count mismatch'),f"{_tr('写真 ', 'Photo ')}{len(items)}{_tr(' 枚分の行（空行可）が必要です。現在 ', ' lines required (blank lines allowed). Current count: ')}{len(lines)}{_tr(' 行。', ' lines.')}",parent=w);return
            for (_,v,_),line in zip(items,lines):v.set(line)
        r=ttk.Frame(w,padding=8);r.pack(fill='x');ttk.Label(r,text=_tr('\\n で改行。チェックで表示・非表示。', 'Use a backslash followed by n for a line break. Check to show.')).pack(side='left');button(r,_tr('クリップボードから一括入力', 'Import captions from clipboard'),paste).pack(side='left',padx=6);button(r,_tr('全字幕を保存', 'Save all captions'),save).pack(side='right');button(r,_tr('キャンセル', 'Cancel'),w.destroy).pack(side='right',padx=6)
    def pause_dialog(self):
        s=self.current()
        if not s or not self.guard():return
        if s['mode']!=E.MODES[0]:mb.showinfo(_tr('停止位置', 'Pause point'),_tr('スキャンの素材を選択してください。', 'Select a scan scene.'));return
        if E.stationary(s):
            mb.showinfo(_tr('停止位置', 'Pause points'),
                        _tr('「スキャン無し」では素材全体を静止表示します。停止位置はスキャン方向を選ぶと設定できます。',
                            'Choose a scan direction to edit pause points. No scan displays the entire scene as a still.'),
                        parent=self.root)
            return
        self.stop();w=modal(self.root,_tr('スキャンの停止位置・秒数', 'Scan pauses'));w.geometry('760x460');data=copy.deepcopy(s['pauses']);p=self.p;length,viewport,_=E.scan_geometry(s,p);dist=max(0,length-viewport);arr=E.build_scene(s,p);im=Image.fromarray(arr);c=tk.Canvas(w,height=108,bg='#1a222a');c.pack(fill='x',padx=8,pady=8);xv=tk.DoubleVar(value=0);sv=var(2);pv=var(1)
        def draw(*_):
            cw=max(2,c.winfo_width());ch=max(2,c.winfo_height());left=xv.get()/100*dist if dist else (length-viewport)/2;frame=Image.new('RGB',(p['width'],p['height']),p['background']);frame.paste(im,(0,-round(left)) if E.vertical(s) else (-round(left),0));frame.thumbnail((max(1,cw-8),max(1,ch-8)));c.image=ImageTk.PhotoImage(frame);c.delete('all');c.create_image(cw/2,ch/2,image=c.image)
        ttk.Scale(w,from_=0,to=100,variable=xv,command=draw).pack(fill='x',padx=10);c.bind('<Configure>',draw)
        f=ttk.Frame(w);f.pack(fill='x',padx=8);field(f,_tr('写真番号', 'Photo number'),pv,0,width=8);field(f,_tr('停止秒数', 'Pause (s)'),sv,0,col=2,width=8)
        lb=tk.Listbox(w,height=7);lb.pack(fill='both',expand=True,padx=8,pady=5)
        def fill():
            lb.delete(0,'end')
            for a in data:lb.insert('end',(f"{_tr('写真 ', 'Photo ')}{a['photo'] + 1}" if 'photo' in a else f"{_tr('位置 ', 'Position ')}{a['pos'] * 100:.2f}%")+f"  /  {a['sec']:.2f}{_tr(' 秒', ' s')}")
        def add(by_photo):
            try:
                sec=num(sv,.01,3600);a={'sec':sec}
                if by_photo:a['photo']=integer(pv,1,len(s['photos']))-1
                else:a['pos']=xv.get()/100
                data.append(a);fill()
            except Exception as e:mb.showerror(_tr('停止設定', 'Pause settings'),str(e),parent=w)
        def delete():
            if lb.curselection():data.pop(lb.curselection()[0]);fill()
        def ok():s['pauses']=data;self.refresh(jump=True);w.destroy()
        r=ttk.Frame(w);r.pack(fill='x',padx=8,pady=8)
        for t,cb in [(_tr('写真中央で停止を追加', 'Pause at photo center'),lambda:add(True)),(_tr('現在の位置で停止を追加', 'Pause at current position'),lambda:add(False)),(_tr('選択削除', 'Remove selected'),delete),(_tr('適用', 'Apply'),ok),(_tr('キャンセル', 'Cancel'),w.destroy)]:button(r,t,cb).pack(side='left',padx=3)
        fill();w.after(100,draw)
    def camera_dialog(self):
        if self.v['mode'].get()==E.MOVE:
            scene = self.read_scene()
            if not scene:
                return
            self.stop()
            window = modal(self.root,_tr('移動 — 開始・終了範囲','Move — Camera frames'))
            try:
                return MoveDialog(self,window,scene,self.commit_scene)
            except (OSError,ValueError,MemoryError) as error:
                window.destroy()
                mb.showerror(_tr('画像エラー','Image error'),str(error),parent=self.root)
                return
        s=self.current()
        if s and self.v['mode'].get()==E.MODES[1] and s['mode']!=E.MODES[1]:
            if not self.apply():return
            s=self.current()
        if not s or not self.guard():return
        if s['mode']!=E.MODES[1]:mb.showinfo(_tr('開始・終了範囲', 'Camera frames'),_tr('表示方法で「移動」または「写真（ズーム・パン）」を選択してください。', 'Select Move or Photo (zoom and pan).'));return
        self.stop();w=modal(self.root,_tr('開始・終了範囲 — 赤枠：開始 / 青枠：終了', 'Camera frames — start in red, end in blue'));w.geometry(f'900x{min(710,self.root.winfo_screenheight()-90)}');p=self.p;im=E.load_photo(s['photos'][0]);iw,ih=im.size;W,H=p['width'],p['height'];fit=s['fit'];base=(max if fit==E.FITS[0] else min)(W/iw,H/ih)
        l=ttk.Frame(w,padding=8);l.pack(side='left',fill='both',expand=True);c=tk.Canvas(l,bg='#1a222a',highlightthickness=0);c.pack(fill='both',expand=True);ttk.Label(l,text=_tr('枠をドラッグして移動。白い点をドラッグ／ホイールで拡大・縮小。', 'Drag to move the frame. Drag the handle or use the wheel to resize.')).pack(anchor='w',pady=4)
        r=ttk.Frame(w,padding=8);r.pack(side='right',fill='y');vv=[[var(x) for x in s[k]] for k in ('begin','finish')];sel=tk.IntVar(value=0);state={};fitv=var(fit)
        circle = tk.BooleanVar(value=s.get('circle',False))
        shapes = ttk.Frame(r)
        shapes.pack(fill='x')
        for label,value in [(_tr('四角','Rectangle'),False),(_tr('丸形','Circle'),True)]:
            ttk.Radiobutton(shapes,text=label,variable=circle,value=value).pack(side='left',padx=3)
        ttk.Label(r,text=_tr('編集対象', 'Editing')).pack(anchor='w');ttk.Radiobutton(r,text=_tr('開始（赤枠）', 'Start (red)'),variable=sel,value=0).pack(anchor='w');ttk.Radiobutton(r,text=_tr('終了（青枠）', 'End (blue)'),variable=sel,value=1).pack(anchor='w')
        f=ttk.Frame(r);f.pack(fill='x');f.columnconfigure(1,weight=1)
        for j,title in enumerate([_tr('開始位置', 'Start position'),_tr('終了位置', 'End position')]):
            ttk.Label(f,text=title,foreground=('#cf3030' if j==0 else '#2268c6')).grid(row=j*5,column=0,columnspan=2,sticky='w',pady=(8,3))
            for i,name in enumerate([_tr('中心 X (0～1)', 'Center X (0–1)'),_tr('中心 Y (0～1)', 'Center Y (0–1)'),_tr('倍率', 'Scale'),_tr('回転角（度）', 'Rotation (degrees)')]):field(f,name,vv[j][i],j*5+i+1,width=12)
        ttk.Label(r,text=_tr('写真の収め方', 'Photo fit')).pack(anchor='w',pady=(8,0));fitcb=ttk.Combobox(r,textvariable=fitv,values=E.FITS,state='readonly',width=23);fitcb.pack(fill='x')
        def get(j):return [num(vv[j][0],0,1),num(vv[j][1],0,1),num(vv[j][2],.05,30),num(vv[j][3],-3600,3600)]
        def frame_size():
            return (min(W,H),)*2 if circle.get() else (W,H)
        def draw(*_):
            try:
                cw=max(10,c.winfo_width());ch=max(10,c.winfo_height());sc=min((cw-20)/iw,(ch-20)/ih);ww=max(1,round(iw*sc));hh=max(1,round(ih*sc));x=(cw-ww)/2;y=(ch-hh)/2;state.update(x=x,y=y,sc=sc);key=(ww,hh)
                if state.get('key')!=key:state['photo']=ImageTk.PhotoImage(im.resize((ww,hh),Image.Resampling.LANCZOS));state['key']=key
                c.delete('all');c.create_image(x,y,image=state['photo'],anchor='nw');state['boxes']=[]
                for j,col in [(0,'#ff4c4c'),(1,'#49a7ff')]:
                    fw,fh=frame_size()
                    scale=(max if fitv.get()==E.FITS[0] else min)(fw/iw,fh/ih)
                    cx,cy,z,a=get(j);rw=fw/(scale*z)*sc/2;rh=fh/(scale*z)*sc/2;mx=x+cx*iw*sc;my=y+cy*ih*sc;state['boxes'].append((mx,my,rw,rh));ang=math.radians(-a);cs=math.cos(ang);sn=math.sin(ang);pts=[]
                    for xx,yy in [(-rw,-rh),(rw,-rh),(rw,rh),(-rw,rh)]:pts.extend([mx+xx*cs-yy*sn,my+xx*sn+yy*cs])
                    weight=3 if j==sel.get() else 2
                    if circle.get():
                        c.create_oval(mx-rw,my-rh,mx+rw,my+rh,outline=col,width=weight)
                        pts[4],pts[5]=mx+rw,my
                    else:
                        c.create_polygon(pts,outline=col,fill='',width=weight)
                    c.create_oval(mx-3,my-3,mx+3,my+3,fill=col,outline='');c.create_rectangle(pts[4]-5,pts[5]-5,pts[4]+5,pts[5]+5,fill=col,outline='white')
            except Exception:pass
        def press(e):
            if 'boxes' not in state:return
            j=sel.get();mx,my,rw,rh=state['boxes'][j];cx,cy,z,a=get(j);ang=math.radians(-a);hx=mx+rw*math.cos(ang)-rh*math.sin(ang);hy=my+rw*math.sin(ang)+rh*math.cos(ang)
            if circle.get():hx,hy=mx+rw,my
            state['resize']=math.hypot(e.x-hx,e.y-hy)<18;state['press']=(e.x,e.y,cx,cy,z,mx,my)
        def drag(e):
            if 'press' not in state:return
            x,y,cx,cy,z,mx,my=state['press'];j=sel.get();sc=state['sc']
            if state['resize']:
                ratio=math.hypot(x-mx,y-my)/max(3,math.hypot(e.x-mx,e.y-my));vv[j][2].set(f'{min(30,max(.05,z*ratio)):.4f}')
            else:
                vv[j][0].set(f'{min(1,max(0,cx+(e.x-x)/(iw*sc))):.5f}');vv[j][1].set(f'{min(1,max(0,cy+(e.y-y)/(ih*sc))):.5f}')
        def wheel(e):
            j=sel.get();z=get(j)[2];delta=1 if getattr(e,'delta',0)>0 or getattr(e,'num',0)==4 else -1;vv[j][2].set(f'{min(30,max(.05,z*1.12**delta)):.4f}')
        c.bind('<Configure>',draw);c.bind('<ButtonPress-1>',press);c.bind('<B1-Motion>',drag);c.bind('<MouseWheel>',wheel);c.bind('<Button-4>',wheel);c.bind('<Button-5>',wheel);sel.trace_add('write',draw);fitv.trace_add('write',draw)
        circle.trace_add('write',draw)
        for row in vv:
            for v in row:v.trace_add('write',draw)
        def preset(which):
            values={_tr('ズームイン', 'Zoom in'):[[.5,.5,1,0],[.5,.5,1.6,0]],_tr('ズームアウト', 'Zoom out'):[[.5,.5,1.6,0],[.5,.5,1,0]],_tr('斜め移動', 'Diagonal pan'):[[.25,.25,2,0],[.75,.75,2,0]],_tr('上→下', 'Top to bottom'):[[.5,.15,1,0],[.5,.85,1,0]],_tr('静止', 'Still'):[[.5,.5,1,0],[.5,.5,1,0]]}[which]
            for row,vals in zip(vv,values):
                for v,x in zip(row,vals):v.set(x)
        ttk.Label(r,text=_tr('プリセット', 'Presets')).pack(anchor='w',pady=(8,0));pre=var(_tr('ズームイン', 'Zoom in'));pc=ttk.Combobox(r,textvariable=pre,values=[_tr('ズームイン', 'Zoom in'),_tr('ズームアウト', 'Zoom out'),_tr('斜め移動', 'Diagonal pan'),_tr('上→下', 'Top to bottom'),_tr('静止', 'Still')],state='readonly');pc.pack(fill='x');pc.bind('<<ComboboxSelected>>',lambda _:preset(pre.get()))
        def ok():
            try:
                s.update(begin=get(0),finish=get(1),fit=fitv.get(),circle=circle.get())
                self.refresh(jump=True)
                w.destroy()
            except Exception as e:mb.showerror(_tr('設定エラー', 'Invalid setting'),str(e),parent=w)
        button(r,_tr('適用', 'Apply'),ok).pack(fill='x',pady=(10,3));button(r,_tr('キャンセル', 'Cancel'),w.destroy).pack(fill='x');w.after(100,draw)

if __name__=='__main__':
    if sys.platform == 'win32':
        import ctypes
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(2)
        except (AttributeError, OSError):
            ctypes.windll.user32.SetProcessDPIAware()
    root=TkinterDnD.Tk() if TkinterDnD else tk.Tk()
    app=App(root)
    root.mainloop()
