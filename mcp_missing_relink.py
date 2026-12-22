"""Explicit saved missing-video relink using only pinned registration metadata."""
import math
import os
from uuid import uuid4

from edit_preflight import snapshot_revision
from edit_split_copy import _reserved_ids
from mcp_range_plan_store import _ordinary, _source_metadata, _technical_fields
from mcp_read_store import REVISION, ReadFault, _id
from mcp_ripple_delete import ordinary_ripple_clip
from mcp_shot_assembly import _inventory
from mcp_split_copy_store import PrivateApprovedCopyPublisher, _ensure_private_directory, _validated_result

DEPENDENT_FIELDS=('multicamGroup','regionDocument','linkedSource','stampDocument',
                  'audioDetached','audioFromVideo','avPeerId','avOriginId','stabilization',
                  'trackMatte','lutId','pluginId','effects','motionKeys','transformKeys',
                  'maskKeys','maskFrameEdits','maskSourceSpan','reverseVideo','speedCurve',
                  'frameInterpolation','transition','audioCrossfade','audioFX')


def _validate(project_id,missing_asset_id,replacement_asset_id,expected_revision):
    for key in (project_id,missing_asset_id,replacement_asset_id):_id(key)
    if missing_asset_id==replacement_asset_id:raise ReadFault('RELINK_DISTINCT_IDS_REQUIRED')
    if type(expected_revision) is not str or not REVISION.fullmatch(expected_revision):
        raise ReadFault('INVALID_REVISION')


def _clock(row,fps):
    record=row.get('reverseSource')
    if (type(record) is not dict or type(record.get('fps')) is not int or record['fps']!=fps
        or type(record.get('frames')) is not int or not 1<=record['frames']<=108000
        or abs(record['frames']-row['duration']*fps)>.05):
        raise ReadFault('RELINK_CLOCK_UNVERIFIED')
    return min(record['frames'],math.floor(row['duration']*fps+1e-6))


