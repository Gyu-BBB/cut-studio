"""Bounded ordinary clip opacity metadata preview and copy, never compositing."""
from clip_volume_edit import _checked_clip, _error
from edit_preflight import _FPS, _frame, _id, _number, _uses_transition, snapshot_revision

OPACITY_MIN=0
OPACITY_MAX=1
OPACITY_DEFAULT=1
OPACITY_PERCENT_MIN=100*OPACITY_MIN
OPACITY_PERCENT_MAX=100*OPACITY_MAX
_FIELDS={'projectId','clipId','trackId','opacityPercent','expectedRevision'}
_SPECIAL=('effects','lutId','motionKeys','transformKeys','maskKeys','maskFrameEdits','maskSimilarity','maskPath',
          'maskCompound','trackMatte','blendMode','adjustmentLayer','stabilization','layerStyle',
          'layerGloss','layerOutline','layerShadow','chromaKey','multicamGroup','linkedSource',
          'fillDocument','brushDocument','vectorDocument','regionDocument','stampDocument')


def ordinary_visual_error(saved,clip,track,clips,assets):
    """Reject nonordinary clips where a base scalar is not sufficient to describe the operation."""
    kind=clip.get('kind')
    if kind not in ('image','video') or track['type']!='visual' or track.get('role')=='caption':
        return _error('UNSUPPORTED_KIND')
    if (any(clip.get(k) for k in ('avPeerId','audioFromVideo','audioDetached','avOriginId'))
        or any(p.get('avPeerId')==clip['id'] or p.get('avOriginId')==clip['id'] for p in clips.values())):
        return _error('LINKED_MEDIA')
    if clip.get('speedCurve') or clip.get('reverseVideo') or clip.get('reverseAudio') or clip.get('ratePercent',100)!=100 or clip.get('freezeAt') is not None:
        return _error('RETIME_UNSUPPORTED')
    aid=clip.get('assetId')
    asset=assets.get(aid) if _id(aid) else None
    if not asset or asset.get('type')!=kind:
        return _error('CLIP_VISUAL_UNAVAILABLE')
    if (saved.get('trackAdjustment') or saved.get('trackColorAdjustment') or any(clip.get(k) for k in _SPECIAL) or clip.get('maskShape','none')!='none'
        or clip.get('endX') is not None or clip.get('endY') is not None
        or any(not _number(clip.get(k,0)) or clip.get(k,0)!=0 for k in ('fadeIn','fadeOut'))):
        return _error('OPACITY_COMPOSITE_UNSUPPORTED')
    tid=track['id']
    for peer in clips.values():
        matte=peer.get('trackMatte')
        if isinstance(matte,dict) and matte.get('track')==tid:
            return _error('OPACITY_COMPOSITE_UNSUPPORTED')
    fps=saved.get('fps')
    if type(fps) is not int or fps not in _FPS:
        return _error('BAD_SNAPSHOT')
    start,length=(_frame(clip.get(k),fps) for k in ('start','duration'))
    if start is None or length is None or length<1:
        return _error('BAD_SNAPSHOT')
    if _uses_transition(clip,clips.values(),fps,start,start+length):
        return _error('TRANSITION_UNSUPPORTED')
    for peer in clips.values():
        if peer is clip or peer.get('trackId')!=tid:
            continue
        begin,span=(_frame(peer.get(k),fps) for k in ('start','duration'))
        if begin is None or span is None or span<1:
            return _error('BAD_SNAPSHOT')
        if start<begin+span and begin<start+length:
            return _error('OPACITY_COMPOSITE_UNSUPPORTED')
    return None


def _preview(project,request):
    if (type(request) is not dict or type(request.get('opacityPercent')) is not int
        or not OPACITY_PERCENT_MIN<=request['opacityPercent']<=OPACITY_PERCENT_MAX):
        return None,_error('BAD_CLIP_OPACITY_REQUEST')
    state,error=_checked_clip(project,request,_FIELDS)
    if error:
        return None,_error('BAD_CLIP_OPACITY_REQUEST') if error['error']['code']=='BAD_CLIP_METADATA_REQUEST' else error
    saved,revision,clip,track,clips,assets=state
    if error:=ordinary_visual_error(saved,clip,track,clips,assets):
        return None,error
    kind=clip['kind']
    tid=track['id']
    before=clip.get('opacity',OPACITY_DEFAULT)
    if not _number(before) or not OPACITY_MIN<=before<=OPACITY_MAX:
        return None,_error('BAD_SNAPSHOT')
    target=request['opacityPercent']
    if before==target/100:
        return None,_error('CLIP_OPACITY_NO_CHANGE')
    return saved,{'ok':True,'kind':'clip_opacity_preview','projectId':saved['id'],'revision':revision,
                  'clipId':clip['id'],'trackId':tid,'clipKind':kind,'beforeOpacityScalar':before,
                  'targetOpacityPercent':target}


def preview_clip_opacity(project,request):
    return _preview(project,request)[1]


def clip_opacity_copy(project,request,*,new_project_id):
    saved,check=_preview(project,request)
    if not check['ok']:
        return check
    return visual_scalar_copy(saved,check,new_project_id,'opacity',check['targetOpacityPercent']/100,'clip_opacity_copy')


def visual_scalar_copy(saved,check,new_project_id,field,value,copy_kind):
    return visual_fields_copy(saved,check,new_project_id,{field:value},copy_kind)


def visual_fields_copy(saved,check,new_project_id,fields,copy_kind):
    if not _id(new_project_id):
        return _error('BAD_COPY_IDS')
    from edit_split_copy import _reserved_ids
    if new_project_id in _reserved_ids(saved):
        return _error('ID_COLLISION')
    saved['id']=new_project_id
    clip=next(c for c in saved['clips'] if c['id']==check['clipId'])
    clip.update(fields)
    try:
        revision=snapshot_revision(saved)
    except (ValueError,RecursionError,OverflowError):
        return _error('COPY_TOO_LARGE')
    return check|{'kind':copy_kind,'sourceProjectId':check['projectId'],
                  'sourceRevision':check['revision'],'projectId':new_project_id,'revision':revision,'project':saved}
