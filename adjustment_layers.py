"""One bounded source-local adjustment recipe for selected lower still-image groups."""
from __future__ import annotations
import math
import re

INVALID='하위 이미지 트랙 보정 설정이 올바르지 않아요.'
EXCHANGE='활성 하위 트랙 조정은 교환 파일로 보낼 수 없어요. 먼저 끄거나 컷 스튜디오 프로젝트로 저장하세요.'
ID=re.compile(r'[A-Za-z0-9_-]{1,64}')

def unit(v):
    return type(v) in (int,float) and 0<=v<=1 and math.isfinite(v)

def normalize(d, tracks):
    if (type(d) is not dict or type(d.get('version')) is not int or d['version'] not in (1,2)
        or set(d)!={'version','ownerId','enabled','amount','bounds', 'targetId' if d['version']==1 else 'targetIds'}
        or type(d['enabled']) is not bool
        or type(d['amount']) not in (int,float) or not -.5<=d['amount']<=.5 or not math.isfinite(d['amount'])):
        raise ValueError(INVALID)
    ids=targets(d)
    if type(ids) is not list or not 1<=len(ids)<=8:raise ValueError(INVALID)
    for track_id in [d['ownerId'],*ids]:
        if type(track_id) is not str or not ID.fullmatch(track_id):raise ValueError(INVALID)
        track=tracks.get(track_id)
        if not track or track.get('type')!='visual' or track.get('role')=='caption':raise ValueError(INVALID)
    if len(set(ids))!=len(ids) or d['ownerId'] in ids:raise ValueError(INVALID)
    b=d['bounds']
    if (type(b) is not list or len(b)!=4 or not all(unit(v) for v in b)
        or b[2]<.01 or b[3]<.01 or b[0]+b[2]>1.000000001 or b[1]+b[3]>1.000000001):
        raise ValueError(INVALID)
    return {**d,'bounds':b.copy(),**({'targetIds':ids.copy()} if d['version']==2 else {})}

def targets(d):
    return [d['targetId']] if d['version']==1 else d['targetIds']

def active(project):
    d=project.get('trackAdjustment')
    if not d or not d['enabled'] or not d['amount']:return None
    tracks=project['tracks'];ids=[t['id'] for t in tracks]
    if d['ownerId'] not in ids:return None
    o=ids.index(d['ownerId'])
    if tracks[o]['muted']:return None
    allowed=[track['id'] for track in tracks[:o] if not track['muted'] and track['id'] in targets(d)]
    if not allowed:return None
    return d if d['version']==1 else {**d,'targetIds':allowed}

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
