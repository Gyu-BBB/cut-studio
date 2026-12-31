"""Keying, matte and alpha effects: colour-model key, matte refinement, alpha and channel
operations, the mask start/apply pair and an external matte from the media bin.

static/video-effects-key.js holds the same tables and formulas for the preview; compare the
two side by side.  Every effect takes straight-alpha RGBA and returns it in the same size.
Colour math runs through lookup-table filters: FFmpeg evaluates an expression per table entry
or once per clip, never per pixel and frame, so long clips stay fast.
"""
import math
import re

LUMA=(.2126,.7152,.0722)
# Two colour axes in 8 bits around 128.  The factors avoid products that end in exactly .5,
# which FFmpeg and JavaScript round differently.
CHROMA_SCALE=.9973
CHROMA_U=tuple(round(v*CHROMA_SCALE/1.8556,5) for v in (-.2126,-.7152,.9278))
CHROMA_V=tuple(round(v*CHROMA_SCALE/1.5748,5) for v in (.7874,-.7152,-.0722))
HUE_U=(.4974,-.2487,-.2487)
HUE_V=(0,.43076,-.43076)
HUE_FLOOR=.001  # Angles are rounded, so an exact match needs a little room.

MAX_FRAME=7680*4320
MAX_PIXELS=1920*1080*30*60*30
TOO_BIG='키·매트 효과의 계산량이 너무 커요. 클립 길이나 해상도를 줄이세요.'
NESTED='마스크 시작 안에 다른 마스크 시작을 넣을 수 없어요. 앞의 마스크를 먼저 적용하세요.'

# ('number', low, high, step, default), ('select', default, choices), ('toggle', default),
# ('color', default) and ('asset', default), an asset ID of the project.
PARAMS={
    'modelKey':{
        'keyModel':('select','chroma',('rgb','chroma','hue','luma')),
        'keyColor':('color','#00ff00'),
        'keyRange':('number',0,100,.5,20),
        'keySoft':('number',0,100,.5,10),
        'keySaturation':('number',0,100,1,15),
        'lumaLow':('number',0,100,.5,0),
        'lumaHigh':('number',0,100,.5,15),
        'keyInvert':('toggle',False),
        'keyStrength':('number',0,100,1,100)},
    'matteRefine':{
        'cleanBlack':('number',0,100,.5,0),
        'cleanWhite':('number',0,100,.5,100),
        'edgeSoft':('number',0,20,.1,0),
        'spillColor':('select','green',('green','blue','red')),
        'spillAmount':('number',0,100,1,0),
        'showMatte':('toggle',False)},
    'alphaMorph':{
        'alphaOp':('select','shrink',('grow','shrink','open','close','blur','threshold','invert','levels','premultiply','unpremultiply')),
        'alphaSize':('number',0,16,1,1),
        'alphaLevel':('number',0,255,1,128),
        'alphaLow':('number',0,255,1,0),
        'alphaHigh':('number',0,255,1,255),
        'alphaGamma':('number',.1,4,.05,1)},
    'channelOps':{
        'channelFrom':('select','luma',('luma','alpha','red','green','blue')),
        'channelTo':('select','alpha',('alpha','rgb','red','green','blue')),
        'channelMode':('select','replace',('replace','multiply','add','subtract','minimum','maximum')),
        'channelInvert':('toggle',False),
        'channelAmount':('number',0,100,1,100)},
    'maskStart':{},
    'maskApply':{
        'maskSource':('select','ellipse',('ellipse','rectangle','luma','alpha')),
        'maskX':('number',0,100,.1,50),
        'maskY':('number',0,100,.1,50),
        'maskWidth':('number',0,200,.1,50),
        'maskHeight':('number',0,200,.1,50),
        'maskAngle':('number',-180,180,.1,0),
        'maskFeather':('number',0,100,.5,0),
        'maskLow':('number',0,100,.5,0),
        'maskHigh':('number',0,100,.5,100),
        'maskInvert':('toggle',False),
        'maskAmount':('number',0,100,1,100)},
    'assetMatte':{
        'matteAsset':('asset',''),
        'matteChannel':('select','luma',('luma','alpha')),
        'matteInvert':('toggle',False),
        'matteFit':('select','stretch',('stretch','contain','cover')),
        'matteSync':('select','source',('source','clip')),
        'matteOffset':('number',-54000,54000,1,0),
        'matteEnd':('select','hold',('hold','loop','none'))},
}


