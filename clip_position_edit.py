"""Exact paired position for ordinary visual clips, no compositing."""
from clip_opacity_edit import ordinary_visual_error, visual_fields_copy
from clip_volume_edit import _checked_clip, _error
from edit_preflight import _number

POSITION_MIN=0
POSITION_MAX=1
POSITION_DEFAULT=.5
POSITION_PERCENT_MIN=0
POSITION_PERCENT_MAX=100
_FIELDS={'projectId','clipId','trackId','xPercent','yPercent','expectedRevision'}


def _preview(project,request):
    if (type(request) is not dict or any(type(request.get(k)) is not int
        or not POSITION_PERCENT_MIN<=request[k]<=POSITION_PERCENT_MAX for k in ('xPercent','yPercent'))):
        return None,_error('BAD_CLIP_POSITION_REQUEST')
    state,error=_checked_clip(project,request,_FIELDS)
    if error:
        return None,_error('BAD_CLIP_POSITION_REQUEST') if error['error']['code']=='BAD_CLIP_METADATA_REQUEST' else error
    saved,revision,clip,track,clips,assets=state
    if error:=ordinary_visual_error(saved,clip,track,clips,assets):
        if error['error']['code']=='OPACITY_COMPOSITE_UNSUPPORTED':
            error=_error('POSITION_COMPOSITE_UNSUPPORTED')
        return None,error
    x,y=(clip.get(axis,POSITION_DEFAULT) for axis in ('x','y'))
    if not all(_number(v) and POSITION_MIN<=v<=POSITION_MAX for v in (x,y)):
        return None,_error('BAD_SNAPSHOT')
    tx,ty=request['xPercent'],request['yPercent']
    if (x,y)==(tx/100,ty/100):
        return None,_error('CLIP_POSITION_NO_CHANGE')
    return saved,{'ok':True,'kind':'clip_position_preview','projectId':saved['id'],'revision':revision,
                  'clipId':clip['id'],'trackId':track['id'],'clipKind':clip['kind'],
                  'beforeXScalar':x,'beforeYScalar':y,'targetXPercent':tx,'targetYPercent':ty}


def preview_clip_position(project,request):
    return _preview(project,request)[1]


def clip_position_copy(project,request,*,new_project_id):
    saved,check=_preview(project,request)
    if not check['ok']:
        return check
    return visual_fields_copy(saved,check,new_project_id,
        {'x':check['targetXPercent']/100,'y':check['targetYPercent']/100},'clip_position_copy')
