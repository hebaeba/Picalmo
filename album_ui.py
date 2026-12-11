"""Independent album editor window."""
from language import translate as _tr
import shortcuts
import workspace_style as ws
from browser_file import open_html
import copy, queue, threading, tkinter as tk
from tkinter import ttk, filedialog as fd, messagebox as mb, simpledialog as sd
from pathlib import Path
from PIL import ImageTk
import album as A
import album_output
try:
    from tkinterdnd2 import DND_FILES
except ImportError:DND_FILES=None

class AlbumWindow:
    def __init__(self,app,parent):
        self.app=app
        self.w=parent
        width=parent.winfo_screenwidth()
        self.p=A.default_album();self.file=None;self.saved=copy.deepcopy(self.p);self.busy=False;self.drag=None;self.image=None;self.last=None
        self.title=tk.StringVar(self.w);self.tw=tk.StringVar(self.w);self.th=tk.StringVar(self.w);self.sort=tk.StringVar(self.w);self.desc=tk.BooleanVar(self.w);self.status=tk.StringVar(self.w)
        self.buttons=[]
        self.thumbnails = {}
        def btn(parent,label,cmd):
            b=ttk.Button(parent,text=label,command=cmd);b.pack(side='left',padx=3);self.buttons.append(b);return b
        # Reserve the bottom strip before allocating space to the tall thumbnail list.
        footer = ttk.Frame(self.w, padding=8)
        footer.pack(side='bottom', fill='x')
        footer.columnconfigure(0, weight=1)
        self.create_button = ttk.Button(footer, text=_tr('アルバムを作成・ブラウザで表示・PDFで保存', 'Create album, open in browser and save PDF'), command=self.export,style='Accent.TButton')
        self.create_button.grid(row=1, column=2, sticky='e')
        self.buttons.append(self.create_button)
        self.progress = ttk.Progressbar(footer, length=128)
        self.progress.grid(row=1, column=1, sticky='e', padx=6)
        self.cancel = ttk.Button(footer, text=_tr('中止', 'Cancel'), command=self.cancel_export, state='disabled')
        self.cancel.grid(row=1, column=0, sticky='e')
        ttk.Label(footer, textvariable=self.status, wraplength=min(width-24,720)).grid(
            row=0, column=0, columnspan=3, sticky='w', pady=(0,4))
        bar=ttk.Frame(self.w,padding=8);bar.pack(fill='x')
        for label,cb in [(_tr('新規', 'New'),self.new),(_tr('編集ファイルを開く', 'Open project'),self.open),(_tr('編集内容を保存（.psa）', 'Save project (.psa)'),self.save),(_tr('印刷', 'Print'),self.print_album)]:btn(bar,label,cb)
        app.add_help(bar,parent,'Album.html',shortcuts.ALBUM)
        finish = ttk.Button(bar,text=_tr('作業終了', 'Finish'),command=self.new)
        finish.pack(side='right',padx=4)
        self.buttons.append(finish)
        pane=ttk.Panedwindow(self.w,orient='horizontal')
        pane.pack(fill='both',expand=True,padx=14,pady=8)
        left=ttk.Frame(pane)
        right=ttk.Frame(pane,padding=12,style='Paper.TFrame')
        pane.add(left,weight=4)
        pane.add(right,weight=1)
        controls=ttk.Frame(left,padding=(0,0,4,7))
        controls.pack(fill='x')
        ttk.Label(controls,text=_tr('アルバム素材', 'Album media'),style='Heading.TLabel').pack(side='left')
        btn(controls,_tr('写真・画像・動画を追加', 'Add photos or videos'),self.add)
        moves=ttk.Frame(controls)
        moves.pack(side='right')
        self.move_buttons=[]
        for label,cb in [(_tr('先頭', 'First'),lambda:self.move('first')),('↑',lambda:self.move(-1)),('↓',lambda:self.move(1)),(_tr('末尾', 'Last'),lambda:self.move('last')),(_tr('リストから除外', 'Remove from list'),self.delete)]:
            self.move_buttons.append(btn(moves,label,cb))
        ttk.Label(right,text=_tr('アルバム設定', 'Album settings'),style='PanelTitle.TLabel').pack(anchor='w')
        def caption(text):
            ttk.Label(right,text=text,style='Paper.TLabel').pack(anchor='w',pady=(9,2))
        caption(_tr('題名', 'Title'))
        ttk.Entry(right,textvariable=self.title,width=24).pack(fill='x')
        caption(_tr('縮小枠（横幅 × 高さ）', 'Thumbnail size (width × height)'))
        sizes=ttk.Frame(right,style='Paper.TFrame')
        sizes.pack(fill='x')
        for var,unit in ((self.tw,' × '),(self.th,' px')):
            ttk.Entry(sizes,textvariable=var,width=6).pack(side='left')
            ttk.Label(sizes,text=unit,style='Paper.TLabel').pack(side='left')
        caption(_tr('表示順', 'Sort order'))
        c=ttk.Combobox(right,textvariable=self.sort,values=A.SORTS,state='readonly')
        c.pack(fill='x')
        c.bind('<<ComboboxSelected>>',self.resort)
        order=ttk.Frame(right,style='Paper.TFrame')
        order.pack(anchor='w',pady=3)
        for label,value in [(_tr('古い順（昇順）', 'Oldest first'),False),(_tr('新しい順（降順）', 'Newest first'),True)]:
            ttk.Checkbutton(order,text=label,variable=self.desc,onvalue=value,offvalue=not value,
                            command=lambda v=value:self.choose_order(v),style='Paper.TCheckbutton').pack(side='left')
        ttk.Separator(right).pack(fill='x',pady=10)
        ttk.Style(self.w).configure('Album.Treeview',rowheight=98)
        self.tree=ttk.Treeview(left,columns=('kind','modified','captured'),show='tree headings',height=4,selectmode='extended',style='Album.Treeview')
        for k,t,width in [('#0',_tr('素材の縮小画像', 'Thumbnail'),160),('kind',_tr('種類', 'Type'),55),('modified',_tr('保存（更新）日時', 'Modified'),140),('captured',_tr('撮影日時', 'Date taken'),140)]:self.tree.heading(k,text=t);self.tree.column(k,width=width,minwidth=45,stretch=(k=='#0'))
        sc=ttk.Scrollbar(left,command=self.tree.yview);self.tree.configure(yscrollcommand=sc.set);sc.pack(side='right',fill='y');self.tree.pack(fill='both',expand=True)
        self.start_panel=ws.prompt(self.tree,_tr('アルバムに素材を追加', 'Add media to your album'),_tr('写真・画像・動画を選んでください。', 'Choose photos, images, or videos.'),_tr('素材を追加', 'Add media'),self.add)
        if DND_FILES:
            for widget in [self.start_panel,*self.start_panel.winfo_children()]:
                if hasattr(widget,'drop_target_register'):
                    widget.drop_target_register(DND_FILES)
                    widget.dnd_bind('<<Drop>>',lambda e:self.add_paths(self.w.tk.splitlist(e.data)))
        self.tree.bind('<<TreeviewSelect>>',self.preview);self.tree.bind('<ButtonPress-1>',self.press);self.tree.bind('<ButtonRelease-1>',self.release)
        self.tree.bind('<B1-Motion>',lambda e:'break' if self.drag else None)
        if DND_FILES and hasattr(self.tree,'drop_target_register'):
            self.tree.drop_target_register(DND_FILES);self.tree.dnd_bind('<<Drop>>',lambda e:self.add_paths(self.w.tk.splitlist(e.data)))
        ttk.Label(right,text=_tr('選択素材の縮小表示', 'Selected item'),font=('TkDefaultFont',11,'bold')).pack(anchor='w');self.preview_label=tk.Label(right,bg=ws.STAGE,fg='#c8d6ce',anchor='center',text=_tr('素材を選択してください。', 'Select an item.'));self.preview_label.pack(fill='both',expand=True)
        turns = ttk.Frame(right)
        turns.pack(fill='x', pady=4)
        btn(turns,_tr('左へ90°', 'Rotate left 90°'),lambda:self.rotate(-90))
        btn(turns,_tr('右へ90°', 'Rotate right 90°'),lambda:self.rotate(90))
        self.info=ttk.Label(right,wraplength=240,justify='left');self.info.pack(fill='x',pady=5)
        self.sync()
    def print_album(self):
        from photo_print import PrintWindow
        try:
            self.pull()
            if not self.p['items']:
                raise ValueError(_tr('印刷する素材を追加してください。', 'Add media before printing.'))
            PrintWindow(self.app.root,album=copy.deepcopy(self.p))
        except (OSError,ValueError) as exc:
            mb.showerror(_tr('印刷', 'Print'),str(exc),parent=self.w)

    def sync(self):
        self.title.set(self.p['title']);self.tw.set(self.p['thumb_width']);self.th.set(self.p['thumb_height']);self.sort.set(self.p['sort']);self.desc.set(self.p['descending']);self.refresh()
    def pull(self):
        title=self.title.get().strip();w,h=int(self.tw.get()),int(self.th.get())
        if not title:raise ValueError(_tr('題名を入力してください。', 'Enter an album title.'))
        if not 80<=w<=600 or not 80<=h<=600:raise ValueError(_tr('縮小枠は80～600pxにしてください。', 'Set thumbnail size to 80–600 px.'))
        self.p.update(title=title,thumb_width=w,thumb_height=h,sort=self.sort.get(),descending=self.desc.get())
    def guard(self):return not self.busy
    def confirm(self):
        if not self.guard():return False
        try:self.pull()
        except ValueError:return mb.askyesno(_tr('確認', 'Confirm'),_tr('未確定の変更を破棄しますか？', 'Discard pending changes?'),parent=self.app.root)
        return self.p==self.saved or mb.askyesno(_tr('確認', 'Confirm'),_tr('保存していない変更を破棄しますか？', 'Discard unsaved changes?'),parent=self.app.root)
    def new(self):
        if self.confirm():
            self.p=A.default_album()
            self.saved=copy.deepcopy(self.p)
            self.file=self.last=self.image=self.drag=None
            self.progress.configure(value=0)
            self.sync()
    def open(self):
        if not self.confirm():return
        path=fd.askopenfilename(parent=self.app.root,filetypes=[(_tr('アルバム', 'Album'),'*.psa')])
        if path:
            try:self.p=A.load(path);self.saved=copy.deepcopy(self.p);self.file=path;self.sync()
            except Exception as e:mb.showerror(_tr('読込エラー', 'Could not open file'),str(e),parent=self.app.root)
    def save(self):
        if not self.guard():return
        try:
            self.pull();path=fd.asksaveasfilename(parent=self.app.root,defaultextension='.psa',initialfile=Path(self.file).name if self.file else 'album.psa',filetypes=[(_tr('アルバム', 'Album'),'*.psa')])
            if path:A.save(path,self.p);self.file=path;self.saved=copy.deepcopy(self.p);self.status.set(_tr('保存しました：', 'Saved: ')+path)
        except Exception as e:mb.showerror(_tr('保存エラー', 'Could not save'),str(e),parent=self.app.root)
    def add(self):
        if self.guard():self.add_paths(fd.askopenfilenames(parent=self.app.root,filetypes=[(_tr('写真・画像・動画', 'Photos and videos'),' '.join('*'+x for x in sorted(A.IMAGE_EXT|A.VIDEO_EXT))),(_tr('すべて', 'All files'),'*')]))
    def add_paths(self,paths):
        if not self.guard():return
        paths=list(paths)
        errors=[]
        for path in paths:
            try:self.p['items'].append(A.inspect(path))
            except Exception as e:errors.append(f'{Path(path).name}: {e}')
        self.refresh()
        if errors:mb.showwarning(_tr('登録できなかった素材', 'Could not add these files'),'\n'.join(errors),parent=self.app.root)
    def choose_order(self,descending):
        self.desc.set(descending)
        self.resort()

    def resort(self,*_):
        if self.guard():self.p.update(sort=self.sort.get(),descending=self.desc.get());self.refresh()
    def refresh(self,select=None):
        self.tree.delete(*self.tree.get_children());self.view=A.ordered(self.p)
        current = {}
        for n,i in enumerate(self.view):
            angle = i.get('rotation',0)
            key = (i['path'], i.get('modified'), angle)
            image = current.get(key) or self.thumbnails.get(key)
            if image is None:
                try:
                    pil = A.thumbnail(i['path'],i['kind'],(128,92),angle)
                    image = ImageTk.PhotoImage(pil,master=self.w)
                except (OSError, RuntimeError, ValueError):
                    image = None
            if image is not None:
                current[key] = image
            self.tree.insert('','end',iid=str(n),image=image or '',
                             text='' if image else _tr('表示できません', 'Unavailable'),
                             values=(_tr('動画', 'Video') if i['kind']=='video' else _tr('画像', 'Image'),
                                     i.get('modified','').replace('T',' '),
                                     i.get('captured','').replace('T',' ') or _tr('不明', 'Unknown')))
        self.thumbnails = current
        if self.view:
            self.start_panel.place_forget()
        else:
            self.start_panel.place(relx=.5,rely=.5,anchor='center')
        self.create_button.configure(state='normal' if self.view and not self.busy else 'disabled')
        self.update_selection_buttons()
        if select is not None and str(select) in self.tree.get_children():self.tree.selection_set(str(select));self.tree.see(str(select))
        else:self.preview_label.configure(image='',text=_tr('素材を選択してください。', 'Select an item.'));self.info.configure(text='')
        self.status.set(f"{len(self.view)}{_tr('点\u3000Ctrlで個別選択、Shiftで範囲選択。選択した素材をまとめて移動できます。', ' items · Ctrl-click to select individually; Shift-click for a range. Move selected items together.')}")
    def update_selection_buttons(self):
        for button in self.move_buttons:
            button.configure(state='normal' if self.tree.selection() and not self.busy else 'disabled')

    def preview(self,*_):
        self.update_selection_buttons()
        sel=self.tree.selection()
        if not sel:return
        i=self.view[int(sel[0])]
        try:self.image=ImageTk.PhotoImage(A.thumbnail(i['path'],i['kind'],(240,240),i.get('rotation',0)),master=self.w);self.preview_label.configure(image=self.image,text='')
        except Exception:self.preview_label.configure(image='',text=_tr('縮小表示できません。', 'Preview unavailable.'))
        self.info.configure(text=i.get('name',Path(i['path']).name)+_tr('\n撮影：', '\nTaken: ')+(i.get('captured') or _tr('不明', 'Unknown'))+_tr('\n保存（更新）：', '\nModified: ')+i.get('modified',''))
    def rotate(self, degrees):
        if not self.guard():
            return
        selected = self.tree.selection()
        photos = [self.view[int(row)] for row in selected if self.view[int(row)]['kind']=='image']
        if not photos:
            self.status.set(_tr('回転する写真を一覧から選んでください。', 'Select photos to rotate.'))
            return
        for photo in photos:
            photo['rotation'] = (photo.get('rotation',0) + degrees) % 360
        self.refresh(int(selected[0]))
        self.tree.selection_set(selected)
        self.preview()

    def delete(self):
        if not self.guard():return
        sel=set(map(int,self.tree.selection()))
        if not sel:return
        # Keep manual order when removing from a date-sorted view.
        doomed={id(self.view[x]) for x in sel};self.p['items']=[i for i in self.p['items'] if id(i) not in doomed];self.refresh()
    def move(self, direction):
        selected = set(map(int, self.tree.selection()))
        order = list(range(len(self.view)))
        if direction in ('first','last'):
            picked = [i for i in order if i in selected]
            rest = [i for i in order if i not in selected]
            order = picked + rest if direction == 'first' else rest + picked
        else:
            indices = range(1,len(order)) if direction == -1 else range(len(order)-2,-1,-1)
            for pos in indices:
                other = pos + direction
                if order[pos] in selected and order[other] not in selected:
                    order[pos], order[other] = order[other], order[pos]
        self.apply_order(order, selected)

    def apply_order(self, order, selected):
        if not self.guard() or not selected or order == list(range(len(self.view))):
            return
        self.p['items'] = [self.view[i] for i in order]
        self.p['sort'] = A.SORTS[0]
        self.sort.set(A.SORTS[0])
        rows = [str(pos) for pos,i in enumerate(order) if i in selected]
        self.refresh(int(rows[0]))
        self.tree.selection_set(rows)
        self.tree.focus(rows[0])

    def reorder(self, start, target, selection=None):
        selected = set(selection) if selection is not None else {start}
        if target in selected:
            return
        order = list(range(len(self.view)))
        rest = [i for i in order if i not in selected]
        pos = rest.index(target) + int(target > start)
        rest[pos:pos] = [i for i in order if i in selected]
        self.apply_order(rest, selected)

    def press(self, event):
        self.drag = None
        row = self.tree.identify_row(event.y)
        if not row or event.state & 5:  # Let Tk handle Shift and Ctrl selection.
            return
        selected = self.tree.selection()
        if row not in selected:
            selected = (row,)
        self.drag = (row, tuple(map(int,selected)))
        if len(selected) > 1:
            self.tree.focus_set()
            return 'break'

    def release(self, event):
        if self.drag is None:
            return
        row, selected = self.drag
        self.drag = None
        target = self.tree.identify_row(event.y)
        if target and target != row:
            self.reorder(int(row), int(target), selected)
        elif target and len(selected) > 1:
            self.tree.selection_set(row)
    def export(self):
        if not self.guard():return
        try:
            self.pull()
            if not self.p['items']:raise ValueError(_tr('写真・動画を登録してください。', 'Add photos or videos.'))
            parent=fd.askdirectory(parent=self.app.root,title=_tr('アルバムの保存先（親フォルダー）', 'Choose the parent folder for the album'))
            if not parent:return
            name=sd.askstring(_tr('アルバムの名前', 'Album name'),_tr('新しいフォルダー名', 'New folder name'),initialvalue=self.p['title'],parent=self.app.root)
            if name is None:return
            target=Path(parent)/A.folder_name(name)
            if target.exists():raise FileExistsError(_tr('同名フォルダーが既にあります。別の名前にしてください。', 'A folder with this name exists. Choose another.'))
        except Exception as e:mb.showerror(_tr('アルバム作成', 'Create album'),str(e),parent=self.app.root);return
        self.busy=True;self.event=threading.Event();self.q=queue.Queue();self.progress.configure(value=0,maximum=2*len(self.p['items']));self.cancel.configure(state='normal');self.status.set(_tr('アルバムを作成しています（動画は変換するため時間がかかる場合があります）。', 'Creating album. Video conversion may take a while.'))
        for b in self.buttons:b.configure(state='disabled')
        project=copy.deepcopy(self.p)
        def work():
            try:self.q.put(('done',album_output.export(project,target,lambda j,n:self.q.put(('progress',j,n)),self.event.is_set)))
            except Exception as e:self.q.put(('error',str(e)))
        threading.Thread(target=work,daemon=True).start();self.w.after(100,self.poll)
    def poll(self):
        try:
            while True:
                msg=self.q.get_nowait()
                if msg[0]=='progress':self.progress.configure(value=msg[1]);self.status.set(f"{_tr('HTML・PDF作成中：', 'Creating HTML and PDF: ')}{msg[1]}/{msg[2]}");continue
                self.busy=False;self.cancel.configure(state='disabled')
                for b in self.buttons:b.configure(state='normal')
                self.update_selection_buttons()
                if msg[0]=='done':
                    self.last=msg[1];self.status.set(_tr('完成：', 'Created: ')+str(self.last))
                    try:
                        open_html(self.last)
                    except Exception:mb.showinfo(_tr('完成', 'Finished'),f"{_tr('次のファイルをブラウザで開いてください。\n', 'Open this file in your browser:\n')}{self.last}",parent=self.app.root)
                else:self.status.set(msg[1]);mb.showinfo(_tr('アルバム作成', 'Create album'),msg[1],parent=self.app.root)
                return
        except queue.Empty:self.w.after(100,self.poll)
    def cancel_export(self):
        if self.busy:self.event.set();self.status.set(_tr('中止処理中…', 'Cancelling…'))