def value_of(spec,value):
    """One parameter in range, rounded to its step exactly like the browser does."""
    kind=spec[0]
    if kind=='number':
        _,low,high,step,default=spec
        if type(value) not in (int,float) or type(value) is float and not math.isfinite(value):return default
        value=math.floor(min(high,max(low,value))/step+.5)*step
        value=round(min(high,max(low,value)),len(str(step).partition('.')[2]))
        return int(value) if value==int(value) else value
    if kind=='select':return value if type(value) is str and value in spec[2] else spec[1]
    if kind=='toggle':return value is True
    if kind=='color':return value.lower() if type(value) is str and re.fullmatch(r'#[0-9a-fA-F]{6}',value) else spec[1]
    return value if type(value) is str and re.fullmatch(r'[A-Za-z0-9_-]{1,64}',value) else spec[1]


def normalizer(kind):
    return lambda item:{key:value_of(spec,item.get(key)) for key,spec in PARAMS[kind].items()}


def bound(stage):
    frame=stage.width*stage.height
    if frame>MAX_FRAME or frame*max(1,stage.frames)>MAX_PIXELS:raise ValueError(TOO_BIG)


def num(value):
    return f'{value:.8f}'.rstrip('0').rstrip('.')


def percent(value):
    """Percent as an 8-bit code. Limits compare in codes, so all sides agree on an exact hit."""
    return value*255/100


def mix(rows):
    """colorchannelmixer options from {output: (r, g, b, a)}; outputs left out stay as they are."""
    return 'colorchannelmixer='+':'.join(f'{out}{source}={num(v)}' for out,row in rows.items() for source,v in zip('rgba',row))


def spread(row):
    return mix({out:row for out in 'rgba'})


def project(row,rgb,offset=0):
    return min(255,max(0,sum(math.floor(v*k+.5) for v,k in zip(rgb,row))+offset))


def rgb_of(color):
    return tuple(int(color[i:i+2],16) for i in (1,3,5))


def ramp(distance,start,soft):
    return f'clip(({distance}-{num(start)})/{num(soft)},0,1)' if soft else f'gt({distance},{num(start)})'


# -- Colour-model key ---------------------------------------------------------
def key_matte(fx,source,out,tag):
    """Graph sections from RGBA [source] to a grey matte [out]: 255 keeps the pixel, 0 removes it."""
    start,soft=fx['keyRange']/100,fx['keySoft']/100
    model=fx['keyModel'];rgb=rgb_of(fx['keyColor'])
    if model=='rgb':
        # colorkey measures the same distance: Euclidean RGB over the cube diagonal.
        return [f"[{source}]colorkey=color=0x{fx['keyColor'][1:]}:similarity={num(max(.00001,start))}:blend={num(soft)},alphaextract[{out}]"]
    if model=='luma':
        low,high=sorted((percent(fx['lumaLow']),percent(fx['lumaHigh'])))
        outside=f'(max(max({num(low)}-val,val-{num(high)}),0)/255)'
        return [f"[{source}]{mix({'r':LUMA+(0,)})},extractplanes=r,lut=c0='floor(255*{ramp(outside,0,soft)})'[{out}]"]
    axes=(CHROMA_U,CHROMA_V) if model=='chroma' else (HUE_U,HUE_V)
    ku,kv=(project(row,rgb,128) for row in axes)
    if model=='chroma':
        kept=ramp(f'(hypot(x-{ku},y-{kv})/{num(255*CHROMA_SCALE)})',start,soft)
    elif hypot_code(ku,kv)<.02:
        kept='1'  # A grey key colour has no hue, so nothing matches it.
    else:
        turn=f'abs(atan2(y-128,x-128)-{num(math.atan2(kv-128,ku-128))})'
        near=ramp(f'(min({turn},{num(2*math.pi)}-{turn})/{num(math.pi)})',max(HUE_FLOOR,start),soft)
        vivid=f"clip((hypot(x-128,y-128)/{num(255*HUE_U[0])}-{num(fx['keySaturation']/100)})/0.1,0,1)"
        kept=f'(1-(1-{near})*{vivid})'
    # Opaque alpha times 128/255 is the constant that centres both axes.
    centre=(128/255,)
    return [f"[{source}]lutrgb=a=255,{mix({'r':axes[0]+centre,'g':axes[1]+centre})},extractplanes=r+g[{tag}_u][{tag}_v]",
            f"[{tag}_u][{tag}_v]lut2=c0='floor(255*{kept})'[{out}]"]


