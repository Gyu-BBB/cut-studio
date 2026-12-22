"""Bounded offline RGBA layer bake for ordinary styled PNG clips."""
from __future__ import annotations
from collections import deque
from dataclasses import dataclass
import math
import subprocess

import adjustment_layers
import layer_shadow

UNSUPPORTED=('레이어 스타일 영상 출력은 일반 정지 PNG에만 지원해요. 마스크·효과·전환·애니메이션 없는 '
             '정수 픽셀 위치와 크기, 불투명도 100%, 프로젝트와 같은 출력 해상도로 내보내세요.')
FORMAT='현재 레이어 스타일은 H.264 MP4와 투명 PNG 시퀀스 출력만 지원해요.'
BUDGET='레이어 스타일의 정지 프레임 계산량 한도를 넘었어요.'
CODEC='레이어 스타일에 필요한 PNG 원본을 읽지 못했어요.'
MAX_DIM=1920
MAX_PIXELS=2_200_000
TOTAL_PIXELS=12_000_000
KEYS=('layerShadow','layerOutline','layerGloss')

@dataclass(frozen=True)
class Layer:
    path: object
    srcw: int
    srch: int
    x: int
    y: int
    width: int
    height: int

def _fits(w,h):
    return 1<=w<=MAX_DIM and 1<=h<=MAX_DIM and w*h<=MAX_PIXELS

def _integer(v):
    n=round(v)
    if abs(n-v)>1e-6:raise ValueError(UNSUPPORTED)
    return n

def plans(project, region, read_asset, excluded, export_format, output_dimensions):
    fps=project['fps']; w,h=project['width'],project['height']; result={};pixels=0
    muted={t['id'] for t in project['tracks'] if t['muted']}|set(excluded)
    enabled=[c for c in project['clips'] if c['trackId'] not in muted]
    outgoing={c['transition'].get('fromId') for c in enabled if c.get('transition')}
    adjust_tracks={track for adjust in adjustment_layers.active_all(project) for track in adjustment_layers.targets(adjust)}
    for c in enabled:
        if not any(layer_shadow.active(c,key) for key in KEYS):continue
        start=round(c['start']*fps); end=start+round(c['duration']*fps)
        if region is not None and (start>=region[1] or end<=region[0]):continue
        if c['opacity']==0 and not c.get('transformKeys',{}).get('opacity'):continue
        if export_format not in ('mp4','pngSequence'):raise ValueError(FORMAT)
        if (output_dimensions is not None or c['kind']!='image' or c['opacity']!=1
            or c['id'] in outgoing or c['trackId'] in adjust_tracks
            or c.get('maskShape','none')!='none' or c.get('brightness',0)!=0
            or c.get('contrast',1)!=1 or c.get('saturation',1)!=1
            or c.get('blendMode') not in (None,'normal','multiply','screen','overlay')
            or any(c.get(k) for k in ('rotation','cropLeft','cropRight','cropTop','cropBottom','maskCompound',
                                     'trackMatte','lutId','transformKeys','motionKeys','transition','fadeIn','fadeOut'))
            or any(fx.get('enabled') for fx in c.get('effects',[]))
            or any(c.get(k) not in (None,c[axis]) for k,axis in (('endX','x'),('endY','y')))):
            raise ValueError(UNSUPPORTED)
        a,path=read_asset(c['assetId']); srcw,srch=a['width'],a['height']
        if path.suffix.lower()!='.png':raise ValueError(CODEC)
        if not _fits(srcw,srch) or not _fits(w,h):raise ValueError(BUDGET)
        fit=min(w/srcw,h/srch)*c['scale']
        dw,dh=_integer(srcw*fit),_integer(srch*fit)
        x,y=_integer(c['x']*w-dw/2),_integer(c['y']*h-dh/2)
        if not _fits(dw,dh) or (layer_shadow.active(c,'layerOutline') and
          (dw+2*c['layerOutline']['width']>1952 or dh+2*c['layerOutline']['width']>1952
            or (dw+2*c['layerOutline']['width'])*(dh+2*c['layerOutline']['width'])>MAX_PIXELS)):
            raise ValueError(BUDGET)
        pixels+=srcw*srch+dw*dh+w*h
        if pixels>TOTAL_PIXELS:raise ValueError(BUDGET)
        result[c['id']]=Layer(path,srcw,srch,x,y,dw,dh)
    return result

def _gloss(raw,w,h,d):
    rad=d['angle']*math.pi/180;c,s=math.cos(rad),math.sin(rad); span=abs(c)+abs(s)
    mid=d['position']/100;half=d['width']/200; strength=d['opacity']/100
    cols=[c*((x+.5)/w-.5)/span for x in range(w)]
    for y in range(h):
        row=.5+s*((y+.5)/h-.5)/span
        for x,delta in enumerate(cols):
            distance=abs(row+delta-mid)
            j=(y*w+x)*4
            if distance>=half or not raw[j+3]:continue
            t=1-distance/half; a=t*t*(3-2*t)*strength
            for k in range(3):raw[j+k]=int(raw[j+k]+(255-raw[j+k])*a+.5)

