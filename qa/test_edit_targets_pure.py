"""Track fields for edit switches: strict, lossless, and the same after a second pass."""
import sys
from pathlib import Path
from types import SimpleNamespace
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import edit_targets
import studio_features


def project():
    return {'fps':30,'width':1280,'height':720,'assets':[],'clips':[],
        'tracks':[{'id':'v1','name':'영상 1','type':'visual'},{'id':'a1','name':'오디오 1','type':'audio'}]}


registry=studio_features.Registry(studio_features.App({}))
edit_targets.register(registry)
raw=project()
raw['tracks'][0].update(editOff=True,insertTarget=False)
raw['tracks'][1].update(insertTarget=True)
once=registry.normalize(raw,project())
assert once['tracks']==raw['tracks'],'both switches are kept exactly'
assert registry.normalize(once,project())==once,'a second pass changes nothing'
assert registry.normalize(project(),project())==project(),'absent switches stay absent'

for key in ('editOff','insertTarget'):
    for value in (1,0,'true',None,[],{}):
        broken=project()
        broken['tracks'][0][key]=value
        try:registry.normalize(broken,project())
        except ValueError as error:assert '영상 1' in str(error)
        else:raise AssertionError(f'{key}={value!r} was accepted')

assert edit_targets.flag(False,{'name':'V'},SimpleNamespace()) is False
print('PASS edit target fields')