def hypot_code(u,v):
    return math.hypot(u-128,v-128)/(255*HUE_U[0])


def scale_alpha(chain,stage,sections,expression):
    """Combine the alpha of ``chain`` (x) with the grey matte [tag_m] (y) that ``sections`` make."""
    t=stage.tag
    stage.graph.append(','.join(chain)+f',format=rgba,split=2[{t}_rgb][{t}_a0]')
    stage.graph.append(f'[{t}_a0]alphaextract[{t}_a]')
    stage.graph.extend(sections)
    stage.graph.append(f"[{t}_a][{t}_m]lut2=c0='{expression}'[{t}_am]")
    return [f'[{t}_rgb][{t}_am]alphamerge','format=rgba']


def render_key(chain,fx,stage):
    if not fx['keyStrength']:return chain
    bound(stage)
    t=stage.tag;kept='(255-y)' if fx['keyInvert'] else 'y'
    stage.graph.append(','.join(chain)+f',format=rgba,split=2[{t}_in][{t}_k0]')
    return scale_alpha([f'[{t}_in]null'],stage,key_matte(fx,f'{t}_k0',f'{t}_m',t),
        f"floor(x*(1-{num(fx['keyStrength']/100)}*(1-{kept}/255))+0.5)")


# -- Matte refinement ---------------------------------------------------------
def alpha_levels(low,high,gamma=1):
    """lutrgb on the alpha channel; ``low`` and ``high`` are 8-bit codes."""
    if high<=low:return f"lutrgb=a='if(gte(val,{num(low)}),255,0)'"
    value=f'clip((val-{num(low)})/{num(high-low)},0,1)'
    if gamma!=1:value=f'pow({value},{num(1/gamma)})'
    return f"lutrgb=a='floor(255*{value}+0.5)'"


def render_refine(chain,fx,stage):
    if not active_refine(fx):return chain
    bound(stage)
    if fx['cleanBlack']>0 or fx['cleanWhite']<100:
        chain=chain+['format=rgba',alpha_levels(percent(fx['cleanBlack']),percent(fx['cleanWhite']))]
    if fx['edgeSoft']:
        chain=chain+['format=gbrap',f"gblur=sigma={num(fx['edgeSoft'])}:steps=6:planes=8",'format=rgba']
    if fx['spillAmount']:
        t=stage.tag;spill=fx['spillColor'][0]
        one,two=(c for c in 'gbr' if c!=spill)
        order=''.join(f'[{t}_{c}{"2" if c==spill else "1"}]' for c in 'gbr')
        # extractplanes always answers in the order r, g, b, a.
        stage.graph.append(','.join(chain)+f',format=gbrap,extractplanes=r+g+b+a[{t}_r][{t}_g][{t}_b][{t}_a]')
        stage.graph.append(f'[{t}_{one}]split=2[{t}_{one}1][{t}_{one}0]')
        stage.graph.append(f'[{t}_{two}]split=2[{t}_{two}1][{t}_{two}0]')
        stage.graph.append(f"[{t}_{one}0][{t}_{two}0]lut2=c0='max(x,y)'[{t}_limit]")
        stage.graph.append(f"[{t}_{spill}][{t}_limit]lut2=c0='floor(x-{num(fx['spillAmount']/100)}*max(x-y,0)+0.5)'[{t}_{spill}2]")
        chain=[f'{order}[{t}_a]mergeplanes=map0s=0:map1s=1:map2s=2:map3s=3:format=gbrap','format=rgba']
    if fx['showMatte']:
        chain=chain+['format=rgba',mix({out:(0,0,0,1) for out in 'rgb'}),'lutrgb=a=255']
    return chain


def active_refine(fx):
    return fx['cleanBlack']>0 or fx['cleanWhite']<100 or fx['edgeSoft']>0 or fx['spillAmount']>0 or fx['showMatte']


