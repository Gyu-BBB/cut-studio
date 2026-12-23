"""Local, explicitly approved MCP project copies; no HTTP or rendering."""
import json
import os
import stat
from uuid import uuid4

from edit_mixed_transaction import apply_mixed_plans
from edit_split_copy import apply_reduce_plans, _reserved_ids, split_copy, trim_copy, move_copy, delete_copy, duplicate_copy, slip_copy
from title_color_edit import is_title_color, title_color_copy
from title_size_edit import FONT_SIZE_MIN, FONT_SIZE_MAX, title_size_copy
from audio_fade_edit import MAX_FADE_FRAMES, audio_fades_copy
from video_fade_edit import video_fades_copy
from dissolve_edit import MATCH_OFFSET_PERCENT, MATCH_MCP_MAX_FRAMES, motion_match_copy, MAX_DISSOLVE_FRAMES, WIPE_KINDS, SPATIAL_TRANSITION_KINDS, COLOR_DIP_KINDS, dissolve_copy, wipe_copy, spatial_transition_copy, color_dip_copy
from clip_property_batch import property_batch, valid_shape
from motion_split_edit import motion_split_copy
from position_ease_edit import POSITION_EASES, position_ease_copy
from brightness_keys_edit import brightness_keys_copy
from opacity_keys_edit import opacity_keys_copy
from position_keys_edit import position_keys_copy
from clip_position_edit import POSITION_PERCENT_MIN, POSITION_PERCENT_MAX, clip_position_copy
from clip_rotation_edit import ROTATION_MIN, ROTATION_MAX, clip_rotation_copy
from clip_scale_edit import SCALE_PERCENT_MIN, SCALE_PERCENT_MAX, clip_scale_copy
from clip_brightness_edit import BRIGHTNESS_PERCENT_MIN, BRIGHTNESS_PERCENT_MAX, clip_brightness_copy
from clip_opacity_edit import OPACITY_PERCENT_MIN, OPACITY_PERCENT_MAX, clip_opacity_copy
from clip_volume_edit import VOLUME_PERCENT_MIN, VOLUME_PERCENT_MAX, clip_volume_copy
from track_gain_edit import MIN_GAIN_TENTHS, MAX_GAIN_TENTHS, track_gain_copy, track_solo_copy, track_mute_copy
from edit_slide import slide_copy, public_slide
from edit_roll import roll_copy, public_roll
from marker_placement import MARKER_KIND, marker_copy, marker_move_copy, marker_omit_copy
from mcp_read_store import MAX_BYTES, MAX_SECONDS, FPS, REVISION, SUFFIX, ProjectStore, ReadFault, _id, _int, _snapshot


def _ensure_private_directory(fd):
    try:
        directory=os.fstat(fd)
        if directory.st_uid==os.geteuid() and not directory.st_mode & (stat.S_IWGRP | stat.S_IWOTH):
            return
    except OSError:
        pass
    raise ReadFault('COPY_ROOT_NOT_PRIVATE')


def _validated_copy(project, request, new_id, right_id):
    return _validated_result(split_copy(project,request,new_project_id=new_id,right_clip_id=right_id))


def _validated_result(result):
    if not result['ok']:
        raise ReadFault(result['error']['code'])
    payload=json.dumps(result['project'],ensure_ascii=False,sort_keys=True,
                       separators=(',', ':'),allow_nan=False).encode('utf-8')
    if len(payload)>MAX_BYTES:
        raise ReadFault('COPY_TOO_LARGE')
    summary,_,_=_snapshot(payload,result['projectId'])
    if summary['revision']!=result['revision']:
        raise ReadFault('COPY_INVALID')
    return result,payload


class SplitCopyApprovalPreviewStore(ProjectStore):
    """Use the split-copy validation contract without allocating or publishing a result."""

    def __init__(self, data_root):
        super().__init__(data_root)
        try:
            _ensure_private_directory(self._fd)
        except ReadFault:
            self.close()
            raise

    def preview_split_copy_approval(self, project_id, clip_id, at_frame, expected_revision):
        _id(project_id);_id(clip_id);_int(at_frame,0,MAX_SECONDS*max(FPS))
        if not isinstance(expected_revision,str) or not REVISION.fullmatch(expected_revision):
            raise ReadFault('INVALID_REVISION')
        with self._lock:
            _ensure_private_directory(self._fd)
            summary,_,_,project=self._read(project_id,include_project=True)
        if summary['revision']!=expected_revision:
            raise ReadFault('REVISION_MISMATCH')
        # Two deterministic, nonpersisted placeholders of the writer's UUID length
        # exercise identity and exact payload-size bounds without creating IDs.
        reserved=_reserved_ids(project)
        choices=[]
        for n in range(len(reserved)+2):
            candidate=f'{n:032x}'
            if candidate not in reserved:
                choices.append(candidate)
                if len(choices)==2:break
        params={'projectId':project_id,'clipId':clip_id,'atFrame':at_frame,'expectedRevision':expected_revision}
        result,_=_validated_copy(project,params,*choices)
        public_fields=('role','clipId','kind','trackId','sequenceInFrame','sequenceOutFrame',
                       'sourceInFrame','sourceOutFrame')
        def public(row):
            return {key:row[key] for key in public_fields}
        before,left,right=public(result['before']),*map(public,result['changes'])
        right['clipId']=None
        return {'ok':True,'kind':'split_copy_approval_preview','projectId':project_id,
                'revision':expected_revision,'clipId':clip_id,'atFrame':at_frame,'fps':result['fps'],
                'before':before,'changes':[left,right],'operatorApprovalRequired':True,
                'approvalGranted':False,'destination':'new_project_only','overwriteAllowed':False,
                'sourceMutationAllowed':False,'createdProject':False}


class ApprovedCopyPublisher(ProjectStore):
    def _ensure_publisher_private(self):
        _ensure_private_directory(self._fd)

    def _publish(self, payload, new_id, source_id, revision, *, additional_sources=()):
        """Stage fully, reread the approved source, then publish without replacement."""
        self._ensure_publisher_private()
        temp = '.cutstudio-copy-' + uuid4().hex + '.pending'
        fd = self._fd
        staging = False
        try:
            temp_fd = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC,
                              0o600, dir_fd=fd)
            staging = True
            with os.fdopen(temp_fd, 'wb') as stream:
                stream.write(payload)
                stream.flush()
                os.fsync(stream.fileno())

            witnesses=((source_id,revision),*additional_sources)
            signature = lambda info: (info.st_dev, info.st_ino, info.st_mode, info.st_nlink,
                                      info.st_size, info.st_mtime_ns, info.st_ctime_ns)
            observed={ident:signature(os.stat(ident+SUFFIX,dir_fd=fd,follow_symlinks=False))
                      for ident,_ in witnesses}
            for ident,expected in witnesses:
                current,_,_=self._read(ident)
                if current['revision']!=expected:
                    raise ReadFault('REVISION_MISMATCH')
            for ident,_ in witnesses:
                latest=os.stat(ident+SUFFIX,dir_fd=fd,follow_symlinks=False)
                if observed[ident]!=signature(latest):raise ReadFault('REVISION_MISMATCH')

            # link() does not replace existing files, symlinks or other entries.
            # Both paths are simple host-generated basenames under a pinned fd.
            self._ensure_publisher_private()
            os.link(temp, new_id + SUFFIX, src_dir_fd=fd, dst_dir_fd=fd, follow_symlinks=False)
            self._used = True
        except FileExistsError:
            raise ReadFault('COPY_NAME_CONFLICT') from None
        except OSError:
            raise ReadFault('COPY_WRITE_FAILED') from None
        finally:
            if staging:
                try:
                    os.unlink(temp, dir_fd=fd)
                except OSError:
                    # Never retry a published action, or delete its completed result.
                    pass


class ApprovedSplitCopyStore(ApprovedCopyPublisher):
    """Allow one exact request, independently of the existing read-only tools."""

    def __init__(self, data_root, approval):
        project_id, clip_id, at_frame, revision = approval
        _id(project_id)
        _id(clip_id)
        _int(at_frame, 0, MAX_SECONDS * max(FPS))
        if not isinstance(revision, str) or not REVISION.fullmatch(revision):
            raise ReadFault('INVALID_APPROVAL')
        super().__init__(data_root)
        try:
            _ensure_private_directory(self._fd)
        except ReadFault:
            self.close()
            raise
        self._approval = project_id, clip_id, at_frame, revision
        self._used = False

    def apply_approved_split_copy(self, project_id, clip_id, at_frame, expected_revision):
        # Match the human's exact CLI approval, never a client-provided approval token.
        if type(at_frame) is not int or (project_id, clip_id, at_frame, expected_revision) != self._approval:
            raise ReadFault('SPLIT_NOT_APPROVED')
        with self._lock:
            if self._used:
                raise ReadFault('APPROVAL_ALREADY_USED')
            summary, _, _, project = self._read(project_id, include_project=True)
            if summary['revision'] != expected_revision:
                raise ReadFault('REVISION_MISMATCH')
            result,payload=_validated_copy(project,{
                'projectId':project_id,'clipId':clip_id,'atFrame':at_frame,
                'expectedRevision':expected_revision,
            },uuid4().hex,uuid4().hex)
            public_fields = ('role', 'clipId', 'kind', 'trackId', 'sequenceInFrame',
                             'sequenceOutFrame', 'sourceInFrame', 'sourceOutFrame')
            response = {key: result[key] for key in ('ok', 'kind', 'sourceProjectId', 'sourceRevision',
                        'projectId', 'revision', 'clipId', 'atFrame', 'fps')}
            response['before'] = {key: result['before'][key] for key in public_fields}
            response['changes'] = [{key: row[key] for key in public_fields} for row in result['changes']]
            self._publish(payload, result['projectId'], project_id, expected_revision)
            return response


