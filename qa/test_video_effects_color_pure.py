"""Colour effects: the server and the browser use the same parameters, clamping and arithmetic."""
import json
import random
import subprocess
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

ROOT=Path(__file__).resolve().parent.parent
sys.path.insert(0,str(ROOT))
import video_effects_color as color

random.seed(20261231)
SCRIPT='''
const fs=require('fs'),registry=require('./static/effect-registry.js'),c=require('./static/video-effects-color.js');
for(const def of c.EFFECTS)registry.register(def);
const input=JSON.parse(fs.readFileSync(0,'utf8')),out={params:{},labels:{},clean:[],active:[]};
for(const def of c.EFFECTS){
  out.labels[def.type]=def.ko;out.params[def.type]={};
  for(const [key,p] of Object.entries(def.params))out.params[def.type][key]=p.kind==='toggle'?p.value:p.kind==='select'?[p.choices.map(x=>x[0]),p.value]:[p.min,p.max,p.step,p.value];
}
for(const raw of input.clean){out.clean.push(registry.normalize(raw));out.active.push(registry.effective(raw));}
out.curves=input.curves.map(c.curveTables);out.luma=input.curves.map(c.lumaTable);
out.levels=input.levels.map(c.levelTables);out.balance=input.balance.map(c.balanceTables);out.matrix=input.matrix.map(c.matrixRows);
out.selective=input.selective.map(e=>input.colors.map(rgb=>c.selective(e)(...rgb)));
out.convert=input.convert.map(e=>input.colors.map(rgb=>c.convert(e)(...rgb)));
out.boxes=input.boxes.map(([e,w,h])=>c.scopeBox(e,w,h));
console.log(JSON.stringify(out));
'''


def clean(kind,**values):
    return (color.clean_curves if kind=='toneCurves' else lambda item:color._clean(kind,item))(values)


def close(a,b,limit=1e-9):
    if isinstance(a,(list,tuple)):return len(a)==len(b) and all(close(x,y,limit) for x,y in zip(a,b))
    return a==b or a is not None and b is not None and abs(a-b)<=limit


# -- The same catalogue and the same arithmetic in both languages
noise=[None,True,'x',-1e9,1e9,0,.5,1.005,2.5,-2.5,33.333,99.95,254.5]
raws=[]
for kind,params in color.PARAMS.items():
    raws.append({'type':kind})
    for _ in range(12):
        raws.append({'type':kind,**{key:random.choice([*noise,random.uniform(-260,460),*(spec[0] if type(spec) is tuple and type(spec[0]) is tuple else ())])
                                    for key,spec in params.items() if random.random()<.8}})
raws=[{k:v for k,v in raw.items() if v is not None} for raw in raws]
ramp5={'rgb':[[0,0],[64,40],[128,128],[192,220],[255,255]],'red':[[0,10],[60,70],[128,120],[200,210],[255,250]],
    'green':[[0,0],[50,90],[100,95],[180,160],[255,255]],'blue':[[10,0],[70,50],[130,140],[190,200],[245,255]],'luma':[[0,0],[64,30],[128,140],[192,225],[255,255]]}
curves=[clean('toneCurves',nodes=ramp5),clean('toneCurves',nodes=ramp5,interpolation='linear'),clean('toneCurves',nodes={'red':[[0,255],[255,0]]}),clean('toneCurves')]
levels=[clean('colorLevels',inBlack=16,inWhite=235,gamma=1.8,redGamma=.6,blueOutBlack=30,greenOutWhite=200),clean('colorLevels',inBlack=200,inWhite=100),clean('colorLevels')]
balance=[clean('autoBalance',redGain=70.5,blueGain=165.5,exposure=.23,blackPoint=16.9,whitePoint=97.9),clean('autoBalance')]
mixed=dict(redFromRed=50,redFromGreen=70,redFromBlue=-30,greenFromRed=20,greenFromGreen=90,greenFromBlue=10,blueFromRed=-40,blueFromGreen=30,blueFromBlue=140,redOffset=10,greenOffset=-5)
matrix=[clean('colorMatrix',**mixed,**more) for more in ({},{'keepSum':True},{'useGreen':False},{'view':'luma'},{'view':'blue'})]
selections=[clean('selectiveColor',hueShift=40),clean('selectiveColor',hue=200,hueWidth=41,hueSoft=0,saturation=-70,lightness=20,invert=True),
    clean('selectiveColor',hueWidth=360,satMin=0,vibrance=60,lightness=-30),clean('selectiveColor',hue=120,maskView='overlay',saturation=50),clean('selectiveColor',hue=300,maskView='matte')]