# -- Alpha and channel operations ---------------------------------------------
def render_alpha(chain,fx,stage):
    if not active_alpha(fx):return chain
    bound(stage)
    op,size=fx['alphaOp'],fx['alphaSize']
    # One 3x3 step moves the edge by one pixel. Zero change allowed on G, B and R keeps colour intact.
    grow,shrink=([f'{name}=threshold0=0:threshold1=0:threshold2=0']*size for name in ('dilation','erosion'))
    steps={'grow':grow,'shrink':shrink,'open':shrink+grow,'close':grow+shrink,'blur':[f'gblur=sigma={size}:steps=6:planes=8']}
    if op in steps:return chain+['format=gbrap']+steps[op]+['format=rgba']
    # Not the premultiply filters: depending on the rest of the graph, recent FFmpeg adds its own
    # alpha conversion next to them (a premultiply before unpremultiply once alphamerge is used).
    if op=='premultiply':return combine(chain,stage,'alpha',(0,1,2),'floor(x*y/255+0.5)')
    if op=='unpremultiply':return combine(chain,stage,'alpha',(0,1,2),'if(y,min(255,floor(x*255/y+0.5)),x)')
    if op=='threshold':return chain+['format=rgba',f"lutrgb=a='if(gte(val,{fx['alphaLevel']}),255,0)'"]
    if op=='invert':return chain+['format=rgba','lutrgb=a=255-val']
    return chain+['format=rgba',alpha_levels(fx['alphaLow'],fx['alphaHigh'],fx['alphaGamma'])]


def active_alpha(fx):
    if fx['alphaOp'] in ('grow','shrink','open','close','blur'):return fx['alphaSize']>0
    return fx['alphaOp']!='levels' or (fx['alphaLow'],fx['alphaHigh'],fx['alphaGamma'])!=(0,255,1)


def channel_row(name):
    return {'luma':LUMA+(0,),'red':(1,0,0,0),'green':(0,1,0,0),'blue':(0,0,1,0),'alpha':(0,0,0,1)}[name]


def combine(chain,stage,channel,planes,expression):
    """Set the given G, B, R, A planes from their own value (x) and one channel of the picture (y)."""
    t=stage.tag
    stage.graph.append(','.join(chain)+f',format=rgba,split=2[{t}_to0][{t}_from0]')
    stage.graph.append(f'[{t}_to0]format=gbrap[{t}_to]')
    stage.graph.append(f'[{t}_from0]{spread(channel_row(channel))},format=gbrap[{t}_from]')
    return [f'[{t}_to][{t}_from]lut2='+':'.join(f"c{i}='{expression if i in planes else 'x'}'" for i in range(4)),'format=rgba']


def render_channels(chain,fx,stage):
    if not active_channels(fx):return chain
    bound(stage)
    s='(255-y)' if fx['channelInvert'] else 'y'
    value={'replace':s,'multiply':f'x*{s}/255','add':f'min(255,x+{s})','subtract':f'max(0,x-{s})',
        'minimum':f'min(x,{s})','maximum':f'max(x,{s})'}[fx['channelMode']]
    expression=f"floor(x+({value}-x)*{num(fx['channelAmount']/100)}+0.5)"
    planes={'green':(0,),'blue':(1,),'red':(2,),'rgb':(0,1,2),'alpha':(3,)}[fx['channelTo']]
    return combine(chain,stage,fx['channelFrom'],planes,expression)


def active_channels(fx):
    same=fx['channelFrom']==fx['channelTo'] and fx['channelMode'] in ('replace','minimum','maximum') and not fx['channelInvert']
    return fx['channelAmount']>0 and not same


# -- Mask start and apply -----------------------------------------------------
def mark(stage):
    """A pass-through filter that remembers where the masked part of this chain begins."""
    clip=stage.clip
    scope='c'+str(clip['id']) if clip else 's'+re.sub(r'_?\d+\Z','',stage.tag)
    return 'null@maskopen.'+re.sub(r'[^A-Za-z0-9_-]','_',scope)


def open_mark(chain,stage):
    """The rows (chain or graph) and index that hold this chain's unfinished mask start."""
    pattern=re.compile(re.escape(mark(stage))+r'(?=[,;\[]|\Z)')
    for rows in (chain,stage.graph):
        for i in range(len(rows)-1,-1,-1):
            if pattern.search(rows[i]):return rows,i,pattern
    return None


def render_mask_start(chain,fx,stage):
    if open_mark(chain,stage):raise ValueError(NESTED)
    return chain+['format=rgba',mark(stage)]


