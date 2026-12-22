"""Precisely reselect one saved native video cut's angle in an approved copy."""
import math
from uuid import uuid4

import multicam_group
from clip_volume_edit import _checked_clip, clip_fields_copy
from mcp_read_store import ProjectStore, REVISION, ReadFault, _id, _score
from mcp_split_copy_store import PrivateApprovedCopyPublisher, _validated_result

FIELDS={'projectId','clipId','trackId','angle','expectedRevision'}


def _arguments(project_id,clip_id,track_id,angle,revision):
    for k in (project_id,clip_id,track_id):_id(k)
    if type(angle) is not int or not 1<=angle<=4 or not isinstance(revision,str) or not REVISION.fullmatch(revision):
        raise ReadFault('INVALID_MULTICAM_ANGLE_REQUEST')


def _review(store,project_id,clip_id,track_id,angle,revision):
    _arguments(project_id,clip_id,track_id,angle,revision)
    summary,_,_,project=store._read(project_id,include_project=True)
    if summary['revision']!=revision:
        raise ReadFault('REVISION_MISMATCH')
    state,error=_checked_clip(project,{'projectId':project_id,'clipId':clip_id,'trackId':track_id,
        'angle':angle,'expectedRevision':revision},FIELDS)
    if error:raise ReadFault(error['error']['code'])
    saved,_,clip,track,clips,assets=state
    fps=summary['fps']
    if (clip['kind']!='video' or track['type']!='visual' or track.get('muted') or track.get('role')=='caption'
        or clip.get('ratePercent',100)!=100 or clip.get('freezeAt') is not None or clip.get('volume',1) not in (0,1)
        or any(clip.get(k) for k in ('speedCurve','reverseVideo','reverseAudio','audioDetached','avPeerId','avOriginId',
            'audioFromVideo','maskKeys','maskFrameEdits','maskSimilarity','stabilization','frameInterpolation',
            'linkedSource','audioCrossfade','frei0rStillInvert','frei0rVideoInvert'))
        or any(c.get('avPeerId')==clip_id for c in clips.values())):
        raise ReadFault('MULTICAM_ANGLE_SCOPE')
    raw=clip.get('multicamGroup')
    try:
        group=multicam_group.normalize(raw,clip.get('assetId'),assets,fps)
        for item in group['angles']:
            asset=assets[item['assetId']]
            duration=asset.get('duration')
            if (type(duration) not in (int,float) or not math.isfinite(duration) or not 0<duration<=10**7
                or type(asset.get('hasAudio')) is not bool):
                raise ValueError()
    except (ValueError,OverflowError,TypeError,KeyError):
        raise ReadFault('MULTICAM_ANGLE_GROUP_UNSUPPORTED') from None
    for other in clips.values():
        other_group=other.get('multicamGroup')
        if isinstance(other_group,dict) and other_group.get('groupId')==group['groupId'] and other_group!=group:
            raise ReadFault('MULTICAM_ANGLE_GROUP_INCONSISTENT')
    if angle>len(group['angles']):
        raise ReadFault('MULTICAM_ANGLE_UNKNOWN')
    current_index=next(i for i,row in enumerate(group['angles']) if row['assetId']==clip['assetId'])
    if angle==current_index+1:
        raise ReadFault('MULTICAM_ANGLE_NO_CHANGE')
    current=group['angles'][current_index]
    candidate=group['angles'][angle-1]
    beginning=_score(clip['start'],fps,1800)
    length=_score(clip['duration'],fps,1800)
    source_in=_score(clip['sourceIn'],fps,10**7)
    shared_frame=source_in-current['offsetFrame']
    target_in=candidate['offsetFrame']+shared_frame
    current_limit=math.floor(assets[current['assetId']]['duration']*fps+1e-7)
    target_limit=math.floor(assets[candidate['assetId']]['duration']*fps+1e-7)
    if shared_frame<0 or source_in+length>current_limit or target_in+length>target_limit:
        raise ReadFault('MULTICAM_ANGLE_SOURCE_RANGE')
    preview={'ok':True,'kind':'multicam_angle_preview','projectId':project_id,'revision':revision,
        'clipId':clip_id,'trackId':track_id,'fps':fps,'previousAngle':current_index+1,'newAngle':angle,
        'startFrame':beginning,'endFrameExclusive':beginning+length,'sourceInFrame':source_in,
        'targetSourceInFrame':target_in,'targetSourceOutFrameExclusive':target_in+length}
    return saved,preview,{'assetId':candidate['assetId'],'sourceIn':target_in/fps}


class MulticamAnglePreviewStore(ProjectStore):
    def preview_multicam_angle(self,project_id,clip_id,track_id,angle,expected_revision):
        with self._lock:
            _,result,_=_review(self,project_id,clip_id,track_id,angle,expected_revision)
            if self._read(project_id)[0]['revision']!=expected_revision:
                raise ReadFault('REVISION_MISMATCH')
            return result


class ApprovedMulticamAngleStore(PrivateApprovedCopyPublisher,MulticamAnglePreviewStore):
    def __init__(self,root,approval):
        _arguments(*approval)
        super().__init__(root)
        try:self._ensure_publisher_private()
        except ReadFault:
            self.close()
            raise
        self.approval=approval
        self._used=False

    def apply_approved_multicam_angle_copy(self,project_id,clip_id,track_id,angle,expected_revision):
        _arguments(project_id,clip_id,track_id,angle,expected_revision)
        if (project_id,clip_id,track_id,angle,expected_revision)!=self.approval:
            raise ReadFault('MULTICAM_ANGLE_NOT_APPROVED')
        with self._lock:
            if self._used:raise ReadFault('APPROVAL_ALREADY_USED')
            self._ensure_publisher_private()
            saved,preview,patch=_review(self,*self.approval)
            result,payload=_validated_result(clip_fields_copy(saved,preview,uuid4().hex,patch,'multicam_angle_copy'))
            self._publish(payload,result['projectId'],project_id,expected_revision)
            return {key:value for key,value in result.items() if key!='project'}
