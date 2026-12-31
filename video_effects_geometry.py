"""Geometry, generated graphics, looks, time-based looks and 360 degree views as video effects.

``EFFECTS`` mirrors the table in static/video-effects-geometry.js: same types, parameter
names, ranges and defaults.  Formulas that both sides need (four-corner matrix, lens
coefficients, random numbers) are written the same way in both files and compared by
qa/test_video_effects_geometry_pure.py.

Pictures are resampled with ``remap`` and four position maps per call.  A map is calculated
once by ``geq`` on a single frame, so a long clip costs only table lookups per frame.
"""
from __future__ import annotations
import math

MAX_FRAME_PIXELS=36_000_000
MAX_PIXELS=12_000_000_000
MAX_HISTORY_PIXELS=80_000_000
OUTSIDE=65535
EDGE_CLEAR,EDGE_COLOR,EDGE_STRETCH,EDGE_MIRROR,EDGE_WRAP=('clear','color','stretch','mirror','wrap')
EDGES=(EDGE_CLEAR,EDGE_COLOR,EDGE_STRETCH,EDGE_MIRROR)
QUAD_ERROR='자유 4점 원근의 꼭짓점이 엇갈리거나 한 줄로 놓였어요. 네 점이 볼록한 사각형이 되도록 옮기세요.'
CORNERS=('topLeft','topRight','bottomRight','bottomLeft')
LUMA=(.2126,.7152,.0722)
SEPIA=((.393,.769,.189),(.349,.686,.168),(.272,.534,.131))


# -- Parameter table ---------------------------------------------------------
def num(lo,hi,value,step=1):return ('number',lo,hi,value,step)
def tint(value):return ('color',value)
def flag(value=False):return ('toggle',value)
def pick(value,*choices):return ('select',value,choices)


def center(x=50,y=50):return {'centerX':num(0,100,x,.1),'centerY':num(0,100,y,.1)}
def edges(value=EDGE_CLEAR,choices=EDGES):return {'edgeMode':pick(value,*choices),'edgeColor':tint('#000000')}


EFFECTS={
    'geoCornerPin':('자유 4점 원근',{
        **{corner+axis:num(-100,200,100*(('Right' in corner) if axis=='X' else ('bottom' in corner)),.01) for corner in CORNERS for axis in 'XY'},
        **edges()}),
    'geoRotate3d':('3D 축 회전',{'rotateX':num(-85,85,0,.1),'rotateY':num(-85,85,30,.1),'rotateZ':num(-180,180,0,.1),
        'distance':num(100,1000,300),**edges()}),
    'geoShear':('기울이기 (시어)',{'shearX':num(-60,60,15,.1),'shearY':num(-60,60,0,.1),**edges()}),
    'geoSwirl':('소용돌이 회전',{'twist':num(-1080,1080,180),'radius':num(1,200,50),**center(),**edges(EDGE_STRETCH)}),
    'geoLens':('렌즈 보정 (k1·k2)',{'k1':num(-1,1,-.1,.001),'k2':num(-1,1,0,.001),**center(),'undo':flag(),
        **edges(EDGE_CLEAR,(*EDGES,'zoom'))}),
    'geoFillBorders':('경계 채움',{'borderLeft':num(0,45,5,.1),'borderRight':num(0,45,5,.1),'borderTop':num(0,45,0,.1),
        'borderBottom':num(0,45,0,.1),**edges(EDGE_STRETCH,(EDGE_STRETCH,EDGE_MIRROR,EDGE_WRAP,EDGE_COLOR,EDGE_CLEAR))}),
    'geoPillarEcho':('필러박스 에코 (흐린 배경)',{'areaLeft':num(0,95,25,.1),'areaTop':num(0,95,0,.1),'areaWidth':num(5,100,50,.1),
        'areaHeight':num(5,100,100,.1),'echoBlur':num(0,20,3,.1),'echoDim':num(0,100,20)}),
    'geoPartialMirror':('부분 거울',{'keepSide':pick('left','left','right','top','bottom'),'mirrorAxis':num(5,95,50,.1)}),
    'geoReframe':('리프레임 (자르기·여백·반전)',{'frameX':num(0,100,50,.1),'frameY':num(0,100,50,.1),'frameWidth':num(5,200,70,.1),
        'frameHeight':num(5,200,70,.1),'frameFit':pick('cover','cover','contain','stretch'),'flipX':flag(),'flipY':flag(),**edges()}),
    'genGradient':('그라디언트 덧입히기',{'gradientShape':pick('linear','linear','radial'),'gradientAngle':num(0,360,90),
        'startColor':tint('#000000'),'startOpacity':num(0,100,0),'endColor':tint('#000000'),'endOpacity':num(0,100,80),
        'gradientPosition':num(0,100,50),'gradientSpread':num(1,200,100),**center(),
        'gradientBlend':pick('normal','normal','multiply','screen','overlay')}),
    'genGrid':('격자',{'gridColumns':num(1,64,8),'gridRows':num(1,64,6),'gridWidth':num(.05,10,.4,.05),'gridColor':tint('#ffffff'),
        'gridOpacity':num(0,100,60),'gridShiftX':num(-100,100,0),'gridShiftY':num(-100,100,0)}),
    'genBox':('상자·테두리',{'boxLeft':num(-50,150,10,.1),'boxTop':num(-50,150,10,.1),'boxWidth':num(0,200,80,.1),'boxHeight':num(0,200,80,.1),
        'boxLine':num(.05,50,1,.05),'boxRadius':num(0,50,0,.1),'boxColor':tint('#ffffff'),'boxOpacity':num(0,100,100),'boxFill':flag()}),
    'genVignette':('비네트 (중심·모양·부드러움)',{'vignetteAmount':num(0,100,60),**center(),'vignetteSize':num(0,200,60),
        'vignetteSoftness':num(1,200,80),'vignetteShape':pick('ellipse','ellipse','circle','rectangle'),'vignetteColor':tint('#000000')}),
    'genShadow':('그림자 (영상)',{'shadowShiftX':num(-30,30,2,.1),'shadowShiftY':num(-30,30,2,.1),'shadowBlur':num(0,20,2,.1),
        'shadowOpacity':num(0,100,60),'shadowColor':tint('#000000'),'shadowShrink':num(0,50,10,.1)}),
    'lookRays':('광선',{**center(50,30),'rayLength':num(0,100,50),'rayStrength':num(0,200,100),'rayThreshold':num(0,99,60),'rayColor':tint('#ffffff')}),
    'lookEdges':('에지 검출',{'edgeStyle':pick('lines','lines','ink','neon'),'edgeGain':num(0,400,150),'edgeCut':num(0,100,5),
        'lineColor':tint('#ffffff'),'paperColor':tint('#000000'),'lookAmount':num(0,100,100)}),
    'lookContour':('등고 외곽선',{'contourLevels':num(2,32,8),'lineColor':tint('#101010'),'lineOpacity':num(0,100,80),
        'contourPaper':flag(),'paperColor':tint('#ffffff')}),
    'lookCartoon':('만화',{'cartoonLevels':num(2,16,6),'cartoonSmooth':num(0,8,2),'cartoonInk':num(0,200,100),'lookAmount':num(0,100,100)}),
    'lookSepia':('세피아',{'lookAmount':num(0,100,100)}),
    'lookDuotone':('듀오톤',{'darkColor':tint('#1b1f6b'),'lightColor':tint('#ffd166'),'lookAmount':num(0,100,100)}),
    'lookSolarize':('솔라리제이션',{'solarCut':num(0,100,50),'lookAmount':num(0,100,100)}),
    'lookHalftone':('망점',{'dotSize':num(.5,10,1.2,.1),'dotAngle':num(0,90,45),'inkColor':tint('#101010'),'paperColor':tint('#ffffff'),
        'lookAmount':num(0,100,100)}),
    'timeTrails':('잔상·에코',{'trailMode':pick('echo','echo','light'),'trailCount':num(1,8,4),'trailGap':num(1,6,2),'trailDecay':num(5,98,60)}),
    'timeFilm':('오래된 필름',{'filmFlicker':num(0,100,15),'filmScratches':num(0,8,3),'filmDust':num(0,12,5),'filmWeave':num(0,100,20),
        'filmFade':num(0,100,60),'seed':num(0,9999,7)}),
    'timeStrobe':('스트로브',{'strobeEvery':num(2,120,15),'strobeLength':num(1,60,2),'strobeStyle':pick('color','color','invert','clear'),
        'strobeColor':tint('#ffffff'),'strobeOpacity':num(0,100,60)}),
    'timeHold':('프레임 유지',{'holdFrames':num(1,60,4)}),
    'timeShake':('카메라 흔들림',{'shakeX':num(0,20,1.5,.1),'shakeY':num(0,20,1.5,.1),'shakePeriod':num(1,60,4),'seed':num(0,9999,7)}),
    'vrReframe':('360° 영상 시점',{'vrInput':pick('full','full','half'),'vrOutput':pick('flat','flat','planet','sphere'),
        'viewYaw':num(-180,180,0,.1),'viewPitch':num(-90,90,0,.1),'viewRoll':num(-180,180,0,.1),'viewFov':num(20,340,90)}),
    'vrStereo':('스테레오 3D 배치',{'stereoInput':pick('sbs','sbs','tb'),'stereoOutput':pick('left','left','right','sbs','tb','anaglyph'),
        'swapEyes':flag()}),
}
TEMPORAL={'timeTrails','timeFilm','timeStrobe','timeHold','timeShake'}


