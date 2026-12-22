"""Revision-pinned native transitions on existing ordinary two-clip overlaps."""
import math

from clip_opacity_edit import ordinary_visual_error
from clip_volume_edit import _checked_clip, _error, clip_fields_copy
from edit_preflight import _FPS, _frame, _id, _number
from transitions import MATCH, SPATIAL, active_transition, motion_match_supported, normalize_transition

MAX_DISSOLVE_FRAMES=480
MATCH_OFFSET_PERCENT=15
MATCH_MCP_MAX_FRAMES=16
_FIELDS={'projectId','clipId','trackId','fromClipId','durationFrames','expectedRevision'}
_DEFAULTS={'x':.5,'y':.5,'scale':1,'rotation':0,'opacity':1,'brightness':0,'saturation':1,'contrast':1,
           'cropLeft':0,'cropRight':0,'cropTop':0,'cropBottom':0}


WIPE_KINDS=('wipeLeft','wipeRight','wipeUp','wipeDown')
SPATIAL_TRANSITION_KINDS=tuple(sorted(SPATIAL))
COLOR_DIP_KINDS=('dipBlack','dipWhite')
_MODES={'WIPE':WIPE_KINDS,'SPATIAL_TRANSITION':SPATIAL_TRANSITION_KINDS,'COLOR_DIP':COLOR_DIP_KINDS}


def _preview(project,request,*,label="DISSOLVE"):
    explicit=label in _MODES
    match=label=='MOTION_MATCH'
    kind=request.get('transitionKind') if explicit and type(request) is dict else 'dissolve'
    if match:kind=MATCH
    if explicit and kind not in _MODES[label]:
        return None,None,_error(f'BAD_{label}_KIND')

    if (type(request) is not dict or not _id(request.get('fromClipId'))
        or type(request.get('durationFrames')) is not int or not 1<=request['durationFrames']<=MAX_DISSOLVE_FRAMES):
        return None,None,_error(f'BAD_{label}_REQUEST')
    offsets=('dxPercent','dyPercent')
    if match and (any(type(request.get(k)) is not int or not -MATCH_OFFSET_PERCENT<=request[k]<=MATCH_OFFSET_PERCENT for k in offsets)
                  or not any(request[k] for k in offsets)):
        return None,None,_error('BAD_MOTION_MATCH_OFFSET')
    extra={"transitionKind"} if explicit else set(offsets) if match else set()
    state,error=_checked_clip(project,request,_FIELDS|extra)
    if error:return None,None,error
    saved,revision,incoming,track,clips,assets=state
    old=clips.get(request['fromClipId'])
    if (old is None or old is incoming or old.get('trackId')!=track['id']
        or list(clips).index(old['id'])>=list(clips).index(incoming['id'])
        or track.get('muted') or track.get('hidden') or track.get('enabled',True) is not True):
        return None,None,_error(f'{label}_PAIR_UNAVAILABLE')
    fps=saved.get('fps')
    if type(fps) is not int or fps not in _FPS:return None,None,_error('BAD_SNAPSHOT')
    windows=[]
    for clip,peer in ((old,incoming),(incoming,old)):
        if (clip.get('transition') is not None or clip.get('frameInterpolation')
            or any(clip.get(k,v)!=v for k,v in _DEFAULTS.items())
            or any(other.get(k)==clip['id'] for other in clips.values() for k in ('avPeerId','avOriginId'))):
            return None,None,_error(f'{label}_COMPOSITE_UNSUPPORTED')
        if error:=ordinary_visual_error(saved,clip,track,{cid:c for cid,c in clips.items() if cid!=peer['id']},assets):
            return None,None,error
        start,length,source=(_frame(clip.get(k),fps) for k in ('start','duration','sourceIn'))
        if source is None or clip['kind']=='image' and source!=0:
            return None,None,_error('SOURCE_WINDOW_INVALID')
        asset=assets[clip['assetId']]
        duration=asset.get('duration')
        name=asset.get('name','')
        width,height=(saved.get(k) for k in ('width','height'))
        source_width,source_height=(asset.get(k) for k in ('width','height'))
        if (type(name) is not str or not name.lower().endswith(('.mp4',) if clip['kind']=='video' else ('.jpg','.jpeg'))
            or any(type(v) is not int or v<=0 for v in (width,height,source_width,source_height))
            or source_width*height!=source_height*width or asset.get('previewUrl')):
            return None,None,_error(f'{label}_OPAQUE_MEDIA_REQUIRED')
        if clip['kind']=='video' and (not _number(duration) or not 0<duration<=10**7
                                    or source+length>math.floor(duration*fps+1e-6)):
            return None,None,_error('SOURCE_WINDOW_INVALID')
        windows.append((start,length))
    (old_start,old_length),(start,length)=windows
    overlap=old_start+old_length-start
    target=request['durationFrames']
    if not old_start<start or not 1<=target<=overlap<=min(8*fps,length):
        return None,None,_error(f'{label}_OVERLAP_RANGE')
    for peer in clips.values():
        if peer is old or peer is incoming or peer.get('kind')=='audio':continue
        begin,span=(_frame(peer.get(k),fps) for k in ('start','duration'))
        if begin is None or span is None or start<begin+span and begin<start+overlap:
            return None,None,_error(f'{label}_COMPOSITE_UNSUPPORTED')
    if match:
        width,height=saved['width'],saved['height']
        if (target>MATCH_MCP_MAX_FRAMES or not .25<=target/fps<=2 or width*height>1280*720
            or any(c['kind']!='image' for c in (old,incoming))
            or not motion_match_supported(incoming,old,assets,width,height)):
            return None,None,_error('MOTION_MATCH_SCOPE')
    # Match the native UI: round duration and source overlap separately to eight decimals.
    duration=round(target/fps,8)
    seconds=round(old['start']+old['duration']-incoming['start'],8)
    event=normalize_transition({'kind':kind,'fromId':old['id'],'duration':min(seconds,duration),
                                **({'overlapDuration':seconds} if target!=overlap else {}),
                                **({'dx':request['dxPercent']/100,'dy':request['dyPercent']/100} if match else {})})
    if not event or not active_transition(dict(incoming,transition=event),list(clips.values())):
        return None,None,_error(f'{label}_NATIVE_REJECTED')
    return saved,event,{'ok':True,'kind':f'{label.lower()}_preview','projectId':saved['id'],'revision':revision,
                       'clipId':incoming['id'],'fromClipId':old['id'],'trackId':track['id'],'fps':fps,
                       'durationFrames':target,'overlapFrames':overlap,'startFrame':start,
                       **({'transitionKind':kind} if explicit else {}),
                       **({k:request[k] for k in offsets} if match else {})}


