import argparse
import json
import os
from pathlib import Path
import re
import struct
import subprocess as sp
import sys
import tempfile
from time import perf_counter, sleep
import urllib.request
import xml.etree.ElementTree as ET

FPS,W,H=30,1280,720

def time(frame):
    milliseconds=round(frame*1000/FPS)
    return f"00:00:{milliseconds//1000:02}.{milliseconds%1000:03}"

def property_(node,name,value):
    item=next((p for p in node.findall('property') if p.get('name')==name),None)
    if item is None:
        item=ET.Element('property',name=name)
        node.insert(len(node.findall('property')),item)
    item.text=str(value)

def build(template, dest, media):
    project=ET.parse(template)
    root=project.getroot()
    assert root.tag=='mlt'
    root.set('root',str(dest.parent))
    profile=root.find('profile')
    profile.attrib.update(description='HD 720p 30 fps',width=str(W),height=str(H),frame_rate_num=str(FPS),frame_rate_den='1')
    def obj(name):
        return next(n for n in root if n.get('id')==name)
    studio=obj('studio_project')
    seq=obj(studio.find('track').get('producer'))
    seq.set('out',time(59));studio.set('out',time(59));studio.find('track').set('out',time(59))
    for name,value in [('duration',time(60)),('maxduration',60),('sequenceproperties.zoneout',60),('sequenceproperties.position',0)]:
        property_(seq,'kdenlive:'+name,value)
    bin_=obj('main_bin')
    property_(bin_,'kdenlive:docproperties.profile','atsc_720p_30')
    property_(bin_,'kdenlive:docproperties.documentid',1761761761761)
    for kind in ['round_gray','bright_gray','blue']:
        name='blue' if kind=='blue' else 'gray'
        i=5 if name=='blue' else 4
        for stream in ['bin'] if kind=='bright_gray' else ['bin','audio','video']:
            if kind=='bright_gray' and stream=='bin':stream='video'
            pid=kind if stream=='bin' else kind+'_'+stream
            node=ET.Element('chain',id=pid,**{'in':time(0),'out':time(29)})
            root.insert(2,node)
            values={'resource':str(media[name]),'mlt_service':'avformat','seekable':1,'length':30,'eof':'pause',
                'audio_index':-1 if stream=='video' else 1,'video_index':-1 if stream=='audio' else 0,
                'set.test_audio':1 if stream=='video' else 0,'set.test_image':1 if stream=='audio' else 0,
                'kdenlive:id':i,'kdenlive:duration':time(30),'kdenlive:clipname':name,'kdenlive:folderid':-1,'kdenlive:clip_type':3}
            for key,val in values.items():property_(node,key,val)
            if kind!='bright_gray' and stream=='bin':
                bin_.append(ET.Element('entry',producer=pid,**{'in':time(0),'out':time(29)}))
    for tid in ['tractor1','tractor2']:
        obj(tid).set('out',time(59))
    for playlist,pieces in [('playlist2',[('round_gray_audio',0,14),('round_gray_audio',15,29),('blue_audio',0,29)]),
                            ('playlist4',[('round_gray_video',0,14),('bright_gray_video',15,29),('blue_video',0,29)])]:
        target=obj(playlist)
        assert not target.findall('entry'),"The supplied template must be empty"
        for source,start,end in pieces:
            edit=ET.SubElement(target,'entry',producer=source,**{'in':time(start),'out':time(end)})
            property_(edit,'kdenlive:id',5 if source.startswith('blue') else 4)
            if source=='bright_gray_video':
                fx=ET.SubElement(edit,'filter',id='benchmarkBrightness')
                for key,val in {'mlt_service':'brightness','kdenlive_id':'brightness','level':'00:00:00.000=1.25','start':1,'kdenlive:collapsed':0}.items():
                    property_(fx,key,val)
    project.write(dest,encoding='utf-8',xml_declaration=True)

