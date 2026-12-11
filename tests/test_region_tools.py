import sys
import unittest
from pathlib import Path

from PIL import Image
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import region_ops as ops


class RegionTests(unittest.TestCase):
    def test_join_positions_and_padding(self):
        a=Image.new('RGBA',(12,10),'red')
        b=Image.new('RGBA',(3,6),'blue')
        for side,coord,size in [('left',(0,7),(15,13)),('right',(12,7),(15,13)),
                                ('top',(7,0),(12,16)),('bottom',(7,10),(12,16))]:
            out=ops.join(a,b,side,7)
            self.assertEqual(out.size,size)
            self.assertEqual(out.getpixel(coord),(0,0,255,255))
            self.assertIn(0,out.getchannel('A').getextrema())
        self.assertEqual(ops.join(a,b,'right',-3).size,(15,13))

    def test_split_preserves_pixels(self):
        boxes=ops.split_boxes((13,9),[0,2,8,8,13],[1,6])
        self.assertEqual(len(boxes),9)
        src=Image.effect_noise((13,9),50).convert('RGBA')
        whole=Image.new('RGBA',src.size)
        for box in boxes: whole.paste(src.crop(box),box)
        self.assertEqual(src.tobytes(),whole.tobytes())

    def test_curl_and_transparency(self):
        src=Image.new('RGBA',(90,70),(10,60,120,210))
        before=src.tobytes()
        for x,y in [(0,0),(90,0),(0,70),(90,70)]:
            end=(30 if x==0 else 60,25 if y==0 else 45)
            out=ops.page_curl(src,(x,y),end)
            self.assertEqual(out.getpixel((min(x,89),min(y,69)))[3],0)
            self.assertEqual(out.getpixel((89 if x==0 else 0,69 if y==0 else 0)),(10,60,120,210))
            self.assertGreater(out.getchannel('R').getextrema()[1],100)
        self.assertEqual(src.tobytes(),before)

    def test_paint_erase(self):
        im=Image.new('RGBA',(15,15),'white')
        ops.paint(im,'塗りつぶし','ペン',[(5,0),(5,14)],1,'#aa0000')
        ops.paint(im,'消しゴム','同じ色の連続領域',[(0,0)],1,'black')
        self.assertEqual(im.getpixel((4,7))[3],0)
        self.assertEqual(im.getpixel((6,7))[3],255)
        ops.paint(im,'消しゴム','ペン',[(10,8)],5,'black')
        self.assertEqual(im.getpixel((8,8))[3],0)
        ops.paint(im,'塗りつぶし','画像全体',[],1,'#00ff00')
        self.assertEqual(im.getpixel((0,0)),(0,255,0,255))
        ops.paint(im,'消しゴム','画像全体',[],1,'black')
        self.assertIsNone(im.getbbox())

    def test_masked_copy_and_paste(self):
        im=Image.new('RGBA',(20,20),(200,0,0,128))
        for kind,points in [('四角',[(16,16),(2,2)]),('円・楕円',[(16,16),(2,2)]),
                            ('自由選択',[(8,2),(16,16),(2,16)])]:
            clip=ops.selection(im,kind,points)
            if kind!='四角':
                self.assertEqual(clip.getpixel((0,0))[3],0)
            self.assertEqual(clip.getchannel('A').getextrema()[1],128)
            background=Image.new('RGBA',(20,20),'white')
            background.alpha_composite(clip,(1,1))
            if kind!='四角':
                self.assertEqual(background.getpixel((1,1)),(255,255,255,255))
        with self.assertRaises(ValueError): ops.selection(im,'自由選択',[(3,3)]*3)


if __name__=='__main__':
    unittest.main()
