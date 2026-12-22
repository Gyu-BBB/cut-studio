"""Bounded same-track overlap transitions for the Cut Studio renderer."""
from __future__ import annotations
import math
import re

DIRECTIONS={'Left':(-1,0),'Right':(1,0),'Up':(0,1),'Down':(0,-1)}
SPATIAL={kind+direction for kind in ('push','slide') for direction in DIRECTIONS}
KINDS={'wipeLeft','wipeRight','wipeUp','wipeDown','dipBlack','dipWhite'} | SPATIAL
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
    if transparent and not kind.startswith('wipe'):
        raise ValueError('투명 MOV에서는 검정·흰색으로 전환할 수 없어요. 와이프 또는 페이드로 바꾸거나 불투명 형식으로 내보내세요.')
    planes='gbrap' if transparent else 'gbrp'
    progress=f'clip((T-{start:.12f})/{dur:.12f},0,1)'
    if kind.startswith('wipe'):
        pos={'wipeLeft':'(X+.5)/W','wipeRight':'(W-X-.5)/W',
             'wipeUp':'(H-Y-.5)/H','wipeDown':'(Y+.5)/H'}[kind]
        expr=f'if(lt({pos},{progress}),A,B)'
    else:
        solid=0 if kind=='dipBlack' else 255
        expr=f'if(lt(T,{start+dur/2:.12f}),B*(1-2*{progress})+{solid}*2*{progress},A*(2*{progress}-1)+{solid}*(2-2*{progress}))'
    source=f'trin{index}'
    current=f'trcur{index}'
    old_branch=f'trold{index}'
    output=f'trout{index}'
    normal=overlay_line.replace(f'[{visual}]',f'[{source}]',1)
    return [f'[{visual}]split=2[{source}][{old_branch}]',
            normal,
            f'[v{index}]format={planes}[{current}]',
            f'[{old_branch}]format={planes}[{old_branch}rgb]',
            f'[{current}][{old_branch}rgb]blend=all_expr=\'{expr}\':enable=\'gte(t,{start:.12f})*lt(t,{end:.12f})\'[{output}]'
            ], output

def has_lower_visual(clip, transition, enabled, track_order):
    order=track_order[clip['trackId']]
    start=clip['start']
    end=start+transition['duration']
    return any(c['kind']!='audio' and track_order[c['trackId']]<order
               and (c.get('opacity',1)>0 or c.get('transformKeys',{}).get('opacity'))
               and c['start']<end-_EPS and c['start']+c['duration']>start+_EPS for c in enabled)


def wrap_spatial_transition(visual, index, clip, transition, x, y):
    """Move only the two isolated-scene layers. Do not use on a visible lower layer."""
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
            f'[trpushbg{index}]drawbox=x=0:y=0:w=iw:h=ih:color=black:t=fill[trblank{index}]',
            f"[trblank{index}][trpushold{index}]overlay=x='{sx}':y='{sy}':eof_action=pass:repeatlast=0:format=auto[{backdrop}]",
        ])
    sx=shift('x',nx,1,f'1-{u}')
    sy=shift('y',ny,1,f'1-{u}')
    stop=start+clip['duration']
    output=f'v{index}'
    pieces.append(f"[{backdrop}][clip{index}]overlay=x='({x})+{sx}':y='({y})+{sy}':enable='gte(t,{start:.6f})*lt(t,{stop:.6f})':eof_action=pass:repeatlast=0:format=auto[{output}]")
    return pieces,output