def clean(rule,value):
    kind=rule[0]
    if kind=='toggle':return value if type(value) is bool else rule[1]
    if kind=='color':
        ok=type(value) is str and len(value)==7 and value[0]=='#' and all(c in '0123456789abcdefABCDEF' for c in value[1:])
        return value.lower() if ok else rule[1]
    if kind=='select':return value if type(value) is str and value in rule[2] else rule[1]
    _,lo,hi,default,step=rule
    if type(value) is int:value=max(lo-1,min(hi+1,value))
    elif type(value) is not float or not math.isfinite(value):return default
    places=len(str(step).split('.')[1]) if '.' in str(step) else 0
    value=round(min(hi,max(lo,math.floor(value/step+.5)*step)),places)
    return int(value) if value==int(value) else value


def normalize(kind,item):
    return {key:clean(rule,item.get(key)) for key,rule in EFFECTS[kind][1].items()}


ACTIVE={
    'geoCornerPin':lambda f:quad(f)!=[(0,0),(1,0),(1,1),(0,1)],
    'geoRotate3d':lambda f:bool(f['rotateX'] or f['rotateY'] or f['rotateZ']),
    'geoShear':lambda f:bool(f['shearX'] or f['shearY']),
    'geoSwirl':lambda f:f['twist']!=0,
    'geoLens':lambda f:bool(f['k1'] or f['k2']),
    'geoFillBorders':lambda f:any(f['border'+side] for side in ('Left','Right','Top','Bottom')),
    'geoPillarEcho':lambda f:area(f)!=(0,0,1,1),
    'geoReframe':lambda f:(f['frameX'],f['frameY'],f['frameWidth'],f['frameHeight'],f['flipX'],f['flipY'])!=(50,50,100,100,False,False),
    'genGradient':lambda f:bool(f['startOpacity'] or f['endOpacity']),
    'genGrid':lambda f:f['gridOpacity']>0,
    'genBox':lambda f:f['boxOpacity']>0 and f['boxWidth']>0 and f['boxHeight']>0,
    'genVignette':lambda f:f['vignetteAmount']>0,
    'genShadow':lambda f:bool(f['shadowOpacity'] or f['shadowShrink']),
    'lookRays':lambda f:f['rayStrength']>0,
    'lookContour':lambda f:f['contourPaper'] or f['lineOpacity']>0,
    'lookEdges':lambda f:f['lookAmount']>0,'lookCartoon':lambda f:f['lookAmount']>0,'lookSepia':lambda f:f['lookAmount']>0,
    'lookDuotone':lambda f:f['lookAmount']>0,'lookSolarize':lambda f:f['lookAmount']>0,'lookHalftone':lambda f:f['lookAmount']>0,
    'timeFilm':lambda f:any(f['film'+key] for key in ('Flicker','Scratches','Dust','Weave','Fade')),
    'timeStrobe':lambda f:f['strobeOpacity']>0,
    'timeHold':lambda f:f['holdFrames']>1,
    'timeShake':lambda f:bool(f['shakeX'] or f['shakeY']),
    'vrReframe':lambda f:f['vrOutput']!='sphere' or f['vrInput']!='full' or bool(f['viewYaw'] or f['viewPitch'] or f['viewRoll']),
    'vrStereo':lambda f:f['stereoInput']!=f['stereoOutput'] or f['swapEyes'],
}


def active(kind,effect):
    return kind not in ACTIVE or ACTIVE[kind](effect)


# -- Formulas shared with the browser ----------------------------------------
def quad(f):
    """Top left, top right, bottom right and bottom left in 0..1 of the layer."""
    return [(f[c+'X']/100,f[c+'Y']/100) for c in CORNERS]


def convex(points):
    turns=[]
    for i in range(4):
        (ax,ay),(bx,by),(cx,cy)=points[i],points[(i+1)%4],points[(i+2)%4]
        turns.append((bx-ax)*(cy-by)-(by-ay)*(cx-bx))
    return all(t>1e-6 for t in turns) or all(t<-1e-6 for t in turns)


