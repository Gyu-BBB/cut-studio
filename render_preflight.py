"""Pure, metadata-only range render planning; intentionally not a tool or endpoint."""
from __future__ import annotations

from hashlib import sha256
import json
import math
import re

from edit_preflight import _canonical, _frame, _id, _index, _number
from transitions import SPATIAL, active_transition, has_lower_visual, normalize_transition

FPS = frozenset((24, 25, 30, 50, 60))
PROFILES = frozenset(((1280, 720), (720, 1280), (720, 720), (1920, 1080),
                      (1080, 1920), (1080, 1080), (3840, 2160), (2160, 3840)))
import clip_retime

WAV_PCM24_PRESET = 'wavPcm24'
APPROVED_MP4_1080 = 'mp4Hd1080'
PRIVATE_MP4_1080_FRAMES = 30
PRORES422_PRESET = 'prores422'
PRORES4444_ALPHA_PRESET = 'prores4444Alpha'
PRIVATE_PRORES_RANGE_FRAMES = {PRORES422_PRESET:60, PRORES4444_ALPHA_PRESET:30}

PRESETS = {
    'mp4': ('.mp4', 'video/mp4', 'h264', 'aac'),
    PRORES422_PRESET: ('.mov', 'video/quicktime', 'prores422', 'pcm_s24le'),
}
REQUEST_FIELDS = frozenset(('projectId', 'expectedRevision', 'startFrame', 'endFrameExclusive', 'preset'))
REVISION = re.compile(r'sha256:[a-f0-9]{64}\Z', re.ASCII)
MAX_SECONDS = 1800
MAX_FRAMES = MAX_SECONDS * max(FPS)
KINDS = frozenset(('audio', 'image', 'text', 'video'))
MESSAGES = {
    'BAD_REQUEST': 'Supply only the exact project ID, expected revision, preset, and integer frame bounds.',
    'BAD_SNAPSHOT': 'The supplied project snapshot is invalid or exceeds the preview limits.',
    'PROJECT_MISMATCH': 'The request and the approved snapshot refer to different projects.',
    'STALE_REVISION': 'The snapshot revision changed; re-read it before requesting a plan.',
    'UNSUPPORTED_PRESET': 'Only opaque H.264 MP4 and ProRes 422 MOV are available in this planner.',
    'INVALID_RANGE': 'Use a nonempty half-open frame interval within the saved timeline.',
    'EMPTY_RANGE': 'No potentially visible or audible clip intersects this range.',
    'MISSING_SOURCE': 'The snapshot or explicitly verified inventory is missing a project source.',
    'SOURCE_WINDOW_INVALID': 'A referenced source has an invalid or insufficient frame window.',
    'SOURCE_VERIFICATION_REQUIRED': 'Project media availability must be supplied by the trusted caller.',
    'BAD_SOURCE_ATTESTATION': 'The verified source set must contain only asset IDs from this project.',
    'UNSUPPORTED_CLIP_FEATURE': 'This snapshot uses a render dependency not supported by this planner.',
    'UNSUPPORTED_TRANSITION_LAYOUT': 'An in-range push or slide overlaps a lower visual layer.',
}


def _failure(code):
    return {'ok': False, 'error': {'code': code, 'message': MESSAGES[code]}}


def _opacity(clip):
    keys = clip.get('transformKeys', {}).get('opacity')
    return any(row['v'] > 0 for row in keys) if keys else clip.get('opacity', 1) > 0


def _availability(assets, verified):
    if not assets and verified is None:
        return None
    if verified is None:
        return 'SOURCE_VERIFICATION_REQUIRED'
    if type(verified) not in (tuple, list, set, frozenset) or len(verified)>500:
        return 'BAD_SOURCE_ATTESTATION'
    if any(not _id(value) or value not in assets for value in verified):
        return 'BAD_SOURCE_ATTESTATION'
    if set(verified)!=set(assets):
        return 'MISSING_SOURCE'
    return None


def plan_range_render(project, request, *, verified_asset_ids=None):
    """Describe an authorized in-memory snapshot; perform no I/O or job submission.

    verified_asset_ids is a separate caller-attested inventory scoped to this
    exact snapshot. It is not a request field and is never inferred from URLs.
    """
    return _plan_range_render(project,request,verified_asset_ids=verified_asset_ids,inspect_only=False)


