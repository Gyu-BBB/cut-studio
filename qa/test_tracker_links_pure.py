"""Tracker paths in the project: strict, lossless field and asset remapping."""
import copy
import sys
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import tracker_links as tl

point=lambda f,**more:{'f':f,'x':.25,'y':.5,'angle':-12.5,'scale':1.1,**more}
path=lambda **more:{'id':'p1','name':'공 추적','assetId':'a1','fps':30,'points':[point(30),point(90,x=.123456)],**more}
rows=[path(),path(id='p2',name='Path 2')]
assert tl.normalize([path(name='🫠 가 　b')])[0]['name']=='🫠 가 　b'
assert tl.normalize(rows)==rows and tl.normalize(tl.normalize(rows))==rows and tl.normalize([]) is None
bad=[{},[path(),path()],[path(name='')],[path(name=' x')],[path(name='a\nb')],[path(name='a\u2028b')],[path(name='\ud800')],[path(name='x'*61)],[path(id='../x')],[path(assetId=1)],[path(fps=29)],
     [path(points=[point(1)])],[path(points=[point(5),point(5)])],[path(points=[point(0),point(1,x=1.1)])],[path(points=[point(0),point(1,angle=float('nan'))])],
     [path(points=[point(0),point(True)])],[path(points=[point(0),point(1,note=1)])],[path(extra=1)],[path(id=f'p{i}') for i in range(33)],
     [path(points=[point(i) for i in range(129)])]]
for value in bad:
    try:tl.normalize(value)
    except ValueError as error:assert str(error)==tl.INVALID
    else:raise AssertionError(value)
project={'trackPaths':copy.deepcopy(rows)};tl.remap(project,{'a1':'b9'})
assert [p['assetId'] for p in project['trackPaths']]==['b9','b9'];tl.remap({},{'a1':'b9'})
print('PASS test_tracker_links_pure')
