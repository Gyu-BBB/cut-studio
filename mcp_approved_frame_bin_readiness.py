"""Exact operator-approved saved-graph MON06 feasibility, no media or operation token."""
import hashlib
import json
import math
import os
from pathlib import Path
import re
import stat
import threading

import frame_bin_copy
import srgb_still


class ReadinessFault(ValueError):
    pass


ID=re.compile(r'[A-Za-z0-9_-]{1,64}\Z',re.ASCII)
REV=re.compile(r'sha256:[a-f0-9]{64}\Z',re.ASCII)
DIR_FLAGS=os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW|os.O_CLOEXEC
READ_FLAGS=os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK|os.O_CLOEXEC


def _args(pid,frame,revision):
    return (type(pid) is str and ID.fullmatch(pid) is not None and
            type(frame) is int and 0<=frame<3600 and
            type(revision) is str and REV.fullmatch(revision) is not None)


def _owned_dir(s):
    return stat.S_ISDIR(s.st_mode) and s.st_uid==os.geteuid() and not s.st_mode&0o022


def _stamp(s):
    return (s.st_dev,s.st_ino,s.st_mode,s.st_uid,s.st_nlink,s.st_size,s.st_mtime_ns,s.st_ctime_ns)


def _canonical(p):
    return json.dumps(p,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False).encode('utf-8')


def _number(value):
    return type(value) in (int,float) and math.isfinite(value)


def graph_plan(p,frame):
    """Geometry and declared asset fields only; never asserts a valid native renderer input."""
    def need(ok):
        if not ok:raise ReadinessFault('FRAME_BIN_GRAPH_SCOPE')
    try:
        frame_bin_copy.scope(p)
        need(len(p['assets'])<frame_bin_copy.MAX_ASSETS)
        assets={}
        for a in p['assets']:
            need(type(a) is dict and frame_bin_copy.ASSET<=a.keys()<=frame_bin_copy.ASSET|frame_bin_copy.OPTIONAL_ASSET)
            aid=a['id']
            need(type(aid) is str and ID.fullmatch(aid) and aid not in assets and a['type']=='image'
                 and a['hasAudio'] is False and type(a['width']) is int and type(a['height']) is int
                 and (a['width'],a['height'])==(1280,720)
                 and a['duration']==5.0 and a['url']=='/media/'+aid)
            assets[aid]=a
        tracks=set()
        for t in p['tracks']:
            tid=t['id'];need(type(tid) is str and ID.fullmatch(tid) and tid not in tracks and type(t['muted']) is bool)
            tracks.add(tid)
        clips=set();fps=p['fps']
        for c in p['clips']:
            cid=c['id'];need(type(cid) is str and ID.fullmatch(cid) and cid not in clips and
                 c['trackId'] in tracks and c['assetId'] in assets)
            clips.add(cid)
            start,duration,source,x,y=(c[k] for k in ('start','duration','sourceIn','x','y'))
            need(all(_number(v) for v in (start,duration,source,x,y)) and
                 0<=start<60 and 0<duration<=60-start and source>=0 and source+duration<=5+1e-8)
            need(all(abs(v*fps-round(v*fps))<=1e-8 for v in (start,duration,source)))
        w,h,layers=srgb_still.plan(p,frame,transparent=True)
    except (ValueError,TypeError,KeyError,OverflowError,AttributeError):
        raise ReadinessFault('FRAME_BIN_GRAPH_SCOPE') from None
    return {'kind':'approved_frame_bin_graph_readiness','width':w,'height':h,'fps':p['fps'],
            'frame':frame,'activeLayerCount':len(layers),
            'activeSourceCount':len({row[0] for row in layers}),
            'graphPlanAccepted':True,'copyOnly':True,'readyForNativeValidation':True,
            'registryRead':False,'sourcePixelsRead':False,'nativePreviewExecuted':False,
            'captureAuthorized':False,'projectWritten':False}


