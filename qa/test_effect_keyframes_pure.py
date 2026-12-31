"""Volume keyframes: strict project field, render preparation and the filter FFmpeg receives."""
import sys
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import effect_keyframes as ek


def refused(value):
    try:ek.normalize(value,{'kind':'audio'})
    except ValueError:return True
    return False


key=lambda t,v,ease='linear',**more:{'t':t,'v':v,'ease':ease,**more}
rows=[key(0,.2,'smooth',curveA=0,curveB=.5),key(.5,1.8,'hold'),key(1,0)]
assert ek.normalize(rows,{'kind':'video'})==rows
assert ek.normalize(ek.normalize(rows))==rows
assert ek.normalize([])is None and ek.normalize(rows,{'kind':'image'}) is None
for bad in ('x',{},[1],[key(0,3)],[key(-.1,1)],[key(0,float('nan'))],[key(0,True)],[key(.5,1),key(.5,1)],[key(.5,1),key(.2,1)],
            [key(0,1,'jump')],[key(0,1,curveA=.6,curveB=.5)],[{**key(0,1),'note':1}],[{'t':0}],[key(i/20,1) for i in range(17)]):
    assert refused(bad),bad

clip={'id':'a','kind':'audio','volume':.4,'duration':4,'volumeKeys':rows}
project={'clips':[clip,{'id':'b','volume':.7}]}
ready=ek.prepare(project)
assert [c['volume'] for c in ready['clips']]==[1,.7] and clip['volume']==.4
assert ek.prepare({'clips':[{'id':'b','volume':.7}]})=={'clips':[{'id':'b','volume':.7}]}
for speed in ({'reverseVideo':True},{'speedCurve':'linear-150-50'},{'freezeAt':0}):
    try:ek.prepare({'clips':[{**clip,**speed}]})
    except ValueError as error:assert '볼륨 키프레임' in str(error)
    else:raise AssertionError(speed)

# A speed curve refuses such a clip before it is stored.
import clip_retime
assert not clip_retime.curve_conflict({}) and clip_retime.curve_conflict({'volumeKeys':rows})

frames,curve=ek.volume_filter(rows,4)
assert frames=='asetnsamples=n=128:p=0'
assert curve.startswith("volume=volume='") and curve.endswith("':eval=frame") and 'nan' not in curve
print('PASS test_effect_keyframes_pure')
