"""Two native linear X/Y endpoint keys on one otherwise neutral still."""
from clip_opacity_edit import ordinary_visual_error, visual_fields_copy
from clip_volume_edit import _checked_clip, _error
from edit_preflight import _frame, _number
from motion import normalize_motion

_COORDS=('startXPercent','startYPercent','endXPercent','endYPercent')
_FIELDS={'projectId','clipId','trackId','expectedRevision',*_COORDS}
_MAX_FRAMES=60
_NEUTRAL={'x':.5,'y':.5,'rotation':0,'opacity':1,'brightness':0,'saturation':1,'contrast':1,
          'cropLeft':0,'cropRight':0,'cropTop':0,'cropBottom':0}


def _neutral_still_length(saved,clip,track,clips,assets):
    if error:=ordinary_visual_error(saved,clip,track,clips,assets,kinds=('image',)):
        return None,error
    if (track.get('muted') or track.get('hidden') or any(clip.get(k,v)!=v for k,v in _NEUTRAL.items())
        or clip.get('frameInterpolation') or clip.get('sourceIn',0)!=0
        or not _number(clip.get('scale',1)) or not .05<=clip.get('scale',1)<=1
        or any(c is not clip and c.get('kind')!='audio' for c in clips.values())):
        return None,_error('POSITION_KEYS_SCOPE')
    fps=saved['fps']
    length=_frame(clip.get('duration'),fps)
    if not 2<=length<=_MAX_FRAMES:return None,_error('POSITION_KEYS_LENGTH')
    return length,None


def _preview(project,request):
    if (type(request) is not dict or any(type(request.get(k)) is not int
                                         or not 0<=request[k]<=100 for k in _COORDS)):
        return None,_error('BAD_POSITION_KEYS_REQUEST')
    state,error=_checked_clip(project,request,_FIELDS)
    if error:return None,error
    saved,revision,clip,track,clips,assets=state
    length,error=_neutral_still_length(saved,clip,track,clips,assets)
    if error:return None,error
    x,y,end_x,end_y=(request[k] for k in _COORDS)
    if (x,y)==(end_x,end_y):return None,_error('POSITION_KEYS_NO_MOTION')
    return saved,{'ok':True,'kind':'position_keys_preview','projectId':saved['id'],'revision':revision,
                  'clipId':clip['id'],'trackId':track['id'],'durationFrames':length,
                  'interpolation':'linear',**{k:request[k] for k in _COORDS}}


def preview_position_keys(project,request):
    return _preview(project,request)[1]


def position_keys_copy(project,request,*,new_project_id):
    saved,check=_preview(project,request)
    if not check['ok']:return check
    x,y,ex,ey=(check[k]/100 for k in _COORDS)
    keys=normalize_motion([{'t':0,'x':x,'y':y,'ease':'linear'},{'t':1,'x':ex,'y':ey,'ease':'linear'}])
    return visual_fields_copy(saved,check,new_project_id,{'motionKeys':keys},'position_keys_copy')
