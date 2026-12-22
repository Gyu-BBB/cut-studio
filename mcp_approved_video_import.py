"""One private operator-staged MP4, no caller path and no preview transcode."""
import hashlib
import json
import math
import os
from pathlib import Path
import re
import stat
import subprocess
import tempfile
from uuid import uuid4

from mcp_approved_render import _copy_bytes, _private
from mcp_range_plan_store import _ordinary, _signature
from mcp_read_store import READ_FLAGS, ProjectStore, ReadFault

TOKEN=re.compile(r'[0-9a-f]{32}')
DIGEST=re.compile(r'[0-9a-f]{64}')
MAX_BYTES=16*1024**2
MAX_METADATA=32*1024
MAX_DURATION=30


def _fingerprint(source):
    h=hashlib.sha256()
    with source.open('rb') as stream:
        for block in iter(lambda:stream.read(65536),b''):
            h.update(block)
    return h.hexdigest()


def _probe(source):
    from server import FFPROBE, browser_aac, private_mp4_input
    import hdr_color
    result=subprocess.run([FFPROBE,'-v','error',*private_mp4_input('.mp4'),
                           '-max_streams','2','-show_streams','-show_format',
                           '-of','json',str(source)],capture_output=True,timeout=8)
    if result.returncode or len(result.stdout)>MAX_METADATA:
        raise ReadFault('VIDEO_IMPORT_PROBE_FAILED')
    doc=json.loads(result.stdout)
    streams=doc['streams']
    videos=[s for s in streams if s.get('codec_type')=='video']
    audios=[s for s in streams if s.get('codec_type')=='audio']
    if len(videos)!=1 or len(audios)>1 or len(streams)!=1+len(audios):
        raise ReadFault('VIDEO_IMPORT_UNSUPPORTED')
    v=videos[0]
    duration=float(doc['format']['duration'])
    if (doc['format'].get('tags',{}).get('major_brand') not in {'isom','iso2','avc1','mp41','mp42'}
        or v.get('codec_name')!='h264' or v.get('pix_fmt')!='yuv420p'
        or not math.isfinite(duration) or not 0<duration<=MAX_DURATION
        or not 2<=v['width']<=1920 or not 2<=v['height']<=1080
        or v['width']%2 or v['height']%2 or v.get('disposition',{}).get('attached_pic')
        or v.get('side_data_list') or v.get('sample_aspect_ratio') not in (None,'1:1')
        or hdr_color.hdr_flag(v) or (audios and not browser_aac(audios[0]))):
        raise ReadFault('VIDEO_IMPORT_UNSUPPORTED')