spaces=[clean('colorConvert',matrixFrom='bt601'),clean('colorConvert',rangeFrom='limited',gamutFrom='bt2020'),clean('colorConvert',rangeTo='limited',matrixTo='bt2020',gamutTo='p3',gamutFrom='bt601pal')]
colors=[[a,b,c] for a in (0,1) for b in (0,1) for c in (0,1)]+[[v/255]*3 for v in range(0,256,15)]+[[random.randrange(256)/255 for _ in range(3)] for _ in range(150)]
boxes=[(clean('scopeOverlay',scope=scope,size=size,posX=x,posY=y),w,h) for scope,size,x,y,w,h in (('waveform',35,100,100,1920,1080),('parade',100,0,50,640,360),('vectorscope',60,50,0,1080,1920),('vectorscope',100,100,100,1920,1080),('histogram',10,33,67,8,6))]
sent={'clean':raws,'curves':curves,'levels':levels,'balance':balance,'matrix':matrix,'selective':selections,'convert':spaces,'colors':colors,'boxes':boxes}
run=subprocess.run(['node','-e',SCRIPT],input=json.dumps(sent),capture_output=True,text=True,encoding='utf-8',cwd=ROOT,timeout=20)
assert run.returncode==0,run.stderr
js=json.loads(run.stdout)
assert js['params']==json.loads(json.dumps(color.PARAMS)) and js['labels']==color.LABELS and set(color.RENDER)==set(color.PARAMS)
for raw,browser in zip(raws,js['clean']):
    values=color._clean(raw['type'],raw)
    assert {k:v for k,v in browser.items() if k not in ('type','enabled')}==values,(raw,browser,values)
    assert color._clean(raw['type'],values)==values
assert js['curves']==[color.curve_tables(e) for e in curves] and close(js['luma'],[color.luma_table(e) for e in curves])
assert js['levels']==[color.level_tables(e) for e in levels] and js['balance']==[color.balance_tables(e) for e in balance]
assert close(js['matrix'],[color.matrix_rows(e) for e in matrix])
assert close(js['selective'],[[color.selective(e)(*rgb) for rgb in colors] for e in selections])
assert close(js['convert'],[[color.convert(e)(*rgb) for rgb in colors] for e in spaces])
assert js['boxes']==[list(color.scope_box(*row)) for row in boxes]
for (_,w,h),(x,y,bw,bh) in zip(boxes,js['boxes']):assert 0<=x<=w-bw and 0<=y<=h-bh and bw>0 and bh>0

# -- Curves: every control point is met, monotone nodes stay monotone, nothing overshoots
only=lambda channel:clean('toneCurves',nodes={channel:ramp5[channel]})
for i,channel in enumerate(('red','green','blue')):
    table=color.curve_tables(only(channel))[i]
    assert all(table[x]==y for x,y in ramp5[channel]) and table==sorted(table) and table!=list(range(256))
    assert all(other==list(range(256)) for j,other in enumerate(color.curve_tables(only(channel))) if j!=i)
master=color.curve_tables(only('rgb'));assert master[0]==master[1]==master[2] and all(master[0][x]==y for x,y in ramp5['rgb'])
peak=color.curve([[0,0],[100,200],[110,200],[255,40]]);assert all(0<=peak(x)<=200 for x in range(256)) and peak(105)==200
shift=color.luma_shift(color.luma_table(only('luma')));r,g,b=shift(.5,.4,.3);assert close([r-g,g-b],[.1,.1])
for bad in ([],{'rgb':[[0,0]]},{'rgb':[[0,0],[0,9]]},{'rgb':[[0,0],[300,9]]},{'alpha':[[0,0],[255,255]]},{'rgb':[[0,0],[1.5,9]]},{'rgb':[[i,0] for i in range(17)]},{'rgb':[[0,True],[5,5]]}):
    try:color.curve_nodes(bad)
    except ValueError as error:assert '곡선' in str(error)
    else:raise AssertionError(bad)
assert clean('toneCurves',nodes=ramp5)['nodes']==ramp5 and 'nodes' not in clean('toneCurves')

# -- Levels: input and output range and gamma at known codes
table=color.level_tables(clean('colorLevels',inBlack=16,inWhite=235,outBlack=10,outWhite=240,gamma=2))[0]
assert table[0]==table[16]==10 and table[235]==table[255]==240 and table[71]==color.code(10+230*(55/219)**.5)

# -- Matrix: the two-point cube gives the independent result for every patch, clipping included
def through_cube(rows,rgb):
    corners=[list(map(float,line.split())) for line in color.affine_lines(rows)[1:]];r,g,b=(v/255 for v in rgb)
    weights=[(r if i&1 else 1-r)*(g if i&2 else 1-g)*(b if i&4 else 1-b) for i in range(8)]
    return [min(255,max(0,int(255*sum(w*c[k] for w,c in zip(weights,corners))))) for k in range(3)]
