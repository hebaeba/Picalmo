"""Edit a scene's camera path without changing the project until Apply."""
import copy
import math
import tkinter as tk
from tkinter import ttk
from PIL import Image, ImageTk
import engine
import slide_layout as layout
from language import translate as tr


class MoveDialog:
    def __init__(self, app, window, scene, commit):
        self.window = window
        self.scene = scene
        self.project = app.p
        self.commit = commit
        self.sheet = Image.fromarray(engine.build_scene(scene, self.project))
        self.circle = tk.BooleanVar(window, scene.get('route_circle',False))
        self.points = copy.deepcopy(scene.get('route')) or self.defaults()
        self.index = 0
        self.drag = None
        self.photo = None
        window.geometry(f'{min(1080,window.winfo_screenwidth()-75)}x{min(710,window.winfo_screenheight()-105)}')
        side = ttk.Frame(window,padding=8)
        side.pack(side='right',fill='y')
        self.canvas = tk.Canvas(window,bg='#263036',highlightthickness=0,cursor='crosshair')
        self.canvas.pack(fill='both',expand=True,padx=8,pady=8)
        shapes = ttk.Frame(side)
        shapes.pack(fill='x')
        for label,value in [(tr('四角','Rectangle'),False),(tr('丸形','Circle'),True)]:
            ttk.Radiobutton(shapes,text=label,variable=self.circle,value=value,
                            command=self.draw).pack(side='left',padx=4)
        self.preview = ttk.Label(side,anchor='center')
        self.preview.pack(fill='x',pady=6)
        actions = ttk.Frame(side)
        actions.pack(side='bottom',fill='x')
        ttk.Button(actions,text=tr('適用','Apply'),command=self.apply,style='Accent.TButton').pack(fill='x')
        ttk.Button(actions,text=tr('キャンセル','Cancel'),command=window.destroy).pack(fill='x',pady=3)
        ttk.Label(side,text=tr('順番を選んで枠をドラッグします。白い点かホイールで枠の大きさを変えます。',
                               'Select a stop and drag its frame. Resize with the white handle or mouse wheel.'),
                  wraplength=248).pack(fill='x')
        self.add = ttk.Button(side,text=tr('中継点を追加','Add waypoint'),command=self.insert)
        self.add.pack(fill='x',pady=(5,2))
        row = ttk.Frame(side)
        row.pack(fill='x')
        self.remove = ttk.Button(row,text=tr('中継点を削除','Remove waypoint'),command=self.delete)
        self.remove.pack(side='left',expand=True,fill='x')
        for title,step in [('↑',-1),('↓',1)]:
            ttk.Button(row,text=title,width=3,command=lambda d=step:self.shift(d)).pack(side='left')
        ttk.Button(side,text=tr('自動配置に戻す','Reset to automatic layout'),
                   command=self.reset).pack(fill='x',pady=4)
        listing = ttk.Frame(side)
        listing.pack(fill='both',expand=True)
        self.list = tk.Listbox(listing,exportselection=False,height=5,width=22)
        scroll = ttk.Scrollbar(listing,command=self.list.yview)
        self.list.configure(yscrollcommand=scroll.set)
        scroll.pack(side='right',fill='y')
        self.list.pack(fill='both',expand=True)
        self.list.bind('<<ListboxSelect>>',self.select)
        self.canvas.bind('<Configure>',self.resize)
        self.canvas.bind('<ButtonPress-1>',self.press)
        self.canvas.bind('<B1-Motion>',self.motion)
        self.canvas.bind('<MouseWheel>',self.wheel)
        self.canvas.bind('<Button-4>',self.wheel)
        self.canvas.bind('<Button-5>',self.wheel)
        window.bind('<Escape>',lambda e:window.destroy())
        self.refresh()

    def defaults(self):
        return layout.photo_points(self.scene,self.project,self.circle.get())

    def reset(self):
        self.points = self.defaults()
        self.index = 0
        self.refresh()

    def refresh(self):
        self.list.delete(0,'end')
        self.list.insert('end',tr('開始点','Start'))
        for i in range(1,len(self.points)-1):
            self.list.insert('end',tr('中継点 ','Waypoint ')+str(i))
        self.list.insert('end',tr('終点','End'))
        self.list.selection_set(self.index)
        self.list.see(self.index)
        self.draw()

    def select(self,event):
        if self.list.curselection():
            self.index = self.list.curselection()[0]
            self.draw()

    def insert(self):
        i = min(self.index+1,len(self.points)-1)
        self.points.insert(i,[(a+b)/2 for a,b in zip(self.points[i-1],self.points[i])])
        self.index = i
        self.refresh()

    def delete(self):
        if 0 < self.index < len(self.points)-1:
            del self.points[self.index]
            self.refresh()

    def shift(self,step):
        i,j = self.index,self.index+step
        if 0 <= j < len(self.points):
            self.points[i],self.points[j] = self.points[j],self.points[i]
            self.index = j
            self.refresh()

    def resize(self,event):
        w,h = self.sheet.size
        scale = max(.001,min((event.width-30)/w,(event.height-30)/h))
        self.w,self.h = max(1,round(w*scale)),max(1,round(h*scale))
        self.left,self.top = (event.width-self.w)/2,(event.height-self.h)/2
        self.photo = ImageTk.PhotoImage(self.sheet.resize((self.w,self.h),Image.Resampling.LANCZOS))
        self.canvas.delete('all')
        self.canvas.create_image(self.left,self.top,image=self.photo,anchor='nw')
        self.draw()

    def draw(self):
        self.remove.configure(state='normal' if 0<self.index<len(self.points)-1 else 'disabled')
        if self.photo is None:
            return
        canvas = self.canvas
        canvas.delete('path')
        circle = self.circle.get()
        ratio = layout.frame_ratio(self.project,circle)
        self.points = [layout.constrain(p,self.sheet.size,ratio) for p in self.points]
        centers = [(self.left+x*self.w,self.top+y*self.h) for x,y,_ in self.points]
        canvas.create_line(*centers,fill='white',dash=(5,4),arrow='last',tags='path')
        self.centers = centers
        for i in sorted(range(len(centers)),key=lambda j:j==self.index):
            x,y = centers[i]
            half = self.points[i][2]*self.w/2
            height = half/ratio
            active = i==self.index
            color = '#ffbc44' if active else '#41e1ee'
            paint = canvas.create_oval if circle else canvas.create_rectangle
            paint(x-half,y-height,x+half,y+height,outline=color,width=3 if active else 1,tags='path')
            canvas.create_oval(x-10,y-10,x+10,y+10,fill=color,outline='#14282c',tags='path')
            canvas.create_text(x,y,text=str(i+1),fill='#14282c',tags='path')
            if active:
                hx,hy = x+half,y if circle else y+height
                self.handle = hx,hy
                canvas.create_rectangle(hx-5,hy-5,hx+5,hy+5,fill='white',tags='path')
        w,h = self.project['width'],self.project['height']
        scale = min(244/w,126/h)
        size = max(1,round(w*scale)),max(1,round(h*scale))
        frame = layout.render(self.sheet,self.points[self.index],size,self.project['background'],circle)
        self.sample = ImageTk.PhotoImage(frame)
        self.preview.configure(image=self.sample)

    def press(self,event):
        self.drag = None
        if math.dist(self.handle,(event.x,event.y)) <= 10:
            self.drag = 'size'
        else:
            for i in sorted(range(len(self.centers)),key=lambda j:j!=self.index):
                center = self.centers[i]
                if math.dist(center,(event.x,event.y)) <= 10:
                    self.index = i
                    self.refresh()
                    break
            cx,cy = self.centers[self.index]
            self.drag = (event.x-cx,event.y-cy)
            half = self.points[self.index][2]*self.w/2
            if abs(event.x-cx)>half or abs(event.y-cy)>half/layout.frame_ratio(self.project,self.circle.get()):
                self.drag = (0,0)
                self.motion(event)

    def motion(self,event):
        point = self.points[self.index]
        if self.drag=='size':
            cx,cy = self.centers[self.index]
            point[2] *= math.hypot(event.x-cx,event.y-cy)/max(.01,math.dist((cx,cy),self.handle))
        elif self.drag is not None:
            dx,dy = self.drag
            point[:2] = [(event.x-self.left-dx)/self.w,(event.y-self.top-dy)/self.h]
        self.draw()

    def wheel(self,event):
        up = event.num==4 or (event.num!=5 and event.delta>0)
        self.points[self.index][2] *= 1/1.12 if up else 1.12
        self.draw()

    def apply(self):
        self.scene.update(route=self.points,route_circle=self.circle.get())
        self.commit(self.scene)
        self.window.destroy()