class _ApprovedStagedImportStore(ProjectStore):
    prefix='VIDEO_IMPORT'
    ext='.mp4'
    label='승인된 영상.mp4'
    profile_kw='private_mp4_import'
    kind='video'
    marker='mcpApprovedVideoImport'
    max_bytes=MAX_BYTES
    receipt_keys=('id','duration','width','height')

    def _probe_source(self,source):
        with source.open('rb') as stream:
            if stream.read(8)[4:]!=b'ftyp':raise ReadFault('VIDEO_IMPORT_UNSUPPORTED')
        _probe(source)

    def _matches(self,asset,source_proof):
        return 0<asset.get('duration',0)<=MAX_DURATION

    def __init__(self, root, approval):
        token,digest=approval
        if not TOKEN.fullmatch(token) or not DIGEST.fullmatch(digest):
            raise ReadFault('INVALID_'+self.prefix+'_APPROVAL')
        super().__init__(root,pin_media=True,pin_media_import=True)
        try:self._privacy()
        except ReadFault:
            self.close()
            raise
        self._approval=(token,digest)
        self._used=False

    def _privacy(self):
        if not all(_private(fd) for fd in (self._fd,self._media_fd,self._media_import_fd)):
            raise ReadFault(self.prefix+'_ROOT_NOT_PRIVATE')

    def _apply_approved_staged_import(self,approval_id):
        token,digest=self._approval
        if approval_id!=token:
            raise ReadFault(self.prefix+'_NOT_APPROVED')
        with self._lock:
            if self._used:raise ReadFault('APPROVAL_ALREADY_USED')
            self._privacy()
            try:
                asset_id=uuid4().hex
                with tempfile.TemporaryDirectory(prefix='cut-mcp-video-import-') as stage:
                    temp=Path(stage)
                    source=temp/('source'+self.ext)
                    fd=self._media_import_fd
                    name=token+self.ext
                    before=os.stat(name,dir_fd=fd,follow_symlinks=False)
                    if (not _ordinary(before) or before.st_uid!=os.geteuid()
                        or stat.S_IMODE(before.st_mode)&0o077 or before.st_size>self.max_bytes):
                        raise ReadFault(self.prefix+'_SOURCE_UNAVAILABLE')
                    with os.fdopen(os.open(name,READ_FLAGS,dir_fd=fd),'rb') as origin, source.open('xb') as out:
                        if _signature(os.fstat(origin.fileno()))!=_signature(before):
                            raise ReadFault(self.prefix+'_SOURCE_CHANGED')
                        _copy_bytes(origin,out,before.st_size,self.max_bytes)
                        if _signature(os.fstat(origin.fileno()))!=_signature(before):
                            raise ReadFault(self.prefix+'_SOURCE_CHANGED')
                    if _signature(os.stat(name,dir_fd=fd,follow_symlinks=False))!=_signature(before):
                        raise ReadFault(self.prefix+'_SOURCE_CHANGED')
                    if _fingerprint(source)!=digest:raise ReadFault(self.prefix+'_DIGEST_MISMATCH')
                    proof=self._probe_source(source)
                    from server import store_media, write_json
                    asset=store_media(source,asset_id,self.label,media_dir=temp,source_ext=self.ext,preview_timeout=8,**{self.profile_kw:True})
                    payload=temp/(asset_id+self.ext)
                    metadata=temp/(asset_id+'.json')
                    doc=json.loads(metadata.read_text(encoding='utf-8'))
                    if (type(doc) is not dict or {'previewFilename','previewUrl'} & doc.keys()
                        or doc.get('filename')!=asset_id+self.ext
                        or any(doc.get(key)!=asset.get(key) for key in ('id','type','duration','width','height'))
                        or asset.get('id')!=asset_id or asset.get('type')!=self.kind
                        or not self._matches(asset,proof) or _fingerprint(payload)!=digest):
                        raise ReadFault(self.prefix+'_UNSUPPORTED')
                    doc[self.marker]=True
                    write_json(metadata,doc)
                    self._publish(asset_id,((payload,self.ext,self.max_bytes),(metadata,'.json',MAX_METADATA)))
            except ReadFault:raise
            except (ValueError,KeyError,TypeError,OverflowError,OSError,subprocess.SubprocessError):
                raise ReadFault(self.prefix+'_UNSUPPORTED_OR_UNAVAILABLE') from None
            return {key:asset[key] for key in self.receipt_keys}

    def _publish(self,asset_id,entries,*,check_inputs=None):
        fd=self._media_fd
        pending=[]
        linked=[]
        try:
            for source,ext,cap in entries:
                name='.cutstudio-mcp-import-'+uuid4().hex+'.pending'
                handle=os.open(name,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW|os.O_CLOEXEC,
                               0o600,dir_fd=fd)
                pending.append((name,asset_id+ext))
                with os.fdopen(handle,'wb') as out, source.open('rb') as src:
                    _copy_bytes(src,out,source.stat().st_size,cap)
                    out.flush()
                    os.fsync(out.fileno())
            self._privacy()
            if check_inputs is not None:check_inputs()
            for name,target in pending: # metadata is the final registration marker
                os.link(name,target,src_dir_fd=fd,dst_dir_fd=fd,follow_symlinks=False)
                linked.append((name,target))
            self._used=True
        finally:
            if not self._used:
                for name,target in reversed(linked):
                    try:
                        a=os.stat(name,dir_fd=fd,follow_symlinks=False)
                        b=os.stat(target,dir_fd=fd,follow_symlinks=False)
                        if (a.st_dev,a.st_ino)==(b.st_dev,b.st_ino):os.unlink(target,dir_fd=fd)
                    except FileNotFoundError:pass
            for name,_ in pending:
                try:os.unlink(name,dir_fd=fd)
                except OSError:pass


class ApprovedVideoImportStore(_ApprovedStagedImportStore):
    def apply_approved_video_import(self,approval_id):
        return self._apply_approved_staged_import(approval_id)


def publish_private_registration(store,asset_id,entries):
    """Reuse the exact owner-private no-overwrite registration publisher."""
    return _ApprovedStagedImportStore._publish(store,asset_id,entries)
