"""Grouping, windows and merge plans of transparent track layers."""
import sys
from pathlib import Path
from types import SimpleNamespace
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import track_layers as tl

def clip(ident,start,duration,track='V',**extra):return {'id':ident,'trackId':track,'kind':'image','start':start,'duration':duration,**extra}
def stage(**extra):return SimpleNamespace(**{**dict(graph=[],width=64,height=36,fps=30,duration=4,frames=120,transparent=False,region=None),**extra})
names=lambda groups:[(mode,[c['id'] for c in clips]) for mode,clips in groups]

# Clips with a blend mode of their own meet the lower tracks after the track stack.
a,b=clip('a',0,2),clip('b',1,2)
assert names(tl.group([a,b]))==[('normal',['a','b'])]
m=clip('m',1,.5,blendMode='multiply')
assert names(tl.group([a,m,clip('c',2,1)]))==[('normal',['a','c']),('multiply',['m'])]
assert names(tl.group([a,m,clip('c',1.2,1)]))==[('normal',['a']),('multiply',['m']),('normal',['c'])]
assert names(tl.group([clip('p',0,1,blendMode='screen'),clip('q',.5,1,blendMode='screen')]))==[('screen',['p']),('screen',['q'])]
assert names(tl.group([clip('p',0,1,blendMode='screen'),clip('q',1,1,blendMode='screen')]))==[('screen',['p','q'])]
assert tl.group([])==[]

assert tl.windows([clip('a',1/30,1/30),clip('b',2/30,1/30),clip('c',1,1)],30,120)==[(1,3),(30,60)]
assert tl.windows([a],30,120,(50,55))==[(50,55)] and tl.windows([a],30,120,(70,75))==[]
assert tl.windows([clip('a',.05,.1)],30,120)==[(2,5)]
assert tl.during([(1,3),(30,60)])=='gte(n,1)*lt(n,3)+gte(n,30)*lt(n,60)'

# A render: V has a stack, W is drawn as before.
calls=[]
def process(layer):calls.append((layer.tag,layer.windows));return layer.label+'_fx'
s=stage();clips=[clip('a',0,1),clip('b',1,1),clip('w',0,1,'W')]
layers=tl.TrackLayers(s,clips,{'V':tl.Rule(process)})
assert layers.holds(clips[0]) and not layers.holds(clips[2])
visual=layers.advance('V','0:v')
assert visual=='0:v'
for index in (0,1):layers.place(index,clips[index],None,'0','0',f'gte(n,{30*index})')
assert layers.advance('V',visual)=='0:v' and not calls
visual=layers.advance('W',visual)
assert visual=='layer0x0_over' and calls==[('layer0x0',[(0,60)])] and layers.advance(None,visual)==visual
assert s.graph[0].startswith('color=c=black@0:s=64x36:r=30:d=4.000000,format=rgba[layer0x0]') and s.graph[-1].startswith('[0:v][v1_fx]overlay=')
assert sum('color=c=black@0' in part for part in s.graph)==1

# Blend mode and opacity of a whole track, as a later track blend feature uses them.
s=stage();layers=tl.TrackLayers(s,clips[:1],{'V':tl.Rule(mode='screen',opacity=.5)})
layers.advance('V','0:v');layers.place(0,clips[0],None,'0','0','1')
assert layers.advance(None,'0:v')=='vlayer0x0'
text=';'.join(s.graph)
assert 'colorchannelmixer=aa=0.500000[layer0x0_fade]' in text and 'blend=all_mode=screen' in text and '[gbfrontlayer0x0]' in text
s=stage();tl.merge(s,'below','front','t',[(0,3)]);assert s.graph==["[below][front]overlay=x=0:y=0:enable='gte(t,-0.016666667)*lt(t,0.083333333)':eof_action=pass:repeatlast=0:format=auto[t_over]"]
s=stage(transparent=True);tl.merge(s,'below','front','t',[(0,3)]);assert ':alpha=straight[t_over]' in s.graph[0]

# Transitions stay inside the layer.  A partner on another layer is refused, not drawn wrongly.
def move(kind,**extra):return {'kind':kind,'fromId':'a','duration':.5,**extra}
for kind,part in (('dissolve','fade=t=in:st=0.499999000:d=0.500000000:alpha=1'),('dipWhite','geq=r=255:g=255:b=255'),('wipeLeft','blend=all_expr'),
                  ('pushLeft','colorchannelmixer=aa=0[trblank1]'),('slideUp','overlay=x='),('matchMove','format=gbrap,geq=')):
    s=stage();pair=[clip('a',0,1),clip('b',.5,1,transition=move(kind,dx=.1,dy=0))]
    layers=tl.TrackLayers(s,pair,{'V':tl.Rule(process)});layers.advance('V','0:v')
    layers.place(0,pair[0],None,'0','0','1');layers.place(1,pair[1],pair[1]['transition'],'0','0','1')
    assert part in ';'.join(s.graph),(kind,s.graph)
    assert not any('drawbox' in line or line.startswith('[0:v]') for line in s.graph),kind
pair=[clip('a',0,1,blendMode='screen'),clip('b',.5,1)]
s=stage();layers=tl.TrackLayers(s,pair,{'V':tl.Rule(process)});layers.advance('V','0:v');layers.place(0,pair[0],None,'0','0','1')
try:layers.place(1,pair[1],move('pushLeft'),'0','0','1')
except ValueError as error:assert str(error)==tl.PARTNER
else:raise AssertionError('split partners accepted')
print('PASS track layers: grouping, windows, merge, transitions')
