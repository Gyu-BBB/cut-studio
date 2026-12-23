"""Only an exactly approved protected extent record; no ordinary project/media access."""
import hashlib
import os
from pathlib import Path
import stat
import threading

import mask_extent_store as native
import mask_extent_workbench as core
from mcp_read_store import ReadFault

DIR_FLAGS=os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW


class ApprovedExtentPlanStore:
    def __init__(self,root,approval):
        token,ident,revision,digest=approval
        if (not native._id(token) or not native._id(ident) or not native._revision(revision)
            or not native._sha(digest) or not Path(root).is_absolute()):
            raise ReadFault('INVALID_EXTENT_PLAN_APPROVAL')
        self._root_fd=self._fd=None
        self._approval=approval
        self._lock=threading.RLock()
        try:
            self._root_fd=os.open(root,DIR_FLAGS)
            rootinfo=os.fstat(self._root_fd)
            if rootinfo.st_uid!=os.geteuid() or stat.S_IMODE(rootinfo.st_mode)&0o022:
                raise ReadFault('EXTENT_PLAN_DIRECTORY_UNSAFE')
            self._fd=os.open(native.ROOT,DIR_FLAGS,dir_fd=self._root_fd)
            self._private()
        except ReadFault:
            self.close();raise
        except OSError:
            self.close();raise ReadFault('EXTENT_PLAN_DIRECTORY_UNAVAILABLE') from None

    def close(self):
        for name in ('_fd','_root_fd'):
            fd=getattr(self,name,None)
            if fd is not None:
                os.close(fd);setattr(self,name,None)

    def _private(self):
        a=os.fstat(self._fd);b=os.stat(native.ROOT,dir_fd=self._root_fd,follow_symlinks=False)
        if (a.st_uid!=os.geteuid() or stat.S_IMODE(a.st_mode)!=0o700 or
                not stat.S_ISDIR(b.st_mode) or (a.st_dev,a.st_ino)!=(b.st_dev,b.st_ino)):
            raise ReadFault('EXTENT_PLAN_DIRECTORY_UNSAFE')

    def _current(self,ident,revision):
        # Native publication is append-only. Check only possible later names
        # for this one already approved project, never enumerate a directory.
        for nextrev in range(revision+1,native.MAX_REVISIONS+1):
            try:os.stat(f'{ident}.{nextrev}.json',dir_fd=self._fd,follow_symlinks=False)
            except FileNotFoundError:continue
            else:raise ReadFault('EXTENT_PLAN_REVISION_CHANGED')

    def _record(self,ident,revision,digest):
        self._private();self._current(ident,revision)
        raw=native._read(self._fd,f'{ident}.{revision}.json',native.MAX_RECORD,True)
        if hashlib.sha256(raw).hexdigest()!=digest:raise ReadFault('EXTENT_PLAN_DOCUMENT_CHANGED')
        record=native.decode(raw)
        if (type(record) is not dict or set(record)!={'id','revision','document','sourceToken'}
            or record['id']!=ident or type(record['revision']) is not int or record['revision']!=revision
            or not native._sha(record['sourceToken'])):
            raise ReadFault('EXTENT_PLAN_DOCUMENT_INVALID')
        doc=core.validate_document(record['document'])
        if doc['id']!=ident or not native._id(doc['assetId']):raise ReadFault('EXTENT_PLAN_DOCUMENT_INVALID')
        return doc

    def inspect(self,approval_id):
        token,ident,revision,digest=self._approval
        if approval_id!=token:raise ReadFault('EXTENT_PLAN_NOT_APPROVED')
        with self._lock:
            try:
                doc=self._record(ident,revision,digest)
                result=core.plan(doc)
                # Recheck exact bytes, private directory, and current native
                # revision immediately before returning the aggregate plan.
                if self._record(ident,revision,digest)!=doc:raise ReadFault('EXTENT_PLAN_DOCUMENT_CHANGED')
            except ReadFault:raise
            except (OSError,ValueError,KeyError,TypeError):
                raise ReadFault('EXTENT_PLAN_DOCUMENT_UNAVAILABLE') from None
            return {**result,'revision':revision,'geometryKeys':doc['keys'],'sourceBindingRechecked':False}
