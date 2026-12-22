"""MSK-11 add only an alpha matte from an already hidden separate PNG track."""
from uuid import uuid4

from clip_opacity_edit import ordinary_visual_error
from clip_volume_edit import _checked_clip,_error,clip_fields_copy
from edit_preflight import _frame,_number
from mcp_read_store import REVISION,ReadFault,_id
from mcp_split_copy_store import PrivateApprovedCopyPublisher,_validated_result
from track_matte import sources

_FIELDS={'projectId','clipId','trackId','matteClipId','matteTrackId','expectedRevision'}
_NEUTRAL={'x':.5,'y':.5,'scale':1,'rotation':0,'opacity':1,'brightness':0,'saturation':1,'contrast':1,
          'cropLeft':0,'cropRight':0,'cropTop':0,'cropBottom':0}


def _preview(project,request):
    if type(request) is not dict or not all(_id(request.get(k)) for k in ('matteClipId','matteTrackId')):
        return None,None,_error('BAD_TRACK_ALPHA_ADD_REQUEST')
    state,error=_checked_clip(project,request,_FIELDS)
    if error:return None,None,error
    saved,revision,target,track,clips,assets=state
    matte=clips.get(request['matteClipId'])
    matte_track=next((t for t in saved['tracks'] if t['id']==request['matteTrackId']),None)
    if (len(clips)!=2 or len(saved['tracks'])!=2 or not matte or matte is target or not matte_track
        or matte.get('trackId')!=matte_track['id'] or track['id']==matte_track['id']
        or track.get('muted',False) is not False or track.get('hidden',False) is not False
        or matte_track.get('muted') is not True or matte_track.get('locked',False) is not False):
        return None,None,_error('TRACK_ALPHA_ADD_ISOLATED_MUTED_SOURCE_REQUIRED')
    if any(type(saved.get(k)) is not int or not 1<=saved[k]<=limit for k,limit in (('width',1280),('height',720))):
        return None,None,_error('TRACK_ALPHA_ADD_SCOPE')
    fps=saved.get('fps')
    bounds=[]
    for clip,tr in ((target,track),(matte,matte_track)):
        if (clip.get('maskShape','none')!='none' or clip.get('maskInvert',False) is not False
            or not _number(clip.get('maskFeather',0)) or clip.get('maskFeather',0)!=0
            or any(clip.get(key) is not None for key in
                   ('maskPath','maskCompound','maskKeys','maskFrameEdits','maskSimilarity','maskSourceSpan','trackMatte'))):
            return None,None,_error('TRACK_ALPHA_ADD_EXISTING_MASK')
        if error:=ordinary_visual_error(saved,clip,tr,clips,assets,kinds=('image',)):
            return None,None,error
        if (any(not _number(clip.get(k,v)) or clip.get(k,v)!=v for k,v in _NEUTRAL.items())
            or clip.get('sourceIn',0)!=0 or clip.get('transition') is not None or clip.get('frameInterpolation')):
            return None,None,_error('TRACK_ALPHA_ADD_SCOPE')
        asset=assets[clip['assetId']]
        name=asset.get('name'); color=asset.get('sourceColor')
        if (type(name) is not str or not name.lower().endswith('.png') or asset.get('hasAudio') is not False
            or asset.get('previewUrl') or asset.get('nativeHdr10')
            or (isinstance(color,dict) and color.get('color_transfer') in ('smpte2084','arib-std-b67'))
            or any(type(asset.get(k)) is not int or not 1<=asset[k]<=limit
                   for k,limit in (('width',1280),('height',720)))
            or asset['width']*saved['height']!=asset['height']*saved['width']):
            return None,None,_error('TRACK_ALPHA_ADD_SCOPE')
        begin,length=(_frame(clip[k],fps) for k in ('start','duration'))
        bounds.append((begin,length))
    if bounds[0]!=bounds[1] or not 2<=bounds[0][1]<=60 or matte['assetId']==target['assetId']:
        return None,None,_error('TRACK_ALPHA_ADD_SCOPE')
    native={'track':matte_track['id'],'mode':'alpha'}
    staged=saved|{'tracks':[{'muted':False}|t for t in saved['tracks']],
                  'clips':[target|{'trackMatte':native} if c is target else c for c in clips.values()]}
    try:ref,mappings=sources(staged)
    except ValueError:return None,None,_error('TRACK_ALPHA_ADD_NATIVE_REJECTED')
    if ref!={matte_track['id']} or mappings!={target['id']:matte['assetId']}:
        return None,None,_error('TRACK_ALPHA_ADD_NATIVE_REJECTED')
    return saved,native,{'ok':True,'kind':'track_alpha_add_preview','projectId':saved['id'],'revision':revision,
                         'clipId':target['id'],'trackId':track['id'],'matteClipId':matte['id'],'matteTrackId':matte_track['id'],
                         'durationFrames':bounds[0][1],'channel':'alpha','filesVerified':False}


