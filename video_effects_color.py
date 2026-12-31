"""Colour effects whose preview and export share the same formulas and tables.

Levels, curves without luma and balance are exact 256-entry tables (``lut1d``).  An affine
colour matrix is a two-point cube, which trilinear interpolation reproduces without error.
Luma curves, selective colour and gamut conversion are 65-point cubes.  The browser half is
``static/video-effects-color.js``; ``qa/test_video_effects_color_pure.py`` compares the two.
"""
from __future__ import annotations
import hashlib
import json
import math
import re
import subprocess
from sdr_grade import to_code,to_linear

LUMA=(.2126,.7152,.0722)
CUBE=65
MAX_CUBES=24
MAX_TABLES=2000
# The lut filters truncate. Half a code rounds; the extra .002 settles exact halves upwards.
ROUND=.502/255
CHANNELS=('rgb','red','green','blue','luma')
MAX_NODES=16
BAD_NODES='곡선 제어점이 올바르지 않아요. 채널마다 입력값이 커지는 순서로 2~16개의 점(0~255)이 필요해요.'
SCOPE_ASPECT={'waveform':2,'parade':2.5,'histogram':2,'vectorscope':1}
ANALYSIS=(256,144)
# Luma weights (red, blue) of the YCbCr matrices, and CIE xy primaries with the D65 white point.
MATRICES={'bt601':(.299,.114),'bt709':(.2126,.0722),'bt2020':(.2627,.0593)}
PRIMARIES={'bt709':((.64,.33),(.3,.6),(.15,.06)),'bt601ntsc':((.63,.34),(.31,.595),(.155,.07)),
    'bt601pal':((.64,.33),(.29,.6),(.15,.06)),'p3':((.68,.32),(.265,.69),(.15,.06)),'bt2020':((.708,.292),(.17,.797),(.131,.046))}
D65=(.3127,.329)


def _levels():
    rows={}
    for prefix in ('','red','green','blue'):
        for name,spec in (('InBlack',(0,254,1,0)),('InWhite',(1,255,1,255)),('Gamma',(.1,9.9,.01,1)),
                          ('OutBlack',(0,255,1,0)),('OutWhite',(0,255,1,255))):
            rows[prefix+name if prefix else name[0].lower()+name[1:]]=spec
    return rows


def _matrix():
    rows={}
    for i,target in enumerate(('red','green','blue')):
        for j,source in enumerate(('Red','Green','Blue')):
            rows[f'{target}From{source}']=(-200,200,1,100 if i==j else 0)
        rows[target+'Offset']=(-100,100,1,0)
    return {**rows,'keepSum':False,'useRed':True,'useGreen':True,'useBlue':True,
            'view':(('color','red','green','blue','luma'),'color')}


# (min, max, step, default) for a number, a boolean for a toggle, (choices, default) for a list.
PARAMS={
    'colorLevels':_levels(),
    'toneCurves':{'interpolation':(('smooth','linear'),'smooth')},
    'colorMatrix':_matrix(),
    'selectiveColor':{
        'hue':(0,360,1,0),'hueWidth':(0,360,1,60),'hueSoft':(0,180,1,20),
        'satMin':(0,100,1,10),'satMax':(0,100,1,100),'satSoft':(0,100,1,10),
        'lumaMin':(0,100,1,0),'lumaMax':(0,100,1,100),'lumaSoft':(0,100,1,10),'invert':False,
        'hueShift':(-180,180,1,0),'saturation':(-100,100,1,0),'vibrance':(-100,100,1,0),'lightness':(-100,100,1,0),
        'maskView':(('off','matte','overlay'),'off')},
    'autoBalance':{
        'redGain':(10,400,.1,100),'greenGain':(10,400,.1,100),'blueGain':(10,400,.1,100),
        'exposure':(-4,4,.01,0),'blackPoint':(0,60,.1,0),'whitePoint':(40,100,.1,100)},
    'colorConvert':{
        'matrixFrom':(('bt601','bt709','bt2020'),'bt709'),'matrixTo':(('bt601','bt709','bt2020'),'bt709'),
        'rangeFrom':(('full','limited'),'full'),'rangeTo':(('full','limited'),'full'),
        'gamutFrom':(tuple(PRIMARIES),'bt709'),'gamutTo':(tuple(PRIMARIES),'bt709')},
    'scopeOverlay':{
        'scope':(tuple(SCOPE_ASPECT),'waveform'),'size':(10,100,1,35),'posX':(0,100,1,100),'posY':(0,100,1,100),
        'opacity':(0,100,1,85),'gain':(1,100,1,40),'grid':True},
}
LABELS={'colorLevels':'채널 레벨','toneCurves':'다중 노드 곡선','colorMatrix':'컬러 매트릭스','selectiveColor':'선택 색상 보정',
    'autoBalance':'화이트밸런스·노출 맞춤','colorConvert':'색공간·범위 변환','scopeOverlay':'색상 분석 오버레이'}


