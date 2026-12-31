"""Restore one approved owner-private native draft into a separate saved copy."""
import json
import os
import re
import stat
from uuid import uuid4

from edit_preflight import _canonical, snapshot_revision
from edit_split_copy import _reserved_ids
from mcp_range_plan_store import RangePlanStore, _signature
from mcp_read_store import (DIR_FLAGS, MAX_BYTES, READ_FLAGS, REVISION,
                            ReadFault, _id, _pairs, _snapshot, _unknown_constant)
from mcp_ripple_delete import ordinary_ripple_clip
from mcp_split_copy_store import PrivateApprovedCopyPublisher, _validated_result

_SLOTS=re.compile(r'[0-9a-f]{32}-[A-Za-z0-9_-]{1,64}')
_TOP={'version','id','name','width','height','fps','tracks','assets','clips','markers','exportRange'}
_CLIP={'id','trackId','kind','start','sourceIn','duration','assetId','x','y','scale',
       'opacity','rotation','volume','brightness','cropLeft','cropRight','cropTop','cropBottom',
       'maskShape','maskFeather','maskInvert','maskX','maskY','maskWidth','maskHeight',
       'contrast','saturation','fadeIn','fadeOut','audioFadeIn','audioFadeOut','endX','endY'}
_TRACK={'id','name','type','muted','locked','syncRipple','audioGainDb','audioSolo','editOff','insertTarget'}


def _validate(project_id,slot,expected_revision,draft_revision):
    _id(project_id)
    if type(slot) is not str or not _SLOTS.fullmatch(slot) or slot[33:]!=project_id:
        raise ReadFault('INVALID_RECOVERY_SLOT')
    if any(type(value) is not str or not REVISION.fullmatch(value)
           for value in (expected_revision,draft_revision)):
        raise ReadFault('INVALID_REVISION')


def _private_directory(fd):
    info=os.fstat(fd)
    if info.st_uid!=os.geteuid() or info.st_mode & (stat.S_IRWXG|stat.S_IRWXO):
        raise ReadFault('RECOVERY_STORE_NOT_PRIVATE')


