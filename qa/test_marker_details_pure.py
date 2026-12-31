"""Marker details on the server: categories, memo, range, ripple mode and markers of a source, in formats 1 to 3."""
import copy
import json
import os
import sys
import tempfile
from pathlib import Path

HELD=tempfile.TemporaryDirectory(prefix='cut-markers-')
os.environ['CUT_STUDIO_DATA']=HELD.name
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import marker_details as M
import server as S

CATEGORIES=[{'id':'review','name':'검토','color':'#ff8a80','symbol':'alert'},{'id':'todo','name':'할 일','color':'#8ab4ff','symbol':'square'},
            {'id':'good','name':'좋은 컷','color':'#77deb5','symbol':'star'}]
MARKERS=[{'id':'m1','name':'첫 장면','time':3/25},
         {'id':'m2','name':'구간','time':2.0,'category':'todo','note':'대사 확인\n두 번째 줄','end':3.2,'ripple':True},
         {'id':'m3','name':'끝','time':9.96,'category':'good'}]
SOURCE={'asset-1':[{'id':'s1','name':'셋째 프레임','time':3/25,'category':'good'},{'id':'s2','name':'구간','time':11/25,'end':21/25,'note':'11–20 프레임'}]}


def project(**more):
    clip={'id':'c1','trackId':'v1','kind':'text','text':'제목','start':0,'duration':4,'sourceIn':0}
    return {'version':1,'id':'markers','name':'마커','width':1920,'height':1080,'fps':25,'tracks':[{'id':'v1','name':'영상 1','type':'visual'}],
            'assets':[],'clips':[clip],'markers':copy.deepcopy(MARKERS),'exportRange':{},'markerCategories':copy.deepcopy(CATEGORIES),
            'sourceMarkers':copy.deepcopy(SOURCE),**more}


def refused(change):
    raw=project();change(raw)
    try:S.validate(raw)
    except ValueError as error:assert '마커' in str(error),error
    else:raise AssertionError('accepted: '+json.dumps(raw['markers'],ensure_ascii=False))


# Everything survives saving and reopening, and a second pass changes nothing.
saved=S.validate(project())
assert saved['markers']==MARKERS and saved['markerCategories']==CATEGORIES and saved['sourceMarkers']==SOURCE
again=S.validate(json.loads(json.dumps(saved,ensure_ascii=False)))
assert again==saved
# A project that uses none of it is written as before.
plain=project(markers=[MARKERS[0]]);del plain['markerCategories'],plain['sourceMarkers']
assert not {'markerCategories','sourceMarkers'}&set(S.validate(plain)) and S.validate(plain)['markers']==[MARKERS[0]]
# The default for ripple is "stay", so it is not stored; an empty source list is not stored either.
off=project();off['markers'][1]['ripple']=False;off['sourceMarkers']={}
assert 'ripple' not in S.validate(off)['markers'][1] and 'sourceMarkers' not in S.validate(off)


def marker(**patch):return lambda raw:raw['markers'][1].update(patch)
def cat(**patch):return lambda raw:raw['markerCategories'][1].update(patch)
def source(**patch):return lambda raw:raw['sourceMarkers']['asset-1'][1].update(patch)


for bad in (marker(category='../x'),marker(category=3),marker(note='가'*501),marker(note=''),marker(note='\x07'),marker(end=2.0),marker(end=1),marker(end=float('nan')),
            marker(end=1801),marker(ripple=1),marker(ripple='yes'),
            cat(id='review'),cat(color='#8AB4FF'),cat(color='red'),cat(symbol='heart'),cat(name=' '),cat(name='가'*41),cat(extra=1),
            source(end=11/25),source(time=-1),source(name=''),source(id='s1'),source(ripple=True),source(category='a b'),
            lambda raw:raw.update(markerCategories=[]),lambda raw:raw.update(markerCategories=[{**CATEGORIES[0],'id':f'c{i}'} for i in range(25)]),
            lambda raw:raw.update(sourceMarkers={'../x':SOURCE['asset-1']}),lambda raw:raw.update(sourceMarkers=[]),
            lambda raw:raw.update(sourceMarkers={'a':[{'id':f's{i}','name':'x','time':0} for i in range(101)]}),
            lambda raw:raw.update(sourceMarkers={f'a{n}':[{'id':f's{i}','name':'x','time':0} for i in range(100)] for n in range(11)})):refused(bad)

# Clip groups (format 2) and subclips (format 3) refuse a project whose fields a pass would change.
pair=project();pair['clips'].append({**pair['clips'][0],'id':'c2','start':4})
pair=S.validate(pair);pair['version']=2
pair['clipGroups']=[{'id':'g1','members':[{'clipId':i,'trackId':'v1','kind':'text','assetId':None,'offsetFrames':at,'durationFrames':100,'sourceInFrame':0,'avPeerId':None}
                                         for i,at in (('c1',0),('c2',100))]}]
two=S.validate(copy.deepcopy(pair),allow_clip_groups=True)
assert two['version']==2 and two['markers']==MARKERS and two['sourceMarkers']==SOURCE and two['markerCategories']==CATEGORIES
three=S.validate(project(version=3,subclips=[],**{k:saved[k] for k in ('tracks','clips')}),allow_subclips=True)
assert three['version']==3 and three['markers']==MARKERS and three['sourceMarkers']==SOURCE

# Markers of two sources that become one file are joined once.
held={'sourceMarkers':{'a':[{'id':'1'},{'id':'2'}],'b':[{'id':'2'},{'id':'3'}]}}
M.remap(held,{'a':'b'});assert held['sourceMarkers']=={'b':[{'id':'1'},{'id':'2'},{'id':'3'}]}
none={};M.remap(none,{'a':'b'});assert none=={}
print('PASS marker details: categories, memo, range, ripple mode, source markers, refusals')
HELD.cleanup()