def _number(value,low,high,step,default):
    if type(value) not in (int,float) or not math.isfinite(value):return default
    places=len(str(step).partition('.')[2])
    value=round(min(high,max(low,math.floor(value/step+.5)*step)),places)
    return int(value) if value==int(value) else value


def _clean(kind,item):
    out={}
    for key,spec in PARAMS[kind].items():
        value=item.get(key)
        if type(spec) is bool:out[key]=spec if key not in item else value is True
        elif type(spec[0]) is tuple:out[key]=value if type(value) is str and value in spec[0] else spec[1]
        else:out[key]=_number(value,*spec)
    return out


def curve_nodes(value):
    """Validate the curve nodes of a project and return them unchanged."""
    if type(value) is not dict or not set(value)<=set(CHANNELS):raise ValueError(BAD_NODES)
    for rows in value.values():
        if type(rows) is not list or not 2<=len(rows)<=MAX_NODES:raise ValueError(BAD_NODES)
        last=-1
        for row in rows:
            if type(row) is not list or len(row)!=2 or any(type(v) is not int or not 0<=v<=255 for v in row) or row[0]<=last:
                raise ValueError(BAD_NODES)
            last=row[0]
    return {channel:[list(row) for row in rows] for channel,rows in value.items()}


def clean_curves(item):
    out=_clean('toneCurves',item)
    if 'nodes' in item:out['nodes']=curve_nodes(item['nodes'])
    return out


def code(value):
    return min(255,max(0,math.floor(value+.5)))


# -- Curves and levels ------------------------------------------------------
def curve(nodes,smooth=True):
    """Function of a 0..255 value through every node. It never overshoots between two nodes."""
    xs=[row[0] for row in nodes];ys=[row[1] for row in nodes];last=len(xs)-1
    gaps=[xs[i+1]-xs[i] for i in range(last)]
    slopes=[(ys[i+1]-ys[i])/gaps[i] for i in range(last)]
    tangents=[slopes[0]]
    for i in range(1,last):
        a,b=slopes[i-1],slopes[i]
        if a*b<=0:tangents.append(0);continue
        w1=2*gaps[i]+gaps[i-1];w2=gaps[i]+2*gaps[i-1]
        tangents.append((w1+w2)/(w1/a+w2/b))
    tangents.append(slopes[-1])

    def at(x):
        if x<=xs[0]:return ys[0]
        if x>=xs[last]:return ys[last]
        i=0
        while x>xs[i+1]:i+=1
        h=gaps[i];t=(x-xs[i])/h
        if not smooth:return ys[i]+(ys[i+1]-ys[i])*t
        u=1-t
        return (1+2*t)*u*u*ys[i]+t*u*u*h*tangents[i]+t*t*(3-2*t)*ys[i+1]-t*t*u*h*tangents[i+1]
    return at


def _curve_of(effect,channel):
    nodes=effect.get('nodes',{}).get(channel)
    if not nodes or nodes[0][0]==0 and nodes[-1][0]==255 and all(x==y for x,y in nodes):return None
    return curve(nodes,effect['interpolation']=='smooth')


def curve_tables(effect):
    """Red, green and blue tables of whole codes, or None when these curves change nothing."""
    master=_curve_of(effect,'rgb');own=[_curve_of(effect,c) for c in CHANNELS[1:4]]
    if master is None and not any(own):return None
    same=lambda x:x
    return [[code((master or same)((fn or same)(x))) for x in range(256)] for fn in own]


def luma_table(effect):
    fn=_curve_of(effect,'luma')
    return None if fn is None else [fn(x) for x in range(256)]


def level(x,black,white,gamma,low,high):
    v=min(1,max(0,(x-black)/max(1,white-black)))
    return low+(high-low)*(v if gamma==1 else v**(1/gamma))


