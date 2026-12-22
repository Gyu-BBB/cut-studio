"""Bounded scale, rotation and opacity keyframes for Cut Studio."""
from __future__ import annotations
import math
from motion import MAX_KEYS, EASES, _n, _ease, _ease_expr

RANGES = {'scale': (.05, 4), 'rotation':(-180,180), 'opacity': (0,1), 'brightness': (-.5,.5), 'saturation': (0,2), 'softFocus': (0,1)}
FALLBACK = {'scale':1, 'rotation':0, 'opacity':1, 'brightness':0, 'saturation':1, 'softFocus':0}
MAX_ANIMATED_PIXELS = 20_000_000


def _clamp(v, lo, hi, default):
    if type(v) not in (int,float) or (type(v) is float and not math.isfinite(v)):
        return default
    return round(max(lo,min(hi,v)),8)


def normalize_transform_keys(values):
    if not isinstance(values,dict):
        return {}
    result={}
    for prop, bounds in RANGES.items():
        source=values.get(prop)
        if not isinstance(source,list):
            continue
        keys={}
        for item in source[:MAX_KEYS]:
            if not isinstance(item,dict):
                continue
            t=_clamp(item.get('t'),0,1,None)
            if t is None:
                continue
            ease=item.get('ease')
            key={'t':t,'v':_clamp(item.get('v'),*bounds,FALLBACK[prop]),
                 'ease':ease if isinstance(ease,str) and ease in EASES else 'linear'}
            a=_clamp(item.get('curveA'),0,1,0)
            b=_clamp(item.get('curveB'),0,1,1)
            if b-a>2e-8 and (a!=0 or b!=1):
                key.update(curveA=a,curveB=b)
            keys[t]=key
        if keys:
            result[prop]=[keys[t] for t in sorted(keys)]
    return result


def _expr(keys, start, duration, time='t'):
    result=_n(keys[-1]['v'])
    for left,right in reversed(list(zip(keys,keys[1:]))):
        ta=start+duration*left['t']
        tb=start+duration*right['t']
        origin,delta=left['v'],right['v']-left['v']
        val=_n(origin)
        mode=left['ease']
        if mode!='hold' and delta and tb>ta:
            u=f'clip(({time}-{_n(ta)})/{_n(tb-ta)},0,1)'
            lo,hi=left.get('curveA',0),left.get('curveB',1)
            elo,ehi=_ease(mode,lo),_ease(mode,hi)
            if ehi-elo>1e-12:
                e=_ease_expr(mode,f'({_n(lo)}+{_n(hi-lo)}*{u})')
                p=f'(({e}-{_n(elo)})/{_n(ehi-elo)})'
            else:
                p=u
            val=f'({_n(origin)}+({_n(delta)})*{p})'
        result=f'if(lt({time}+{_n(max(1e-9,duration*1e-8))},{_n(tb)}),{val},{result})'
    return result


MAX_BRIGHTNESS_PIXEL_FRAMES=750_000_000


def animated_brightness_filter(keys,start,duration):
    """Apply the RGB-only multiplier at timeline PTS, without processing alpha."""
    gain=f'(1+{_expr(keys,start,duration,time="T")})'
    channels=':'.join(f"{p}='clip({p}(X,Y)*{gain},0,255)'" for p in 'rgb')
    return f"format=gbrap,geq={channels}:a='alpha(X,Y)':interpolation=nearest,format=rgba"


def animated_saturation_filter(keys,start,duration):
    """Interpolate RGB saturation about the standard SDR luminance mix."""
    sat=_expr(keys,start,duration,time="T")
    luma='(0.213*r(X,Y)+0.715*g(X,Y)+0.072*b(X,Y))'
    # Explicit clamp: geq RGB planes are 8-bit, so negative output must not wrap.
    channels=':'.join(f"{p}='clip({luma}+({p}(X,Y)-{luma})*({sat}),0,255)'"
                      for p in 'rgb')
    return f"format=gbrap,geq={channels}:a='alpha(X,Y)':interpolation=nearest,format=rgba"


MAX_SOFT_FOCUS_PIXEL_FRAMES=250_000_000


