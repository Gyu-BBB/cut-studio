"""Compact sampled blur filters using RGB premultiplication to retain source alpha."""
from dataclasses import dataclass
import math

TAPS = 7
MAX_LONG_EDGE = 1024
# Budget is estimated GEQ sample points (each evaluates four planes). Still images
# are processed once; a video uses one stage per affected decoded timeline frame.
MAX_SAMPLES = 2_500_000_000


def active(effect):
    return effect.get('enabled') and (effect.get('type') == 'directionalBlur' and effect.get('length', 0) > 0
                                      or effect.get('type') == 'radialBlur' and effect.get('strength', 0) > 0
                                      or effect.get('type') == 'spinBlur' and effect.get('spinDegrees',0)>0)


def _number(effect, field, lower, upper, default):
    v=effect.get(field)
    if type(v) not in (int,float) or (type(v) is float and not math.isfinite(v)):
        return default
    return max(lower,min(upper,v))


@dataclass(frozen=True)
class BlurPlan:
    filters: list[str]
    samples_per_frame: int


def plan(effect, width, height):
    """A bounded blur on a clip-size intermediate, with original dimensions restored."""
    if not active(effect):return BlurPlan([],0)
    kind=effect['type']
    ratio=min(1, MAX_LONG_EDGE / max(width,height))
    small_w=max(2,round(width*ratio));small_h=max(2,round(height*ratio))
    downsized=small_w!=width or small_h!=height
    fractions=[k/(TAPS-1) for k in range(TAPS)]
    if kind=='directionalBlur':
        angle=math.radians(_number(effect,'angle',0,179,0))
        length=_number(effect,'length',0,72,18)
        dx=math.cos(angle)*length*small_w/width
        dy=math.sin(angle)*length*small_h/height
        positions=[(f'X{dx*(t-.5):+.8f}',f'Y{dy*(t-.5):+.8f}') for t in fractions]
    elif kind=='spinBlur':
        cx=_number(effect,'centerX',0,100,50)/100
        cy=_number(effect,'centerY',0,100,50)/100
        span=math.radians(_number(effect,'spinDegrees',0,90,30))
        x=f'(W*{cx:.8f}-.5)';y=f'(H*{cy:.8f}-.5)'
        positions=[]
        for t in fractions:
            a=(t-.5)*span
            v,u=math.cos(a),math.sin(a)
            positions.append((f'{x}+{v:.10f}*(X-{x})+{u*small_w*height/(small_h*width):.10f}*(Y-{y})',
                              f'{y}-{u*small_h*width/(small_w*height):.10f}*(X-{x})+{v:.10f}*(Y-{y})'))
    else:
        # Pull taps toward the selected center; this creates an outward zoom smear.
        cx=_number(effect,'centerX',0,100,50)/100
        cy=_number(effect,'centerY',0,100,50)/100
        strength=_number(effect,'strength',0,55,20)/100
        positions=[(f'X+((W*{cx:.8f}-.5)-X)*{t*strength:.8f}',
                    f'Y+((H*{cy:.8f}-.5)-Y)*{t*strength:.8f}') for t in fractions]
    # Work on premultiplied planes so fully transparent colored neighbors cannot tint
    # the visible pixels. All four planes use the same kernel.
    chain=['format=gbrap','premultiply=inplace=1:planes=7']
    if downsized:chain.append(f'scale={small_w}:{small_h}:flags=bilinear')
    terms=[]
    for channel,sampler in zip('rgba',('r','g','b','alpha')):
        total='+'.join(f'{sampler}({x},{y})' for x,y in positions)
        terms.append(f"{channel}='floor(({total})/{TAPS}+.5)'")
    chain.append('geq='+':'.join(terms)+':interpolation=bilinear')
    if downsized:chain.append(f'scale={width}:{height}:flags=bilinear')
    chain+=['unpremultiply=inplace=1:planes=7','format=rgba']
    return BlurPlan(chain,TAPS*small_w*small_h)