def mask_filters(fx,width,height):
    """RGBA picture at the mask start -> the mask, repeated in all four planes."""
    amount=num(255*fx['maskAmount']/100)
    if fx['maskSource'] in ('luma','alpha'):
        low,high=percent(fx['maskLow']),percent(fx['maskHigh'])
        value=f'clip((val-{num(low)})/{num(high-low)},0,1)' if high>low else f'gte(val,{num(low)})'
        if fx['maskInvert']:value=f'(1-{value})'
        code=f'floor({amount}*{value}+0.5)'
        return [spread(channel_row(fx['maskSource'])),'lutrgb='+':'.join(f"{c}='{code}'" for c in 'rgba')]
    angle=math.radians(fx['maskAngle']);cos,sin=num(math.cos(angle)),num(math.sin(angle))
    x,y=(f"({axis}+0.5-{num(fx[key]/100*size)})" for axis,key,size in (('X','maskX',width),('Y','maskY',height)))
    a,b=(max(.001,fx[key]/200*size) for key,size in (('maskWidth',width),('maskHeight',height)))
    u,v=f'({x}*{cos}+{y}*{sin})',f'({y}*{cos}-{x}*{sin})'
    edge=(f'((hypot({u}/{num(a)},{v}/{num(b)})-1)*{num(min(a,b))})' if fx['maskSource']=='ellipse'
          else f'max(abs({u})-{num(a)},abs({v})-{num(b)})')
    feather=fx['maskFeather']/100*min(width,height)
    value=f'clip(0.5-{edge}/{num(feather)},0,1)' if feather else f'lte({edge},0)'
    if fx['maskInvert']:value=f'(1-{value})'
    code=f'floor({amount}*{value}+0.5)'
    # The shape does not change over time: compute one frame, the merge repeats it.
    return ['trim=end_frame=1','geq='+':'.join(f"{c}='{code}'" for c in 'rgba')+':interpolation=nearest']


def render_mask_apply(chain,fx,stage):
    found=open_mark(chain,stage)
    if found is None:return chain
    bound(stage)
    t=stage.tag;rows,i,pattern=found
    rows[i]=pattern.sub(lambda _:f'split=2[{t}_keep][{t}_run];[{t}_run]null',rows[i],count=1)
    stage.graph.append(','.join(chain)+f',format=gbrap[{t}_fx]')
    stage.graph.append(f'[{t}_keep]format=gbrap,split=2[{t}_base][{t}_shape]')
    stage.graph.append(f"[{t}_shape]{','.join(mask_filters(fx,stage.width,stage.height))},format=gbrap[{t}_mask]")
    return [f'[{t}_base][{t}_fx][{t}_mask]maskedmerge','format=rgba']


# -- External matte -----------------------------------------------------------
def matte_plan(fx,clip,duration,fps,count):
    """Which matte frame belongs to the first output frame.

    Returns (first, rate, lead): the first matte frame to read, the percent speed and the
    number of output frames before the matte begins.  ``first`` is None when it never shows.
    """
    rate,first=100,fx['matteOffset']
    if fx['matteSync']=='source' and clip and clip.get('kind')=='video':
        if clip.get('freezeAt') is not None or clip.get('reverseVideo') or clip.get('speedCurve'):
            raise ValueError('역재생·정지 프레임·속도 곡선 클립에서는 외부 매트의 기준을 클립 시작으로 바꾸세요.')
        rate=clip.get('ratePercent') or 100
        first+=round(clip['sourceIn']*fps)
    total=max(1,math.floor(duration*fps+1e-6))
    if fx['matteEnd']=='loop':return first%total,rate,0
    lead=math.ceil(-first*100/rate) if first<0 else 0
    first=max(0,first)
    if first>=total:
        if fx['matteEnd']=='none':return None,rate,0
        first=total-1
    return (None if lead>=count and fx['matteEnd']=='none' else first),rate,lead


def matte_fit(mode,width,height):
    if mode=='stretch':return [f'scale={width}:{height}:flags=bicubic','format=rgba']
    if mode=='cover':return [f'scale={width}:{height}:force_original_aspect_ratio=increase:flags=bicubic',f'crop={width}:{height}','format=rgba']
    return [f'scale={width}:{height}:force_original_aspect_ratio=decrease:flags=bicubic','format=rgba',
            f'pad={width}:{height}:(ow-iw)/2:(oh-ih)/2:color=black@0']


