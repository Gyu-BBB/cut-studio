"""Exact ordinary saved title color; never expose or accept title text."""
import re

from clip_opacity_edit import ordinary_visual_error
from clip_volume_edit import _checked_clip, _error, clip_fields_copy

TITLE_COLOR_PATTERN=r'#[0-9a-fA-F]{6}'
TITLE_COLOR_DEFAULT='#ffffff'


def is_title_color(value):
    return type(value) is str and re.fullmatch(TITLE_COLOR_PATTERN,value) is not None


_FIELDS={'projectId','clipId','trackId','colorHex','expectedRevision'}


def _preview(project,request):
    if (type(request) is not dict or not is_title_color(request.get('colorHex'))):
        return None,_error('BAD_TITLE_COLOR_REQUEST')
    state,error=_checked_clip(project,request,_FIELDS)
    if error:
        return None,_error('BAD_TITLE_COLOR_REQUEST') if error['error']['code']=='BAD_CLIP_METADATA_REQUEST' else error
    saved,revision,clip,track,clips,assets=state
    if error:=ordinary_visual_error(saved,clip,track,clips,assets,kinds=('text',)):
        if error['error']['code']=='OPACITY_COMPOSITE_UNSUPPORTED':
            error=_error('TITLE_COMPOSITE_UNSUPPORTED')
        return None,error
    before=clip.get('color')
    if not is_title_color(before):
        return None,_error('TITLE_COLOR_UNAVAILABLE')
    target=request['colorHex']
    if before.lower()==target.lower():
        return None,_error('TITLE_COLOR_NO_CHANGE')
    return saved,{'ok':True,'kind':'title_color_preview','projectId':saved['id'],'revision':revision,
                  'clipId':clip['id'],'trackId':track['id'],'beforeColorHex':before,'targetColorHex':target}


def preview_title_color(project,request):
    return _preview(project,request)[1]


def title_color_copy(project,request,*,new_project_id):
    saved,check=_preview(project,request)
    if not check['ok']:
        return check
    return clip_fields_copy(saved,check,new_project_id,{'color':check['targetColorHex']},'title_color_copy')
