import sys
import tempfile
import unittest
from pathlib import Path
from PIL import Image
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import image_ops as ops

class BatchResizeTests(unittest.TestCase):
    def test_sizes(self):
        args=('px','1200','',False)
        for original,expected in [((4000,3000),(1200,900)),((3000,4000),(900,1200)),((800,800),(1200,1200)),((1,4000),(1,1200))]:
            self.assertEqual(ops.batch_size(original,args,'long'),expected)
        self.assertEqual(ops.batch_size((400,800),('px',300,200,False),'w'),(300,600))
        self.assertEqual(ops.batch_size((400,800),('px',300,200,False),'h'),(100,200))
        self.assertEqual(ops.batch_size((400,800),('px',300,200,False)),(300,200))
        self.assertEqual(ops.batch_size((400,800),('%',50,'',False)),(200,400))
        for v in ('0','-1','abc','1.5'):
            with self.assertRaises(ValueError): ops.batch_size((400,800),('px',v,'',False),'long')
    def test_rotation_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            source=Path(tmp)/'元.png'; target=Path(tmp)/'保存.png'
            im=Image.new('RGBA',(80,40),'blue'); im.paste('red',(0,0,40,20)); im.save(source)
            original=source.read_bytes()
            for turns in range(4):
                expected=im.rotate(-90*turns,expand=True)
                result=ops.prepare_batch_image(source,turns,('%',100,'',False))
                self.assertEqual(result.size,expected.size)
                self.assertEqual(result.tobytes(),expected.tobytes())
            result=ops.prepare_batch_image(source,1,('px',40,'',False),'long')
            ops.save_image(result,target)
            saved=ops.read_image(target)
            self.assertEqual(saved.size,(20,40))
            self.assertEqual(saved.getpixel((17,3)),(255,0,0,255))
            self.assertEqual(source.read_bytes(),original)
    def test_exif(self):
        with tempfile.TemporaryDirectory() as tmp:
            source=Path(tmp)/'exif.jpg'
            im=Image.new('RGB',(80,40),'red'); exif=im.getexif(); exif[274]=6; im.save(source,exif=exif)
            self.assertEqual(ops.oriented_size(source),(40,80))
            self.assertEqual(ops.prepare_batch_image(source,1,('px',40,'',False),'long').size,(40,20))

if __name__=='__main__': unittest.main()