def level_tables(effect):
    names=('InBlack','InWhite','Gamma','OutBlack','OutWhite')
    master=[effect[n[0].lower()+n[1:]] for n in names]
    own=[[effect[channel+n] for n in names] for channel in CHANNELS[1:4]]
    neutral=[0,255,1,0,255]
    if master==neutral and all(row==neutral for row in own):return None
    return [[code(level(level(x,*row),*master)) for x in range(256)] for row in own]


def balance_tables(effect):
    """Gains and exposure in linear light, then the black and white point in display values."""
    gains=[effect[k] for k in ('redGain','greenGain','blueGain')]
    black,white=effect['blackPoint']/100,effect['whitePoint']/100
    if gains==[100]*3 and not effect['exposure'] and not black and white==1:return None
    return [[code(255*(to_code(to_linear(x/255)*gain/100*2**effect['exposure'])-black)/(white-black))
             for x in range(256)] for gain in gains]


# -- Matrix -----------------------------------------------------------------
IDENTITY=[[1,0,0,0],[0,1,0,0],[0,0,1,0]]


def matrix_rows(effect):
    """Three rows of red, green, blue factors and an offset, all in 0..1 units."""
    rows=[]
    for i,target in enumerate(('red','green','blue')):
        if not effect['use'+target.capitalize()]:rows.append(IDENTITY[i]);continue
        row=[effect[f'{target}From{source}']/100 for source in ('Red','Green','Blue')]
        total=sum(row)
        if effect['keepSum'] and abs(total)>=.01:row=[v/total for v in row]
        rows.append([*row,effect[target+'Offset']/100])
    view=effect['view']
    if view=='luma':return [[sum(w*row[k] for w,row in zip(LUMA,rows)) for k in range(4)]]*3
    return rows if view=='color' else [rows[('red','green','blue').index(view)]]*3


def neutral_rows(rows):
    return all(abs(v-w)<1e-9 for row,same in zip(rows,IDENTITY) for v,w in zip(row,same))


# -- Selective colour -------------------------------------------------------
def _smooth(t):
    return 0 if t<=0 else 1 if t>=1 else t*t*(3-2*t)


def _band(low,high,soft):
    if not soft:return lambda v:1 if low<=v<=high else 0
    return lambda v:_smooth((v-low+soft)/soft)*_smooth((high+soft-v)/soft)


def hue_of(r,g,b,top,chroma):
    if top==r:return 60*(((g-b)/chroma)%6)
    return 60*((b-r)/chroma+2) if top==g else 60*((r-g)/chroma+4)


def weight(effect):
    """Function of a colour that tells how strongly it belongs to the selection, 0..1."""
    center,half,soft,invert=effect['hue'],effect['hueWidth']/2,effect['hueSoft'],effect['invert']
    saturation=_band(effect['satMin'],effect['satMax'],effect['satSoft'])
    luma=_band(effect['lumaMin'],effect['lumaMax'],effect['lumaSoft'])

    def at(r,g,b):
        top=max(r,g,b);chroma=top-min(r,g,b);value=1
        if half<180:
            distance=abs((hue_of(r,g,b,top,chroma)-center+540)%360-180)-half if chroma else 360
            value=1 if distance<=0 else _smooth(1-distance/soft) if soft else 0
        if value:value*=saturation(chroma*100)
        if value:value*=luma(100*(.2126*r+.7152*g+.0722*b))
        return 1-value if invert else value
    return at


def _from_hsl(h,s,l):
    chroma=(1-abs(2*l-1))*s;x=h/60%6;second=chroma*(1-abs(x%2-1));low=l-chroma/2
    high,middle=chroma+low,second+low
    if x<1:return high,middle,low
    if x<2:return middle,high,low
    if x<3:return low,high,middle
    if x<4:return low,middle,high
    return (middle,low,high) if x<5 else (high,low,middle)


def selective(effect):
    """Function of a colour: hue shift, saturation, vibrance and lightness inside the selection."""
    belongs=weight(effect);view=effect['maskView']
    shift,saturation,vibrance,lightness=(effect[k]/k2 for k,k2 in (('hueShift',1),('saturation',100),('vibrance',100),('lightness',100)))

    def at(r,g,b):
        w=belongs(r,g,b)
        if view=='matte':return w,w,w
        out=(r,g,b)
        if w:
            top,bottom=max(out),min(out);chroma=top-bottom;l=(top+bottom)/2
            s=min(1,chroma/(1-abs(2*l-1))) if chroma else 0
            hue=hue_of(r,g,b,top,chroma) if chroma else 0
            light=w*lightness
            out=_from_hsl((hue+w*shift)%360,min(1,max(0,s*(1+w*(saturation+vibrance*(1-s))))),l+light*(1-l if light>0 else l))
        if view=='overlay':
            gray=.35*(.2126*r+.7152*g+.0722*b)
            out=tuple(gray+(v-gray)*w for v in out)
        return out
    return at


