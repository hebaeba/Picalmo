"""Shared workspace widgets and per-user editor shortcuts."""
import json,os,tempfile
from pathlib import Path
import tkinter as tk
from tkinter import ttk,messagebox
import shortcuts
from language import translate as tr
from workspace_style import PAPER,STAGE,INK,MINT

def menu(parent,name,items,side='left',style='Flat.TMenubutton'):
    b=ttk.Menubutton(parent,text=name,style=style)
    m=tk.Menu(b,tearoff=False)
    for item in items:
        if item is None:m.add_separator()
        else:m.add_command(label=item[0],command=item[1],accelerator=item[2] if len(item)>2 else '')
    b.configure(menu=m)
    b.pack(side=side,padx=2)
    return b

def scroll_panel(host,width=284):
    sc=ttk.Scrollbar(host)
    c=tk.Canvas(host,width=width,height=1,bg=PAPER,highlightthickness=0,yscrollcommand=sc.set)
    sc.configure(command=c.yview)
    c.pack(side='left',fill='both',expand=True)
    f=ttk.Frame(c,padding=(14,10),style='Paper.TFrame')
    item=c.create_window(0,0,anchor='nw',window=f)
    def arrange(e):
        c.itemconfigure(item,width=c.winfo_width())
        c.configure(scrollregion=(0,0,c.winfo_width(),max(f.winfo_reqheight(),c.winfo_height())))
        if f.winfo_reqheight()>c.winfo_height():
            if not sc.winfo_manager():sc.pack(side='right',fill='y')
        else:
            sc.pack_forget()
            c.yview_moveto(0)
    f.bind('<Configure>',arrange)
    c.bind('<Configure>',arrange)
    def wheel(e):
        if sc.winfo_manager() and str(e.widget).startswith(str(c)) and e.widget.winfo_class() not in ('TCombobox','Text'):
            c.yview_scroll(-1 if e.delta>0 or e.num==4 else 1,'units')
    top=host.winfo_toplevel()
    for seq in ('<MouseWheel>','<Button-4>','<Button-5>'):
        ident=top.bind(seq,wheel,add='+')
        host.bind('<Destroy>',lambda e,k=seq,i=ident:top.unbind(k,i),add='+')
    f.viewport=c
    return f

def heading(f,label):
    ttk.Label(f,text=label,style='PanelTitle.TLabel').pack(anchor='w',pady=(6,8))

def rule(f):
    ttk.Separator(f).pack(fill='x',pady=10)

def toggle(widget,show):
    if widget.winfo_manager():widget.pack_forget()
    else:show()

DEFAULT=['C','Shift+S','Ctrl+R','Shift+B']
PREF=Path(os.environ.get('APPDATA') or Path.home()/'.config')/'Picalmo'/'favorites.json'
CHOICES={shortcuts.IMAGE[n]:n for letter,(_,names) in shortcuts.GROUPS.items() if letter!='H'
         for n in names if shortcuts.IMAGE[n] not in ('Ctrl+Alt+A','Ctrl+Alt+S')}

def load_choices():
    try:
        keys=json.loads(PREF.read_text(encoding='utf8'))
        if isinstance(keys,list):return list(dict.fromkeys(k for k in keys if isinstance(k,str) and k in CHOICES))
    except (OSError,ValueError):pass
    return DEFAULT.copy()

def favorites(e):
    from image_editor import dialog
    win=dialog(e.root,tr('よく使う操作','Quick actions'))
    items=list(e.app.favorites)+[k for k in CHOICES if k not in e.app.favorites]
    vars={k:tk.BooleanVar(win,k in e.app.favorites) for k in items}
    frame=ttk.Frame(win,padding=12)
    frame.pack()
    for i,k in enumerate(items):
        ttk.Checkbutton(frame,text=CHOICES[k],variable=vars[k]).grid(row=i%14,column=i//14,padx=10,pady=2,sticky='w')
    def reset():
        for k,v in vars.items():v.set(k in DEFAULT)
    def save():
        keys=[k for k in items if vars[k].get()]
        if set(keys)==set(DEFAULT):keys=DEFAULT.copy()
        try:
            PREF.parent.mkdir(parents=True,exist_ok=True)
            with tempfile.NamedTemporaryFile('w',dir=PREF.parent,delete=False) as f:json.dump(keys,f)
            os.replace(f.name,PREF)
        except OSError as err:
            messagebox.showerror('Picalmo',str(err),parent=win)
            return
        e.app.favorites=keys
        for doc in e.app.documents.editors.values():build_links(doc)
        win.destroy()
    row=ttk.Frame(win,padding=10)
    row.pack(fill='x')
    for label,action in [(tr('初期設定','Defaults'),reset),(tr('キャンセル','Cancel'),win.destroy),(tr('決定','Apply'),save)]:
        ttk.Button(row,text=label,command=action).pack(side='left',padx=4)
    win.bind('<Escape>',lambda _:win.destroy())

def build_links(e):
    for f in (e.links,e.send_links):
        for w in f.winfo_children():w.destroy()
    e.link_buttons={}
    for k in e.app.favorites+['Ctrl+Alt+A','Ctrl+Alt+S']:
        menu,index=e.menu_commands[k]
        dest=e.send_links if k in ('Ctrl+Alt+A','Ctrl+Alt+S') else e.links
        name=menu.entrycget(index,'label')
        b=ttk.Button(dest,text=name,command=lambda key=k:e.menu_key(key),
                     style='Link.TButton' if dest==e.links else 'TButton',state=menu.entrycget(index,'state'))
        b.pack(fill='x',pady=2)
        e.link_buttons[k]=b

def editor(e,side,size_bar):
    if not hasattr(e.app,'favorites'):e.app.favorites=load_choices()
    f=scroll_panel(side)
    heading(f,tr('画像情報','Image information'))
    ttk.Label(f,textvariable=e.metadata,wraplength=224,style='Paper.TLabel').pack(anchor='w',pady=4)
    rule(f)
    row=ttk.Frame(f,style='Paper.TFrame')
    row.pack(fill='x')
    ttk.Button(row,text=tr('選択…','Choose…'),command=lambda:favorites(e)).pack(side='right')
    heading(row,tr('よく使う操作','Quick actions'))
    e.links=ttk.Frame(f,style='Paper.TFrame')
    e.links.pack(fill='x')
    rule(f)
    heading(f,tr('他のタブへ','Send to'))
    e.send_links=ttk.Frame(f,style='Paper.TFrame')
    e.send_links.pack(fill='x')
    build_links(e)
    e.save_primary=ttk.Button(size_bar,text=tr('名前を付けて保存','Save as'),style='Accent.TButton',command=lambda:e.menu_key('Ctrl+Shift+S'))
    e.save_primary.pack(side='right',padx=6)
    def zoom(value):
        if e.image is None or e.start or e.drag_action:return
        percent=round(float(value))
        if e.wheel_percent!=percent:
            import image_ops
            try:image_ops.target_size(e.image.size,'%',percent,0,True)
            except ValueError as ex:
                e.hint.set(str(ex));e.zoom.set(e.wheel_percent);return
            e.wheel_percent=percent
            e.wheel_hidden=False
            e.display()
    def fit():
        e.wheel_center=(.5,.5)
        zoom(100)
    ttk.Button(size_bar,text=tr('全体表示','Fit'),command=fit).pack(side='right',padx=6)
    e.zoom=tk.DoubleVar(e.root,100)
    ttk.Scale(size_bar,from_=10,to=400,length=158,variable=e.zoom,command=zoom).pack(side='right',padx=4)
    ttk.Label(size_bar,textvariable=e.info).pack(side='right',padx=5)