class PrivateApprovedCopyPublisher(ApprovedCopyPublisher):
    def _ensure_publisher_private(self):
        super()._ensure_publisher_private()
        if os.fstat(self._fd).st_mode & (stat.S_IRWXG | stat.S_IRWXO):
            raise ReadFault('COPY_ROOT_NOT_PRIVATE')


class ApprovedTrimCopyStore(PrivateApprovedCopyPublisher):
    """A single exact startup approval to shorten a clip in a new project only."""

    def __init__(self, data_root, approval):
        project_id, clip_id, start_frame, end_frame, revision = approval
        _id(project_id); _id(clip_id)
        _int(start_frame, 0, MAX_SECONDS * max(FPS))
        _int(end_frame, 0, MAX_SECONDS * max(FPS))
        if start_frame >= end_frame or not isinstance(revision, str) or not REVISION.fullmatch(revision):
            raise ReadFault('INVALID_TRIM_COPY_APPROVAL')
        super().__init__(data_root)
        try:
            self._ensure_publisher_private()
        except ReadFault:
            self.close()
            raise
        self._approval = approval
        self._used = False

    def apply_approved_trim_copy(self, project_id, clip_id, start_frame, end_frame_exclusive, expected_revision):
        if (type(start_frame) is not int or type(end_frame_exclusive) is not int or
            (project_id, clip_id, start_frame, end_frame_exclusive, expected_revision) != self._approval):
            raise ReadFault('TRIM_NOT_APPROVED')
        with self._lock:
            if self._used:
                raise ReadFault('APPROVAL_ALREADY_USED')
            self._ensure_publisher_private()
            summary, _, _, project = self._read(project_id, include_project=True)
            if summary['revision'] != expected_revision:
                raise ReadFault('REVISION_MISMATCH')
            result,payload = _validated_result(trim_copy(project, {
                'projectId': project_id, 'clipId': clip_id, 'startFrame': start_frame,
                'endFrameExclusive': end_frame_exclusive, 'expectedRevision': expected_revision,
            }, new_project_id=uuid4().hex))
            response = {key: result[key] for key in ('ok', 'kind', 'sourceProjectId', 'sourceRevision',
                        'projectId', 'revision', 'clipId', 'fps', 'ripple')}
            public = ('role', 'clipId', 'kind', 'trackId', 'sequenceInFrame', 'sequenceOutFrame',
                      'sourceInFrame', 'sourceOutFrame')
            response['before'] = {key: result['before'][key] for key in public}
            response['changes'] = [{key: row[key] for key in public} for row in result['changes']]
            self._publish(payload, result['projectId'], project_id, expected_revision)
            return response

class ApprovedPlacementCopyStore(PrivateApprovedCopyPublisher):
    """Shared exact approval and publisher for single same-track placements."""

    def __init__(self, data_root, approval):
        project_id, clip_id, track_id, target_frame, revision = approval
        _id(project_id); _id(clip_id); _id(track_id)
        _int(target_frame, 0, MAX_SECONDS * max(FPS))
        if not isinstance(revision, str) or not REVISION.fullmatch(revision):
            raise ReadFault(self.invalid_approval)
        super().__init__(data_root)
        try:
            self._ensure_publisher_private()
        except ReadFault:
            self.close()
            raise
        self._approval = approval
        self._used = False

    def _apply_approved_placement(self, project_id, clip_id, track_id, target_start_frame, expected_revision):
        if (type(target_start_frame) is not int or
            (project_id, clip_id, track_id, target_start_frame, expected_revision) != self._approval):
            raise ReadFault(self.not_approved)
        with self._lock:
            if self._used:
                raise ReadFault('APPROVAL_ALREADY_USED')
            self._ensure_publisher_private()
            summary, _, _, project = self._read(project_id, include_project=True)
            if summary['revision'] != expected_revision:
                raise ReadFault('REVISION_MISMATCH')
            result,payload = _validated_result(self._build(project, {
                'projectId': project_id, 'clipId': clip_id, 'targetStartFrame': target_start_frame,
                'expectedRevision': expected_revision,
            }, track_id))
            public = ('role', 'clipId', 'kind', 'trackId', 'sequenceInFrame', 'sequenceOutFrame',
                      'sourceInFrame', 'sourceOutFrame')
            response = {k:result[k] for k in ('ok','kind','sourceProjectId','sourceRevision',
                        'projectId','revision','clipId','fps','ripple')}
            response['before']={key:result['before'][key] for key in public}
            response['changes']=[{key:row[key] for key in public} for row in result['changes']]
            self._publish(payload,result['projectId'],project_id,expected_revision)
            return response


class ApprovedMoveCopyStore(ApprovedPlacementCopyStore):
    invalid_approval='INVALID_MOVE_COPY_APPROVAL'
    not_approved='MOVE_NOT_APPROVED'

    def _build(self,project,params,track_id):
        return move_copy(project,params,approved_track_id=track_id,new_project_id=uuid4().hex)

    def apply_approved_move_copy(self,project_id,clip_id,track_id,target_start_frame,expected_revision):
        return self._apply_approved_placement(project_id,clip_id,track_id,target_start_frame,expected_revision)


class ApprovedDuplicateCopyStore(ApprovedPlacementCopyStore):
    invalid_approval='INVALID_DUPLICATE_COPY_APPROVAL'
    not_approved='DUPLICATE_NOT_APPROVED'

    def _build(self,project,params,track_id):
        return duplicate_copy(project,params,approved_track_id=track_id,new_project_id=uuid4().hex,new_clip_id=uuid4().hex)

    def apply_approved_duplicate_copy(self,project_id,clip_id,track_id,target_start_frame,expected_revision):
        return self._apply_approved_placement(project_id,clip_id,track_id,target_start_frame,expected_revision)


class ApprovedDeleteCopyStore(PrivateApprovedCopyPublisher):
    """One exact approved clip removal from a new, independent project copy."""

    def __init__(self, data_root, approval):
        project_id, clip_id, track_id, revision = approval
        _id(project_id); _id(clip_id); _id(track_id)
        if not isinstance(revision, str) or not REVISION.fullmatch(revision):
            raise ReadFault('INVALID_DELETE_COPY_APPROVAL')
        super().__init__(data_root)
        try:
            self._ensure_publisher_private()
        except ReadFault:
            self.close()
            raise
        self._approval = approval
        self._used = False

    def apply_approved_delete_copy(self, project_id, clip_id, track_id, expected_revision):
        if (project_id, clip_id, track_id, expected_revision) != self._approval:
            raise ReadFault('DELETE_NOT_APPROVED')
        with self._lock:
            if self._used:
                raise ReadFault('APPROVAL_ALREADY_USED')
            self._ensure_publisher_private()
            summary, _, _, project = self._read(project_id, include_project=True)
            if summary['revision'] != expected_revision:
                raise ReadFault('REVISION_MISMATCH')
            result,payload = _validated_result(delete_copy(project, {
                'projectId': project_id, 'clipId': clip_id, 'expectedRevision': expected_revision,
            }, approved_track_id=track_id, new_project_id=uuid4().hex))
            public = ('role', 'clipId', 'kind', 'trackId', 'sequenceInFrame', 'sequenceOutFrame',
                      'sourceInFrame', 'sourceOutFrame')
            response = {k:result[k] for k in ('ok','kind','sourceProjectId','sourceRevision',
                        'projectId','revision','clipId','fps','ripple')}
            response['before']={key:result['before'][key] for key in public}
            response['changes']=[]
            self._publish(payload,result['projectId'],project_id,expected_revision)
            return response

class ApprovedMarkerCopyStore(PrivateApprovedCopyPublisher):
    """One fixed-label plain marker in a new, independent project copy."""

    def __init__(self, data_root, approval):
        project_id, frame, marker_kind, revision=approval
        _id(project_id); _int(frame,0,MAX_SECONDS*max(FPS))
        if marker_kind!=MARKER_KIND or not isinstance(revision,str) or not REVISION.fullmatch(revision):
            raise ReadFault('INVALID_MARKER_COPY_APPROVAL')
        super().__init__(data_root)
        try:
            self._ensure_publisher_private()
        except ReadFault:
            self.close()
            raise
        self._approval=approval
        self._used=False

    def apply_approved_marker_copy(self, project_id, frame, marker_kind, expected_revision):
        if type(frame) is not int or (project_id,frame,marker_kind,expected_revision)!=self._approval:
            raise ReadFault('MARKER_NOT_APPROVED')
        with self._lock:
            if self._used:
                raise ReadFault('APPROVAL_ALREADY_USED')
            self._ensure_publisher_private()
            summary,_,_,project=self._read(project_id,include_project=True)
            if summary['revision']!=expected_revision:
                raise ReadFault('REVISION_MISMATCH')
            result,payload=_validated_result(marker_copy(project,{'projectId':project_id,'frame':frame,
                'markerKind':marker_kind,'expectedRevision':expected_revision},
                new_project_id=uuid4().hex,new_marker_id=uuid4().hex))
            response={key: val for key,val in result.items() if key!='project'}
            self._publish(payload,result['projectId'],project_id,expected_revision)
            return response

