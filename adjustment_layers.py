"""One bounded source-local adjustment recipe routed from higher to lower still-image tracks."""
from __future__ import annotations
import math
import re

INVALID='하위 이미지 트랙 보정 설정이 올바르지 않아요.'
EXCHANGE='활성 하위 트랙 조정은 교환 파일로 보낼 수 없어요. 먼저 끄거나 컷 스튜디오 프로젝트로 저장하세요.'
ID=re.compile(r'[A-Za-z0-9_-]{1,64}')

def unit(v):
    return type(v) in (int,float) and 0<=v<=1 and math.isfinite(v)

def normalize(d, tracks):
    if (type(d) is not dict or set(d)!={'version','ownerId','targetId','enabled','amount','bounds'}
        or type(d['version']) is not int or d['version']!=1 or type(d['enabled']) is not bool
        or type(d['amount']) not in (int,float) or not -.5<=d['amount']<=.5 or not math.isfinite(d['amount'])):
        raise ValueError(INVALID)
    for k in ('ownerId','targetId'):
        if type(d[k]) is not str or not ID.fullmatch(d[k]):raise ValueError(INVALID)
        track=tracks.get(d[k])
        if not track or track.get('type')!='visual' or track.get('role')=='caption':raise ValueError(INVALID)
    b=d['bounds']
    if (d['ownerId']==d['targetId'] or type(b) is not list or len(b)!=4 or not all(unit(v) for v in b)
        or b[2]<.01 or b[3]<.01 or b[0]+b[2]>1.000000001 or b[1]+b[3]>1.000000001):
        raise ValueError(INVALID)
    return {**d,'bounds':b.copy()}

def active(project):
    d=project.get('trackAdjustment')
    if not d or not d['enabled'] or not d['amount']:return None
    tracks=project['tracks'];ids=[t['id'] for t in tracks]
    if d['ownerId'] not in ids or d['targetId'] not in ids:return None
    o,t=ids.index(d['ownerId']),ids.index(d['targetId'])
    return d if o>t and not tracks[o]['muted'] and not tracks[t]['muted'] else None

def supported(asset):
    return asset is not None and all(type(asset.get(k)) is int and 1<=asset[k]<=1920 for k in ('width','height'))

def filters(d):
    x,y,w,h=d['bounds'];factor=1+d['amount']
    inside=f"gte((X+.5)/W,{x:.8f})*lt((X+.5)/W,{x+w:.8f})*gte((Y+.5)/H,{y:.8f})*lt((Y+.5)/H,{y+h:.8f})"
    parts=[]
    for c in ('r','g','b'):
        val=f'{c}(X,Y)'
        parts.append(f"{c}='if({inside},clip(floor({val}*{factor:.8f}+0.5),0,255),{val})'")
    return ['format=gbrap','geq='+':'.join(parts)+":a='alpha(X,Y)':interpolation=nearest",'format=rgba']
