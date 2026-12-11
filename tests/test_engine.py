"""Run from source directory after dependency and FFmpeg setup."""
import json, random, sys, tempfile
from pathlib import Path
import numpy as np
from PIL import Image,ImageDraw
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import engine as E

def test():
    with tempfile.TemporaryDirectory(prefix='psm-test-') as d:
        d=Path(d);images=[]
        for i,(w,h) in enumerate([(10781,320),(12558,320),(600,800),(3000,4000),(450,320),(500,320)]):
            path=d/f'画像{i}.jpg';im=Image.new('RGB',(w,h),('#658b80','#a86c5a','#475d82')[i%3]);dr=ImageDraw.Draw(im);dr.ellipse((w*.2,h*.15,w*.7,h*.8),fill='#c8ba72');im.save(path);images.append(path)
        audio=d/'音楽.wav';E.run([E.binary('ffmpeg'),'-v','error','-y','-f','lavfi','-i','sine=frequency=440:duration=6',str(audio)])
        p=E.default_project();p.update(audio=str(audio),audio_length=E.probe(audio),start=.25,end=5.25,fps=24,fade_out=.4)
        a=E.photo(images[0]);a['caption']='日本語の字幕';s=E.scene([a],mode=E.MODES[0]);s['pauses']=[{'pos':.35,'sec':.25}];p['scenes'].append(s)
        s=E.scene([E.photo(images[1])],mode=E.MODES[0]);s['transition_sec']=.25;p['scenes'].append(s)
        s=E.scene([E.photo(images[3])]);s.update(fit=E.FITS[2],begin=[.5,.5,1,0],finish=[.6,.65,1.8,6],transition_sec=.25);p['scenes'].append(s)
        r=E.Renderer(p);assert r.total==120
        for n in (0,30,60,90,119):assert r.frame(n).shape==(320,1000,3)
        a=np.full((320,1000,3),80,np.uint8);b=np.full_like(a,180)
        for e in E.EFFECTS:
            for direction in E.DIRS:
                for t in (0,.1,.5,.9,1):
                    x=r.transition(a,b,t,e,direction);assert x.shape==a.shape and x.dtype==np.uint8
        out=d/'出力.mp4';E.export(p,out);info=json.loads(E.run([E.binary('ffprobe'),'-v','error','-show_streams','-show_format','-of','json',str(out)]))
        assert info['streams'][0]['nb_frames']=='120';assert abs(float(info['format']['duration'])-5)<.06
        assert any(s['codec_name']=='aac' for s in info['streams']);assert info['streams'][0]['codec_name']=='h264'
        q=d/'test.psm';E.save_project(p,q);assert E.open_project(q)==p
        q=E.bundle_project(p,d/'bundle');assert all(Path(x['path']).exists() for s in E.open_project(q)['scenes'] for x in s['photos'])
        try:E.export(p,d/'cancel.mp4',cancel=lambda:True)
        except InterruptedError:pass
        assert not (d/'cancel.mp4').exists()
        rng=random.Random(91)
        for _ in range(100):
            pp=E.default_project();pp.update(audio=str(audio),audio_length=215,start=0,end=215,fps=60)
            for i in range(rng.randint(1,10)):
                s=E.scene([E.photo(rng.choice(images))],mode=E.MODES[0]);s['transition_sec']=rng.random()*2;s['head']=rng.random()*2;s['tail']=rng.random()*2;pp['scenes'].append(s)
            plan,n=E.plan(pp);assert n==12900 and plan[-1]['end']==n
        print('PASS: wide images, transitions, BGM MP4 (1000x320 / 120 frames / 5s), save/bundle, cancel, timing x100.')
if __name__=='__main__':test()
