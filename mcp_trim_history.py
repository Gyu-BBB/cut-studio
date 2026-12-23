"""One owner-approved reversible hard trim between two immutable saved snapshots.

The relationship must exactly match the shared native shortening-only planner.
This is not the browser's live undo stack, nor arbitrary history import.
"""
from copy import deepcopy
from uuid import uuid4

from clip_opacity_edit import ordinary_visual_error
from clip_volume_edit import _checked_clip
from edit_preflight import _canonical,_frame,_number
from edit_split_copy import _reserved_ids,trim_copy
from mcp_read_store import ReadFault,REVISION,_id,snapshot_revision
from mcp_split_copy_store import PrivateApprovedCopyPublisher,_validated_result


class ApprovedTrimHistoryStore(PrivateApprovedCopyPublisher):
    def __init__(self,root,approval):
        before,after,clip,track,rev_before,rev_after,direction=approval
        for ident in (before,after,clip,track):_id(ident)
        if before==after or direction not in ('undo','redo') or any(
                type(rev) is not str or not REVISION.fullmatch(rev) for rev in (rev_before,rev_after)):
            raise ReadFault('INVALID_TRIM_HISTORY_APPROVAL')
        super().__init__(root)
        try:self._ensure_publisher_private()
        except ReadFault:
            self.close();raise
        self._approval=tuple(approval)
        self._used=False

    def _read_pair(self,before_id,after_id,clip_id,track_id,before_rev,after_rev,direction,*,apply):
        if (before_id,after_id,clip_id,track_id,before_rev,after_rev,direction)!=self._approval:
            raise ReadFault('TRIM_HISTORY_NOT_APPROVED')
        with self._lock:
            if self._used:raise ReadFault('APPROVAL_ALREADY_USED')
            self._ensure_publisher_private()
            first_summary,_,_,first=self._read(before_id,include_project=True)
            last_summary,_,_,last=self._read(after_id,include_project=True)
            if (first_summary['revision'],last_summary['revision'])!=(before_rev,after_rev):
                raise ReadFault('REVISION_MISMATCH')
            request={'projectId':before_id,'clipId':clip_id,'trackId':track_id,'expectedRevision':before_rev}
            state,error=_checked_clip(first,request,set(request))
            if error:raise ReadFault(error['error']['code'])
            saved,_,clip,track,clips,assets=state
            if error:=ordinary_visual_error(saved,clip,track,clips,assets,kinds=('video',)):
                raise ReadFault(error['error']['code'])
            neutral={'x':.5,'y':.5,'scale':1,'rotation':0,'opacity':1,'brightness':0,'contrast':1,'saturation':1,
                     'cropLeft':0,'cropRight':0,'cropTop':0,'cropBottom':0}
            if (len(clips)!=1 or len(assets)!=1 or len(saved['tracks'])!=1 or track.get('hidden') or track.get('muted')
                    or any(saved.get(k) for k in ('nestedSequences','multicamGroups','trackAdjustment','trackColorAdjustment'))
                    or any(clip.get(k) for k in ('crop','maskSourceSpan','privacyMosaic','frameInterpolation','audioMuted',
                                                'audioFX','audioCrossfade','audioFadeIn','audioFadeOut'))
                    or any(not _number(clip.get(k,v)) or clip.get(k,v)!=v for k,v in neutral.items())):
                raise ReadFault('TRIM_HISTORY_ORDINARY_SCOPE')
            other=next((row for row in last['clips'] if row['id']==clip_id),None)
            if other is None:raise ReadFault('TRIM_HISTORY_RELATION_MISMATCH')
            fps=saved['fps']
            start,length=(_frame(other.get(k),fps) for k in ('start','duration'))
            if start is None or length is None:raise ReadFault('TRIM_HISTORY_RELATION_MISMATCH')
            trim,_=_validated_result(trim_copy(first,{
                'projectId':before_id,'clipId':clip_id,'startFrame':start,'endFrameExclusive':start+length,
                'expectedRevision':before_rev},new_project_id=after_id))
            if _canonical(trim['project'])!=_canonical(last):
                raise ReadFault('TRIM_HISTORY_RELATION_MISMATCH')
            def span(row):
                return {key:row[key] for key in ('sequenceInFrame','sequenceOutFrame','sourceInFrame','sourceOutFrame')}
            result={'ok':True,'kind':'trim_history_preview','createdProject':False,'direction':direction,
                    'beforeProjectId':before_id,'afterProjectId':after_id,'beforeRevision':before_rev,'afterRevision':after_rev,
                    'clipId':clip_id,'trackId':track_id,'fps':fps,'before':span(trim['before']),
                    'after':span(trim['changes'][0]),'nativeBrowserHistoryAccessed':False,'filesVerified':False}
            if not apply:return result
            source=first if direction=='undo' else last
            fresh=uuid4().hex
            if fresh in _reserved_ids(first)|_reserved_ids(last):raise ReadFault('ID_COLLISION')
            copied=deepcopy(source);copied['id']=fresh
            revision=snapshot_revision(copied)
            _,payload=_validated_result({'ok':True,'projectId':fresh,'revision':revision,'project':copied})
            self._publish(payload,fresh,before_id,before_rev,additional_sources=((after_id,after_rev),))
            return result|{'kind':'trim_history_copy','createdProject':True,'projectId':fresh,'revision':revision}

    def preview(self,*args):
        return self._read_pair(*args,apply=False)

    def apply(self,*args):
        return self._read_pair(*args,apply=True)
