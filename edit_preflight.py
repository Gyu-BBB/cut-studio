"""Pure prototype for a guarded, read-only split preview. No app or transport imports."""
from hashlib import sha256
import json
import math
import re

_MAX_JSON = 4 * 1024 * 1024
_MAX_SECONDS = 1800
_FPS = frozenset((24, 25, 30, 50, 60))
_ID = re.compile(r'[A-Za-z0-9_-]{1,64}\Z')
_REV = re.compile(r'sha256:[a-f0-9]{64}\Z')
_FIELDS = frozenset(('projectId', 'clipId', 'atFrame', 'expectedRevision'))
_SLIP_FIELDS = frozenset(('projectId','clipId','deltaFrames','expectedRevision'))
_MOVE_FIELDS = frozenset(('projectId','clipId','targetStartFrame','expectedRevision'))
_DELETE_FIELDS = frozenset(('projectId','clipId','expectedRevision'))
_TRIM_FIELDS = frozenset(('projectId','clipId','startFrame','endFrameExclusive','expectedRevision'))
_MESSAGES = {
    'BAD_ROLL_REQUEST': 'Supply the exact saved revision and two ordered adjacent clips.',
    'BAD_SLIP_REQUEST': 'Supply exact IDs, a signed integer source offset and expected revision.',
    'SLIP_NO_CHANGE': 'The source offset must not be zero.',
    'SLIP_SOURCE_RANGE_INVALID': 'The new source interval must fit within the saved source.',
    'SLIP_OVERLAP': 'The target clip overlaps another clip on its track.',
    'BAD_DUPLICATE_REQUEST': 'Supply exact IDs, an integer destination start and expected revision.',
    'DUPLICATE_RANGE_INVALID': 'Copy must stay within the timeline limit.',
    'DUPLICATE_OVERLAP': 'Copy would overlap a clip on the same track.',
    'BAD_MOVE_REQUEST': 'Supply the exact project ID, clip ID, integer destination start and expected revision.',
    'MOVE_RANGE_INVALID': 'Move must change the start and stay within the timeline limit.',
    'MOVE_OVERLAP': 'The destination overlaps another clip on the same track.',
    'BAD_DELETE_REQUEST': 'Supply the exact project ID, clip ID and expected snapshot revision.',
    'BAD_TRIM_REQUEST': 'Supply the exact project ID, clip ID, two integer frame bounds, and expected snapshot revision.',
    'TRIM_RANGE_INVALID': 'A shortening trim must retain a nonempty subrange strictly smaller than the saved clip.',
    'BAD_REQUEST': 'Supply the exact project ID, clip ID, integer frame, and expected snapshot revision.',
    'BAD_SNAPSHOT': 'The supplied Cut Studio project snapshot is malformed or beyond the preview limits.',
    'PROJECT_MISMATCH': 'The requested project does not match the supplied snapshot.',
    'STALE_REVISION': 'The snapshot changed. Read the project again and request a new preview.',
    'CLIP_UNKNOWN': 'The clip ID is not in this snapshot.',
    'TRACK_LOCKED': 'The clip is on a locked track.',
    'RETIME_UNSUPPORTED': 'Reset speed or freeze frame before splitting this clip.',
    'LINKED_MEDIA': 'Linked, detached, or extracted audio/video is outside this preview prototype.',
    'UNSUPPORTED_KIND': 'Only plain time-based video or audio is supported by this preview.',
    'TRANSITION_UNSUPPORTED': 'The clip participates in a transition, crossfade, or overlap dissolve.',
    'KEYFRAMES_UNSUPPORTED': 'This preview cannot preserve time-dependent clip properties.',
    'FADES_UNSUPPORTED': 'This preview cannot preserve clip fades.',
    'AUDIO_EFFECT_UNSUPPORTED': 'This preview cannot preserve the clip audio effects.',
    'FRAME_NOT_INTERIOR': 'The split frame must be strictly between the clip In and Out.',
    'SOURCE_WINDOW_INVALID': 'The clip has no usable frame-aligned source window.',
    'CLIP_LIMIT': 'A split would exceed the 180-clip project limit.',
}


def _error(code):
    return {'ok': False, 'error': {'code': code, 'message': _MESSAGES[code]}}


