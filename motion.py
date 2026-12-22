"""Bounded normalized position keyframes for Cut Studio's renderer."""
from __future__ import annotations
import math

MAX_KEYS = 16
EASES = {'linear', 'easeIn', 'easeOut', 'smooth', 'hold'}


def _unit(value, default):
    if type(value) not in (float, int) or (type(value) is float and not math.isfinite(value)):
        return default
    return round(min(1.0, max(0.0, value)), 8)


def normalize_motion(value):
    """Sort and deduplicate points. Only validated enums/numbers reach FFmpeg."""
    if not isinstance(value, list):
        return []
    points = {}
    for source in value[:MAX_KEYS]:
        if not isinstance(source, dict):
            continue
        when = _unit(source.get('t'), None)
        if when is None:
            continue
        mode = source.get('ease')
        a = _unit(source.get('curveA'), 0.0)
        b = _unit(source.get('curveB'), 1.0)
        row = {'t':when, 'x':_unit(source.get('x'), .5), 'y':_unit(source.get('y'), .5),
               'ease':mode if isinstance(mode, str) and (mode in EASES or mode=='bezier') else 'linear'}
        if mode=='bezier':
            row['bezier1']=_unit(source.get('bezier1'), .2)
            row['bezier2']=max(row['bezier1'], _unit(source.get('bezier2'), .8))
        if b-a>0.00000002 and (a!=0 or b!=1):
            row.update(curveA=a,curveB=b)
        points[when] = row
    return [points[k] for k in sorted(points)]


def _n(x):
    return f'{x:.12f}'


def _ease(mode, s, p1=.2, p2=.8):
    if mode == 'bezier':
        return 3*p1*s*(1-s)**2+3*p2*s*s*(1-s)+s**3
    if mode == 'easeIn':
        return s*s
    if mode == 'easeOut':
        return s*(2-s)
    if mode == 'smooth':
        return s*s*(3-2*s)
    return s


def _ease_expr(mode, s, p1=.2, p2=.8):
    if mode == 'bezier':
        # Horner form for the cubic with equally spaced time handles.
        return f'(({s})*({_n(3*p1)}+({s})*({_n(3*p2-6*p1)}+({s})*{_n(1+3*p1-3*p2)})))'
    if mode == 'easeIn':
        return f'pow({s},2)'
    if mode == 'easeOut':
        return f'({s}*(2-{s}))'
    if mode == 'smooth':
        return f'(pow({s},2)*(3-2*{s}))'
    return s


def overlay_position(keys, start, duration):
    """Return x,y AVExpr, expected to be passed through quote_graph by the caller."""
    keys = normalize_motion(keys)
    if not keys:
        return '(main_w-overlay_w)/2', '(main_h-overlay_h)/2'
    def axis(prop, main, layer):
        result = _n(keys[-1][prop])
        for left, right in reversed(list(zip(keys,keys[1:]))):
            ta = start + duration*left['t']
            tb = start + duration*right['t']
            origin, delta = left[prop], right[prop]-left[prop]
            mode = left['ease']
            v = _n(origin)
            if mode!='hold' and delta and tb>ta:
                u = f'clip((t-{_n(ta)})/{_n(tb-ta)},0,1)'
                a,b=left.get('curveA',0.0),left.get('curveB',1.0)
                # Cubic easing is normalized after splitting inside an existing segment.
                handles=left.get('bezier1',.2),left.get('bezier2',.8)
                ea,eb=_ease(mode,a,*handles),_ease(mode,b,*handles)
                if eb-ea > 1e-12:
                    p=_ease_expr(mode,f'({_n(a)}+{_n(b-a)}*{u})',*handles)
                    p=f'(({p}-{_n(ea)})/{_n(eb-ea)})'
                else:
                    p=u
                v = f'({_n(origin)}+({_n(delta)})*{p})'
            result = f'if(lt(t,{_n(tb)}),{v},{result})'
        return f'({main}*({result})-{layer}/2)'
    return axis('x','main_w','overlay_w'),axis('y','main_h','overlay_h')