class ApprovedMarkerMoveCopyStore(PrivateApprovedCopyPublisher):
    """Move one exact existing marker in a new copy without reading any asset."""

    def __init__(self,data_root,approval):
        project_id,marker_id,target_frame,revision=approval
        _id(project_id); _id(marker_id); _int(target_frame,0,MAX_SECONDS*max(FPS))
        if not isinstance(revision,str) or not REVISION.fullmatch(revision):
            raise ReadFault('INVALID_MARKER_MOVE_COPY_APPROVAL')
        super().__init__(data_root)
        try:
            self._ensure_publisher_private()
        except ReadFault:
            self.close()
            raise
        self._approval=approval
        self._used=False

    def apply_approved_marker_move_copy(self,project_id,marker_id,target_frame,expected_revision):
        if type(target_frame) is not int or (project_id,marker_id,target_frame,expected_revision)!=self._approval:
            raise ReadFault('MARKER_MOVE_NOT_APPROVED')
        with self._lock:
            if self._used:
                raise ReadFault('APPROVAL_ALREADY_USED')
            self._ensure_publisher_private()
            summary,_,_,project=self._read(project_id,include_project=True)
            if summary['revision']!=expected_revision:
                raise ReadFault('REVISION_MISMATCH')
            result,payload=_validated_result(marker_move_copy(project,{'projectId':project_id,
                'markerId':marker_id,'targetFrame':target_frame,'expectedRevision':expected_revision},
                new_project_id=uuid4().hex))
            response={key:val for key,val in result.items() if key!='project'}
            self._publish(payload,result['projectId'],project_id,expected_revision)
            return response

class ApprovedMarkerOmitCopyStore(PrivateApprovedCopyPublisher):
    """Omit one exact existing marker in a new copy without information disclosures."""

    def __init__(self,data_root,approval):
        project_id,marker_id,frame,revision=approval
        _id(project_id); _id(marker_id); _int(frame,0,MAX_SECONDS*max(FPS))
        if not isinstance(revision,str) or not REVISION.fullmatch(revision):
            raise ReadFault('INVALID_MARKER_OMIT_COPY_APPROVAL')
        super().__init__(data_root)
        try:
            self._ensure_publisher_private()
        except ReadFault:
            self.close()
            raise
        self._approval=approval
        self._used=False

    def apply_approved_marker_omit_copy(self,project_id,marker_id,frame,expected_revision):
        if type(frame) is not int or (project_id,marker_id,frame,expected_revision)!=self._approval:
            raise ReadFault('MARKER_OMIT_NOT_APPROVED')
        with self._lock:
            if self._used:
                raise ReadFault('APPROVAL_ALREADY_USED')
            self._ensure_publisher_private()
            summary,_,_,project=self._read(project_id,include_project=True)
            if summary['revision']!=expected_revision:
                raise ReadFault('REVISION_MISMATCH')
            result,payload=_validated_result(marker_omit_copy(project,{'projectId':project_id,
                'markerId':marker_id,'expectedRevision':expected_revision},
                approved_frame=frame,new_project_id=uuid4().hex))
            response={key:val for key,val in result.items() if key!='project'}
            self._publish(payload,result['projectId'],project_id,expected_revision)
            return response

class ApprovedSlipCopyStore(PrivateApprovedCopyPublisher):
    """One exact signed source window adjustment in a private native project copy."""

    def __init__(self,data_root,approval):
        project_id,clip_id,track_id,delta,revision=approval
        _id(project_id); _id(clip_id); _id(track_id)
        _int(delta,-MAX_SECONDS*max(FPS),MAX_SECONDS*max(FPS))
        if delta==0 or not isinstance(revision,str) or not REVISION.fullmatch(revision):
            raise ReadFault('INVALID_SLIP_COPY_APPROVAL')
        super().__init__(data_root)
        try:
            self._ensure_publisher_private()
        except ReadFault:
            self.close()
            raise
        self._approval=approval
        self._used=False

    def apply_approved_slip_copy(self,project_id,clip_id,track_id,delta_frames,expected_revision):
        if type(delta_frames) is not int or (project_id,clip_id,track_id,delta_frames,expected_revision)!=self._approval:
            raise ReadFault('SLIP_NOT_APPROVED')
        with self._lock:
            if self._used:
                raise ReadFault('APPROVAL_ALREADY_USED')
            self._ensure_publisher_private()
            summary,_,_,project=self._read(project_id,include_project=True)
            if summary['revision']!=expected_revision:
                raise ReadFault('REVISION_MISMATCH')
            result,payload=_validated_result(slip_copy(project,{'projectId':project_id,'clipId':clip_id,
                'deltaFrames':delta_frames,'expectedRevision':expected_revision},
                approved_track_id=track_id,new_project_id=uuid4().hex))
            public=('role','clipId','kind','trackId','sequenceInFrame','sequenceOutFrame','sourceInFrame','sourceOutFrame')
            response={k:result[k] for k in ('ok','kind','sourceProjectId','sourceRevision','projectId',
                        'revision','clipId','fps','ripple','deltaFrames')}
            response['before']={key:result['before'][key] for key in public}
            response['changes']=[{key:row[key] for key in public} for row in result['changes']]
            self._publish(payload,result['projectId'],project_id,expected_revision)
            return response

class ApprovedRollCopyStore(PrivateApprovedCopyPublisher):
    """Independently approve and atomically publish one ordered two-clip roll copy."""

    def __init__(self,data_root,approval):
        project_id,left_id,right_id,track_id,delta,revision=approval
        _id(project_id); _id(left_id); _id(right_id); _id(track_id)
        _int(delta,-MAX_SECONDS*max(FPS),MAX_SECONDS*max(FPS))
        if left_id==right_id or delta==0 or not isinstance(revision,str) or not REVISION.fullmatch(revision):
            raise ReadFault('INVALID_ROLL_COPY_APPROVAL')
        super().__init__(data_root)
        try:
            self._ensure_publisher_private()
        except ReadFault:
            self.close()
            raise
        self._approval=approval
        self._used=False

    def apply_approved_roll_copy(self,project_id,left_clip_id,right_clip_id,track_id,delta_frames,expected_revision):
        if (type(delta_frames) is not int or
            (project_id,left_clip_id,right_clip_id,track_id,delta_frames,expected_revision)!=self._approval):
            raise ReadFault('ROLL_NOT_APPROVED')
        with self._lock:
            if self._used:
                raise ReadFault('APPROVAL_ALREADY_USED')
            self._ensure_publisher_private()
            summary,_,_,project=self._read(project_id,include_project=True)
            if summary['revision']!=expected_revision:
                raise ReadFault('REVISION_MISMATCH')
            result,payload=_validated_result(roll_copy(project,{'projectId':project_id,'leftClipId':left_clip_id,
                'rightClipId':right_clip_id,'trackId':track_id,'deltaFrames':delta_frames,
                'expectedRevision':expected_revision},new_project_id=uuid4().hex))
            response=public_roll(result)
            self._publish(payload,result['projectId'],project_id,expected_revision)
            return response

class ApprovedSlideCopyStore(PrivateApprovedCopyPublisher):
    """Atomically publish one independently approved exact three-clip slide copy."""

    def __init__(self,data_root,approval):
        project_id,left,center,right,track_id,delta,revision=approval
        for ident in (project_id,left,center,right,track_id):
            _id(ident)
        _int(delta,-MAX_SECONDS*max(FPS),MAX_SECONDS*max(FPS))
        if len({left,center,right})!=3 or delta==0 or not isinstance(revision,str) or not REVISION.fullmatch(revision):
            raise ReadFault('INVALID_SLIDE_COPY_APPROVAL')
        super().__init__(data_root)
        try:
            self._ensure_publisher_private()
        except ReadFault:
            self.close()
            raise
        self._approval=approval
        self._used=False

    def apply_approved_slide_copy(self,project_id,left_clip_id,center_clip_id,right_clip_id,track_id,
                                  delta_frames,expected_revision):
        if (type(delta_frames) is not int or
            (project_id,left_clip_id,center_clip_id,right_clip_id,track_id,delta_frames,expected_revision)!=self._approval):
            raise ReadFault('SLIDE_NOT_APPROVED')
        with self._lock:
            if self._used:
                raise ReadFault('APPROVAL_ALREADY_USED')
            self._ensure_publisher_private()
            summary,_,_,project=self._read(project_id,include_project=True)
            if summary['revision']!=expected_revision:
                raise ReadFault('REVISION_MISMATCH')
            result,payload=_validated_result(slide_copy(project,{'projectId':project_id,'leftClipId':left_clip_id,
                'centerClipId':center_clip_id,'rightClipId':right_clip_id,'trackId':track_id,
                'deltaFrames':delta_frames,'expectedRevision':expected_revision},new_project_id=uuid4().hex))
            response=public_slide(result)
            self._publish(payload,result['projectId'],project_id,expected_revision)
            return response

