"""Check image geometry, local damage repair and alpha preservation."""
from pathlib import Path
import sys
import unittest
from PIL import Image, ImageDraw

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from photo_tools import correct_color, heal_stroke, ratio_box, tilt_plane, straighten


class PhotoTests(unittest.TestCase):
    def test_perspective(self):
        im=Image.new('RGBA',(20,15),'red')
        ImageDraw.Draw(im).rectangle((2,3,13,10),fill='blue')
        self.assertIs(tilt_plane(im,0,0),im)
        out=tilt_plane(im,.42,-.26)
        self.assertEqual(out.size,im.size)
        self.assertEqual(out.getchannel('A').getextrema(),(0,255))
        self.assertNotEqual(out.tobytes(),tilt_plane(im,-.42,.26).tobytes())

    def test_heal(self):
        im=Image.new('RGBA',(100,70),(40,80,160,121))
        ImageDraw.Draw(im).line((25,20,60,20),fill=(255,255,255,121),width=2)
        heal_stroke(im,[(25,20),(60,20)],6)
        self.assertLess(max(abs(x-y) for x,y in zip(im.getpixel((40,20)),(40,80,160,121))),6)
        self.assertEqual(im.getpixel((40,5)),(40,80,160,121))

    def test_balance(self):
        im=Image.new('RGBA',(25,20),(150,100,50,160))
        self.assertEqual(correct_color(im,False,(150,100,50)).getpixel((0,0)),(100,100,100,160))
        self.assertEqual(correct_color(im,True,None).getchannel('A').tobytes(),im.getchannel('A').tobytes())

    def test_crop_and_rotation(self):
        self.assertEqual(ratio_box((5,80),(150,2),2,(100,100)),(5,32,100,80))
        im=Image.new('RGBA',(200,100),'blue')
        self.assertEqual(straighten(im,12,False).getpixel((0,0))[3],0)
        self.assertEqual(straighten(im,12,True).getchannel('A').getextrema(),(255,255))

if __name__=='__main__':
    unittest.main()
