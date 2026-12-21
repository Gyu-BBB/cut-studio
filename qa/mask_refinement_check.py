"""Render actual 16-bit-alpha MOV fixtures for matte ordering and tracking."""
import os
import subprocess
import tempfile
from pathlib import Path

FF='/opt/homebrew/bin/ffmpeg'


def ff(*args,input=None):
    return subprocess.check_output([FF,'-v','error','-hide_banner',*args],input=input)


def color_alpha(path):
    row=bytes((255,0,0,128))*160+bytes((0,255,0,128))*160
    ff('-f','rawvideo','-pixel_format','rgba','-video_size','320x180','-i','-',
       '-frames:v','1','-c:v','png',str(path),input=row*180)


def pixel(buf,x,y):
    return tuple(buf[(y*720+x)*4:(y*720+x+1)*4])


def main():
    with tempfile.TemporaryDirectory(prefix='cut-mask-refinement-render-') as d:
        root=Path(d);os.environ['CUT_STUDIO_DATA']=str(root/'store')
        import server
        from mask_refinement import alpha_filter, feather_amount
        for f in (server.MEDIA,server.PROJECTS,server.EXPORTS):f.mkdir(parents=True)
        assert alpha_filter({},'.5','.5','example')=="geq=r='r(X,Y)':g='g(X,Y)':b='b(X,Y)':a='alpha(X,Y)*example':interpolation=nearest"
        assert feather_amount(0)==feather_amount(float('inf'))==feather_amount(True)==0
        assert feather_amount(999)==120
        png=root/'rgba.png';color_alpha(png)
        mp4=root/'red.mp4'
        ff('-f','lavfi','-i','color=c=red:size=320x180:rate=30:duration=1','-c:v','libx264','-pix_fmt','yuv420p',str(mp4))
        asset=server.store_media(png,'alpha','Source Alpha.png')
        video=server.store_media(mp4,'motion','Motion Red.mp4')

        def render(a,**props):
            c=dict(id='clip',kind=a['type'],trackId='v1',assetId=a['id'],start=0,duration=.3,
                   maskShape='rectangle',maskWidth=.5,maskHeight=.5,maskFeather=20)
            c.update(props)
            p=server.validate(dict(version=1,id='demo',name='Mask QA',width=720,height=720,fps=30,
                tracks=[dict(id='v1',type='visual',name='V1')],assets=[a],clips=[c]))
            name='job'+str(len(server.TASKS))
            server.TASKS[name]={'state':'queued','percent':0};server.render(p,name,export_format='prores4444Alpha')
            r=server.TASKS[name];assert r['state']=='complete',r
            return server.EXPORTS/r['filename']

        def bytes_at(path,at):
            return ff('-ss',str(at),'-i',str(path),'-frames:v','1','-f','rawvideo','-pix_fmt','rgba','-')
        composed=render(asset,cropLeft=.1,maskInvert=True,effects=[
            dict(type='chromaKey',keyColor='#00ff00',enabled=True,tolerance=20,softness=0,spill=0)],
            transformKeys={'opacity':[dict(t=0,v=.5),dict(t=1,v=.5)]})
        rgba=bytes_at(composed,.04)
        crop,key,masked,source=[pixel(rgba,x,360)[3] for x in (10,650,300,100)]
        assert max(crop,key,masked)<=3 and 61<=source<=68,(crop,key,masked,source)
        moving=render(video,start=.1,duration=.4,maskShape='ellipse',maskWidth=.28,
                      maskKeys=[dict(t=0,x=.25,y=.5),dict(t=1,x=.75,y=.5)])
        first,last=bytes_at(moving,.12),bytes_at(moving,.434)
        moved=[pixel(buf,x,360)[3] for buf in (first,last) for x in (180,500)]
        assert moved[0]>=245 and moved[1]<=3 and moved[2]<=3 and moved[3]>=245,moved
        print('PASS: crop / chroma key / transform opacity / source alpha, plus time-moving feathered ellipse', (crop,key,masked,source),moved)


if __name__=='__main__':main()
