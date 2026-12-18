"""Offline checks for the v1.1 workspace and description export."""
import tempfile
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from PIL import Image
import album,album_output,album_pages,studio

def test_preferences():
    previous=studio.PREF
    try:
        with tempfile.TemporaryDirectory() as tmp:
            p=studio.PREF=Path(tmp)/'actions.json'
            assert studio.load_choices()==studio.DEFAULT
            p.write_text('[]')
            assert studio.load_choices()==[]
            p.write_text('["C","S","C","unknown"]')
            assert studio.load_choices()==['C','S']
            p.write_text('[')
            assert studio.load_choices()==studio.DEFAULT
    finally:
        studio.PREF=previous

def test_notes():
    with tempfile.TemporaryDirectory() as tmp:
        folder=Path(tmp)
        p=album.default_album()
        for i in range(5):
            src=folder/f'{i}.png'
            Image.new('RGB',(20,10),'green').save(src)
            p['items'].append(album.inspect(src))
        note='橋 & </textarea>\n川辺'
        p['items'][1]['description']=note
        album_output.export(p,folder/'out',lambda *_:None,lambda:False)
        dest=folder/'out'
        assert '橋 &amp; &lt;/textarea&gt;\n川辺' in (dest/'index.html').read_text(encoding='utf8')
        assert album.load(dest/'album.psa')['items'][1]['description']==note
        p['items'][1]['description']='行\n'*127+'末尾'
        for pdf in (True,False):
            pages=album_pages.layout(p,(210,297),pdf)
            assert len(pages)>1
            records=[a for page in pages for a in page]
            assert all(a[2]+a[4]<=297 for a in records)
            assert sum(a[0]=='image' for a in records)==5
            assert [a[-1] for a in records if a[0]=='note']==['行']*127+['末尾']

if __name__=='__main__':
    test_preferences()
    test_notes()
