"""Read only the program label at a saved native fractional project frame."""
import hashlib
import json
import os
import re
import stat

import fractional_project as native
from mcp_range_plan_store import _signature
from mcp_read_store import DIR_FLAGS, READ_FLAGS, ProjectStore, ReadFault


def _private_directory(fd):
    info=os.fstat(fd)
    if info.st_uid!=os.geteuid() or info.st_mode & (stat.S_IRWXG|stat.S_IRWXO):
        raise ReadFault('FRACTIONAL_STORE_NOT_PRIVATE')


def check_scope(project_id, revision):
    if type(project_id) is not str or not native.ID.fullmatch(project_id):
        raise ReadFault('INVALID_FRACTIONAL_PROJECT_ID')
    if type(revision) is not str or not re.fullmatch(r'[0-9a-f]{64}',revision):
        raise ReadFault('INVALID_FRACTIONAL_SNAPSHOT')


def _unique(pairs):
    result=dict(pairs)
    if len(result)!=len(pairs):raise ValueError()
    return result


def _label(index, nominal, drop):
    per_ten=nominal*600-drop*9
    index%=per_ten*144
    section,offset=divmod(index,per_ten)
    index+=drop*(section*9+max(0,offset-drop)//(nominal*60-drop))
    seconds,frame=divmod(index,nominal)
    minutes,second=divmod(seconds%3600,60)
    delimiter=';' if drop else ':'
    return f'{(seconds//3600)%24:02d}:{minutes:02d}:{second:02d}{delimiter}{frame:02d}'


def address(project, snapshot, frame):
    nominal,mode,drop,_,zero=native.clock_spec(project['frameRate'])
    end=project.get('tailGapFrames',0)+sum(c.get('gapBeforeFrames',0)+c['lengthFrames'] for c in project['cuts'])
    if type(frame) is not int or not 0<=frame<=end:raise ReadFault('FRACTIONAL_FRAME_OUT_OF_RANGE')
    start=project.get('startTimecode',zero)
    base=native.timecode_index(start,nominal,drop)
    return {'schemaVersion':1,'projectId':project['id'],'revision':project['revision'],
            'snapshot':snapshot,'frameRate':project['frameRate'],'clockMode':mode,
            'frame':frame,'timecode':_label(base+frame,nominal,drop),'startTimecode':start,
            'endFrameExclusive':end,'endTimecodeExclusive':_label(base+end,nominal,drop),
            'isExclusiveOut':frame==end}


class FractionalClockStore(ProjectStore):
    def __init__(self,data_root,scope):
        check_scope(*scope)
        self._fraction_fd=None
        super().__init__(data_root)
        try:
            fd=os.open(data_root,DIR_FLAGS)
            try:
                projects=os.stat('projects',dir_fd=fd,follow_symlinks=False)
                pinned=os.fstat(self._fd)
                if (projects.st_dev,projects.st_ino)!=(pinned.st_dev,pinned.st_ino):
                    raise ReadFault('FRACTIONAL_STORE_UNAVAILABLE')
                self._fraction_fd=os.open(native.ROOT,DIR_FLAGS,dir_fd=fd)
            finally:os.close(fd)
            _private_directory(self._fraction_fd)
        except (OSError,ReadFault):
            self.close()
            raise ReadFault('FRACTIONAL_STORE_UNAVAILABLE') from None
        self._scope=scope

    def close(self):
        super().close()
        with self._lock:
            if self._fraction_fd is not None:
                os.close(self._fraction_fd);self._fraction_fd=None

    def inspect_native_fractional_clock(self,project_id,snapshot,frame):
        check_scope(project_id,snapshot)
        if (project_id,snapshot)!=self._scope:raise ReadFault('FRACTIONAL_CLOCK_OUTSIDE_SCOPE')
        with self._lock:
            try:
                _private_directory(self._fraction_fd)
                name=project_id+'.json'
                with os.fdopen(os.open(name,READ_FLAGS,dir_fd=self._fraction_fd),'rb') as stream:
                    before=os.fstat(stream.fileno())
                    if (not stat.S_ISREG(before.st_mode) or before.st_nlink!=1 or before.st_uid!=os.geteuid()
                        or before.st_mode&(stat.S_IWGRP|stat.S_IWOTH) or not 0<before.st_size<=8192):
                        raise ReadFault('FRACTIONAL_PROJECT_UNAVAILABLE')
                    raw=stream.read(8193)
                    after=os.fstat(stream.fileno())
                if (len(raw)!=before.st_size or _signature(before)!=_signature(after)
                    or _signature(os.stat(name,dir_fd=self._fraction_fd,follow_symlinks=False))!=_signature(before)):
                    raise ReadFault('FRACTIONAL_PROJECT_CHANGED_DURING_READ')
            except OSError:raise ReadFault('FRACTIONAL_PROJECT_UNAVAILABLE') from None
        if hashlib.sha256(raw).hexdigest()!=snapshot:raise ReadFault('FRACTIONAL_SNAPSHOT_MISMATCH')
        try:project=native.validate(json.loads(raw.decode('utf-8'),object_pairs_hook=_unique))
        except (ValueError,TypeError,KeyError,RecursionError,OverflowError):
            raise ReadFault('INVALID_FRACTIONAL_PROJECT') from None
        if project['id']!=project_id:raise ReadFault('INVALID_FRACTIONAL_PROJECT')
        return address(project,snapshot,frame)
