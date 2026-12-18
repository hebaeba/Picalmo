"""Still-image editing tab for Picalmo."""
from workspace_style import confirm_images
from language import translate as _tr
from concurrent.futures import ThreadPoolExecutor
import tkinter as tk
from tkinter import colorchooser, filedialog as fd, messagebox as mb, ttk
from pathlib import Path
from window_positions import remember, position_at, editor_anchor
from output_controls import help_on_hover

from PIL import Image, ImageTk
import engine
from region_tools import MosaicWindow
from retouch import Brush
import image_ops as ops
import workspace_style as ws
import shortcuts
import photo_tools
import photo_print
import image_clipboard
from subject_cutout import SubjectWindow
from duplicate_photos import open_duplicates
from size_slider import SizeSlider
from region_ops import selection, transform_area
from font_picker import FontPicker
from region_tools import WorkArea, JoinWindow, SplitWindow, CurlWindow, PaintWindow, CopyWindow


def btn(parent, label, command):
    button = ttk.Button(parent,text=label,command=command)
    button.pack(side='left',padx=2,pady=2)
    return button


def dialog(parent,title):
    window = tk.Toplevel(parent)
    window.title(title)
    window.transient(parent)
    window.grab_set()
    return remember(window,title,anchor=editor_anchor(parent))


def swatch(parent,label,initial):
    variable = tk.StringVar(parent,initial)
    def choose():
        value = colorchooser.askcolor(variable.get(),parent=parent.winfo_toplevel(),title=label)[1]
        if value:
            variable.set(value)
            button.configure(bg=value)
    ttk.Label(parent,text=label).pack(side='left')
    button = tk.Button(parent,width=3,bg=initial,command=choose)
    button.pack(side='left',padx=3)
    return variable