def quad_matrix(points):
    """Output position to source position (both 0..1) for the picture pinned to ``points``."""
    if not convex(points):return None
    (x0,y0),(x1,y1),(x2,y2),(x3,y3)=points
    ax,ay,bx,by=x1-x2,y1-y2,x3-x2,y3-y2
    sx,sy=x0-x1+x2-x3,y0-y1+y2-y3
    d=ax*by-bx*ay
    g,h=(sx*by-bx*sy)/d,(ax*sy-sx*ay)/d
    a,b,c=x1-x0+g*x1,x3-x0+h*x3,x0
    p,q,r=y1-y0+g*y1,y3-y0+h*y3,y0
    m=[q-r*h,c*h-b,b*r-c*q,r*g-p,a-c*g,c*p-a*r,p*h-q*g,b*g-a*h,a*q-b*p]
    w=(g+h)/2+1
    mid=m[6]*((a+b)/2+c)/w+m[7]*((p+q)/2+r)/w+m[8]
    return [v/mid for v in m]


def rotated_quad(f,aspect):
    rx,ry,rz=(math.radians(f['rotate'+k]) for k in 'XYZ')
    far=f['distance']/100*max(aspect,1)
    out=[]
    for sx,sy in ((-1,-1),(1,-1),(1,1),(-1,1)):
        x,y=sx*aspect/2,sy/2
        x,y=x*math.cos(rz)-y*math.sin(rz),x*math.sin(rz)+y*math.cos(rz)
        y,z=y*math.cos(rx),y*math.sin(rx)
        x,z=x*math.cos(ry)+z*math.sin(ry),z*math.cos(ry)-x*math.sin(ry)
        k=far/(far+z)
        out.append((.5+x*k/aspect,.5+y*k))
    return out


def shear_matrix(f,aspect):
    a,b=math.tan(math.radians(f['shearX']))/aspect,math.tan(math.radians(f['shearY']))*aspect
    m0=1+a*b
    return [m0,-a,.5-.5*m0+.5*a,-b,1,.5*b,0,0,1]


def reframe(f,aspect):
    """Matrix and the part of the source that may be shown."""
    w,h=f['frameWidth']/100,f['frameHeight']/100
    x,y=f['frameX']/100,f['frameY']/100
    kx,ky=w,h
    if f['frameFit']!='stretch':kx=ky=(min if f['frameFit']=='cover' else max)(w,h)
    bounds=(0,0,1,1)
    if f['frameFit']=='contain':
        bounds=(max(0,x-w/2),max(0,y-h/2),min(1,x+w/2),min(1,y+h/2))
    if f['flipX']:kx=-kx
    if f['flipY']:ky=-ky
    return [kx,0,x-kx/2,0,ky,y-ky/2,0,0,1],bounds


def lens_turn(k1,k2):
    """Radius where r(1+k1*r^2+k2*r^4) stops growing; the picture would fold behind it."""
    a,b=5*k2,3*k1
    roots=[]
    if a==0:roots=[-1/b] if b else []
    elif b*b-4*a>=0:
        s=math.sqrt(b*b-4*a);roots=[(-b-s)/(2*a),(-b+s)/(2*a)]
    return min([4.]+[math.sqrt(q) for q in roots if q>0])


def lens_radius(r,f,turn):
    k1,k2=f['k1'],f['k2']
    grow=lambda s:s*(1+k1*s*s+k2*s**4)
    if not f['undo']:return grow(min(r,turn))
    if r>=grow(turn):return turn
    lo,hi=0.,turn
    for _ in range(20):
        mid=(lo+hi)/2
        if grow(mid)<r:lo=mid
        else:hi=mid
    return (lo+hi)/2


def lens_zoom(f,aspect):
    """Largest scale up to 1 that keeps every output pixel inside the source."""
    turn=lens_turn(f['k1'],f['k2'])
    cx,cy=f['centerX']/100,f['centerY']/100
    half=math.hypot(aspect,1)/2
    border=[p for i in range(33) for p in ((i/32,0),(i/32,1),(0,i/32),(1,i/32))]
    def fits(zoom):
        for x,y in border:
            dx,dy=(x-cx)*aspect/half,(y-cy)/half
            r=math.hypot(dx,dy)*zoom
            if r<1e-9:continue
            k=lens_radius(r,f,turn)/r*zoom
            u,v=cx+(x-cx)*k,cy+(y-cy)*k
            if not (-1e-6<=u<=1+1e-6 and -1e-6<=v<=1+1e-6):return False
        return True
    if fits(1):return 1.
    lo,hi=.05,1.
    for _ in range(20):
        mid=(lo+hi)/2
        if fits(mid):lo=mid
        else:hi=mid
    return lo


def area(f):
    left,top=f['areaLeft']/100,f['areaTop']/100
    return (left,top,min(1,left+f['areaWidth']/100),min(1,top+f['areaHeight']/100))


def view_matrix(f):
    """Rows turn a viewing direction (right, down, forward) into the 360 degree picture: roll, pitch, yaw."""
    (sy,cy),(sp,cp),(sr,cr)=((math.sin(a),math.cos(a)) for a in (math.radians(f['view'+k]) for k in ('Yaw','Pitch','Roll')))
    return [cy*cr+sy*sp*sr,sy*sp*cr-cy*sr,sy*cp,
            cp*sr,cp*cr,-sp,
            cy*sp*sr-sy*cr,sy*sr+cy*sp*cr,cy*cp]


def rnd(frame,seed,channel):
    """Repeatable number in 0..1 for a frame, a seed and a purpose.  Integers only."""
    a=(frame*1013+seed*7919+channel*10007)%65521
    return (a*a%65521*4919+a*31+12345)%65521/65521


def rnd_expr(frame,seed,channel):
    """The same number as an FFmpeg expression; uses variable 9."""
    return f'(st(9,mod(({frame})*1013+{(seed*7919+channel*10007)%65521},65521));mod(mod(ld(9)*ld(9),65521)*4919+ld(9)*31+12345,65521)/65521)'


def rgb(value):
    return tuple(int(value[i:i+2],16) for i in (1,3,5))


# -- Filter graph helpers ----------------------------------------------------
class Work:
    """Adds labelled sections for one effect call."""
    def __init__(self,stage,label):
        self.stage,self.graph=stage,stage.graph
        self.width,self.height=stage.width,stage.height
        self.count=0
        pixels=self.width*self.height
        if pixels>MAX_FRAME_PIXELS or pixels*max(1,stage.frames)>MAX_PIXELS:
            raise ValueError(f'{label} 효과의 출력 한도를 넘었어요. 길이, 해상도 또는 효과 수를 줄이세요.')

    def add(self,inputs,filters,outputs=1):
        names=[]
        for _ in range(outputs):
            self.count+=1;names.append(f'{self.stage.tag}n{self.count}')
        self.graph.append(''.join(f'[{x}]' for x in inputs)+filters+''.join(f'[{x}]' for x in names))
        return names[0] if outputs==1 else names

    def open(self,chain,filters='format=gbrap',outputs=1):
        return self.add([],','.join([*chain,filters]),outputs)

    def split(self,label,count=2):
        return self.add([label],f'split={count}',count)

    def plate(self,layout,**planes):
        """One still frame calculated per pixel; FFmpeg repeats it for the whole clip."""
        body=':'.join(f"{key}='{value}'" for key,value in planes.items())
        return self.add([],f'color=c=black:s={self.width}x{self.height}:r=1:d=1,format={layout},geq={body}')

    def colour(self,chain):
        """Opaque RGB and the separate alpha of the layer."""
        picture,keep=self.open(chain,'format=gbrap,split',2)
        return self.add([picture],'format=gbrp'),self.add([keep],'alphaextract')

    def finish(self,colour,alpha):
        return [f'[{colour}][{alpha}]alphamerge',"format=rgba"]

    @property
    def frame(self):
        """Expression for the frame number since the clip (or programme) began."""
        begin=self.stage.clip['start'] if self.stage.clip else 0
        return f'floor((t-{begin:.6f})*{self.stage.fps}+.5)'


