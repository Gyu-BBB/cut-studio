"""Exclusive local-only approval for one bounded native 720p checkpoint action."""
import os
from pathlib import Path
import shutil
import stat
import subprocess
import threading

import chunk_export_workbench as native
from mcp_read_store import ReadFault
from media_toolchain import configured_pair


class ApprovedChunkCheckpoint:
    def __init__(self,root,approval,action):
        token,ident,binding,state_sha=approval
        self.root=Path(root)
        if (not self.root.is_absolute() or not native.matches(native.JOB,token)
            or not native.matches(native.JOB,ident) or not native.matches(native.SHA,binding)
            or not native.matches(native.SHA,state_sha) or action not in ('status','step','finalize')):
            raise ReadFault('INVALID_CHUNK_CHECKPOINT_APPROVAL')
        self._approval=approval;self.action=action;self._used=False;self._lock=threading.Lock()
        self._root_fd=None
        try:
            self._root_fd=native._dir(self.root,False)
            self.ffmpeg,self.ffprobe=configured_pair() or (
                shutil.which('ffmpeg') or '/opt/homebrew/bin/ffmpeg',shutil.which('ffprobe') or '/opt/homebrew/bin/ffprobe')
        except (OSError,ValueError):
            self.close();raise ReadFault('CHUNK_CHECKPOINT_UNAVAILABLE') from None

    def close(self):
        if self._root_fd is not None:os.close(self._root_fd);self._root_fd=None

    def _root_unchanged(self):
        a=os.fstat(self._root_fd);b=self.root.lstat()
        if (not stat.S_ISDIR(b.st_mode) or a.st_uid!=os.geteuid() or stat.S_IMODE(a.st_mode)&0o022
            or (a.st_dev,a.st_ino)!=(b.st_dev,b.st_ino)):
            raise ReadFault('CHUNK_CHECKPOINT_UNAVAILABLE')

    def execute(self,approval_id):
        token,ident,binding,state_sha=self._approval
        if approval_id!=token:raise ReadFault('CHUNK_CHECKPOINT_NOT_APPROVED')
        with self._lock:
            if self._used:raise ReadFault('CHUNK_CHECKPOINT_APPROVAL_CONSUMED')
            # Consume once before native action, even if stale, busy or refused.
            self._used=True
            try:
                self._root_unchanged()
                raw={'jobId':ident,'binding':binding}
                if self.action!='status':raw['approve']=True
                result=native.dispatch(self.root,self.root/'projects',self.root/'media',self.action,
                    raw,self.ffmpeg,self.ffprobe,expected_state_sha=state_sha)
                self._root_unchanged()
            except ReadFault:raise
            except (ValueError,OSError,KeyError,TypeError,IndexError,subprocess.SubprocessError) as exc:
                if str(exc)=='CHUNK_APPROVED_STATE_CHANGED':
                    raise ReadFault('CHUNK_CHECKPOINT_STATE_CHANGED') from None
                raise ReadFault('CHUNK_CHECKPOINT_REFUSED') from None
            # No job, project, media, binding, file, or approval identifier.
            return {'kind':'native_chunk_checkpoint_receipt','profile':native.PROFILE,
                'action':self.action,'completedSegments':result['completedSegments'],'segmentCount':3,
                'state':result['state'],'downloadReady':result['downloadReady'],
                'sourceBindingRechecked':True,'stateHashChecked':True,'pixelIdentical':False,
                'rawOutputReturned':False,'automaticRetry':False}
