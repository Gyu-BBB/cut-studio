"""Bounded picture-only handoff writer; never a Premiere project writer."""
import json
import math

import otio_export
from premiere_cut_import import EXCLUSIONS, MEDIA, SCHEMA, TICKS, _SCAN, media_capacity, parse

SCOPE = 'Premiere UXP 컷 JSON은 전환·효과·변속이 없는 단일 영상 트랙만 지원해요.'


def _frames(seconds, fps):
    value = seconds * fps
    frame = round(value)
    if not math.isfinite(value) or frame < 0 or abs(value - frame) > 1e-6:
        raise ValueError(SCOPE)
    return frame


def export(project, read_asset, probe, packets):
    fps,w,h = (project[k] for k in ('fps','width','height'))
    clips = project['clips']
    tracks = {c['trackId'] for c in clips}
    if (not 1<=len(clips)<=300 or len(tracks)!=1 or any(c['kind']!='video' for c in clips)
            or project.get('trackAdjustment') or project.get('trackColorAdjustment')):
        raise ValueError(SCOPE)
    track = next(t for t in project['tracks'] if t['id'] in tracks)
    if track['type']!='visual' or track.get('muted') or track.get('role')=='caption':
        raise ValueError(SCOPE)
    defaults = {k:v for k,v in otio_export.DEFAULTS.items()
                if k not in ('volume','audioFadeIn','audioFadeOut')}
    plain = otio_export.PLAIN_KEYS | {'volume','audioFadeIn','audioFadeOut','audioFX'}
    if any(c.keys()-plain-defaults.keys() or any(c.get(k,v)!=v for k,v in defaults.items()) for c in clips):
        raise ValueError(SCOPE)
    if len({c['assetId'] for c in clips})>8:
        raise ValueError(SCOPE)
    step=TICKS//fps
    out = dict(schema=SCHEMA,ticksPerSecond=TICKS,ticksPerFrame=step,width=w,height=h,sources=[],cuts=[],exclusions=EXCLUSIONS)
    mapped={}
    if not _SCAN.acquire(blocking=False):
        raise ValueError(MEDIA)
    try:
        for c in sorted(clips,key=lambda c:c['start']):
            aid=c['assetId']
            if aid not in mapped:
                asset,path=read_asset(aid)
                capacity=media_capacity(asset,path,probe,packets,fps,w,h)
                name=asset['name']
                if not name.lower().endswith(('.mp4','.mov')):
                    name+=path.suffix.lower()
                sid=f'src{len(mapped)+1}'
                mapped[aid]=(sid,capacity)
                out['sources'].append(dict(id=sid,name=name))
            sid,capacity=mapped[aid]
            a,b,d=(_frames(c[k],fps) for k in ('start','sourceIn','duration'))
            if b+d>capacity:
                raise ValueError(MEDIA)
            out['cuts'].append(dict(sourceId=sid,start=a*step,end=(a+d)*step,sourceIn=b*step,sourceOut=(b+d)*step))
    finally:
        _SCAN.release()
    serialized=json.dumps(out,ensure_ascii=False,indent=2,allow_nan=False)+'\n'
    parse(serialized)
    return {'manifest':serialized,'cuts':len(out['cuts'])}
