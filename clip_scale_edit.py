"""Exact native uniform scale scalar for ordinary visual clips."""
from clip_opacity_edit import ordinary_visual_error, visual_scalar_copy
from clip_volume_edit import _checked_clip, _error
from edit_preflight import _number

SCALE_MIN=.05
SCALE_MAX=4
SCALE_DEFAULT=1
SCALE_PERCENT_MIN=5
SCALE_PERCENT_MAX=400
_FIELDS={'projectId','clipId','trackId','scalePercent','expectedRevision'}


def _preview(project,request):
    if (type(request) is not dict or type(request.get('scalePercent')) is not int
        or not SCALE_PERCENT_MIN<=request['scalePercent']<=SCALE_PERCENT_MAX):
        return None,_error('BAD_CLIP_SCALE_REQUEST')
    state,error=_checked_clip(project,request,_FIELDS)
    if error:
        return None,_error('BAD_CLIP_SCALE_REQUEST') if error['error']['code']=='BAD_CLIP_METADATA_REQUEST' else error
    saved,revision,clip,track,clips,assets=state
    if error:=ordinary_visual_error(saved,clip,track,clips,assets):
        if error['error']['code']=='OPACITY_COMPOSITE_UNSUPPORTED':
            error=_error('SCALE_COMPOSITE_UNSUPPORTED')
        return None,error
    before=clip.get('scale',SCALE_DEFAULT)
    if not _number(before) or not SCALE_MIN<=before<=SCALE_MAX:
        return None,_error('BAD_SNAPSHOT')
    target=request['scalePercent']
    if before==target/100:
        return None,_error('CLIP_SCALE_NO_CHANGE')
    return saved,{'ok':True,'kind':'clip_scale_preview','projectId':saved['id'],'revision':revision,
                  'clipId':clip['id'],'trackId':track['id'],'clipKind':clip['kind'],
                  'beforeScaleScalar':before,'targetScalePercent':target}


def preview_clip_scale(project,request):
    return _preview(project,request)[1]


def clip_scale_copy(project,request,*,new_project_id):
    saved,check=_preview(project,request)
    if not check['ok']:
        return check
    return visual_scalar_copy(saved,check,new_project_id,'scale',
                              check['targetScalePercent']/100,'clip_scale_copy')