def selective_active(effect):
    return effect['maskView']!='off' or any(effect[k] for k in ('hueShift','saturation','vibrance','lightness'))


# -- Colour space -----------------------------------------------------------
def multiply(a,b):
    return [[sum(a[i][k]*b[k][j] for k in range(3)) for j in range(3)] for i in range(3)]


def inverse(m):
    (a,b,c),(d,e,f),(g,h,i)=m
    det=a*(e*i-f*h)-b*(d*i-f*g)+c*(d*h-e*g)
    return [[(e*i-f*h)/det,(c*h-b*i)/det,(b*f-c*e)/det],[(f*g-d*i)/det,(a*i-c*g)/det,(c*d-a*f)/det],
            [(d*h-e*g)/det,(b*g-a*h)/det,(a*e-b*d)/det]]


def to_ycc(name):
    red,blue=MATRICES[name];luma=(red,1-red-blue,blue)
    return [list(luma),[-luma[0]/(2-2*blue),-luma[1]/(2-2*blue),.5],[.5,-luma[1]/(2-2*red),-luma[2]/(2-2*red)]]


def to_xyz(name):
    columns=[(x/y,1,(1-x-y)/y) for x,y in PRIMARIES[name]]
    base=[[column[i] for column in columns] for i in range(3)]
    white=(D65[0]/D65[1],1,(1-D65[0]-D65[1])/D65[1])
    scale=[sum(row[k]*white[k] for k in range(3)) for row in inverse(base)]
    return [[base[i][j]*scale[j] for j in range(3)] for i in range(3)]


def convert_rows(effect):
    """Range in, matrix correction and range out as one affine step without intermediate clipping."""
    fix=multiply(inverse(to_ycc(effect['matrixTo'])),to_ycc(effect['matrixFrom']))
    if effect['matrixFrom']==effect['matrixTo']:fix=[row[:3] for row in IDENTITY]
    gain,offset=(255/219,-16/219) if effect['rangeFrom']=='limited' else (1,0)
    return [[v*gain for v in row]+[offset*sum(row)] for row in fix]


def range_out(effect,v):
    return v*219/255+16/255 if effect['rangeTo']=='limited' else v


def gamut_rows(effect):
    if effect['gamutFrom']==effect['gamutTo']:return None
    return multiply(inverse(to_xyz(effect['gamutTo'])),to_xyz(effect['gamutFrom']))


def _decode709(v):
    v=min(1,max(0,v))
    return v/4.5 if v<.081 else ((v+.099)/1.099)**(1/.45)


def _encode709(v):
    v=min(1,max(0,v))
    return 4.5*v if v<.018 else 1.099*v**.45-.099


def convert(effect):
    rows=convert_rows(effect);gamut=gamut_rows(effect)

    def at(r,g,b):
        rgb=[row[0]*r+row[1]*g+row[2]*b+row[3] for row in rows]
        if gamut:
            x,y,z=(_decode709(v) for v in rgb)
            rgb=[_encode709(row[0]*x+row[1]*y+row[2]*z) for row in gamut]
        return [range_out(effect,v) for v in rgb]
    return at


# -- Tables on disk ---------------------------------------------------------
def table_lines(tables):
    return ['LUT_1D_SIZE 256']+[' '.join(f'{(table[i]+.25)/255:.8f}' for table in tables) for i in range(256)]


def affine_lines(rows):
    return ['LUT_3D_SIZE 2']+[' '.join(f'{row[0]*r+row[1]*g+row[2]*b+row[3]+ROUND:.9f}' for row in rows)
                              for b in (0,1) for g in (0,1) for r in (0,1)]


def cube_lines(fn):
    levels=[i/(CUBE-1) for i in range(CUBE)];lines=[f'LUT_3D_SIZE {CUBE}']
    for b in levels:
        for g in levels:
            for r in levels:
                x,y,z=fn(r,g,b);lines.append('%.6f %.6f %.6f'%(x+ROUND,y+ROUND,z+ROUND))
    return lines


