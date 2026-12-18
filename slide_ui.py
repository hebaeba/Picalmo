"""Slideshow studio. Project commands, preview and contextual scene controls."""
import tkinter as tk
from tkinter import ttk
from pathlib import Path
from PIL import ImageTk
import album,engine as E,studio,shortcuts,movie_tools,title_cards,scene_batch
from language import translate as t
from workspace_style import STAGE,PAPER,INK

def thumb(a,s):
    pic=s['photos'][0]
    key=(pic.get('path'),pic.get('rotation'),pic.get('mirror'),pic.get('text'),pic.get('paper'),pic.get('ink'),str(pic.get('crop')))
    if key not in a.scenes_cache:
        try:
            if pic.get('card'):
                im=E.load_photo(pic)
                im.thumbnail((72,44))
            else:im=album.thumbnail(pic['path'],'image',(72,44),pic.get('rotation',0),pic.get('mirror',False))
            a.scenes_cache[key]=ImageTk.PhotoImage(im,master=a.tree)
        except Exception:return ''
    a.next_cache[key]=a.scenes_cache[key]
    return a.scenes_cache[key]

def build(a,modal,tooltip,dnd):
    parent=a.slide_page
    def toggle():
        if str(host) in a.main.panes():a.main.forget(host)
        else:a.main.add(host,weight=0)
    bar=ttk.Frame(parent,padding=(8,6));bar.pack(fill='x')
    def b(f,label,cmd,side='left',accent=False):
        w=ttk.Button(f,text=label,command=cmd,style='Accent.TButton' if accent else 'TButton')
        w.pack(side=side,padx=2)
        return w
    a.slide_keys={'Ctrl+N':a.new,'Ctrl+O':a.open,'Ctrl+S':a.save,'Insert':a.add_single,
                  'Ctrl+Z':lambda:a.restore(),'Ctrl+Y':lambda:a.restore(True),'Ctrl+E':a.export}
    studio.menu(bar,t('ファイル','File'),[(t('新規（出力サイズ）','New (output size)'),a.new,'Ctrl+N'),
        (t('開く','Open'),a.open,'Ctrl+O'),(t('編集を保存','Save project'),a.save,'Ctrl+S'),
        (t('素材一括保存','Pack project'),a.bundle),None,(t('静止画の保存','Save frame'),lambda:movie_tools.still(a)),
        (t('MP4を作成','Create MP4'),a.export,'Ctrl+E')])
    edits=[(t('上へ','Move up'),lambda:a.move(-1)),(t('下へ','Move down'),lambda:a.move(1)),
           (t('削除','Remove'),a.delete),(t('複製','Duplicate'),a.duplicate),
           (t('グループ分割','Split group'),a.split_dialog),(t('設定の一括適用','Batch settings'),lambda:scene_batch.show(a,modal)),
           (t('タイトル・終了画面を編集','Edit selected card'),lambda:title_cards.show(a,modal))]
    studio.menu(bar,t('編集','Edit'),edits+[None,(t('選択写真を画像編集で開く','Edit selected photo'),lambda:a.send_to('slide','editor')),
        (t('全写真をアルバムに追加','Send all photos to album'),lambda:a.send_to('slide','album'))])
    add=[(t('写真追加','Add photos'),a.add_single,'Insert'),(t('連結グループ追加','Add group'),a.add_group),
         (t('連結済画像追加','Add panorama'),a.add_joined),None,
         (t('先頭にタイトルを追加','Insert title at start'),lambda:title_cards.show(a,modal,'title')),
         (t('末尾に終了画面を追加','Append ending'),lambda:title_cards.show(a,modal,'end'))]
    studio.menu(bar,t('素材','Media'),add+[edits[-1],None,(t('グループに写真を追加','Add to group'),a.add_to_group),(t('字幕一覧','Captions'),a.all_captions)])
    studio.menu(bar,t('動画設定','Movie'),[(t('BGM・時間・音量','Music and duration'),a.change_bgm),
        (t('BGM・出力設定','Audio and output'),a.audio),(t('出力容量の予測','Estimate file size'),lambda:movie_tools.predict(a,modal)),
        None,(t('選択素材をループ再生','Loop selection'),a.play_selected),(t('マーカー追加','Add marker'),a.add_marker),
        (t('マーカー一覧','Markers'),a.markers),(t('設定欄の表示・非表示','Toggle sidebar'),toggle)])
    a.add_help(bar,parent,'Slideshow.html',shortcuts.SLIDE)
    b(bar,t('作業終了','Finish'),a.finish_slide,'right')
    b(bar,t('編集を保存','Save project'),a.save,'right')
    a.redo_btn=b(bar,t('↷ やり直す','↷ Redo'),lambda:a.restore(True),'right')
    a.undo_btn=b(bar,t('↶ 取り消す','↶ Undo'),lambda:a.restore(),'right')
    a.bgm=tk.StringVar()
    a.main=ttk.Panedwindow(parent,orient='horizontal')
    a.main.pack(fill='both',expand=True)
    left=ttk.Frame(a.main,width=294,padding=7);left.pack_propagate(False)
    center=tk.Frame(a.main,bg=STAGE,padx=12,pady=10,width=350);center.pack_propagate(False)
    host=ttk.Frame(a.main,width=310);host.pack_propagate(False)
    a.main.add(left,weight=0);a.main.add(center,weight=1);a.main.add(host,weight=0)
    row=ttk.Frame(left);row.pack(fill='x',pady=(0,6))
    ttk.Label(row,text=t('素材一覧','Scenes'),style='Heading.TLabel').pack(side='left')
    a.add_buttons=[studio.menu(row,t('＋ 追加','＋ Add'),add,'right','TMenubutton')]
    low=ttk.Frame(left);low.pack(side='bottom',fill='x',pady=4)
    studio.menu(low,t('選択素材の操作','Scene actions'),edits)
    a.group=ttk.Frame(left)
    row=ttk.Frame(a.group);row.pack(fill='x')
    ttk.Label(row,text=t('グループ内の写真','Photos in group')).pack(side='left')
    studio.menu(row,t('操作','Actions'),[(t('追加','Add'),a.add_to_group),(t('上へ','Up'),lambda:a.move_photo(-1)),
        (t('下へ','Down'),lambda:a.move_photo(1)),(t('削除','Remove'),a.delete_photo),
        (t('字幕編集','Edit caption'),a.caption_dialog)],'right')
    a.photos=ttk.Treeview(a.group,columns=('caption',),show='tree',selectmode='browse',height=4)
    a.photos.column('#0',width=135);a.photos.column('caption',width=80)
    ps=ttk.Scrollbar(a.group,command=a.photos.yview);ps.pack(side='right',fill='y')
    a.photos.configure(yscrollcommand=ps.set);a.photos.pack(fill='both',expand=True)
    a.photos.bind('<Double-1>',lambda _:a.caption_dialog())
    a.photos.bind('<ButtonPress-1>',a.photo_drag_start);a.photos.bind('<ButtonRelease-1>',a.photo_drag_end)
    a.scenes_cache={}
    a.tf=tf=ttk.Frame(left);tf.pack(fill='both',expand=True)
    tree=a.tree=ttk.Treeview(tf,columns=('n','time','end'),displaycolumns=('time',),show='tree',
                            style='Scene.Treeview',selectmode='browse',height=5)
    tree.column('#0',width=181,minwidth=90);tree.column('time',width=64,stretch=False,anchor='e')
    sc=ttk.Scrollbar(tf,command=tree.yview);sc.pack(side='right',fill='y')
    tree.configure(yscrollcommand=sc.set);tree.pack(fill='both',expand=True)
    tree.bind('<<TreeviewSelect>>',a.select);tree.bind('<ButtonPress-1>',a.drag_start);tree.bind('<ButtonRelease-1>',a.drag_end)
    if dnd and hasattr(tree,'drop_target_register'):
        tree.drop_target_register(dnd);tree.dnd_bind('<<Drop>>',a.drop_files)
        a.photos.drop_target_register(dnd);a.photos.dnd_bind('<<Drop>>',lambda e:a.drop_files(e,True))
    a.status=tk.StringVar()
    a.clock_label=tk.StringVar(value='00:00 / 00:00')
    a.audio_on=tk.BooleanVar(value=True)
    a.pos=tk.DoubleVar(value=0)
    tk.Label(center,text=t('プレビュー','Preview'),font=('TkDefaultFont',12,'bold'),bg=STAGE,fg='white').pack(anchor='w')
    tk.Label(center,textvariable=a.bgm,bg=STAGE,fg='#cde4db',anchor='w').pack(fill='x',pady=(0,4))
    controls=tk.Frame(center,bg=STAGE);controls.pack(fill='x',side='bottom')
    a.preview=tk.Canvas(center,bg=STAGE,height=1,width=1,highlightthickness=0)
    a.preview.pack(fill='both',expand=True)
    a.preview.bind('<Configure>',lambda _:a.show_frame())
    a.slider=ttk.Scale(controls,from_=0,to=1,variable=a.pos,command=a.seek)
    a.slider.pack(fill='x',pady=8)
    a.slider.bind('<ButtonPress-1>',lambda _:a.stop());a.slider.bind('<ButtonRelease-1>',lambda _:a.show_frame())
    row=tk.Frame(controls,bg=STAGE);row.pack(fill='x')
    clock=tk.Label(row,textvariable=a.clock_label,fg='white',bg=STAGE)
    clock.pack(side='left')
    def fit_clock(event):
        side='top' if event.width<sum(w.winfo_reqwidth()+5 for w in row_play.winfo_children()) else 'left'
        if clock.pack_info()['side']!=side:clock.pack(side=side,anchor='w')
    row_play=row
    row.bind('<Configure>',fit_clock)
    b(row,t('静止画を保存','Save frame'),lambda:movie_tools.still(a),'right')
    b(row,t('先頭','First'),lambda:a.jump(0))
    b(row,t('再生','Play'),a.play,accent=True);b(row,t('停止','Stop'),a.stop)
    a.timeline=tk.Canvas(controls,height=52,width=1,bg='#e8f3f0',highlightthickness=0)
    a.timeline.pack(fill='x',pady=10);a.timeline.bind('<Configure>',lambda _:a.draw_timeline());a.timeline.bind('<Button-1>',a.timeline_click)
    row=tk.Frame(controls,bg=STAGE);row.pack(fill='x')
    tk.Checkbutton(row,text='BGM',variable=a.audio_on,command=a.stop,bg=STAGE,fg='white',selectcolor='#175746').pack(side='left')
    b(row,t('BGM・時間設定','Music / time'),a.change_bgm,'right')
    studio.menu(row,t('再生設定','Playback'),[(t('選択素材ループ','Loop selection'),a.play_selected),
       (t('マーカー追加','Add marker'),a.add_marker),(t('マーカー一覧','Markers'),a.markers)],style='TMenubutton')
    f=a.prop=studio.scroll_panel(host)
    studio.heading(f,t('選択素材の設定','Scene settings'))
    a.v={};a.rows={};a.controls=[]
    a.fixed=tk.BooleanVar();a.ease=tk.BooleanVar();a.advanced=tk.BooleanVar()
    fields=[('name',t('素材名','Name'),None),('direction',t('スキャン方向','Direction'),E.SCAN_DIRECTIONS),('mode',t('表示方法','Mode'),E.MODES),
        ('fit',t('収め方','Photo fit'),E.FITS),('seconds',t('固定秒数','Seconds'),None),('transition',t('切り替え','Transition'),E.EFFECTS),
        ('transition_sec',t('切替秒数','Duration (s)'),None),('transition_dir',t('切替の向き','Direction'),E.DIRS),
        ('weight',t('配分の重み','Weight'),None),('head',t('開始静止 (秒)','Start hold (s)'),None),('tail',t('終了静止 (秒)','End hold (s)'),None)]
    f.columnconfigure(0,weight=1)
    # The title was packed above. All fields share a separate grid.
    grid=ttk.Frame(f,style='Paper.TFrame');grid.pack(fill='x');grid.columnconfigure(1,weight=1)
    for n,(key,label,choices) in enumerate(fields):
        v=a.v[key]=tk.StringVar()
        r=2*n
        lab=ttk.Label(grid,text=label,style='Paper.TLabel')
        lab.grid(row=r,column=0,sticky='w',padx=(0,6),pady=8)
        ctl=ttk.Combobox(grid,values=choices,state='readonly',textvariable=v,width=9) if choices else ttk.Entry(grid,textvariable=v,width=9)
        ctl.grid(row=r,column=1,sticky='ew',ipady=3,pady=5)
        a.controls.append(ctl);a.rows[key]=(lab,ctl)
        if key=='transition':a.effect_combo=ctl;a.effect_tooltip=tooltip(ctl,v,lab)
    a.mode_combo=a.rows['mode'][1];a.direction_combo=a.rows['direction'][1]
    a.direction_combo.bind('<<ComboboxSelected>>',a.direction_changed)
    a.mode_combo.bind('<<ComboboxSelected>>',lambda _:update(a))
    a.effect_combo.bind('<<ComboboxSelected>>',lambda _:update(a),add='+')
    ttk.Checkbutton(grid,text=t('時間固定','Lock duration'),variable=a.fixed,style='Paper.TCheckbutton',command=lambda:update(a)).grid(row=7,columnspan=2,sticky='w',pady=5)
    a.rows['seconds'][1].bind('<KeyRelease>',lambda _:a.fixed.set(True))
    a.ease_box=ttk.Checkbutton(grid,text=t('緩やかに加減速','Ease in and out'),variable=a.ease,style='Paper.TCheckbutton')
    a.ease_box.grid(row=22,columnspan=2,sticky='w')
    a.card_btn=ttk.Button(grid,text=t('タイトル・終了画面を編集','Edit card'),command=lambda:title_cards.show(a,modal))
    a.card_btn.grid(row=1,columnspan=2,sticky='ew')
    a.range_btn=ttk.Button(grid,text=t('開始・終了範囲','Camera frames'),command=a.camera_dialog)
    a.range_btn.grid(row=5,columnspan=2,sticky='ew',pady=4)
    a.pause_btn=ttk.Button(grid,text=t('停止位置・秒数','Pause points'),command=a.pause_dialog)
    a.pause_btn.grid(row=6+1+2,columnspan=2,sticky='ew')
    studio.rule(f)
    row=ttk.Frame(f,style='Paper.TFrame');row.pack(fill='x')
    studio.menu(row,t('字幕','Captions'),[(t('字幕編集','Edit caption'),a.caption_dialog),(t('字幕一覧','Captions list'),a.all_captions),
                (t('グループ字幕','Group captions'),lambda:a.extra_caption(True)),(t('写真の追加字幕','Additional photo captions'),lambda:a.extra_caption(False))],style='TMenubutton')
    ttk.Checkbutton(row,text=t('詳細設定','Advanced'),variable=a.advanced,command=lambda:update(a),style='Paper.TCheckbutton').pack(side='right')
    ttk.Button(f,text=t('設定を適用','Apply settings'),command=a.apply,style='Accent.TButton').pack(fill='x',pady=10)
    a.equal_btn=ttk.Button(f,text=t('同じ速度に戻す','Reset speed'),command=a.equal_speed)
    foot=ttk.Frame(parent,padding=(12,8));foot.pack(side='bottom',fill='x',before=a.main)
    a.export_label=tk.StringVar()
    a.outbutton=b(foot,t('MP4を作成','Create MP4'),a.export,'right',True)
    b(foot,t('出力容量を予測','Estimate file size'),lambda:movie_tools.predict(a,modal),'right')
    a.prog=ttk.Progressbar(foot,length=130)
    a.cancel_btn=ttk.Button(foot,text=t('中止','Cancel'),command=a.cancel_export)
    a.render_label=ttk.Label(foot,textvariable=a.export_label)
    ttk.Label(foot,textvariable=a.status,width=1).pack(side='left',fill='x',expand=True)
    def rendering(*_):
        for w in (a.cancel_btn,a.prog,a.render_label):
            if a.render_busy:w.pack(side='right',padx=4)
            else:w.pack_forget()
    a.export_label.trace_add('write',rendering)

def update(a):
    s=a.current()
    mode=a.v['mode'].get()
    moving=mode in (E.MOVE,E.MODES[1])
    scan=mode==E.MODES[0]
    advanced=a.advanced.get()
    transition=a.v['transition'].get() not in ('',E.EFFECTS[0])
    visible={'fit':mode==E.MODES[1],'transition_sec':transition,'transition_dir':transition and advanced,
             'weight':advanced and not a.fixed.get(),'head':advanced and (moving or scan),'tail':advanced and (moving or scan)}
    for key,show in visible.items():
        for w in a.rows[key]:w.grid() if show else w.grid_remove()
    for w,show in [(a.range_btn,moving),(a.pause_btn,scan),(a.ease_box,advanced and moving),
                   (a.card_btn,s and s['photos'][0].get('card'))]:
        w.grid() if show else w.grid_remove()
    if scan and advanced:a.equal_btn.pack(fill='x')
    else:a.equal_btn.pack_forget()
    if s and len(s['photos'])>1:a.group.pack(side='bottom',fill='x',before=a.tf)
    else:a.group.pack_forget()