def warp(work,source,prepare,u,v,valid,edge,color,bounds=(0,0,1,1),detail=2):
    """Resample ``source`` (premultiplied) through an inverse map.

    ``prepare`` may store values from the output position ld(0), ld(1) in 0..1; ``u``, ``v`` and
    ``valid`` read them.  Four samples per pixel are averaged, which smooths slanted edges.
    """
    w,h=work.width,work.height
    while detail>1 and detail*detail*w*h>MAX_FRAME_PIXELS:detail-=1
    if detail>1:source=work.add([source],f'scale={w*detail}:{h*detail}:flags=bilinear')
    copies=work.split(source,4)
    fill=f"0x{color[1:]}@1" if edge==EDGE_COLOR else 'black@0'
    parts=[]
    for index,(ox,oy) in enumerate(((.25,.25),(.75,.25),(.25,.75),(.75,.75))):
        maps=[]
        for value,low,high,size in ((u,bounds[0],bounds[2],w),(v,bounds[1],bounds[3],h)):
            first,last=round(low*size)*detail,max(round(low*size)+1,round(high*size))*detail
            span=last-first
            place=f'(({value})*{size*detail}-{first})/{span}'
            if edge in (EDGE_CLEAR,EDGE_COLOR):
                pixel=f'st(8,{place});if(({valid})*gte(ld(8),0)*lt(ld(8),1),{first}+floor(ld(8)*{span}),{OUTSIDE})'
            else:
                place={EDGE_STRETCH:place,EDGE_MIRROR:f'1-abs(mod({place},2)-1)',EDGE_WRAP:f'mod({place},1)'}[edge]
                pixel=f'if({valid},{first}+clip(floor(({place})*{span}),0,{span-1}),{OUTSIDE})'
            maps.append(work.plate('gray16le',lum=f'st(0,(X+{ox})/W);st(1,(Y+{oy})/H);{prepare}{pixel}'))
        parts.append(work.add([copies[index],*maps],f'remap=fill={fill}'))
    return work.add(parts,'mix=inputs=4')


def warp_layer(chain,stage,label,prepare,u,v,valid,edge,color,**options):
    work=Work(stage,label)
    source=work.open(chain,'format=gbrap,premultiply=inplace=1')
    return [f'[{warp(work,source,prepare,u,v,valid,edge,color,**options)}]unpremultiply=inplace=1','format=rgba']


def warp_matrix(chain,f,stage,label,m,**options):
    if m is None:raise ValueError(QUAD_ERROR)
    n=[f'{v:.12f}' for v in m]
    prepare=f'st(2,({n[6]})*ld(0)+({n[7]})*ld(1)+({n[8]}));st(3,if(gt(ld(2),1e-9),ld(2),1));'
    return warp_layer(chain,stage,label,prepare,f'(({n[0]})*ld(0)+({n[1]})*ld(1)+({n[2]}))/ld(3)',
        f'(({n[3]})*ld(0)+({n[4]})*ld(1)+({n[5]}))/ld(3)','gt(ld(2),1e-9)',f['edgeMode'],f['edgeColor'],**options)


def over_picture(work,chain,plate):
    """Draw a still RGBA plate over the picture and keep the layer's own alpha."""
    colour,alpha=work.colour(chain)
    return work.finish(work.add([colour,plate],'overlay=format=gbrp'),alpha)


def blur_size(percent,stage):
    return percent/100*min(stage.width,stage.height)


# -- Geometry ----------------------------------------------------------------
def corner_pin(chain,f,stage,label):
    return warp_matrix(chain,f,stage,label,quad_matrix(quad(f)))


def rotate_3d(chain,f,stage,label):
    return warp_matrix(chain,f,stage,label,quad_matrix(rotated_quad(f,stage.width/stage.height)))


def shear(chain,f,stage,label):
    return warp_matrix(chain,f,stage,label,shear_matrix(f,stage.width/stage.height))


def reframe_layer(chain,f,stage,label):
    m,bounds=reframe(f,stage.width/stage.height)
    detail=max(2,min(4,math.ceil(1/min(abs(m[0]),abs(m[4])))))
    return warp_matrix(chain,f,stage,label,m,bounds=bounds,detail=detail)


def swirl(chain,f,stage,label):
    w,h=stage.width,stage.height
    short=min(w,h)
    cx,cy,radius=f['centerX']/100,f['centerY']/100,f['radius']/100
    prepare=(f'st(2,(ld(0)-{cx:.6f})*{w/short:.9f});st(3,(ld(1)-{cy:.6f})*{h/short:.9f});'
             f'st(4,hypot(ld(2),ld(3)));st(5,if(lt(ld(4),{radius:.6f}),{math.radians(f["twist"]):.9f}*pow(1-ld(4)/{radius:.6f},2),0));')
    return warp_layer(chain,stage,label,prepare,f'{cx:.6f}+(cos(ld(5))*ld(2)+sin(ld(5))*ld(3))*{short/w:.9f}',
        f'{cy:.6f}+(cos(ld(5))*ld(3)-sin(ld(5))*ld(2))*{short/h:.9f}','1',f['edgeMode'],f['edgeColor'])


def lens(chain,f,stage,label):
    w,h=stage.width,stage.height
    k1,k2,cx,cy=f['k1'],f['k2'],f['centerX']/100,f['centerY']/100
    turn=lens_turn(k1,k2)
    zoom=lens_zoom(f,w/h) if f['edgeMode']=='zoom' else 1
    edge=EDGE_STRETCH if f['edgeMode']=='zoom' else f['edgeMode']
    half=math.hypot(w,h)/2
    grow=lambda s:f'{s}*(1+({k1})*{s}*{s}+({k2})*pow({s},4))'
    limit=turn*(1+k1*turn**2+k2*turn**4) if f['undo'] else turn
    # ld(4) radius of the output pixel, ld(5) radius in the source.
    prepare=f'st(2,(ld(0)-{cx:.6f})*{w*zoom/half:.9f});st(3,(ld(1)-{cy:.6f})*{h*zoom/half:.9f});st(4,max(hypot(ld(2),ld(3)),1e-9));'
    if f['undo']:
        prepare+=(f'st(5,0);st(6,{turn:.9f});st(7,0);while(lt(ld(7),20),st(8,(ld(5)+ld(6))/2);if(lt({grow("ld(8)")},ld(4)),st(5,ld(8)),st(6,ld(8)));st(7,ld(7)+1));'
                  'st(5,(ld(5)+ld(6))/2);')
    else:
        prepare+=f'st(6,min(ld(4),{turn:.9f}));st(5,{grow("ld(6)")});'
    valid='1' if edge in (EDGE_STRETCH,EDGE_MIRROR) else f'lte(ld(4),{limit:.9f})'
    return warp_layer(chain,stage,label,prepare,f'{cx:.6f}+ld(2)*ld(5)/ld(4)*{half/w:.9f}',f'{cy:.6f}+ld(3)*ld(5)/ld(4)*{half/h:.9f}',
        valid,edge,f['edgeColor'])