def inspect_range_render_layout(project, request):
    """Inspect geometry/saved metadata without an inventory. Never returns a render plan."""
    result=_plan_range_render(project,request,verified_asset_ids=None,inspect_only=True)
    return None if result['ok'] else result['error']['code']


def _plan_range_render(project, request, *, verified_asset_ids, inspect_only):
    if (type(request) is not dict or set(request)!=REQUEST_FIELDS or not _id(request.get('projectId'))
        or type(request.get('expectedRevision')) is not str or not REVISION.fullmatch(request['expectedRevision'])
        or any(type(request.get(k)) is not int for k in ('startFrame', 'endFrameExclusive'))
        or type(request.get('preset')) is not str or len(request['preset'])>32):
        return _failure('BAD_REQUEST')
    if request['preset'] not in PRESETS:
        return _failure('UNSUPPORTED_PRESET')
    try:
        raw = _canonical(project)
        snapshot = json.loads(raw)
        revision = 'sha256:' + sha256(raw).hexdigest()
    except (ValueError, OverflowError, RecursionError):
        return _failure('BAD_SNAPSHOT')
    pid=snapshot.get('id')
    fps,w,h=(snapshot.get(k) for k in ('fps', 'width', 'height'))
    if (type(snapshot.get('version')) is not int or snapshot['version']!=1 or not _id(pid)
        or any(type(n) is not int for n in (fps,w,h)) or fps not in FPS or (w,h) not in PROFILES):
        return _failure('BAD_SNAPSHOT')
    if pid!=request['projectId']:
        return _failure('PROJECT_MISMATCH')
    if revision!=request['expectedRevision']:
        return _failure('STALE_REVISION')
    tracks=_index(snapshot.get('tracks'),16,1)
    clips=_index(snapshot.get('clips'),180)
    assets=_index(snapshot.get('assets'),500)
    if tracks is None or clips is None or assets is None:
        return _failure('BAD_SNAPSHOT')
    if any(track.get('type') not in ('audio','visual') or
           any(k in track and type(track[k]) is not bool for k in ('muted', 'audioSolo'))
           for track in tracks.values()):
        return _failure('BAD_SNAPSHOT')
    if any(a.get('type') not in ('audio','image','video') or
           'hasAudio' in a and type(a['hasAudio']) is not bool for a in assets.values()):
        return _failure('BAD_SNAPSHOT')
    start,end=(request[k] for k in ('startFrame','endFrameExclusive'))
    if not 0<=start<end<=min(fps*MAX_SECONDS,MAX_FRAMES):
        return _failure('INVALID_RANGE')
    projected=[]
    for c in clips.values():
        kind,tid=(c.get(k) for k in ('kind','trackId'))
        if (type(kind) is not str or kind not in KINDS or not _id(tid) or tid not in tracks
            or (tracks[tid]['type']=='audio')!=(kind=='audio')):
            return _failure('BAD_SNAPSHOT')
        start_f,duration_f=(_frame(c.get(k),fps) for k in ('start','duration'))
        if start_f is None or duration_f is None or duration_f<1 or start_f+duration_f>fps*MAX_SECONDS:
            return _failure('BAD_SNAPSHOT')
        if c.get('maskSourceSpan') or c.get('frameInterpolation') or c.get('speedCurve') or c.get('reverseVideo') or c.get('frei0rStillInvert') or c.get('frei0rVideoInvert'):return _failure('UNSUPPORTED_CLIP_FEATURE')
        try:rate,hold=clip_retime.spec(c,kind)
        except ValueError:return _failure('UNSUPPORTED_CLIP_FEATURE')
        opacity,volume=c.get('opacity',1),c.get('volume',1)
        keys=c.get('transformKeys',{})
        if (not _number(opacity) or not 0<=opacity<=1 or not _number(volume) or not 0<=volume<=2
            or not isinstance(keys,dict) or 'audioDetached' in c and type(c['audioDetached']) is not bool):
            return _failure('BAD_SNAPSHOT')
        if 'opacity' in keys and (not isinstance(keys['opacity'],list) or not 1<=len(keys['opacity'])<=16
            or any(not isinstance(k,dict) or not _number(k.get('t')) or not 0<=k['t']<=1
                   or not _number(k.get('v')) or not 0<=k['v']<=1 for k in keys['opacity'])):
            return _failure('BAD_SNAPSHOT')
        if 'transition' in c and (kind not in ('video','image') or normalize_transition(c['transition']) is None):
            return _failure('BAD_SNAPSHOT')
        asset=None
        if kind=='text':
            if type(c.get('text','')) is not str:return _failure('BAD_SNAPSHOT')
        else:
            aid=c.get('assetId')
            asset=assets.get(aid) if _id(aid) else None
            if asset is None or asset['type']!=kind:
                return _failure('MISSING_SOURCE')
            if kind in ('audio','video'):
                length=asset.get('duration')
                if not _number(length) or not 0<length<=10**7:
                    return _failure('SOURCE_WINDOW_INVALID')
                source=_frame(c.get('sourceIn'),fps,length)
                cap=math.floor(length*fps+1e-6)
                if (source is None or source+clip_retime.source_frames(duration_f,rate)>cap
                    or hold is not None and (_frame(hold,fps,length) is None or _frame(hold,fps,length)>=cap)):
                    return _failure('SOURCE_WINDOW_INVALID')
        projected.append((c,asset,start_f,start_f+duration_f))
    if not projected:
        return _failure('EMPTY_RANGE')
    available=max(s1 for _,_,_,s1 in projected)
    if end>available:
        return _failure('INVALID_RANGE')
    t_order={identifier:i for i,identifier in enumerate(tracks)}
    enabled=[c for c,_,_,_ in projected if not tracks[c['trackId']].get('muted',False)]
    solo={identifier for identifier,t in tracks.items() if t.get('audioSolo') is True and not t.get('muted',False)}
    ready=video_count=audio_count=0
    for c,asset,s0,s1 in projected:
        tid=c['trackId']
        if s0>=end or s1<=start or tracks[tid].get('muted',False):
            continue
        visual=c['kind']!='audio' and _opacity(c) and (c['kind']!='text' or bool(c.get('text','').strip()))
        audio=(asset is not None and c['kind'] in ('audio','video')
               and (asset.get('hasAudio') is True or c['kind']=='audio' and 'hasAudio' not in asset)
               and (not solo or tid in solo) and c.get('volume',1)>0 and not c.get('audioDetached',False) and c.get('freezeAt') is None)
        ready+=bool(visual or audio)
        video_count+=bool(visual)
        audio_count+=bool(audio)
    if not ready:
        return _failure('EMPTY_RANGE')
    if not inspect_only:
        evidence_error=_availability(assets,verified_asset_ids)
        if evidence_error:
            return _failure(evidence_error)
    for c in enabled:
        if c['kind'] in ('image','video') and _opacity(c):
            # The manual exporter currently opens LUTs when constructing the full graph,
            # including outside this selected range. This pure planner has no LUT verifier.
            if c.get('lutId'):
                return _failure('UNSUPPORTED_CLIP_FEATURE')
            event=active_transition(c,enabled)
            if event and event['kind'] in SPATIAL and (c['start']<end/fps and c['start']+event['duration']>start/fps
                and has_lower_visual(c,event,enabled,t_order)):
                return _failure('UNSUPPORTED_TRANSITION_LAYOUT')
    if inspect_only:
        return {'ok':True}
    ext,mime,video,audio=PRESETS[request['preset']]
    length=end-start
    return {'ok':True,'kind':'range_render_plan','schemaVersion':1,'projectId':pid,'revision':revision,
            'range':{'startFrame':start,'endFrameExclusive':end,'frameCount':length,
                     'duration':{'numerator':length,'denominator':fps}},
            'output':{'preset':request['preset'],'extension':ext,'mimeType':mime,'videoCodec':video,
                      'audioCodec':audio,'width':w,'height':h,'fps':fps,'hasAlpha':False},
            'potentialClipCount':ready,'potentialVisualClipCount':video_count,'potentialAudioClipCount':audio_count,
            'readiness':'metadata_only','createdJob':False}
