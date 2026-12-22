"""Exact approved original-only rendering while an independently pinned proxy exists."""
import hashlib
import os
from pathlib import Path
import stat
import tempfile

from mcp_approved_render import ApprovedRangeRenderStore, RenderProofLimits, _private, _verify_job_output
from mcp_approved_video_import import DIGEST,_fingerprint
from mcp_range_plan_store import _ordinary,_signature,_source_metadata
from mcp_read_store import READ_FLAGS,SUFFIX,ReadFault,_id
from render_preflight import plan_range_render

MAX_BYTES=2*1024**2
LIMITS=RenderProofLimits(project_frames=30,range_frames=12,asset_seconds=1)


def _owned(info,cap=MAX_BYTES):
    return (_ordinary(info) and info.st_uid==os.geteuid()
            and not stat.S_IMODE(info.st_mode)&0o022 and info.st_size<=cap)


class ApprovedProxyOriginalStore(ApprovedRangeRenderStore):
    limits=LIMITS

    def __init__(self,root,approval):
        pid,aid,start,end,revision,source_hash,proxy_hash=approval
        _id(aid)
        if (not DIGEST.fullmatch(source_hash) or not DIGEST.fullmatch(proxy_hash)
            or source_hash==proxy_hash):
            raise ReadFault('INVALID_PROXY_ORIGINAL_APPROVAL')
        super().__init__(root,(pid,start,end,'mp4',revision))
        self.asset_id=aid
        self.source_hash=source_hash
        self.proxy_hash=proxy_hash

    def _read_proxy_digest(self, name, before):
        fd=self._media_fd
        sha=hashlib.sha256()
        total=0
        with os.fdopen(os.open(name,READ_FLAGS,dir_fd=fd),'rb') as src:
            if _signature(os.fstat(src.fileno()))!=_signature(before):
                raise ReadFault('PROXY_ORIGINAL_INPUT_CHANGED')
            first=src.read(8)
            if len(first)!=8 or first[4:]!=b'ftyp':raise ReadFault('PROXY_ORIGINAL_PROXY_UNAVAILABLE')
            total=len(first)
            sha.update(first)
            while total<=before.st_size:
                data=src.read(65536)
                if not data:break
                total+=len(data);sha.update(data)
            if total!=before.st_size or _signature(os.fstat(src.fileno()))!=_signature(before):
                raise ReadFault('PROXY_ORIGINAL_INPUT_CHANGED')
        return sha.hexdigest()

    def render_approved_proxy_original(self,project_id,start_frame,end_frame_exclusive,expected_revision):
        self._require_approved_request(project_id,start_frame,end_frame_exclusive,'mp4',expected_revision)
        with self._lock:
            if self.used:raise ReadFault('APPROVAL_ALREADY_USED')
            project=self._current_approved_project(project_id,expected_revision)
            aid=self.asset_id
            if (len(project['assets'])!=1 or len(project['clips'])!=1 or len(project['tracks'])!=1
                or not isinstance(project['assets'][0],dict)
                or project['assets'][0].get('id')!=aid or project['clips'][0].get('assetId')!=aid):
                raise ReadFault('PROXY_ORIGINAL_SCOPE')
            track, clip = project['tracks'][0], project['clips'][0]
            if (track.get('muted') or track.get('audioGainDb',0)
                or clip.get('ratePercent',100)!=100 or clip.get('freezeAt') is not None
                or clip.get('reverseVideo') or clip.get('x',.5)!=.5 or clip.get('y',.5)!=.5
                or clip.get('brightness',0) or clip.get('opacity',1)!=1 or clip.get('volume',1)!=1
                or any(project.get(k) for k in ('trackAdjustment','trackColorAdjustment','stillWorkingColor'))):
                raise ReadFault('PROXY_ORIGINAL_SCOPE')
            try:
                media_fd=self._media_fd
                name,proxy,sidecar=aid+'.mp4',aid+'.proxy.mp4',aid+'.json'
                project_file=project_id+SUFFIX
                project_before=os.stat(project_file,dir_fd=self._fd,follow_symlinks=False)
                try:source_before=os.stat(name,dir_fd=media_fd,follow_symlinks=False)
                except FileNotFoundError:raise ReadFault('MISSING_SOURCE') from None
                try:proxy_before=os.stat(proxy,dir_fd=media_fd,follow_symlinks=False)
                except FileNotFoundError:raise ReadFault('PROXY_ORIGINAL_PROXY_UNAVAILABLE') from None
                sidecar_before=os.stat(sidecar,dir_fd=media_fd,follow_symlinks=False)
                if (not _owned(project_before) or not _owned(source_before) or not _owned(proxy_before)
                    or not _owned(sidecar_before,16384)
                    or (source_before.st_dev,source_before.st_ino)==(proxy_before.st_dev,proxy_before.st_ino)):
                    raise ReadFault('PROXY_ORIGINAL_INPUT_UNAVAILABLE')
                meta=_source_metadata(media_fd,aid)
                if (meta.get('filename')!=name or (meta.get('width'),meta.get('height'))!=(1280,720)
                    or meta.get('type')!='video' or meta.get('hasAudio') is not True or meta.get('previewFilename')
                    or meta.get('nativeHdr10') or meta.get('colorConversion')):
                    raise ReadFault('PROXY_ORIGINAL_SCOPE')
                if self._read_proxy_digest(proxy,proxy_before)!=self.proxy_hash:
                    raise ReadFault('PROXY_ORIGINAL_PROXY_DIGEST_MISMATCH')
                witnesses=((self._fd,project_file,project_before),(media_fd,name,source_before),
                           (media_fd,proxy,proxy_before),(media_fd,sidecar,sidecar_before))
                def unchanged():
                    if not all(_private(fd) for fd in (self._fd,media_fd,self._render_output_fd)):
                        raise ReadFault('RENDER_ROOT_NOT_PRIVATE')
                    if any(_signature(os.stat(k,dir_fd=fd,follow_symlinks=False))!=_signature(info)
                           for fd,k,info in witnesses):
                        raise ReadFault('PROXY_ORIGINAL_INPUT_CHANGED')
                with tempfile.TemporaryDirectory(prefix='cut-mcp-original-only-') as stage:
                    temp=Path(stage); inputs=temp/'originals'; inputs.mkdir(mode=0o700)
                    staged=self._stage_inputs(project['assets'],inputs,unchanged)
                    if _fingerprint(staged[aid][1])!=self.source_hash:
                        raise ReadFault('PROXY_ORIGINAL_SOURCE_DIGEST_MISMATCH')
                    count=round(staged[aid][0]['duration']*30)
                    if not 1<=count<=30:
                        raise ReadFault('PROXY_ORIGINAL_SCOPE')
                    _verify_job_output(staged[aid][1],count)
                    plan=plan_range_render(project,{'projectId':project_id,'expectedRevision':expected_revision,
                        'startFrame':start_frame,'endFrameExclusive':end_frame_exclusive,'preset':'mp4'},
                        verified_asset_ids=set(staged))
                    if not plan['ok']:raise ReadFault(plan['error']['code'])
                    if not clip['start']<=start_frame/30<end_frame_exclusive/30<=clip['start']+clip['duration']+1e-8:
                        raise ReadFault('PROXY_ORIGINAL_SCOPE')
                    unchanged()
                    if self._read(project_id)[0]['revision']!=expected_revision:
                        raise ReadFault('REVISION_MISMATCH')
                    self.used=True
                    output=temp/'native-output.mp4'
                    self._encode(project,staged,(start_frame,end_frame_exclusive),output)
                    _verify_job_output(output,end_frame_exclusive-start_frame)
                    unchanged()
                    output_id,size=self._publish(output,project_id,expected_revision,check_inputs=unchanged)
            except ReadFault:raise
            except (OSError,ValueError,TypeError,KeyError,OverflowError):
                raise ReadFault('PROXY_ORIGINAL_UNSUPPORTED_OR_UNAVAILABLE') from None
            return {'ok':True,'kind':'approved_proxy_original_render','outputId':output_id,'sizeBytes':size,
                    'frameCount':end_frame_exclusive-start_frame,'sourceBasis':'approved_original_only'}
