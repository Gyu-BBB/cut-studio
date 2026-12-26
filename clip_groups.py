"""Version-2 native persistent clip groups; version-1 and interchange stay separate."""
import math
import hashlib
import json
import re

KEY='clipGroups'
VERSION=2
INVALID='클립 그룹의 멤버, 프레임 또는 링크가 일치하지 않아요.'
UNSUPPORTED='그룹 네이티브 프로젝트는 이 작업에서 지원하지 않아요. 모든 그룹을 해제한 뒤 일반 프로젝트 사본을 만드세요.'
STALE='그룹 프로젝트의 저장본이 변경됐어요. 다시 열어 확인하세요.'
ID=re.compile(r'[A-Za-z0-9_-]{1,64}\Z',re.ASCII)
FIELDS={'clipId','trackId','kind','assetId','offsetFrames','durationFrames','sourceInFrame','avPeerId'}
# Initial v2 lane is deliberately ordinary only. Presence is binding even
# when a legacy normalizer would discard a null/malformed declaration.
ROOT_SPECIAL=frozenset(('trackGroups','trackAdjustment','trackColorAdjustment','nestedTimeline','schema'))
TRACK_SPECIAL=frozenset(('role','psdRaster'))
CLIP_SPECIAL=frozenset(('angleGroup','multicamGroup','trackMatte','adjustmentLayer','transition','audioCrossfade',
                        'linkedSource','stampDocument','fillDocument','regionDocument','brushDocument','vectorDocument'))
FLAT_FORMATS=frozenset(('mp4','hevc','prores422','prores4444Alpha','wavPcm24','pngSequence','tiffSequence'))
RENDER_OPTIONS=frozenset(('exportFormat','encodeAcceleration','outputSize','outputFps','videoBitrateKbps',
                         'audioBitrateKbps','loudnessTarget','loudnessPeak'))



def need(ok):
    if not ok:raise ValueError(INVALID)


def ident(v):
    return type(v)is str and ID.fullmatch(v) is not None


def frame(v,fps):
    need(type(v) in (int,float) and math.isfinite(v))
    n=round(v*fps);need(abs(v*fps-n)<1e-6)
    return n


def raw_scope(project):
    need(type(project)is dict and not ROOT_SPECIAL.intersection(project))
    for key,blocked,cap in (('tracks',TRACK_SPECIAL,16),('clips',CLIP_SPECIAL,180)):
        rows=project.get(key)
        need(type(rows)is list and len(rows)<=cap)
        need(all(type(row)is dict and not blocked.intersection(row) for row in rows))


def authored_safe(raw,normalized):
    # Existing authored fields cannot be silently changed or omitted.
    # Registry asset metadata is refreshed by the ordinary trusted reader;
    # authored asset IDs and order must be identical.
    old,new=raw.get('assets'),normalized.get('assets')
    need(type(old)is list and type(new)is list and all(type(a)is dict and ident(a.get('id')) for a in old+new))
    need([a['id'] for a in old]==[a['id'] for a in new])
    count=0
    def same(a,b,depth=0):
        nonlocal count
        count+=1;need(depth<=18 and count<=150000)
        if type(a)is dict:
            need(type(b)is dict and a.keys()<=b.keys())
            for k,v in a.items():same(v,b[k],depth+1)
        elif type(a)is list:
            need(type(b)is list and len(a)==len(b))
            for x,y in zip(a,b,strict=True):same(x,y,depth+1)
        elif type(a) in (int,float):
            need(type(b) in (int,float) and a==b and (type(a)is int or math.isfinite(a)) and (type(b)is int or math.isfinite(b)))
        else:need(type(a)is type(b) and a==b)
    same({k:v for k,v in raw.items() if k!='assets'},
         {k:v for k,v in normalized.items() if k!='assets'})


def render_project(request):
    need(type(request)is dict and request.get('version')==VERSION)
    fmt=request.get('exportFormat','mp4')
    if type(fmt)is not str or fmt not in FLAT_FORMATS or any(k in request for k in ('measureProgramLoudness','measureTrackLoudness','stemsMasterReference')):
        raise ValueError(UNSUPPORTED)
    return {k:v for k,v in request.items() if k not in RENDER_OPTIONS}