def matte_input(app,fx,stage,asset,path):
    """Add the matte as an input and return the filters that line it up with the clip."""
    args=app.file_input(path.suffix.lower());fps=stage.fps
    if asset['type']=='image':
        return [f"[{stage.add_input(args+['-i',str(path)])}:v]trim=end_frame=1",'setpts=0']
    if stage.kind=='image' and stage.frames<round(stage.duration*fps):
        raise ValueError('이미지 클립의 영상 매트는 다른 정지 효과와 함께 쓸 수 없어요. 매트를 이미지로 바꾸거나 다른 효과를 빼세요.')
    first,rate,lead=matte_plan(fx,stage.clip,asset['duration'],fps,stage.frames)
    if first is None:
        source=stage.add_input(['-f','lavfi','-i',f'color=c=black@0:s={stage.width}x{stage.height}:r={fps}:d=1,format=rgba'])
        return [f'[{source}:v]trim=end_frame=1','setpts=0']
    # Read a little earlier and drop whole frames, so a seek never decides which frame comes first.
    early=min(first,fps//2);loop=fx['matteEnd']=='loop'
    if loop:args=args+['-stream_loop','-1']
    if first>early:args=args+['-ss',f'{(first-early)/fps:.6f}']
    span=(early+stage.frames*rate/100)/fps+1
    source=stage.add_input(args+['-t',f'{span:.6f}','-i',str(path)])
    chain=[f'[{source}:v]fps={fps}:start_time=0',f'trim=start_frame={early}',f'settb=1/{fps}','setpts=N']
    # Frame N of the matte first shows at the earliest output frame that has reached it.
    if rate!=100:chain+=[f"setpts='ceil(N*{num(100/rate)}-0.0001)'",f'fps={fps}:start_time=0']
    start_mode,stop_mode=('add','add:color=black@0') if fx['matteEnd']=='none' else ('clone','clone')
    chain+=['format=rgba',f'tpad=start={lead}:start_mode={start_mode}:stop=-1:stop_mode={stop_mode}',f'trim=end_frame={stage.frames}',
        # Half a frame early, in whole ticks: the newest matte frame at each picture time is the right one.
        f'settb=1/{2*fps}',f'setpts=2*N+{2*round(stage.start*fps)-1}']
    return chain


def render_matte(app,chain,fx,stage):
    if not fx['matteAsset']:raise ValueError('외부 매트 효과에 쓸 매트 소스를 고르세요.')
    try:asset,path=app.read_asset(fx['matteAsset'])
    except (OSError,ValueError,KeyError):raise ValueError('외부 매트 소스를 찾을 수 없어요. 미디어를 다시 연결하거나 효과에서 다른 소스를 고르세요.') from None
    if asset['type'] not in ('image','video'):raise ValueError('외부 매트에는 이미지나 영상만 쓸 수 있어요.')
    bound(stage)
    parts=matte_input(app,fx,stage,asset,path)+matte_fit(fx['matteFit'],stage.width,stage.height)
    sections=[','.join(parts+[mix({'r':channel_row(fx['matteChannel'])}),'extractplanes=r'])+f'[{stage.tag}_m]']
    return scale_alpha(chain,stage,sections,'floor(x*'+('(255-y)' if fx['matteInvert'] else 'y')+'/255+0.5)')


def mattes(value):
    """Every external matte below ``value``, in whichever stack it is stored."""
    if type(value) is dict and value.get('type')=='assetMatte':yield value
    elif type(value) in (dict,list):
        for item in value.values() if type(value) is dict else value:yield from mattes(item)


def remap(project_data,mapping):
    """Follow a matte to its new asset ID after a relink, package import or library insert."""
    for fx in mattes(project_data):
        if fx.get('matteAsset') in mapping:fx['matteAsset']=mapping[fx['matteAsset']]


def register(registry):
    app=registry.app
    for kind,label,render,temporal in (
            ('modelKey','색 모델 키',render_key,False),
            ('matteRefine','매트 정제',render_refine,False),
            ('alphaMorph','알파 연산',render_alpha,False),
            ('channelOps','채널 연산',render_channels,False),
            ('maskStart','마스크 시작',render_mask_start,False),
            ('maskApply','마스크 적용',render_mask_apply,False),
            ('assetMatte','외부 매트',lambda chain,fx,stage:render_matte(app,chain,fx,stage),True)):
        registry.effect(kind,normalizer(kind),render,temporal=temporal,label=label)
    registry.remap_assets(remap)
