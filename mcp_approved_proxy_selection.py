"""Exact saved native proxy source selection plan; never switches playback."""
import hashlib
import os
import stat

from mcp_read_store import ProjectStore, ReadFault, REVISION, SUFFIX, READ_FLAGS, _id
from mcp_range_plan_store import _source_metadata, _technical_fields, _ordinary, _signature
from mcp_approved_video_import import DIGEST

MAX_MEDIA=2*1024**2


def _owner(info,limit):
    return (_ordinary(info) and info.st_uid==os.geteuid()
            and not stat.S_IMODE(info.st_mode)&0o022 and info.st_size<=limit)


def _private(fd):
    row=os.fstat(fd)
    return row.st_uid==os.geteuid() and stat.S_IMODE(row.st_mode)==0o700


def _digest(fd,name,before):
    with os.fdopen(os.open(name,READ_FLAGS,dir_fd=fd),'rb') as f:
        if _signature(os.fstat(f.fileno()))!=_signature(before):
            raise ReadFault('PROXY_SELECTION_INPUT_CHANGED')
        raw=f.read(MAX_MEDIA+1)
        if len(raw)!=before.st_size or _signature(os.fstat(f.fileno()))!=_signature(before):
            raise ReadFault('PROXY_SELECTION_INPUT_CHANGED')
        if len(raw)<8 or raw[4:8]!=b'ftyp':
            raise ReadFault('PROXY_SELECTION_UNSUPPORTED')
        return hashlib.sha256(raw).hexdigest()


class ApprovedProxySelectionStore(ProjectStore):
    def __init__(self,root,approval):
        pid,aid,revision,source_hash,proxy_hash=approval
        _id(pid);_id(aid)
        if (not REVISION.fullmatch(revision) or not DIGEST.fullmatch(source_hash)
            or not DIGEST.fullmatch(proxy_hash) or source_hash==proxy_hash):
            raise ReadFault('INVALID_PROXY_SELECTION_APPROVAL')
        super().__init__(root,pin_media=True)
        try:self._privacy()
        except ReadFault:
            self.close()
            raise
        self._approval=approval

    def _privacy(self):
        if not all(_private(fd) for fd in (self._fd,self._media_fd)):
            raise ReadFault('PROXY_SELECTION_ROOT_NOT_PRIVATE')

    def inspect_approved_proxy_selection(self,project_id,asset_id,expected_revision,proxy_enabled):
        if (project_id,asset_id,expected_revision)!=self._approval[:3] or type(proxy_enabled) is not bool:
            raise ReadFault('PROXY_SELECTION_NOT_APPROVED')
        pid,aid,rev,original_hash,proxy_hash=self._approval
        with self._lock:
            try:
                self._privacy()
                m=self._media_fd
                project_file=pid+SUFFIX
                name,proxy,sidecar=aid+'.mp4',aid+'.proxy.mp4',aid+'.json'
                witnesses=[]
                for fd,key,cap in ((self._fd,project_file,MAX_MEDIA),(m,name,MAX_MEDIA),
                                   (m,proxy,MAX_MEDIA),(m,sidecar,16384)):
                    info=os.stat(key,dir_fd=fd,follow_symlinks=False)
                    if not _owner(info,cap):raise ReadFault('PROXY_SELECTION_INPUT_UNAVAILABLE')
                    witnesses.append((fd,key,info))
                source_info,proxy_info=witnesses[1][2],witnesses[2][2]
                if (source_info.st_dev,source_info.st_ino)==(proxy_info.st_dev,proxy_info.st_ino):
                    raise ReadFault('PROXY_SELECTION_UNSUPPORTED')
                summary,_,_,project=self._read(pid,include_project=True)
                if summary['revision']!=rev:raise ReadFault('REVISION_MISMATCH')
                assets=[a for a in project['assets'] if isinstance(a,dict) and a.get('id')==aid]
                if len(assets)!=1 or not any(c.get('kind')=='video' and c.get('assetId')==aid for c in project['clips']):
                    raise ReadFault('PROXY_SELECTION_UNSUPPORTED')
                a=assets[0]
                row=_source_metadata(m,aid)
                fields=_technical_fields(row)
                if (_technical_fields(a)!=fields or row.get('filename')!=name
                    or row.get('url')!='/media/'+aid or a.get('url')!='/media/'+aid
                    or fields[0]!='video' or fields[1]>1 or fields[3:5]!=(1280,720)
                    or any(x.get(k) for x in (a,row) for k in ('previewFilename','previewUrl','nativeHdr10','colorConversion','originalClockPreview'))
                    or row.get('proxyUrl') not in (None,'/proxy/'+aid)
                    or a.get('proxyUrl') not in (None,'/proxy/'+aid)):
                    raise ReadFault('PROXY_SELECTION_UNSUPPORTED')
                if _digest(m,name,source_info)!=original_hash or _digest(m,proxy,proxy_info)!=proxy_hash:
                    raise ReadFault('PROXY_SELECTION_DIGEST_MISMATCH')
                self._privacy()
                if any(_signature(os.stat(k,dir_fd=fd,follow_symlinks=False))!=_signature(info)
                       for fd,k,info in witnesses):
                    raise ReadFault('PROXY_SELECTION_INPUT_CHANGED')
                if self._read(pid)[0]['revision']!=rev:raise ReadFault('REVISION_MISMATCH')
                return {'kind':'approved_proxy_selection_plan','projectId':pid,'assetId':aid,
                        'requestedProxyEnabled':proxy_enabled,'selectedSource':'proxy' if proxy_enabled else 'original',
                        'originalAndProxyShaVerified':True,'registeredOriginalWidth':1280,
                        'registeredOriginalHeight':720,'decodesMedia':False,'changesPlaybackOrSettings':False}
            except ReadFault:raise
            except (OSError,KeyError,TypeError,ValueError,OverflowError):
                raise ReadFault('PROXY_SELECTION_INPUT_UNAVAILABLE') from None
