"""Independent, bounded audio crossfades for two clips on one audio track."""
from __future__ import annotations

import re

CURVES={'gain':'tri','power':'qsin'}
ID=re.compile(r'^[A-Za-z0-9_-]{1,64}$')
RATE=48_000
EPS=.0001


def normalize(value):
    if not isinstance(value,dict):
        return None
    old, kind, duration=(value.get(k) for k in ('fromId','kind','duration'))
    if not isinstance(old,str) or not ID.fullmatch(old) or not isinstance(kind,str) or kind not in CURVES:
        return None
    if type(duration) not in (int,float) or not .016<=duration<=120:
        return None
    return {'fromId':old,'kind':kind,'duration':round(duration,8)}


def intervals(clips):
    """Map clip id to tuples of (fade-in?, local start sample, count, curve)."""
    by_id={c['id']:c for c in clips}
    result={}
    for c in clips:
        event=normalize(c.get('audioCrossfade'))
        if not event or c['kind']!='audio':
            continue
        old=by_id.get(event['fromId'])
        if not old or old['kind']!='audio' or c['trackId']!=old['trackId']:
            continue
        edge=c['start']
        end=old['start']+old['duration']
        duration=end-edge
        if (edge<=old['start']+EPS or end>=edge+c['duration']-EPS or not .016<=duration<=120+EPS
                or abs(event['duration']-duration)>EPS):
            continue
        if any(q['id'] not in (c['id'],old['id']) and q['trackId']==c['trackId'] and
               q['start']<end-EPS and q['start']+q['duration']>edge+EPS for q in clips):
            continue
        curve=CURVES[event['kind']]
        at=round(edge*RATE)
        old_start=round(old['start']*RATE)
        length=round(end*RATE)-at
        if length<1:
            continue
        result.setdefault(c['id'],[]).append(('in',0,length,curve))
        result.setdefault(old['id'],[]).append(('out',at-old_start,length,curve))
    return result


def filter_suffix(fades):
    """Append after resampling to 48kHz, before track delay, volume, and mix."""
    return ''.join(f',afade=t={kind}:start_sample={start}:nb_samples={length}:curve={curve}'
                   for kind,start,length,curve in fades)