def animated_soft_focus_filter(keys,start,duration):
    """Blend a fixed 4px cross-shaped kernel for RGB, preserving center alpha."""
    amount=_expr(keys,start,duration,time="T")
    neighbors=(('X-4','Y'),('X+4','Y'),('X','Y-4'),('X','Y+4'))
    channels=[]
    for p in 'rgb':
        center=f'{p}(X,Y)'
        taps='+'.join(f'(({p}({x},{y})-{center})*alpha({x},{y})/255)' for x,y in neighbors)
        # Amount 0 is exact identity; center remains at least half the kernel.
        expression=f"st(0,{amount});if(lte(ld(0),0),{center},clip(round({center}+ld(0)*({taps})/8),0,255))"
        channels.append(f"{p}='{expression}'")
    return "format=gbrap,geq="+':'.join(channels)+":a='alpha(X,Y)':interpolation=nearest,format=rgba"


def build_transform_filters(clip,start,duration,base_width,base_height):
    """Return FFmpeg filters for a visual layer immediately before overlay.

    For scale keys, the caller must supply a pre-transform layer at scale 1.
    The layer must already have timeline PTS, and alpha/fades/crop/masks.
    Returned filters always include final opacity, and never include an output label.
    """
    keys=normalize_transform_keys(clip.get('transformKeys'))
    keys.pop('brightness',None)
    keys.pop('saturation',None)
    keys.pop('softFocus',None)
    filters=[]
    cw,ch=base_width,base_height
    if 'scale' in keys:
        size=_expr(keys['scale'],start,duration)
        max_scale=max(k['v'] for k in keys['scale'])
        cw=max(2,2*math.ceil(base_width*max_scale/2))
        ch=max(2,2*math.ceil(base_height*max_scale/2))
        if cw*ch>MAX_ANIMATED_PIXELS:
            raise ValueError('Animated layer is too large; reduce the scale keyframes or output resolution.')
        # The scale filter may initially evaluate early, so retain constant valid fallback.
        # Fixed pad dimensions preserve stable offsets for the parent overlay.
        width=f'max(2,round(iw*{size}/2)*2)'
        height=f'max(2,round(ih*{size}/2)*2)'
        filters += [f"scale=w='{width}':h='{height}':flags=bicubic:eval=frame",
                    f'pad={cw}:{ch}:(ow-iw)/2:(oh-ih)/2:color=black@0:eval=frame']

    if 'rotation' in keys:
        angle=f'PI/180*({_expr(keys["rotation"],start,duration)})'
        a=2*math.ceil(math.hypot(cw,ch)/2)
        if a*a>MAX_ANIMATED_PIXELS:
            raise ValueError('Animated rotation is too large; reduce the scale or output resolution.')
        cw=ch=a
        filters.append(f"rotate='{angle}':ow={a}:oh={a}:fillcolor=black@0")
    elif clip['rotation']:
        angle=f'{math.radians(clip["rotation"]):.12f}'
        if keys:
            ow=2*math.ceil((abs(cw*math.cos(float(angle)))+abs(ch*math.sin(float(angle))))/2)
            oh=2*math.ceil((abs(cw*math.sin(float(angle)))+abs(ch*math.cos(float(angle))))/2)
            if ow*oh>MAX_ANIMATED_PIXELS:
                raise ValueError('Animated layer is too large; reduce the scale or output resolution.')
        else:
            ow,oh=f'ceil(rotw({angle})/2)*2',f'ceil(roth({angle})/2)*2'
        filters.append(f'rotate={angle}:ow={ow}:oh={oh}:fillcolor=black@0')
    if 'opacity' in keys:
        if cw*ch>MAX_ANIMATED_PIXELS:
            raise ValueError('Animated opacity layer is too large; reduce the scale or output resolution.')
        p=_expr(keys['opacity'],start,duration,time='T')
        filters.append(f"geq=r='r(X,Y)':g='g(X,Y)':b='b(X,Y)':a='alpha(X,Y)*clip({p},0,1)':interpolation=nearest")
        filters.append('format=rgba')
    else:
        filters.append(f'colorchannelmixer=aa={clip["opacity"]:.6f}')
    return filters