def run(args, **kw):
    return sp.run([str(arg) for arg in args],capture_output=True,check=True,timeout=45,**kw).stdout

def tone(samples, freq, start, stop):
    from math import hypot, sin, cos, pi
    a=b=0
    for i in range(start,stop):
        x=samples[i]
        w=2*pi*freq*i/8000
        a+=x*sin(w);b+=x*cos(w)
    return hypot(a,b)*2/(stop-start)

def check(ff, fp, filename):
    streams=json.loads(run([fp,'-v','error','-count_frames','-show_streams','-of','json',filename]))['streams']
    v=next(x for x in streams if x['codec_type']=='video')
    a=next(x for x in streams if x['codec_type']=='audio')
    signature=[v[key] for key in ('codec_name','width','height','avg_frame_rate','nb_read_frames')]+[a['codec_name']]
    assert signature==['h264',W,H,'30/1','60','aac'], signature
    rgb=run([ff,'-v','error','-i',filename,'-an','-vf','crop=2:2:640:360,format=rgb24','-f','rawvideo','-'])
    assert len(rgb)==60*12
    raw=[tuple(rgb[i*12:i*12+3]) for i in range(60)]
    assert all(84<=r<=108 and abs(r-g)+abs(r-b)<9 for r,g,b in raw[:15]),raw
    assert all(106<=r<=146 and abs(r-g)+abs(r-b)<9 for r,g,b in raw[15:30]),raw
    assert all(b>220 and r<20 and g<20 for r,g,b in raw[30:]),raw
    pcm=run([ff,'-v','error','-i',filename,'-vn','-ac','1','-ar','8000','-f','f32le','-'])
    signal=[x[0] for x in struct.iter_unpack('<f',pcm)]
    tones=[tone(signal,421,800,6800),tone(signal,733,8800,14800)]
    assert min(tones)>.035 and tone(signal,733,800,6800)<.005 and tone(signal,421,8800,14800)<.005,tones
    return {'signature':signature,'frame_samples':[raw[x] for x in (0,14,15,29,30,59)],'tone_amplitudes':tones}

def cutstudio(server, temp, media):
    env=os.environ|{'CUT_STUDIO_DATA':str(temp),'PYTHONDONTWRITEBYTECODE':'1'}
    with sp.Popen([sys.executable,str(server),'--port','0'],cwd=server.parent,env=env,stdout=sp.PIPE,stderr=sp.PIPE,text=True) as service:
        try:
            url=re.search(r'http://127\.0\.0\.1:\d+/',service.stdout.readline()).group(0)
            def api(route,b=None,headers=None):
                req=urllib.request.Request(url+route,data=b,headers={'X-Cut-Studio':'local'}|(headers or {}))
                with urllib.request.urlopen(req,timeout=10) as res:return json.load(res)
            assets={}
            for name,file in media.items():
                assets[name]=api('api/assets',file.read_bytes(),{'Content-Type':'application/octet-stream','X-Filename':file.name})['asset']
            shots=[('gray',0,.5,0,0),('gray',.5,.5,.5,.25),('blue',1,1,0,0)]
            project={'version':1,'id':'synthetic','name':'Synthetic','width':W,'height':H,'fps':FPS,
                'tracks':[{'id':'visual','name':'Visual','type':'visual'}],'assets':list(assets.values()),
                'clips':[{'id':f'c{i}','assetId':assets[name]['id'],'trackId':'visual','kind':'video','start':start,'duration':duration,
                          'sourceIn':source,'brightness':bright} for i,(name,start,duration,source,bright) in enumerate(shots)]}
            def post(route,p):return api(route,json.dumps(p).encode(),{'Content-Type':'application/json'})
            post('api/save',project)
            saved=json.loads((temp/'projects'/'synthetic.cutstudio.json').read_text())
            assert [(c['start'],c['duration'],c['sourceIn'],c['brightness']) for c in saved['clips']]==[(0,.5,0,0),(.5,.5,.5,.25),(1,1,0,0)]
            t=perf_counter();ident=post('api/render',saved)['id']
            while perf_counter()-t<30:
                result=api('api/render/'+ident)
                assert result['state']!='failed',result
                if result['state']=='complete':
                    output=next((temp/'exports').glob('*.mp4'))
                    return output,round((perf_counter()-t)*1000)
                sleep(.02)
            raise TimeoutError('Cut Studio did not complete')
        finally:
            service.terminate()
            service.communicate(timeout=10)

