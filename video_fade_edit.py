"""Exact whole-frame picture fade pair for one ordinary visual clip."""
import math

from audio_fade_edit import MAX_FADE_FRAMES, fade_max_seconds
from clip_volume_edit import _checked_clip, _error, clip_fields_copy
from clip_opacity_edit import ordinary_visual_error
from edit_preflight import _MAX_SECONDS, _frame, _number

_FIELDS={'projectId','clipId','trackId','fadeInFrames','fadeOutFrames','expectedRevision'}


def _preview(project,request):
    if (type(request) is not dict or any(type(request.get(k)) is not int
        or not 0<=request[k]<=MAX_FADE_FRAMES for k in ('fadeInFrames','fadeOutFrames'))):
        return None,_error('BAD_VIDEO_FADES_REQUEST')
    state,error=_checked_clip(project,request,_FIELDS)
    if error:
        return None,_error('BAD_VIDEO_FADES_REQUEST') if error['error']['code']=='BAD_CLIP_METADATA_REQUEST' else error
    saved,revision,clip,track,clips,assets=state
    if error:=ordinary_visual_error(saved,clip,track,clips,assets,allow_existing_fades=True):
        return None,error
    if clip.get('frameInterpolation'):return None,_error('RETIME_UNSUPPORTED')
    fps=saved['fps'];kind=clip['kind']
    start,length=(_frame(clip.get(k),fps) for k in ('start','duration'))
    source=_frame(clip.get('sourceIn'),fps)
    if (source is None or start+length>_MAX_SECONDS*fps or kind=='image' and source!=0):
        return None,_error('SOURCE_WINDOW_INVALID')
    if kind=='video':
        duration=assets[clip['assetId']].get('duration')
        if not _number(duration) or not 0<duration<=10**7 or source+length>math.floor(duration*fps+1e-6):
            return None,_error('SOURCE_WINDOW_INVALID')
    before_in,before_out=(clip.get(k,0) for k in ('fadeIn','fadeOut'))
    if not all(_number(v) and 0<=v<=fade_max_seconds(length/fps)+1e-9 for v in (before_in,before_out)):
        return None,_error('BAD_SNAPSHOT')
    target_in,target_out=request['fadeInFrames'],request['fadeOutFrames']
    cap=length//2
    if target_in>cap or target_out>cap:
        return None,_error('VIDEO_FADE_TOO_LONG')
    if (before_in,before_out)==(target_in/fps,target_out/fps):
        return None,_error('VIDEO_FADE_NO_CHANGE')
    return saved,{'ok':True,'kind':'video_fades_preview','projectId':saved['id'],'revision':revision,
                  'clipId':clip['id'],'trackId':track['id'],'clipKind':kind,'fps':fps,
                  'durationFrames':length,'maxFadeFrames':cap,'beforeFadeInSeconds':before_in,
                  'beforeFadeOutSeconds':before_out,'targetFadeInFrames':target_in,'targetFadeOutFrames':target_out}


def preview_video_fades(project,request):
    return _preview(project,request)[1]


def video_fades_copy(project,request,*,new_project_id):
    saved,check=_preview(project,request)
    if not check['ok']:return check
    fps=check['fps']
    return clip_fields_copy(saved,check,new_project_id,
        {'fadeIn':check['targetFadeInFrames']/fps,'fadeOut':check['targetFadeOutFrames']/fps},'video_fades_copy')
