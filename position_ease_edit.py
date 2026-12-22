"""Change one native easing on an existing two-key position segment."""
from clip_opacity_edit import visual_fields_copy
from clip_volume_edit import _checked_clip, _error
from motion import EASES, normalize_motion
from position_keys_edit import _neutral_still_length

POSITION_EASES=tuple(sorted(EASES))
_FIELDS={'projectId','clipId','trackId','easing','expectedRevision'}


def _preview(project,request):
    if type(request) is not dict or request.get('easing') not in POSITION_EASES:
        return None,None,_error('BAD_POSITION_EASE_MODE')
    state,error=_checked_clip(project,request,_FIELDS)
    if error:return None,None,error
    saved,revision,clip,track,clips,assets=state
    raw=clip.get('motionKeys')
    keys=normalize_motion(raw)
    if (len(keys)!=2 or raw!=keys or [key['t'] for key in keys]!=[0,1]
        or any(set(key)!={'t','x','y','ease'} or key['ease'] not in POSITION_EASES for key in keys)
        or any(type(raw[i][k]) not in (int,float) for i in range(2) for k in ('t','x','y'))
        or (keys[0]['x'],keys[0]['y'])==(keys[1]['x'],keys[1]['y'])):
        return None,None,_error('POSITION_EASE_EXISTING_PATH_REQUIRED')
    neutral={k:v for k,v in clip.items() if k!='motionKeys'}
    length,error=_neutral_still_length(saved,neutral,track,clips|{clip['id']:neutral},assets)
    if error:return None,None,error
    before,target=keys[0]['ease'],request['easing']
    if before==target:return None,None,_error('POSITION_EASE_NO_CHANGE')
    keys[0]['ease']=target
    return saved,keys,{'ok':True,'kind':'position_ease_preview','projectId':saved['id'],'revision':revision,
                       'clipId':clip['id'],'trackId':track['id'],'durationFrames':length,
                       'beforeEasing':before,'targetEasing':target}


def preview_position_ease(project,request):
    return _preview(project,request)[2]


def position_ease_copy(project,request,*,new_project_id):
    saved,keys,check=_preview(project,request)
    return visual_fields_copy(saved,check,new_project_id,{'motionKeys':keys},'position_ease_copy') if check['ok'] else check
