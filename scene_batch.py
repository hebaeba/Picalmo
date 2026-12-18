"""Copy chosen settings from the current scene in a single undoable change."""
import copy
import tkinter as tk
from tkinter import ttk, messagebox
import engine
from language import translate as tr

FIELDS = [
    (tr('切り替え効果・秒数・向き','Transition, time and direction'), ('transition','transition_sec','transition_dir')),
    (tr('時間固定・固定秒数','Duration lock and seconds'), ('fixed','seconds')),
    (tr('自動配分の重み','Timing weight'), ('weight',)),
    (tr('開始・終了静止','Start and end holds'), ('head','tail')),
    (tr('スキャン方向','Scan direction'), ('direction',)),
    (tr('表示方法・写真の収め方','Display mode and fit'), ('mode','fit')),
    (tr('緩やかに加減速','Ease in and out'), ('ease',)),
]


def updated(project,source,targets,keys):
    if not targets or not keys:
        raise ValueError(tr('対象と設定項目を選択してください。','Select scenes and settings.'))
    result=copy.deepcopy(project)
    for i in targets:
        scene=result['scenes'][i]
        for key in keys:
            scene[key]=source[key]
        if 'mode' in keys and source['mode']==engine.MODES[0]:
            scene['direction']=source['direction']
        if scene['mode']==engine.MODES[1] and len(scene['photos'])>1:
            raise ValueError(tr('複数枚のグループには「写真（ズーム・パン）」を適用できません。',
                                'Photo mode cannot be applied to a group of multiple photos.'))
    engine.plan(result)
    return result


def show(app,modal):
    source=app.read_scene()
    if not source:
        return
    app.stop()
    win=modal(app.root,tr('設定の一括適用','Apply settings to scenes'))
    panel=ttk.Frame(win,padding=12)
    panel.pack(fill='both',expand=True)
    ttk.Label(panel,text=tr('設定元：','Source: ')+source['name'],wraplength=590).pack(anchor='w')
    row=ttk.Frame(panel)
    row.pack(fill='both',expand=True,pady=8)
    left=ttk.LabelFrame(row,text=tr('適用先（Ctrl・Shiftで複数選択）','Targets (Ctrl/Shift for multiple)'),padding=6)
    left.pack(side='left',fill='both',expand=True)
    buttons=ttk.Frame(left)
    buttons.pack(side='bottom',fill='x')
    listing=tk.Listbox(left,selectmode='extended',exportselection=False,width=34,height=12)
    scroll=ttk.Scrollbar(left,command=listing.yview)
    scroll.pack(side='right',fill='y')
    listing.configure(yscrollcommand=scroll.set)
    listing.pack(side='left',fill='both',expand=True)
    for i,scene in enumerate(app.p['scenes'],1):
        listing.insert('end',f"{i}. {scene['name']}")
    listing.selection_set(0,'end')
    ttk.Button(buttons,text=tr('すべて選択','Select all'),command=lambda:listing.selection_set(0,'end')).pack(side='left')
    ttk.Button(buttons,text=tr('選択解除','Clear'),command=lambda:listing.selection_clear(0,'end')).pack(side='left')
    right=ttk.LabelFrame(row,text=tr('適用する項目','Settings'),padding=8)
    right.pack(side='left',fill='y',padx=(10,0))
    checks=[]
    for title,keys in FIELDS:
        value=tk.BooleanVar(win,not checks)
        checks.append((value,keys))
        ttk.Checkbutton(right,text=title,variable=value).pack(anchor='w',pady=2)
    ttk.Label(right,text=tr('静止・スキャンの表示方法には方向も含みます。','Still and Scan modes include the direction.'),wraplength=235).pack(anchor='w')
    def apply():
        keys=[key for var,fields in checks if var.get() for key in fields]
        try:
            result=updated(app.p,source,listing.curselection(),keys)
        except ValueError as error:
            messagebox.showerror(win.title(),str(error),parent=win)
            return
        win.destroy()
        app.p=result
        app.refresh(jump=True)
    ttk.Button(panel,text=tr('適用','Apply'),command=apply,style='Accent.TButton').pack(side='right')
    ttk.Button(panel,text=tr('キャンセル','Cancel'),command=win.destroy).pack(side='right',padx=5)
    win.bind('<Escape>',lambda _:win.destroy())
    return listing,checks,apply