def fill_borders(chain,f,stage,label):
    bounds=(f['borderLeft']/100,f['borderTop']/100,1-f['borderRight']/100,1-f['borderBottom']/100)
    return warp_layer(chain,stage,label,'','ld(0)','ld(1)','1',f['edgeMode'],f['edgeColor'],bounds=bounds)


def partial_mirror(chain,f,stage,label):
    side=f['keepSide'];axis=f['mirrorAxis']/100
    vertical=side in ('top','bottom');far=side in ('right','bottom')
    a=1-axis if far else axis
    place='ld(1)' if vertical else 'ld(0)'
    prepare=f'st(2,{"1-"+place if far else place});st(3,mod(ld(2)-{a:.6f},{2*a:.6f}));'
    folded=f'if(lte(ld(2),{a:.6f}),ld(2),{a:.6f}-if(lt(ld(3),{a:.6f}),ld(3),{2*a:.6f}-ld(3)))'
    if far:folded='1-('+folded+')'
    u,v=('ld(0)',folded) if vertical else (folded,'ld(1)')
    return warp_layer(chain,stage,label,prepare,u,v,'1',EDGE_STRETCH,'#000000')


def pillar_echo(chain,f,stage,label):
    work=Work(stage,label);w,h=stage.width,stage.height
    left,top,right,bottom=area(f)
    x,y=min(w-2,round(left*w)),min(h-2,round(top*h))
    aw,ah=max(2,min(w,round(right*w))-x),max(2,min(h,round(bottom*h))-y)
    cover=max(w/aw,h/ah)
    bw,bh=max(1,min(aw,round(w/cover))),max(1,min(ah,round(h/cover)))
    front,back=work.open(chain,'format=gbrap,split',2)
    filters=[f'crop={bw}:{bh}:{x+(aw-bw)//2}:{y+(ah-bh)//2}:exact=1','premultiply=inplace=1',f'scale={w}:{h}:flags=bilinear']
    sigma=blur_size(f['echoBlur'],stage)
    if sigma>0:filters.append(f'gblur=sigma={sigma:.4f}:steps=3')
    if f['echoDim']:
        gain=1-f['echoDim']/100
        filters.append(f'colorchannelmixer=rr={gain:.4f}:gg={gain:.4f}:bb={gain:.4f}')
    echo=work.add([back],','.join([*filters,'unpremultiply=inplace=1','setsar=1','format=rgba']))
    inner=work.add([front],f'crop={aw}:{ah}:{x}:{y}:exact=1,format=rgba')
    return [f'[{echo}][{inner}]overlay=x={x}:y={y}:format=rgb','format=rgba']


# -- Generated graphics ------------------------------------------------------
def gradient(chain,f,stage,label):
    work=Work(stage,label)
    angle=math.radians(f['gradientAngle']);c,s=math.cos(angle),math.sin(angle)
    w,h=stage.width,stage.height
    position,spread=f['gradientPosition']/100,f['gradientSpread']/100
    if f['gradientShape']=='radial':
        r=f"hypot((X+.5)/W-{f['centerX']/100:.6f},((Y+.5)/H-{f['centerY']/100:.6f})*H/W)*W/(hypot(W,H)/2)"
        step=f'clip(({r}-{position-.5:.6f})/{spread:.6f},0,1)'
    else:
        half=(abs(c)*w+abs(s)*h)/2
        line=f'.5+.5*((X+.5-W/2)*{c:.9f}+(Y+.5-H/2)*{s:.9f})/{half:.6f}'
        step=f'clip(({line}-{position:.6f})/{spread:.6f}+.5,0,1)'
    start,end=rgb(f['startColor']),rgb(f['endColor'])
    ramp=lambda a,b:f'floor({a:.6f}+({b-a:.6f})*{step}+.5)'
    plate=work.plate('gbrap',r=ramp(start[0],end[0]),g=ramp(start[1],end[1]),b=ramp(start[2],end[2]),
        a=ramp(f['startOpacity']*2.55,f['endOpacity']*2.55))
    if f['gradientBlend']=='normal':return over_picture(work,chain,plate)
    colour,alpha=work.colour(chain)
    below,base=work.split(colour)
    paint,cover=work.split(plate)
    paint=work.add([paint],'format=gbrp');cover=work.add([cover],'alphaextract')
    mixed=work.add([base,paint],f"blend=all_mode={f['gradientBlend']}")
    return work.finish(work.add([below,work.add([mixed,cover],'alphamerge')],'overlay=format=gbrp'),alpha)


def solid_plate(work,color,opacity,coverage):
    r,g,b=rgb(color)
    return work.plate('gbrap',r=str(r),g=str(g),b=str(b),a=f'floor(255*{opacity/100:.4f}*({coverage})+.5)')


def grid(chain,f,stage,label):
    work=Work(stage,label);w,h=stage.width,stage.height
    line=max(1,blur_size(f['gridWidth'],stage))
    def cover(axis,size,count,shift,slot):
        return f'st({slot},mod(({axis}+.5)/{size}*{count}-{shift/100:.4f},1));st({slot},clip({line/2+.5:.6f}-min(ld({slot}),1-ld({slot}))*{size/count:.6f},0,1));'
    coverage='('+cover('X',w,f['gridColumns'],f['gridShiftX'],0)+cover('Y',h,f['gridRows'],f['gridShiftY'],1)+'max(ld(0),ld(1)))'
    return over_picture(work,chain,solid_plate(work,f['gridColor'],f['gridOpacity'],coverage))


def box(chain,f,stage,label):
    work=Work(stage,label);w,h=stage.width,stage.height
    hw,hh=f['boxWidth']/200*w,f['boxHeight']/200*h
    cx,cy=f['boxLeft']/100*w+hw,f['boxTop']/100*h+hh
    radius=min(blur_size(f['boxRadius'],stage),hw,hh);line=max(1,blur_size(f['boxLine'],stage))
    coverage=(f'(st(0,abs(X+.5-({cx:.4f}))-{hw-radius:.4f});st(1,abs(Y+.5-({cy:.4f}))-{hh-radius:.4f});'
              f'st(2,hypot(max(ld(0),0),max(ld(1),0))+min(max(ld(0),ld(1)),0)-{radius:.4f});'
              f'clip(.5-ld(2),0,1)'+('' if f['boxFill'] else f'*clip(.5+ld(2)+{line:.4f},0,1)')+')')
    return over_picture(work,chain,solid_plate(work,f['boxColor'],f['boxOpacity'],coverage))