def normalize(raw,clips,tracks,fps,*,raw_clips=None):
    """Validate exact topology, per-member source windows and relative clocks."""
    need(type(raw)is list and 0<=len(raw)<=90 and fps in (24,25,30,50,60))
    c={x['id']:x for x in clips};t={x['id']:x for x in tracks}
    original={x['id']:x for x in raw_clips} if raw_clips is not None else c
    need(len(c)==len(clips) and len(t)==len(tracks))
    by_id=set();used=set();last=''
    for group in raw:
        need(type(group)is dict and set(group)=={'id','members'} and ident(group['id']) and group['id']>last and group['id'] not in by_id)
        last=group['id'];by_id.add(last)
        members=group['members'];need(type(members)is list and 2<=len(members)<=180)
        ids=[]
        for m in members:
            need(type(m)is dict and set(m)==FIELDS and ident(m['clipId']) and m['clipId'] in c and m['clipId'] not in used)
            used.add(m['clipId']);ids.append(m['clipId'])
        need(ids==sorted(ids) and len(set(ids))==len(ids))
        anchor=min(frame(c[i]['start'],fps) for i in ids)
        for m in members:
            clip=c[m['clipId']];track=t.get(clip['trackId'])
            start=frame(clip['start'],fps);length=frame(clip['duration'],fps);source=frame(clip['sourceIn'],fps)
            need(track is not None and track.get('type') in ('audio','visual') and (track['type']=='audio')==(clip['kind']=='audio')
                 and clip['kind'] in ('video','audio','image','text') and not track.get('role') and not track.get('psdRaster')
                 and not clip.get('multicamGroup') and not clip.get('trackMatte') and not clip.get('adjustmentLayer'))
            need(not any(x.get('trackMatte',{}).get('track')==track['id'] for x in clips if type(x.get('trackMatte'))is dict))
            need(0<=start<1800*fps and 1<=length<=1800*fps-start and 0<=source<=1800*fps)
            before=original.get(clip['id'])
            need(type(before)is dict and all(before.get(k)==clip.get(k) for k in ('trackId','kind','assetId','avPeerId'))
                 and all(frame(before.get(k),fps)==frame(clip.get(k),fps) for k in ('start','duration','sourceIn')))
            expected={'clipId':clip['id'],'trackId':clip['trackId'],'kind':clip['kind'],'assetId':clip.get('assetId'),
                      'offsetFrames':start-anchor,'durationFrames':length,'sourceInFrame':source,'avPeerId':clip.get('avPeerId')}
            need(all(type(m[k])is int for k in ('offsetFrames','durationFrames','sourceInFrame')) and m==expected)
            peer=clip.get('avPeerId')
            if peer is not None:
                need(peer in ids and peer in c and c[peer].get('avPeerId')==clip['id'])
                mate=c[peer];video,audio=(clip,mate) if clip['kind']=='video' else (mate,clip)
                need(video['kind']=='video' and audio['kind']=='audio' and video.get('audioDetached') is True
                     and audio.get('audioFromVideo') is True and audio.get('avOriginId')==video['id']
                     and ident(video.get('assetId')) and video.get('assetId')==audio.get('assetId')
                     and all(frame(video[k],fps)==frame(audio[k],fps) for k in ('start','duration','sourceIn')))

            for other in clips:
                if other['id']==clip['id'] or other['trackId']!=clip['trackId']:continue
                a=frame(other['start'],fps);b=a+frame(other['duration'],fps)
                need(not (start<b and a<start+length))
        need(not any(type(x.get(k))is dict and (x['id'] in ids or x[k].get('fromId') in ids)
                     for x in clips for k in ('transition','audioCrossfade')))
        # Refuse malformed inbound native AV references too.
        need(not any(x.get('avPeerId') in ids and (x['id'] not in ids or c[x['avPeerId']].get('avPeerId')!=x['id']) for x in clips))
    need(len(used)<=180)
    return raw

def revision(project):
    """Exact canonical stored snapshot; used only for the opt-in native v2 save."""
    need(type(project)is dict and project.get('version')==VERSION)
    raw=json.dumps(project,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False).encode('utf-8')
    need(len(raw)<=2*1024**2)
    return hashlib.sha256(raw).hexdigest()
