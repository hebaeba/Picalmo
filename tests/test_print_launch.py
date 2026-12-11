"""Exercise the native layout and spool path with a deterministic printer."""
from pathlib import Path
import sys
import tempfile
import tkinter as tk
import unittest
from unittest.mock import patch
from PIL import Image
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from photo_print import PrintWindow


class TestPrinter:
    name='Test'
    area=(180.,270.)
    paper=(210.,297.)
    offset=(12.,10.)
    def __init__(self,owner):
        self.pages=[]
    def setup(self,default=False):
        return True
    def close(self):
        pass
    def print_pages(self,title,pages):
        self.pages=list(pages)


class PrintTests(unittest.TestCase):
    def test_two_photos(self):
        try:
            root=tk.Tk()
        except tk.TclError:
            self.skipTest('display required')
        self.addCleanup(root.destroy)
        with patch('photo_print.Printer',TestPrinter),tempfile.TemporaryDirectory() as folder:
            p=PrintWindow(root,Image.new('RGBA',(100,50),'red'),'first')
            root.update()
            p.unit.set('%')
            p.value.set('50')
            self.assertEqual(p.pictures[0].width,90)
            source=Path(folder)/'blue.png'
            Image.new('RGBA',(50,100),'blue').save(source)
            with patch('photo_print.filedialog.askopenfilenames',return_value=[str(source)]):
                p.add_files()
            p.unit.set('mm')
            p.value.set('45')
            obj=p.pictures[1]
            def event(x,y):
                return type('Event',(),{'x':p.left+x*p.scale,'y':p.top+y*p.scale})()
            for sx,sy in ((1,1),(-1,-1),(1,-1),(-1,1)):
                x=obj.x+(obj.width if sx>0 else 0)
                y=obj.y+(obj.height if sy>0 else 0)
                width=obj.width
                p.press(event(x,y))
                p.motion(event(x-sx*2,y-sy*4))
                self.assertAlmostEqual(float(p.value.get()),width-2)
                p.release(event(x-sx*2,y-sy*4))
            self.assertAlmostEqual(obj.width,37)
            p.unit.set('%')
            p.sync_value()
            x,y=obj.x+obj.width,obj.y+obj.height
            p.press(event(x,y))
            p.release(event(x+8,y+16))
            self.assertAlmostEqual(float(p.value.get()),100*45/135,places=2)
            self.assertEqual(p.pictures[0].width,90)
            p.press(event(obj.x+12,obj.y+12))
            p.release(event(24,193))
            self.assertAlmostEqual(obj.x,12)
            self.assertAlmostEqual(obj.y,180)
            self.assertEqual(str(p.print_btn.cget('state')),'normal')
            p.print_job()
            sheet=p.printer.pages[0]
            self.assertEqual(sheet.getpixel((round(13/180*sheet.width),round(183/270*sheet.height))),(0,0,255))
            p.remove()
            self.assertEqual(len(p.pictures),1)

if __name__=='__main__':
    unittest.main()