def vignette(chain,f,stage,label):
    work=Work(stage,label);w,h=stage.width,stage.height
    x=f"(((X+.5)/W-{f['centerX']/100:.6f})*2)";y=f"(((Y+.5)/H-{f['centerY']/100:.6f})*2)"
    short=min(w,h)
    distance={'ellipse':f'hypot({x},{y})','circle':f'hypot({x}*{w/short:.9f},{y}*{h/short:.9f})',
              'rectangle':f'pow(pow({x},8)+pow({y},8),.125)'}[f['vignetteShape']]
    coverage=f"(st(0,clip(({distance}-{f['vignetteSize']/100:.4f})/{f['vignetteSoftness']/100:.4f},0,1));ld(0)*ld(0)*(3-2*ld(0)))"
    return over_picture(work,chain,solid_plate(work,f['vignetteColor'],f['vignetteAmount'],coverage))


def drop_shadow(chain,f,stage,label):
    work=Work(stage,label);w,h=stage.width,stage.height
    source=work.open(chain,'format=gbrap,premultiply=inplace=1')
    if f['shadowShrink']:
        k=1/(1-f['shadowShrink']/100)
        source=warp(work,source,'',f'.5+(ld(0)-.5)*{k:.9f}',f'.5+(ld(1)-.5)*{k:.9f}','1',EDGE_CLEAR,'#000000')
    front,back=work.add([source],'unpremultiply=inplace=1,format=gbrap,split',2)
    dx,dy=round(blur_size(f['shadowShiftX'],stage)),round(blur_size(f['shadowShiftY'],stage))
    sigma=blur_size(f['shadowBlur'],stage)
    pad=max(abs(dx),abs(dy))+math.ceil(2*sigma)
    r,g,b=rgb(f['shadowColor'])
    filters=[f"lutrgb=r={r}:g={g}:b={b}:a='floor(val*{f['shadowOpacity']/100:.4f}+.5)'"]
    if pad:filters.append(f"pad={w+2*pad}:{h+2*pad}:{pad}:{pad}:color=0x{f['shadowColor'][1:]}@0")
    if sigma>0:filters.append(f'gblur=sigma={sigma:.4f}:steps=3:planes=8')
    if pad:filters.append(f'crop={w}:{h}:{pad-dx}:{pad-dy}:exact=1')
    shade=work.add([back],','.join([*filters,'format=rgba']))
    return [f'[{shade}][{front}]overlay=format=rgb','format=rgba']


# -- Looks -------------------------------------------------------------------
def matrix(rows):
    names='rgb'
    return 'colorchannelmixer='+':'.join(f'{names[i]}{names[j]}={value:.6f}' for i,row in enumerate(rows) for j,value in enumerate(row))


GRAY=matrix((LUMA,)*3)
SOBEL=GRAY+',sobel=scale=0.25'  # a full black to white step reaches 255


def ramp_colours(first,last,level='val/255'):
    """``lutrgb`` from one colour to another by the level of a grey picture."""
    return 'lutrgb='+':'.join(f"{key}='floor({a}+({b-a})*({level})+.5)'" for key,a,b in zip('rgb',rgb(first),rgb(last)))


def sepia_matrix(amount):
    k=amount/100
    return [[(1-k)*(i==j)+k*SEPIA[i][j] for j in range(3)] for i in range(3)]


def sepia(chain,f,stage,label):
    Work(stage,label)
    return [*chain,'format=rgba',matrix(sepia_matrix(f['lookAmount']))]


def with_original(chain,f,stage,label,change):
    """Run ``change(work, label)`` on the opaque colours and mix it with the original."""
    work=Work(stage,label)
    colour,alpha=work.colour(chain)
    k=f['lookAmount']/100
    if k==1:return work.finish(change(work,colour),alpha)
    keep,source=work.split(colour)
    return work.finish(work.add([keep,change(work,source)],f"mix=inputs=2:weights='{1-k:.4f} {k:.4f}':scale=1"),alpha)


def duotone(chain,f,stage,label):
    return with_original(chain,f,stage,label,lambda work,src:work.add([src],GRAY+','+ramp_colours(f['darkColor'],f['lightColor'])))


def solarize(chain,f,stage,label):
    cut=f['solarCut']*2.55
    table='lutrgb='+':'.join(f"{key}='if(gt(val,{cut:.3f}),255-val,val)'" for key in 'rgb')
    return with_original(chain,f,stage,label,lambda work,src:work.add([src],table))


def halftone(chain,f,stage,label):
    size=max(2,blur_size(f['dotSize'],stage));angle=math.radians(f['dotAngle'])
    c,s=math.cos(angle)*2*math.pi/size,math.sin(angle)*2*math.pi/size
    dots=f'floor(255*(.5+.25*(cos((X+.5)*{c:.9f}+(Y+.5)*{s:.9f})+cos((Y+.5)*{c:.9f}-(X+.5)*{s:.9f})))+.5)'
    def change(work,src):
        pattern=work.plate('gbrp',r=dots,g=dots,b=dots)
        both=work.add([work.add([src],GRAY),pattern],'mix=inputs=2')
        return work.add([both],ramp_colours(f['inkColor'],f['paperColor'],'clip((2*val/255-1)*4+.5,0,1)'))
    return with_original(chain,f,stage,label,change)


def paint(work,base,mask,color):
    """Lay one colour over ``base`` where the grey ``mask`` is white."""
    under,ink=work.split(base)
    ink=work.add([ink],'lutrgb='+':'.join(f'{key}={value}' for key,value in zip('rgb',rgb(color))))
    return work.add([under,ink,mask],'maskedmerge')


def edges_look(chain,f,stage,label):
    gain=f['edgeGain']/100
    level=f"clip((val/255-{f['edgeCut']/100:.4f})*{gain:.4f},0,1)"
    def change(work,src):
        if f['edgeStyle']=='lines':return work.add([src],f"{SOBEL},{ramp_colours(f['paperColor'],f['lineColor'],level)}")
        picture,grey=work.split(src)
        lines=work.add([grey],f"{SOBEL},{ramp_colours('#000000','#ffffff',level)}")
        return paint(work,picture,lines,f['lineColor']) if f['edgeStyle']=='ink' else work.add([picture,lines],'blend=all_mode=multiply')
    return with_original(chain,f,stage,label,change)