def preview_track_alpha_add(project,request):
    return _preview(project,request)[2]


def track_alpha_add_copy(project,request,*,new_project_id):
    saved,native,check=_preview(project,request)
    return clip_fields_copy(saved,check,new_project_id,{'trackMatte':native},'track_alpha_add_copy') if check['ok'] else check


def checked_request(project_id,clip_id,track_id,matte_clip_id,matte_track_id,expected_revision):
    for ident in (project_id,clip_id,track_id,matte_clip_id,matte_track_id):_id(ident)
    if type(expected_revision) is not str or not REVISION.fullmatch(expected_revision):
        raise ReadFault('INVALID_REVISION')
    return {'projectId':project_id,'clipId':clip_id,'trackId':track_id,'matteClipId':matte_clip_id,
            'matteTrackId':matte_track_id,'expectedRevision':expected_revision}


def preview_saved(store,project_id,clip_id,track_id,matte_clip_id,matte_track_id,expected_revision):
    request=checked_request(project_id,clip_id,track_id,matte_clip_id,matte_track_id,expected_revision)
    with store._lock:
        summary,_,_,project=store._read(project_id,include_project=True)
    if summary['revision']!=expected_revision:raise ReadFault('REVISION_MISMATCH')
    check=preview_track_alpha_add(project,request)
    if not check['ok']:raise ReadFault(check['error']['code'])
    return check


class ApprovedTrackAlphaAddCopyStore(PrivateApprovedCopyPublisher):
    """Private alpha-only addition, never replacing any existing mask."""

    def __init__(self,data_root,approval):
        try:checked_request(*approval)
        except ReadFault:raise ReadFault('INVALID_TRACK_ALPHA_ADD_COPY_APPROVAL') from None
        super().__init__(data_root)
        try:self._ensure_publisher_private()
        except ReadFault:
            self.close()
            raise
        self._approval=approval
        self._used=False

    def apply(self,project_id,clip_id,track_id,matte_clip_id,matte_track_id,expected_revision):
        if (project_id,clip_id,track_id,matte_clip_id,matte_track_id,expected_revision)!=self._approval:
            raise ReadFault('TRACK_ALPHA_ADD_NOT_APPROVED')
        request=checked_request(project_id,clip_id,track_id,matte_clip_id,matte_track_id,expected_revision)
        with self._lock:
            if self._used:raise ReadFault('APPROVAL_ALREADY_USED')
            self._ensure_publisher_private()
            summary,_,_,project=self._read(project_id,include_project=True)
            if summary['revision']!=expected_revision:raise ReadFault('REVISION_MISMATCH')
            result,payload=_validated_result(track_alpha_add_copy(project,request,new_project_id=uuid4().hex))
            self._publish(payload,result['projectId'],project_id,expected_revision)
            return {k:v for k,v in result.items() if k!='project'}
