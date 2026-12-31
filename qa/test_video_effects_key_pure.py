"""Key, matte, alpha and mask effects: both tables agree, and the FFmpeg filters give the same
bytes as the browser arithmetic on alpha steps, thin edges and random colours."""
import base64,itertools,json,random,shutil,subprocess,sys,tempfile
from pathlib import Path
from types import SimpleNamespace
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import studio_features
import video_effects_key as key

W,H=96,64
registry=studio_features.Registry(studio_features.App({}));key.register(registry)
JS='''
const key=require('./static/video-effects-key.js'),registry=require('./static/effect-registry.js');
const input=JSON.parse(require('fs').readFileSync(0,'utf8')),out={};
const bytes=s=>new Uint8ClampedArray(Buffer.from(s,'base64'));
out.table=Object.fromEntries(registry.all().map(d=>[d.type,Object.fromEntries(Object.entries(d.params).map(([k,p])=>[k,
  {kind:p.kind??'number',value:p.value,min:p.min,max:p.max,step:p.step,choices:k==='matteAsset'?undefined:p.choices?.map(c=>c[0])}]))]));
out.labels=registry.all().every(d=>d.ko&&d.en&&d.aliases&&Object.values(d.params).every(p=>p.ko&&p.en&&(p.choices??[]).every(c=>c[1]&&c[2])));
out.normal=input.normal.map(f=>registry.normalize(f));
out.active=input.active.map(f=>registry.effective(f));
out.pictures=input.cases.map(list=>{
  let data=bytes(input.picture),kept=null;
  for(const f of list){
    if(f.type==='maskStart'){kept=data.slice();continue;}
    data=key.pixels(registry.normalize(f),data,input.width,input.height,{other:f.type==='assetMatte'?bytes(input.matte):kept});
  }
  return Buffer.from(data).toString('base64');
});
out.pairing=input.pairing.map(list=>key.pairing(list));
out.matteIds=key.matteIds({clips:[{effects:[{type:'assetMatte',matteAsset:'m1'},{type:'assetMatte',matteAsset:''}]},{}],trackEffects:{v1:[{type:'assetMatte',matteAsset:'m3'}]}});
out.frames=input.frames.map(([f,clip,duration,fps,count])=>Array.from({length:count},(_,n)=>key.matteFrame(f,clip,duration,fps,n)??null));
console.log(JSON.stringify(out));
'''


def effect(kind,**values):
    return {'type':kind,'enabled':True,**registry.effects[kind].normalize(values)}


def refuses(fn,*args):
    try:fn(*args)
    except ValueError as error:return str(error)
    raise AssertionError('expected a refusal')