def table_file(stage,kind,key,lines):
    """Write a table once per render and return its quoted path."""
    prefix,limit=('color3-',MAX_CUBES) if kind=='cube' else ('color1-',MAX_TABLES)
    path=stage.temp/(prefix+hashlib.sha256(json.dumps(key,sort_keys=True).encode()).hexdigest()[:24]+'.cube')
    if not path.exists():
        if sum(1 for _ in stage.temp.glob(prefix+'*.cube'))>=limit:
            raise ValueError('색 보정 설정 조합이 너무 많아요. 여러 클립에 같은 설정을 쓰거나 나눠 내보내세요.')
        path.write_text('\n'.join(lines())+'\n',encoding='ascii')
    return stage.localpath(path)


def tables_filter(stage,key,tables):
    return [f'lut1d=file={table_file(stage,"table",key,lambda:table_lines(tables))}:interp=nearest','format=rgba']


def affine_filter(stage,key,rows):
    return [f'lut3d=file={table_file(stage,"table",key,lambda:affine_lines(rows))}:interp=trilinear','format=rgba']


def cube_filter(stage,key,fn):
    return [f'lut3d=file={table_file(stage,"cube",key,lambda:cube_lines(fn))}:interp=tetrahedral','format=rgba']


# -- Render stages ----------------------------------------------------------
def render_levels(chain,effect,stage):
    tables=level_tables(effect)
    return chain if tables is None else chain+tables_filter(stage,['levels',tables],tables)


def render_balance(chain,effect,stage):
    tables=balance_tables(effect)
    return chain if tables is None else chain+tables_filter(stage,['balance',tables],tables)


def luma_shift(table):
    def at(r,g,b):
        y=min(255,255*sum(w*v for w,v in zip(LUMA,(r,g,b))));i=min(254,int(y))
        shift=(table[i]+(table[i+1]-table[i])*(y-i)-y)/255
        return r+shift,g+shift,b+shift
    return at


def render_curves(chain,effect,stage):
    tables=curve_tables(effect);luma=luma_table(effect)
    if tables:chain=chain+tables_filter(stage,['curves',tables],tables)
    if luma:chain=chain+cube_filter(stage,['luma',luma],luma_shift(luma))
    return chain


def render_matrix(chain,effect,stage):
    rows=matrix_rows(effect)
    return chain if neutral_rows(rows) else chain+affine_filter(stage,['matrix',rows],rows)


def render_selective(chain,effect,stage):
    if not selective_active(effect):return chain
    values={k:effect[k] for k in PARAMS['selectiveColor']}
    return chain+cube_filter(stage,['selective',values],selective(values))


def render_convert(chain,effect,stage):
    values={k:effect[k] for k in PARAMS['colorConvert']};rows=convert_rows(values)
    if gamut_rows(values) is not None:
        return chain+cube_filter(stage,['convert',values],convert(values))
    rows=[[range_out(values,v)-range_out(values,0) for v in row[:3]]+[range_out(values,row[3])] for row in rows]
    return chain if neutral_rows(rows) else chain+affine_filter(stage,['matrix',rows],rows)


def scope_box(effect,width,height):
    """Pixel rectangle of the scope: its width is a share of the picture and it always fits."""
    aspect=SCOPE_ASPECT[effect['scope']];w=width*effect['size']/100;h=w/aspect
    if h>height:w,h=height*aspect,height
    w=min(width,max(2,math.floor(w/2)*2));h=min(height,max(2,math.floor(h/2)*2))
    return math.floor((width-w)*effect['posX']/100+.5),math.floor((height-h)*effect['posY']/100+.5),w,h


def scope_filters(effect,luma):
    """FFmpeg filters that turn the reduced RGB picture into a scope image; ``luma`` makes it gray."""
    step=f"{effect['gain']/500:.3f}";kind=effect['scope']
    if kind=='waveform':
        return [luma,f'waveform=components=1:mirror=1:intensity={step}:graticule=none','colorchannelmixer=rr=.56:gr=.91:br=1:gg=0:bb=0']
    if kind=='parade':return [f'waveform=components=7:display=parade:mirror=1:intensity={step}:graticule=none']
    if kind=='histogram':return ['histogram=components=7:display_mode=overlay:levels_mode=linear:level_height=200:scale_height=0']
    return ['scale=out_color_matrix=bt709:out_range=full','format=yuv444p',f'vectorscope=mode=color3:intensity={step}:graticule=none',
            'scale=in_color_matrix=bt709:in_range=full','format=gbrp']