class ApprovedTrackGainCopyStore(PrivateApprovedCopyPublisher):
    """One exact track mixer gain value in a separate approved native copy."""

    def __init__(self,data_root,approval):
        project_id,track_id,gain,revision=approval
        _id(project_id); _id(track_id); _int(gain,MIN_GAIN_TENTHS,MAX_GAIN_TENTHS)
        if not isinstance(revision,str) or not REVISION.fullmatch(revision):
            raise ReadFault('INVALID_TRACK_GAIN_COPY_APPROVAL')
        super().__init__(data_root)
        try:
            self._ensure_publisher_private()
        except ReadFault:
            self.close()
            raise
        self._approval=approval
        self._used=False

    def apply_approved_track_gain_copy(self,project_id,track_id,gain_tenths_db,expected_revision):
        if type(gain_tenths_db) is not int or (project_id,track_id,gain_tenths_db,expected_revision)!=self._approval:
            raise ReadFault('TRACK_GAIN_NOT_APPROVED')
        with self._lock:
            if self._used:
                raise ReadFault('APPROVAL_ALREADY_USED')
            self._ensure_publisher_private()
            summary,_,_,project=self._read(project_id,include_project=True)
            if summary['revision']!=expected_revision:
                raise ReadFault('REVISION_MISMATCH')
            result,payload=_validated_result(track_gain_copy(project,{'projectId':project_id,'trackId':track_id,
                'gainTenthsDb':gain_tenths_db,'expectedRevision':expected_revision},new_project_id=uuid4().hex))
            response={key:val for key,val in result.items() if key!='project'}
            self._publish(payload,result['projectId'],project_id,expected_revision)
            return response

class ApprovedTrackSoloCopyStore(PrivateApprovedCopyPublisher):
    """Set one exact mixer solo flag in a new project without media operations."""

    def __init__(self,data_root,approval):
        project_id,track_id,solo,revision=approval
        _id(project_id); _id(track_id)
        if type(solo) is not bool or not isinstance(revision,str) or not REVISION.fullmatch(revision):
            raise ReadFault('INVALID_TRACK_SOLO_COPY_APPROVAL')
        super().__init__(data_root)
        try:
            self._ensure_publisher_private()
        except ReadFault:
            self.close()
            raise
        self._approval=approval
        self._used=False

    def apply_approved_track_solo_copy(self,project_id,track_id,audio_solo,expected_revision):
        if type(audio_solo) is not bool or (project_id,track_id,audio_solo,expected_revision)!=self._approval:
            raise ReadFault('TRACK_SOLO_NOT_APPROVED')
        with self._lock:
            if self._used:
                raise ReadFault('APPROVAL_ALREADY_USED')
            self._ensure_publisher_private()
            summary,_,_,project=self._read(project_id,include_project=True)
            if summary['revision']!=expected_revision:
                raise ReadFault('REVISION_MISMATCH')
            result,payload=_validated_result(track_solo_copy(project,{'projectId':project_id,'trackId':track_id,
                'audioSolo':audio_solo,'expectedRevision':expected_revision},new_project_id=uuid4().hex))
            response={key:val for key,val in result.items() if key!='project'}
            self._publish(payload,result['projectId'],project_id,expected_revision)
            return response

class ApprovedTrackMuteCopyStore(PrivateApprovedCopyPublisher):
    """Set one exact track mute/visibility flag in a new project without media operations."""

    def __init__(self,data_root,approval):
        project_id,track_id,muted,revision=approval
        _id(project_id); _id(track_id)
        if type(muted) is not bool or not isinstance(revision,str) or not REVISION.fullmatch(revision):
            raise ReadFault('INVALID_TRACK_MUTE_COPY_APPROVAL')
        super().__init__(data_root)
        try:
            self._ensure_publisher_private()
        except ReadFault:
            self.close()
            raise
        self._approval=approval
        self._used=False

    def apply_approved_track_mute_copy(self,project_id,track_id,muted,expected_revision):
        if type(muted) is not bool or (project_id,track_id,muted,expected_revision)!=self._approval:
            raise ReadFault('TRACK_MUTE_NOT_APPROVED')
        with self._lock:
            if self._used:
                raise ReadFault('APPROVAL_ALREADY_USED')
            self._ensure_publisher_private()
            summary,_,_,project=self._read(project_id,include_project=True)
            if summary['revision']!=expected_revision:
                raise ReadFault('REVISION_MISMATCH')
            result,payload=_validated_result(track_mute_copy(project,{'projectId':project_id,'trackId':track_id,
                'muted':muted,'expectedRevision':expected_revision},new_project_id=uuid4().hex))
            response={key:val for key,val in result.items() if key!='project'}
            self._publish(payload,result['projectId'],project_id,expected_revision)
            return response

class ApprovedClipVolumeCopyStore(PrivateApprovedCopyPublisher):
    """Set one exact clip volume in a private new project without media operations."""

    def __init__(self,data_root,approval):
        project_id,clip_id,track_id,volume,revision=approval
        _id(project_id); _id(clip_id); _id(track_id); _int(volume,VOLUME_PERCENT_MIN,VOLUME_PERCENT_MAX)
        if not isinstance(revision,str) or not REVISION.fullmatch(revision):
            raise ReadFault('INVALID_CLIP_VOLUME_COPY_APPROVAL')
        super().__init__(data_root)
        try:
            self._ensure_publisher_private()
        except ReadFault:
            self.close()
            raise
        self._approval=approval
        self._used=False

    def apply_approved_clip_volume_copy(self,project_id,clip_id,track_id,volume_percent,expected_revision):
        if (type(volume_percent) is not int
            or (project_id,clip_id,track_id,volume_percent,expected_revision)!=self._approval):
            raise ReadFault('CLIP_VOLUME_NOT_APPROVED')
        with self._lock:
            if self._used:
                raise ReadFault('APPROVAL_ALREADY_USED')
            self._ensure_publisher_private()
            summary,_,_,project=self._read(project_id,include_project=True)
            if summary['revision']!=expected_revision:
                raise ReadFault('REVISION_MISMATCH')
            result,payload=_validated_result(clip_volume_copy(project,{'projectId':project_id,'clipId':clip_id,
                'trackId':track_id,'volumePercent':volume_percent,'expectedRevision':expected_revision},
                new_project_id=uuid4().hex))
            response={key:val for key,val in result.items() if key!='project'}
            self._publish(payload,result['projectId'],project_id,expected_revision)
            return response

class ApprovedClipOpacityCopyStore(PrivateApprovedCopyPublisher):
    """Set one exact clip opacity in a private new project without media operations."""

    def __init__(self,data_root,approval):
        project_id,clip_id,track_id,opacity,revision=approval
        _id(project_id); _id(clip_id); _id(track_id); _int(opacity,OPACITY_PERCENT_MIN,OPACITY_PERCENT_MAX)
        if not isinstance(revision,str) or not REVISION.fullmatch(revision):
            raise ReadFault('INVALID_CLIP_OPACITY_COPY_APPROVAL')
        super().__init__(data_root)
        try:
            self._ensure_publisher_private()
        except ReadFault:
            self.close()
            raise
        self._approval=approval
        self._used=False

    def apply_approved_clip_opacity_copy(self,project_id,clip_id,track_id,opacity_percent,expected_revision):
        if (type(opacity_percent) is not int
            or (project_id,clip_id,track_id,opacity_percent,expected_revision)!=self._approval):
            raise ReadFault('CLIP_OPACITY_NOT_APPROVED')
        with self._lock:
            if self._used:
                raise ReadFault('APPROVAL_ALREADY_USED')
            self._ensure_publisher_private()
            summary,_,_,project=self._read(project_id,include_project=True)
            if summary['revision']!=expected_revision:
                raise ReadFault('REVISION_MISMATCH')
            result,payload=_validated_result(clip_opacity_copy(project,{'projectId':project_id,'clipId':clip_id,
                'trackId':track_id,'opacityPercent':opacity_percent,'expectedRevision':expected_revision},
                new_project_id=uuid4().hex))
            response={key:val for key,val in result.items() if key!='project'}
            self._publish(payload,result['projectId'],project_id,expected_revision)
            return response


