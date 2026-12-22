"""Pure validation and private-copy builder for exact native ordinary title alignment."""
from clip_opacity_edit import ordinary_visual_error
from clip_volume_edit import _checked_clip,_error,clip_fields_copy
from title_typography import normalize

def valid(value):
    return type(value) is str and value==normalize({'textAlign':value})['textAlign']


_FIELDS={'projectId','clipId','trackId','textAlign','expectedRevision'}


def _preview(project,request):
    if type(request) is not dict or not valid(request.get('textAlign')):
        return None,_error('BAD_TITLE_ALIGNMENT_REQUEST')
    state,error=_checked_clip(project,request,_FIELDS)
    if error:
        return None,_error('BAD_TITLE_ALIGNMENT_REQUEST') if error['error']['code']=='BAD_CLIP_METADATA_REQUEST' else error
    saved,revision,clip,track,clips,assets=state
    if error:=ordinary_visual_error(saved,clip,track,clips,assets,kinds=('text',)):
        if error['error']['code']=='OPACITY_COMPOSITE_UNSUPPORTED':
            error=_error('TITLE_COMPOSITE_UNSUPPORTED')
        return None,error
    before=clip.get('textAlign')
    if not valid(before):
        return None,_error('TITLE_ALIGNMENT_UNAVAILABLE')
    target=request['textAlign']
    if before==target:
        return None,_error('TITLE_ALIGNMENT_NO_CHANGE')
    return saved,{'ok':True,'kind':'title_alignment_preview','projectId':saved['id'],'revision':revision,
                  'clipId':clip['id'],'trackId':track['id'],'beforeTextAlign':before,'targetTextAlign':target}


def preview_title_alignment(project,request):
    return _preview(project,request)[1]


def title_alignment_copy(project,request,*,new_project_id):
    saved,result=_preview(project,request)
    if not result['ok']:
        return result
    return clip_fields_copy(saved,result,new_project_id,{'textAlign':result['targetTextAlign']},'title_alignment_copy')
