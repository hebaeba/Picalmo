"""Virtual thumbnail view. The list owns selection in both layouts."""
import tkinter as tk
from tkinter import ttk
from PIL import ImageTk
import album
from language import translate as tr
from workspace_style import STAGE,MINT

class Tiles:
    def __init__(self,ui,parent,scroll):
        self.ui=ui
        self.scroll=scroll
        self.c=c=tk.Canvas(parent,bg=STAGE,highlightthickness=0,width=1,height=1)
        self.cache={}
        self.anchor=self.drag=None
        self.cols=1
        self.height=185
        self.job=None
        c.bind('<Configure>',self.queue)
        c.bind('<Button-1>',self.press)
        c.bind('<ButtonRelease-1>',self.release)
        c.bind('<B1-Motion>',self.motion)
        c.bind('<MouseWheel>',lambda e:self.move('scroll',-1 if e.delta>0 else 1,'units'))
        for n,d in ((4,-1),(5,1)):c.bind(f'<Button-{n}>',lambda e,d=d:self.move('scroll',d,'units'))
        for key in ('Left','Right','Up','Down','Home','End'):c.bind('<'+key+'>',self.key)
        c.bind('<Control-a>',self.all)
        ui.tree.bind('<Control-a>',self.all)
        self.switch(True)
    def all(self,event):
        self.ui.tree.selection_set(self.ui.tree.get_children())
        return 'break'
    def switch(self,tiles):
        u=self.ui
        self.active=tiles
        self.c.pack_forget()
        u.tree.pack_forget()
        widget=self.c if tiles else u.tree
        self.scroll.configure(command=self.move if tiles else u.tree.yview)
        widget.pack(fill='both',expand=True)
        u.layout_button.configure(text=tr('一覧表示','List view') if tiles else tr('タイル表示','Tile view'))
        if hasattr(u,'view'):
            self.queue()
            if u.tree.selection():self.see(int(u.tree.selection()[0]))
    def move(self,*args):
        self.c.yview(*args)
        self.queue()
    def queue(self,*_):
        if self.active and self.job is None:self.job=self.c.after_idle(self.draw)
    def see(self,k):
        if not self.active:
            self.ui.tree.see(str(k));return
        self.queue()
        def jump():
            y=k//self.cols*self.height
            h=self.c.winfo_height()
            top=self.c.canvasy(0)
            if y<top or y+self.height>top+h:
                self.move('moveto',y/max(1,self.total))
        self.c.after_idle(jump)
    def draw(self):
        self.job=None
        if not self.active:return
        u=self.ui;c=self.c
        w=c.winfo_width()
        if w<20:return
        self.cols=max(1,w//266)
        self.width=w/self.cols
        self.height=max(154,min(233,round(self.width*.51)+29))
        if 3*self.height>c.winfo_height()>=3*160:self.height=c.winfo_height()//3
        self.total=self.height*((len(u.view)+self.cols-1)//self.cols)
        c.configure(yscrollcommand=self.scroll.set,scrollregion=(0,0,w,self.total),yscrollincrement=20)
        c.delete('all')
        sel=set(u.tree.selection())
        top=max(0,int(c.canvasy(0)//self.height)*self.cols)
        bottom=int(c.canvasy(c.winfo_height())//self.height+1)*self.cols
        used={}
        for k in range(top,min(len(u.view),bottom)):
            item=u.view[k]
            x=round(k%self.cols*self.width)+8;y=k//self.cols*self.height+7
            width=int(self.width)-16;h=self.height-14
            on=str(k) in sel
            c.create_rectangle(x,y,x+width,y+h,fill='#35564e' if on else '#303d43',outline=MINT if on else '#435057',width=3 if on else 1)
            key=(item['path'],item.get('modified'),item.get('rotation',0),item.get('mirror',False),width,h)
            if key in self.cache:pic=self.cache[key]
            else:
                try:
                    if item['kind']=='video':pic=u.thumbnails.get(key[:4])
                    else:pic=ImageTk.PhotoImage(album.thumbnail(item['path'],'image',(width-10,h-36),key[2],key[3]),master=c)
                except (ValueError,OSError,RuntimeError):pic=None
            used[key]=pic
            if pic:c.create_image(x+width/2,y+(h-27)/2,image=pic)
            else:c.create_text(x+width/2,y+h/2,text=tr('表示できません','Unavailable'),fill='white')
            label=item.get('name','')
            if len(label)>max(10,width//15):label=label[:max(6,width//15-6)]+'…'+label[-5:]
            c.create_text(x+10,y+h-15,text=f'{k+1:02}   '+label,fill='white',anchor='w')
            if item.get('cover') or item['kind']=='video':
                c.create_rectangle(x+7,y+8,x+66,y+34,fill='#162c2c',outline='')
                c.create_text(x+36,y+21,text=tr('表紙','Cover') if item.get('cover') else '▶',fill='white')
            if on:
                c.create_oval(x+width-35,y+8,x+width-9,y+34,fill=MINT,outline='')
                c.create_line(x+width-29,y+20,x+width-24,y+25,x+width-15,y+15,width=2,fill='#103d32')
            if item.get('description'):c.create_text(x+width-16,y+h-15,text='✎',fill=MINT)
        self.cache=used
    def index(self,e):
        k=int(self.c.canvasy(e.y)//self.height)*self.cols+int(e.x//self.width)
        if 0<=e.x<self.c.winfo_width() and 0<=k<len(self.ui.view):return k
    def key(self,e):
        if not self.ui.view or e.state & 8:return
        k=int(self.ui.tree.focus() or 0)
        n=len(self.ui.view)
        target=max(0,min(n-1,k+dict(Left=-1,Right=1,Up=-self.cols,Down=self.cols,Home=-n,End=n)[e.keysym]))
        self.choose(target,e.state)
        self.see(target)
    def choose(self,k,state):
        tree=self.ui.tree
        if state&1 and self.anchor is not None:
            a,b=sorted((k,self.anchor))
            tree.selection_set(tree.get_children()[a:b+1])
        elif state&4:
            tree.selection_toggle(str(k));self.anchor=k
        else:
            tree.selection_set(str(k));self.anchor=k
        tree.focus(str(k))
    def press(self,e):
        self.c.focus_set()
        k=self.index(e)
        self.drag=None
        if k is None:return
        if e.state&5 or str(k) not in self.ui.tree.selection():self.choose(k,e.state)
        if not e.state&5:self.drag=k
    def motion(self,e):
        if self.drag is not None:
            if e.y<10:self.move('scroll',-1,'units')
            elif e.y>self.c.winfo_height()-10:self.move('scroll',1,'units')
    def release(self,e):
        k=self.index(e)
        start=self.drag
        self.drag=None
        if start is None or k is None:return
        if k==start:self.choose(k,0)
        else:self.ui.reorder(start,k,list(map(int,self.ui.tree.selection())))
