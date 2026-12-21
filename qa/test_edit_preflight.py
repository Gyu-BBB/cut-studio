import copy
import hashlib
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from edit_preflight import preview_split, snapshot_revision

fixtures=pathlib.Path(__file__).parent/'fixtures'/'split_geometry_cases.json'

def project(case=None):
    case=case or {'fps':30,'kind':'video','start':15,'length':60,'source':9,'at':30}
    fps,kind=case['fps'],case['kind']
    return {'version':1,'id':'projectA','name':'테스트','fps':fps,
            'tracks':[{'id':'trackA','type':'audio' if kind=='audio' else 'visual','locked':False}],
            'assets':[{'id':'mediaA','type':kind,'duration':(case['source']+case['length']+12)/fps}],
            'clips':[{'id':'clipA','kind':kind,'trackId':'trackA','assetId':'mediaA',
                      'start':case['start']/fps,'sourceIn':case['source']/fps,'duration':case['length']/fps}]}

def command(p,at=30,**patch):
    return {'projectId':'projectA','clipId':'clipA','atFrame':at,'expectedRevision':snapshot_revision(p),**patch}

def error(p,code,at=30,**patch):
    before=copy.deepcopy(p); request=command(p,at,**patch); query=copy.deepcopy(request)
    r=preview_split(p,request)
    assert r=={'ok':False,'error':{'code':code,'message':r['error']['message']}},r
    assert before==p and query==request

def frames(row):
    return [row[k] for k in ('sequenceInFrame','sequenceOutFrame','sourceInFrame','sourceOutFrame')]

for case in json.loads(fixtures.read_text()):
    p=project(case); request=command(p,case['at']); before=copy.deepcopy(p); query=copy.deepcopy(request)
    r=preview_split(p,request)
    assert r==preview_split(p,request) and before==p and query==request
    if case['expect'] is None:
        assert r['error']['code']==('BAD_REQUEST' if isinstance(case['at'],float) else 'FRAME_NOT_INTERIOR'),r
    else:
        assert r['kind']=='split_preview' and r['fps']==case['fps'] and r['clipId']=='clipA'
        left,right=r['changes']
        assert frames(left)==case['expect']['left'] and frames(right)==case['expect']['right'],r
        assert left['clipId']=='clipA' and right['clipId'] is None
        assert all(row['assetId']=='mediaA' and row['trackId']=='trackA' and row['kind']==case['kind'] for row in (left,right))

p=project()
ref= 'sha256:'+hashlib.sha256(json.dumps(p,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False).encode('utf-8')).hexdigest()
assert ref==snapshot_revision(p)==snapshot_revision(dict(reversed(list(p.items()))))
cmd=command(p); good=preview_split(p,cmd); assert good['ok']
updated=copy.deepcopy(p); updated['name']='After'; assert snapshot_revision(updated)!=cmd['expectedRevision']
assert preview_split(updated,cmd)['error']['code']=='STALE_REVISION'
assert preview_split(p,cmd)==good
error(p,'PROJECT_MISMATCH',projectId='another')
error(p,'CLIP_UNKNOWN',clipId='unlisted')
for patch in ({'atFrame':True},{'atFrame':-1},{'expectedRevision':'latest'},{'clipId':'../clip'},{'perform':True}):
    assert not preview_split(p,{**cmd,**patch})['ok']
error(p,'BAD_REQUEST',at=True)
error(p,'FRAME_NOT_INTERIOR',15);error(p,'FRAME_NOT_INTERIOR',75)
mutants=(
    ('TRACK_LOCKED', lambda p:p['tracks'][0].update(locked=True)),
    ('LINKED_MEDIA', lambda p:p['clips'][0].update(avPeerId='linked')),
    ('LINKED_MEDIA', lambda p:p['clips'][0].update(audioDetached=True)),
    ('UNSUPPORTED_KIND', lambda p:p['clips'][0].update(kind='image')),
    ('KEYFRAMES_UNSUPPORTED', lambda p:p['clips'][0].update(endY=.5)),
    ('KEYFRAMES_UNSUPPORTED', lambda p:p['clips'][0].update(transformKeys={'x':[1]})),
    ('KEYFRAMES_UNSUPPORTED', lambda p:p['clips'][0].update(maskKeys=[1])),
    ('FADES_UNSUPPORTED', lambda p:p['clips'][0].update(fadeIn=.1)),
    ('FADES_UNSUPPORTED', lambda p:p['clips'][0].update(audioFadeOut=.1)),
    ('AUDIO_EFFECT_UNSUPPORTED', lambda p:p['clips'][0].update(audioFX={'compressor':{'enabled':True}})),
    ('TRANSITION_UNSUPPORTED', lambda p:p['clips'][0].update(transition={'fromId':'x'})),
    ('TRANSITION_UNSUPPORTED', lambda p:p['clips'].append({'id':'secondary','audioCrossfade':{'fromId':'clipA'}})),
    ('TRANSITION_UNSUPPORTED', lambda p:p['clips'].append({'id':'secondary','kind':'video','trackId':'trackA','start':1,'fadeIn':.2})),
    ('SOURCE_WINDOW_INVALID', lambda p:p['assets'][0].update(duration=1)),
    ('SOURCE_WINDOW_INVALID', lambda p:p['clips'][0].update(duration=0)),
    ('SOURCE_WINDOW_INVALID', lambda p:p['clips'][0].update(sourceIn=.33)),
    ('BAD_SNAPSHOT', lambda p:p['clips'].append(dict(p['clips'][0]))),
    ('BAD_SNAPSHOT', lambda p:p.update(fps=30.0)),
    ('CLIP_LIMIT', lambda p:p['clips'].extend({'id':f'x{x}'} for x in range(179))),
)
for code,change in mutants:
    edited=project()
    change(edited)
    error(edited,code)
oversized=project();oversized['name']='x'*(4*1024*1024+1)
assert preview_split(oversized,cmd)['error']['code']=='BAD_SNAPSHOT'
malformed=project();malformed['x']=float('nan')
assert preview_split(malformed,cmd)['error']['code']=='BAD_SNAPSHOT'
print('PASS dry-run-only split preview: shared fixtures, deterministic read-only range projection, canonical revision, negative policy and stale handling.')