SCOPE_NEEDS=('waveform','histogram','vectorscope','blend','drawgrid','overlay')


def missing_filters(listing):
    """Scope filters that the output of ``ffmpeg -filters`` does not name."""
    names={parts[1] for parts in map(str.split,listing.splitlines()) if len(parts)>2}
    return [name for name in SCOPE_NEEDS if name not in names]


def render_scope(chain,effect,stage):
    if not effect['opacity']:return chain
    x,y,w,h=scope_box(effect,stage.width,stage.height);tag=stage.tag
    rows=[[*LUMA,0]]*3;luma=affine_filter(stage,['matrix',rows],rows)[0]
    grid=[f"drawgrid=w={'iw/2:h=ih/2' if effect['scope']=='vectorscope' else 'iw:h=ih/4'}:t=1:c=white@0.25"] if effect['grid'] else []
    stage.graph.append(','.join(chain)+f',split=3[{tag}_base][{tag}_read][{tag}_keep]')
    # Analyse the picture on black. The premultiply filter would tag the frames as
    # premultiplied, and overlay in FFmpeg 8 would then drop the scope's background.
    stage.graph.append(f'[{tag}_keep]colorchannelmixer=rr=0:ra=1:gg=0:ga=1:bb=0:ba=1,format=gbrp[{tag}_matte]')
    stage.graph.append(f'[{tag}_read]format=gbrp[{tag}_rgb]')
    stage.graph.append(f'[{tag}_rgb][{tag}_matte]'+','.join(['blend=all_mode=multiply',f'scale={ANALYSIS[0]}:{ANALYSIS[1]}:flags=area',
        'format=gbrp',*scope_filters(effect,luma),f'scale={w}:{h}:flags=bilinear','format=rgba',*grid,
        f"colorchannelmixer=aa={effect['opacity']/100}"])+f'[{tag}_scope]')
    return [f'[{tag}_base][{tag}_scope]overlay=x={x}:y={y}:format=rgb','format=rgba']


RENDER={'colorLevels':render_levels,'toneCurves':render_curves,'colorMatrix':render_matrix,'selectiveColor':render_selective,
    'autoBalance':render_balance,'colorConvert':render_convert,'scopeOverlay':render_scope}


def pixel_format_facts(name):
    """(bits, chroma, alpha) of an FFmpeg pixel format name such as yuv422p10le."""
    depth=re.search(r'(?:p|rgb|rgba)(10|12|14|16|48|64)(?:le|be)$',name)
    bits={'48':16,'64':16}.get(depth[1],int(depth[1])) if depth else 8
    chroma=re.search(r'4(?:20|22|44)',name)
    return bits,':'.join(chroma[0]) if chroma else '4:4:4',name.startswith(('yuva','rgba','gbrap','ya'))


