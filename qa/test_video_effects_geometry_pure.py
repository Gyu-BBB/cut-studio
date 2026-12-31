"""Geometry, graphics, look and time effects: both tables, both sets of formulas and the filter graphs.

With ``--render`` every effect also runs once through the local FFmpeg on a tiny picture (a minute or two).
"""
import json,math,subprocess,sys
from pathlib import Path
from types import SimpleNamespace
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import studio_features as sf
import video_effects_geometry as g

PIN=dict(topLeftX=12.5,topLeftY=8,topRightX=91.25,topRightY=-4.5,bottomRightX=80,bottomRightY=97,bottomLeftX=3,bottomLeftY=72)
LENSES=[dict(k1=-.2,k2=.05,centerX=40),dict(k1=.3,k2=.1),dict(k1=.18,k2=-.02,undo=True,centerY=62.5),dict(k1=-.4),dict(k1=-.9,k2=.9)]
SCRIPT='''
const G=require('./static/video-effects-geometry.js'),A=16/9,[pin,lenses]=JSON.parse(process.argv[1]);
globalThis.window={};const R=require('./static/effect-registry.js');for(const d of G.EFFECTS)R.register({...d,apply(){}});
const make=(type,v={})=>R.normalize({type,...v});
const active={};for(const d of G.EFFECTS){active[d.type]=[R.effective(make(d.type))];
  for(const zero of [0,100])active[d.type].push(R.effective(make(d.type,Object.fromEntries(Object.entries(d.params).map(([k,p])=>[k,(p.kind??'number')==='number'?Math.min(p.max,Math.max(p.min,zero)):p.value])))));}
console.log(JSON.stringify({
 table:G.EFFECTS.map(d=>[d.type,d.ko,Object.entries(d.params).map(([k,p])=>[k,p.kind??'number',p.min??null,p.max??null,p.value,p.step??null,p.choices?.map(c=>c[0])??null])]),
 labels:G.EFFECTS.every(d=>d.en&&d.aliases&&Object.values(d.params).every(p=>p.ko&&p.en&&(p.choices??[]).every(c=>c.length===3))),
 odd:make('geoCornerPin',{topLeftX:12.3456,topLeftY:-999,topRightX:'5',edgeMode:'x',edgeColor:'#ABCDEF'}),
 active,pin:G.quadMatrix(G.quad(make('geoCornerPin',pin))),crossed:G.quadMatrix([[0,0],[1,1],[1,0],[0,1]]),
 turned:G.rotatedQuad(make('geoRotate3d',{rotateX:20,rotateZ:-10}),A),shear:G.shearMatrix(make('geoShear',{shearY:-25}),A),
 frames:['cover','contain','stretch'].map(frameFit=>{const r=G.reframe(make('geoReframe',{frameFit,frameWidth:120,frameHeight:60,frameX:30,flipX:true}));return [...r.matrix,...r.bounds];}),
 lenses:lenses.map(v=>{const f=make('geoLens',v),turn=G.lensTurn(f.k1,f.k2);return [turn,G.lensZoom(f,A),...[.2,.7,1.1,1.9].map(r=>G.lensRadius(r,f,turn))];}),
 rnd:[[0,0,0],[17,7,1],[53999,9999,111]].map(v=>G.rnd(...v)),flash:[['timeStrobe',{}],['timeStrobe',{strobeEvery:6}],['timeStrobe',{strobeEvery:6,strobeLength:9}],['timeFilm',{}],['timeFilm',{filmFlicker:80}]].map(([k,v])=>G.flashRisk(make(k,v),30)),
 shake:[0,3,9,100].map(f=>G.shakeAt(f,7,2,6)),
 marks:G.filmMarks(make('timeFilm',{filmScratches:8,filmDust:12}),41),rays:G.rayScales(50),view:G.viewMatrix(make('vrReframe',{viewYaw:35,viewPitch:-20,viewRoll:12})),sepia:G.sepiaMatrix(40),
 handles:Object.fromEntries(Object.entries(G.handles).map(([type,points])=>{const f=make(type);return [type,points(f).map(p=>[...p.get(f),...p.get({...f,...p.set(f,.4,.3)})])];}))
}));'''
js=json.loads(subprocess.run(['node','-e',SCRIPT,json.dumps([PIN,LENSES])],cwd=ROOT,capture_output=True,check=True,timeout=30,encoding='utf-8').stdout)


def close(a,b,tolerance=1e-9):
    if isinstance(a,(list,tuple)):
        assert len(a)==len(b),(a,b)
        for x,y in zip(a,b):close(x,y,tolerance)
    else:assert abs(a-b)<=tolerance,(a,b)