def contour(chain,f,stage,label):
    work=Work(stage,label);n=f['contourLevels']
    colour,alpha=work.colour(chain)
    base,grey=work.split(colour)
    bands='lutrgb='+':'.join(f"{key}='floor(val*{n}/256)*255/{n-1}'" for key in 'rgb')
    fade='lutrgb='+':'.join(f"{key}='floor(val*{f['lineOpacity']/100:.4f}+.5)'" for key in 'rgb')
    lines=work.add([grey],f'{GRAY},{bands},sobel=scale={n},{fade}')
    if f['contourPaper']:
        base=work.add([base],'lutrgb='+':'.join(f'{key}={value}' for key,value in zip('rgb',rgb(f['paperColor']))))
    return work.finish(paint(work,base,lines,f['lineColor']),alpha)


def cartoon(chain,f,stage,label):
    steps=f['cartoonLevels']-1;ink=f['cartoonInk']/100
    def change(work,src):
        if f['cartoonSmooth']:src=work.add([src],f"avgblur=sizeX={f['cartoonSmooth']}")
        flat,grey=work.split(src)
        flat=work.add([flat],'lutrgb='+':'.join(f"{key}='floor(val/255*{steps}+.5)*255/{steps}'" for key in 'rgb'))
        lines=work.add([grey],f"{SOBEL},{ramp_colours('#ffffff','#000000',f'clip((val*4-15)/255*{ink:.4f},0,1)')}")
        return work.add([flat,lines],'blend=all_mode=multiply')
    return with_original(chain,f,stage,label,change)


def ray_scales(length):
    """Five steps that together give 32 evenly spread samples towards the centre."""
    pull=-math.log(1-.9*length/100)
    return [math.exp(-pull*2**k/32) for k in range(5)]


def rays(chain,f,stage,label):
    work=Work(stage,label);cx,cy=f['centerX']/100,f['centerY']/100
    layer,keep,glow=work.open(chain,'format=gbrap,split=3',3)
    base=work.add([layer],'format=gbrp');alpha=work.add([keep],'alphaextract')
    cut=f['rayThreshold']*2.55
    light='lutrgb='+':'.join(f"{key}='clip((val-{cut:.3f})*255/{255-cut:.3f},0,255)'" for key in 'rgb')
    glow=work.add([glow],f'premultiply=inplace=1,format=gbrp,{light}')
    for k in ray_scales(f['rayLength']):
        here,there=work.split(glow)
        maps=[work.plate('gray16le',lum=f'floor(({c:.6f}+(({axis}+.5)/{size}-{c:.6f})*{k:.9f})*{size})') for axis,c,size in (('X',cx,'W'),('Y',cy,'H'))]
        glow=work.add([here,work.add([there,*maps],'remap')],'mix=inputs=2')
    gain=[f['rayStrength']/100*value/255 for value in rgb(f['rayColor'])]
    glow=work.add([glow],f'colorchannelmixer=rr={gain[0]:.4f}:gg={gain[1]:.4f}:bb={gain[2]:.4f}')
    return work.finish(work.add([base,glow],'blend=all_mode=addition'),alpha)


# -- Time --------------------------------------------------------------------
def trail_weights(f):
    """Oldest frame first; frames between two echoes count nothing."""
    weights=[0.]*(f['trailCount']*f['trailGap']+1)
    for k in range(f['trailCount']+1):weights[-1-k*f['trailGap']]=(f['trailDecay']/100)**k
    return weights


def trails(chain,f,stage,label):
    Work(stage,label)
    if f['trailMode']=='light':change=f"lagfun=decay={f['trailDecay']/100:.4f}"
    else:
        weights=trail_weights(f)
        if len(weights)*stage.width*stage.height>MAX_HISTORY_PIXELS:
            raise ValueError('잔상·에코가 한 번에 기억할 프레임이 너무 많아요. 잔상 수나 간격, 해상도를 줄이세요.')
        # Echoes are counted in project frames, whatever the frame rate of the source is.
        change=f"tmix=frames={len(weights)}:weights='{' '.join(f'{v:.6f}' for v in weights)}':scale={1/sum(weights):.9f}"
    return [*chain,f'fps={stage.fps}','format=gbrap','premultiply=inplace=1',change,'unpremultiply=inplace=1','format=rgba']


def shifted(work,chain,ax,ay,x,y):
    """Enlarge by the largest movement and move a window inside, so no border shows."""
    if not ax and not ay:return chain
    w,h=work.width,work.height
    return [*chain,'format=gbrap','premultiply=inplace=1',f'scale={w+2*ax}:{h+2*ay}:flags=bilinear',
        f"crop={w}:{h}:x='{ax}+floor({ax}*({x})+.5)':y='{ay}+floor({ay}*({y})+.5)':exact=1",'unpremultiply=inplace=1','setsar=1','format=rgba']