def support_table(profiles):
    """What the app does with 8 and 10 bit colour. Export rows come from the live profile table."""
    exports=[]
    for name,(extension,pixel_format,_) in profiles.items():
        if pixel_format is None:continue
        bits,chroma,alpha=pixel_format_facts(pixel_format)
        exports.append([[name,name],[extension,extension],[f'{bits}비트 {chroma}'+(' + 알파' if alpha else ''),f'{bits} bit {chroma}'+(' + alpha' if alpha else '')],
            ['8비트로 합성한 화면을 10비트로 저장해요. 계단 현상이 줄지는 않아요.','Stores the 8-bit composite in 10 bits. It does not add tonal steps.'] if bits>8 else
            ['합성 화면과 깊이가 같아요.' if chroma=='4:4:4' else '색 해상도를 줄여 저장해요.','Same depth as the composite.' if chroma=='4:4:4' else 'Stored with reduced colour resolution.']])
    exports+=[[['PNG·TIFF 시퀀스','PNG or TIFF sequence'],['.zip','.zip'],['8비트 RGB + 알파','8 bit RGB + alpha'],['합성 화면을 손실 없이 저장해요.','Stores the composite without loss.']],
        [['HDR10 원본 보존 · 구간 · 컷 연결','HDR10 original, trim and joined cuts'],['.mp4','.mp4'],['10비트 4:2:0','10 bit 4:2:0'],
            ['보존한 720p30 HDR10 원본의 영상을 다시 인코딩하지 않고 저장해요. 효과나 합성이 있으면 지원하지 않아요.','Stores the retained 720p30 HDR10 picture without re-encoding. Not available with effects or compositing.']],
        [['HDR10 10비트 자르기','HDR10 10-bit crop'],['.mp4','.mp4'],['10비트 4:2:0','10 bit 4:2:0'],
            ['무음 720p30 HDR10 원본 한 클립, 최대 12프레임을 자르기만 해서 저장해요. 효과는 지원하지 않아요.','Crops one silent 720p30 HDR10 clip of up to 12 frames. Effects are not available.']]]
    return {'sections':[
        {'title':['가져오기','Import'],'columns':[['원본','Source'],['지원','Supported'],['편집할 때','While editing']],'rows':[
            [['8비트 SDR 영상·이미지','8-bit SDR video and images'],['예','Yes'],['8비트 RGB로 풀어요.','Decoded to 8-bit RGB.']],
            [['10비트 이상 SDR 영상·이미지','SDR video and images above 8 bits'],['예','Yes'],['미리보기, 효과, 합성에서 8비트로 낮춰요. 효과 목록에 안내가 나와요.','Reduced to 8 bits for the preview, effects and compositing. The effect list says so.']],
            [['HDR 영상 (PQ, HLG · 10비트 BT.2020)','HDR video (PQ, HLG; 10-bit BT.2020)'],['SDR 사본','As an SDR copy'],['BT.709 8비트 사본으로 바꿔 편집해요 (30초, 1920×1080까지).','Edited as a BT.709 8-bit copy (up to 30 seconds and 1920×1080).']]]},
        {'title':['처리','Processing'],'columns':[['기능','Feature'],['색 깊이','Depth'],['계산 방식','Method']],'rows':[
            [['합성과 모든 효과','Compositing and every effect'],['8비트 RGB 4:4:4','8-bit RGB 4:4:4'],['전체 범위, BT.709/sRGB 화면 값. 10비트 처리 경로는 없어요.','Full range, BT.709/sRGB display values. There is no 10-bit path.']],
            [['레벨 · 채널/전체 곡선 · 화이트밸런스·노출','Levels, channel and RGB curves, balance'],['8비트','8 bit'],['256단계 표. 미리보기와 출력이 같은 표를 써요.','A 256-step table shared by preview and export.']],
            [['컬러 매트릭스 · 행렬·범위 변환','Colour matrix, matrix and range conversion'],['8비트','8 bit'],['선형 계산 뒤 한 번만 자르고 반올림해요.','Linear arithmetic, cut and rounded once.']],
            [['휘도 곡선 · 선택 색상 · 색역 변환','Luma curve, selective colour, gamut conversion'],['8비트','8 bit'],['출력은 65단계 3D 표를 보간해요. 경계색에서 미리보기와 몇 단계 다를 수 있어요.','The export interpolates a 65-step 3D table; edge colours can differ from the preview by a few codes.']]]},
        {'title':['내보내기','Export'],'columns':[['형식','Format'],['파일','File'],['저장 깊이','Stored depth'],['설명','Notes']],'rows':exports}],
        'notes':[['BT.601, BT.709, BT.2020 행렬과 제한/전체 범위, 색역 변환은 "색공간·범위 변환" 효과에서 고칠 수 있어요. 색역을 벗어난 색은 0–255로 잘려요.','The "Colour space and range conversion" effect corrects BT.601, BT.709 and BT.2020 matrices, limited or full range, and gamut. Colours outside the gamut are cut to 0–255.']]}


def register(registry):
    registry.get('color/support',lambda request:support_table(request.app.EXPORT_PROFILES))
    missing=None

    def checked_scope(chain,effect,stage):
        nonlocal missing
        if missing is None:
            run=subprocess.run([str(registry.app.FFMPEG),'-hide_banner','-filters'],capture_output=True,text=True,timeout=20)
            missing=missing_filters(run.stdout)
        if missing:raise ValueError(f"설치된 FFmpeg에 {', '.join(missing)} 필터가 없어 색상 분석 오버레이를 만들 수 없어요. Homebrew의 기본 ffmpeg를 설치해 주세요.")
        return render_scope(chain,effect,stage)

    for kind,render in RENDER.items():
        clean=clean_curves if kind=='toneCurves' else lambda item,kind=kind:_clean(kind,item)
        registry.effect(kind,clean,checked_scope if kind=='scopeOverlay' else render,label=LABELS[kind])