patches=[[255,0,0],[0,255,0],[0,0,255],[255,255,255],[0,0,0],[200,30,90]]+[[random.randrange(256) for _ in range(3)] for _ in range(200)]
percent=[[50,70,-30],[20,90,10],[-40,30,140]];offset=[10,-5,0]
for rgb in patches:
    # Whole numbers only: percent times code, rounded half up.
    want=[min(255,max(0,(sum(p*v for p,v in zip(row,rgb))+255*o+50)//100)) for row,o in zip(percent,offset)]
    assert through_cube(color.matrix_rows(matrix[0]),rgb)==want
    assert through_cube(color.matrix_rows(matrix[2]),rgb)==[want[0],rgb[1],want[2]],'an unprocessed plane keeps its codes'
assert through_cube(color.matrix_rows(matrix[1]),[180,180,180])==[206,167,180]
assert close([sum(row[:3]) for row in color.matrix_rows(matrix[1])],[1,1,1])

# -- Selective colour: only the chosen hue of the six colour chart moves, with a soft edge
chart={'red':(1,0,0),'yellow':(1,1,0),'green':(0,1,0),'cyan':(0,1,1),'blue':(0,0,1),'magenta':(1,0,1)}
change=color.selective(clean('selectiveColor',hue=120,hueShift=50,saturation=-20))
assert [name for name,rgb in chart.items() if tuple(change(*rgb))!=rgb]==['green'] and tuple(change(.5,.5,.5))==(.5,.5,.5)
belongs=color.weight(clean('selectiveColor',hue=0,hueWidth=60,hueSoft=20))
edge=[belongs(*color._from_hsl(h,1,.5)) for h in range(0,61)]
assert edge[:30]==[1]*30 and edge[50:]==[0]*11 and edge==sorted(edge,reverse=True) and close(edge[40],.5,1e-6)
assert max(a-b for a,b in zip(edge,edge[1:]))<.08

# -- Colour space: range, matrix and gamut at known values
to_full=color.convert(clean('colorConvert',rangeFrom='limited'));to_limited=color.convert(clean('colorConvert',rangeTo='limited'))
assert close(to_full(16/255,235/255,16/255),[0,1,0]) and close(to_limited(0,1,.5),[16/255,235/255,125.5/255])
r,g,b=(.8,.3,.1);y=.299*r+.587*g+.114*b;cb,cr=(b-y)/1.772,(r-y)/1.402
fixed=color.convert(clean('colorConvert',matrixFrom='bt601',matrixTo='bt709'))(r,g,b)
assert close(fixed,[y+1.5748*cr,y-.1873242729*cb-.4681242729*cr,y+1.8556*cb],1e-6)
wide=color.convert(clean('colorConvert',gamutFrom='bt2020'))
assert close(wide(1,1,1),[1,1,1],1e-6) and close(wide(1,0,0),[1,0,0]),'colours outside BT.709 are cut'
assert close(color.gamut_rows(clean('colorConvert',gamutFrom='bt2020'))[0],[1.6605,-.5876,-.0728],1e-4)

# -- Render stages
with tempfile.TemporaryDirectory() as folder:
    stage=SimpleNamespace(graph=[],tag='feature0_0',width=640,height=360,temp=Path(folder),localpath=str)
    for kind,render in color.RENDER.items():
        neutral=clean(kind,**({'opacity':0} if kind=='scopeOverlay' else {}));chain=['[0:v]format=rgba']
        assert render(chain,neutral,stage) is chain and not stage.graph,kind
    for effect in levels[:2]*2:color.render_levels(['[0:v]null'],effect,stage)
    assert len(list(Path(folder).iterdir()))==2,'equal settings share one table'
    tail=color.render_scope(['[0:v]null'],clean('scopeOverlay',scope='vectorscope'),stage)
    assert len(stage.graph)==4 and tail[0].startswith('[feature0_0_base][feature0_0_scope]overlay=') and 'premultiply' not in ''.join(stage.graph)
    color.MAX_TABLES=3
    try:color.render_levels(['[0:v]null'],clean('colorLevels',gamma=2),stage)
    except ValueError as error:assert '조합이 너무 많아요' in str(error)
    else:raise AssertionError('the number of tables is bounded')
listing=' ... overlay VV->V x\n .S. waveform V->V x\n ... histogram V->V x\n ... blend VV->V x\n ... drawgrid V->V x\n'
assert color.missing_filters(listing)==['vectorscope']
assert color.pixel_format_facts('yuv422p10le')==(10,'4:2:2',False) and color.pixel_format_facts('yuva444p10le')==(10,'4:4:4',True) and color.pixel_format_facts('yuv420p')==(8,'4:2:0',False)
print('PASS colour effects: server and browser agree')
