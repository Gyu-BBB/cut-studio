"""Refined clip mattes: smooth coverage is multiplied by existing alpha."""
from math import isfinite

MAX_FEATHER = 120


def feather_amount(value):
    if isinstance(value,bool):
        return 0
    try: amount=float(value)
    except (ValueError, TypeError, OverflowError):return 0
    return min(MAX_FEATHER,max(0,amount)) if isfinite(amount) else 0


def alpha_filter(clip,cx,cy,shape,geometry=None,polygon_shift=None,source_clock=None):
    feather=clip.get('maskFeather',0)
    inverted=clip.get('maskInvert') is True
    prep,dx,dy=geometry or ([],None,None)
    if polygon_shift:
        sx,sy=polygon_shift
        prep=[f'st(8,X+.5-({sx})*W)',f'st(9,Y+.5-({sy})*H)']
    if geometry:
        iw=f'({clip["maskWidth"]/2:.8f}*W*ld(7))';ih=f'({clip["maskHeight"]/2:.8f}*H*ld(7))'
        u,v=f'({dx}/{iw})',f'({dy}/{ih})'
        shape=f'lte(pow({u},2)+pow({v},2),1)' if clip['maskShape']=='ellipse' else f'lte(max(abs({u}),abs({v})),1)'
    if feather<=0:
        coverage=f'(1-{shape})' if inverted else shape
        # Keep the pre-refinement branch byte-identical at default settings.
        alpha=f'alpha(X,Y)*{coverage}'
    else:
        cx=f'({cx})*W';cy=f'({cy})*H'
        if not geometry:
            dx=f'(X+.5-{cx})';dy=f'(Y+.5-{cy})'
            iw=f'({clip["maskWidth"]/2:.8f}*W)';ih=f'({clip["maskHeight"]/2:.8f}*H)'
        kind=clip['maskShape']
        if kind=='rectangle':
            steps=[]
            distance=f'min({iw}-abs({dx}),{ih}-abs({dy}))'
        elif kind=='ellipse':
            # First-order pixel distance to the ellipse contour, stable at the center.
            steps=[f'st(0,{dx}/{iw})',f'st(1,{dy}/{ih})','st(2,hypot(ld(0),ld(1)))']
            distance=f'(1-ld(2))*ld(2)/max(hypot(ld(0)/{iw},ld(1)/{ih}),.000001)'
            distance=f'if(lt(ld(2),.000001),min({iw},{ih}),{distance})'
        else:
            sx,sy=('ld(8)','ld(9)') if polygon_shift else ('X+.5','Y+.5')
            steps=[f'st(0,{sx})',f'st(1,{sy})','st(2,W*W+H*H)','st(3,0)']
            points=clip['maskPath']
            for (x0,y0),(x1,y1) in zip(points,points[1:]+points[:1]):
                ex=f'({x1-x0:.8f}*W)';ey=f'({y1-y0:.8f}*H)'
                px=f'(ld(0)-{x0:.8f}*W)';py=f'(ld(1)-{y0:.8f}*H)'
                steps+= [f'st(4,clip(({px}*{ex}+{py}*{ey})/max({ex}*{ex}+{ey}*{ey},.000001),0,1))',
                         f'st(2,min(ld(2),pow({px}-ld(4)*{ex},2)+pow({py}-ld(4)*{ey},2)))']
                if abs(y1-y0)>=.0000001:
                    cross=f'gte(ld(1),{min(y0,y1):.8f}*H)*lt(ld(1),{max(y0,y1):.8f}*H)*lt(ld(0),{x0:.8f}*W+{py}*({(x1-x0)/(y1-y0):.8f}*W/H))'
                    steps.append(f'st(3,ld(3)+{cross})')
            distance='(2*mod(ld(3),2)-1)*sqrt(ld(2))'
        steps.append(f'st(5,clip(.5+({distance})/{feather:.6f},0,1))')
        smooth='ld(5)*ld(5)*(3-2*ld(5))'
        if inverted:smooth=f'1-({smooth})'
        alpha=';'.join(steps+[f'floor(alpha(X,Y)*({smooth})+.5)'])
    if source_clock is not None:
        prep=[f'st(6,{source_clock})',*prep]
    alpha=";".join([*prep,alpha])
    return f"geq=r='r(X,Y)':g='g(X,Y)':b='b(X,Y)':a='{alpha}':interpolation=nearest"
