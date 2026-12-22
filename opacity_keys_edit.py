"""Two verified native linear opacity keys on one isolated ordinary PNG still."""
from clip_opacity_edit import visual_fields_copy
from clip_volume_edit import _checked_clip, _error
from position_keys_edit import _neutral_still_length
from transform_keys import normalize_transform_keys

_VALUES=('startOpacityPercent','endOpacityPercent')
_FIELDS={'projectId','clipId','trackId','expectedRevision',*_VALUES}


def isolated_png_still_length(saved,clip,track,clips,assets,*,scope_error):
    length,error=_neutral_still_length(saved,clip,track,clips,assets)
    if error:return None,error
    asset=assets[clip['assetId']]
    name=asset.get('name')
    if (len(clips)!=1 or type(name) is not str or not name.lower().endswith('.png')
        or type(asset.get('width')) is not int or not 1<=asset['width']<=1280
        or type(asset.get('height')) is not int or not 1<=asset['height']<=720
        or asset.get('previewUrl') or asset.get('hasAudio') is not False
        or clip.get('transition') is not None):
        return None,_error(scope_error)
    return length,None


def _preview(project,request):
    if (type(request) is not dict or any(type(request.get(k)) is not int
                                        or not 0<=request[k]<=100 for k in _VALUES)):
        return None,_error('BAD_OPACITY_KEYS_REQUEST')
    state,error=_checked_clip(project,request,_FIELDS)
    if error:return None,error
    saved,revision,clip,track,clips,assets=state
    length,error=isolated_png_still_length(saved,clip,track,clips,assets,scope_error='OPACITY_KEYS_ISOLATED_STILL_REQUIRED')
    if error:return None,error
    if request[_VALUES[0]]==request[_VALUES[1]]:return None,_error('OPACITY_KEYS_NO_CHANGE')
    return saved,{'ok':True,'kind':'opacity_keys_preview','projectId':saved['id'],'revision':revision,
                  'clipId':clip['id'],'trackId':track['id'],'durationFrames':length,
                  'interpolation':'linear',**{k:request[k] for k in _VALUES}}


def preview_opacity_keys(project,request):
    return _preview(project,request)[1]


def opacity_keys_copy(project,request,*,new_project_id):
    saved,check=_preview(project,request)
    if not check['ok']:return check
    start,end=(check[k]/100 for k in _VALUES)
    keys=normalize_transform_keys({'opacity':[{'t':0,'v':start,'ease':'linear'},{'t':1,'v':end,'ease':'linear'}]})
    return visual_fields_copy(saved,check,new_project_id,{'transformKeys':keys},'opacity_keys_copy')