class ApprovedClipBrightnessCopyStore(PrivateApprovedCopyPublisher):
    """Set one exact clip brightness in a private new project without media operations."""

    def __init__(self,data_root,approval):
        project_id,clip_id,track_id,brightness,revision=approval
        _id(project_id); _id(clip_id); _id(track_id); _int(brightness,BRIGHTNESS_PERCENT_MIN,BRIGHTNESS_PERCENT_MAX)
        if not isinstance(revision,str) or not REVISION.fullmatch(revision):
            raise ReadFault('INVALID_CLIP_BRIGHTNESS_COPY_APPROVAL')
        super().__init__(data_root)
        try:
            self._ensure_publisher_private()
        except ReadFault:
            self.close()
            raise
        self._approval=approval
        self._used=False

    def apply_approved_clip_brightness_copy(self,project_id,clip_id,track_id,brightness_percent,expected_revision):
        if (type(brightness_percent) is not int
            or (project_id,clip_id,track_id,brightness_percent,expected_revision)!=self._approval):
            raise ReadFault('CLIP_BRIGHTNESS_NOT_APPROVED')
        with self._lock:
            if self._used:
                raise ReadFault('APPROVAL_ALREADY_USED')
            self._ensure_publisher_private()
            summary,_,_,project=self._read(project_id,include_project=True)
            if summary['revision']!=expected_revision:
                raise ReadFault('REVISION_MISMATCH')
            result,payload=_validated_result(clip_brightness_copy(project,{'projectId':project_id,'clipId':clip_id,
                'trackId':track_id,'brightnessPercent':brightness_percent,'expectedRevision':expected_revision},
                new_project_id=uuid4().hex))
            response={key:val for key,val in result.items() if key!='project'}
            self._publish(payload,result['projectId'],project_id,expected_revision)
            return response


class ApprovedClipScaleCopyStore(PrivateApprovedCopyPublisher):
    """Set one exact clip scale in a private new project without media operations."""

    def __init__(self,data_root,approval):
        project_id,clip_id,track_id,scale,revision=approval
        _id(project_id); _id(clip_id); _id(track_id); _int(scale,SCALE_PERCENT_MIN,SCALE_PERCENT_MAX)
        if not isinstance(revision,str) or not REVISION.fullmatch(revision):
            raise ReadFault('INVALID_CLIP_SCALE_COPY_APPROVAL')
        super().__init__(data_root)
        try:
            self._ensure_publisher_private()
        except ReadFault:
            self.close()
            raise
        self._approval=approval
        self._used=False

    def apply_approved_clip_scale_copy(self,project_id,clip_id,track_id,scale_percent,expected_revision):
        if (type(scale_percent) is not int
            or (project_id,clip_id,track_id,scale_percent,expected_revision)!=self._approval):
            raise ReadFault('CLIP_SCALE_NOT_APPROVED')
        with self._lock:
            if self._used:
                raise ReadFault('APPROVAL_ALREADY_USED')
            self._ensure_publisher_private()
            summary,_,_,project=self._read(project_id,include_project=True)
            if summary['revision']!=expected_revision:
                raise ReadFault('REVISION_MISMATCH')
            result,payload=_validated_result(clip_scale_copy(project,{'projectId':project_id,'clipId':clip_id,
                'trackId':track_id,'scalePercent':scale_percent,'expectedRevision':expected_revision},
                new_project_id=uuid4().hex))
            response={key:val for key,val in result.items() if key!='project'}
            self._publish(payload,result['projectId'],project_id,expected_revision)
            return response


class ApprovedClipRotationCopyStore(PrivateApprovedCopyPublisher):
    """Set one exact clip rotation in a private new project without media operations."""

    def __init__(self,data_root,approval):
        project_id,clip_id,track_id,rotation,revision=approval
        _id(project_id); _id(clip_id); _id(track_id); _int(rotation,ROTATION_MIN,ROTATION_MAX)
        if not isinstance(revision,str) or not REVISION.fullmatch(revision):
            raise ReadFault('INVALID_CLIP_ROTATION_COPY_APPROVAL')
        super().__init__(data_root)
        try:
            self._ensure_publisher_private()
        except ReadFault:
            self.close()
            raise
        self._approval=approval
        self._used=False

    def apply_approved_clip_rotation_copy(self,project_id,clip_id,track_id,rotation_degrees,expected_revision):
        if (type(rotation_degrees) is not int
            or (project_id,clip_id,track_id,rotation_degrees,expected_revision)!=self._approval):
            raise ReadFault('CLIP_ROTATION_NOT_APPROVED')
        with self._lock:
            if self._used:
                raise ReadFault('APPROVAL_ALREADY_USED')
            self._ensure_publisher_private()
            summary,_,_,project=self._read(project_id,include_project=True)
            if summary['revision']!=expected_revision:
                raise ReadFault('REVISION_MISMATCH')
            result,payload=_validated_result(clip_rotation_copy(project,{'projectId':project_id,'clipId':clip_id,
                'trackId':track_id,'rotationDegrees':rotation_degrees,'expectedRevision':expected_revision},
                new_project_id=uuid4().hex))
            response={key:val for key,val in result.items() if key!='project'}
            self._publish(payload,result['projectId'],project_id,expected_revision)
            return response

class ApprovedClipPositionCopyStore(PrivateApprovedCopyPublisher):
    """Set one exact paired position in a private new project without media operations."""

    def __init__(self,data_root,approval):
        project_id,clip_id,track_id,x,y,revision=approval
        _id(project_id); _id(clip_id); _id(track_id)
        for coord in (x,y):
            _int(coord,POSITION_PERCENT_MIN,POSITION_PERCENT_MAX)
        if not isinstance(revision,str) or not REVISION.fullmatch(revision):
            raise ReadFault('INVALID_CLIP_POSITION_COPY_APPROVAL')
        super().__init__(data_root)
        try:
            self._ensure_publisher_private()
        except ReadFault:
            self.close()
            raise
        self._approval=approval
        self._used=False

    def apply_approved_clip_position_copy(self,project_id,clip_id,track_id,x_percent,y_percent,expected_revision):
        if (type(x_percent) is not int or type(y_percent) is not int
            or (project_id,clip_id,track_id,x_percent,y_percent,expected_revision)!=self._approval):
            raise ReadFault('CLIP_POSITION_NOT_APPROVED')
        with self._lock:
            if self._used:
                raise ReadFault('APPROVAL_ALREADY_USED')
            self._ensure_publisher_private()
            summary,_,_,project=self._read(project_id,include_project=True)
            if summary['revision']!=expected_revision:
                raise ReadFault('REVISION_MISMATCH')
            result,payload=_validated_result(clip_position_copy(project,{'projectId':project_id,'clipId':clip_id,
                'trackId':track_id,'xPercent':x_percent,'yPercent':y_percent,'expectedRevision':expected_revision},
                new_project_id=uuid4().hex))
            response={key:val for key,val in result.items() if key!='project'}
            self._publish(payload,result['projectId'],project_id,expected_revision)
            return response

class ApprovedPositionKeysCopyStore(PrivateApprovedCopyPublisher):
    """Set one exact position endpoint key pair in a private new project without media operations."""

    def __init__(self,data_root,approval):
        project_id,clip_id,track_id,x,y,end_x,end_y,revision=approval
        _id(project_id); _id(clip_id); _id(track_id)
        for coord in (x,y,end_x,end_y):
            _int(coord,POSITION_PERCENT_MIN,POSITION_PERCENT_MAX)
        if not isinstance(revision,str) or not REVISION.fullmatch(revision):
            raise ReadFault('INVALID_POSITION_KEYS_COPY_APPROVAL')
        super().__init__(data_root)
        try:
            self._ensure_publisher_private()
        except ReadFault:
            self.close()
            raise
        self._approval=approval
        self._used=False

    def apply_approved_position_keys_copy(self,project_id,clip_id,track_id,start_x_percent,start_y_percent,end_x_percent,end_y_percent,expected_revision):
        if (any(type(v) is not int for v in (start_x_percent,start_y_percent,end_x_percent,end_y_percent))
            or (project_id,clip_id,track_id,start_x_percent,start_y_percent,end_x_percent,end_y_percent,expected_revision)!=self._approval):
            raise ReadFault('POSITION_KEYS_NOT_APPROVED')
        with self._lock:
            if self._used:
                raise ReadFault('APPROVAL_ALREADY_USED')
            self._ensure_publisher_private()
            summary,_,_,project=self._read(project_id,include_project=True)
            if summary['revision']!=expected_revision:
                raise ReadFault('REVISION_MISMATCH')
            result,payload=_validated_result(position_keys_copy(project,{'projectId':project_id,'clipId':clip_id,
                'trackId':track_id,'startXPercent':start_x_percent,'startYPercent':start_y_percent,
                'endXPercent':end_x_percent,'endYPercent':end_y_percent,'expectedRevision':expected_revision},
                new_project_id=uuid4().hex))
            response={key:val for key,val in result.items() if key!='project'}
            self._publish(payload,result['projectId'],project_id,expected_revision)
            return response