def film_marks(f,frame,random=rnd):
    """Scratches (x, opacity, bright) and dust spots (x, y, radius) of one frame, 0..1 of the layer."""
    seed=f['seed']
    lines=[(random(frame//(6+i),seed,20+i),i%3!=2) for i in range(f['filmScratches']) if random(frame//(6+i),seed,10+i)<.6]
    spots=[(random(frame,seed,40+i),random(frame,seed,60+i),.002+.004*random(0,seed,80+i)) for i in range(f['filmDust']) if random(frame,seed,100+i)<.5]
    return lines,spots


def film(chain,f,stage,label):
    work=Work(stage,label);w,h,seed=stage.width,stage.height,f['seed'];frame=work.frame
    reach=round(.01*h*f['filmWeave']/100)
    chain=shifted(work,chain,round(reach/2),reach,f'2*{rnd_expr(frame,seed,2)}-1',f'2*{rnd_expr(frame,seed,3)}-1')
    colour,alpha=work.colour(chain)
    filters=[]
    if f['filmFade']:filters.append(matrix(sepia_matrix(f['filmFade'])))
    if f['filmFlicker']:
        # Four brightness steps chosen by the frame number: exact, and no per-pixel expression.
        for k in range(1,5):
            gain=1-f['filmFlicker']/100*.5*k/4
            filters.append(f"colorchannelmixer=rr={gain:.4f}:gg={gain:.4f}:bb={gain:.4f}:enable='eq(floor(5*{rnd_expr(frame,seed,1)}),{k})'")
    if filters:colour=work.add([colour],','.join(filters))
    line=max(1,round(.0015*h))
    for i in range(f['filmScratches']):
        hold=f'floor({frame}/{6+i})'
        tone='white' if i%3!=2 else 'black'
        mark=work.add([],f'color=c={tone}@0.45:s={max(2,line)}x{h}:r=1:d=1,format=rgba')
        colour=work.add([colour,mark],f"overlay=format=gbrp:x='if(lt({rnd_expr(hold,seed,10+i)},.6),floor({rnd_expr(hold,seed,20+i)}*{w}),-9)':y=0")
    for i in range(f['filmDust']):
        radius=max(1.,(.002+.004*rnd(0,seed,80+i))*min(w,h));size=2*math.ceil(radius/2+.5)*2
        mark=work.add([],f"color=c=black:s={size}x{size}:r=1:d=1,format=gbrap,geq=r=20:g=14:b=8:a='floor(200*clip({radius:.3f}+.5-hypot(X+.5-W/2,Y+.5-H/2),0,1)+.5)'")
        colour=work.add([colour,mark],f"overlay=format=gbrp:x='if(lt({rnd_expr(frame,seed,100+i)},.5),floor({rnd_expr(frame,seed,40+i)}*{w}-{size/2}),-{size+9})':y='floor({rnd_expr(frame,seed,60+i)}*{h}-{size/2})'")
    return work.finish(colour,alpha)


def strobe(chain,f,stage,label):
    work=Work(stage,label);k=f['strobeOpacity']/100
    when=f"enable='lt(mod({work.frame},{f['strobeEvery']}),{f['strobeLength']})'"
    if f['strobeStyle']=='clear':table=f"a='floor(val*{1-k:.4f}+.5)'"
    elif f['strobeStyle']=='invert':table=':'.join(f"{key}='floor(val*{1-k:.4f}+(255-val)*{k:.4f}+.5)'" for key in 'rgb')
    else:table=':'.join(f"{key}='floor(val*{1-k:.4f}+{value*k:.4f}+.5)'" for key,value in zip('rgb',rgb(f['strobeColor'])))
    return [*chain,'format=rgba',f'lutrgb={table}:{when}']


def hold(chain,f,stage,label):
    work=Work(stage,label)
    live,kept=work.open(chain,'format=gbrap,split',2)
    kept=work.add([kept],f"select='eq(n,0)+not(mod({work.frame},{f['holdFrames']}))'")
    return [f'[{live}][{kept}]blend=all_mode=normal:all_opacity=0','format=rgba']


def shake_expr(frame,seed,channel,period):
    """Smooth random movement in -1..1 between one random point per ``period`` frames."""
    step=f'floor({frame}/{period})'
    return (f'(st(0,mod({frame},{period})/{period});st(0,ld(0)*ld(0)*(3-2*ld(0)));st(1,{rnd_expr(step,seed,channel)});'
            f'2*(ld(1)+({rnd_expr(step+"+1",seed,channel)}-ld(1))*ld(0))-1)')


def shake(chain,f,stage,label):
    work=Work(stage,label);frame=work.frame
    ax,ay=(round(blur_size(f[key],stage)) for key in ('shakeX','shakeY'))
    return shifted(work,chain,ax,ay,shake_expr(frame,f['seed'],1,f['shakePeriod']),shake_expr(frame,f['seed'],2,f['shakePeriod']))


# -- 360 degree and stereo pictures ------------------------------------------
def vr_reframe(chain,f,stage,label):
    aspect=stage.width/stage.height;m=view_matrix(f)
    if f['vrOutput']=='sphere':
        ray=(f'st(2,(2*ld(0)-1)*{math.pi:.9f});st(3,(2*ld(1)-1)*{math.pi/2:.9f});'
             'st(4,cos(ld(3))*sin(ld(2)));st(5,sin(ld(3)));st(6,cos(ld(3))*cos(ld(2)));')
    else:
        flat=f['vrOutput']=='flat'
        reach=math.tan(math.radians(min(f['viewFov'],160))/2) if flat else math.tan(math.radians(f['viewFov'])/4)
        ray=f'st(4,(2*ld(0)-1)*{reach:.9f});st(5,(2*ld(1)-1)*{reach/aspect:.9f});'
        ray+='st(6,1);' if flat else 'st(6,1-ld(4)*ld(4)-ld(5)*ld(5));st(4,2*ld(4));st(5,2*ld(5));'
    turn=lambda row:f'({m[row]:.12f})*ld(4)+({m[row+1]:.12f})*ld(5)+({m[row+2]:.12f})*ld(6)'
    prepare=ray+f'st(7,{turn(0)});st(8,{turn(3)});st(9,{turn(6)});'
    turns=2*math.pi if f['vrInput']=='full' else math.pi
    return warp_layer(chain,stage,label,prepare,f'.5+atan2(ld(7),ld(9))/{turns:.9f}',
        f'.5+atan2(ld(8),hypot(ld(7),ld(9)))/{math.pi:.9f}','1',EDGE_STRETCH if f['vrInput']=='full' else EDGE_CLEAR,'#000000')


def vr_stereo(chain,f,stage,label):
    work=Work(stage,label);out=f['stereoOutput'];side=f['stereoInput']=='sbs'
    source=work.open(chain,'format=gbrap,premultiply=inplace=1')
    def view(source,eye,x='ld(0)',y='ld(1)'):
        if f['swapEyes']:eye=f'(1-{eye})'
        u,v=(f'({eye}+{x})/2',y) if side else (x,f'({eye}+{y})/2')
        return warp(work,source,'',u,v,'1',EDGE_STRETCH,'#000000')
    if out=='anaglyph':
        left,right=work.split(source)
        left=work.add([view(left,'0')],'colorchannelmixer=gg=0:bb=0:aa=.5')
        right=work.add([view(right,'1')],'colorchannelmixer=rr=0:aa=.5')
        done=work.add([left,right],'blend=all_mode=addition')
    elif out in ('left','right'):done=view(source,'1' if out=='right' else '0')
    elif out=='sbs':done=view(source,'gte(ld(0),.5)','mod(2*ld(0),1)')
    else:done=view(source,'gte(ld(1),.5)',y='mod(2*ld(1),1)')
    return [f'[{done}]unpremultiply=inplace=1','format=rgba']


RENDER={
    'geoCornerPin':corner_pin,'geoRotate3d':rotate_3d,'geoShear':shear,'geoSwirl':swirl,'geoLens':lens,'geoFillBorders':fill_borders,
    'geoPillarEcho':pillar_echo,'geoPartialMirror':partial_mirror,'geoReframe':reframe_layer,
    'genGradient':gradient,'genGrid':grid,'genBox':box,'genVignette':vignette,'genShadow':drop_shadow,
    'lookRays':rays,'lookEdges':edges_look,'lookContour':contour,'lookCartoon':cartoon,'lookSepia':sepia,'lookDuotone':duotone,
    'lookSolarize':solarize,'lookHalftone':halftone,
    'timeTrails':trails,'timeFilm':film,'timeStrobe':strobe,'timeHold':hold,'timeShake':shake,
    'vrReframe':vr_reframe,'vrStereo':vr_stereo,
}


def render(kind,chain,effect,stage):
    return RENDER[kind](chain,effect,stage,EFFECTS[kind][0]) if active(kind,effect) else chain


def register(registry):
    """Add every effect of the table to the renderer."""
    for kind,(label,_) in EFFECTS.items():
        registry.effect(kind,lambda item,kind=kind:normalize(kind,item),
            lambda chain,effect,stage,kind=kind:render(kind,chain,effect,stage),temporal=kind in TEMPORAL,label=label)
