"""Exact saved single-audio-clip fade pair; edit metadata, never process media."""
import math

from clip_volume_edit import _checked_clip, _error, clip_fields_copy
from edit_preflight import _FPS, _MAX_SECONDS, _frame, _id, _number, _uses_transition

MAX_FADE_FRAMES=_MAX_SECONDS*max(_FPS)//2
_FIELDS={'projectId','clipId','trackId','fadeInFrames','fadeOutFrames','expectedRevision'}


def fade_max_seconds(duration):
    """Native editor policy: each fade independently caps at half clip duration."""
    return duration/2


def _preview(project,request):
    if (type(request) is not dict or any(type(request.get(k)) is not int
        or not 0<=request[k]<=MAX_FADE_FRAMES for k in ('fadeInFrames','fadeOutFrames'))):
        return None,_error('BAD_AUDIO_FADES_REQUEST')
    state,error=_checked_clip(project,request,_FIELDS)
    if error:
        return None,_error('BAD_AUDIO_FADES_REQUEST') if error['error']['code']=='BAD_CLIP_METADATA_REQUEST' else error
    saved,revision,clip,track,clips,assets=state
    if clip.get('kind')!='audio' or track['type']!='audio' or track.get('role')=='caption':
        return None,_error('UNSUPPORTED_KIND')
    if (any(clip.get(k) for k in ('avPeerId','audioFromVideo','audioDetached','avOriginId'))
        or any(p.get('avPeerId')==clip['id'] or p.get('avOriginId')==clip['id'] for p in clips.values())):
        return None,_error('LINKED_MEDIA')
    if clip.get('speedCurve') or clip.get('reverseVideo') or clip.get('reverseAudio') or clip.get('ratePercent',100)!=100 or clip.get('freezeAt') is not None:
        return None,_error('RETIME_UNSUPPORTED')
    fps=saved.get('fps')
    if type(fps) is not int or fps not in _FPS:
        return None,_error('BAD_SNAPSHOT')
    aid=clip.get('assetId')
    asset=assets.get(aid) if _id(aid) else None
    duration=asset.get('duration') if asset else None
    if not asset or asset.get('type')!='audio' or not _number(duration) or not 0<duration<=10**7:
        return None,_error('CLIP_AUDIO_UNAVAILABLE')
    start,length=(_frame(clip.get(k),fps) for k in ('start','duration'))
    src=_frame(clip.get('sourceIn'),fps,duration)
    if (start is None or length is None or length<1 or start+length>_MAX_SECONDS*fps or src is None
        or src+length>math.floor(duration*fps+1e-6)):
        return None,_error('SOURCE_WINDOW_INVALID')
    if _uses_transition(clip,clips.values(),fps,start,start+length):
        return None,_error('TRANSITION_UNSUPPORTED')
    tid=track['id']
    for peer in clips.values():
        if peer is clip or peer.get('trackId')!=tid:
            continue
        begin,span=(_frame(peer.get(k),fps) for k in ('start','duration'))
        if begin is None or span is None or span<1 or begin+span>_MAX_SECONDS*fps:
            return None,_error('BAD_SNAPSHOT')
        if start<begin+span and begin<start+length:
            return None,_error('AUDIO_FADE_OVERLAP')
    before_in,before_out=(clip.get(k,0) for k in ('audioFadeIn','audioFadeOut'))
    if not all(_number(v) and 0<=v<=fade_max_seconds(length/fps)+1e-9 for v in (before_in,before_out)):
        return None,_error('BAD_SNAPSHOT')
    target_in,target_out=request['fadeInFrames'],request['fadeOutFrames']
    cap=length//2
    if target_in>cap or target_out>cap:
        return None,_error('AUDIO_FADE_TOO_LONG')
    if (before_in,before_out)==(target_in/fps,target_out/fps):
        return None,_error('AUDIO_FADE_NO_CHANGE')
    return saved,{'ok':True,'kind':'audio_fades_preview','projectId':saved['id'],'revision':revision,
                  'clipId':clip['id'],'trackId':tid,'fps':fps,'durationFrames':length,'maxFadeFrames':cap,
                  'beforeFadeInSeconds':before_in,'beforeFadeOutSeconds':before_out,
                  'targetFadeInFrames':target_in,'targetFadeOutFrames':target_out}


def preview_audio_fades(project,request):
    return _preview(project,request)[1]


def audio_fades_copy(project,request,*,new_project_id):
    saved,check=_preview(project,request)
    if not check['ok']:
        return check
    fps=check['fps']
    return clip_fields_copy(saved,check,new_project_id,
        {'audioFadeIn':check['targetFadeInFrames']/fps,'audioFadeOut':check['targetFadeOutFrames']/fps},
        'audio_fades_copy')
