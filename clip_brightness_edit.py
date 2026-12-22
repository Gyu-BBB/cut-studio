"""Exact native brightness scalar for ordinary visuals; not exposure or grading."""
from clip_opacity_edit import ordinary_visual_error, visual_scalar_copy
from clip_volume_edit import _checked_clip, _error
from edit_preflight import _number

BRIGHTNESS_MIN=-.5
BRIGHTNESS_MAX=.5
BRIGHTNESS_DEFAULT=0
BRIGHTNESS_PERCENT_MIN=-50
BRIGHTNESS_PERCENT_MAX=50
_FIELDS={'projectId','clipId','trackId','brightnessPercent','expectedRevision'}


def _preview(project,request):
    if (type(request) is not dict or type(request.get('brightnessPercent')) is not int
        or not BRIGHTNESS_PERCENT_MIN<=request['brightnessPercent']<=BRIGHTNESS_PERCENT_MAX):
        return None,_error('BAD_CLIP_BRIGHTNESS_REQUEST')
    state,error=_checked_clip(project,request,_FIELDS)
    if error:
        return None,_error('BAD_CLIP_BRIGHTNESS_REQUEST') if error['error']['code']=='BAD_CLIP_METADATA_REQUEST' else error
    saved,revision,clip,track,clips,assets=state
    if error:=ordinary_visual_error(saved,clip,track,clips,assets):
        if error['error']['code']=='OPACITY_COMPOSITE_UNSUPPORTED':
            error=_error('BRIGHTNESS_COMPOSITE_UNSUPPORTED')
        return None,error
    before=clip.get('brightness',BRIGHTNESS_DEFAULT)
    if not _number(before) or not BRIGHTNESS_MIN<=before<=BRIGHTNESS_MAX:
        return None,_error('BAD_SNAPSHOT')
    target=request['brightnessPercent']
    if before==target/100:
        return None,_error('CLIP_BRIGHTNESS_NO_CHANGE')
    return saved,{'ok':True,'kind':'clip_brightness_preview','projectId':saved['id'],'revision':revision,
                  'clipId':clip['id'],'trackId':track['id'],'clipKind':clip['kind'],
                  'beforeBrightnessScalar':before,'targetBrightnessPercent':target}


def preview_clip_brightness(project,request):
    return _preview(project,request)[1]


def clip_brightness_copy(project,request,*,new_project_id):
    saved,check=_preview(project,request)
    if not check['ok']:
        return check
    return visual_scalar_copy(saved,check,new_project_id,'brightness',
                              check['targetBrightnessPercent']/100,'clip_brightness_copy')
