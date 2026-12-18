"""Offline regression checks for the v1.0.8 tools."""
from pathlib import Path
import sys
import tempfile
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from PIL import Image
import album
import album_output
import album_tools
import canvas_tools
import movie_tools


def test_canvas_and_eye():
    src=Image.new('RGBA',(5,5),(230,20,20,123))
    for n in range(9):
        result=canvas_tools.canvas_image(src,(9,9),n,(0,0,0,0))
        x,y=2*(n%3),2*(n//3)
        assert result.getbbox()==(x,y,x+5,y+5)
        assert canvas_tools.canvas_image(result,(5,5),n,'white').tobytes()==src.tobytes()
    result=canvas_tools.correct_eye(src,(0,0,5,5),100)
    assert result.getpixel((2,2))==(20,20,20,123)
    assert result.getpixel((0,0))==src.getpixel((0,0))
    assert src.getpixel((2,2))[0]==230


def test_album():
    with tempfile.TemporaryDirectory() as tmp:
        folder=Path(tmp)
        src=folder/'photo.png'
        im=Image.new('RGBA',(500,300),'#104563')
        im.save(src)
        source=src.read_bytes()
        project=album.default_album()
        project.update(items=[dict(album.inspect(src),cover=True,rotation=90)],compression={'limit':240,'level':15},subtitle='2026')
        album.save(folder/'album.psa',project)
        project=album.load(folder/'album.psa')
        dest=folder/'web'
        album_output.export(project,dest,lambda *_:None,lambda:False)
        assert 'id="album-cover"' in (dest/'index.html').read_text(encoding='utf8')
        with Image.open(dest/'originals/00001.jpg') as img:assert img.size==(240,144)
        assert src.read_bytes()==source
        exported=album.load(dest/'album.psa')
        assert exported['items'][0]['cover'] and not exported['compression']
        assert Path(exported['items'][0]['path']).exists()
        im.putalpha(100)
        im.save(src)
        path=album_tools.export_photo(src,folder,'alpha',project['compression'])
        with Image.open(path) as img:assert img.getpixel((0,0))[3]==100
        assert album_tools.export_photo(src,folder,'no',None) is None


def test_samples():
    for fps in (24,30,60):
        for n in (1,48,109,450,3600):
            frames=list(movie_tools.sample_frames(n,fps))
            assert frames==sorted(set(frames)) and frames[0]>=0 and frames[-1]<n
            assert len(frames)<=216


if __name__=='__main__':
    test_canvas_and_eye()
    test_album()
    test_samples()