class ApprovedOpacityKeysCopyStore(PrivateApprovedCopyPublisher):
    """Set one exact opacity endpoint key pair in a private new project without media operations."""

    def __init__(self,data_root,approval):
        project_id,clip_id,track_id,start,end,revision=approval
        _id(project_id); _id(clip_id); _id(track_id)
        for coord in (start,end):
            _int(coord,POSITION_PERCENT_MIN,POSITION_PERCENT_MAX)
        if not isinstance(revision,str) or not REVISION.fullmatch(revision):
            raise ReadFault('INVALID_OPACITY_KEYS_COPY_APPROVAL')
        super().__init__(data_root)
        try:
            self._ensure_publisher_private()
        except ReadFault:
            self.close()
            raise
        self._approval=approval
        self._used=False

    def apply_approved_opacity_keys_copy(self,project_id,clip_id,track_id,start_opacity_percent,end_opacity_percent,expected_revision):
        if (any(type(v) is not int for v in (start_opacity_percent,end_opacity_percent))
            or (project_id,clip_id,track_id,start_opacity_percent,end_opacity_percent,expected_revision)!=self._approval):
            raise ReadFault('OPACITY_KEYS_NOT_APPROVED')
        with self._lock:
            if self._used:
                raise ReadFault('APPROVAL_ALREADY_USED')
            self._ensure_publisher_private()
            summary,_,_,project=self._read(project_id,include_project=True)
            if summary['revision']!=expected_revision:
                raise ReadFault('REVISION_MISMATCH')
            result,payload=_validated_result(opacity_keys_copy(project,{'projectId':project_id,'clipId':clip_id,
                'trackId':track_id,'startOpacityPercent':start_opacity_percent,'endOpacityPercent':end_opacity_percent,'expectedRevision':expected_revision},
                new_project_id=uuid4().hex))
            response={key:val for key,val in result.items() if key!='project'}
            self._publish(payload,result['projectId'],project_id,expected_revision)
            return response

class ApprovedBrightnessKeysCopyStore(PrivateApprovedCopyPublisher):
    """Set one exact brightness endpoint key pair in a private new project without media operations."""

    def __init__(self,data_root,approval):
        project_id,clip_id,track_id,start,end,revision=approval
        _id(project_id); _id(clip_id); _id(track_id)
        for coord in (start,end):
            _int(coord,BRIGHTNESS_PERCENT_MIN,BRIGHTNESS_PERCENT_MAX)
        if not isinstance(revision,str) or not REVISION.fullmatch(revision):
            raise ReadFault('INVALID_BRIGHTNESS_KEYS_COPY_APPROVAL')
        super().__init__(data_root)
        try:
            self._ensure_publisher_private()
        except ReadFault:
            self.close()
            raise
        self._approval=approval
        self._used=False

    def apply_approved_brightness_keys_copy(self,project_id,clip_id,track_id,start_brightness_percent,end_brightness_percent,expected_revision):
        if (any(type(v) is not int for v in (start_brightness_percent,end_brightness_percent))
            or (project_id,clip_id,track_id,start_brightness_percent,end_brightness_percent,expected_revision)!=self._approval):
            raise ReadFault('BRIGHTNESS_KEYS_NOT_APPROVED')
        with self._lock:
            if self._used:
                raise ReadFault('APPROVAL_ALREADY_USED')
            self._ensure_publisher_private()
            summary,_,_,project=self._read(project_id,include_project=True)
            if summary['revision']!=expected_revision:
                raise ReadFault('REVISION_MISMATCH')
            result,payload=_validated_result(brightness_keys_copy(project,{'projectId':project_id,'clipId':clip_id,
                'trackId':track_id,'startBrightnessPercent':start_brightness_percent,'endBrightnessPercent':end_brightness_percent,'expectedRevision':expected_revision},
                new_project_id=uuid4().hex))
            response={key:val for key,val in result.items() if key!='project'}
            self._publish(payload,result['projectId'],project_id,expected_revision)
            return response

class ApprovedPositionEaseCopyStore(PrivateApprovedCopyPublisher):
    """Set one exact position easing mode in a private new project without media operations."""

    def __init__(self,data_root,approval):
        project_id,clip_id,track_id,easing,revision=approval
        _id(project_id); _id(clip_id); _id(track_id)
        if easing not in POSITION_EASES:raise ReadFault("INVALID_POSITION_EASE_COPY_APPROVAL")
        if not isinstance(revision,str) or not REVISION.fullmatch(revision):
            raise ReadFault('INVALID_POSITION_EASE_COPY_APPROVAL')
        super().__init__(data_root)
        try:
            self._ensure_publisher_private()
        except ReadFault:
            self.close()
            raise
        self._approval=approval
        self._used=False

    def apply_approved_position_ease_copy(self,project_id,clip_id,track_id,easing,expected_revision):
        if (type(easing) is not str
            or (project_id,clip_id,track_id,easing,expected_revision)!=self._approval):
            raise ReadFault('POSITION_EASE_NOT_APPROVED')
        with self._lock:
            if self._used:
                raise ReadFault('APPROVAL_ALREADY_USED')
            self._ensure_publisher_private()
            summary,_,_,project=self._read(project_id,include_project=True)
            if summary['revision']!=expected_revision:
                raise ReadFault('REVISION_MISMATCH')
            result,payload=_validated_result(position_ease_copy(project,{'projectId':project_id,'clipId':clip_id,
                'trackId':track_id,'easing':easing,'expectedRevision':expected_revision},
                new_project_id=uuid4().hex))
            response={key:val for key,val in result.items() if key!='project'}
            self._publish(payload,result['projectId'],project_id,expected_revision)
            return response

class ApprovedMotionSplitCopyStore(PrivateApprovedCopyPublisher):
    """Set one exact animation split in a private new project without media operations."""

    def __init__(self,data_root,approval):
        project_id,clip_id,track_id,at_frame,revision=approval
        _id(project_id); _id(clip_id); _id(track_id)
        _int(at_frame,0,MAX_SECONDS*max(FPS))
        if not isinstance(revision,str) or not REVISION.fullmatch(revision):
            raise ReadFault('INVALID_MOTION_SPLIT_COPY_APPROVAL')
        super().__init__(data_root)
        try:
            self._ensure_publisher_private()
        except ReadFault:
            self.close()
            raise
        self._approval=approval
        self._used=False

    def apply_approved_motion_split_copy(self,project_id,clip_id,track_id,at_frame,expected_revision):
        if (type(at_frame) is not int
            or (project_id,clip_id,track_id,at_frame,expected_revision)!=self._approval):
            raise ReadFault('MOTION_SPLIT_NOT_APPROVED')
        with self._lock:
            if self._used:
                raise ReadFault('APPROVAL_ALREADY_USED')
            self._ensure_publisher_private()
            summary,_,_,project=self._read(project_id,include_project=True)
            if summary['revision']!=expected_revision:
                raise ReadFault('REVISION_MISMATCH')
            result,payload=_validated_result(motion_split_copy(project,{'projectId':project_id,'clipId':clip_id,
                'trackId':track_id,'atFrame':at_frame,'expectedRevision':expected_revision},
                new_project_id=uuid4().hex,right_clip_id=uuid4().hex))
            response={key:val for key,val in result.items() if key!='project'}
            self._publish(payload,result['projectId'],project_id,expected_revision)
            return response

class ApprovedAudioFadesCopyStore(PrivateApprovedCopyPublisher):
    """Set one exact paired audio fade in a new local project copy only."""

    def __init__(self,data_root,approval):
        project_id,clip_id,track_id,fade_in,fade_out,revision=approval
        _id(project_id); _id(clip_id); _id(track_id)
        for duration in (fade_in,fade_out):
            _int(duration,0,MAX_FADE_FRAMES)
        if not isinstance(revision,str) or not REVISION.fullmatch(revision):
            raise ReadFault('INVALID_AUDIO_FADES_COPY_APPROVAL')
        super().__init__(data_root)
        try:
            self._ensure_publisher_private()
        except ReadFault:
            self.close()
            raise
        self._approval=approval
        self._used=False

    def apply_approved_audio_fades_copy(self,project_id,clip_id,track_id,fade_in_frames,fade_out_frames,expected_revision):
        if (type(fade_in_frames) is not int or type(fade_out_frames) is not int
            or (project_id,clip_id,track_id,fade_in_frames,fade_out_frames,expected_revision)!=self._approval):
            raise ReadFault('AUDIO_FADES_NOT_APPROVED')
        with self._lock:
            if self._used:
                raise ReadFault('APPROVAL_ALREADY_USED')
            self._ensure_publisher_private()
            summary,_,_,project=self._read(project_id,include_project=True)
            if summary['revision']!=expected_revision:
                raise ReadFault('REVISION_MISMATCH')
            result,payload=_validated_result(audio_fades_copy(project,{'projectId':project_id,'clipId':clip_id,
                'trackId':track_id,'fadeInFrames':fade_in_frames,'fadeOutFrames':fade_out_frames,'expectedRevision':expected_revision},
                new_project_id=uuid4().hex))
            response={key:val for key,val in result.items() if key!='project'}
            self._publish(payload,result['projectId'],project_id,expected_revision)
            return response

