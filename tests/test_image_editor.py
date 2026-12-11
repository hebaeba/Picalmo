"""Check geometry, alpha, lettering, and non-destructive batch output."""
import sys
import tempfile
import unittest
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import image_ops as ops


class EditingTests(unittest.TestCase):
    def setUp(self):
        self.image = Image.new('RGBA',(80,40),(10,20,60,128))
        ImageDraw.Draw(self.image).rectangle((10,5,40,25),fill=(190,130,100,255))

    def test_adjust(self):
        original = self.image.tobytes()
        neutral = [100,100,0,100,0]
        self.assertEqual(ops.adjust(self.image,neutral).tobytes(),original)
        for n,value in enumerate([180,180,3,200,90]):
            values = neutral.copy()
            values[n] = value
            result = ops.adjust(self.image,values)
            self.assertNotEqual(result.tobytes(),original)
            self.assertEqual(result.getchannel('A').tobytes(),self.image.getchannel('A').tobytes())
        self.assertEqual(self.image.tobytes(),original)

    def test_sizes(self):
        self.assertEqual(ops.target_size((1600,900),'px',800,600,True),(800,450))
        self.assertEqual(ops.target_size((400,800),'px',800,600,False),(800,600))
        self.assertEqual(ops.target_size((400,800),'%',12.5,'',True),(50,100))
        for invalid in [0,-4,'bad',float('inf')]:
            with self.assertRaises(ValueError):
                ops.target_size((400,800),'%',invalid,'',True)

    def test_transforms_and_shapes(self):
        self.assertEqual(ops.rotate(self.image,90).tobytes(),self.image.transpose(Image.Transpose.ROTATE_270).tobytes())
        angled = ops.rotate(self.image,-30)
        self.assertGreater(angled.height,self.image.height)
        self.assertEqual(angled.getpixel((0,0))[3],0)
        for name in ['四角','円・楕円','三角']:
            outline = ops.shape(self.image,(5,5,35,35),name,None,'red',2)
            self.assertEqual(outline.getpixel((20,20)),self.image.getpixel((20,20)))
            filled = ops.shape(self.image,(5,5,35,35),name,'blue','red',2)
            self.assertEqual(filled.getpixel((20,20)),(0,0,255,255))
            self.assertFalse(ImageChops.difference(filled,outline).convert('RGB').getbbox() is None)
        stamp = ops.text_stamp('AB\nC','',12,'white','black',1)
        self.assertTrue(stamp.getbbox())

    def test_linked_size(self):
        self.assertEqual(ops.linked_size((1600,900),'w',800),(800,450))
        self.assertEqual(ops.linked_size((1600,900),'h',225),(400,225))
        self.assertEqual(ops.linked_size((400,800),'w',800),(800,1600))

    def test_formats_and_collisions(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            base = folder/'素材.png'
            ops.save_image(self.image,base)
            with self.assertRaises(FileExistsError):
                ops.save_image(self.image,base)
            path = ops.suggested_path(base)
            self.assertEqual(path.name,'素材(1).png')
            ops.save_image(self.image,path)
            self.assertEqual(ops.suggested_path(base).name,'素材(2).png')
            image = self.image.copy()
            image.putpixel((0,0),(0,0,0,0))
            for ext in ['png','gif','webp']:
                path = folder/('透明.'+ext)
                ops.save_image(image,path)
                decoded = ops.read_image(path)
                self.assertEqual(decoded.getpixel((0,0))[3],0)
                self.assertEqual(decoded.getpixel((1,0))[3],255 if ext=='gif' else 128)
            jpeg = folder/'素材.jpg'
            opaque = image.copy()
            opaque.putalpha(255)
            ops.save_image(opaque,jpeg)
            before = jpeg.read_bytes()
            with self.assertRaises(ValueError):
                ops.save_image(image,jpeg,True)
            self.assertEqual(jpeg.read_bytes(),before)
            self.assertEqual(ops.read_image(base).tobytes(),self.image.tobytes())


if __name__=='__main__':
    unittest.main()
