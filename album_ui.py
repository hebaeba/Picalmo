"""Independent album editor window."""
from language import translate as _tr
import shortcuts,studio,album_grid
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
        self.create_button = ttk.Button(footer, text=_tr('アルバムを作成', 'Create album'), command=self.export,style='Accent.TButton')
        self.create_button.grid(row=1, column=2, sticky='e')
        self.buttons.append(self.create_button)
        self.progress = ttk.Progressbar(footer, length=128)
        self.progress.grid(row=1, column=1, sticky='e', padx=6)
        self.cancel = ttk.Button(footer, text=_tr('中止', 'Cancel'), command=self.cancel_export, state='disabled')
        self.cancel.grid(row=1, column=0, sticky='e')
        self.progress.grid_remove()
        self.cancel.grid_remove()
        ttk.Label(footer,textvariable=self.status,width=45).grid(row=1,column=0,sticky='w')
        self.format_label=ttk.Label(footer,text='HTML  ＋  PDF',foreground='#17634e')
        self.format_label.grid(row=1,column=1,padx=15)
        bar=ttk.Frame(self.w,padding=(8,6));bar.pack(fill='x')
        self.keys={'Ctrl+N':self.new,'Ctrl+O':self.open,'Ctrl+S':self.save,'Ctrl+P':self.print_album,'Insert':self.add,'Ctrl+E':self.export}
        self.buttons.append(studio.menu(bar,_tr('ファイル','File'),[
            (_tr('新規','New'),self.new,'Ctrl+N'),(_tr('編集ファイルを開く','Open project'),self.open,'Ctrl+O'),
            (_tr('編集内容を保存 (.psa)','Save project (.psa)'),self.save,'Ctrl+S'),
            (_tr('印刷','Print'),self.print_album,'Ctrl+P'),(_tr('アルバムを作成','Create album'),self.export,'Ctrl+E')]))
        self.buttons.append(studio.menu(bar,_tr('編集','Edit'),[
            (_tr('素材を追加','Add media'),self.add,'Insert'),(_tr('リストから除外','Remove from list'),self.delete,'Delete'),None,
            (_tr('選択写真を画像編集で開く','Edit selected photos'),lambda:app.send_to('album','editor',True)),
            (_tr('選択写真をスライドショウに追加','Send selection to slideshow'),lambda:app.send_to('album','slide',True)),
            (_tr('全写真をスライドショウに追加','Send all photos to slideshow'),lambda:app.send_to('album','slide'))]))
        import album_tools
        album_tools.install(self,bar)
        self.buttons.append(studio.menu(bar,_tr('表示','View'),[
            (_tr('タイル表示','Tiles'),lambda:self.tiles.switch(True)),(_tr('一覧表示','List'),lambda:self.tiles.switch(False)),
            (_tr('設定欄の表示・非表示','Toggle sidebar'),lambda:studio.toggle(host,reveal))]))
        app.add_help(bar,parent,'Album.html',shortcuts.ALBUM)
        finish = ttk.Button(bar,text=_tr('作業終了', 'Finish'),command=self.finish)
        finish.pack(side='right',padx=4)
        self.buttons.append(finish)
        save=ttk.Button(bar,text=_tr('編集を保存','Save project'),command=self.save)
        save.pack(side='right',padx=5)
        self.buttons.append(save)
        pane=ttk.Frame(self.w)
        pane.pack(fill='both',expand=True)
        left=ttk.Frame(pane)
        left.pack(side='left',fill='both',expand=True)
        host=ttk.Frame(pane,width=309,style='Paper.TFrame')
        host.pack_propagate(False)
        def reveal():host.pack(side='right',fill='y',before=left)
        reveal()
        right=self.right=studio.scroll_panel(host)
        controls=ttk.Frame(left,padding=(8,6))
        controls.pack(fill='x')
        btn(controls,_tr('＋ 素材を追加','＋ Add media'),self.add).configure(style='Accent.TButton')
        self.layout_button=btn(controls,'',lambda:self.tiles.switch(not self.tiles.active))
        c=ttk.Combobox(controls,textvariable=self.sort,values=A.SORTS,width=13,state='readonly')
        c.pack(side='left',padx=4)
        c.bind('<<ComboboxSelected>>',self.resort)
        self.order=btn(controls,'',lambda:self.choose_order(not self.desc.get()))
        moves=ttk.Frame(controls)
        def fit_moves(event):
            wide=event.width>=sum(w.winfo_reqwidth()+8 for w in controls.winfo_children())+20
            side='right' if wide else 'bottom'
            if moves.pack_info()['side']!=side:
                moves.pack(side=side,before=controls.winfo_children()[0],anchor='e',pady=0 if wide else 3)
        controls.bind('<Configure>',fit_moves)
        moves.pack(side='right')
        self.move_buttons=[]
        for label,cb in [(_tr('先頭', 'First'),lambda:self.move('first')),('↑',lambda:self.move(-1)),('↓',lambda:self.move(1)),(_tr('末尾', 'Last'),lambda:self.move('last')),(_tr('リストから除外', 'Remove from list'),self.delete)]:
            self.move_buttons.append(btn(moves,label,cb))
        ttk.Style(self.w).configure('Album.Treeview',rowheight=98)
        self.tree=ttk.Treeview(left,columns=('kind','modified','captured'),show='tree headings',height=4,selectmode='extended',style='Album.Treeview')
        for k,t,width in [('#0',_tr('素材の縮小画像', 'Thumbnail'),160),('kind',_tr('種類', 'Type'),55),('modified',_tr('保存（更新）日時', 'Modified'),140),('captured',_tr('撮影日時', 'Date taken'),140)]:self.tree.heading(k,text=t);self.tree.column(k,width=width,minwidth=45,stretch=(k=='#0'))
        sc=ttk.Scrollbar(left,command=self.tree.yview);self.tree.configure(yscrollcommand=lambda a,b:sc.set(a,b) if not self.tiles.active else None);sc.pack(side='right',fill='y');self.tree.pack(fill='both',expand=True)
        self.tiles=album_grid.Tiles(self,left,sc)
        self.start_panel=ws.prompt(left,_tr('アルバムに素材を追加', 'Add media to your album'),_tr('写真・画像・動画を選んでください。', 'Choose photos, images, or videos.'),_tr('素材を追加', 'Add media'),self.add)
        if DND_FILES:
            for widget in [self.tiles.c,self.start_panel,*self.start_panel.winfo_children()]:
                if hasattr(widget,'drop_target_register'):
                    widget.drop_target_register(DND_FILES)
                    widget.dnd_bind('<<Drop>>',lambda e:self.add_paths(self.w.tk.splitlist(e.data)))
        self.tree.bind('<<TreeviewSelect>>',self.preview);self.tree.bind('<ButtonPress-1>',self.press);self.tree.bind('<ButtonRelease-1>',self.release)
        self.tree.bind('<B1-Motion>',lambda e:'break' if self.drag else None)
        if DND_FILES and hasattr(self.tree,'drop_target_register'):
            self.tree.drop_target_register(DND_FILES);self.tree.dnd_bind('<<Drop>>',lambda e:self.add_paths(self.w.tk.splitlist(e.data)))
        studio.heading(right,_tr('選択した写真','Selected photo'))
        frame=tk.Frame(right,height=155,bg=ws.STAGE)
        frame.pack(fill='x');frame.pack_propagate(False)
        self.preview_label=tk.Label(frame,bg=ws.STAGE,fg='white',text=_tr('素材を選択してください。','Select an item.'))
        self.preview_label.pack(fill='both',expand=True)
        self.info=ttk.Label(right,wraplength=265,style='Paper.TLabel')
        self.info.pack(anchor='w',pady=6)
        self.note_item=None
        ttk.Label(right,text=_tr('写真の説明','Photo description'),style='PanelTitle.TLabel').pack(anchor='w')
        self.note=tk.Text(right,wrap='char',width=12,height=3,font='TkDefaultFont',padx=6,pady=5,undo=True,
                          relief='solid',bd=1,highlightcolor='#268162',highlightthickness=1)
        def edit_description(event):
            if self.busy or len(self.tree.selection())!=1:return
            if not host.winfo_manager():reveal()
            self.preview()
            self.right.viewport.yview_moveto(0)
            self.note.focus_set()
            self.note.mark_set('insert','end-1c')
            return 'break'
        for target in (self.tree,self.tiles.c):
            target.bind('<Return>',edit_description)
        self.note.pack(fill='x',pady=5)
        self.note.bind('<<Modified>>',self.note_changed)
        turns = ttk.Frame(right)
        turns.pack(fill='x', pady=4)
        btn(turns,_tr('左へ90°', '90° left'),lambda:self.rotate(-90))
        btn(turns,_tr('右へ90°', '90° right'),lambda:self.rotate(90))
        btn(turns, _tr('左右反転', 'Flip H'), lambda: self.rotate(0, mirror=True))
        def replace():
            try:album_tools.replace_photo(self)
            except Exception as e:mb.showerror('Picalmo',str(e),parent=self.w)
        b=ttk.Button(right,text=_tr('写真の差し換え','Replace photo'),command=replace)
        b.pack(fill='x',pady=2);self.buttons.append(b)
        studio.rule(right)
        studio.heading(right,_tr('アルバム設定','Album settings'))
        self.details=ttk.Label(right,style='Paper.TLabel',wraplength=254)
        self.details.pack(anchor='w',pady=3)
        b=ttk.Button(right,text=_tr('設定を変更','Change settings'),command=self.settings)
        b.pack(fill='x',pady=4);self.buttons.append(b)
        self.sync()

    def settings(self):
        from album_tools import popup
        w,f=popup(self,_tr('アルバム設定','Album settings'))
        title,x,y=[tk.StringVar(w,v.get()) for v in (self.title,self.tw,self.th)]
        for label,v in [(_tr('題名','Title'),title),(_tr('縮小枠の横幅 (px)','Thumbnail width (px)'),x),(_tr('高さ (px)','Height (px)'),y)]:
            ttk.Label(f,text=label).pack(anchor='w')
            ttk.Entry(f,textvariable=v,width=32).pack(pady=5)
        def ok():
            try:
                a,b=int(x.get()),int(y.get())
                if not title.get().strip() or not 80<=a<=600 or not 80<=b<=600:raise ValueError
            except ValueError:
                return mb.showerror('Picalmo',_tr('題名を入力し、縮小枠は80～600pxにしてください。','Enter a title and dimensions of 80–600 px.'),parent=w)
            self.title.set(title.get().strip());self.tw.set(a);self.th.set(b)
            self.pull();self.summary();w.destroy()
        ttk.Button(f,text=_tr('決定','Apply'),style='Accent.TButton',command=ok).pack(side='right')
        ttk.Button(f,text=_tr('閉じる','Close'),command=w.destroy).pack(side='right')

    def summary(self):
        cover=any(i.get('cover') for i in self.p['items'])
        self.details.configure(text=self.title.get()+'\n'+self.tw.get()+' × '+self.th.get()+' px   ·   '+
             (_tr('表紙あり','Cover') if cover else _tr('表紙なし','No cover'))+'   ·   '+
             (_tr('圧縮あり','Compressed') if self.p.get('compression') else _tr('圧縮なし','Original')))
        self.order.configure(text=_tr('降順','Newest') if self.desc.get() else _tr('昇順','Oldest'),
                             state='disabled' if self.sort.get()==A.SORTS[0] else 'normal')

    def note_changed(self,*_):
        if self.note.edit_modified():
            if self.note_item is not None:
                value=self.note.get('1.0','end-1c')
                if value:self.note_item['description']=value
                else:self.note_item.pop('description',None)
                self.tiles.queue()
            self.note.edit_modified(False)

    def show_note(self,item):
        self.note_changed()
        if item is self.note_item and item is not None:return
        self.note_item=item
        self.note.configure(state='normal')
        self.note.delete('1.0','end')
        if item:self.note.insert('1.0',item.get('description',''))
        self.note.edit_reset();self.note.edit_modified(False)
        if not item or self.busy:self.note.configure(state='disabled')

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
        self.note_changed()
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
    def finish(self):
        if self.new():
            self.app.return_after_finish(self.w)

    def new(self):
        if self.confirm():
            self.p=A.default_album()
            self.saved=copy.deepcopy(self.p)
            self.file=self.last=self.image=self.drag=None
            self.progress.configure(value=0)
            self.sync()
            return True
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
        from album_tools import mark_compression
        mark_compression(self)
        self.tiles.anchor=None
        self.tiles.cache.clear()
        self.tree.delete(*self.tree.get_children());self.view=A.ordered(self.p)
        current = {}
        for n,i in enumerate(self.view):
            angle = i.get('rotation',0)
            mirror = i.get('mirror', False)
            key = (i['path'], i.get('modified'), angle, mirror)
            image = current.get(key) or self.thumbnails.get(key)
            if image is None:
                try:
                    pil = A.thumbnail(i['path'],i['kind'],(128,92),angle,mirror)
                    image = ImageTk.PhotoImage(pil,master=self.w)
                except (OSError, RuntimeError, ValueError):
                    image = None
            if image is not None:
                current[key] = image
            self.tree.insert('','end',iid=str(n),image=image or '',
                             text=(_tr('表紙','Cover') if i.get('cover') else '') if image else _tr('表示できません', 'Unavailable'),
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
        if select is not None and str(select) in self.tree.get_children():self.tree.selection_set(str(select));self.tiles.see(select)
        else:self.preview_label.configure(image='',text=_tr('素材を選択してください。', 'Select an item.'));self.info.configure(text='')
        self.preview()
    def update_selection_buttons(self):
        for button in self.move_buttons:
            button.configure(state='normal' if self.tree.selection() and not self.busy else 'disabled')

    def preview(self,*_):
        self.update_selection_buttons()
        sel=self.tree.selection()
        self.tiles.queue()
        self.show_note(self.view[int(sel[0])] if len(sel)==1 else None)
        if not self.busy:
            self.status.set(f"{len(self.view)}"+_tr(' 点中 ',' items · ')+str(len(sel))+_tr(' 点を選択',' selected'))
        if not sel:
            self.info.configure(text='')
            self.preview_label.configure(image='',text=_tr('素材を選択してください。','Select an item.'))
            return
        i=self.view[int(sel[0])]
        try:self.image=ImageTk.PhotoImage(A.thumbnail(i['path'],i['kind'],(263,151),i.get('rotation',0),i.get('mirror',False)),master=self.w);self.preview_label.configure(image=self.image,text='')
        except Exception:self.preview_label.configure(image='',text=_tr('縮小表示できません。', 'Preview unavailable.'))
        self.info.configure(text=i.get('name',Path(i['path']).name)+_tr('\n撮影：', '\nTaken: ')+(i.get('captured') or _tr('不明', 'Unknown'))+_tr('\n保存（更新）：', '\nModified: ')+i.get('modified',''))
    def rotate(self, degrees, mirror=False):
        if not self.guard():
            return
        selected = self.tree.selection()
        photos = [self.view[int(row)] for row in selected if self.view[int(row)]['kind']=='image']
        if not photos:
            self.status.set(_tr('写真を一覧から選んでください。', 'Select photos first.'))
            return
        for photo in photos:
            if mirror:
                photo['mirror'] = not photo.get('mirror', False)
            else:
                # Mirror is applied last, so reverse the stored turn for mirrored photos.
                turn = -degrees if photo.get('mirror') else degrees
                photo['rotation'] = (photo.get('rotation', 0) + turn) % 360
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
        self.format_label.grid_remove();self.progress.grid();self.cancel.grid();self.note.configure(state='disabled')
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
                self.format_label.grid();self.progress.grid_remove();self.cancel.grid_remove()
                self.note.configure(state='normal' if self.note_item else 'disabled')
                self.busy=False;self.cancel.configure(state='disabled')
                for b in self.buttons:b.configure(state='normal')
                self.summary();self.update_selection_buttons()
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