class ApprovedVideoFadesCopyStore(PrivateApprovedCopyPublisher):
    """Set one exact paired picture fade in a new local project copy only."""

    def __init__(self,data_root,approval):
        project_id,clip_id,track_id,fade_in,fade_out,revision=approval
        _id(project_id); _id(clip_id); _id(track_id)
        for duration in (fade_in,fade_out):
            _int(duration,0,MAX_FADE_FRAMES)
        if not isinstance(revision,str) or not REVISION.fullmatch(revision):
            raise ReadFault('INVALID_VIDEO_FADES_COPY_APPROVAL')
        super().__init__(data_root)
        try:
            self._ensure_publisher_private()
        except ReadFault:
            self.close()
            raise
        self._approval=approval
        self._used=False

    def apply_approved_video_fades_copy(self,project_id,clip_id,track_id,fade_in_frames,fade_out_frames,expected_revision):
        if (type(fade_in_frames) is not int or type(fade_out_frames) is not int
            or (project_id,clip_id,track_id,fade_in_frames,fade_out_frames,expected_revision)!=self._approval):
            raise ReadFault('VIDEO_FADES_NOT_APPROVED')
        with self._lock:
            if self._used:
                raise ReadFault('APPROVAL_ALREADY_USED')
            self._ensure_publisher_private()
            summary,_,_,project=self._read(project_id,include_project=True)
            if summary['revision']!=expected_revision:
                raise ReadFault('REVISION_MISMATCH')
            result,payload=_validated_result(video_fades_copy(project,{'projectId':project_id,'clipId':clip_id,
                'trackId':track_id,'fadeInFrames':fade_in_frames,'fadeOutFrames':fade_out_frames,'expectedRevision':expected_revision},
                new_project_id=uuid4().hex))
            response={key:val for key,val in result.items() if key!='project'}
            self._publish(payload,result['projectId'],project_id,expected_revision)
            return response

class ApprovedDissolveCopyStore(PrivateApprovedCopyPublisher):
    """Set one exact opaque dissolve in a new local project copy only."""

    def __init__(self,data_root,approval):
        project_id,clip_id,track_id,from_id,duration_frames,revision=approval
        _id(project_id); _id(clip_id); _id(track_id)
        _id(from_id); _int(duration_frames,1,MAX_DISSOLVE_FRAMES)
        if not isinstance(revision,str) or not REVISION.fullmatch(revision):
            raise ReadFault('INVALID_DISSOLVE_COPY_APPROVAL')
        super().__init__(data_root)
        try:
            self._ensure_publisher_private()
        except ReadFault:
            self.close()
            raise
        self._approval=approval
        self._used=False

    def apply_approved_dissolve_copy(self,project_id,clip_id,track_id,from_clip_id,duration_frames,expected_revision):
        if (type(duration_frames) is not int
            or (project_id,clip_id,track_id,from_clip_id,duration_frames,expected_revision)!=self._approval):
            raise ReadFault('DISSOLVE_NOT_APPROVED')
        with self._lock:
            if self._used:
                raise ReadFault('APPROVAL_ALREADY_USED')
            self._ensure_publisher_private()
            summary,_,_,project=self._read(project_id,include_project=True)
            if summary['revision']!=expected_revision:
                raise ReadFault('REVISION_MISMATCH')
            result,payload=_validated_result(dissolve_copy(project,{'projectId':project_id,'clipId':clip_id,
                'trackId':track_id,'fromClipId':from_clip_id,'durationFrames':duration_frames,'expectedRevision':expected_revision},
                new_project_id=uuid4().hex))
            response={key:val for key,val in result.items() if key!='project'}
            self._publish(payload,result['projectId'],project_id,expected_revision)
            return response

class ApprovedWipeCopyStore(PrivateApprovedCopyPublisher):
    """Set one exact opaque wipe in a new local project copy only."""

    def __init__(self,data_root,approval):
        project_id,clip_id,track_id,from_id,duration_frames,transition_kind,revision=approval
        _id(project_id); _id(clip_id); _id(track_id)
        _id(from_id); _int(duration_frames,1,MAX_DISSOLVE_FRAMES)
        if transition_kind not in WIPE_KINDS or not isinstance(revision,str) or not REVISION.fullmatch(revision):
            raise ReadFault('INVALID_WIPE_COPY_APPROVAL')
        super().__init__(data_root)
        try:
            self._ensure_publisher_private()
        except ReadFault:
            self.close()
            raise
        self._approval=approval
        self._used=False

    def apply_approved_wipe_copy(self,project_id,clip_id,track_id,from_clip_id,duration_frames,transition_kind,expected_revision):
        if (type(duration_frames) is not int
            or (project_id,clip_id,track_id,from_clip_id,duration_frames,transition_kind,expected_revision)!=self._approval):
            raise ReadFault('WIPE_NOT_APPROVED')
        with self._lock:
            if self._used:
                raise ReadFault('APPROVAL_ALREADY_USED')
            self._ensure_publisher_private()
            summary,_,_,project=self._read(project_id,include_project=True)
            if summary['revision']!=expected_revision:
                raise ReadFault('REVISION_MISMATCH')
            result,payload=_validated_result(wipe_copy(project,{'projectId':project_id,'clipId':clip_id,
                'trackId':track_id,'fromClipId':from_clip_id,'durationFrames':duration_frames,'transitionKind':transition_kind,'expectedRevision':expected_revision},
                new_project_id=uuid4().hex))
            response={key:val for key,val in result.items() if key!='project'}
            self._publish(payload,result['projectId'],project_id,expected_revision)
            return response

class ApprovedSpatialTransitionCopyStore(PrivateApprovedCopyPublisher):
    """Set one exact push or slide in a new local project copy only."""

    def __init__(self,data_root,approval):
        project_id,clip_id,track_id,from_id,duration_frames,transition_kind,revision=approval
        _id(project_id); _id(clip_id); _id(track_id)
        _id(from_id); _int(duration_frames,1,MAX_DISSOLVE_FRAMES)
        if transition_kind not in SPATIAL_TRANSITION_KINDS or not isinstance(revision,str) or not REVISION.fullmatch(revision):
            raise ReadFault('INVALID_SPATIAL_TRANSITION_COPY_APPROVAL')
        super().__init__(data_root)
        try:
            self._ensure_publisher_private()
        except ReadFault:
            self.close()
            raise
        self._approval=approval
        self._used=False

    def apply_approved_spatial_transition_copy(self,project_id,clip_id,track_id,from_clip_id,duration_frames,transition_kind,expected_revision):
        if (type(duration_frames) is not int
            or (project_id,clip_id,track_id,from_clip_id,duration_frames,transition_kind,expected_revision)!=self._approval):
            raise ReadFault('SPATIAL_TRANSITION_NOT_APPROVED')
        with self._lock:
            if self._used:
                raise ReadFault('APPROVAL_ALREADY_USED')
            self._ensure_publisher_private()
            summary,_,_,project=self._read(project_id,include_project=True)
            if summary['revision']!=expected_revision:
                raise ReadFault('REVISION_MISMATCH')
            result,payload=_validated_result(spatial_transition_copy(project,{'projectId':project_id,'clipId':clip_id,
                'trackId':track_id,'fromClipId':from_clip_id,'durationFrames':duration_frames,'transitionKind':transition_kind,'expectedRevision':expected_revision},
                new_project_id=uuid4().hex))
            response={key:val for key,val in result.items() if key!='project'}
            self._publish(payload,result['projectId'],project_id,expected_revision)
            return response

class ApprovedColorDipCopyStore(PrivateApprovedCopyPublisher):
    """Set one exact dip to black or white in a new local project copy only."""

    def __init__(self,data_root,approval):
        project_id,clip_id,track_id,from_id,duration_frames,transition_kind,revision=approval
        _id(project_id); _id(clip_id); _id(track_id)
        _id(from_id); _int(duration_frames,1,MAX_DISSOLVE_FRAMES)
        if transition_kind not in COLOR_DIP_KINDS or not isinstance(revision,str) or not REVISION.fullmatch(revision):
            raise ReadFault('INVALID_COLOR_DIP_COPY_APPROVAL')
        super().__init__(data_root)
        try:
            self._ensure_publisher_private()
        except ReadFault:
            self.close()
            raise
        self._approval=approval
        self._used=False

    def apply_approved_color_dip_copy(self,project_id,clip_id,track_id,from_clip_id,duration_frames,transition_kind,expected_revision):
        if (type(duration_frames) is not int
            or (project_id,clip_id,track_id,from_clip_id,duration_frames,transition_kind,expected_revision)!=self._approval):
            raise ReadFault('COLOR_DIP_NOT_APPROVED')
        with self._lock:
            if self._used:
                raise ReadFault('APPROVAL_ALREADY_USED')
            self._ensure_publisher_private()
            summary,_,_,project=self._read(project_id,include_project=True)
            if summary['revision']!=expected_revision:
                raise ReadFault('REVISION_MISMATCH')
            result,payload=_validated_result(color_dip_copy(project,{'projectId':project_id,'clipId':clip_id,
                'trackId':track_id,'fromClipId':from_clip_id,'durationFrames':duration_frames,'transitionKind':transition_kind,'expectedRevision':expected_revision},
                new_project_id=uuid4().hex))
            response={key:val for key,val in result.items() if key!='project'}
            self._publish(payload,result['projectId'],project_id,expected_revision)
            return response

