"""Bounded same-track overlap transitions for the Cut Studio renderer."""
from __future__ import annotations
import math
import re

DIRECTIONS={'Left':(-1,0),'Right':(1,0),'Up':(0,1),'Down':(0,-1)}
SPATIAL={kind+direction for kind in ('push','slide') for direction in DIRECTIONS}
KINDS={'wipeLeft','wipeRight','wipeUp','wipeDown','dipBlack','dipWhite','matchMove','dissolve'} | SPATIAL
_VISUAL={'video','image'}
_ID=re.compile(r'^[A-Za-z0-9_-]{1,64}$')
_EPS=0.0001
_MAX_DURATION=8


def normalize_transition(source):
    if not isinstance(source,dict):
        return None
    kind,from_id,dur=source.get('kind'),source.get('fromId'),source.get('duration')
    if not isinstance(kind,str) or kind not in KINDS or not isinstance(from_id,str) or not _ID.fullmatch(from_id):
        return None
    if type(dur) not in (int,float) or not .016<=dur<=_MAX_DURATION or not math.isfinite(dur):
        return None
    result={'kind':kind,'fromId':from_id,'duration':round(dur,8)}
    if kind=='matchMove':
        dx,dy=(source.get(k) for k in ('dx','dy'))
        if not .25<=dur<=2 or any(type(v) not in (int,float) or not -.15<=v<=.15 for v in (dx,dy)) or not (dx or dy):
            return None
        result.update(dx=round(dx,8),dy=round(dy,8))
    if 'overlapDuration' in source:
        overlap=source['overlapDuration']
        if type(overlap) not in (int,float) or not math.isfinite(overlap) or not dur<=overlap<=_MAX_DURATION:
            return None
        result['overlapDuration']=round(overlap,8)
    return result


def active_transition(clip, enabled):
    """Validate before use; reject moved source, wrong order, stale duration or triple overlap."""
    transition=normalize_transition(clip.get('transition'))
    if clip.get('kind') not in _VISUAL or not transition:
        return None
    from_idx=next((i for i,old in enumerate(enabled) if old.get('id')==transition['fromId']),None)
    into_idx=next((i for i,new in enumerate(enabled) if new.get('id')==clip['id']),None)
    if from_idx is None or into_idx is None or from_idx>=into_idx:
        return None
    old=enabled[from_idx]
    if old['kind'] not in _VISUAL or old['trackId']!=clip['trackId'] or old.get('opacity',1)<=0 and not old.get('transformKeys',{}).get('opacity'):
        return None
    start=clip['start']
    end=old['start']+old['duration']
    if old['start']>=start-_EPS or end<=start or end>start+clip['duration']+_EPS or abs(end-start-transition.get('overlapDuration',transition['duration']))>_EPS:
        return None
    if any(other['trackId']==clip['trackId'] and other['id'] not in (clip['id'],old['id'])
           and other['start']<end-_EPS and other['start']+other['duration']>start+_EPS for other in enabled):
        return None
    return transition


def wrap_transition(visual, overlay_line, index, transition, start, transparent=False):
    """Return filtered graph parts and output label. Old/new composites keep the original center geometry."""
    assert overlay_line.startswith(f'[{visual}]') and overlay_line.endswith(f'[v{index}]')
    dur=transition['duration']
    end=start+dur
    kind=transition['kind']
    planes='gbrap' if transparent else 'gbrp'
    on=f'gte(t,{start:.12f})*lt(t,{end:.12f})'
    before=after=''
    if transparent and not kind.startswith('wipe'):
        # Mix colour in proportion to coverage; otherwise the hidden colour of clear pixels shows.
        before=f",premultiply=inplace=1:enable='{on}'";after=f",unpremultiply=inplace=1:enable='{on}'"
    progress=f'clip((T-{start:.12f})/{dur:.12f},0,1)'
    if kind.startswith('wipe'):
        pos={'wipeLeft':'(X+.5)/W','wipeRight':'(W-X-.5)/W',
             'wipeUp':'(H-Y-.5)/H','wipeDown':'(Y+.5)/H'}[kind]
        expr=f'if(lt({pos},{progress}),A,B)'
    elif kind=='dissolve':
        expr=f'A*{progress}+B*(1-{progress})'
    else:
        solid=0 if kind=='dipBlack' else 255
        dip=lambda value:f'if(lt(T,{start+dur/2:.12f}),B*(1-2*{progress})+{value}*2*{progress},A*(2*{progress}-1)+{value}*(2-2*{progress}))'
        expr=dip(solid)
    source=f'trin{index}'
    current=f'trcur{index}'
    old_branch=f'trold{index}'
    output=f'trout{index}'
    normal=overlay_line.replace(f'[{visual}]',f'[{source}]',1)
    mix=f"all_expr='{expr}'"
    # A dip covers the whole frame, so its alpha plane goes to opaque whatever the colour.
    if transparent and kind.startswith('dip'):mix=':'.join(f"c{n}_expr='{expr if n<3 else dip(255)}'" for n in range(4))
    return [f'[{visual}]split=2[{source}][{old_branch}]',
            normal,
            f'[v{index}]format={planes}{before}[{current}]',
            f'[{old_branch}]format={planes}{before}[{old_branch}rgb]',
            f"[{current}][{old_branch}rgb]blend={mix}:enable='{on}'{after}[{output}]"
            ], output

def has_lower_visual(clip, transition, enabled, track_order):
    order=track_order[clip['trackId']]
    start=clip['start']
    end=start+transition['duration']
    return any(c['kind']!='audio' and track_order[c['trackId']]<order
               and (c.get('opacity',1)>0 or c.get('transformKeys',{}).get('opacity'))
               and c['start']<end-_EPS and c['start']+c['duration']>start+_EPS for c in enabled)


