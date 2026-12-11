"""Font list with samples rendered from the same file used to draw the text."""
from language import translate as _tr
from functools import lru_cache
import tkinter as tk
from tkinter import ttk
from PIL import Image, ImageDraw, ImageFont, ImageTk
from fontTools.ttLib import TTFont, TTLibError
from engine import default_font
from window_positions import editor_anchor, position_at

SAMPLE = _tr('abc  あいう', 'Aa Bb Cc')


@lru_cache(maxsize=512)
def sample_image(path):
    try:
        with TTFont(path,fontNumber=0,lazy=True) as face:
            cmap = face.getBestCmap() or {}
            if any(ord(ch) not in cmap for ch in SAMPLE if ch!=' '):
                return None
        font = ImageFont.truetype(path,19)
        box = font.getbbox(SAMPLE)
        result = Image.new('RGBA',(max(1,box[2]-box[0]),max(1,box[3]-box[1])))
        ImageDraw.Draw(result).text((-box[0],-box[1]),SAMPLE,font=font,fill='#152a38')
        return result
    except (OSError,ValueError,TTLibError):
        return None


class FontPicker(ttk.Button):
    def __init__(self,parent,variable,fonts):
        super().__init__(parent,textvariable=variable,command=self.choose)
        self.variable = variable
        self.fonts = fonts

    def choose(self):
        parent = self.winfo_toplevel()
        win = tk.Toplevel(parent)
        anchor=editor_anchor(parent)
        if anchor is not None:
            position_at(win,anchor)
        win.title(_tr('フォントを選択', 'Choose font'))
        win.transient(parent)
        win.grab_set()
        names = list(self.fonts)
        line = 32
        canvas = tk.Canvas(win,width=620,height=min(420,len(names)*line),background='white',highlightthickness=0)
        scroll = ttk.Scrollbar(win,orient='vertical',command=canvas.yview)
        scroll.pack(side='right',fill='y')
        canvas.pack(fill='both',expand=True)
        photos = {}
        def redraw(*fractions):
            if fractions:
                scroll.set(*fractions)
            first = max(0,int(canvas.canvasy(0)//line))
            last = min(len(names),first+canvas.winfo_height()//line+2)
            canvas.delete('row')
            for i in range(first,last):
                name = names[i]
                top = i*line
                if name==self.variable.get():
                    canvas.create_rectangle(0,top,canvas.winfo_width(),top+line,fill='#d1edf4',outline='',tags='row')
                canvas.create_text(8,top+line/2,text=name,anchor='w',tags='row')
                if name not in photos:
                    sample = sample_image(self.fonts[name] or default_font())
                    photos[name] = ImageTk.PhotoImage(sample,master=win) if sample else None
                if photos[name]:
                    canvas.create_image(canvas.winfo_width()-8,top+line/2,image=photos[name],anchor='e',tags='row')
        def choose(event):
            i = int(canvas.canvasy(event.y)//line)
            if 0<=i<len(names):
                self.variable.set(names[i])
                close()
                self.event_generate('<<ComboboxSelected>>')
        def close():
            win.destroy()
            parent.grab_set()
        win.protocol('WM_DELETE_WINDOW',close)
        win.bind('<Escape>',lambda e:close())
        canvas.configure(scrollregion=(0,0,620,line*len(names)),yscrollincrement=line,yscrollcommand=redraw)
        canvas.bind('<Configure>',lambda e:redraw())
        canvas.bind('<ButtonRelease-1>',choose)
        canvas.bind('<MouseWheel>',lambda e:canvas.yview_scroll(-1 if e.delta>0 else 1,'units'))
        canvas.bind('<Button-4>',lambda e:canvas.yview_scroll(-1,'units'))
        canvas.bind('<Button-5>',lambda e:canvas.yview_scroll(1,'units'))
        if self.variable.get() in names:
            canvas.yview_moveto(names.index(self.variable.get())/len(names))