def _sweep(src,w,h,r,vertical):
    dst=bytearray(w*h);lines,length,step,stride=(w,h,1,w) if vertical else (h,w,w,1)
    for line in range(lines):
        q=deque(); nxt=0;base=line*step
        for i in range(length):
            while q and q[0]<i-r:q.popleft()
            while nxt<=min(length-1,i+r):
                value=src[base+nxt*stride]
                while q and src[base+q[-1]*stride]<=value:q.pop()
                q.append(nxt);nxt+=1
            dst[base+i*stride]=src[base+q[0]*stride]
    return dst

def _over(fg,fg_alpha,bg,bg_alpha):
    if not fg_alpha:return (*bg,bg_alpha)
    if fg_alpha==255 or not bg_alpha:return (*fg,fg_alpha)
    under=bg_alpha*(255-fg_alpha)
    weight=fg_alpha*255+under
    return (*(int((f*fg_alpha*255+b*under)/weight+.5) for f,b in zip(fg,bg)), (weight+127)//255)

def _rgb(hexcolor):
    return tuple(int(hexcolor[i:i+2],16) for i in (1,3,5))

def _apply(raw, shape_alpha, lw,lh, left,top, w,h, shadow,outline):
    out=bytearray(w*h*4)
    dx,dy,sc,so=(shadow['x'],shadow['y'],_rgb(shadow['color']),shadow['opacity']) if shadow else (0,0,(0,0,0),0)
    r=outline['width'] if outline else 0
    if outline:
        pw,ph=lw+2*r,lh+2*r
        padded=bytearray(pw*ph)
        for y in range(lh):padded[(y+r)*pw+r:(y+r)*pw+r+lw]=shape_alpha[y*lw:(y+1)*lw]
        stroke=_sweep(_sweep(padded,pw,ph,r,False),pw,ph,r,True)
        ink,opacity=_rgb(outline['color']),outline['opacity']
    def source(x,y):
        return shape_alpha[y*lw+x] if 0<=x<lw and 0<=y<lh else 0
    for y in range(max(0,top+min(-r,dy)),min(h,top+lh+max(r,dy))):
        sy=y-top
        for x in range(max(0,left+min(-r,dx)),min(w,left+lw+max(r,dx))):
            sx=x-left
            shade=(source(sx-dx,sy-dy)*so+50)//100 if shadow else 0
            a=source(sx,sy)
            if a:
                j=(sy*lw+sx)*4
                rgba=_over(tuple(raw[j:j+3]),a,sc,shade)
            elif outline and -r<=sx<lw+r and -r<=sy<lh+r:
                stroke_alpha=(stroke[(sy+r)*pw+sx+r]*opacity+50)//100
                rgba=_over(ink,stroke_alpha,sc,shade)
            else:rgba=(*sc,shade)
            if rgba[3]:
                j=(y*w+x)*4;out[j:j+4]=bytes(rgba)
    return out

def bake(executable, layer, clip, w,h,path,*,run=subprocess.run):
    def ff(args,expected,source=None):
        try:
            result=run([executable,'-v','error','-nostdin','-filter_threads','1',*args,
                        '-frames:v','1','-f','rawvideo','-pix_fmt','rgba','pipe:1'],
                       input=source,capture_output=True,check=True,timeout=20)
        except (subprocess.SubprocessError,OSError) as e:
            raise ValueError(CODEC) from e
        if len(result.stdout)!=expected:raise ValueError(CODEC)
        return bytearray(result.stdout)
    sw,sh=layer.srcw,layer.srch; lw,lh=layer.width,layer.height
    raw=ff(['-protocol_whitelist','file','-f','image2','-pattern_type','none','-c:v','png','-threads','1','-i',str(layer.path)],sw*sh*4)
    if layer_shadow.active(clip,'layerGloss'):_gloss(raw,sw,sh,clip['layerGloss'])
    if (sw,sh)!=(lw,lh):
        raw=ff(['-f','rawvideo','-pixel_format','rgba','-video_size',f'{sw}x{sh}','-i','pipe:0',
                '-vf',f'scale={lw}:{lh}:flags=bilinear'],lw*lh*4,raw)
    shadow=clip.get('layerShadow') if layer_shadow.active(clip) else None
    outline=clip.get('layerOutline') if layer_shadow.active(clip,'layerOutline') else None
    path.write_bytes(_apply(raw,raw[3::4],lw,lh,layer.x,layer.y,w,h,shadow,outline))