# Alpha steps, one-pixel lines, opaque and transparent blocks over random and skin colours.
rng=random.Random(7);picture=bytearray();matte=bytearray()
for y in range(H):
    for x in range(W):
        colour=[(0,255,0),(12,200,40),(30,60,220),(224,172,140),(128,128,128)][(x//8+y//8)%5] if y<32 else tuple(rng.randrange(256) for _ in range(3))
        alpha=(x//6)*17 if y<20 else 255*(x%9==0 or y%7==0) if y<44 else 255
        picture+=bytes((*colour,alpha));matte+=bytes((x*255//(W-1),y*4,(x*y)%256,255-x))

CASES=[[effect('modelKey',keyModel=m,**v)] for m in ('rgb','chroma','hue','luma') for v in (
    {},{'keyRange':0,'keySoft':0},{'keyRange':35,'keySoft':0,'lumaHigh':60},{'keyColor':'#1e3cdc','keyRange':12.5,'keySoft':30,'keyInvert':True,'lumaLow':80,'lumaHigh':20},
    {'keySoft':100,'keyRange':100,'keyStrength':40,'keySaturation':0})]
CASES+=[[effect('modelKey',keyModel='hue',keyColor='#808080')]]
CASES+=[[effect('matteRefine',**v)] for v in ({'cleanBlack':20,'cleanWhite':80},{'cleanBlack':60,'cleanWhite':40},{'spillAmount':100},{'spillAmount':45,'spillColor':'blue'},{'spillAmount':70,'spillColor':'red'},{'showMatte':True})]
CASES+=[[effect('alphaMorph',alphaOp=op,alphaSize=n)] for op in ('grow','shrink') for n in range(1,9)]
CASES+=[[effect('alphaMorph',alphaOp=op,alphaSize=2)] for op in ('open','close')]
CASES+=[[effect('alphaMorph',alphaOp=op,**v)] for op,v in (('threshold',{'alphaLevel':120}),('invert',{}),('levels',{'alphaLow':30,'alphaHigh':200}),('levels',{'alphaGamma':2.2}),('premultiply',{}),('unpremultiply',{}))]
CASES+=[[effect('channelOps',channelFrom=a,channelTo=b,channelMode=m,channelInvert=i,channelAmount=n)] for a,b,m,i,n in (
    ('luma','alpha','replace',False,100),('alpha','rgb','replace',False,100),('red','alpha','multiply',True,100),('green','blue','add',False,60),
    ('blue','red','subtract',False,100),('luma','green','minimum',True,100),('alpha','red','maximum',False,33))]
# Two effects before, inside and after the mask, then other regions.
two=lambda:[effect('channelOps',channelFrom='red',channelTo='blue'),effect('alphaMorph',alphaOp='grow')]
inner=lambda:[effect('channelOps',channelFrom='luma',channelTo='rgb',channelInvert=True),effect('alphaMorph',alphaOp='invert')]
FULL=two()+[effect('maskStart')]+inner()+[effect('maskApply',maskWidth=60,maskHeight=50,maskFeather=10,maskAngle=20)]+two()
CASES+=[FULL]+[[effect('maskStart')]+inner()+[effect('maskApply',**v)] for v in (
    {},{'maskSource':'rectangle','maskX':30,'maskWidth':40,'maskHeight':150},{'maskSource':'luma','maskLow':20,'maskHigh':70,'maskAmount':50},
    {'maskSource':'alpha','maskInvert':True},{'maskSource':'luma','maskLow':50,'maskHigh':50},{'maskWidth':0,'maskFeather':4},{'maskAmount':0})]
CASES+=[[effect('maskStart')]+inner()+[effect('maskApply'),effect('maskStart')]+two()+[effect('maskApply',maskInvert=True)]]
CASES+=[[effect('assetMatte',matteAsset='m1',matteChannel=c,matteInvert=i)] for c in ('luma','alpha') for i in (False,True)]
BLUR=[[effect('alphaMorph',alphaOp='blur',alphaSize=3)],[effect('matteRefine',edgeSoft=2.5)]]

normal=[{'type':kind,**{name:value for name in table}} for kind,table in key.PARAMS.items() if kind!='assetMatte'
        for value in (None,-1e308,1e308,3,7.26,49.75,.05,True,False,'luma','#ABCDEF','없음',[1],{})]
active=[effect(kind,**v) for kind,v in (('modelKey',{'keyStrength':0}),('matteRefine',{}),('alphaMorph',{'alphaSize':0}),('alphaMorph',{'alphaOp':'levels'}),
    ('channelOps',{'channelAmount':0}),('channelOps',{'channelFrom':'alpha'}),('modelKey',{}),('alphaMorph',{}),('channelOps',{}))]
s,a,x={'type':'maskStart','enabled':True},{'type':'maskApply','enabled':True},{'type':'posterize','enabled':True}
off=lambda f:{**f,'enabled':False}
pairing=[[s,x,a],[s,x],[x,a],[s,s,a],[s,off(a),x],[off(s),x,a],[s,a,s,a],[]]
video={'id':'c1','kind':'video','sourceIn':1,'ratePercent':100}
frames=[[effect('assetMatte',**f),clip,duration,30,70] for f,clip,duration in (
    ({},video,3),({'matteSync':'clip'},video,1),({'matteOffset':-40},video,3),({'matteOffset':-40,'matteEnd':'none'},video,1),
    ({'matteEnd':'loop','matteOffset':-7},video,1),({'matteEnd':'none'},None,1),({},{**video,'ratePercent':200},9),({'matteOffset':900},video,2))]
request={'width':W,'height':H,'picture':base64.b64encode(picture).decode(),'matte':base64.b64encode(matte).decode(),'normal':normal,'active':active,
    'cases':CASES+BLUR,'pairing':pairing,'frames':frames}
run=subprocess.run(['node','-e',JS],cwd=ROOT,input=json.dumps(request).encode(),capture_output=True)
assert run.returncode==0,run.stderr.decode()
js=json.loads(run.stdout)

# The same types, names, kinds, ranges and defaults on both sides, with labels for each.
def row(spec):
    kind=spec[0]
    if kind=='number':return {'kind':kind,'value':spec[4],'min':spec[1],'max':spec[2],'step':spec[3]}
    if kind=='select':return {'kind':kind,'value':spec[1],'choices':list(spec[2])}
    return {'kind':'select' if kind=='asset' else kind,'value':spec[1]}
assert js['labels'] and js['table']=={kind:{name:row(spec) for name,spec in table.items()} for kind,table in key.PARAMS.items()}
for raw,browser in zip(normal,js['normal']):
    mine=registry.effects[raw['type']].normalize(raw)
    assert {k:v for k,v in browser.items() if k not in ('type','enabled')}==mine,(raw,browser,mine)
    assert registry.effects[raw['type']].normalize(mine)==mine
for bad in (None,'../x','a b',3,'x'*65):assert effect('assetMatte',matteAsset=bad)['matteAsset']==''
assert effect('alphaMorph',alphaSize=10**400)['alphaSize']==16 and effect('alphaMorph',alphaSize=float('nan'))['alphaSize']==1
assert js['active']==[False]*6+[True]*3
stage=lambda n,graph,**more:SimpleNamespace(**{'graph':graph,'tag':f'feature1_{n}','width':W,'height':H,'fps':30,'start':0,'duration':1/30,'frames':1,'kind':'image','clip':None,**more})
for fx in active[:6]:assert registry.apply_effect(['[a]null'],fx,stage(0,[]))==['[a]null'],'a neutral effect adds no filter'

# Pairs, ignored halves and nesting.
assert [(p['pairs'],p['ignored'],p['nested']) for p in js['pairing']]==[
    ([[0,2]],[],[]),([],[0],[]),([],[1],[]),([[0,2]],[],[1]),([],[0],[]),([],[2],[]),([[0,1],[2,3]],[],[]),([],[],[])]
graph=[];chain=registry.apply_effect(['[a]null'],effect('maskStart'),stage(0,graph,clip={'id':'c-1'}))
assert '다른 마스크 시작' in refuses(registry.apply_effect,chain,effect('maskStart'),stage(1,graph,clip={'id':'c-1'}))
assert registry.apply_effect(['[b]null'],effect('maskApply'),stage(1,[','.join(chain)],clip={'id':'c-2'}))==['[b]null'],'another clip never closes this mask'

# Each output frame of the plan reads the frame the preview shows.
for (fx,clip,duration,fps,count),shown in zip(frames,js['frames']):
    first,rate,lead=key.matte_plan(fx,clip,duration,fps,count);total=int(duration*fps)
    for n in range(count):
        at=None if first is None else first+max(0,n-lead)*rate//100
        if fx['matteEnd']=='loop':at%=total
        elif at is not None and at>=total:at=None if fx['matteEnd']=='none' else total-1
        if n<lead and fx['matteEnd']=='none':at=None
        assert at==shown[n],(fx,n,at,shown[n])
assert '클립 시작' in refuses(key.matte_plan,effect('assetMatte'),{**video,'reverseVideo':True},1,30,1)
missing=SimpleNamespace(read_asset=lambda _:(_ for _ in ()).throw(FileNotFoundError()))
assert '고르세요' in refuses(key.render_matte,missing,['[a]null'],effect('assetMatte'),stage(0,[]))
assert '찾을 수 없어요' in refuses(key.render_matte,missing,['[a]null'],effect('assetMatte',matteAsset='gone'),stage(0,[]))
project={'clips':[{'effects':[effect('assetMatte',matteAsset='m1')]},{}],'masterEffects':[effect('assetMatte',matteAsset='m1')]};registry.apply_remap(project,{'m1':'m2'})
assert project['clips'][0]['effects'][0]['matteAsset']==project['masterEffects'][0]['matteAsset']=='m2'
assert js['matteIds']==['m1','m3']
assert '너무 커요' in refuses(registry.apply_effect,['[a]null'],effect('modelKey'),stage(0,[],frames=10**8))


def exported(cases):
    """The cases in one FFmpeg run, stacked on top of each other."""
    app=SimpleNamespace(read_asset=lambda _:({'type':'image'},Path('matte.png')),file_input=lambda _:[])
    used=itertools.count(1);count=len(cases);graph=[f'[0:v]split={count}'+''.join(f'[in{i}]' for i in range(count))]
    for i,effects in enumerate(cases):
        chain=[f'[in{i}]null']
        for n,fx in enumerate(effects):
            st=stage(n,graph,tag=f'feature{i}_{n}',clip={'id':f'clip-{i}'} if i%2 else None)
            if fx['type']=='assetMatte':
                st.add_input=lambda _:next(used)
                chain=key.render_matte(app,chain,fx,st)
            else:chain=registry.apply_effect(chain,fx,st)
        graph.append(','.join(chain)+f'[out{i}]')
    graph.append(''.join(f'[out{i}]' for i in range(count))+(f'vstack=inputs={count}[out]' if count>1 else 'null[out]'))
    raw=['-f','rawvideo','-pixel_format','rgba','-video_size',f'{W}x{H}','-i']
    with tempfile.TemporaryDirectory() as temp:
        for name,data in (('a',picture),('b',matte),('graph',';'.join(graph).encode())):(Path(temp)/name).write_bytes(data)
        done=subprocess.run(['ffmpeg','-v','error','-filter_complex_threads','1',*raw,str(Path(temp)/'a'),*[*raw,str(Path(temp)/'b')]*4,
            '-/filter_complex',str(Path(temp)/'graph'),'-map','[out]','-frames:v','1','-f','rawvideo','-pix_fmt','rgba','-'],capture_output=True)
    assert done.returncode==0 and not done.stderr,(done.returncode,done.stderr.decode()[-1500:])
    size=W*H*4
    return [done.stdout[i*size:(i+1)*size] for i in range(count)]


if shutil.which('ffmpeg'):
    every=list(range(len(CASES+BLUR)));groups=[every[i:i+25] for i in range(0,len(every),25)]
    for group in groups:
        for i,mine in zip(group,exported([(CASES+BLUR)[i] for i in group])):
            gaps=[abs(p-q) for p,q in zip(mine,base64.b64decode(js['pictures'][i]))];effects=(CASES+BLUR)[i]
            # FFmpeg's fast Gaussian is an approximation: compare the average there.
            assert sum(gaps)/len(gaps)<1 if effects in BLUR else max(gaps)<=1,(effects,max(gaps),sum(g>1 for g in gaps))
    print(f'PASS key and matte effects: tables, pairs, matte timing, {len(CASES)} FFmpeg cases within 1 code')
else:print('PASS key and matte effects: tables, pairs, matte timing (FFmpeg not found, filters not compared)')
