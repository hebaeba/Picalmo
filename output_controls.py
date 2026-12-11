"""Visual controls for slideshow output settings."""
from language import translate as _tr
import tkinter as tk
from tkinter import ttk, colorchooser


def help_on_hover(widget, message):
    popup = None
    timer = None

    def hide(event=None):
        nonlocal popup, timer
        if timer is not None:
            widget.after_cancel(timer)
            timer = None
        if popup is not None:
            popup.destroy()
            popup = None

    def show():
        nonlocal popup, timer
        timer = None
        popup = tk.Toplevel(widget)
        popup.overrideredirect(True)
        tk.Label(popup, text=message, background='#fff5ca', padx=8, pady=5,
                 relief='solid', borderwidth=1).pack()
        popup.update_idletasks()
        x = min(widget.winfo_rootx(), widget.winfo_screenwidth() - popup.winfo_reqwidth())
        popup.geometry(f'+{max(0,x)}+{widget.winfo_rooty()+widget.winfo_height()+2}')

    def enter(event):
        nonlocal timer
        hide()
        timer = widget.after(450, show)

    widget.bind('<Enter>', enter, add='+')
    for event in ('<Leave>', '<ButtonPress>', '<Destroy>'):
        widget.bind(event, hide, add='+')


def background_palette(frame, row, variable, col=2, label_anchor="w"):
    ttk.Label(frame, text=_tr('背景色', 'Background')).grid(row=row, column=col, sticky=label_anchor, padx=4)
    colors = ttk.Frame(frame)
    colors.grid(row=row, column=col+1, sticky='w', padx=4)

    def apply(color):
        if color:
            variable.set(color)
            sample.configure(bg=color)

    def choose():
        apply(colorchooser.askcolor(variable.get(), parent=frame.winfo_toplevel(),
                                    title=_tr('背景色を選択', 'Choose background color'))[1])

    for name, color in [(_tr('黒', 'Black'),'#000000'), (_tr('白', 'White'),'#ffffff'), (_tr('灰色', 'Gray'),'#808080'),
                        (_tr('紺', 'Navy'),'#183153'), (_tr('淡い青', 'Light blue'),'#cde7f4'), (_tr('クリーム', 'Cream'),'#fff0cb')]:
        b = tk.Button(colors, bg=color, activebackground=color, width=2,
                      command=lambda value=color: apply(value))
        b.pack(side='left')
        help_on_hover(b, name)
    ttk.Button(colors, text=_tr('その他の色…', 'More colors…'), command=choose).pack(side='left', padx=3)
    sample = tk.Label(colors, bg=variable.get(), width=2, relief='solid', bd=1)
    sample.pack(side='left')
    ttk.Label(colors, textvariable=variable).pack(side='left')


class ScreenFrame:
    """Drag a new rectangle, resize from any corner, or move its interior."""
    def __init__(self, parent, width, height):
        self.width, self.height = width, height
        self.parent = parent
        self.prior_grab = parent.grab_current()
        self.win = tk.Toplevel(parent)
        self.win.transient(parent.winfo_toplevel())
        self.win.attributes('-fullscreen', True)
        self.win.attributes('-alpha', .82)
        self.canvas = tk.Canvas(self.win, bg='#26333e', highlightthickness=0, cursor='crosshair')
        self.canvas.pack(fill='both', expand=True)
        self.rect = None
        self.anchor = None
        self.canvas.bind('<Configure>', self.layout)
        self.canvas.bind('<Button-1>', self.press)
        self.canvas.bind('<B1-Motion>', self.drag)
        self.canvas.bind('<ButtonRelease-1>', lambda e: setattr(self, 'anchor', None))
        controls = ttk.Frame(self.canvas, padding=5)
        controls.place(relx=.5, y=6, anchor='n')
        ttk.Label(controls, text=_tr('四隅をドラッグして大きさを調整\u3000枠内で移動\u3000枠外から引き直し', 'Drag corners to resize, drag inside to move, or drag outside to redraw.')).pack(side='left')
        ttk.Button(controls, text=_tr('決定', 'OK'), command=self.accept).pack(side='left', padx=4)
        ttk.Button(controls, text=_tr('キャンセル', 'Cancel'), command=self.close).pack(side='left')
        self.win.bind('<Return>', lambda e: self.accept())
        self.win.bind('<Escape>', lambda e: self.close())
        self.win.protocol('WM_DELETE_WINDOW', self.close)
        self.win.grab_set()
        self.win.focus_force()

    def layout(self, event):
        if self.rect is None and event.width >= 4 and event.height >= 4:
            w, h = event.width, event.height
            self.rect = (w//4, h//4, 3*w//4, 3*h//4)
            self.draw()

    def size(self):
        x, y, right, bottom = self.rect
        return tuple(min(8192, abs(v)//2*2) for v in (right-x, bottom-y))

    def draw(self):
        c = self.canvas
        c.delete('frame')
        x, y, right, bottom = self.rect
        c.create_rectangle(x, y, right, bottom, outline='#ffda63', width=3, tags='frame')
        for px in (x,right):
            for py in (y,bottom):
                c.create_rectangle(px-5, py-5, px+5, py+5, fill='white', tags='frame')
        w, h = self.size()
        c.create_text((x+right)/2, (y+bottom)/2, text=f'{w} × {h} px',
                      font=('TkDefaultFont',18,'bold'), fill='white', tags='frame')

    def press(self, event):
        if self.rect is None:
            return
        x, y = event.x, event.y
        left, top, right, bottom = self.rect
        for a, opposite_x in ((left,right),(right,left)):
            for b, opposite_y in ((top,bottom),(bottom,top)):
                if abs(x-a)<=10 and abs(y-b)<=10:
                    self.anchor = ('resize', opposite_x, opposite_y)
                    return
        if left < x < right and top < y < bottom:
            self.anchor = ('move', x-left, y-top)
        else:
            self.anchor = ('resize', x, y)
            self.drag(event)

    def drag(self, event):
        if self.anchor is None:
            return
        mode, a, b = self.anchor
        w, h = self.canvas.winfo_width(), self.canvas.winfo_height()
        x, y = max(0,min(w,event.x)), max(0,min(h,event.y))
        if mode == 'move':
            l,t,r,d = self.rect
            x, y = max(0,min(w-(r-l),x-a)), max(0,min(h-(d-t),y-b))
            self.rect = (x,y,x+r-l,y+d-t)
        else:
            self.rect = (min(x,a),min(y,b),max(x,a),max(y,b))
        self.draw()

    def accept(self):
        if self.rect:
            w, h = self.size()
            if min(w,h) >= 2:
                self.width.set(w)
                self.height.set(h)
                self.close()

    def close(self):
        self.win.destroy()
        if self.prior_grab is not None and self.prior_grab.winfo_exists():
            self.prior_grab.grab_set()
        self.parent.focus_set()