def make(kind,**values):return g.normalize(kind,values)


# The browser and the renderer describe the same effects.
def row(rule):
    if rule[0]=='number':return ['number',rule[1],rule[2],rule[3],rule[4],None]
    return [rule[0],None,None,rule[1],None,list(rule[2]) if rule[0]=='select' else None]
assert js['table']==[[kind,label,[[key,*row(rule)] for key,rule in params.items()]] for kind,(label,params) in g.EFFECTS.items()]
assert js['labels'] and set(g.RENDER)==set(g.EFFECTS) and g.TEMPORAL<set(g.EFFECTS)
odd=make('geoCornerPin',topLeftX=12.3456,topLeftY=-999,topRightX='5',edgeMode='x',edgeColor='#ABCDEF')
assert odd=={key:js['odd'][key] for key in odd} and odd['topLeftX']==12.35 and odd['topLeftY']==-100 and odd['topRightX']==100 and odd['edgeColor']=='#abcdef'
for kind,(_,params) in g.EFFECTS.items():
    default=make(kind);assert g.normalize(kind,default)==default
    broken=g.normalize(kind,{key:value for key,value in zip(params,(float('nan'),10**400,True,None,[],{},'#zzzzzz')*4)})
    assert g.normalize(kind,broken)==broken
    states=[g.active(kind,default)]+[g.active(kind,{key:(min(rule[2],max(rule[1],v)) if rule[0]=='number' else rule[1]) for key,rule in params.items()}) for v in (0,100)]
    assert [bool(v) for v in states]==js['active'][kind],kind

# Shared formulas agree, and the four corners of the picture land on the four points.
quad=g.quad(make('geoCornerPin',**PIN));m=g.quad_matrix(quad);A=16/9
close(m,js['pin']);assert g.quad_matrix([(0,0),(1,1),(1,0),(0,1)]) is None and js['crossed'] is None
for (x,y),corner in zip(quad,((0,0),(1,0),(1,1),(0,1))):
    d=m[6]*x+m[7]*y+m[8];close([(m[0]*x+m[1]*y+m[2])/d,(m[3]*x+m[4]*y+m[5])/d],corner)
close(g.rotated_quad(make('geoRotate3d',rotateX=20,rotateZ=-10),A),js['turned'])
close(g.shear_matrix(make('geoShear',shearY=-25),A),js['shear'])
for fit,expected in zip(('cover','contain','stretch'),js['frames']):
    matrix,bounds=g.reframe(make('geoReframe',frameFit=fit,frameWidth=120,frameHeight=60,frameX=30,flipX=True),A);close([*matrix,*bounds],expected)
for values,expected in zip(LENSES,js['lenses']):
    f=make('geoLens',**values);turn=g.lens_turn(f['k1'],f['k2'])
    close([turn,g.lens_zoom(f,A),*(g.lens_radius(r,f,turn) for r in (.2,.7,1.1,1.9))],expected)
for k1,k2 in ((-.2,.05),(.15,.1)):  # distort, then undo with the same coefficients
    f=make('geoLens',k1=k1,k2=k2);back={**f,'undo':True};turn=g.lens_turn(k1,k2)
    for r in (.1,.5,1.):close(g.lens_radius(g.lens_radius(r,f,turn),back,turn),r,1e-5)
close([g.rnd(*v) for v in ((0,0,0),(17,7,1),(53999,9999,111))],js['rnd']);assert len({g.rnd(n,7,1) for n in range(500)})>480
lines,spots=g.film_marks(make('timeFilm',filmScratches=8,filmDust=12),41)
close([[x,int(b)] for x,b in lines],[[x,int(b)] for x,b in js['marks']['lines']]);close(spots,js['marks']['spots'])
view=g.view_matrix(make('vrReframe',viewYaw=35,viewPitch=-20,viewRoll=12));close(view,js['view'])
close([sum(view[3*i+k]*view[3*j+k] for k in range(3)) for i in range(3) for j in range(3)],[1,0,0,0,1,0,0,0,1])
close(g.view_matrix(make('vrReframe',viewYaw=90))[2::3],[1,0,0])  # a quarter turn looks to the right
close(g.ray_scales(50),js['rays']);close(sum(g.sepia_matrix(40),[]),js['sepia'],1e-6)
assert g.trail_weights(make('timeTrails',trailCount=2,trailGap=2,trailDecay=50))==[.25,0,.5,0,1]
for kind,points in js['handles'].items():
    assert kind in g.EFFECTS
    for _,_,u,v in points:close([u,v],[.4,.3])