def preview_dissolve(project,request):
    return _preview(project,request)[2]


def dissolve_copy(project,request,*,new_project_id):
    saved,event,check=_preview(project,request)
    return clip_fields_copy(saved,check,new_project_id,{'transition':event,'fadeIn':0},'dissolve_copy') if check['ok'] else check



def preview_wipe(project,request):
    return _preview(project,request,label="WIPE")[2]


def wipe_copy(project,request,*,new_project_id):
    saved,event,check=_preview(project,request,label="WIPE")
    return clip_fields_copy(saved,check,new_project_id,{'transition':event,'fadeIn':0},'wipe_copy') if check['ok'] else check


def preview_spatial_transition(project,request):
    return _preview(project,request,label="SPATIAL_TRANSITION")[2]


def spatial_transition_copy(project,request,*,new_project_id):
    saved,event,check=_preview(project,request,label="SPATIAL_TRANSITION")
    return clip_fields_copy(saved,check,new_project_id,{'transition':event,'fadeIn':0},'spatial_transition_copy') if check['ok'] else check


def preview_color_dip(project,request):
    return _preview(project,request,label="COLOR_DIP")[2]


def color_dip_copy(project,request,*,new_project_id):
    saved,event,check=_preview(project,request,label="COLOR_DIP")
    return clip_fields_copy(saved,check,new_project_id,{'transition':event,'fadeIn':0},'color_dip_copy') if check['ok'] else check


def preview_motion_match(project,request):
    return _preview(project,request,label="MOTION_MATCH")[2]


def motion_match_copy(project,request,*,new_project_id):
    saved,event,check=_preview(project,request,label="MOTION_MATCH")
    return clip_fields_copy(saved,check,new_project_id,{'transition':event,'fadeIn':0},'motion_match_copy') if check['ok'] else check
