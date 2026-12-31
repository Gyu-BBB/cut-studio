"""Preview cache: segment grid, clip selection and the job worker, with a stand-in renderer. No FFmpeg."""
import json,os,sys,tempfile,threading,time
from pathlib import Path
from types import SimpleNamespace
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import cache_manager,preview_cache as pc

def refused(work):
    try:work()
    except ValueError:return True
    return False

assert pc.frame_size(1920,1080,720)==(1280,720) and pc.frame_size(1080,1920,360)==(360,640)
assert pc.frame_size(1280,720,1080)==(1280,720) and pc.frame_size(1920,1080,0)==(1920,1080)
S=pc.Segment
assert [len(g) for g in pc.runs([S('a',0,50),S('b',50,100),S('c',150,200)])]==[2,1]
assert [len(g) for g in pc.runs([S(str(i),i*50,i*50+50) for i in range(5)],2)]==[2,2,1]

def clip(ident,start,duration,**extra):
    return {'id':ident,'trackId':'v1','kind':'video','assetId':'a','start':start,'duration':duration,'sourceIn':0,'x':.5,'y':.5,'volume':1,
            'maskShape':'none','fadeIn':0,'audioFadeIn':0,'effects':[],**extra}
project={'id':'film','fps':25,'width':1920,'height':1080,'tracks':[{'id':'v1','muted':False}],'assets':[{'id':'a','hasAudio':True}],
         'clips':[clip('one',0,4),clip('two',4,4,effects=[{'type':'gaussianBlur','enabled':True}]),clip('three',8,3)]}
key=lambda n:f'{n:040x}'
rows=[{'key':key(i),'in':i*50,'out':min(i*50+50,275)} for i in range(6)]
assert [s.last for s in pc.parse_segments(project,rows[::-1])]==[50,100,150,200,250,275]
for bad in ([],[{**rows[0],'in':1}],[{**rows[0],'out':49}],[{**rows[0],'key':'x'}],[rows[0],rows[0]],[rows[0],{**rows[1],'key':key(0)}],[{'key':key(1),'in':300,'out':350}],[{**rows[0],'in':True}]):
    assert refused(lambda:pc.parse_segments(project,bad)),bad

# Only clips that can be seen or heard in the run are rendered; a neighbour counts with its sound alone.
features=SimpleNamespace(clip_audio_suffix=lambda c:'',finish_video=lambda p,label,stage:label,finish_audio=lambda p:'')
app=SimpleNamespace(FEATURES=features,localpath=str)
run=pc.Run(app,None,[S(key(2),100,150),S(key(3),150,200)],720,lambda:False)
graph=[];assert run.prepare(project,graph,'base',None,11)==('previewbase',100) and graph==['[base]trim=start_frame=100[previewbase]']
one,two,three=(run.clip(c) for c in project['clips'])
assert two is project['clips'][1] and one['opacity']==0 and one['effects']==[] and three['opacity']==0
assert pc.Run(app,None,[S(key(5),250,275)],0,lambda:False).region==(250,275)
run=pc.Run(app,None,[S(key(5),250,275)],0,lambda:False);run.prepare(project,[],'base',None,11)
assert run.clip(project['clips'][0]) is None and run.clip(project['clips'][1]) is None and run.clip({**project['clips'][1],'volume':0}) is None
counting=SimpleNamespace(**{**vars(features),'finish_video':lambda p,label,stage:(stage.graph.append("noise=c0s=5:allf=t"),'x')[1]})
run=pc.Run(SimpleNamespace(FEATURES=counting,localpath=str),None,[S(key(2),100,150)],0,lambda:False)
assert run.prepare(project,[],'base',None,11)==('base',0) and run.clip(project['clips'][0]) is project['clips'][0]

with tempfile.TemporaryDirectory() as temp:
    data=Path(temp);broken=set();order=[];hold=threading.Event();hold.set()
    def write_json(path,value):path.write_text(json.dumps(value),encoding='utf-8')
    app=SimpleNamespace(DATA=data,MEDIA=data/'media',LOCK=threading.RLock(),TASKS={},ACTIVE_RENDER={},FFMPEG='ffmpeg',APP_VERSION='1',
        hardware_diagnostics=SimpleNamespace(build_encoders=lambda path:None),write_json=write_json,load=lambda p:json.loads(p.read_text(encoding='utf-8')),
        cancel_render=lambda row:None)
    pc.engine=lambda _:'e'
    def render(raw,token,region,fmt,preview):
        order.append(region)
        for segment in preview.segments:
            while not hold.wait(.01):
                if preview.should_stop():break
            if preview.should_stop() or segment.key in broken:
                app.TASKS[token].update(state='failed',error='bad frame');return
            (preview.folder/(segment.key+'.mp4')).write_bytes(b'video')
            write_json(preview.folder/(segment.key+'.json'),{'schema':pc.SCHEMA,'engine':'e','bytes':5,'sources':[]})
            preview.published+=1;preview.on_done(segment.key)
        app.TASKS[token].update(state='complete')
    app.render=render
    worker=pc.Worker(app);segments=pc.parse_segments(project,rows)
    def finish(job):
        limit=time.monotonic()+10
        while worker.report(job)['state'] not in ('complete','failed','cancelled'):
            assert time.monotonic()<limit;time.sleep(.01)
        return worker.report(job)
    done=finish(worker.submit(project,720,segments));assert done['state']=='complete' and done['done']==[s.key for s in segments] and order==[(0,275)] and not app.TASKS
    # Everything exists: nothing is rendered again.  A changed file is.
    assert finish(worker.submit(project,720,segments))['percent']==100 and len(order)==1
    (data/'preview-cache'/(key(3)+'.mp4')).write_bytes(b'other!')
    assert finish(worker.submit(project,720,segments))['state']=='complete' and order[1:]==[(150,200)]
    # One segment that cannot be rendered does not cost the others.
    for path in (data/'preview-cache').iterdir():path.unlink()
    broken.add(key(2));failed=finish(worker.submit(project,720,segments))
    assert failed['state']=='complete' and [f['key'] for f in failed['failed']]==[key(2)] and len(failed['done'])==5 and failed['failed'][0]['error']=='bad frame'
    # A real export goes first; the preview waits and then continues.
    broken.clear();hold.clear();job=worker.submit(project,720,segments)
    while not app.TASKS:time.sleep(.01)
    app.TASKS['export']={'state':'rendering'}
    while job.state!='waiting':time.sleep(.01)
    assert set(app.TASKS)=={'export'};hold.set();time.sleep(.05);assert job.state=='waiting'
    app.TASKS.pop('export');assert finish(job)['state']=='complete' and not job.failed
    # Cancelling keeps the files that are finished.
    for path in (data/'preview-cache').iterdir():path.unlink()
    hold.clear();job=worker.submit(project,720,segments);queued=worker.submit(project,720,segments)
    while not app.TASKS:time.sleep(.01)
    assert worker.cancel(queued.id)['state']=='cancelled';worker.cancel(job.id);assert finish(job)['state']=='cancelled' and not job.failed
    hold.set();assert finish(worker.submit(project,720,segments))['done']==[s.key for s in segments]
    assert refused(lambda:worker.cancel('0'*32)) and refused(lambda:worker.cancel(None))
    worker.close();assert not worker.thread.is_alive()
print('PASS preview cache worker')