class ApprovedNativeRecoveryStore(PrivateApprovedCopyPublisher,RangePlanStore):
    def __init__(self,data_root,approval):
        _validate(*approval)
        super().__init__(data_root)
        self._recovery_fd=None
        try:
            self._ensure_publisher_private()
            root=os.open(data_root,DIR_FLAGS)
            try:
                # The same root pinned by the base class must also be the
                # parent of the recovery descriptor we are about to bind.
                projects=os.stat('projects',dir_fd=root,follow_symlinks=False)
                pinned=os.fstat(self._fd)
                if not stat.S_ISDIR(projects.st_mode) or (projects.st_dev,projects.st_ino)!=(pinned.st_dev,pinned.st_ino):
                    raise ReadFault('RECOVERY_ROOT_UNAVAILABLE')
                self._recovery_fd=os.open('recovery',DIR_FLAGS,dir_fd=root)
            finally:os.close(root)
            _private_directory(self._recovery_fd)
        except OSError:
            self.close()
            raise ReadFault('RECOVERY_ROOT_UNAVAILABLE') from None
        except ReadFault:
            self.close()
            raise
        self._approval=approval
        self._used=False

    def close(self):
        with self._lock:
            if self._recovery_fd is not None:
                os.close(self._recovery_fd)
                self._recovery_fd=None
        super().close()

    def _read_draft(self,project_id,slot):
        try:
            _private_directory(self._recovery_fd)
            name=slot+'.json'
            fd=os.open(name,READ_FLAGS,dir_fd=self._recovery_fd)
            with os.fdopen(fd,'rb') as stream:
                initial=os.fstat(stream.fileno())
                if (not stat.S_ISREG(initial.st_mode) or initial.st_nlink!=1
                    or initial.st_uid!=os.geteuid() or initial.st_mode&(stat.S_IRWXG|stat.S_IRWXO)):
                    raise ReadFault('RECOVERY_SLOT_NOT_PRIVATE')
                if not 0<initial.st_size<=MAX_BYTES:raise ReadFault('RECOVERY_SLOT_INVALID')
                raw=stream.read(MAX_BYTES+1)
                final=os.fstat(stream.fileno())
            if (len(raw)!=initial.st_size or _signature(initial)!=_signature(final)
                or _signature(os.stat(name,dir_fd=self._recovery_fd,follow_symlinks=False))!=_signature(initial)):
                raise ReadFault('RECOVERY_SLOT_CHANGED')
        except OSError:raise ReadFault('RECOVERY_SLOT_UNAVAILABLE') from None
        try:
            wrapper=json.loads(raw.decode('utf8'),object_pairs_hook=_pairs,parse_constant=_unknown_constant)
            if type(wrapper) is not dict or set(wrapper)!={'project'}:
                raise ValueError
            summary,_,_,project=_snapshot(_canonical(wrapper['project']),project_id,include_project=True)
        except (ValueError,RecursionError,OverflowError,UnicodeError):
            raise ReadFault('RECOVERY_SLOT_INVALID') from None
        return summary,project,_signature(initial)

    def _plan(self,project_id,slot,expected_revision,draft_revision):
        self._ensure_publisher_private()
        saved_summary,_,_,saved=self._read(project_id,include_project=True)
        if saved_summary['revision']!=expected_revision:raise ReadFault('REVISION_MISMATCH')
        summary,draft,signature=self._read_draft(project_id,slot)
        if summary['revision']!=draft_revision:raise ReadFault('RECOVERY_REVISION_MISMATCH')
        if draft_revision==expected_revision:raise ReadFault('RECOVERY_NO_CHANGE')
        if set(draft)!=_TOP or any(draft.get(k)!=saved.get(k) for k in ('width','height','fps','assets','tracks','markers','exportRange')):
            raise ReadFault('RECOVERY_UNSUPPORTED_SNAPSHOT')
        if (not 1<=len(draft['clips'])<=16 or not isinstance(draft['assets'],list) or len(draft['assets'])>16
            or any(not set(t)<=_TRACK for t in draft['tracks'])):
            raise ReadFault('RECOVERY_UNSUPPORTED_SNAPSHOT')
        if any(clip['kind'] not in ('video','audio') or not set(clip)<=_CLIP
               or clip.get('maskShape','none')!='none' or clip.get('maskInvert')
               for clip in draft['clips']):
            raise ReadFault('RECOVERY_UNSUPPORTED_SNAPSHOT')
        # Permit only timeline/source-window changes (and project name).
        # Cross-check non-geometric fields against the exact saved identity,
        # so an invalid modified setting never passes through as a recovery.
        omit={'start','sourceIn','duration'}
        original_by_id={c['id']:{k:v for k,v in c.items() if k not in omit} for c in saved['clips']}
        draft_by_id={c['id']:{k:v for k,v in c.items() if k not in omit} for c in draft['clips']}
        if original_by_id!=draft_by_id:
            raise ReadFault('RECOVERY_UNSUPPORTED_SNAPSHOT')
        # The native draft endpoint has already normalized this owned slot.
        # Recheck frame/source bounds, known IDs and source registration, without
        # executing the general native validator or opening media content.
        for clip in draft['clips']:
            ordinary_ripple_clip(draft,project_id,clip['id'],draft_revision)
        self._verified_inventory(draft['assets'])
        name=draft.get('name')
        if (type(name) is not str or not name or len(name)!=len(name.strip())
            or len(name.encode('utf-16-le'))>136 or any(ord(c)<32 or c in '/\\:' for c in name)):
            raise ReadFault('RECOVERY_UNSUPPORTED_SNAPSHOT')
        return {'ok':True,'kind':'native_recovery_preview','projectId':project_id,'revision':expected_revision,
                'draftRevision':draft_revision,'clipCount':summary['clipCount'],'trackCount':summary['trackCount'],
                'durationFrames':summary['durationFrames'],'fps':summary['fps'],
                'registeredSourcesChecked':True,'mediaDecoded':False,'sourceUnchanged':True},draft,signature

    def _scope(self,args):
        _validate(*args)
        if args!=self._approval:raise ReadFault('RECOVERY_NOT_APPROVED')

    def preview_native_recovery(self,project_id,slot,expected_revision,draft_revision):
        args=(project_id,slot,expected_revision,draft_revision)
        self._scope(args)
        with self._lock:
            plan,_,_=self._plan(*args)
            return plan

    def apply_approved_native_recovery_copy(self,project_id,slot,expected_revision,draft_revision):
        args=(project_id,slot,expected_revision,draft_revision)
        self._scope(args)
        with self._lock:
            if self._used:raise ReadFault('APPROVAL_ALREADY_USED')
            plan,draft,signature=self._plan(*args)
            pid=uuid4().hex
            if pid in _reserved_ids(draft):raise ReadFault('ID_COLLISION')
            draft['id']=pid
            draft['name']+=' (복구본)'
            result,payload=_validated_result(plan|{'kind':'native_recovery_copy','sourceProjectId':project_id,
                'sourceRevision':expected_revision,'projectId':pid,'revision':snapshot_revision(draft),'project':draft})
            latest,_,final_signature=self._read_draft(project_id,slot)
            if latest['revision']!=draft_revision or final_signature!=signature:
                raise ReadFault('RECOVERY_REVISION_MISMATCH')
            self._publish(payload,pid,project_id,expected_revision)
            return {k:v for k,v in result.items() if k!='project'}