class ApprovedMissingRelinkStore(PrivateApprovedCopyPublisher):
    def __init__(self,data_root,approval):
        _validate(*approval)
        super().__init__(data_root,pin_media=True)
        try:
            self._ensure_publisher_private()
            _ensure_private_directory(self._media_fd)
        except ReadFault:
            self.close()
            raise
        self._approval=approval
        self._used=False

    def _geometry_registration(self,ident,*,may_be_missing=False):
        # This bounded mode recognizes the basename produced by native MP4
        # registration; never open the content or descend through links.
        basename=ident+'.mp4'
        try:
            replacement=_source_metadata(self._media_fd,ident)
        except FileNotFoundError:
            if may_be_missing:
                try:os.stat(basename,dir_fd=self._media_fd,follow_symlinks=False)
                except FileNotFoundError:return None
                except OSError:raise ReadFault('RELINK_REGISTRATION_INVALID') from None
            raise ReadFault('RELINK_REGISTRATION_INVALID') from None
        except OSError:
            raise ReadFault('RELINK_REGISTRATION_INVALID') from None
        if replacement.get('filename')!=basename:
            raise ReadFault('RELINK_REGISTRATION_INVALID')
        _technical_fields(replacement)
        try:
            stat=os.stat(basename,dir_fd=self._media_fd,follow_symlinks=False)
        except FileNotFoundError:
            if may_be_missing:return None
            raise ReadFault('RELINK_REPLACEMENT_MISSING') from None
        except OSError:
            raise ReadFault('RELINK_REGISTRATION_INVALID') from None
        if not _ordinary(stat):raise ReadFault('RELINK_REGISTRATION_INVALID')
        return replacement

    def _scope(self,args):
        _validate(*args)
        if args!=self._approval:raise ReadFault('RELINK_NOT_APPROVED')

    def _plan(self,project_id,missing_asset_id,replacement_asset_id,expected_revision):
        self._ensure_publisher_private()
        _ensure_private_directory(self._media_fd)
        summary,_,_,project=self._read(project_id,include_project=True)
        if summary['revision']!=expected_revision:raise ReadFault('REVISION_MISMATCH')
        assets=_inventory(project)
        if not 1<=len(assets)<=16:raise ReadFault('RELINK_ASSET_LIMIT')
        available={a['id']:a for a in assets}
        old=available.get(missing_asset_id)
        if old is None or replacement_asset_id in available:raise ReadFault('RELINK_ASSET_SCOPE_INVALID')
        old_type,old_len,old_audio,old_w,old_h=_technical_fields(old)
        if old_type!='video':raise ReadFault('RELINK_VIDEO_ONLY')
        if self._geometry_registration(missing_asset_id,may_be_missing=True) is not None:
            raise ReadFault('RELINK_ORIGINAL_PRESENT')
        # Every other declared original must still exist. Ignore no missing
        # slots and do not admit an implicit multi-asset mapping.
        for aid,saved in available.items():
            if aid==missing_asset_id:continue
            record=self._geometry_registration(aid)
            if _technical_fields(record)!=_technical_fields(saved):
                raise ReadFault('RELINK_OTHER_ASSET_MISMATCH')
        replacement=self._geometry_registration(replacement_asset_id)
        kind,length,audio,w,h=_technical_fields(replacement)
        fps=summary['fps']
        if (kind,audio,w,h)!=(old_type,old_audio,old_w,old_h) or abs(length-old_len)>.49/fps:
            raise ReadFault('RELINK_MEDIA_INCOMPATIBLE')
        frames=_clock(old,fps)
        if _clock(replacement,fps)!=frames:raise ReadFault('RELINK_MEDIA_INCOMPATIBLE')
        media_bin=project.get('mediaBin')
        if media_bin:
            if not isinstance(media_bin,dict):raise ReadFault('RELINK_DEPENDENCY_UNSUPPORTED')
            assignments=media_bin.get('assignments',{})
            if not isinstance(assignments,dict) or any(aid in assignments for aid in (missing_asset_id,replacement_asset_id)):
                raise ReadFault('RELINK_DEPENDENCY_UNSUPPORTED')
        affected=[]
        for clip in project['clips']:
            if clip['kind']=='text' or any(clip.get(k) for k in DEPENDENT_FIELDS):
                raise ReadFault('RELINK_DEPENDENCY_UNSUPPORTED')
            if clip.get('assetId') not in available:raise ReadFault('RELINK_ASSET_SCOPE_INVALID')
            if clip['assetId']!=missing_asset_id:continue
            if len(affected)>=8:raise ReadFault('RELINK_CLIP_LIMIT')
            before=ordinary_ripple_clip(project,project_id,clip['id'],expected_revision)
            if before['kind']!='video' or before['sourceOutFrame']>frames:
                raise ReadFault('RELINK_SOURCE_WINDOW_INVALID')
            affected.append({'clipId':clip['id'],'trackId':clip['trackId'],
                'timelineInFrame':before['sequenceInFrame'],'timelineOutFrameExclusive':before['sequenceOutFrame'],
                'sourceInFrame':before['sourceInFrame'],'sourceOutFrameExclusive':before['sourceOutFrame']})
        if not affected:raise ReadFault('RELINK_NO_CLIPS')
        return {'ok':True,'kind':'missing_media_relink_preview','projectId':project_id,'revision':expected_revision,
                'fps':fps,'affected':affected,'registrationVerified':True,'mediaDecoded':False,
                'sourceUnchanged':True},project

    def preview_missing_media_relink(self,project_id,missing_asset_id,replacement_asset_id,expected_revision):
        args=(project_id,missing_asset_id,replacement_asset_id,expected_revision)
        self._scope(args)
        with self._lock:
            plan,_=self._plan(*args)
            return plan

    def apply_approved_missing_media_relink_copy(self,project_id,missing_asset_id,replacement_asset_id,expected_revision):
        args=(project_id,missing_asset_id,replacement_asset_id,expected_revision)
        self._scope(args)
        with self._lock:
            if self._used:raise ReadFault('APPROVAL_ALREADY_USED')
            plan,project=self._plan(*args)
            pid=uuid4().hex
            if pid in _reserved_ids(project) or pid==replacement_asset_id:raise ReadFault('ID_COLLISION')
            # Native relink swaps references; when opened, native validation
            # resolves the registered replacement's public asset metadata.
            next(a for a in project['assets'] if a['id']==missing_asset_id)['id']=replacement_asset_id
            for clip in project['clips']:
                if clip.get('assetId')==missing_asset_id:clip['assetId']=replacement_asset_id
            project['id']=pid
            result,payload=_validated_result(plan|{'kind':'missing_media_relink_copy','sourceProjectId':project_id,
                'sourceRevision':expected_revision,'projectId':pid,'revision':snapshot_revision(project),'project':project})
            self._publish(payload,pid,project_id,expected_revision)
            return {k:v for k,v in result.items() if k!='project'}
