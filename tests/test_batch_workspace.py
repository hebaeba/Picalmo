"""Exercise the inline workspace using a real Tk root (requires a display)."""
import sys
import tempfile
import time
import tkinter as tk
from tkinter import ttk
from pathlib import Path
from unittest.mock import patch
from PIL import Image
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import Picalmo as app_module
import image_editor as ui
import image_ops as ops


def widgets(widget):
    for child in widget.winfo_children():
        yield child
        yield from widgets(child)


def wait(root,condition):
    limit=time.monotonic()+5
    while not condition():
        assert time.monotonic()<limit,'GUI did not finish'
        root.update()
        time.sleep(.01)
    root.update()


def test():
    with tempfile.TemporaryDirectory() as directory:
        base=Path(directory)
        a,b=base/'landscape.png',base/'portrait.png'
        im=Image.new('RGBA',(400,200),'blue');im.paste('red',(0,0,200,100));im.save(a)
        Image.new('RGBA',(200,400),'green').save(b)
        before=a.read_bytes(),b.read_bytes()
        folder=base/'output';folder.mkdir()
        root=tk.Tk()
        try:
            app=app_module.App(root);app.tabs.select(app.image_page);root.update()
            editor=app.image_editor
            editor.image=im.copy();editor.path=a;editor.dirty=True;editor.display()
            old_image=editor.image
            with patch.object(ui.fd,'askopenfilenames',return_value=(str(a),str(b))):
                editor.size_dialog(True)
            root.update()
            panel=editor.batch_panel
            assert panel.master==app.image_page and panel.winfo_ismapped()
            assert not editor.single_panel.winfo_ismapped()
            assert not any(isinstance(w,tk.Toplevel) for w in root.winfo_children())
            all_widgets=list(widgets(panel))
            tree=next(w for w in all_widgets if isinstance(w,ttk.Treeview))
            def button(label):return next(w for w in all_widgets if isinstance(w,ttk.Button) and str(w.cget('text')).partition('\n')[0]==label)
            wait(root,lambda:all(tree.item(i,'image') for i in ('0','1')))
            original_thumb=tree.item('0','image')
            assert tree.item('0','values')==('0°','400 × 200','400 × 200')
            button('右90°').invoke();root.update()
            assert tree.item('0','image')!=original_thumb
            assert tree.item('0','values')==('90°','200 × 400','200 × 400')
            tree.selection_set('1');root.update();button('左90°').invoke();root.update()
            assert tree.item('1','values')==('270°','400 × 200','400 × 200')
            entry=next(w for w in all_widgets if isinstance(w,ttk.Entry) and str(w.cget('state'))=='normal')
            entry.delete(0,'end');entry.insert(0,'120');root.update()
            assert tree.item('0','values')[-1]=='60 × 120' and tree.item('1','values')[-1]=='120 × 60'
            app.tabs.select(app.album_page);root.update();app.tabs.select(app.image_page);root.update()
            assert tree.item('0','values')[0]=='90°'
            with patch.object(ui.fd,'askdirectory',return_value=str(folder)):
                panel.focus_force();root.update();panel.event_generate('<Control-s>')
                wait(root,lambda:not editor.busy)
            assert editor.batch_panel is panel
            assert ops.read_image(folder/a.name).size==(60,120)
            assert ops.read_image(folder/b.name).size==(120,60)
            assert ops.read_image(folder/a.name).getpixel((50,10))==(255,0,0,255)
            assert (a.read_bytes(),b.read_bytes())==before
            with patch.object(ui.fd,'askopenfilenames',return_value=()):panel.event_generate('<Control-o>')
            assert editor.batch_panel is panel
            button('通常の画像編集に戻る').invoke();root.update()
            assert editor.batch_panel is None and editor.single_panel.winfo_ismapped()
            assert editor.image is old_image and editor.dirty
            # Immediate reselect/return also cancels thumbnail work safely.
            with patch.object(ui.fd,'askopenfilenames',return_value=(str(a),str(b))):
                editor.batch_dialog();editor.batch_dialog();editor.close_batch()
            root.update()
        finally:
            root.destroy()

if __name__=='__main__':test();print('PASS: inline thumbnails, rotation, sizes, tab switching, saving, return and reselect')
