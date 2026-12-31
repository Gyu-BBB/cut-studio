"""Volume keyframes: the optional clip field ``volumeKeys`` and its export filter.

The rows are ``{t, v, ease}`` like the transform keys, with ``t`` from 0 to 1 over the clip and
``v`` as the clip volume (0 to 2).  Keys replace the clip volume while they exist.
"""
from __future__ import annotations
import math
from motion import EASES,MAX_KEYS
from transform_keys import _expr

LOW,HIGH=0,2
INVALID='볼륨 키프레임이 올바르지 않아요.'
UNSUPPORTED='볼륨 키프레임은 역재생, 정지 화면, 곡선 속도 클립의 소리와 함께 내보낼 수 없어요. 볼륨 키를 지우거나 속도 설정을 해제하세요.'
# The volume filter evaluates once per audio frame; short frames keep fades smooth and jumps exact to 3 ms.
SAMPLES=128


def _number(value,low,high):
    if type(value) not in (int,float) or not math.isfinite(value) or not low<=value<=high:raise ValueError(INVALID)
    return round(value,8)


def normalize(value,clip=None,context=None):
    """Strict and lossless: a valid list comes back unchanged, an empty one is left out."""
    if type(value) is not list or len(value)>MAX_KEYS:raise ValueError(INVALID)
    if clip is not None and clip['kind'] not in ('audio','video'):return None
    rows=[];last=-1
    for source in value:
        if type(source) is not dict or not {'t','v'}<=set(source)<={'t','v','ease','curveA','curveB'}:raise ValueError(INVALID)
        ease=source.get('ease','linear')
        if type(ease) is not str or ease not in EASES:raise ValueError(INVALID)
        row={'t':_number(source['t'],0,1),'v':_number(source['v'],LOW,HIGH),'ease':ease}
        if row['t']<=last:raise ValueError(INVALID)
        last=row['t']
        if 'curveA' in source or 'curveB' in source:
            first,second=_number(source.get('curveA',0),0,1),_number(source.get('curveB',1),0,1)
            if first>=second:raise ValueError(INVALID)
            row.update(curveA=first,curveB=second)
        rows.append(row)
    return rows or None


def volume_filter(keys,duration):
    """Clip-local gain curve; the clip sound starts at zero where feature filters are applied."""
    return [f'asetnsamples=n={SAMPLES}:p=0',f"volume=volume='{_expr(keys,0,duration)}':eval=frame"]


def prepare(project,options=None):
    """Let the keys replace the constant clip volume that the renderer multiplies in."""
    if not any(clip.get('volumeKeys') for clip in project['clips']):return project
    clips=[]
    for clip in project['clips']:
        if clip.get('volumeKeys') and not clip.get('audioDetached'):
            if clip.get('reverseVideo') or clip.get('speedCurve') or clip.get('freezeAt') is not None:raise ValueError(UNSUPPORTED)
            clip={**clip,'volume':1}
        clips.append(clip)
    return {**project,'clips':clips}


def register(registry):
    registry.clip_field('volumeKeys',normalize)
    registry.prepare(prepare)
    registry.clip_audio(lambda clip:volume_filter(clip['volumeKeys'],clip['duration']) if clip.get('volumeKeys') else None)
    registry.in_use(lambda project:'볼륨 키프레임' if any(clip.get('volumeKeys') for clip in project['clips']) else None)
