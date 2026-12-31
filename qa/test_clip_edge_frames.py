"""A clip with an effect is visible on exactly its own frames, wherever it starts.  Needs FFmpeg."""
import os,subprocess,sys,tempfile,uuid
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
W,H,FPS=64,36,30
with tempfile.TemporaryDirectory() as folder:
    os.environ['CUT_STUDIO_DATA']=folder;sys.path.insert(0,str(ROOT))
    import server
    for path in (server.MEDIA,server.PROJECTS,server.EXPORTS):path.mkdir(parents=True,exist_ok=True)
    assets=[]
    for name in ('red','black'):
        path=server.MEDIA/(name+'.png')
        subprocess.run([server.FFMPEG,'-v','error','-y','-f','lavfi','-i',f'color=c={name}:s={W}x{H}','-frames:v','1',str(path)],check=True)
        record={'id':name,'name':path.name,'filename':path.name,'url':'/media/'+name,'type':'image','width':W,'height':H,'duration':0,'hasAudio':False}
        server.write_json(server.MEDIA/(name+'.json'),record);assets.append({k:v for k,v in record.items() if k!='filename'})
    # A lossless stand-in, so the decoded frames are exact.
    server.EXPORT_PROFILES['prores422']=('.mkv','gbrp',('-c:v','ffv1','-c:a','pcm_s24le'))
    def shown(first,count):
        clip={'assetId':'red','trackId':'v2','kind':'image','sourceIn':0,'start':first/FPS,'duration':count/FPS,'id':'c',
              'effects':[{'type':'posterize','enabled':True,'levels':8}]}
        base={'assetId':'black','trackId':'v1','kind':'image','sourceIn':0,'start':0,'duration':(first+count+3)/FPS,'id':'b'}
        raw={'version':1,'id':'edge'+uuid.uuid4().hex[:8],'name':'edge','width':1280,'height':720,'fps':FPS,'assets':assets,'markers':[],
             'tracks':[{'id':i,'name':i,'type':'visual','muted':False} for i in ('v1','v2')],'clips':[base,clip]}
        token=uuid.uuid4().hex;server.TASKS[token]={'state':'queued','percent':0}
        server.render({**server.validate(raw),'width':W,'height':H},token,None,'prores422')
        assert server.TASKS[token]['state']=='complete',server.TASKS[token]
        out=subprocess.run([server.FFMPEG,'-v','error','-i',str(server.EXPORTS/server.TASKS[token]['filename']),'-f','rawvideo','-pix_fmt','rgb24','-'],
                           capture_output=True,check=True).stdout
        size=W*H*3;return [n for n in range(len(out)//size) if out[n*size+(H//2*W+W//2)*3]>100]
    for first in (1,2,5,7,8):
        assert shown(first,3)==[first,first+1,first+2],(first,shown(first,3))
print('PASS clip edge frames')
