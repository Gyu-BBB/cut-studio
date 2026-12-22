"""Bounded normalized position keyframes for Cut Studio's renderer."""
from __future__ import annotations
import math

MAX_KEYS = 16
EASES = {'linear', 'easeIn', 'easeOut', 'smooth', 'hold'}
TIME1, TIME2 = 1/3, 2/3
EPS = 1e-8
BISECTIONS = 30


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
            x1=_unit(source.get('bezierTime1'), TIME1)
            x2=max(x1,_unit(source.get('bezierTime2'),TIME2))
            if abs(x1-TIME1)>EPS or abs(x2-TIME2)>EPS:
                row.update(bezierTime1=x1,bezierTime2=x2)
        if b-a>0.00000002 and (a!=0 or b!=1):
            row.update(curveA=a,curveB=b)
        points[when] = row
    return [points[k] for k in sorted(points)]


def _n(x):
    return f'{x:.12f}'


def _cubic(t, first, second):
    return t*(3*first+t*(3*second-6*first+t*(1+3*first-3*second)))


def _ease(mode, s, p1=.2, p2=.8, x1=TIME1, x2=TIME2):
    if mode == 'bezier':
        if s<=0 or s>=1:
            return min(1,max(0,s))
        if abs(x1-TIME1)>EPS or abs(x2-TIME2)>EPS:
            lo,hi=0,1
            for _ in range(BISECTIONS):
                mid=(lo+hi)/2
                if _cubic(mid,x1,x2)<s:
                    lo=mid
                else:
                    hi=mid
            s=(lo+hi)/2
        return _cubic(s,p1,p2)
    if mode == 'easeIn':
        return s*s
    if mode == 'easeOut':
        return s*(2-s)
    if mode == 'smooth':
        return s*s*(3-2*s)
    return s


def _cubic_expr(t, first, second):
    return f'(({t})*({_n(3*first)}+({t})*({_n(3*second-6*first)}+({t})*{_n(1+3*first-3*second)})))'


def _ease_expr(mode, s, p1=.2, p2=.8, x1=TIME1, x2=TIME2):
    if mode == 'bezier':
        if abs(x1-TIME1)<=EPS and abs(x2-TIME2)<=EPS:
            return _cubic_expr(s,p1,p2)
        # AVExpr registers are private to each parsed x/y expression. All
        # inputs are normalized numbers; the fixed iteration cap is not data.
        x_mid=_cubic_expr('ld(3)',x1,x2)
        y_end=_cubic_expr('(ld(1)+ld(2))/2',p1,p2)
        return (f'(st(0,{s});if(lte(ld(0),0),0,if(gte(ld(0),1),1,'
                f'st(1,0);st(2,1);st(4,0);while(lt(ld(4),{BISECTIONS}),'
                f'st(3,(ld(1)+ld(2))/2);if(lt({x_mid},ld(0)),st(1,ld(3)),st(2,ld(3)));'
                f'st(4,ld(4)+1));{y_end})))')
    if mode == 'easeIn':
        return f'pow({s},2)'
    if mode == 'easeOut':
        return f'({s}*(2-{s}))'
    if mode == 'smooth':
        return f'(pow({s},2)*(3-2*{s}))'
    return s


def linear_endpoint_motion(keys):
    return (len(keys)==2 and keys[0]['t']==0 and keys[1]['t']==1
            and all(k['ease']=='linear' for k in keys))


def overlay_position(keys, start, duration, *, stabilize_linear=False):
    """Return x,y AVExpr, expected to be passed through quote_graph by the caller."""
    keys = normalize_motion(keys)
    if not keys:
        return '(main_w-overlay_w)/2', '(main_h-overlay_h)/2'
    linear_endpoints=stabilize_linear and linear_endpoint_motion(keys)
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
                handles=(left.get('bezier1',.2),left.get('bezier2',.8),
                         left.get('bezierTime1',TIME1),left.get('bezierTime2',TIME2))
                ea,eb=_ease(mode,a,*handles),_ease(mode,b,*handles)
                if eb-ea > 1e-12:
                    p=_ease_expr(mode,f'({_n(a)}+{_n(b-a)}*{u})',*handles)
                    p=f'(({p}-{_n(ea)})/{_n(eb-ea)})'
                else:
                    p=u
                v = f'({_n(origin)}+({_n(delta)})*{p})'
            result = f'if(lt(t,{_n(tb)}),{v},{result})'
        offset=f'({main}*({result})-{layer}/2)'
        # An exact integer must not fall to the preceding pixel after a line
        # is reparameterized by a split. Native keys round at 1e-8; round
        # endpoint-line overlays only at a subpixel scale before FFmpeg's
        # integer coordinate truncation. Nonlinear/longer curves are unchanged.
        return f'(round({offset}*10000)/10000)' if linear_endpoints else offset
    return axis('x','main_w','overlay_w'),axis('y','main_h','overlay_h')


def split_linear_endpoints(rows, fraction):
    """Mirror the native motion editor split for exactly two linear endpoint keys."""
    keys=normalize_motion(rows)
    if (len(keys)!=2 or rows!=keys or [k['t'] for k in keys]!=[0,1]
        or any(set(k)!={'t','x','y','ease'} or k['ease']!='linear' for k in keys)
        or any(type(rows[i][axis]) not in (int,float) for i in range(2) for axis in ('t','x','y'))
        or not 0<fraction<1):
        return None
    start,end=keys
    at={axis:start[axis]+(end[axis]-start[axis])*fraction for axis in ('x','y')}
    left=normalize_motion([start|{'curveA':0,'curveB':fraction},{'t':1,**at,'ease':'linear'}])
    right=normalize_motion([{'t':0,**at,'ease':'linear','curveA':fraction,'curveB':1},end])
    return left,right