def _canonical(project):
    if type(project) is not dict:
        raise ValueError('Project snapshot must be an object.')
    encoder = json.JSONEncoder(ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False)
    out = bytearray()
    try:
        for chunk in encoder.iterencode(project):
            out.extend(chunk.encode('utf-8'))
            if len(out) > _MAX_JSON:
                raise ValueError('Project snapshot exceeds the preview limit.')
    except (TypeError, RuntimeError, UnicodeError) as exc:
        raise ValueError('Project snapshot is not canonical JSON.') from exc
    return bytes(out)


def snapshot_revision(project):
    """Opaque SHA-256 of canonical JSON for *this exact authorized snapshot*."""
    return 'sha256:' + sha256(_canonical(project)).hexdigest()


def _number(n):
    if type(n) not in (int, float):
        return False
    try:
        return math.isfinite(n)
    except OverflowError:
        return False


def _frame(seconds, fps, maximum=_MAX_SECONDS):
    if not _number(seconds) or not 0 <= seconds <= maximum:
        return None
    scaled = seconds * fps
    nearest = math.floor(scaled + .5 + 1e-8)
    return nearest if abs(scaled - nearest) <= 1e-6 else None


def _id(value):
    return type(value) is str and _ID.fullmatch(value) is not None


def _index(rows, limit, minimum=0):
    if not isinstance(rows,list) or not minimum <= len(rows) <= limit:
        return None
    out = {}
    for row in rows:
        if not isinstance(row, dict) or not _id(row.get('id')) or row['id'] in out:
            return None
        out[row['id']] = row
    return out


def _uses_transition(c, clips, fps, start, end):
    if c.get('transition') or c.get('audioCrossfade'):
        return True
    for peer in clips:
        if peer is c:
            continue
        for key in ('transition','audioCrossfade'):
            effect = peer.get(key)
            if isinstance(effect,dict) and effect.get('fromId') == c['id']:
                return True
        # Legacy dissolve stores only the upper clip's visual fadeIn.
        if c['kind'] == 'video' and peer.get('kind') in ('image','video','text') and peer.get('trackId') == c['trackId']:
            fade = peer.get('fadeIn')
            pstart = _frame(peer.get('start'),fps)
            if _number(fade) and fade > 0 and pstart is not None and start < pstart < end:
                return True
    return False


def preview_split(project, request):
    """Predict a single split; never execute, render, load, write, or allocate an ID.

    Both arguments are plain JSON values. The caller supplies an authorized
    project snapshot and obtains expectedRevision from that snapshot's reader.
    """
    return _preview_media_edit(project, request, mode='split')


def preview_trim(project, request):
    """Retain a strict nonempty subrange of one clip, without moving other clips."""
    return _preview_media_edit(project, request, mode='trim')


def preview_delete_clip(project, request):
    """Preview non-ripple removal of one media clip, never its source file."""
    return _preview_media_edit(project, request, mode='delete')


def preview_move_clip(project, request):
    """Preview a same-track move to an empty interval; never shift peers."""
    return _preview_media_edit(project, request, mode='move')


def preview_duplicate_clip(project, request):
    """Preview copying a clip to an empty interval without allocating a new ID."""
    return _preview_media_edit(project, request, mode='duplicate')


def preview_slip_clip(project, request):
    """Shift only the source window of one eligible saved A/V clip."""
    return _preview_media_edit(project,request,mode='slip')