class ImageEditor:
    def __init__(self,app,page,toolbar_host=None):
        self.app = app
        self.root = app.root
        self.page = page
        self.batch_panel = None
        self.batch_actions = {}
        self.single_panel = ttk.Frame(page)
        self.single_panel.pack(fill='both',expand=True)
        page = self.single_panel
        self.image = self.clip = self.preview = None
        self.wheel_percent = 100
        self.wheel_center = (.5,.5)
        self.resize_origin = None
        self.redo_action = None
        self.finished = None
        self.original = None
        self.previous = None
        self.path = None
        self.dirty = False
        self.busy = False
        self.mode = None
        self.start = None
        self.placement = None
        self.stamp = None
        self.drag_action = None
        self.notice_job = None
        self.crop_box = None
        self.fonts = None
        self.tool_options = {}
        self.hint = tk.StringVar(page,value=_tr('画像を開いて編集を始めてください。', 'Open an image to start editing.'))
        self.info = tk.StringVar(page)
        self.toolbar = bar = ttk.Frame(toolbar_host if toolbar_host is not None else page,padding=(6,3))
        if toolbar_host is None:
            bar.pack(fill='x')
        else:
            self.single_panel.bind('<Map>',lambda event:bar.pack(fill='x'))
            self.single_panel.bind('<Unmap>',lambda event:bar.pack_forget())
        self.menu_commands = {}
        self.group_buttons = {}
        from canvas_tools import RedEye,canvas_dialog
        actions_by_name = {
            _tr('赤目補正','Red-eye correction'):lambda:self.launch_region(lambda:RedEye(self)),
            _tr('キャンバスサイズ変更','Canvas size'):lambda:self.launch_region(lambda:canvas_dialog(self)),
            _tr('アルバムに追加','Add to album'):lambda:app.send_to('editor','album'),
            _tr('スライドショウに追加','Add to slideshow'):lambda:app.send_to('editor','slide'),
            _tr('不要物の消去','Remove object'):lambda:self.launch_region(lambda:Brush(self)),
            _tr('複製ブラシ','Clone brush'):lambda:self.launch_region(lambda:Brush(self,True)),
            _tr('モザイク','Mosaic'):lambda:self.launch_region(lambda:MosaicWindow(self)),
            _tr('新規作成', 'New image'):self.new_image, _tr('画像タブを閉じる', 'Close image tab'):lambda:app.documents.close(self),
            _tr('画像を開く', 'Open image'):self.open, _tr('名前を付けて保存', 'Save as'):self.save, _tr('印刷', 'Print'):self.print_photo,
            _tr('同一画像の抽出', 'Find matching images'):lambda:open_duplicates(self),
            _tr('コピー', 'Copy'):self.copy_whole, _tr('領域コピー', 'Copy selection'):lambda:self.launch_region(lambda:CopyWindow(self)),
            _tr('貼り付け', 'Paste'):self.paste_clip, _tr('切り抜き', 'Crop'):self.crop_mode,
            _tr('被写体切り抜き', 'Cut out subject'):lambda:self.launch_region(lambda:SubjectWindow(self)),
            _tr('サイズ変更', 'Resize'):self.size_dialog, _tr('一括サイズ変更', 'Batch resize'):self.batch_dialog,
            _tr('回転・反転', 'Rotate and flip'):self.transform_dialog,
            _tr('台形補正', 'Perspective correction'):lambda:self.launch_region(lambda:photo_tools.PerspectiveWindow(self)),
            _tr('線を引いて傾き補正', 'Straighten with a line'):lambda:self.launch_region(lambda:photo_tools.StraightenWindow(self)),
            _tr('ページカール', 'Page curl'):lambda:self.launch_region(lambda:CurlWindow(self)),
            _tr('画像合成', 'Join images'):lambda:self.launch_region(self.join_dialog),
            _tr('画像分割', 'Split image'):lambda:self.launch_region(lambda:SplitWindow(self)),
            _tr('明度・画質', 'Brightness and quality'):self.adjust_dialog,_tr('修復', 'Retouch'):lambda:self.launch_region(lambda:photo_tools.RepairWindow(self)),
            _tr('塗りつぶし・消しゴム', 'Fill and erase'):lambda:self.launch_region(lambda:PaintWindow(self)),
            _tr('文字', 'Text'):lambda:self.mark_dialog('text'),_tr('図形', 'Shapes'):lambda:self.mark_dialog('shape'),
            _tr('説明書', 'Manual'):lambda:app.manual('ImageEditing.html'),_tr('ショートカットキー', 'Keyboard shortcuts'):self.shortcut_list,
        }
        for letter,(group,names) in shortcuts.GROUPS.items():
            label=group
            button=ttk.Menubutton(bar,text=label,width=0,style='Flat.TMenubutton')
            button.pack(side='left',padx=1)
            help_on_hover(button,_tr('・', ' · ').join(names)+f'（Alt+{letter}）')
            menu=tk.Menu(button,tearoff=False)
            button.configure(menu=menu)
            self.group_buttons['Alt+'+letter]=(button,menu)
            for name in names:
                key=shortcuts.IMAGE[name]
                menu.add_command(label=name,accelerator=f'({key})',command=actions_by_name[name])
                self.menu_commands[key]=(menu,menu.index('end'))
        actions=ttk.Frame(bar)
        actions.pack(side='right')
        self.undo_button = self.action_button(actions,_tr('取り消す', 'Undo'),self.undo)
        help_on_hover(self.undo_button,_tr('直前の編集を1回取り消します。', 'Undo the last edit.'))
        self.redo_button = self.action_button(actions,_tr('やり直す', 'Redo'),self.redo)
        help_on_hover(self.redo_button,_tr('取り消した編集をもう一度適用します。', 'Reapply an edit you undid.'))
        self.original_button = self.action_button(actions,_tr('元に戻る', 'Revert to original'),self.restore_original)
        help_on_hover(self.original_button,_tr('開いた時の画像に戻します。この操作も取り消せます。', 'Restore the image as opened. This can be undone.'))
        self.finish_button = self.action_button(actions,_tr('作業終了', 'Finish'),self.finish_work)
        help_on_hover(self.finish_button,_tr('画像編集を初期状態に戻します。直後は取り消すで復元できます。', 'Finish editing and reset the workspace. Undo restores your last session.'))
        size_bar = ttk.Frame(page)

        self.palette=tk.Toplevel(page)
        self.palette.withdraw()
        self.palette.transient(self.root)
        self.palette.resizable(False,False)
        self.palette_kind=None
        self.wheel_hidden=False
        self.palette.protocol('WM_DELETE_WINDOW',self.close_palette)
        footer=ttk.Frame(self.palette,padding=4)
        self.footer=footer
        self.wheel_row=ttk.Frame(self.palette,padding=4)
        self.wheel_label=ttk.Label(self.wheel_row)
        self.wheel_label.pack(side='left',padx=3)
        self.resize_ok=btn(self.wheel_row,_tr('サイズを確定', 'Apply size'),self.confirm_wheel)
        self.resize_back=btn(self.wheel_row,_tr('元のサイズに戻す', 'Restore size'),self.restore_size)
        self.crop_controls = ttk.Frame(footer)
        self.crop_shape = tk.StringVar(page,_tr('四角', 'Rectangle'))
        self.crop_points = []
        ttk.Label(self.crop_controls,text=_tr('切り抜きの形', 'Crop shape')).pack(side='left')
        shapes = (_tr('四角', 'Rectangle'),_tr('正方形', 'Square'),_tr('円・楕円', 'Ellipse'),_tr('正円', 'Circle'),_tr('自由選択', 'Freehand'))
        combo = ttk.Combobox(self.crop_controls,textvariable=self.crop_shape,values=shapes,width=10,state='readonly')
        combo.pack(side='left',padx=2)
        combo.bind('<<ComboboxSelected>>',self.clear_crop_box)
        self.shelf = ttk.Label(self.crop_controls,text=_tr('切り抜き片', 'Cropped area'),anchor='center',relief='groove',padding=3)
        self.shelf.pack(side='left',padx=4)
        self.shelf.bind('<ButtonPress-1>',self.begin_paste)
        self.shelf.bind('<B1-Motion>',self.paste_motion)
        self.shelf.bind('<ButtonRelease-1>',self.end_paste)
        self.crop_button = btn(self.crop_controls,_tr('選択範囲で切り抜く', 'Crop to selection'),self.crop_document)
        self.clip_button = btn(self.crop_controls,_tr('切り抜き片を保存', 'Save cropped area'),self.save_clip)
        self.apply_button = btn(footer,_tr('配置を確定', 'Apply placement'),self.finish_placement)
        btn(footer,_tr('ツールを閉じる', 'Close tool'),self.end_tool)
        size_bar.pack(side='bottom',fill='x',padx=6,pady=6)
        self.notice = ttk.Label(size_bar,textvariable=self.hint,anchor='w')
        self.notice.pack(side='left',fill='x',expand=True)
        self.hint.trace_add('write',self.notice_changed)
        work=ttk.Frame(page,padding=(0,0,0,6))
        work.pack(fill='both',expand=True)
        self.canvas = tk.Canvas(work,bg=ws.STAGE,highlightthickness=0)
        self.canvas.pack(side='left',fill='both',expand=True)
        import studio
        side=ttk.Frame(work,style='Paper.TFrame',width=282)
        def reveal():side.pack(side='right',fill='y',before=self.canvas)
        reveal()
        side.pack_propagate(False)
        self.metadata=tk.StringVar(page)
        studio.editor(self,side,size_bar)
        ttk.Button(actions,text='◧',width=2,command=lambda:studio.toggle(side,reveal)).pack(side='left',before=self.undo_button,padx=3)
        self.start_panel=ws.prompt(self.canvas,_tr('画像を開いて編集', 'Open an image to edit'),_tr('編集したい写真や画像を選んでください。', 'Select the photo or image you want to edit.'),_tr('画像を開く', 'Open image'),self.open)
        for sequence in ('<MouseWheel>','<Button-4>','<Button-5>'):
            self.canvas.bind(sequence,self.wheel_resize)
        self.root._image_dialog_anchor=self.canvas
        self.canvas.bind('<Map>',lambda e:self.sync_palette())
        self.canvas.bind('<Unmap>',lambda e:self.hide_palette())
        self.canvas.bind('<Configure>',lambda e:self.display())
        self.palette_keys=shortcuts.label_buttons(self.palette,shortcuts.IMAGE)
        if hasattr(app,'dispatch_key'):
            shortcuts.bind_keys(self.palette,app.dispatch_key)
        self.canvas.bind('<ButtonPress-1>',self.press)
        self.canvas.bind('<B1-Motion>',self.motion)
        self.canvas.bind('<ButtonRelease-1>',self.release)
        self.display()

    def hide_palette(self):
        self.palette.withdraw()
        self.palette_kind=None

    def close_palette(self):
        if self.mode:
            self.end_tool()
        else:
            self.wheel_hidden=True
            self.hide_palette()
        self.canvas.focus_set()

    def sync_palette(self):
        if self.batch_panel is not None or not self.canvas.winfo_ismapped():
            self.hide_palette()
            return
        pending=self.image is not None and self.wheel_percent!=100
        wheel=self.image is not None and (pending or self.resize_origin is not None)
        kind=self.mode or ('wheel' if wheel and not self.wheel_hidden else None)
        if kind is None:
            self.hide_palette()
            return
        if self.mode:
            self.footer.pack(fill='x')
            self.wheel_row.pack_forget()
        else:
            self.footer.pack_forget()
            self.wheel_row.pack(fill='x')
            self.resize_ok.configure(state='normal' if pending else 'disabled')
            w,h=self.wheel_size()
            self.wheel_label.configure(text=f'{w} × {h} px')
        if kind!=self.palette_kind:
            self.palette_kind=kind
            titles={'crop':_tr('切り抜き', 'Crop'),'text':_tr('文字の配置', 'Position text'),'shape':_tr('図形の配置', 'Position shape'),'paste':_tr('貼り付けの配置', 'Position pasted image'),'wheel':_tr('ホイールでサイズ変更', 'Resize with wheel')}
            self.palette.title(titles[kind])
            position_at(self.palette,self.canvas)
            self.palette.deiconify()
            self.palette.lift()

    def notice_changed(self,*_):
        if self.notice_job:
            self.page.after_cancel(self.notice_job)
            self.notice_job = None
        if self.hint.get() and self.mode is None:
            self.notice_job = self.page.after(3200,lambda:self.hint.set(''))

    def end_tool(self):
        self.reset_tool()
        self.hint.set('')
        self.display()

    def wheel_size(self):
        if self.wheel_percent == 100:
            return self.image.size
        return ops.target_size(self.image.size,'%',self.wheel_percent,0,True)

    def wheel_resize(self,event):
        if self.image is None or self.batch_panel is not None or self.start or self.drag_action:
            return
        number = getattr(event,'num',None)
        delta = 1 if number==4 else -1 if number==5 else event.delta
        if not delta:
            return
        steps = (1 if delta>0 else -1)*max(1,abs(delta)//120)
        percent = max(10,min(400,self.wheel_percent+steps))
        if percent == self.wheel_percent:
            return 'break'
        try:
            ops.target_size(self.image.size,'%',percent,0,True)
        except ValueError as exc:
            self.hint.set(str(exc))
            return 'break'
        # Keep the point under the pointer stationary when the view overflows.
        x,y,w,h = self.rect
        cw,ch = self.canvas.winfo_width(),self.canvas.winfo_height()
        factor = percent/self.wheel_percent
        self.wheel_center = ((event.x-x+(cw/2-event.x)/factor)/w,
                             (event.y-y+(ch/2-event.y)/factor)/h)
        self.wheel_hidden=False
        self.wheel_percent = percent
        self.display()
        return 'break'

    def confirm_wheel(self):
        if self.image is None or self.wheel_percent==100 or self.mode is not None:
            return
        target = self.wheel_size()
        if target == self.image.size:
            self.wheel_percent = 100
            self.display()
            return
        origin = self.resize_origin or self.image.size
        self.commit(self.image.resize(target,Image.Resampling.LANCZOS))
        self.resize_origin = origin
        self.wheel_percent = 100
        self.display()

    def restore_size(self):
        if self.resize_origin and self.image.size!=self.resize_origin:
            if self.mode is not None:
                return
            image = self.image.resize(self.resize_origin,Image.Resampling.LANCZOS)
            self.commit(image)
        self.resize_origin = None
        self.wheel_percent = 100
        self.wheel_center = (.5,.5)
        self.display()

    def display(self):
        if self.batch_panel is not None:
            return
        if hasattr(self.app, "documents"):
            self.app.documents.refresh_title(self)
        self.canvas.delete('all')
        if hasattr(self.app,'documents'):self.app.documents.strip.queue()
        placing = self.mode in ('text','shape','paste')
        for name,key in shortcuts.IMAGE.items():
            if key not in self.menu_commands:
                continue
            if name in (_tr('新規作成', 'New image'), _tr('画像タブを閉じる', 'Close image tab'), _tr('説明書', 'Manual'),_tr('ショートカットキー', 'Keyboard shortcuts')):
                available=True
            elif name in (_tr('画像を開く', 'Open image'),_tr('一括サイズ変更', 'Batch resize'),_tr('印刷', 'Print'),_tr('同一画像の抽出', 'Find matching images')):
                available=not placing
            else:
                available=self.image is not None and not placing
            menu,index=self.menu_commands[key]
            state='normal' if available else 'disabled'
            if key in self.link_buttons:self.link_buttons[key].configure(state=state)
            if key=='Ctrl+Shift+S':self.save_primary.configure(state=state)
            if menu.entrycget(index,'state')!=state:
                menu.entryconfigure(index,state=state)
        self.redo_button.configure(state='normal' if self.redo_action else 'disabled')
        self.undo_button.configure(state='normal' if placing or self.previous is not None or self.finished is not None else 'disabled')
        self.original_button.configure(state='normal' if self.original is not None and self.image is not self.original and not placing else 'disabled')
        self.update_finish_button()
        self.crop_button.configure(state='normal' if self.crop_box else 'disabled')
        self.clip_button.configure(state='normal' if self.clip is not None else 'disabled')
        if placing:
            self.crop_controls.pack_forget()
            self.apply_button.pack(side='left',padx=2)
            self.apply_button.configure(state='normal' if self.placement else 'disabled')
        else:
            self.apply_button.pack_forget()
            self.crop_controls.pack(side='left')
        self.sync_palette()
        self.zoom.set(self.wheel_percent)
        if self.image is None:
            self.info.set('')
            self.metadata.set(_tr('ファイル名\u3000—\n\n横幅\u3000— px\n高さ\u3000— px', 'Filename —\n\nWidth — px\nHeight — px'))
            self.start_panel.place(relx=.5,rely=.5,anchor='center')
            return
        self.start_panel.place_forget()
        self.metadata.set(f"{(self.path.name if self.path else _tr('編集中の画像', 'Image being edited'))}{_tr('\n\n横幅\u3000', '\n\nWidth ')}{self.image.width:,}{_tr(' px\n高さ\u3000', ' px\nHeight ')}{self.image.height:,}{_tr(' px\n\n表示倍率\u3000', ' px\n\nScale ')}{self.wheel_percent}%")
        cw,ch = max(1,self.canvas.winfo_width()),max(1,self.canvas.winfo_height())
        scale = min(1,cw/self.image.width,ch/self.image.height)*self.wheel_percent/100
        w,h = max(1,round(self.image.width*scale)),max(1,round(self.image.height*scale))
        def offset(view,length,center):
            if length<=view:
                return (view-length)//2
            return max(view-length,min(0,round(view/2-center*length)))
        x = offset(cw,w,self.wheel_center[0])
        y = offset(ch,h,self.wheel_center[1])
        self.rect = x,y,w,h
        # Rasterize only the visible part, keeping editing coordinates in original pixels.
        dx,dy = max(0,x),max(0,y)
        right,bottom = min(cw,x+w),min(ch,y+h)
        sx,sy = self.image.width/w,self.image.height/h
        box = ((dx-x)*sx,(dy-y)*sy,min(self.image.width,(right-x)*sx),
               min(self.image.height,(bottom-y)*sy))
        w,h = right-dx,bottom-dy
        resized = self.image.resize((w,h),Image.Resampling.BILINEAR,box=box)
        # A small tiled checkerboard distinguishes transparent pixels from white.
        tile = Image.new('RGB',(16,16),'#eeeeee')
        tile.paste('#c9cdd0',(0,0,8,8))
        tile.paste('#c9cdd0',(8,8,16,16))
        background = Image.new('RGB',(w,h))
        stripe = Image.new('RGB',(w,16))
        for x in range(0,w,16):
            stripe.paste(tile,(x,0))
        for y in range(0,h,16):
            background.paste(stripe,(0,y))
        background.paste(resized,(0,0),resized.getchannel('A'))
        self.preview = ImageTk.PhotoImage(background,master=self.page)
        self.canvas.create_image(dx,dy,image=self.preview,anchor='nw')
        if self.placement:
            self.show_placement()
        if self.crop_box:
            self.outline(self.crop_box)
        name = self.path.name if self.path else ''
        target_w,target_h = self.wheel_size()
        pending = f"\u3000{self.wheel_percent}{_tr('%（未確定）', '% (pending)')}" if self.wheel_percent!=100 else ''
        self.info.set(f'{name}　{target_w} × {target_h} px'+pending+(_tr('\u3000未保存', ' · Unsaved') if self.dirty else ''))

    def confirm(self):
        if not (self.dirty or self.placement or self.wheel_percent != 100):
            return True
        name = self.path.name if self.path else getattr(self,'document_name',_tr('無題','Untitled'))
        prompt = _tr(f'「{name}」の未保存の変更を破棄しますか？',f'Discard unsaved changes to {name}?')
        return mb.askyesno(_tr('画像編集','Image Editor'),prompt,parent=self.root)

    def open(self):
        if self.batch_panel is not None:
            return self.batch_actions['open']()
        if self.mode in ('shape','text','paste'):
            return
        files = fd.askopenfilenames(parent=self.root,title=_tr('編集する画像', 'Choose images to edit'),filetypes=[
            (_tr('画像', 'Image'),'*.jpg *.jpeg *.png *.bmp *.webp *.tif *.tiff *.gif'),(_tr('すべて', 'All files'),'*')])
        if not confirm_images(self.root,len(files)):return
        for file in files:
            try:
                with Image.open(file) as header:
                    if not self.app.documents.capacity(header.size):
                        break
                self.app.documents.show_image(ops.read_image(file), Path(file))
            except Exception as exc:
                self.error(f'{file}\n{exc}')

    def new_image(self):
        win = dialog(self.root,_tr('新規作成', 'New image'))
        box = ttk.Frame(win,padding=12)
        box.pack()
        width = tk.StringVar(win,'1080')
        height = tk.StringVar(win,'720')
        for row,(label,value) in enumerate(((_tr('横幅 (px)', 'Width (px)'),width),
                                             (_tr('高さ (px)', 'Height (px)'),height))):
            ttk.Label(box,text=label).grid(row=row,column=0,sticky='w')
            ttk.Entry(box,textvariable=value,width=12).grid(row=row,column=1)
        colors = ttk.Frame(box)
        colors.grid(row=2,columnspan=2,pady=5)
        color = swatch(colors,_tr('背景色', 'Background'),'#ffffff')
        transparent = tk.BooleanVar(win,False)
        ttk.Checkbutton(box,text=_tr('透明な背景', 'Transparent background'),variable=transparent).grid(row=3,columnspan=2)
        def create():
            try:
                size = int(width.get()), int(height.get())
                if min(size) <= 0:
                    raise ValueError
            except ValueError:
                mb.showwarning(win.title(),_tr('横幅と高さは正の整数で指定してください。','Enter a positive whole number for each dimension.'),parent=win)
                return
            if not self.app.documents.capacity(size):
                return
            try:
                image = Image.new('RGBA',size,(0,0,0,0) if transparent.get() else color.get())
            except (ValueError, OverflowError, MemoryError) as exc:
                return self.error(exc)
            win.destroy()
            self.app.documents.show_image(image)
        ttk.Button(box,text=_tr('作成', 'Create'),command=create).grid(row=4,columnspan=2,pady=5)
        win.bind('<Return>',lambda event:create())

    def error(self,error):
        mb.showerror(_tr('画像編集', 'Image Editor'),str(error),parent=self.root)

    def reset_tool(self):
        self.crop_points = []
        self.mode = self.crop_box = self.start = None
        self.placement = self.stamp = self.drag_action = self.overlay_photo = None
        self.canvas.configure(cursor='')
        self.canvas.delete('guide')

    def commit(self,image):
        self.redo_action = None
        if self.image.size!=image.size:
            self.wheel_percent,self.wheel_center,self.resize_origin = 100,(.5,.5),None
        self.previous = (self.image,self.dirty)
        self.image,self.dirty = image,True
        self.reset_tool()
        self.hint.set(_tr('適用しました。「取り消す」で直前の状態に戻せます。', 'Applied. Undo to restore the previous state.'))
        self.display()

    @staticmethod
    def action_button(parent,label,command):
        button = ttk.Button(parent,text=label,command=command)
        button.pack(side='left',padx=3)
        return button

    def discard_finished(self):
        if self.finished and hasattr(self.app,"documents"):
            self.app.documents.discard_session(self)
        if self.finished and self.finished['batch_panel'] is not None:
            self.finished['batch_panel'].destroy()
        self.finished = None

    def update_finish_button(self):
        ready = self.image is not None or self.clip is not None or getattr(self.app,'return_pages',())
        self.finish_button.configure(state='normal' if ready else 'disabled')

    def finish_work(self):
        if hasattr(self.app,"documents"):
            if self.app.documents.finish(self):
                self.app.return_after_finish(self.app.image_page)
            return
        self.finish_current()

    def finish_current(self):
        if self.busy or self.finished is not None:
            return
        self.redo_action = None
        keys = ('image','original','path','dirty','previous','clip','mode','placement','stamp',
                'crop_box','crop_points','tool_options','batch_panel','batch_actions','wheel_percent','wheel_center','resize_origin')
        self.finished = {key:getattr(self,key) for key in keys}
        self.finished['hint'] = self.hint.get()
        if self.batch_panel is not None:
            self.batch_panel.pack_forget()
            self.batch_panel = None
            self.batch_actions = {}
            self.single_panel.pack(fill='both',expand=True)
        self.wheel_percent,self.wheel_center,self.resize_origin = 100,(.5,.5),None
        self.image = self.original = self.path = self.previous = self.clip = self.preview = None
        self.dirty = False
        self.tool_options = {}
        self.shelf.configure(image='',text=_tr('切り抜き片', 'Cropped area'),cursor='')
        self.shelf.photo = None
        self.reset_tool()
        self.info.set('')
        self.hint.set(_tr('画像を開いて編集を始めてください。', 'Open an image to start editing.'))
        self.display()

    def restore_finished(self):
        state,self.finished = self.finished,None
        hint = state.pop('hint')
        for key,value in state.items():
            setattr(self,key,value)
        if self.clip is not None:
            self.set_clip(self.clip)
        self.canvas.configure(cursor='crosshair' if self.mode else '')
        self.hint.set(hint)
        if self.batch_panel is not None:
            self.single_panel.pack_forget()
            self.batch_panel.pack(fill='both',expand=True)
        if hasattr(self.app,"documents"):
            self.app.documents.restore(self)
        self.display()

    def undo(self):
        if self.finished is not None:
            self.restore_finished()
            self.redo_action = ('finish',None)
            if self.batch_panel is not None:
                self.batch_actions['redo_button'].configure(state='normal')
            self.display()
            return
        if self.batch_panel is not None:
            return self.batch_actions['undo']()
        if self.mode in ('text','shape','paste'):
            self.redo_action = ('placement',(self.mode,self.placement,self.stamp,self.tool_options.copy()))
            self.end_tool()
            return
        if self.previous and self.mode not in ('text','shape','paste'):
            self.redo_action = ('edit',(self.image,self.dirty,self.wheel_percent,self.wheel_center,self.resize_origin))
            if self.previous[0].size!=self.image.size:
                self.wheel_percent,self.wheel_center,self.resize_origin = 100,(.5,.5),None
            self.image,self.dirty = self.previous
            self.previous = None
            self.reset_tool()
            self.hint.set(_tr('直前の状態に戻しました。', 'Previous state restored.'))
            self.display()

    def redo(self):
        if not self.redo_action:
            return
        kind,data = self.redo_action
        self.redo_action = None
        if kind == 'finish':
            self.app.documents.finish(self)
        elif kind == 'rotation':
            self.batch_actions['restore_turns'](data)
            self.batch_actions['redo_button'].configure(state='disabled')
        elif kind == 'placement':
            self.reset_tool()
            self.mode,self.placement,self.stamp,self.tool_options = data
            self.canvas.configure(cursor='crosshair')
        else:
            self.previous = (self.image,self.dirty)
            self.reset_tool()
            self.image,self.dirty,self.wheel_percent,self.wheel_center,self.resize_origin = data
        self.display()

    def restore_original(self):
        if self.original is not None and self.image is not self.original:
            self.commit(self.original)
            self.wheel_percent,self.wheel_center,self.resize_origin = 100,(.5,.5),None
            self.display()

    def menu_key(self,key):
        if key in self.group_buttons:
            button,menu=self.group_buttons[key]
            menu.tk_popup(button.winfo_rootx(),button.winfo_rooty()+button.winfo_height(),0)
            return 'break'
        if key in self.menu_commands:
            menu,index=self.menu_commands[key]
            if menu.entrycget(index,'state')!='disabled':
                menu.invoke(index)
            return 'break'

    def copy_whole(self):
        try:
            self.copy_to(self.image,'clipboard')
            self.end_tool()
            self.copy_to(self.image.copy(),'app')
            self.hint.set(_tr('画像全体をクリップボードとアプリ内にコピーしました。', 'Image copied to the application and clipboard.'))
        except (OSError,RuntimeError,ValueError) as exc:
            self.error(exc)

    def shortcut_list(self):
        win = dialog(self.root,_tr('ショートカットキー', 'Keyboard shortcuts'))
        for i,(name,key) in enumerate(shortcuts.IMAGE.items()):
            row,col = i%14,(i//14)*2
            ttk.Label(win,text=name).grid(row=row,column=col,sticky='w',padx=(10,3),pady=2)
            aliases=[alt for alt,primary in shortcuts.IMAGE_ALIASES.items() if primary==key]
            ttk.Label(win,text=' / '.join([key,*aliases])).grid(row=row,column=col+1,sticky='w',padx=(0,10))
        win.bind('<Escape>',lambda e:win.destroy())
        ttk.Button(win,text=_tr('閉じる', 'Close'),command=win.destroy).grid(row=14,column=0,columnspan=6,pady=5)

    def print_photo(self):
        try:
            photo_print.PrintWindow(self.root,self.image,self.path.name if self.path else '')
        except (OSError,ValueError) as exc:
            self.error(exc)

    def destination(self,path,parent):
        if path.exists():
            proposal = ops.suggested_path(path)
            choice = mb.askyesnocancel(_tr('同名ファイル', 'File exists'),f"{path.name}{_tr(' は既にあります。\n\nはい：上書き\nいいえ：', ' already exists.\n\nYes: overwrite\nNo: save as ')}{proposal.name}{_tr(' で保存\nキャンセル：保存を中止', '\nCancel: stop saving')}",parent=parent)
            if choice is None:
                return None
            return (path,True) if choice else (proposal,False)
        return path,False

    def save_as(self,image,clip=False):
        win = dialog(self.root,_tr('切り抜き片を保存', 'Save cropped area') if clip else _tr('画像を保存', 'Save image'))
        panel = ttk.Frame(win,padding=10)
        panel.pack()
        folder = tk.StringVar(win,str(self.path.parent if self.path else Path.home()))
        name = tk.StringVar(win,self.path.stem if self.path else 'image')
        fmt = tk.StringVar(win,self.default_format())
        for row,(label,var) in enumerate([(_tr('保存先', 'Destination'),folder),(_tr('ファイル名（拡張子を除く）', 'Filename (without extension)'),name)]):
            ttk.Label(panel,text=label).grid(row=row,column=0,sticky='w')
            ttk.Entry(panel,textvariable=var,width=40).grid(row=row,column=1)
        def browse():
            selected = fd.askdirectory(parent=win,initialdir=folder.get())
            if selected:
                folder.set(selected)
        ttk.Button(panel,text=_tr('参照…', 'Browse…'),command=browse).grid(row=0,column=2)
        ttk.Label(panel,text=_tr('保存形式', 'File format')).grid(row=2,column=0)
        ttk.Combobox(panel,textvariable=fmt,values=list(ops.FORMATS),state='readonly').grid(row=2,column=1)
        def write():
            if encoded is None or ready_key != settings():
                return
            try:
                stem = name.get().strip()
                if not stem or stem in ('.','..') or Path(stem).name != stem or any(c in '<>:"/\\|?*' for c in stem):
                    raise ValueError(_tr('ファイル名を確認してください。', 'Check the filename.'))
                path = Path(folder.get())/(stem+fmt.get())
                if not path.parent.is_dir():
                    raise ValueError(_tr('保存先のフォルダーを指定してください。', 'Choose a destination folder.'))
                if fmt.get() in ('.jpg','.jpeg') and image.getchannel('A').getextrema()[0]<255:
                    raise ValueError(_tr('透明部分があります。PNG・GIF・WebPを選んでください。', 'Transparency detected. Choose PNG, GIF or WebP.'))
                target = self.destination(path,win)
                if not target:
                    return
                ops.save_image(image,*target,encoded=encoded)
                if not clip:
                    self.path = Path(target[0])
                    self.dirty = False
                    if self.redo_action and self.redo_action[0]=='edit':
                        image_state = self.redo_action[1]
                        self.redo_action = ('edit',(image_state[0],True,*image_state[2:]))
                    if self.previous:
                        self.previous = self.previous[0],True
                self.reset_tool()
                self.display()
                self.hint.set(_tr('保存しました：', 'Saved: ')+str(target[0]))
                win.destroy()
            except Exception as e:
                mb.showwarning(_tr('保存', 'Save'),str(e),parent=win)
        compression = tk.IntVar(win,15)
        lossless = tk.BooleanVar(win,True)
        ttk.Label(panel,text=_tr('圧縮率', 'Compression')).grid(row=3,column=0,sticky='w')
        scale = tk.Scale(panel,from_=1,to=99,orient='horizontal',resolution=1,
                         variable=compression,length=300,highlightthickness=0)
        scale.grid(row=3,column=1,sticky='ew')
        ends = ttk.Frame(panel)
        ends.grid(row=4,column=1,sticky='ew')
        ttk.Label(ends,text=_tr('1\u3000高画質', '1  High quality')).pack(side='left')
        ttk.Label(ends,text=_tr('低画質\u300099', 'Low quality  99')).pack(side='right')
        webp_option = ttk.Checkbutton(panel,text=_tr('WebPを可逆圧縮で保存', 'Lossless WebP'),variable=lossless)
        webp_option.grid(row=5,column=1,sticky='w')
        if self.path and not clip:
            try:
                source_size = self.path.stat().st_size
            except OSError:
                pass
            else:
                ttk.Label(panel,text=f"{_tr('元ファイル：', 'Original file: ')}{source_size / 1000:,.2f} kB").grid(row=7,column=0,columnspan=3,sticky='w')
        size_text = tk.StringVar(win)
        ttk.Label(panel,textvariable=size_text).grid(row=6,column=0,columnspan=3,sticky='w')
        save_button = ttk.Button(panel,text=_tr('保存', 'Save'),command=write,state='disabled')
        save_button.grid(row=8,column=1,pady=6)

        pool = ThreadPoolExecutor(max_workers=1)
        future = None
        running_key = ready_key = encoded = timer = None

        def settings():
            codec = ops.FORMATS[fmt.get()]
            adjustable = codec=='JPEG' or (codec=='WEBP' and not lossless.get())
            return codec,compression.get() if adjustable else None

        def update_preview():
            nonlocal future,running_key,ready_key,encoded,timer
            timer = None
            key = settings()
            if future is not None and future.done():
                finished,future = future,None
                if running_key == key:
                    try:
                        encoded = finished.result()
                        ready_key = key
                        size_text.set(f"{_tr('保存ファイルサイズ：', 'File size: ')}{len(encoded) / 1000:,.2f} kB")
                        save_button.configure(state='normal')
                    except Exception as exc:
                        size_text.set(str(exc))
                    return
            if future is None:
                running_key = key
                future = pool.submit(ops.encode_bytes,image,*key)
            timer = win.after(40,update_preview)

        def changed(*_):
            nonlocal timer,encoded,ready_key
            encoded = ready_key = None
            save_button.configure(state='disabled')
            codec,level = settings()
            webp_option.state(['!disabled'] if codec=='WEBP' else ['disabled'])
            scale.configure(state='disabled' if level is None else 'normal')
            size_text.set(_tr('保存ファイルサイズ：計算中…', 'File size: calculating…'))
            if timer is not None:
                win.after_cancel(timer)
            timer = win.after(75,update_preview)

        def cleanup(event):
            if event.widget is win:
                if timer is not None:
                    win.after_cancel(timer)
                pool.shutdown(wait=False,cancel_futures=True)

        win.bind('<Destroy>',cleanup,add='+')
        for var in (fmt,compression,lossless):
            var.trace_add('write',changed)
        changed()

    def default_format(self):
        ext = self.path.suffix.lower() if self.path else '.png'
        return ext if ext in ops.FORMATS else '.png'

    def save(self):
        if self.batch_panel is not None:
            return self.batch_actions['save']()
        if self.image is not None and self.mode not in ('shape','text','paste'):
            if self.wheel_percent!=100:
                if not mb.askyesno(_tr('サイズを確定', 'Apply size'),_tr('右下の寸法でサイズを確定して保存に進みますか？', 'Apply the dimensions shown and continue to save?'),parent=self.root):
                    return
                if self.mode is not None:
                    self.end_tool()
                self.confirm_wheel()
            self.save_as(self.image)

    def save_clip(self):
        if self.clip is not None:
            self.save_as(self.clip,True)

    def adjust_dialog(self):
        win = dialog(self.root,_tr('明度・画質の調整', 'Adjust brightness and quality'))
        max_h=max(105,min(340,win.winfo_screenheight()-490))
        base = self.image.copy() if self.image.width<=560 and self.image.height<=max_h else self.image.resize(
            tuple(max(1,round(v*min(560/self.image.width,max_h/self.image.height))) for v in self.image.size),
            Image.Resampling.LANCZOS)
        scale = base.width/self.image.width
        area = WorkArea(win,lambda:self.image,lambda:schedule())
        preview = ttk.Label(win)
        preview.pack(padx=6,pady=4)
        automatic = tk.BooleanVar(win,False)
        picking = tk.BooleanVar(win,False)
        sample = None
        before = False
        controls = ttk.Frame(win)
        controls.pack()
        ttk.Checkbutton(controls,text=_tr('自動補正', 'Auto correct'),variable=automatic,command=lambda:schedule()).pack(side='left')
        ttk.Checkbutton(controls,text=_tr('色かぶり補正：白・灰色を指定', 'Correct color cast: pick white or gray'),variable=picking).pack(side='left')
        def pick(event):
            nonlocal sample
            if not picking.get():
                return
            x = min(base.width-1,max(0,event.x))
            y = min(base.height-1,max(0,event.y))
            pixel = base.getpixel((x,y))
            if pixel[3]==0 or min(pixel[:3])<3:
                return mb.showinfo(_tr('色かぶり補正', 'Color cast correction'),_tr('明るい白または灰色の部分を指定してください。', 'Select a bright white or gray area.'),parent=win)
            sample = pixel[:3]
            picking.set(False)
            schedule()
        def reset_color():
            nonlocal sample
            sample = None
            picking.set(False)
            schedule()
        def compare(value):
            nonlocal before
            before = value
            schedule()
        preview.bind('<Button-1>',pick)
        btn(controls,_tr('指定を解除', 'Clear selection'),reset_color)
        compare_button = btn(controls,_tr('押して補正前を表示', 'Hold to see original'),lambda:None)
        compare_button.bind('<ButtonPress-1>',lambda e:compare(True))
        compare_button.bind('<ButtonRelease-1>',lambda e:compare(False))
        def adjusted(image,scale=1):
            color = photo_tools.correct_color(image,automatic.get(),sample)
            return ops.adjust(color,[v.get() for v in values],scale)
        values = []
        job = None
        def render():
            nonlocal job
            job = None
            im = base if before else adjusted(base,scale)
            preview.photo = ImageTk.PhotoImage(area.blend(base,im,self.image.size),master=win)
            preview.configure(image=preview.photo)
        def schedule(*_):
            nonlocal job
            if job is None:
                job = win.after(35,render)
        for label,maximum,initial in [(_tr('明度 (%)', 'Brightness (%)'),200,100),(_tr('コントラスト (%)', 'Contrast (%)'),200,100),
                (_tr('ぼかし (px)', 'Blur (px)'),16,0),(_tr('シャープネス (%)', 'Sharpness (%)'),300,100),(_tr('ソフトネス (%)', 'Softness (%)'),100,0),
                (_tr('逆光補正 (%)','Backlight (%)'),100,0)]:
            row = ttk.Frame(win)
            row.pack(fill='x',padx=6)
            ttk.Label(row,text=label,width=18).pack(side='left')
            value = tk.IntVar(win,initial)
            values.append(value)
            tk.Scale(row,from_=0,to=maximum,orient='horizontal',variable=value,
                     length=480).pack(side='left',fill='x',expand=True)
            value.trace_add('write',schedule)
        def close():
            cancel_pending()
            win.destroy()
        def cancel_pending(event=None):
            nonlocal job
            if event is not None and event.widget is not win:
                return
            if job is not None:
                win.after_cancel(job)
                job = None
        win.bind('<Destroy>',cancel_pending,add='+')
        win.bind('<Escape>',lambda e:close())
        def apply():
            try:
                self.commit(area.blend(self.image,adjusted(self.image),self.image.size))
                close()
            except Exception as e:
                self.error(e)
        row = ttk.Frame(win)
        row.pack()
        btn(row,_tr('決定', 'OK'),apply)
        btn(row,_tr('キャンセル', 'Cancel'),close)
        win.protocol('WM_DELETE_WINDOW',close)
        render()

    def transform_dialog(self):
        win = dialog(self.root,_tr('回転・反転', 'Rotate and flip'))
        area = WorkArea(win,lambda:self.image,lambda:None)
        row = ttk.Frame(win,padding=8)
        row.pack()
        def apply(operation):
            try:
                self.commit(transform_area(self.image,area.region,operation))
                win.destroy()
            except Exception as e:
                self.error(e)
        for name,method in [(_tr('左90°', '90° left'),'ROTATE_90'),(_tr('右90°', '90° right'),'ROTATE_270'),
                            (_tr('左右反転', 'Flip horizontally'),'FLIP_LEFT_RIGHT'),(_tr('上下反転', 'Flip vertically'),'FLIP_TOP_BOTTOM')]:
            btn(row,name,lambda m=method:apply(lambda image:image.transpose(getattr(Image.Transpose,m))))
        row = ttk.Frame(win,padding=8)
        row.pack()
        ttk.Label(row,text=_tr('自由回転（時計回り・度）', 'Free rotation (clockwise degrees)')).pack(side='left')
        angle = tk.StringVar(win,'15')
        ttk.Entry(row,textvariable=angle,width=7).pack(side='left')
        btn(row,_tr('適用', 'Apply'),lambda:apply(lambda image:ops.rotate(image,angle.get())))

    def size_dialog(self,batch=False):
        if batch:
            return self.batch_dialog()
        dims = self.image.size
        win = dialog(self.root,_tr('サイズ変更', 'Resize'))
        unit = tk.StringVar(win,'px')
        ratio = tk.BooleanVar(win,True)
        values = {k:tk.StringVar(win,str(v)) for k,v in zip(('w','h','p'),(*dims,100))}
        axis = 'w'
        updating = False
        def linked(key):
            nonlocal axis,updating
            if updating or unit.get()!='px':
                return
            axis = key
            if not ratio.get():
                return
            try:
                w,h = ops.linked_size(dims,key,values[key].get())
            except (ValueError,OverflowError):
                return
            updating = True
            try:
                other,value = ('h',h) if key=='w' else ('w',w)
                values[other].set(value)
            finally:
                updating = False
        sliders = {}
        entries = {}
        pane = ttk.Frame(win,padding=10)
        pane.pack()
        for r,(key,label) in enumerate([('w',_tr('横幅 X (px)', 'Width X (px)')),('h',_tr('高さ Y (px)', 'Height Y (px)')),('p',_tr('倍率 (%)', 'Scale (%)'))]):
            ttk.Label(pane,text=label).grid(row=r,column=0,sticky='w')
            entries[key] = ttk.Entry(pane,textvariable=values[key],width=12)
            entries[key].grid(row=r,column=1)
            sliders[key] = SizeSlider(pane,values[key],400 if key=='p' else max(dims)*2)
            sliders[key].grid(row=r,column=2,padx=5)
            if key!='p':
                values[key].trace_add('write',lambda *_,key=key:linked(key))
        def update():
            for k,e in entries.items():
                e.configure(state='normal' if (k=='p')==(unit.get()=='%') else 'disabled')
                sliders[k].configure(state=e.cget('state'))
            keep.configure(state='normal' if unit.get()=='px' else 'disabled')
            linked(axis)
        for col,key in enumerate(['px','%']):
            ttk.Radiobutton(pane,text=key,value=key,variable=unit,command=update).grid(row=3,column=col)
        keep = ttk.Checkbutton(pane,text=_tr('縦横比を保持', 'Keep aspect ratio'),variable=ratio,command=update)
        keep.grid(row=4,columnspan=2)
        update()
        def apply():
            u = unit.get()
            args = (u,values['p' if u=='%' else 'w'].get(),values['h'].get(),False)
            try:
                size = ops.target_size(dims,*args)
                self.commit(self.image.resize(size,Image.Resampling.LANCZOS))
                win.destroy()
            except Exception as e:
                self.error(e)
        ttk.Button(pane,text=_tr('適用', 'Apply'),command=apply).grid(row=7,columnspan=2,pady=5)

    def close_batch(self):
        if self.busy or self.batch_panel is None:
            return
        panel = self.batch_panel
        self.batch_panel = None
        self.batch_actions.clear()
        panel.destroy()
        if self.redo_action and self.redo_action[0] in ('rotation','finish'):
            self.redo_action = None
        self.single_panel.pack(fill='both',expand=True)
        self.display()

    def batch_dialog(self):
        if self.busy:
            return
        files = fd.askopenfilenames(parent=self.root,title=_tr('一括サイズ変更する画像を選択', 'Select images to resize'),
                                    filetypes=[(_tr('画像', 'Image'),'*.jpg *.jpeg *.png *.bmp *.gif *.webp *.tif *.tiff'),(_tr('すべて', 'All files'),'*')])
        if not files:
            return
        dims = []
        for path in files:
            try:
                dims.append(ops.oriented_size(path))
            except Exception:
                dims.append(None)
        first = next((d for d in dims if d is not None),None)
        if first is None:
            return self.error(_tr('読み込める画像がありません。', 'No readable images found.'))
        self.discard_finished()
        self.redo_action = None
        turns = [0]*len(files)
        if self.batch_panel is not None:
            self.close_batch()
        self.single_panel.pack_forget()
        pane = ttk.Frame(self.page,padding=10)
        self.batch_panel = pane
        pane.pack(fill='both',expand=True)
        win = self.root
        header = ttk.Frame(pane)
        header.pack(fill='x')
        ttk.Label(header,text=_tr('一括サイズ変更', 'Batch resize'),style='Heading.TLabel').pack(side='left',padx=(0,12))
        ttk.Button(header,text=_tr('画像を選び直す', 'Choose images again'),command=self.batch_dialog).pack(side='left',padx=3)
        batch_end = ttk.Frame(header)
        batch_end.pack(side='right')
        self.action_button(batch_end,_tr('作業終了', 'Finish'),self.finish_work)
        ttk.Button(header,text=_tr('通常の画像編集に戻る', 'Return to image editor'),command=self.close_batch).pack(side='right',padx=3)
        ttk.Button(header,text=_tr('説明書', 'Manual'),command=lambda:self.app.manual('ImageEditing.html')).pack(side='right',padx=3)
        count_label = ttk.Label(pane)
        count_label.pack(anchor='w',pady=(5,0))
        ttk.Label(pane,text=_tr('Ctrl＋クリック：個別選択\u3000Shift＋クリック：範囲選択\u3000Ctrl+A：全選択\u3000Delete：一覧から削除', 'Ctrl-click adds or removes an item; Shift-click selects a range. Ctrl+A selects all; Delete removes selected items.')).pack(anchor='w')
        options=tk.Toplevel(pane)
        options.withdraw()
        options.transient(self.root)
        options.title(_tr('一括サイズ変更：サイズ・保存形式', 'Batch resize: size and format'))
        options.resizable(False,False)
        show_on_map=True
        def show_options():
            nonlocal show_on_map
            if pane.winfo_ismapped():
                show_on_map=True
                position_at(options,preview)
                options.deiconify()
                options.lift()
        def hide_options():
            nonlocal show_on_map
            show_on_map=False
            options.withdraw()
        options.protocol('WM_DELETE_WINDOW',hide_options)
        ttk.Button(header,text=_tr('サイズ・保存形式', 'Size and format'),command=show_options).pack(side='left',padx=3)
        footer = ttk.Frame(options,padding=4)
        footer.pack(side='bottom',fill='x',pady=(4,0))
        settings = ttk.LabelFrame(options,text=_tr('サイズ・保存形式', 'Size and format'),padding=6)
        settings.pack(side='bottom',fill='x',pady=(6,0))
        body = ttk.Panedwindow(pane,orient='horizontal')
        body.pack(fill='both',expand=True,pady=6)
        listing = ttk.Frame(body)
        body.add(listing,weight=3)
        ttk.Style(pane).configure('BatchResize.Treeview',rowheight=76)
        list_tools = ttk.Frame(listing)
        list_tools.pack(side='top',fill='x',pady=(0,3))
        tree = ttk.Treeview(listing,columns=('angle','current','result'),show='tree headings',selectmode='extended',style='BatchResize.Treeview')
        for key,label,width in [('#0',_tr('画像・ファイル名', 'Image / filename'),250),('angle',_tr('回転', 'Rotate'),55),('current',_tr('現在 (px)', 'Current (px)'),115),('result',_tr('保存 (px)', 'Output (px)'),115)]:
            tree.heading(key,text=label)
            tree.column(key,width=width,minwidth=45,stretch=(key=='#0'),anchor='w' if key=='#0' else 'center')
        scroll = ttk.Scrollbar(listing,orient='vertical',command=tree.yview)
        tree.configure(yscrollcommand=scroll.set)
        scroll.pack(side='right',fill='y')
        horizontal = ttk.Scrollbar(listing,orient='horizontal',command=tree.xview)
        tree.configure(xscrollcommand=horizontal.set)
        horizontal.pack(side='bottom',fill='x')
        tree.pack(fill='both',expand=True)
        preview_pane = ttk.Frame(body,padding=(8,0,0,0))
        body.add(preview_pane,weight=2)
        preview = tk.Canvas(preview_pane,width=260,height=220,bg='#333333',highlightthickness=0)
        preview.pack(fill='both',expand=True)
        preview.bind('<Map>',lambda e:show_options() if show_on_map else None)
        preview.bind('<Unmap>',lambda e:options.withdraw())
        detail = ttk.Label(preview_pane,wraplength=260)
        detail.pack(fill='x')
        controls = ttk.Frame(preview_pane)
        controls.pack()
        mode = tk.StringVar(pane,'long')
        values = {k:tk.StringVar(pane,str(v)) for k,v in zip(('long','w','h','p'),(max(first),*first,100))}
        ext = tk.StringVar(pane,'.png')
        # Keep only small images for the list; the larger preview is loaded on demand.
        small_images = {}
        photos = {}
        def load_small(i):
            if dims[i] is None:
                return
            try:
                im = ops.read_image(files[i])
                im.thumbnail((88,64),Image.Resampling.LANCZOS)
                small_images[i] = im
            except Exception:
                return
        def update_thumbnail(i):
            if i not in small_images:
                tree.item(str(i),image='')
                photos.pop(i,None)
                return
            im = ops.quarter_turn(small_images[i],turns[i]).copy()
            im.thumbnail((88,64),Image.Resampling.LANCZOS)
            tile = Image.new('RGB',(88,64),'#e4e7e9')
            tile.paste(im,((88-im.width)//2,(64-im.height)//2),im.getchannel('A'))
            photos[i] = ImageTk.PhotoImage(tile,master=pane)
            tree.item(str(i),image=photos[i])
        def arguments():
            m = mode.get()
            if m=='long':
                return ('px',values['long'].get(),'',False),'long'
            if m=='p':
                return ('%',values['p'].get(),'',False),None
            return ('px',values['w'].get(),values['h'].get(),False),m if m in ('w','h') else None
        def current_size(i):
            return dims[i][::-1] if dims[i] and turns[i]%2 else dims[i]
        def fmt_size(size):
            return f'{size[0]} × {size[1]}' if size else '—'
        def refresh_rows(*_):
            args,axis = arguments()
            for iid in tree.get_children():
                i = int(iid)
                size = current_size(i)
                try:
                    result = fmt_size(ops.batch_size(size,args,axis)) if size else _tr('読込不可', 'Unreadable')
                except (ValueError,OverflowError):
                    result = '—'
                tree.item(str(i),values=(f'{turns[i]*90}°',fmt_size(size),result))
        selected = None
        thumb = None
        def render():
            preview.delete('all')
            preview.photo = None
            if thumb is None:
                preview.create_text(max(1,preview.winfo_width())/2,max(1,preview.winfo_height())/2,
                                    text=_tr('プレビューなし', 'No preview'),fill='white')
                return
            im = ops.quarter_turn(thumb,turns[selected]).copy()
            im.thumbnail((max(1,preview.winfo_width()-8),max(1,preview.winfo_height()-8)),Image.Resampling.LANCZOS)
            preview.photo = ImageTk.PhotoImage(im,master=pane)
            preview.create_image(preview.winfo_width()/2,preview.winfo_height()/2,image=preview.photo)
            detail.configure(text=f"{Path(files[selected]).name}\n{fmt_size(current_size(selected))}{_tr(' px\u3000回転 ', ' px · Rotation ')}{turns[selected] * 90}°")
        def select(event=None):
            nonlocal selected,thumb
            selection = tree.selection()
            count_label.configure(text=f"{len(tree.get_children())}{_tr(' 枚の画像（', ' images (')}{len(selection)}{_tr(' 枚選択中）\u3000回転は選択画像、サイズ指定は一覧の全画像に適用します。', ' selected). Rotation affects selected images; resizing applies to all listed images.')}")
            if not selection:
                selected,thumb = None,None
                detail.configure(text=_tr('画像が選択されていません。', 'No images selected.'))
                render()
                return
            # Show the focused selected row, otherwise the first selected row.
            focus = tree.focus()
            i = int(focus if focus in selection else selection[0])
            if selected != i:
                selected,thumb = i,None
                try:
                    thumb = ops.read_image(files[i])
                    thumb.thumbnail((1000,1000),Image.Resampling.LANCZOS)
                except Exception as e:
                    detail.configure(text=f'{Path(files[i]).name}：{e}')
            render()
        def restore_turns(saved):
            for i,turn in saved.items():
                if tree.exists(str(i)):
                    turns[i] = turn
                    update_thumbnail(i)
            refresh_rows()
            select()

        def rotate(delta=None):
            if self.busy:
                return
            selected = [int(iid) for iid in tree.selection() if dims[int(iid)] is not None]
            old = {i:turns[i] for i in selected}
            if not old or (delta is None and not any(old.values())):
                return
            self.redo_action = ('rotation',old) if delta is None else None
            batch_redo.configure(state='normal' if self.redo_action else 'disabled')
            restore_turns({i:0 if delta is None else (turn+delta)%4 for i,turn in old.items()})
        def select_all(event=None):
            if not self.busy:
                tree.selection_set(tree.get_children())
                select()
            return 'break'
        def remove_selected(event=None):
            if self.busy:
                return 'break'
            selection = tree.selection()
            if not selection:
                return 'break'
            rows = tree.get_children()
            pos = min(rows.index(iid) for iid in selection)
            tree.delete(*selection)
            for iid in selection:
                small_images.pop(int(iid),None)
                photos.pop(int(iid),None)
            remaining = tree.get_children()
            if remaining:
                next_id = remaining[min(pos,len(remaining)-1)]
                tree.focus(next_id)
                tree.selection_set(next_id)
                tree.see(next_id)
            select()
            status.configure(text=f"{len(selection)}{_tr(' 枚を一覧から削除しました。元画像は削除していません。', ' images removed from the list. Originals were kept.')}")
            return 'break'
        btn(list_tools,_tr('全選択', 'Select all'),select_all)
        btn(list_tools,_tr('削除', 'Remove'),remove_selected)
        ttk.Label(list_tools,text=_tr('元画像は削除しません', 'Keep original files')).pack(side='left',padx=4)
        tree.bind('<Control-a>',select_all)
        tree.bind('<Delete>',remove_selected)
        btn(controls,_tr('左90°', '90° left'),lambda:rotate(-1))
        btn(controls,_tr('右90°', '90° right'),lambda:rotate(1))
        batch_redo = btn(controls,_tr('やり直す', 'Redo'),self.redo)
        batch_redo.configure(state='disabled')
        btn(controls,_tr('元に戻す', 'Undo changes'),lambda:rotate())
        tree.bind('<<TreeviewSelect>>',select)
        preview.bind('<Configure>',lambda e:render())
        for i,path in enumerate(files):
            tree.insert('','end',iid=str(i),text=Path(path).name)
        # Populate progressively so the workspace can display even for large batches.
        def load_thumbnails(i=0):
            if not pane.winfo_exists() or i >= len(files):
                return
            if self.busy:
                self.root.after(100,lambda:load_thumbnails(i))
                return
            if tree.exists(str(i)):
                load_small(i)
                update_thumbnail(i)
            self.root.after(1,lambda:load_thumbnails(i+1))
        choices = ttk.Frame(settings)
        choices.pack(fill='x')
        inputs = ttk.Frame(settings)
        inputs.pack(fill='x',pady=3)
        sliders = {}
        entries = {}
        for row,(key,label) in enumerate([('long',_tr('長辺 (px)', 'Longest edge (px)')),('w',_tr('横幅 (px)', 'Width (px)')),('h',_tr('高さ (px)', 'Height (px)')),('p',_tr('倍率 (%)', 'Scale (%)'))]):
            ttk.Label(inputs,text=label).grid(row=row,column=0,sticky='w',padx=5)
            entries[key] = ttk.Entry(inputs,textvariable=values[key],width=8)
            entries[key].grid(row=row,column=1)
            sliders[key] = SizeSlider(inputs,values[key],400 if key=='p' else max(first)*2)
            sliders[key].grid(row=row,column=2,padx=5)
            values[key].trace_add('write',refresh_rows)
        def change_mode():
            for key,entry in entries.items():
                entry.configure(state='normal' if key==mode.get() or mode.get()=='exact' and key in ('w','h') else 'disabled')
                sliders[key].configure(state=entry.cget('state'))
            refresh_rows()
        for key,label in [('long',_tr('長辺（比率保持）', 'Longest edge (keep ratio)')),('w',_tr('横幅（比率保持）', 'Width (keep ratio)')),('h',_tr('高さ（比率保持）', 'Height (keep ratio)')),('exact',_tr('幅・高さ固定', 'Fixed width and height')),('p','%')]:
            ttk.Radiobutton(choices,text=label,value=key,variable=mode,command=change_mode).pack(side='left',padx=3)
        fmt = ttk.Frame(settings)
        fmt.pack(fill='x')
        ttk.Label(fmt,text=_tr('保存形式', 'File format')).pack(side='left',padx=4)
        ttk.Combobox(fmt,textvariable=ext,values=list(ops.FORMATS),state='readonly',width=8).pack(side='left')
        ttk.Label(fmt,text=_tr('長辺は縦長なら高さ、横長なら横幅。指定値まで拡大・縮小します。', 'Resize the longer edge of each image to the specified length.')).pack(side='left',padx=6)
        def apply():
            if self.busy:
                return
            active = [int(iid) for iid in tree.get_children()]
            if not active:
                return mb.showinfo(_tr('一括サイズ変更', 'Batch resize'),_tr('保存する画像がありません。画像を選び直してください。', 'No images to save. Select images again.'),parent=win)
            args,axis = arguments()
            try:
                for i in active:
                    if dims[i] is not None:
                        ops.batch_size(current_size(i),args,axis)
            except (ValueError,OverflowError) as e:
                return mb.showerror(_tr('サイズ指定', 'Specify size'),str(e),parent=win)
            folder = fd.askdirectory(parent=win,title=_tr('保存先を選択', 'Select destination'))
            if not folder:
                return
            self.batch(tuple(files[i] for i in active),folder,args,axis,ext.get(),tuple(turns[i] for i in active),on_done=finished)
        def finished(summary,written):
            nonlocal selected,thumb
            status.configure(text=summary)
            # If the user explicitly overwrote a source, reload it so repeat
            # exports do not apply the previous rotation a second time.
            changed = False
            for iid in tree.get_children():
                i = int(iid)
                path = files[i]
                if Path(path).resolve() not in written:
                    continue
                try:
                    dims[i] = ops.oriented_size(path)
                except Exception:
                    dims[i] = None
                turns[i] = 0
                small_images.pop(i,None)
                load_small(i)
                update_thumbnail(i)
                changed = True
            if changed:
                selected,thumb = None,None
                refresh_rows()
                select()
        ttk.Button(footer,text=_tr('保存先を選択して開始', 'Choose folder and start'),command=apply,style='Accent.TButton').pack(side='right',padx=4)
        status = ttk.Label(footer,text=_tr('回転とサイズを確認して保存してください。', 'Check the rotation and output dimensions before saving.'),wraplength=560)
        status.pack(side='left',fill='x',expand=True)
        self.batch_actions = {'open':self.batch_dialog,'save':apply,'undo':lambda:rotate(),
                              'restore_turns':restore_turns,'redo_button':batch_redo}
        pane.shortcut_buttons = shortcuts.label_buttons(pane,shortcuts.BATCH)
        pane.shortcut_buttons.update(shortcuts.label_buttons(options,shortcuts.BATCH))
        if hasattr(self.app,'dispatch_key'):
            shortcuts.bind_keys(options,self.app.dispatch_key)
        self.batch_actions['show_settings']=show_options
        change_mode()
        initial = str(next(i for i,d in enumerate(dims) if d is not None))
        tree.selection_set(initial)
        tree.focus(initial)
        select()
        self.root.after_idle(load_thumbnails)

    def batch_overwrite(self,path,parent):
        """Ask only for this batch; restore the progress window's modal grab."""
        proposal = ops.suggested_path(path)
        win = dialog(parent,_tr('上書きの確認', 'Confirm overwrite'))
        choice = 'cancel'
        ttk.Label(win,text=f"{path.name}{_tr(' は既に保存先にあります。\n上書きしますか？', ' already exists in the destination.\nOverwrite?')}",padding=12,wraplength=520).pack(fill='x')
        ttk.Label(win,text=_tr('「以降全て」は今回の一括保存の残りの同名ファイルにも適用します。\n「全て中止」は未処理の保存を中止します（保存済みの画像は残ります）。', 'Overwrite all applies to remaining name conflicts. Stop all skips the remaining images and keeps files already saved.'),padding=(12,0,12,8),wraplength=520).pack(fill='x')
        row = ttk.Frame(win,padding=8)
        row.pack(fill='x')
        def finish(value):
            nonlocal choice
            choice = value
            win.destroy()
        for label,value in [('OK','once'),(_tr('以降全て', 'Overwrite all'),'all'),(_tr('全て中止', 'Stop all'),'cancel'),(_tr('別名で保存', 'Save under another name'),'rename')]:
            btn(row,label,lambda value=value:finish(value))
        win.protocol('WM_DELETE_WINDOW',lambda:finish('cancel'))
        win.bind('<Escape>',lambda e:finish('cancel'))
        parent.wait_window(win)
        if parent.winfo_exists():
            parent.grab_set()
        return choice,proposal

    def batch(self,files,folder,args,axis,ext,turns=None,on_done=None):
        if turns is None:
            turns = (0,)*len(files)
        win = dialog(self.root,_tr('一括サイズ変更の進行', 'Batch resize progress'))
        status = ttk.Label(win,padding=12)
        status.pack()
        count = 0
        errors = []
        written = set()
        cancelled = False
        overwrite_all = False
        saved = 0
        self.busy = True
        def stop():
            nonlocal cancelled
            cancelled = True
        win.protocol('WM_DELETE_WINDOW',stop)
        ttk.Button(win,text=_tr('中止', 'Cancel'),command=stop).pack(pady=4)
        def step():
            nonlocal count,overwrite_all,saved
            if cancelled or count==len(files):
                self.busy = False
                win.destroy()
                summary = f"{saved}{_tr(' 枚保存 / ', ' saved / ')}{len(files)}{_tr(' 枚\u3000', ' images ')}{folder}"
                if cancelled:
                    summary += _tr('（中止）', ' (cancelled)')
                if on_done is None:
                    self.hint.set(summary)
                else:
                    on_done(summary,written)
                if errors:
                    mb.showwarning(_tr('処理結果', 'Results'),summary+'\n'+'\n'.join(errors),parent=self.root)
                return
            try:
                source = Path(files[count])
                im = ops.prepare_batch_image(source,turns[count],args,axis)
                if ext in ('.jpg','.jpeg') and im.getchannel('A').getextrema()[0]<255:
                    raise ValueError(_tr('透明部分を含むためJPEGでは保存できません。', 'Cannot save transparent pixels as JPEG.'))
                path = Path(folder)/(source.stem+ext)
                target = (path,False)
                if path.exists():
                    if overwrite_all:
                        target = (path,True)
                    else:
                        choice,proposal = self.batch_overwrite(path,win)
                        if choice == 'cancel':
                            stop()
                            win.after_idle(step)
                            return
                        if choice == 'all':
                            overwrite_all = True
                        target = (proposal,False) if choice == 'rename' else (path,True)
                ops.save_image(im,*target)
                written.add(Path(target[0]).resolve())
                saved += 1
            except Exception as e:
                errors.append(f'{Path(files[count]).name}：{e}')
            count += 1
            status.configure(text=f'{count} / {len(files)}')
            win.after(10,step)
        win.after(10,step)

    def select_mode(self,mode,hint):
        self.redo_action = None
        self.reset_tool()
        self.mode = mode
        self.canvas.configure(cursor='crosshair')
        self.hint.set(hint)
        self.display()

    def launch_region(self,action):
        self.end_tool()
        try:
            action()
        except (ValueError,OSError,RuntimeError,MemoryError) as exc:
            self.error(exc)

    def join_dialog(self):
        path = fd.askopenfilename(parent=self.root,title=_tr('合成する2枚目の画像を選択', 'Select the second image'),
                                  filetypes=[(_tr('画像', 'Image'),'*.png *.jpg *.jpeg *.gif *.webp *.bmp *.tif *.tiff'),(_tr('すべて', 'All files'),'*')])
        if path:
            JoinWindow(self,ops.read_image(path))

    def paste_clip(self):
        if self.image is None or self.mode in ('text','shape','paste') or self.batch_panel is not None:
            return
        win = dialog(self.root,_tr('貼り付け元の選択', 'Paste from'))
        row = ttk.Frame(win,padding=8)
        row.pack(fill='x')
        def choose(source):
            try:
                stamp = self.app.documents.shared_copy if source == 'app' else image_clipboard.read_image()
                if stamp is None:
                    raise ValueError(_tr('アプリ内にコピーされた画像がありません。', 'No image copied inside the application.'))
            except (OSError,ValueError,RuntimeError,NotImplementedError) as exc:
                mb.showerror(_tr('貼り付け', 'Paste'),str(exc),parent=win)
                return
            win.destroy()
            self.place_clip(stamp)
        internal = btn(row,_tr('アプリ内', 'Picalmo'),lambda:choose('app'))
        if self.app.documents.shared_copy is None:
            internal.configure(state='disabled')
        btn(row,_tr('Windowsクリップボード', 'Windows clipboard'),lambda:choose('clipboard'))
        btn(row,_tr('キャンセル', 'Cancel'),win.destroy)
        win.bind('<Escape>',lambda e:win.destroy())

    def place_clip(self,stamp):
        self.select_mode('paste',_tr('貼り付ける位置を調整してください。', 'Adjust the paste position.'))
        self.stamp = stamp
        w,h = stamp.size
        scale = min(1,self.image.width/w,self.image.height/h)
        w,h = max(1,round(w*scale)),max(1,round(h*scale))
        x,y = (self.image.width-w)//2,(self.image.height-h)//2
        self.placement = x,y,x+w,y+h
        self.show_placement()

    def copy_to(self,image,destination):
        if destination == 'clipboard':
            image_clipboard.copy_image(image,self.root.winfo_id())
        else:
            self.app.documents.shared_copy = image
            self.set_clip(image)

    def set_clip(self,image):
        self.clip = image
        w,h = image.size
        scale = min(1,100/w,46/h)
        small = image.resize((max(1,round(w*scale)),max(1,round(h*scale))),Image.Resampling.LANCZOS)
        self.shelf.photo = ImageTk.PhotoImage(small,master=self.page)
        self.shelf.configure(image=self.shelf.photo,text='',cursor='hand2')
        self.display()

    def clear_crop_box(self,event=None):
        self.crop_box = self.start = self.drag_action = None
        self.crop_points = []
        self.display()

    def crop_mode(self):
        self.select_mode('crop',_tr('画像をドラッグして範囲を選択してください。', 'Drag on the image to select an area.'))

    def image_point(self,x,y,clamp=False):
        left,top,w,h = self.rect
        if not clamp and not (left<=x<=left+w and top<=y<=top+h):
            return None
        return (round(max(0,min(w,x-left))*self.image.width/w),
                round(max(0,min(h,y-top))*self.image.height/h))

    def outline(self,box):
        x,y,r,b = box
        left,top,w,h = self.rect
        coords = (left+x*w/self.image.width,top+y*h/self.image.height,
                  left+r*w/self.image.width,top+b*h/self.image.height)
        self.canvas.delete('guide')
        options = dict(fill='',outline='#00ecff',width=2,dash=(4,2),tags='guide')
        kind = self.tool_options.get('kind') if self.mode=='shape' else None
        if self.mode=='crop':
            kind = self.crop_shape.get()
            if kind==_tr('自由選択', 'Freehand'):
                points = [(left+px*w/self.image.width,top+py*h/self.image.height) for px,py in self.crop_points]
                if len(points)>=2:
                    self.canvas.create_line(*points,points[0],fill='#00ecff',width=2,dash=(4,2),tags='guide')
                return
        if kind in (_tr('円・楕円', 'Ellipse'),_tr('正円', 'Circle')):
            self.canvas.create_oval(*coords,**options)
        elif kind==_tr('三角', 'Triangle'):
            x,y,r,b = coords
            self.canvas.create_polygon((x+r)/2,y,r,b,x,b,**options)
        else:
            self.canvas.create_rectangle(*coords,**options)

    def screen_box(self):
        x,y,r,b = self.placement
        left,top,w,h = self.rect
        return (left+x*w/self.image.width,top+y*h/self.image.height,
                left+r*w/self.image.width,top+b*h/self.image.height)

    def placement_image(self,size,preview=False):
        if self.mode in ('text','paste'):
            return self.stamp.resize(size,Image.Resampling.LANCZOS)
        options = dict(self.tool_options)
        if preview and options['thickness']:
            options['thickness'] = max(1,round(options['thickness']*self.rect[2]/self.image.width))
        return ops.shape(Image.new('RGBA',size),(0,0,*size),**options)

    def show_placement(self):
        self.canvas.delete('overlay')
        l,t,r,b = self.screen_box()
        pixels = self.placement_image((max(1,round(r-l)),max(1,round(b-t))),True)
        self.overlay_photo = ImageTk.PhotoImage(pixels,master=self.page)
        self.canvas.create_image(l,t,image=self.overlay_photo,anchor='nw',tags='overlay')
        self.canvas.create_rectangle(l,t,r,b,outline='#00efff',dash=(4,2),tags='overlay')
        for x in (l,r):
            for y in (t,b):
                self.canvas.create_rectangle(x-4,y-4,x+4,y+4,fill='white',outline='#067b8c',tags='overlay')
        self.apply_button.configure(state='normal')
        message = _tr('枠内をドラッグして移動、四隅でサイズ変更。「配置を確定」で決定します。', 'Drag inside to move, or drag a corner to resize. Choose Apply placement to finish.')
        if self.hint.get()!=message:
            self.hint.set(message)

    def finish_placement(self):
        if self.placement:
            try:
                l,t,r,b = self.placement
                result = self.image.copy()
                result.alpha_composite(self.placement_image((r-l,b-t)),dest=(l,t))
                self.commit(result)
            except Exception as e:
                self.error(e)

    def press(self,event):
        if self.image is None or self.mode not in ('crop','text','shape','paste'):
            return
        if self.placement:
            l,t,r,b = self.placement
            x0,y0,x1,y1 = self.screen_box()
            corners = [(x0,y0,r,b),(x0,y1,r,t),(x1,y0,l,b),(x1,y1,l,t)]
            x,y = self.image_point(event.x,event.y,True)
            for sx,sy,ox,oy in sorted(corners,key=lambda c:(event.x-c[0])**2+(event.y-c[1])**2):
                if abs(event.x-sx)<=6 and abs(event.y-sy)<=6:
                    self.drag_action = ('resize',ox,oy)
                    return
            if x0<=event.x<=x1 and y0<=event.y<=y1:
                self.drag_action = ('move',x-l,y-t)
            return
        point = self.image_point(event.x,event.y)
        if point is None:
            return
        if self.mode=='crop' and self.crop_box:
            l,t,r,b = self.crop_box
            if l<=point[0]<r and t<=point[1]<b:
                self.drag_action = ('crop_move',point[0]-l,point[1]-t)
                return
        if self.mode=='text':
            w,h = self.stamp.size
            factor = min(1,self.image.width/w,self.image.height/h)
            w,h = max(1,round(w*factor)),max(1,round(h*factor))
            x,y = min(point[0],self.image.width-w),min(point[1],self.image.height-h)
            self.placement = (x,y,x+w,y+h)
            self.show_placement()
        else:
            self.start = point
            if self.mode=='crop':
                self.crop_box = None
                self.crop_points = [(min(point[0],self.image.width-1),min(point[1],self.image.height-1))]

    def drag_box(self,event):
        x,y = self.start
        r,b = self.image_point(event.x,event.y,True)
        kind = self.crop_shape.get() if self.mode=='crop' else self.tool_options.get('kind')
        ratio = 1 if kind in (_tr('正方形', 'Square'),_tr('正円', 'Circle')) else None
        return photo_tools.ratio_box((x,y),(r,b),ratio,self.image.size)

    def motion(self,event):
        if self.drag_action:
            op,a,b = self.drag_action
            x,y = self.image_point(event.x,event.y,True)
            if op=='crop_move':
                l,t,r,d = self.crop_box
                w,h = r-l,d-t
                x,y = max(0,min(x-a,self.image.width-w)),max(0,min(y-b,self.image.height-h))
                if self.crop_shape.get()==_tr('自由選択', 'Freehand'):
                    self.crop_points = [(px+x-l,py+y-t) for px,py in self.crop_points]
                self.crop_box = (x,y,x+w,y+h)
                self.outline(self.crop_box)
                return
            l,t,r,d = self.placement
            if op=='move':
                w,h = r-l,d-t
                x = max(0,min(x-a,self.image.width-w))
                y = max(0,min(y-b,self.image.height-h))
                self.placement = (x,y,x+w,y+h)
            elif x!=a and y!=b:
                fixed=self.mode=='shape' and self.tool_options.get('kind') in (_tr('正方形', 'Square'),_tr('正円', 'Circle'))
                self.placement = photo_tools.ratio_box((a,b),(x,y),1 if fixed else None,self.image.size)
            self.show_placement()
        elif self.start:
            if self.mode=='crop' and self.crop_shape.get()==_tr('自由選択', 'Freehand'):
                x,y = self.image_point(event.x,event.y,True)
                point = min(x,self.image.width-1),min(y,self.image.height-1)
                if point!=self.crop_points[-1]:
                    self.crop_points.append(point)
            self.outline(self.drag_box(event))

    def release(self,event):
        if self.drag_action:
            self.motion(event)
            if self.drag_action[0]=='crop_move':
                self.update_crop_clip()
            self.drag_action = None
            return
        if self.start is None:
            return
        box = self.drag_box(event)
        if self.mode=='crop' and self.crop_shape.get()==_tr('自由選択', 'Freehand'):
            self.motion(event)
            if len(set(self.crop_points))<3:
                self.clear_crop_box()
                return
            xs,ys = zip(*self.crop_points)
            box = min(xs),min(ys),min(self.image.width,max(xs)+1),min(self.image.height,max(ys)+1)
        self.start = None
        self.canvas.delete('guide')
        if box[0]==box[2] or box[1]==box[3]:
            if self.mode=='crop':
                self.clear_crop_box()
            return
        if self.mode=='crop':
            self.crop_box = box
            self.update_crop_clip()
            w,h = self.clip.size
            self.hint.set(f"{w} × {h}{_tr(' px を選択。小窓の切り抜き片を画像上へドラッグして貼り付けられます。', ' px selected. Drag the cropped piece from the tool onto the image to paste it.')}")
            self.display()
        elif self.mode=='shape':
            self.placement = box
            self.show_placement()

    def update_crop_clip(self):
        l,t,r,b = self.crop_box
        kind = self.crop_shape.get()
        points = self.crop_points if kind==_tr('自由選択', 'Freehand') else [(l,t),(r,b)]
        self.copy_to(selection(self.image,kind,points),'app')

    def crop_document(self):
        if self.crop_box:
            self.commit(self.clip)

    def paste_point(self,event):
        if self.clip is None or self.image is None:
            return None
        x = event.x_root - self.canvas.winfo_rootx()
        y = event.y_root - self.canvas.winfo_rooty()
        point = self.image_point(x,y)
        if point:
            return point[0]-self.clip.width//2,point[1]-self.clip.height//2

    def begin_paste(self,event):
        if self.clip is not None:
            self.reset_tool()
            self.crop_button.configure(state='disabled')
            self.hint.set(_tr('貼り付ける位置でマウスを離してください。', 'Release the mouse to place the image.'))

    def paste_motion(self,event):
        pos = self.paste_point(event)
        self.canvas.delete('guide')
        if pos:
            x,y = pos
            self.outline((x,y,x+self.clip.width,y+self.clip.height))

    def end_paste(self,event):
        self.canvas.delete('guide')
        pos = self.paste_point(event)
        if pos is None:
            self.end_tool()
        if pos:
            try:
                result = self.image.copy()
                result.alpha_composite(self.clip,dest=pos)
                self.commit(result)
            except Exception as e:
                self.error(e)

    def mark_dialog(self,mode):
        win = dialog(self.root,_tr('文字の設定', 'Text settings') if mode=='text' else _tr('図形の設定', 'Shape settings'))
        body = ttk.Frame(win,padding=10)
        body.pack()
        if mode=='text':
            ttk.Label(body,text=_tr('書き込む文字', 'Text to insert')).pack(anchor='w')
            entry = tk.Text(body,width=38,height=3)
            entry.pack(fill='x')
            if self.fonts is None:
                self.fonts = {_tr('標準フォント', 'Default font'):engine.default_font(),**engine.font_paths()}
            font = tk.StringVar(win,_tr('標準フォント', 'Default font'))
            FontPicker(body,font,self.fonts).pack(fill='x')
            row = ttk.Frame(body)
            row.pack(fill='x')
            ttk.Label(row,text=_tr('文字サイズ (px)', 'Text size (px)')).pack(side='left')
            size = tk.StringVar(win,'40')
            ttk.Entry(row,textvariable=size,width=5).pack(side='left')
        else:
            kind = tk.StringVar(win,_tr('四角', 'Rectangle'))
            ttk.Combobox(body,values=(_tr('四角', 'Rectangle'),_tr('正方形', 'Square'),_tr('円・楕円', 'Ellipse'),_tr('正円', 'Circle'),_tr('三角', 'Triangle')),textvariable=kind,state='readonly').pack(fill='x')
            filled = tk.BooleanVar(win,True)
            interior = ttk.Frame(body)
            interior.pack(anchor='w', pady=4)
            ttk.Radiobutton(interior, text=_tr('中を塗る', 'Fill interior'),
                            variable=filled, value=True).pack(side='left')
            ttk.Radiobutton(interior, text=_tr('中を透過', 'Transparent interior'),
                            variable=filled, value=False).pack(side='left', padx=(10, 0))
        colors = ttk.Frame(body)
        colors.pack(pady=6)
        fill = swatch(colors,_tr('文字色', 'Text color') if mode=='text' else _tr('塗り色', 'Fill color'),'#ffffff')
        border = swatch(colors,_tr('枠線色', 'Outline color'),'#202020')
        row = ttk.Frame(body)
        row.pack(fill='x')
        ttk.Label(row,text=_tr('枠線の太さ (px)', 'Outline width (px)')).pack(side='left')
        stroke = tk.StringVar(win,'2')
        ttk.Entry(row,textvariable=stroke,width=5).pack(side='left')
        def apply():
            try:
                width = int(stroke.get())
                if not 0 <= width <= 64:
                    raise ValueError(_tr('枠線の太さは0～64pxで指定してください。', 'Outline width must be 0–64 px.'))
                if mode=='text':
                    content = entry.get('1.0','end-1c')
                    pixels = int(size.get())
                    if not content.strip() or not 1<=pixels<=1000:
                        raise ValueError(_tr('文字と1～1000pxの文字サイズを指定してください。', 'Enter text and a font size of 1–1000 px.'))
                    self.tool_options = dict(text=content,font_path=self.fonts[font.get()],size=pixels,
                                             fill=fill.get(),outline=border.get(),stroke=width)
                else:
                    if width==0 and not filled.get():
                        raise ValueError(_tr('枠線のみの場合は1px以上を指定してください。', 'Use an outline width of at least 1 px for an unfilled shape.'))
                    self.tool_options = dict(kind=kind.get(),fill=fill.get() if filled.get() else None,
                                             outline=border.get() if width else None,thickness=width)
            except ValueError as e:
                mb.showerror(_tr('設定', 'Settings'),str(e),parent=win)
                return
            try:
                stamp = ops.text_stamp(**self.tool_options) if mode=='text' else None
            except Exception as e:
                mb.showerror(_tr('文字', 'Text'),str(e),parent=win)
                return
            win.destroy()
            self.select_mode(mode,_tr('画像をクリックして文字の左上を指定してください。', 'Click to place the top-left corner of the text.') if mode=='text'
                             else _tr('画像をドラッグして図形を置いてください。', 'Drag on the image to place a shape.'))
            self.stamp = stamp
        ttk.Button(body,text=_tr('画像上に配置する', 'Place on image'),command=apply).pack(pady=6)
