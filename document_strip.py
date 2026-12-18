"""Scrollable document tabs. Page order and selection belong to the notebook."""
import tkinter as tk
from PIL import ImageTk
from tkinter import font, ttk

class DocumentStrip:
    def __init__(self, documents):
        self.docs = documents
        self.book = documents.book
        self.frame = ttk.Frame(self.book.master)
        self.canvas = tk.Canvas(self.frame, height=30, width=1, borderwidth=0,
                                highlightthickness=0, background='#162125')
        self.canvas.pack(side='left', fill='both', expand=True)
        self.left = ttk.Button(self.frame,text='←',width=2,command=lambda:self.scroll(-1))
        self.right = ttk.Button(self.frame,text='→',width=2,command=lambda:self.scroll(1))
        self.font = font.nametofont('TkDefaultFont')
        self.offset = 0
        self.pending = None
        self.reveal = True
        self.selected = None
        self.gesture = None
        self.tabs = []
        self.book.bind('<Configure>',lambda e:self.queue(),add='+')
        self.frame.bind('<Configure>',lambda e:self.queue())
        self.canvas.bind('<ButtonPress-1>',self.press)
        self.canvas.bind('<B1-Motion>',self.drag)
        self.canvas.bind('<ButtonRelease-1>',self.release)

    def queue(self, reveal=False):
        self.reveal |= reveal
        if self.pending is None:
            self.pending = self.book.after_idle(self.draw)

    def draw(self):
        self.pending = None
        pages = self.book.tabs()
        if not pages:
            self.frame.pack_forget()
            self.offset = 0
            self.selected = None
            return
        editor = self.docs.editors.get(self.book.select())
        margin = 0
        if editor and editor.canvas.winfo_ismapped():
            margin = max(0,self.book.winfo_width()-editor.canvas.winfo_width())
        self.frame.pack(before=self.book,fill='x',padx=(12,12+margin))
        width = max(1,self.book.winfo_width()-margin)
        self.tabs = []
        end = 0
        for page in pages:
            label = self.book.tab(page,'text')
            length = self.font.measure(label)+79
            self.tabs.append((page,label,end,end+length))
            end += length
        if end > width:
            self.left.pack(side='left',before=self.canvas)
            self.right.pack(side='right')
            width = max(1,width-self.left.winfo_reqwidth()-self.right.winfo_reqwidth())
        else:
            self.left.pack_forget()
            self.right.pack_forget()
        self.visible_width = width
        selected = self.book.select()
        if self.reveal or selected != self.selected:
            for page,_,l,r in self.tabs:
                if page == selected:
                    self.offset = min(l,max(self.offset,r-width))
                    break
        self.reveal = False
        self.selected = selected
        self.offset = max(0,min(self.offset,end-width))
        self.left.state(['disabled' if self.offset==0 else '!disabled'])
        self.right.state(['disabled' if self.offset+width>=end else '!disabled'])
        c = self.canvas
        c.delete('all')
        h = max(30,self.font.metrics('linespace')+10)
        if int(c.cget('height')) != h:
            c.configure(height=h)
        for page,label,l,r in self.tabs:
            l,r = l-self.offset,r-self.offset
            if r<=0 or l>=width:continue
            active = page==selected
            color = 'white' if active else '#d6e3e1'
            c.create_rectangle(l,2,r-1,h,fill='#35444a' if active else '#202c31',outline='#152329')
            doc=self.docs.editors.get(page)
            if active:c.create_line(l,2,r-1,2,fill='#9ce4c6',width=3)
            if doc and doc.image:
                if getattr(doc,'strip_source',None)!=id(doc.image):
                    im=doc.image
                    scale=min(34/im.width,23/im.height)
                    doc.strip_icon=ImageTk.PhotoImage(im.resize((max(1,int(im.width*scale)),max(1,int(im.height*scale))),reducing_gap=3),master=c)
                    doc.strip_source=id(im)
                c.create_image(l+23,h/2+1,image=doc.strip_icon)
            c.create_text(l+47,h/2+1,text=label,font=self.font,anchor='w',fill=color)
            c.create_text(r-13,h/2+1,text='×',font=self.font,fill=color)

    def scroll(self,direction):
        self.offset += direction*max(40,self.visible_width*2//3)
        self.queue()

    def hit(self,e):
        if 0<=e.y<self.canvas.winfo_height() and 0<=e.x<self.canvas.winfo_width():
            x = e.x+self.offset
            for page,_,l,r in self.tabs:
                if l<=x<r:return page,x>=r-24
        return None,False

    def press(self,e):
        page,close = self.hit(e)
        self.gesture = page,close,e.x
        if page and not close:
            self.book.select(page)
            self.docs.activate()

    def drag(self,e):
        if self.gesture and self.gesture[0] and not self.gesture[1] and self.right.winfo_ismapped():
            if e.x<12:
                self.offset -= 20
            elif e.x>self.canvas.winfo_width()-12:
                self.offset += 20
            else:
                return
            self.queue()

    def release(self,e):
        if not self.gesture:return
        source,close,x = self.gesture
        self.gesture = None
        target,on_close = self.hit(e)
        if source not in self.docs.editors or not target:return
        if close and source==target and on_close:
            self.docs.close(self.docs.editors[source])
        elif not close and source!=target and abs(e.x-x)>=4:
            self.book.insert(self.book.index(target),source)
            self.queue(True)