def _preview_media_edit(project, request, *, mode):
    fields,bounds,bad = {
        'roll_leg':(_DELETE_FIELDS,(),'BAD_ROLL_REQUEST'),
        'slip':(_SLIP_FIELDS,('deltaFrames',),'BAD_SLIP_REQUEST'),
        'split':(_FIELDS,('atFrame',),'BAD_REQUEST'),
        'trim':(_TRIM_FIELDS,('startFrame','endFrameExclusive'),'BAD_TRIM_REQUEST'),
        'delete':(_DELETE_FIELDS,(),'BAD_DELETE_REQUEST'),
        'move':(_MOVE_FIELDS,('targetStartFrame',),'BAD_MOVE_REQUEST'),
        'duplicate':(_MOVE_FIELDS,('targetStartFrame',),'BAD_DUPLICATE_REQUEST'),
    }[mode]
    if (type(request) is not dict or set(request) != fields or not _id(request.get('projectId'))
        or not _id(request.get('clipId'))
        or any(type(request[k]) is not int or not (-_MAX_SECONDS*max(_FPS) if mode=='slip' else 0) <= request[k] <= _MAX_SECONDS*max(_FPS) for k in bounds)
        or type(request.get('expectedRevision')) is not str
        or not _REV.fullmatch(request['expectedRevision'])):
        return _error(bad)
    try:
        data = _canonical(project)
        canonical = json.loads(data)
        revision = 'sha256:' + sha256(data).hexdigest()
    except (ValueError, RecursionError, OverflowError):
        return _error('BAD_SNAPSHOT')
    fps = canonical.get('fps')
    if (type(canonical.get('version')) is not int or canonical['version'] != 1
        or type(fps) is not int or fps not in _FPS or not _id(canonical.get('id'))):
        return _error('BAD_SNAPSHOT')
    if request['projectId'] != canonical['id']:
        return _error('PROJECT_MISMATCH')
    if request['expectedRevision'] != revision:
        return _error('STALE_REVISION')
    clips = _index(canonical.get('clips'),180)
    tracks = _index(canonical.get('tracks'),16,1)
    assets = _index(canonical.get('assets'),500)
    if clips is None or tracks is None or assets is None:
        return _error('BAD_SNAPSHOT')
    clip = clips.get(request['clipId'])
    if clip is None:
        return _error('CLIP_UNKNOWN')
    tid = clip.get('trackId')
    track = tracks.get(tid) if _id(tid) else None
    if not track or track.get('type') not in ('audio','visual'):
        return _error('BAD_SNAPSHOT')
    if mode in ('slip','roll_leg') and track.get('role')=='caption':
        return _error('UNSUPPORTED_KIND')
    if track.get('locked') is True:
        return _error('TRACK_LOCKED')
    if (any(clip.get(k) for k in ('avPeerId','audioFromVideo','audioDetached','avOriginId')) or
        any(p.get('avPeerId')==clip['id'] or p.get('avOriginId')==clip['id'] for p in clips.values())):
        return _error('LINKED_MEDIA')
    if clip.get('speedCurve') or clip.get('reverseVideo') or clip.get('ratePercent',100)!=100 or clip.get('freezeAt') is not None:
        return _error('RETIME_UNSUPPORTED')
    kind = clip.get('kind')
    if kind not in ('video','audio'):
        return _error('UNSUPPORTED_KIND')
    if (track['type']=='audio') != (kind=='audio'):
        return _error('BAD_SNAPSHOT')
    aid = clip.get('assetId')
    asset = assets.get(aid) if _id(aid) else None
    duration = asset.get('duration') if asset else None
    if not asset or asset.get('type') != kind or not _number(duration) or not 0 < duration <= 10**7:
        return _error('SOURCE_WINDOW_INVALID')
    start, length = (_frame(clip.get(k),fps) for k in ('start','duration'))
    source = _frame(clip.get('sourceIn'),fps,duration)
    if start is None or length is None or length < 1 or source is None:
        return _error('SOURCE_WINDOW_INVALID')
    end = start + length
    if end > _MAX_SECONDS*fps or source+length > math.floor(duration*fps+1e-6):
        return _error('SOURCE_WINDOW_INVALID')
    if mode=='trim':
        kept_in, kept_out = request['startFrame'], request['endFrameExclusive']
        if not start <= kept_in < kept_out <= end or (kept_in, kept_out) == (start, end):
            return _error('TRIM_RANGE_INVALID')
    elif mode=='split':
        at = request['atFrame']
        if not start < at < end:
            return _error('FRAME_NOT_INTERIOR')
    if mode in ('move','duplicate'):
        move_in=request['targetStartFrame']
        move_out=move_in+length
        if (mode=='move' and move_in==start) or move_out>_MAX_SECONDS*fps:
            return _error('MOVE_RANGE_INVALID' if mode=='move' else 'DUPLICATE_RANGE_INVALID')
        for peer in clips.values():
            if (mode=='move' and peer is clip) or peer.get('trackId')!=tid:
                continue
            peer_in=_frame(peer.get('start'),fps)
            peer_len=_frame(peer.get('duration'),fps)
            if peer_in is None or peer_len is None or peer_len<1 or peer_in+peer_len>_MAX_SECONDS*fps:
                return _error('BAD_SNAPSHOT')
            if move_in < peer_in+peer_len and peer_in < move_out:
                return _error('MOVE_OVERLAP' if mode=='move' else 'DUPLICATE_OVERLAP')
    if mode=='slip':
        delta=request['deltaFrames']
        if delta==0:
            return _error('SLIP_NO_CHANGE')
        new_source=source+delta
        if abs(delta)>_MAX_SECONDS*fps or not 0<=new_source<=math.floor(duration*fps+1e-6)-length:
            return _error('SLIP_SOURCE_RANGE_INVALID')
        for peer in clips.values():
            if peer is clip or peer.get('trackId')!=tid:
                continue
            peer_in=_frame(peer.get('start'),fps)
            peer_len=_frame(peer.get('duration'),fps)
            if peer_in is None or peer_len is None or peer_len<1 or peer_in+peer_len>_MAX_SECONDS*fps:
                return _error('BAD_SNAPSHOT')
            if start<peer_in+peer_len and peer_in<end:
                return _error('SLIP_OVERLAP')
    if _uses_transition(clip, clips.values(), fps, start, end):
        return _error('TRANSITION_UNSUPPORTED')
    if (any(clip.get(k) for k in ('motionKeys','transformKeys','maskKeys','maskFrameEdits','stabilization'))
        or (mode in ('slip','roll_leg') and clip.get('maskSimilarity'))
        or clip.get('endX') is not None or clip.get('endY') is not None):
        return _error('KEYFRAMES_UNSUPPORTED')
    if any(not _number(clip.get(k,0)) or clip.get(k,0)!=0 for k in ('fadeIn','fadeOut','audioFadeIn','audioFadeOut')):
        return _error('FADES_UNSUPPORTED')
    audio_fx=clip.get('audioFX')
    if audio_fx and (not isinstance(audio_fx,dict) or
       any(not isinstance(options,dict) or options.get('enabled') is True for options in audio_fx.values())):
        return _error('AUDIO_EFFECT_UNSUPPORTED')
    if mode in ('split','duplicate') and len(clips)>=180:
        return _error('CLIP_LIMIT')

    def row(role, identifier, a, b, s):
        return {'role':role,'clipId':identifier,'kind':kind,'trackId':tid,'assetId':aid,
                'sequenceInFrame':a,'sequenceOutFrame':b,'sourceInFrame':s,'sourceOutFrame':s+b-a}

    if mode=='slip':
        return {'ok':True,'kind':'slip_clip_preview','projectId':canonical['id'],'revision':revision,
                'clipId':clip['id'],'fps':fps,'ripple':False,'deltaFrames':delta,
                'before':row('original',clip['id'],start,end,source),
                'changes':[row('slipped',clip['id'],start,end,new_source)]}

    if mode=='duplicate':
        return {'ok':True,'kind':'duplicate_clip_preview','projectId':canonical['id'],'revision':revision,
                'clipId':clip['id'],'fps':fps,'ripple':False,
                'before':row('original',clip['id'],start,end,source),
                'changes':[row('copied',None,move_in,move_out,source)]}

    if mode=='move':
        return {'ok':True,'kind':'move_clip_preview','projectId':canonical['id'],'revision':revision,
                'clipId':clip['id'],'fps':fps,'ripple':False,
                'before':row('original',clip['id'],start,end,source),
                'changes':[row('moved',clip['id'],move_in,move_out,source)]}

    if mode=='roll_leg':
        return {'ok':True,'before':row('original',clip['id'],start,end,source)}

    if mode=='delete':
        return {'ok':True,'kind':'delete_clip_preview','projectId':canonical['id'],'revision':revision,
                'clipId':clip['id'],'fps':fps,'ripple':False,
                'before':row('original',clip['id'],start,end,source),'changes':[]}

    if mode=='trim':
        return {'ok':True,'kind':'trim_preview','projectId':canonical['id'],'revision':revision,
                'clipId':clip['id'],'fps':fps,'ripple':False,
                'before':row('original',clip['id'],start,end,source),
                'changes':[row('retained',clip['id'],kept_in,kept_out,source+kept_in-start)]}

    return {'ok':True,'kind':'split_preview','projectId':canonical['id'],'revision':revision,
            'clipId':clip['id'],'atFrame':at,'fps':fps,'before':row('original',clip['id'],start,end,source),
            'changes':[row('left',clip['id'],start,at,source),row('right',None,at,end,source+at-start)]}
