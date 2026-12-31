"""An imported marker list is accepted only when a save would keep every value."""
import json,sys
from pathlib import Path
from types import SimpleNamespace
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import marker_exchange
import studio_features


def validate(project):
    """Stands in for server.validate: keeps the marker fields that are registered."""
    if project.get('version')!=1:raise ValueError('version')
    result={'fps':30,'width':1280,'height':720,'tracks':[],'clips':[],'assets':[],
        'markers':[{key:marker[key] for key in ('id','name','time')} for marker in project['markers']]}
    return registry.normalize(project,result)


def note(value,marker,context):
    if type(value) is not str:raise ValueError('메모가 올바르지 않아요.')
    return value


registry=studio_features.Registry(studio_features.App({'validate':validate}))
registry.marker_field('note',note)
marker_exchange.register(registry)


def check(body):
    raw=json.dumps(body).encode()
    handler=SimpleNamespace(data=lambda limit:raw)
    fn,_=registry.find('POST','/api/x/marker-check')
    return fn(studio_features.Request(handler,registry.app,'POST',{},None))


marker={'id':'a','name':'시작','time':0.5}
assert check({'project':{'version':1,'markers':[marker,{**marker,'id':'b','note':'메모'}]}})=={'ok':True}
for body in ({'project':{'version':1,'markers':[{**marker,'colour':'red'}]}},
        {'project':{'version':1,'markers':[{**marker,'note':3}]}},
        {'project':{'version':2,'markers':[marker]}},{'project':{'version':1,'markers':[]},'more':1},{}):
    try:check(body)
    except ValueError:pass
    else:raise AssertionError(f'{body} was accepted')
print('PASS marker check')
