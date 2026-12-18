"""Shared desktop workspace surfaces and empty-state controls."""
import tkinter as tk
from tkinter import ttk

STAGE = '#202c31'
PAPER = '#fcfdfc'
BASE = '#f6f9f8'
INK = '#202b30'
MINT = '#a9e4c9'


def confirm_images(parent,count):
    if count < 10:
        return True
    from tkinter import messagebox
    from language import translate as tr
    return messagebox.askyesno(tr('画像の選択','Select images'), tr(
        '同時に多数の画像を処理すると速度が遅くなります。続けますか？',
        'Processing many images at once can slow things down. Continue?'),parent=parent)


def rounded_controls(root, style):
    from PIL import Image, ImageDraw, ImageTk
    root._button_images = []
    def background(color):
        im = Image.new('RGBA',(60,60))
        ImageDraw.Draw(im).rounded_rectangle((0,0,59,59),radius=20,fill=color,outline='#b9c8c0',width=4)
        image = ImageTk.PhotoImage(im.resize((15,15),Image.Resampling.LANCZOS),master=root)
        root._button_images.append(image)
        return image
    for name,normal,pressed,hover in [('Button',PAPER,'#cbdbd2','#e1efe7'),('Accent',MINT,'#82c7a5','#93d5b5')]:
        element = 'rounded'+name
        style.element_create(element,'image',background(normal),
            ('disabled',background('#dde3df')),('pressed',background(pressed)),
            ('active',background(hover)),border=6,sticky='nswe')
        button_style = 'TButton' if name == 'Button' else 'Accent.TButton'
        style.layout(button_style, [(element, {'sticky':'nswe','children':[
            ('Button.focus', {'sticky':'nswe','children':[
                ('Button.padding', {'sticky':'nswe','children':[
                    ('Button.label', {'sticky':'nswe'})]})]})]})])
        style.map(button_style, foreground=[('disabled','#64716b'),('!disabled',INK)])
    children = style.layout('TMenubutton')[0][1]['children']
    style.layout('TMenubutton',[('roundedButton',{'sticky':'nswe','children':children})])



def configure(root):
    style = ttk.Style(root)
    style.theme_use('clam')
    style.configure('.',background=BASE,foreground=INK,bordercolor='#ccd6d1',
                    lightcolor=BASE,darkcolor=BASE,focuscolor='#377b60')
    style.configure('TButton',padding=(7,4),background=PAPER,width=0)
    style.map('TButton',background=[('pressed','#cbdbd2'),('active','#e1efe7')])
    style.configure('Accent.TButton',background=MINT,padding=(13,7))
    style.map('Accent.TButton',background=[('disabled','#dde3df'),('active','#93d5b5')])
    rounded_controls(root,style)
    style.layout('Flat.TMenubutton',style.layout('TMenubutton')[0][1]['children'])
    style.configure('Flat.TMenubutton',width=0,background=BASE,padding=(8,6),font=('TkDefaultFont',10,'bold'))
    style.map('Flat.TMenubutton',background=[('active','#d7eee5')])
    style.configure('Link.TButton',anchor='w',padding=(10,6))
    style.configure('Scene.Treeview',rowheight=58,background=PAPER,fieldbackground=PAPER,foreground=INK)
    style.map('Scene.Treeview',background=[('selected','#c8eedf')],foreground=[('selected','#154d40')])
    style.configure('Heading.TLabel',font=('TkDefaultFont',12,'bold'),padding=(0,4))
    style.configure('Paper.TFrame',background=PAPER)
    style.configure('Paper.TLabel',background=PAPER)
    style.configure('Paper.TCheckbutton',background=PAPER)
    style.configure('PanelTitle.TLabel',background=PAPER,font=('TkDefaultFont',11,'bold'))
    style.configure('Treeview',rowheight=25,background=STAGE,fieldbackground=STAGE,foreground='#eff5f2')
    style.map('Treeview',background=[('selected','#3f695a')],foreground=[('selected','white')])
    style.configure('Document.TNotebook',borderwidth=0,tabmargins=(0,3,0,0))
    style.configure('Document.TNotebook.Tab',padding=(12,4),borderwidth=1)
    style.map('Document.TNotebook.Tab',background=[('selected',STAGE),('active','#d3dfd9'),('!selected','#e1e7e4')],
              foreground=[('selected','white'),('!selected',INK)])
    style.configure('Workspace.TNotebook',background='#192528',tabmargins=(180,8,8,6),borderwidth=0)
    style.configure('Workspace.TNotebook.Tab',padding=(19,7),font=('TkDefaultFont',12,'bold'))
    style.map('Workspace.TNotebook.Tab',expand=[('selected',(0,0,0,0)),('!selected',(0,0,0,0))],padding=[('selected',(19,7)),('!selected',(19,7))],background=[('selected',MINT),('active','#344844'),('!selected','#223132')],
              foreground=[('selected','#193a2d'),('!selected','#e6eeea')])


def prompt(parent,title,note,action,command):
    panel=tk.Frame(parent,bg=STAGE)
    tk.Label(panel,text=title,bg=STAGE,fg='white',font=('TkDefaultFont',16,'bold')).pack(pady=(0,5))
    tk.Label(panel,text=note,bg=STAGE,fg='#c1cec8').pack()
    ttk.Button(panel,text=action,command=command,style='Accent.TButton').pack(pady=(14,0))
    return panel
