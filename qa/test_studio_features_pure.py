"""Server feature registry: routes, optional project fields, effects and render stages."""
import json,sys
from pathlib import Path
from types import SimpleNamespace
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import studio_features as sf


def refuses(fn,*args,**kw):
    try:fn(*args,**kw)
    except (ValueError,AttributeError):return
    raise AssertionError('expected a refusal')


class Handler:
    def __init__(self,raw=b'{}'):self.raw=raw;self.sent=[]
    def data(self,limit):
        if len(self.raw)>limit:raise ValueError('too large')
        return self.raw
    def payload(self,status,value):self.sent.append((status,value))


names={'VALUE':1};app=sf.App(names);r=sf.Registry(app)
names['VALUE']=2;assert app.VALUE==2,'the view follows the live module'
refuses(getattr,app,'MISSING');refuses(setattr,app,'VALUE',3)

r.get('thing',lambda q:{'id':q.arg('id')});r.post('thing/save',lambda q:(201,q.json(keys={'a'},optional={'b'})));r.get('thing/file/*',lambda q:q.tail)
for bad in ('Thing','thing','a/b/c/d/e','thing/../x','x y'):refuses(r.get,bad,None)
h=Handler();assert r.dispatch(h,'GET','/api/x/thing',{'id':['7']}) and h.sent==[(200,{'id':'7'})]
assert r.dispatch(h,'HEAD','/api/x/thing',{}) and not r.dispatch(h,'POST','/api/x/thing',{}) and not r.dispatch(h,'GET','/api/thing',{})
h=Handler();assert r.dispatch(h,'GET','/api/x/thing/file/ab_1-2',{}) and h.sent[0][1]=='ab_1-2'
for tail in ('../a','a.b','','a%2fb','a'*65):assert not r.dispatch(h,'GET','/api/x/thing/file/'+tail,{})
h=Handler(b'{"a":1,"b":2}');assert r.dispatch(h,'POST','/api/x/thing/save',{}) and h.sent==[(201,{'a':1,'b':2})]
for raw in (b'{"a":1,"a":2}',b'{"a":NaN}',b'[]',b'{}',b'{"a":1,"c":1}',b'\xff',b'{'):
    refuses(r.dispatch,Handler(raw),'POST','/api/x/thing/save',{})

r.root_field('note',lambda v,x:v if type(v) is str else None)
r.track_field('locks',lambda v,t,x:v if t['type']=='visual' else None)
r.clip_field('tag',lambda v,c,x:min(int(v),x.fps))
refuses(r.root_field,'note',None);refuses(r.clip_field,'Bad key',None)
raw={'note':'메모','tracks':[{'id':'t1','locks':1},{'id':'t2','locks':1}],'clips':[{'id':'c1','tag':99},{'id':'dropped','tag':1}]}
base={'fps':30,'width':1,'height':1,'assets':[],'tracks':[{'id':'t1','type':'visual'},{'id':'t2','type':'audio'}],'clips':[{'id':'c1'}]}
out=r.normalize(raw,base)
assert out['note']=='메모' and out['tracks'][0]['locks']==1 and 'locks' not in out['tracks'][1] and out['clips']==[{'id':'c1','tag':30}]
assert r.normalize({'note':3,'tracks':[],'clips':[]},{'fps':30,'width':1,'height':1,'assets':[],'tracks':[],'clips':[]}).get('note') is None

r.effect('softEdge',lambda e:{'size':int(e.get('size',3))},lambda chain,e,s:chain+[f"boxblur={e['size']}"])
r.effect('shimmer',lambda e:{},lambda chain,e,s:chain,temporal=True)
assert r.apply_effect(['[1:v]null'],{'type':'softEdge','enabled':True,'size':4},None)==['[1:v]null','boxblur=4']
assert r.is_static_effect({'type':'softEdge','enabled':True}) and not r.is_static_effect({'type':'shimmer','enabled':True}) and not r.is_static_effect({'type':'other','enabled':True})

r.prepare(lambda p,o:{**p,'steps':p['steps']+['late']},200);r.prepare(lambda p,o:{**p,'steps':p['steps']+[o.region]},10)
source={'steps':[]};assert r.prepare_render(source,region='zone')=={'steps':['zone','late']} and source=={'steps':[]}
r.video_tail(lambda p,label,stage:stage.graph.append(f'[{label}]hue=s=0[mono]') or 'mono')
stage=SimpleNamespace(graph=[]);assert r.finish_video({},'v0',stage)=='mono' and stage.graph==['[v0]hue=s=0[mono]']
assert r.finish_audio({})=='' and r.clip_audio_suffix({})==''
r.audio_tail(lambda p:['volume=.5','aphaser']);r.audio_tail(lambda p:None);r.clip_audio(lambda c:'agate')
assert r.finish_audio({})=='volume=.5,aphaser,' and r.clip_audio_suffix({})==',agate'
r.in_use(lambda p:'다국어 자막' if p.get('captions') else None)
plain={'clips':[{'effects':[{'type':'softEdge','enabled':False},{'type':'posterize','enabled':True}]}]}
assert r.used(plain)==[] and r.require_plain(plain,'교환 파일') is None
busy={'captions':1,'clips':[{'effects':[{'type':'softEdge','enabled':True}]},{}]}
assert r.used(busy)==['softEdge','다국어 자막'];refuses(r.require_plain,busy,'교환 파일')
r.marker_field('category',lambda v,m,x:v if v in ('todo','note') else None)
marked=r.normalize({'markers':[{'id':'m1','category':'todo'},{'id':'m2','category':'x'},3]},{'fps':30,'width':1,'height':1,'assets':[],'tracks':[],'clips':[],'markers':[{'id':'m1'},{'id':'m2'}]})
assert marked['markers']==[{'id':'m1','category':'todo'},{'id':'m2'}]
print('PASS studio feature registry')
