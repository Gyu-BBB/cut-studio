"""Read-only adjacent-marker range planner for the current ordinary draft."""
import json
from edit_preflight import _FPS,_MAX_SECONDS,_frame,_id

MAX_BODY=128*1024
ERROR='인접한 두 마커와 현재 타임라인 구간을 확인하세요.'

def need(ok):
    if not ok:raise ValueError(ERROR)

def decode(raw):
    need(type(raw)is bytes and 0<len(raw)<=MAX_BODY)
    def unique(pairs):
        out=dict(pairs);need(len(out)==len(pairs));return out
    try:return json.loads(raw.decode('utf-8','strict'),object_pairs_hook=unique,parse_constant=lambda _: (_ for _ in ()).throw(ValueError(ERROR)))
    except (ValueError,UnicodeError,RecursionError):raise ValueError(ERROR) from None

def plan(req):
    need(type(req)is dict and set(req)=={'projectId','version','fps','markers','clips','range','startId','endId'})
    fps=req['fps'];need(type(req['version'])is int and req['version']==1 and type(fps)is int and fps in _FPS and _id(req['projectId']))
    markers=req['markers'];clips=req['clips'];bounds=req['range']
    need(type(markers)is list and 2<=len(markers)<=100 and type(clips)is list and 1<=len(clips)<=180)
    need(type(bounds)is dict and set(bounds)<= {'in','out'})
    old={}
    for k,v in bounds.items():
        f=_frame(v,fps);need(f is not None);old[k]=f
    pairs=[];seen=set()
    for m in markers:
        need(type(m)is dict and set(m)=={'id','time'} and _id(m['id']) and m['id'] not in seen)
        f=_frame(m['time'],fps);need(f is not None)
        seen.add(m['id']);pairs.append((f,m['id']))
    # Same-frame markers are ambiguous as endpoints, not silently collapsed.
    pairs.sort()
    start_id,end_id=req['startId'],req['endId']
    need(_id(start_id) and _id(end_id) and start_id!=end_id)
    index=next((i for i,(_,aid) in enumerate(pairs) if aid==start_id),None)
    need(index is not None and index+1<len(pairs) and pairs[index+1][1]==end_id)
    start,end=pairs[index][0],pairs[index+1][0]
    need(start<end and sum(f==start for f,_ in pairs)==1 and sum(f==end for f,_ in pairs)==1)
    # Same timeline-end semantics as track_matte.end_time, on native integer grid.
    refs=set();rows=[];seen=set()
    for c in clips:
        need(type(c)is dict and set(c)=={'id','trackId','start','duration','matteTrack'} and _id(c['id']) and c['id'] not in seen and _id(c['trackId']))
        begin,length=_frame(c['start'],fps),_frame(c['duration'],fps)
        need(begin is not None and length is not None and length>0 and begin+length<=fps*_MAX_SECONDS)
        mt=c['matteTrack'];need(mt is None or _id(mt))
        if mt is not None:refs.add(mt)
        seen.add(c['id']);rows.append((c['trackId'],begin+length))
    timeline=max((out for track,out in rows if track not in refs),default=0)
    need(end<=timeline)
    return {'projectId':req['projectId'],'fps':fps,'startId':start_id,'endId':end_id,'startFrame':start,'endFrameExclusive':end,
            'timelineEndFrame':timeline,'changed':old!={'in':start,'out':end}}
