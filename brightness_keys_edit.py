"""Two verified native linear brightness keys on one isolated ordinary PNG still."""
from clip_opacity_edit import visual_fields_copy
from clip_volume_edit import _checked_clip, _error
from clip_brightness_edit import BRIGHTNESS_PERCENT_MIN, BRIGHTNESS_PERCENT_MAX
from opacity_keys_edit import isolated_png_still_length
from transform_keys import normalize_transform_keys

_VALUES=('startBrightnessPercent','endBrightnessPercent')
_FIELDS={'projectId','clipId','trackId','expectedRevision',*_VALUES}


def _preview(project,request):
    if (type(request) is not dict or any(type(request.get(k)) is not int
                                        or not BRIGHTNESS_PERCENT_MIN<=request[k]<=BRIGHTNESS_PERCENT_MAX for k in _VALUES)):
        return None,_error('BAD_BRIGHTNESS_KEYS_REQUEST')
    state,error=_checked_clip(project,request,_FIELDS)
    if error:return None,error
    saved,revision,clip,track,clips,assets=state
    length,error=isolated_png_still_length(saved,clip,track,clips,assets,scope_error='BRIGHTNESS_KEYS_ISOLATED_STILL_REQUIRED')
    if error:return None,error
    if request[_VALUES[0]]==request[_VALUES[1]]:return None,_error('BRIGHTNESS_KEYS_NO_CHANGE')
    return saved,{'ok':True,'kind':'brightness_keys_preview','projectId':saved['id'],'revision':revision,
                  'clipId':clip['id'],'trackId':track['id'],'durationFrames':length,
                  'interpolation':'linear',**{k:request[k] for k in _VALUES}}


def preview_brightness_keys(project,request):
    return _preview(project,request)[1]


def brightness_keys_copy(project,request,*,new_project_id):
    saved,check=_preview(project,request)
    if not check['ok']:return check
    start,end=(check[k]/100 for k in _VALUES)
    keys=normalize_transform_keys({'brightness':[{'t':0,'v':start,'ease':'linear'},{'t':1,'v':end,'ease':'linear'}]})
    return visual_fields_copy(saved,check,new_project_id,{'transformKeys':keys},'brightness_keys_copy')