class ApprovedMotionMatchCopyStore(PrivateApprovedCopyPublisher):
    """Set one exact motion match in a new local project copy only."""

    def __init__(self,data_root,approval):
        project_id,clip_id,track_id,from_id,duration_frames,dx_percent,dy_percent,revision=approval
        _id(project_id); _id(clip_id); _id(track_id)
        _id(from_id); _int(duration_frames,1,MATCH_MCP_MAX_FRAMES)
        _int(dx_percent,-MATCH_OFFSET_PERCENT,MATCH_OFFSET_PERCENT)
        _int(dy_percent,-MATCH_OFFSET_PERCENT,MATCH_OFFSET_PERCENT)
        if not (dx_percent or dy_percent) or not isinstance(revision,str) or not REVISION.fullmatch(revision):
            raise ReadFault('INVALID_MOTION_MATCH_COPY_APPROVAL')
        super().__init__(data_root)
        try:
            self._ensure_publisher_private()
        except ReadFault:
            self.close()
            raise
        self._approval=approval
        self._used=False

    def apply_approved_motion_match_copy(self,project_id,clip_id,track_id,from_clip_id,duration_frames,dx_percent,dy_percent,expected_revision):
        if (any(type(v) is not int for v in (duration_frames,dx_percent,dy_percent))
            or (project_id,clip_id,track_id,from_clip_id,duration_frames,dx_percent,dy_percent,expected_revision)!=self._approval):
            raise ReadFault('MOTION_MATCH_NOT_APPROVED')
        with self._lock:
            if self._used:
                raise ReadFault('APPROVAL_ALREADY_USED')
            self._ensure_publisher_private()
            summary,_,_,project=self._read(project_id,include_project=True)
            if summary['revision']!=expected_revision:
                raise ReadFault('REVISION_MISMATCH')
            result,payload=_validated_result(motion_match_copy(project,{'projectId':project_id,'clipId':clip_id,
                'trackId':track_id,'fromClipId':from_clip_id,'durationFrames':duration_frames,'dxPercent':dx_percent,'dyPercent':dy_percent,'expectedRevision':expected_revision},
                new_project_id=uuid4().hex))
            response={key:val for key,val in result.items() if key!='project'}
            self._publish(payload,result['projectId'],project_id,expected_revision)
            return response

class ApprovedTitleSizeCopyStore(PrivateApprovedCopyPublisher):
    """Set an exact title font size in a private new project without text exposure."""

    def __init__(self,data_root,approval):
        project_id,clip_id,track_id,size,revision=approval
        _id(project_id); _id(clip_id); _id(track_id); _int(size,FONT_SIZE_MIN,FONT_SIZE_MAX)
        if not isinstance(revision,str) or not REVISION.fullmatch(revision):
            raise ReadFault('INVALID_TITLE_SIZE_COPY_APPROVAL')
        super().__init__(data_root)
        try:
            self._ensure_publisher_private()
        except ReadFault:
            self.close()
            raise
        self._approval=approval
        self._used=False

    def apply_approved_title_size_copy(self,project_id,clip_id,track_id,font_size_px,expected_revision):
        if (type(font_size_px) is not int
            or (project_id,clip_id,track_id,font_size_px,expected_revision)!=self._approval):
            raise ReadFault('TITLE_SIZE_NOT_APPROVED')
        with self._lock:
            if self._used:
                raise ReadFault('APPROVAL_ALREADY_USED')
            self._ensure_publisher_private()
            summary,_,_,project=self._read(project_id,include_project=True)
            if summary['revision']!=expected_revision:
                raise ReadFault('REVISION_MISMATCH')
            result,payload=_validated_result(title_size_copy(project,{'projectId':project_id,'clipId':clip_id,
                'trackId':track_id,'fontSizePx':font_size_px,'expectedRevision':expected_revision},
                new_project_id=uuid4().hex))
            response={key:val for key,val in result.items() if key!='project'}
            self._publish(payload,result['projectId'],project_id,expected_revision)
            return response


class ApprovedTitleColorCopyStore(PrivateApprovedCopyPublisher):
    """Set an exact title color in a private new project without text exposure."""

    def __init__(self,data_root,approval):
        project_id,clip_id,track_id,color,revision=approval
        _id(project_id); _id(clip_id); _id(track_id)
        if not is_title_color(color) or not isinstance(revision,str) or not REVISION.fullmatch(revision):
            raise ReadFault('INVALID_TITLE_COLOR_COPY_APPROVAL')
        super().__init__(data_root)
        try:
            self._ensure_publisher_private()
        except ReadFault:
            self.close()
            raise
        self._approval=approval
        self._used=False

    def apply_approved_title_color_copy(self,project_id,clip_id,track_id,color_hex,expected_revision):
        if (not is_title_color(color_hex)
            or (project_id,clip_id,track_id,color_hex,expected_revision)!=self._approval):
            raise ReadFault('TITLE_COLOR_NOT_APPROVED')
        with self._lock:
            if self._used:
                raise ReadFault('APPROVAL_ALREADY_USED')
            self._ensure_publisher_private()
            summary,_,_,project=self._read(project_id,include_project=True)
            if summary['revision']!=expected_revision:
                raise ReadFault('REVISION_MISMATCH')
            result,payload=_validated_result(title_color_copy(project,{'projectId':project_id,'clipId':clip_id,
                'trackId':track_id,'colorHex':color_hex,'expectedRevision':expected_revision},
                new_project_id=uuid4().hex))
            response={key:val for key,val in result.items() if key!='project'}
            self._publish(payload,result['projectId'],project_id,expected_revision)
            return response

def _canonical_edits(edits):
    return json.dumps(edits,sort_keys=True,separators=(',', ':'),allow_nan=False)


class ApprovedReduceBatchStore(PrivateApprovedCopyPublisher):
    """Allow an exact ordered trim/omission plan to create one new local copy."""

    def __init__(self,data_root,project_id,edits,revision):
        _id(project_id)
        if not isinstance(revision,str) or not REVISION.fullmatch(revision):
            raise ReadFault('INVALID_REDUCE_BATCH_COPY_APPROVAL')
        super().__init__(data_root)
        try:
            self._ensure_publisher_private()
            self._validate_reduce_edit_batch(project_id,edits,revision)
        except ReadFault:
            self.close()
            raise
        self._approval=(project_id,_canonical_edits(edits),revision)
        self._used=False

    def apply_approved_reduce_batch_copy(self,project_id,edits,expected_revision):
        # Exact canonical JSON comparison preserves list order and scalar types.
        if (project_id,_canonical_edits(edits),expected_revision)!=self._approval:
            raise ReadFault('REDUCE_BATCH_NOT_APPROVED')
        with self._lock:
            if self._used:
                raise ReadFault('APPROVAL_ALREADY_USED')
            self._ensure_publisher_private()
            reviewed,project=self._preflight_reduce_edit_batch(project_id,edits,expected_revision)
            result,payload=_validated_result(apply_reduce_plans(project,reviewed,new_project_id=uuid4().hex))
            self._publish(payload,result['projectId'],project_id,expected_revision)
            return {key:value for key,value in result.items() if key!='project'}

class ApprovedPropertyBatchStore(PrivateApprovedCopyPublisher):
    """Allow one ordered, independently checked batch; original remains unchanged."""

    def __init__(self,data_root,project_id,edits,revision):
        _id(project_id)
        if not isinstance(revision,str) or not REVISION.fullmatch(revision) or not valid_shape(edits):
            raise ReadFault('INVALID_PROPERTY_BATCH_COPY_APPROVAL')
        super().__init__(data_root)
        try:
            self._ensure_publisher_private()
        except ReadFault:
            self.close()
            raise
        self._approval=(project_id,_canonical_edits(edits),revision)
        self._used=False

    def apply_approved_property_batch_copy(self,project_id,edits,expected_revision):
        if not valid_shape(edits) or (project_id,_canonical_edits(edits),expected_revision)!=self._approval:
            raise ReadFault('PROPERTY_BATCH_NOT_APPROVED')
        with self._lock:
            if self._used:raise ReadFault('APPROVAL_ALREADY_USED')
            self._ensure_publisher_private()
            summary,_,_,project=self._read(project_id,include_project=True)
            if summary['revision']!=expected_revision:raise ReadFault('REVISION_MISMATCH')
            result,payload=_validated_result(property_batch(project,project_id,edits,expected_revision,new_project_id=uuid4().hex))
            self._publish(payload,result['projectId'],project_id,expected_revision)
            return {key:value for key,value in result.items() if key!='project'}

class ApprovedMixedTransactionStore(PrivateApprovedCopyPublisher):
    """Publish independent timing and property changes as one immutable-source copy."""

    def __init__(self,data_root,project_id,plan,revision):
        super().__init__(data_root)
        try:
            self._ensure_publisher_private()
            self._validate_mixed_transaction(project_id,plan,revision)
        except ReadFault:
            self.close()
            raise
        self._approval=(project_id,_canonical_edits(plan),revision)
        self._used=False

    def apply_approved_mixed_transaction_copy(self,project_id,plan,expected_revision):
        if (project_id,_canonical_edits(plan),expected_revision)!=self._approval:
            raise ReadFault('MIXED_TRANSACTION_NOT_APPROVED')
        with self._lock:
            if self._used:raise ReadFault('APPROVAL_ALREADY_USED')
            self._ensure_publisher_private()
            preview,project=self._preflight_mixed_transaction(project_id,plan,expected_revision)
            result,payload=_validated_result(apply_mixed_plans(project,preview,new_project_id=uuid4().hex))
            self._publish(payload,result['projectId'],project_id,expected_revision)
            return {key:value for key,value in result.items() if key!='project'}
