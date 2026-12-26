"""Explicit private staged PNG pair preview and separate one-shot PSD export.

No live registered assets, timeline, arbitrary paths, native media process or
raw source bytes returned. Uses same exact approved bottom-first wire codec.
"""
import base64
import hashlib
import json
import os
import stat
from uuid import uuid4

import psd_bottom_first_pair as native
from psd_normal_matte import decode_bytes
from psd_smart_exact import PNG_CAP,size_ok,exact_label
from mcp_staged_data_read import ApprovedStagedReadStore
from mcp_read_store import READ_FLAGS,ReadFault
from mcp_range_plan_store import _ordinary,_signature
from mcp_approved_render import _private
from mcp_approved_video_import import DIGEST

SCHEMA='cut-studio-staged-bottom-first-pair-v1'
CAP=6*1024**2
PREFIX='PSD_BOTTOM_FIRST_PAIR'


def need(ok):
    if not ok:raise ReadFault(PREFIX+'_UNSUPPORTED_OR_UNAVAILABLE')


def unique(rows):
    value=dict(rows);need(len(value)==len(rows));return value


def digest(data):return hashlib.sha256(data).hexdigest()


def parse(raw):
    need(type(raw) is bytes and 0<len(raw)<=CAP)
    value=json.loads(raw.decode('utf8'),object_pairs_hook=unique,parse_constant=lambda _:need(False))
    need(type(value) is dict and value.keys()=={'schema','width','height','base','top','smartTop'} and value['schema']==SCHEMA and type(value['smartTop']) is bool)
    w,h=value['width'],value['height'];need(size_ok(w,h))
    rows=[]
    for side in ('base','top'):
        row=value[side];need(type(row) is dict and row.keys()=={'name','pngBase64'} and exact_label(row['name']))
        b64=row['pngBase64'];need(type(b64) is str and 0<len(b64)<=4*((PNG_CAP+2)//3))
        png=base64.b64decode(b64,validate=True);need(32<=len(png)<=PNG_CAP and base64.b64encode(png).decode('ascii')==b64)
        rgba=decode_bytes(png,w,h);rows.append((row['name'],rgba,png))
    need(rows[0][0]!=rows[1][0]);native.merged(rows[0][1],rows[1][1],w,h)
    # Binding covers the entire exact operator-staged byte document including
    # both private names, PNG bytes, order and desired smart mode. Only the
    # aggregate confirmation digest and technical metadata leave this scope.
    confirmation=digest(json.dumps({'schema':SCHEMA,'pairSha256':digest(raw),'profile':native.PROFILE,'width':w,'height':h,'smartTop':value['smartTop']},sort_keys=True,separators=(',',':')).encode())
    return w,h,rows,value['smartTop'],confirmation


def _preview(w,h,smart,confirmation):
    return {'kind':'approved_psd_bottom_first_pair_preview','profile':native.PROFILE,'width':w,'height':h,
            'layerCount':2,'smartTop':smart,'confirmationDigest':confirmation,'sourceNamesReturned':False,
            'sourceBytesReturned':False,'projectMutated':False,'published':False}


class ApprovedPsdBottomFirstPairPreviewStore(ApprovedStagedReadStore):
    prefix=PREFIX
    suffix='.psd-pair.json'
    max_bytes=CAP

    def preview(self,approval_id):
        try:
            w,h,_,smart,confirmation=parse(self._approved_bytes(approval_id))
            return _preview(w,h,smart,confirmation)
        except ReadFault:raise
        except (ValueError,OSError,TypeError,KeyError,UnicodeError,RecursionError,ArithmeticError):
            raise ReadFault(PREFIX+'_UNSUPPORTED_OR_UNAVAILABLE') from None


class ApprovedPsdBottomFirstPairExportStore(ApprovedPsdBottomFirstPairPreviewStore):
    def __init__(self,root,approval):
        token,pair_sha,confirmation=approval
        if type(confirmation) is not str or not DIGEST.fullmatch(confirmation):raise ReadFault('INVALID_'+PREFIX+'_APPROVAL')
        self._confirmation=confirmation;self._used=False
        super().__init__(root,(token,pair_sha),pin_package_output=True)

    def _privacy(self):
        super()._privacy()
        if not _private(self._package_output_fd):raise ReadFault(PREFIX+'_ROOT_NOT_PRIVATE')

    def _capture(self,approval_id):
        token,sha=self._approval
        if approval_id!=token:raise ReadFault(PREFIX+'_NOT_APPROVED')
        self._privacy();fd=self._media_import_fd;name=token+self.suffix
        before=os.stat(name,dir_fd=fd,follow_symlinks=False)
        stamp=lambda s:(_signature(s),s.st_uid)
        expected=stamp(before)
        need(_ordinary(before) and before.st_uid==os.geteuid() and not stat.S_IMODE(before.st_mode)&0o077 and 0<before.st_size<=CAP)
        with os.fdopen(os.open(name,READ_FLAGS,dir_fd=fd),'rb') as f:
            need(stamp(os.fstat(f.fileno()))==expected)
            raw=f.read(CAP+1);need(len(raw)==before.st_size and stamp(os.fstat(f.fileno()))==expected)
        def unchanged():
            self._privacy()
            if stamp(os.stat(name,dir_fd=fd,follow_symlinks=False))!=expected:raise ReadFault(PREFIX+'_SOURCE_CHANGED')
        unchanged()
        if digest(raw)!=sha:raise ReadFault(PREFIX+'_DIGEST_MISMATCH')
        return raw,unchanged

    def export(self,approval_id,confirmation_digest):
        if confirmation_digest!=self._confirmation:raise ReadFault(PREFIX+'_NOT_APPROVED')
        with self._lock:
            if self._used:raise ReadFault('APPROVAL_ALREADY_USED')
            try:
                raw,unchanged=self._capture(approval_id)
                w,h,rows,smart,actual=parse(raw)
                if actual!=self._confirmation:raise ReadFault(PREFIX+'_CONFIRMATION_MISMATCH')
                (bn,base,_),(tn,top,source)=rows
                data=native.write(w,h,bn,base,tn,top,source if smart else None)
                need(type(data) is bytes and 0<len(data)<=native.smart.LIMIT and native.read(data)==(w,h,bn,base,tn,top,source if smart else None))
                # Darwin has no atomic inode-anchored create/link/unlink
                # exposed here. Create one opaque final name exclusively and
                # keep its FD through verified content/identity. Never unlink
                # a path after a possible same-UID replacement. The name is
                # not exposed through MCP until verification, but a local
                # owner can see a partial file; uncertain creation consumes
                # this one-shot approval and is reported explicitly.
                fd=self._package_output_fd;artifact=uuid4().hex;name=artifact+'.psd'
                unchanged()
                handle=os.open(name,os.O_RDWR|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW|os.O_NONBLOCK|os.O_CLOEXEC,0o600,dir_fd=fd)
                self._used=True
                try:
                    try:opened=os.fdopen(handle,'r+b')
                    except (OSError,ValueError):
                        os.close(handle);raise
                    with opened as out:
                        def stamp(info):return (_signature(info),info.st_uid)
                        def check(info,size):
                            need(stat.S_ISREG(info.st_mode) and info.st_uid==os.geteuid() and stat.S_IMODE(info.st_mode)==0o600
                                 and info.st_nlink==1 and info.st_size==size)
                            need(stamp(info)==stamp(os.stat(name,dir_fd=fd,follow_symlinks=False)))
                        before=os.fstat(out.fileno());check(before,0)
                        unchanged()
                        need(out.write(data)==len(data));out.flush();os.fsync(out.fileno())
                        after=os.fstat(out.fileno());check(after,len(data))
                        need((after.st_dev,after.st_ino)==(before.st_dev,before.st_ino))
                        out.seek(0);need(out.read(len(data)+1)==data)
                        need(stamp(after)==stamp(os.fstat(out.fileno())))
                        unchanged();check(os.fstat(out.fileno()),len(data))
                        need(stamp(after)==stamp(os.fstat(out.fileno())))
                except (ReadFault,ValueError,OSError,TypeError,KeyError,UnicodeError,RecursionError,ArithmeticError):
                    raise ReadFault(PREFIX+'_PUBLICATION_UNCERTAIN') from None
                return {'kind':'approved_psd_bottom_first_pair_export','profile':native.PROFILE,'width':w,'height':h,
                        'layerCount':2,'smartTop':smart,'artifactId':artifact,'sha256':digest(data),'byteSize':len(data),
                        'sourceNamesReturned':False,'sourceBytesReturned':False,'projectMutated':False,'published':True}
            except ReadFault:raise
            except (ValueError,OSError,TypeError,KeyError,UnicodeError,RecursionError,ArithmeticError):
                raise ReadFault(PREFIX+'_UNSUPPORTED_OR_UNAVAILABLE') from None
