"""Bounded, non-executable brush stroke documents stored on native image clips."""
import base64
import binascii
import math
import re

MAX_STROKES=100
MAX_POINTS=10_000
MAX_STROKE_POINTS=2_000
INVALID='브러시 획 데이터가 지원 범위를 벗어났어요.'
COLOR=re.compile(r'#[0-9a-fA-F]{6}')

def _inside(x, lo, hi):
    return type(x) in (int,float) and lo<=x<=hi and math.isfinite(x)

def normalize(doc, asset):
    if (type(doc) is not dict or set(doc)!={'version','width','height','strokes'}
        or type(doc['version']) is not int or doc['version']!=1
        or asset is None or asset.get('type')!='image'):
        raise ValueError(INVALID)
    w,h=doc['width'],doc['height']
    if (type(w) is not int or type(h) is not int or not 1<=w<=1920 or not 1<=h<=1920
        or (w,h)!=(asset.get('width'),asset.get('height'))):
        raise ValueError(INVALID)
    source=doc['strokes']
    if type(source) is not list or len(source)>MAX_STROKES:
        raise ValueError(INVALID)
    total=tip_bytes=0; strokes=[]
    for stroke in source:
        if (type(stroke) is not dict or set(stroke) not in ({'erase','width','color','points'},{'erase','width','color','points','tip'})
            or type(stroke['erase']) is not bool or not _inside(stroke['width'],.5,180)
            or type(stroke['color']) is not str or not COLOR.fullmatch(stroke['color'])):
            raise ValueError(INVALID)
        tip=stroke.get('tip')
        if 'tip' in stroke:
            if type(tip) is not dict:raise ValueError(INVALID)
            fields={'curve','hardness','texture','spacing'}
            if 'bitmap' in tip:fields.add('bitmap')
            if tip.get('curve')=='custom':fields.add('curvePoints')
            if (set(tip)!=fields or tip['curve'] not in ('soft','linear','firm','custom') or not _inside(tip['hardness'],0,1)
                    or tip['texture'] not in ('smooth','grain') or not _inside(tip['spacing'],.05,1)):
                raise ValueError(INVALID)
            if tip['curve']=='custom':
                pts=tip['curvePoints']
                if (type(pts) is not list or len(pts)!=3 or any(type(v) is not int or not 0<=v<=100 for v in pts)
                        or pts!=sorted(pts)):
                    raise ValueError(INVALID)
        bitmap=tip.get('bitmap') if tip else None
        if tip and 'bitmap' in tip:
            if (type(bitmap) is not dict or set(bitmap)!={'width','height','alpha'} or
                any(type(bitmap[k]) is not int or not 1<=bitmap[k]<=128 for k in ('width','height')) or not isinstance(bitmap['alpha'],str)):
                raise ValueError(INVALID)
            n=bitmap['width']*bitmap['height'];encoded=bitmap['alpha']
            tip_bytes+=len(encoded)
            if len(encoded)!=4*((n+2)//3) or tip_bytes>256_000:raise ValueError(INVALID)
            try:mask=base64.b64decode(encoded,validate=True)
            except (ValueError,binascii.Error):raise ValueError(INVALID) from None
            if len(mask)!=n or base64.b64encode(mask).decode('ascii')!=encoded:raise ValueError(INVALID)
        pts=stroke['points']
        if type(pts) is not list or not 1<=len(pts)<=MAX_STROKE_POINTS:
            raise ValueError(INVALID)
        total+=len(pts)
        if total>MAX_POINTS or any(type(pt) is not list or len(pt)!=(3 if tip else 2) or
                not _inside(pt[0],0,w) or not _inside(pt[1],0,h) or (tip and not _inside(pt[2],.01,1)) for pt in pts):
            raise ValueError(INVALID)
        result={'erase':stroke['erase'],'width':stroke['width'],'color':stroke['color'],'points':[p.copy() for p in pts]}
        if tip:
            result['tip']=tip.copy()
            if tip['curve']=='custom':result['tip']['curvePoints']=tip['curvePoints'].copy()
        strokes.append(result)
    return {'version':1,'width':w,'height':h,'strokes':strokes}
