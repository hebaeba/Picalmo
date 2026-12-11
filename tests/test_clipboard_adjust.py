"""Clipboard payloads and live adjustment/copy/paste UI regression tests."""
import io
import sys
import time
import tkinter as tk
from tkinter import ttk
import unittest
from pathlib import Path
from unittest.mock import patch
from PIL import Image, BmpImagePlugin
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import image_clipboard as clip
import image_editor as ui
from region_tools import CopyWindow


def widgets(w):
    for child in w.winfo_children():
        yield child
        yield from widgets(child)


class ClipboardTests(unittest.TestCase):
    def test_payloads_and_read(self):
        im=Image.new('RGBA',(6,5),(255,0,0,128))
        im.putpixel((0,0),(0,0,0,0))
        png,dib=clip.clipboard_payloads(im)
        self.assertEqual(Image.open(io.BytesIO(png)).tobytes(),im.tobytes())
        bmp=BmpImagePlugin.DibImageFile(io.BytesIO(dib))
        self.assertEqual(bmp.size,im.size)
        self.assertEqual(bmp.getpixel((0,0)),(255,255,255))
        self.assertEqual(bmp.getpixel((1,1)),(255,127,127))
        with patch.object(clip.ImageGrab,'grabclipboard',return_value=im.copy()):
            self.assertEqual(clip.read_image().tobytes(),im.tobytes())
        for data in [None,['C:/photo.png']]:
            with patch.object(clip.ImageGrab,'grabclipboard',return_value=data):
                with self.assertRaises(ValueError): clip.read_image()


class GuiTests(unittest.TestCase):
    def setUp(self):
        try: self.root=tk.Tk()
        except tk.TclError: self.skipTest('display required')
        self.root.geometry('1000x700')
        self.addCleanup(self.root.destroy)
        page=ttk.Frame(self.root);page.pack(fill='both',expand=True)
        self.editor=ui.ImageEditor(type('App',(),{'root':self.root,'manual':lambda *_:None,'documents':type('Docs',(),{'shared_copy':None,'refresh_title':lambda *_:None})()})(),page)
        self.editor.image=Image.new('RGBA',(80,60),(100,80,60,255))
        self.editor.display();self.root.update()

    def button(self,win,label):
        return next(w for w in widgets(win) if isinstance(w,ttk.Button) and w.cget('text')==label)

    def dialog(self):
        return next(w for w in self.root.winfo_children() if isinstance(w,tk.Toplevel))

    def test_live_adjust(self):
        e=self.editor; original=e.image.tobytes()
        e.adjust_dialog();self.root.update();win=self.dialog()
        scales=[w for w in widgets(win) if isinstance(w,tk.Scale)]
        self.assertEqual(len(scales),5)
        self.assertTrue(all(int(w.cget('length'))==480 for w in scales))
        preview=next(w for w in widgets(win) if hasattr(w,'photo'))
        self.assertEqual(preview.photo._PhotoImage__photo.get(0,0),(100,80,60))
        scales[0].set(150)
        deadline=time.monotonic()+2
        while preview.photo._PhotoImage__photo.get(0,0)!=(150,120,90):
            self.assertLess(time.monotonic(),deadline)
            self.root.update();time.sleep(.01)
        self.assertEqual(e.image.tobytes(),original)
        scales[0].set(170);self.button(win,'キャンセル').invoke();self.root.update()
        self.assertEqual(e.image.tobytes(),original)
        e.adjust_dialog();self.root.update();win=self.dialog()
        next(w for w in widgets(win) if isinstance(w,tk.Scale)).set(150)
        self.button(win,'決定').invoke();self.root.update()
        self.assertEqual(e.image.getpixel((0,0)),(150,120,90,255))
        e.undo();self.assertEqual(e.image.tobytes(),original)

    def test_copy_and_paste(self):
        e=self.editor
        self.assertEqual(e.menu_commands['Ctrl+V'][0].entrycget(e.menu_commands['Ctrl+V'][1],'state'),'normal')
        external=Image.new('RGBA',(12,8),(255,0,0,128))
        with patch.object(clip,'read_image',return_value=external):
            e.paste_clip();self.root.update();win=self.dialog()
            self.assertEqual(str(self.button(win,'アプリ内').cget('state')),'disabled')
            self.button(win,'Windowsクリップボード').invoke();self.root.update()
        self.assertEqual(e.stamp.tobytes(),external.tobytes());self.assertIsNone(e.clip)
        e.finish_placement();self.assertNotEqual(e.image.getpixel((40,30)),(100,80,60,255));e.undo()
        tool=CopyWindow(e);self.root.update()
        self.button(tool.win,'画像全体をコピー').invoke();self.root.update()
        self.assertEqual(e.clip.tobytes(),e.image.tobytes());self.assertIsNot(e.clip,e.image)
        old=e.clip
        tool=CopyWindow(e);self.root.update();tool.points=[(1,2),(8,10)]
        tool.destination.set('clipboard')
        with patch.object(clip,'copy_image') as copy:
            self.button(tool.win,'コピー').invoke();self.root.update()
            stamp,hwnd=copy.call_args.args
            self.assertEqual(stamp.size,(7,8));self.assertEqual(hwnd,self.root.winfo_id())
        self.assertIs(e.clip,old)
        tool=CopyWindow(e);self.root.update();tool.points=[(0,0),(10,10)]
        self.button(tool.win,'コピー').invoke();self.root.update()
        self.assertEqual(e.clip.size,(10,10))
        e.paste_clip();self.root.update();self.button(self.dialog(),'アプリ内').invoke();self.root.update()
        self.assertEqual(e.stamp.size,(10,10))
        e.end_tool()

if __name__=='__main__': unittest.main()
