"""Exact ordinary saved title font size; never expose or accept title text."""
from clip_opacity_edit import ordinary_visual_error
from clip_volume_edit import _checked_clip, _error, clip_fields_copy

FONT_SIZE_MIN=16
FONT_SIZE_MAX=240
NATIVE_FONT_SIZE_DEFAULT=90
_FIELDS={'projectId','clipId','trackId','fontSizePx','expectedRevision'}


def _preview(project,request):
    if (type(request) is not dict or type(request.get('fontSizePx')) is not int
        or not FONT_SIZE_MIN<=request['fontSizePx']<=FONT_SIZE_MAX):
        return None,_error('BAD_TITLE_SIZE_REQUEST')
    state,error=_checked_clip(project,request,_FIELDS)
    if error:
        return None,_error('BAD_TITLE_SIZE_REQUEST') if error['error']['code']=='BAD_CLIP_METADATA_REQUEST' else error
    saved,revision,clip,track,clips,assets=state
    if error:=ordinary_visual_error(saved,clip,track,clips,assets,kinds=('text',)):
        if error['error']['code']=='OPACITY_COMPOSITE_UNSUPPORTED':
            error=_error('TITLE_COMPOSITE_UNSUPPORTED')
        return None,error
    # The browser's insert-title and persisted normalizer have different
    # defaults. Require saved native size, never guess from the title text.
    before=clip.get('fontSize')
    if type(before) is not int or not FONT_SIZE_MIN<=before<=FONT_SIZE_MAX:
        return None,_error('TITLE_SIZE_UNAVAILABLE')
    target=request['fontSizePx']
    if before==target:
        return None,_error('TITLE_SIZE_NO_CHANGE')
    return saved,{'ok':True,'kind':'title_size_preview','projectId':saved['id'],'revision':revision,
                  'clipId':clip['id'],'trackId':track['id'],'beforeFontSizePx':before,'targetFontSizePx':target}


def preview_title_size(project,request):
    return _preview(project,request)[1]


def title_size_copy(project,request,*,new_project_id):
    saved,check=_preview(project,request)
    if not check['ok']:
        return check
    return clip_fields_copy(saved,check,new_project_id,{'fontSize':check['targetFontSizePx']},'title_size_copy')