# Every effect builds a graph with its own labels; a neutral one leaves the chain alone.
registry=sf.Registry(sf.App({}));g.register(registry)
def stage(**more):
    return SimpleNamespace(**{**dict(graph=[],tag='feature0_0',width=320,height=180,canvas=(320,180),fps=30,start=2,duration=1,frames=30,kind='video',clip=None),**more})
def build(kind,tag='feature0_0',**values):
    s=stage(tag=tag);chain=registry.apply_effect(['[1:v]null'],{'type':kind,'enabled':True,**make(kind,**values)},s)
    return ';'.join([*s.graph,','.join(chain)])
for kind in g.EFFECTS:
    values=PIN if kind=='geoCornerPin' else {}
    text=build(kind,**values)
    assert text!='[1:v]null' and text.count("'")%2==0 and 'nan' not in text and text.count('[1:v]null')==1,kind
    assert registry.effects[kind].temporal==(kind in g.TEMPORAL)
assert build('geoCornerPin')=='[1:v]null' and build('geoReframe',frameWidth=100,frameHeight=100)=='[1:v]null' and build('timeHold',holdFrames=1)=='[1:v]null'
assert 'feature9_9n' in build('geoSwirl',tag='feature9_9') and 'feature0_0' not in build('geoSwirl',tag='feature9_9')
def refuses(text,fn,*args,**kw):
    try:fn(*args,**kw)
    except ValueError as error:assert text in str(error),error
    else:raise AssertionError('expected a refusal')
refuses('꼭짓점',build,'geoCornerPin',topLeftX=100,topLeftY=100)
refuses('출력 한도',g.render,'lookSepia',['[1:v]null'],make('lookSepia'),stage(width=3840,height=2160,frames=54000))
refuses('기억할 프레임',g.render,'timeTrails',['[1:v]null'],make('timeTrails',trailCount=8,trailGap=6),stage(width=3840,height=2160))
assert 'floor((t-1.500000)*30+.5)' in g.render('timeStrobe',['[1:v]null'],make('timeStrobe'),stage(clip={'start':1.5}))[-1]
assert js['flash']==[0,5,0,0,15]  # more than three flashes a second is a warning
assert math.isclose(js['shake'][0],2*g.rnd(0,7,2)-1)
print('PASS geometry, graphics, look and time effects')

if '--render' in sys.argv:
    W,H=96,54
    # White dots mark the corners of the picture, 6 pixels wide.
    dots='255*lt(min(X,W-1-X),6)*lt(min(Y,H-1-Y),6)'
    source=f"color=c=black:s={W}x{H}:r=30:d=0.2,format=gbrap,geq=r='{dots}':g='X*2':b='mod(N*40+Y*4,256)':a=255,format=rgba,setpts=PTS+2/TB[in]"
    def picture(kind,values):
        s=stage(width=W,height=H,canvas=(W,H),frames=6,duration=.2,clip={'start':2.})
        chain=registry.apply_effect(['[in]null'],{'type':kind,'enabled':True,**make(kind,**values)},s)
        done=subprocess.run(['ffmpeg','-hide_banner','-loglevel','error','-nostdin','-filter_complex',';'.join([source,*s.graph,','.join(chain)+'[out]']),
            '-map','[out]','-fps_mode','passthrough','-f','rawvideo','-pix_fmt','rgba','-'],capture_output=True,timeout=120)
        assert done.returncode==0 and len(done.stdout)==6*W*H*4,(kind,done.stderr.decode(errors='replace')[-600:],len(done.stdout))
        return done.stdout
    for kind in g.EFFECTS:picture(kind,PIN if kind=='geoCornerPin' else {})
    inside=dict(topLeftX=20,topLeftY=15,topRightX=85,topRightY=25,bottomRightX=90,bottomRightY=90,bottomLeftX=10,bottomLeftY=80)
    out=picture('geoCornerPin',inside);points=g.quad(make('geoCornerPin',**inside))
    seen=[(x+.5,y+.5) for y in range(H) for x in range(W) if out[(y*W+x)*4+3]>127]
    for (x,y),(sx,sy) in zip(points,((-1,-1),(1,-1),(1,1),(-1,1))):
        # The outermost visible pixel towards each corner must be within one pixel of the typed point.
        far=max(seen,key=lambda p:sx*(p[0]-x*W)+sy*(p[1]-y*H))
        assert math.hypot(far[0]-x*W,far[1]-y*H)<=1.5 and out[(int(far[1]-sy)*W+int(far[0]-sx))*4]>127,(far,x*W,y*H)
    assert picture('timeFilm',{'filmWeave':100})==picture('timeFilm',{'filmWeave':100})!=picture('timeFilm',{'filmWeave':100,'seed':8})
    print('PASS geometry, graphics, look and time effects through FFmpeg')
