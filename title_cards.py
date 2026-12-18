"""Opening and ending slides stored inside the slideshow project."""
import copy
import math
import tkinter as tk
from tkinter import ttk, colorchooser, messagebox
from PIL import ImageTk
import engine as E
from language import translate as tr


def label(kind):
    return tr('タイトル','Title') if kind=='title' else tr('終了画面','Ending')


def make_card(project,kind):
    photo=dict(E.new_caption(),path='',crop=None,w=project['width'],h=project['height'],
               extra_captions=[],card=kind,text=label(kind),ink='#ffffff',paper='#163d46',
               size_percent=10,face='')
    scene=E.scene([photo],label(kind),E.MODES[0])
    scene.update(direction=E.NO_SCAN,fixed=True,seconds=4.)
    return scene


def menu(app,parent,modal):
    btn=ttk.Menubutton(parent,text=tr('タイトル・終了画面','Title / Ending'))
    popup=tk.Menu(btn,tearoff=False)
    for text,kind in [(tr('先頭にタイトルを追加','Insert title at start'),'title'),
                      (tr('末尾に終了画面を追加','Append ending'),'end'),
                      (tr('選択した画面を編集','Edit selected card'),None)]:
        popup.add_command(label=text,command=lambda k=kind:show(app,modal,k))
    btn.configure(menu=popup)
    btn.pack(side='left',padx=2,expand=True,fill='x')


def show(app,modal,kind=None):
    if not app.need_audio():return
    editing=kind is None
    if editing:
        if not app.current() or not app.current()['photos'][0].get('card'):
            messagebox.showinfo(tr('画面の編集','Edit card'),tr('タイトルか終了画面を選択してください。',
                               'Select a title or ending first.'),parent=app.root)
            return
        scene=copy.deepcopy(app.current())
        kind=scene['photos'][0]['card']
    else:
        scene=make_card(app.p,kind)
    app.stop()
    photo=scene['photos'][0]
    win=modal(app.root,label(kind))
    body=ttk.Frame(win,padding=10)
    body.pack(fill='both',expand=True)
    entry=tk.Text(body,width=48,height=3,font=('TkDefaultFont',13),wrap='none')
    entry.pack(fill='x')
    entry.insert('1.0',photo['text'])
    entry.focus_set()
    entry.tag_add('sel','1.0','end-1c')
    if app.fonts is None:app.fonts=E.font_paths()
    fonts={tr('標準','Default'):'',**app.fonts}
    font=ttk.Combobox(body,values=list(fonts),state='readonly')
    font.set(next((k for k,v in fonts.items() if v==photo['face']),next(iter(fonts))))
    font.pack(fill='x',pady=5)
    row=ttk.Frame(body)
    row.pack(fill='x')
    preview=ttk.Label(body,anchor='center')
    preview.pack(fill='x',pady=6)
    def draw(*_):
        photo.update(text=entry.get('1.0','end-1c'),size_percent=scale.get(),face=fonts[font.get()],
                     w=app.p['width'],h=app.p['height'])
        factor=min(550/photo['w'],245/photo['h'])
        sample=dict(photo,w=max(1,round(photo['w']*factor)),h=max(1,round(photo['h']*factor)))
        preview.photo=ImageTk.PhotoImage(E.load_photo(sample),master=win)
        preview.configure(image=preview.photo)
    def choose(k,button):
        chosen=colorchooser.askcolor(photo[k],parent=win)[1]
        if chosen:
            photo[k]=chosen
            button.configure(bg=chosen)
            draw()
    for k,name in [('ink',tr('文字色','Text')),('paper',tr('背景色','Background'))]:
        ttk.Label(row,text=name).pack(side='left',padx=4)
        b=tk.Button(row,width=3,bg=photo[k])
        b.configure(command=lambda k=k,b=b:choose(k,b))
        b.pack(side='left')
    scale=tk.Scale(row,from_=2,to=50,length=175,label=tr('文字サイズ (%)','Text size (%)'),orient='horizontal')
    scale.set(photo['size_percent'])
    scale.configure(command=draw)
    scale.pack(side='left',padx=6)
    ttk.Label(row,text=tr('秒数','Seconds')).pack(side='left')
    seconds=ttk.Entry(row,width=7)
    seconds.insert(0,str(scene['seconds']))
    seconds.pack(side='left')
    font.bind('<<ComboboxSelected>>',draw)
    entry.bind('<KeyRelease>',draw)
    def accept():
        draw()
        try:
            value=float(seconds.get())
            if not photo['text'].strip() or not math.isfinite(value) or not .01<=value<=86400:
                raise ValueError
        except ValueError:
            messagebox.showerror(win.title(),tr('文字と秒数を確認してください。','Check the text and duration.'),parent=win)
            return
        scene.update(seconds=value,fixed=True,name=label(kind)+' · '+photo['text'].strip().splitlines()[0][:35])
        candidate=copy.deepcopy(app.p)
        scenes=candidate['scenes']
        index=app.selected if editing else (0 if kind=='title' else len(scenes))
        if editing:scenes[index]=scene
        else:scenes.insert(index,scene)
        try:E.plan(candidate)
        except ValueError as exc:
            # Allow an unfinished project with only fixed cards while adding photos.
            if any(not s['fixed'] for s in scenes) or sum(s['seconds'] for s in scenes)>E.duration(candidate)+sum(s['transition_sec'] for s in scenes[1:]):
                messagebox.showerror(win.title(),str(exc),parent=win)
                return
            try:E.plan(dict(candidate,auto_duration=True,audio=''))
            except ValueError as error:
                messagebox.showerror(win.title(),str(error),parent=win)
                return
        app.p=candidate
        app.selected=index
        win.destroy()
        app.refresh(jump=True)
    ttk.Button(body,text=tr('決定','Apply'),command=accept,style='Accent.TButton').pack(side='right')
    ttk.Button(body,text=tr('キャンセル','Cancel'),command=win.destroy).pack(side='right',padx=6)
    win.bind('<Escape>',lambda e:win.destroy())
    draw()
    return entry,seconds,accept
