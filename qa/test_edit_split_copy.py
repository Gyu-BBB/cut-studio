import copy
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from edit_preflight import preview_split, snapshot_revision
from edit_split_copy import split_copy

fixtures=pathlib.Path(__file__).parent/'fixtures'/'split_geometry_cases.json'

def make(sample=None):
    s=sample or dict(fps=30,kind='video',start=15,length=60,source=9,at=30)
    fps,kind=s['fps'],s['kind']
    return {'version':1,'id':'original-project','name':'컷 검증','fps':fps,'width':1280,'height':720,
            'tracks':[{'id':'track-a','type':'audio' if kind=='audio' else 'visual','locked':False,'audioGainDb':-6}],
            'assets':[{'id':'asset-a','type':kind,'duration':(s['source']+s['length']+12)/fps}],
            'clips':[{'id':'clip-a','kind':kind,'trackId':'track-a','assetId':'asset-a',
                      'start':s['start']/fps,'sourceIn':s['source']/fps,'duration':s['length']/fps,
                      'volume':.8,'audioFX':{'eq':{'enabled':False,'bands':[{'frequency':120}]}},
                      'effects':[{'type':'gaussianBlur','x':2,'y':2,'enabled':True}]}],
            'markers':[{'id':'marker-a','time':.2,'name':'유지할 마커'}],
            'exportRange':{'in':.1,'out':.8}}

def request(project, at=30, **kw):
    return {'projectId':'original-project','clipId':'clip-a','atFrame':at,
            'expectedRevision':snapshot_revision(project),**kw}

def apply(project, expected, **kw):
    return split_copy(project,expected,**({'new_project_id':'copy-project','right_clip_id':'right-clip'}|kw))

def actual(c,fps):
    a,b,n=[round(c[k]*fps) for k in ('start','sourceIn','duration')]
    return [a,a+n,b,b+n]

def range_for(r):
    return [r[k] for k in ('sequenceInFrame','sequenceOutFrame','sourceInFrame','sourceOutFrame')]

def check(test, code):
    assert test.get('ok') is False and test.get('error',{}).get('code')==code and 'project' not in test,test

for case in json.loads(fixtures.read_text()):
    original=make(case);req=request(original,case['at']); before=copy.deepcopy(original);req_before=copy.deepcopy(req)
    preview=preview_split(original,req); copy_result=apply(original,req)
    assert original==before and req==req_before
    if not case['expect']:
        assert copy_result==preview and copy_result['ok'] is False
        continue
    assert copy_result==apply(original,req),copy_result
    modified=copy_result['project']
    assert copy_result['kind']=='split_copy' and modified['id']==copy_result['projectId']=='copy-project'
    assert copy_result['sourceProjectId']==preview['projectId']
    assert copy_result['sourceRevision']==preview['revision'] and copy_result['revision']==snapshot_revision(modified)
    assert copy_result['before']==preview['before']
    assert copy_result['changes']==[preview['changes'][0],preview['changes'][1]|{'clipId':'right-clip'}]
    assert {k:v for k,v in modified.items() if k not in ('clips','id')}=={k:v for k,v in before.items() if k not in ('clips','id')}
    assert [c['id'] for c in modified['clips']]==['clip-a','right-clip']
    for clip,row in zip(modified['clips'],copy_result['changes']):
        assert actual(clip,modified['fps'])==range_for(row)
        assert (clip['assetId'],clip['trackId'],clip['kind'])==(row['assetId'],row['trackId'],row['kind'])
        assert {k:v for k,v in clip.items() if k not in ('id','start','sourceIn','duration')}=={
            k:v for k,v in original['clips'][0].items() if k not in ('id','start','sourceIn','duration')}
    # Mutating returned nested properties cannot change the source (or the other split half).
    modified['clips'][1]['audioFX']['eq']['bands'][0]['frequency']=500
    modified['markers'][0]['name']='modified result only'
    assert modified['clips'][0]['audioFX']['eq']['bands'][0]['frequency']==120
    assert original==before

one=make(dict(fps=30,kind='audio',start=0,length=2,source=0,at=1))
assert [actual(c,30) for c in apply(one,request(one,1))['project']['clips']]==[[0,1,0,1],[1,2,1,2]]

p=make(); req=request(p)
for val in ('original-project','track-a','asset-a','clip-a','marker-a'):
    check(apply(p,req,new_project_id=val),'ID_COLLISION')
    check(apply(p,req,right_clip_id=val),'ID_COLLISION')
check(apply(p,req,new_project_id='same',right_clip_id='same'),'ID_COLLISION')
for val in ('',None,1,'../project','한글','r'*65):
    check(apply(p,req,new_project_id=val),'BAD_COPY_IDS')
    check(apply(p,req,right_clip_id=val),'BAD_COPY_IDS')

adj=make()
neighbor=copy.deepcopy(adj['clips'][0])
neighbor.update(id='neighbor',start=3,transition={'fromId':'owner-was-removed'},lutId='another-ref')
adj['clips'].append(neighbor)
check(apply(adj,request(adj),new_project_id='owner-was-removed'),'ID_COLLISION')
check(apply(adj,request(adj),right_clip_id='another-ref'),'ID_COLLISION')
inserted=apply(adj,request(adj))['project']['clips']
assert [c['id'] for c in inserted]==['clip-a','right-clip','neighbor'] and inserted[-1]==neighbor

changed=copy.deepcopy(p);changed['tracks'][0]['locked']=True
check(apply(changed,req),'STALE_REVISION')
check(apply(changed,request(changed)),'TRACK_LOCKED')
check(apply(p,request(p,projectId='different-project')),'PROJECT_MISMATCH')
check(apply(p,request(p,clipId='not-in-project')),'CLIP_UNKNOWN')
check(apply(p,request(p,15)),'FRAME_NOT_INTERIOR')
check(apply(p,request(p,75)),'FRAME_NOT_INTERIOR')
check(apply(p,request(p,expectedRevision='old-format')),'BAD_REQUEST')
for field,value,code in [('avPeerId','somewhere','LINKED_MEDIA'),('fadeIn',.1,'FADES_UNSUPPORTED'),
                         ('endX',.7,'KEYFRAMES_UNSUPPORTED'),('transition',{'fromId':'t'},'TRANSITION_UNSUPPORTED')]:
    guard=make();guard['clips'][0][field]=value
    assert apply(guard,request(guard))==preview_split(guard,request(guard))
    check(apply(guard,request(guard)),code)

large=make();large['clips'][0]['effects'][0]['test-padding']='x'*(1100*1024)
check(apply(large,request(large)),'COPY_TOO_LARGE')
assert preview_split(large,request(large))['ok']

# A pure call must not open temporary files, start a process, bind or connect.
armed=False
events=[]
def audit(event,args):
    if armed and (event=='open' or event.startswith(('socket.','subprocess.','os.exec'))):
        events.append(event)
sys.addaudithook(audit)
armed=True
try:
    assert apply(p,req)['ok']
finally:
    armed=False
assert not events,events
print('PASS pure split copy: previews and payloads match, IDs/ranges/staleness rejected, nested input immutable, no I/O/process/network.')