def execute(a,temp):
    picked={}
    for name,color,hz in [('gray','0x606060',421),('blue','blue',733)]:
        f=temp/(name+'.mp4')
        run([a.ffmpeg,'-v','error','-f','lavfi','-i',f'color=c={color}:s=1280x720:r=30','-f','lavfi','-i',f'sine=frequency={hz}:sample_rate=48000',
             '-t','1','-c:v','libx264','-threads','2','-preset','ultrafast','-pix_fmt','yuv420p','-c:a','aac','-movflags','+faststart',f])
        picked[name]=f
    studio,tm=cutstudio(a.server,temp/'cutstudio',picked)
    print(json.dumps({'engine':'Cut Studio native isolated API','warm_render_observed_ms':tm, **check(a.ffmpeg,a.ffprobe,studio)}),flush=True)
    kden=temp/'kden';kden.mkdir()
    for sub in ('home','config','cache','data','tmp'):
        (kden/sub).mkdir()
    project=kden/'benchmark.kdenlive'; build(a.template,project,picked)
    env=os.environ|{k:str(kden/v) for k,v in {'HOME':'home','XDG_CONFIG_HOME':'config','XDG_CACHE_HOME':'cache','XDG_DATA_HOME':'data','TMPDIR':'tmp','CFFIXED_USER_HOME':'home'}.items()}|{'QT_QPA_PLATFORM':'offscreen','MLT_NO_VDPAU':'1'}
    rules=f'(version 1) (allow default) (deny file-write*) (allow file-write* (subpath "{kden.resolve()}") (literal "/dev/null")) (deny network*)'
    config=kden/'kdenliverc'
    for mode in ('verify','render'):
        dest=kden/'export.mp4'
        call=['/usr/bin/sandbox-exec','-p',rules,a.kdenlive,'--no-welcome','--config',config]
        call+=['--verify-file',project] if mode=='verify' else ['--render',project,dest]
        t=perf_counter()
        p=sp.run([str(x) for x in call],stdout=sp.PIPE,stderr=sp.STDOUT,env=env,cwd=kden,timeout=45)
        if p.returncode:
            raise RuntimeError(f'Kdenlive {mode} failed {p.returncode}: {p.stdout.decode(errors="replace")[-4000:]}')
        dt=round((perf_counter()-t)*1000)
        if mode=='verify':print(json.dumps({'engine':'Kdenlive official verify-file','cold_process_ms':dt}),flush=True)
        else:print(json.dumps({'engine':'Kdenlive official offscreen quick render','cold_process_ms':dt, **check(a.ffmpeg,a.ffprobe,dest)}),flush=True)

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--kdenlive',required=True,type=Path,help='Local official Apple Silicon Kdenlive binary; no installation')
    p.add_argument('--template',required=True,type=Path,help='Empty synthetic test Kdenlive template, no user data')
    p.add_argument('--ffmpeg',default='/opt/homebrew/bin/ffmpeg')
    p.add_argument('--ffprobe',default='/opt/homebrew/bin/ffprobe')
    p.add_argument('--server',default=Path(__file__).resolve().parents[1]/'server.py',type=Path)
    a=p.parse_args()
    for k in ['server','kdenlive','template']:setattr(a,k,getattr(a,k).resolve(strict=True))
    with tempfile.TemporaryDirectory(prefix='cut-kden-benchmark-') as folder:execute(a,Path(folder))