def wrap_spatial_transition(visual, index, clip, transition, x, y, layer=False):
    """Move only the two isolated-scene layers. Do not use on a visible lower layer.

    ``layer`` keeps the uncovered area transparent, for a scene on its own track layer."""
    blank='colorchannelmixer=aa=0' if layer else 'drawbox=x=0:y=0:w=iw:h=ih:color=black:t=fill'
    straight=':alpha=straight' if layer else ''
    start=clip['start']
    dur=transition['duration']
    end=start+dur
    kind=transition['kind']
    push=kind.startswith('push')
    nx,ny=DIRECTIONS[kind[4 if push else 5:]]
    on=f'gte(t,{start:.12f})*lt(t,{end:.12f})'
    u=f'clip((t-{start:.12f})/{dur:.12f},0,1)'
    def shift(axis, units, sign, phase):
        dim='main_w' if axis=='x' else 'main_h'
        return f'round({sign}*if({on},{units}*{dim}*({phase}),0))' if units else '0'
    pieces=[]
    backdrop=visual
    if push:
        backdrop=f'trpush{index}'
        sx=shift('x',nx,-1,u)
        sy=shift('y',ny,-1,u)
        pieces.extend([
            f'[{visual}]split=2[trpushbg{index}][trpushold{index}]',
            f'[trpushbg{index}]{blank}[trblank{index}]',
            f"[trblank{index}][trpushold{index}]overlay=x='{sx}':y='{sy}':eof_action=pass:repeatlast=0:format=auto{straight}[{backdrop}]",
        ])
    sx=shift('x',nx,1,f'1-{u}')
    sy=shift('y',ny,1,f'1-{u}')
    stop=start+clip['duration']
    output=f'v{index}'
    pieces.append(f"[{backdrop}][clip{index}]overlay=x='({x})+{sx}':y='({y})+{sy}':enable='gte(t,{start:.6f})*lt(t,{stop:.6f})':eof_action=pass:repeatlast=0:format=auto{straight}[{output}]")
    return pieces,output


MATCH='matchMove'
MATCH_WARN='모션 연결은 화면 비율이 같은 불투명 JPEG·H.264 MP4 두 클립의 깨끗한 겹침에만 사용할 수 있어요. 왜곡이 보이면 일반 디졸브를 사용하세요.'
MATCH_MAX_PIXELS=75_000_000
MATCH_BUDGET='모션 연결 전환의 계산량이 너무 커요. 전환 길이·개수 또는 프로젝트 해상도를 줄이세요.'
MATCH_OUTPUT='모션 연결 전환은 불투명 합성 출력만 지원해요.'


def motion_match_supported(clip,old,assets,w,h):
    """Only clean opaque clips filling the stage: preview and RGB export are the same scene pair."""
    defaults={'x':.5,'y':.5,'scale':1,'rotation':0,'opacity':1,'brightness':0,'saturation':1,'contrast':1,
              'maskShape':'none','ratePercent':100,'freezeAt':None,'endX':None,'endY':None}
    blocked=('effects','lutId','motionKeys','transformKeys','maskKeys','maskSimilarity','maskFrameEdits',
              'maskCompound','trackMatte','blendMode','stabilization','reverseVideo','speedCurve',
              'cropLeft','cropRight','cropTop','cropBottom','fadeIn','fadeOut')
    for c in (clip,old):
        if not c:return False
        a=assets.get(c.get('assetId'),{})
        name=a.get('name','').lower()
        plain=(c['kind']=='image' and name.endswith(('.jpg','.jpeg'))
               or c['kind']=='video' and name.endswith('.mp4') and not a.get('previewUrl'))
        if not plain or not a.get('width') or a['width']*h!=a.get('height',0)*w:return False
        if any(c.get(k,v)!=v for k,v in defaults.items()) or any(c.get(k) for k in blocked):return False
    return not old.get('transition')


def wrap_motion_match(visual,overlay_line,index,transition,start,layer=False):
    # A track layer keeps its alpha plane; the programme picture is opaque.
    planes,keep=('gbrap',":a='alpha(X,Y)'") if layer else ('gbrp','')
    n=index; d=transition['duration']
    window=f'gte(t,{start-1e-8:.12f})*lt(t,{start+d-1e-8:.12f})'
    def warp(src,new,period):
        p=f'clip((T-{start:.12f})/{d:.12f},0,1)'
        # Sample with edge extension so a fractional shift never exposes black gutters.
        dx=f'round({transition["dx"]:.8f}*W*{period(p)})'
        dy=f'round({transition["dy"]:.8f}*H*{period(p)})'
        x=f'clip(X-({dx}),0,W-1)';y=f'clip(Y-({dy}),0,H-1)'
        channels=':'.join(f"{c}='{c}({x},{y})'" for c in 'rgb')
        return f"[{src}]format={planes},geq={channels}{keep}:interpolation=nearest:enable='{window}'[{new}]"
    norm=overlay_line.replace(f'[{visual}]',f'[mmin{n}]',1)
    blend=f'clip((T-{start:.12f})/{d:.12f},0,1)'
    return [f'[{visual}]split=2[mmin{n}][mmold{n}]',norm,
            warp(f'v{n}',f'mmnewshift{n}',lambda p:f'({p}-1)'),
            warp(f'mmold{n}',f'mmoldshift{n}',lambda p:p),
            f"[mmnewshift{n}][mmoldshift{n}]blend=all_expr='A*{blend}+B*(1-{blend})':enable='{window}'[mmout{n}]"],f'mmout{n}'