class ApprovedFrameBinReadinessStore:
    def __init__(self,data_root,approval):
        if type(approval) is not tuple or len(approval)!=3 or not _args(*approval):
            raise ReadinessFault('INVALID_FRAME_BIN_READINESS_APPROVAL')
        self.root=Path(data_root)
        self.root_fd=self.projects_fd=None
        self.lock=threading.Lock();self.approval=approval
        try:
            if not self.root.is_absolute() or self.root.resolve(strict=True)!=self.root:
                raise OSError()
            self.root_fd=os.open(self.root,DIR_FLAGS)
            self.projects_fd=os.open('projects',DIR_FLAGS,dir_fd=self.root_fd)
            self._roots()
        except (OSError,ValueError,RuntimeError):
            self.close()
            raise ReadinessFault('FRAME_BIN_ROOT_UNAVAILABLE') from None

    def _roots(self):
        if self.root_fd is None or self.projects_fd is None:raise OSError()
        r=os.fstat(self.root_fd);p=os.fstat(self.projects_fd)
        current=os.stat(self.root,follow_symlinks=False)
        project_current=os.stat('projects',dir_fd=self.root_fd,follow_symlinks=False)
        if (not all(_owned_dir(s) for s in (r,p,current,project_current))
            or (r.st_dev,r.st_ino)!=(current.st_dev,current.st_ino)
            or (p.st_dev,p.st_ino)!=(project_current.st_dev,project_current.st_ino)):
            raise OSError()
        return (r.st_dev,r.st_ino,p.st_dev,p.st_ino)

    def close(self):
        with self.lock:
            for name in ('projects_fd','root_fd'):
                fd=getattr(self,name)
                if fd is not None:os.close(fd);setattr(self,name,None)

    def _approved_raw(self):
        pid,_,_=self.approval;name=pid+'.cutstudio.json'
        try:
            roots=self._roots()
            fd=os.open(name,READ_FLAGS,dir_fd=self.projects_fd)
            try:
                before=os.fstat(fd)
                if (not stat.S_ISREG(before.st_mode) or before.st_uid!=os.geteuid()
                    or before.st_nlink!=1 or before.st_mode&0o022
                    or not 0<before.st_size<=frame_bin_copy.MAX_PROJECT):
                    raise OSError()
                with os.fdopen(fd,'rb',closefd=False) as f:raw=f.read(before.st_size+1)
                after=os.fstat(fd)
                current=os.stat(name,dir_fd=self.projects_fd,follow_symlinks=False)
                if len(raw)!=before.st_size or _stamp(before)!=_stamp(after) or _stamp(before)!=_stamp(current) or roots!=self._roots():
                    raise OSError()
            finally:os.close(fd)
        except OSError:raise ReadinessFault('FRAME_BIN_PROJECT_UNAVAILABLE') from None
        return raw

    def get_approved_frame_bin_readiness(self,project_id,timeline_frame,expected_revision):
        if not _args(project_id,timeline_frame,expected_revision):
            raise ReadinessFault('INVALID_FRAME_BIN_READINESS_ARGUMENTS')
        if (project_id,timeline_frame,expected_revision)!=self.approval:
            raise ReadinessFault('FRAME_BIN_READINESS_NOT_APPROVED')
        with self.lock:
            raw=self._approved_raw()
            try:
                p=frame_bin_copy.decode(raw)
                if p['id']!=project_id:raise ValueError()
                revision='sha256:'+hashlib.sha256(_canonical(p)).hexdigest()
            except (ValueError,KeyError,TypeError,RecursionError,UnicodeError):
                raise ReadinessFault('FRAME_BIN_INVALID_PROJECT') from None
            if revision!=expected_revision:raise ReadinessFault('FRAME_BIN_REVISION_MISMATCH')
            result=graph_plan(p,timeline_frame)
            if self._approved_raw()!=raw:raise ReadinessFault('FRAME_BIN_PROJECT_CHANGED')
            return result
