"""FX-05: exact short approved clip copy, fixed strict Invert0r worker only."""
import hashlib
import os
from pathlib import Path
import stat
import tempfile
from uuid import uuid4

from mcp_read_store import READ_FLAGS,REVISION,SUFFIX,ReadFault,_id
from mcp_range_plan_store import _ordinary,_signature,_source_metadata,_technical_fields
from mcp_split_copy_store import PrivateApprovedCopyPublisher,_validated_result
from mcp_approved_video_import import DIGEST
from mcp_approved_render import _private
from clip_volume_edit import _checked_clip,clip_fields_copy
from clip_opacity_edit import ordinary_visual_error
import frei0r_local
import frei0r_video
from native_tone import ToneError

MAX_BYTES=2*1024**2
FFMPEG='/opt/homebrew/bin/ffmpeg'
FFPROBE='/opt/homebrew/bin/ffprobe'
TOP={'version','id','name','width','height','fps','tracks','assets','clips','markers','exportRange'}


def _owned(info,cap):
    return (_ordinary(info) and info.st_uid==os.geteuid() and not stat.S_IMODE(info.st_mode)&0o022 and info.st_size<=cap)


class ApprovedFrei0rVideoCopyStore(PrivateApprovedCopyPublisher):
    def __init__(self,root,approval):
        pid,cid,tid,aid,rev,digest=approval
        for ident in (pid,cid,tid,aid):_id(ident)
        if not REVISION.fullmatch(rev) or not DIGEST.fullmatch(digest):raise ReadFault('INVALID_FREI0R_COPY_APPROVAL')
        super().__init__(root,pin_media=True)
        try:self._privacy()
        except ReadFault:
            self.close();raise
        self._approval=approval;self._used=False

    def _privacy(self):
        self._ensure_publisher_private()
        if not _private(self._media_fd):raise ReadFault('FREI0R_COPY_ROOT_NOT_PRIVATE')

    def apply(self,project_id,clip_id,track_id,expected_revision):
        pid,cid,tid,aid,rev,digest=self._approval
        if (project_id,clip_id,track_id,expected_revision)!=(pid,cid,tid,rev):
            raise ReadFault('FREI0R_COPY_NOT_APPROVED')
        with self._lock:
            if self._used:raise ReadFault('APPROVAL_ALREADY_USED')
            try:
                self._privacy()
                frei0r_video.require_strict()
                frei0r_local.checked()
                m=self._media_fd
                name,sidecar,projectfile=aid+'.mp4',aid+'.json',pid+SUFFIX
                witnesses=[]
                for fd,key,cap in ((m,name,MAX_BYTES),(m,sidecar,16384),(self._fd,projectfile,MAX_BYTES)):
                    info=os.stat(key,dir_fd=fd,follow_symlinks=False)
                    if not _owned(info,cap):raise ReadFault('FREI0R_COPY_INPUT_UNAVAILABLE')
                    witnesses.append((fd,key,info))
                def no_proxy():
                    try:os.stat(aid+'.proxy.mp4',dir_fd=m,follow_symlinks=False)
                    except FileNotFoundError:return
                    raise ReadFault('FREI0R_COPY_SCOPE')
                no_proxy()
                summary,_,_,project=self._read(pid,include_project=True)
                request={'projectId':pid,'clipId':cid,'trackId':tid,'expectedRevision':rev}
                if summary['revision']!=rev:raise ReadFault('REVISION_MISMATCH')
                state,error=_checked_clip(project,request,set(request))
                if error:raise ReadFault(error['error']['code'])
                saved,revision,clip,track,clips,assets=state
                if (set(saved)!=TOP or len(clips)!=1 or len(assets)!=1 or len(saved['tracks'])!=1
                    or clip.get('assetId')!=aid or track.get('muted') or clip.get('frei0rVideoInvert') or 'frei0rSeatbeltSourceSha256' in clip
                    or ordinary_visual_error(saved,clip,track,clips,assets,kinds=('video',))
                    or not frei0r_video.timeline_clip(clip)):
                    raise ReadFault('FREI0R_COPY_SCOPE')
                asset=assets[aid];meta=_source_metadata(m,aid)
                fields=_technical_fields(meta)
                if (fields!=_technical_fields(asset) or fields[1]>1 or meta.get('filename')!=name
                    or asset.get('url')!='/media/'+aid or not frei0r_video.timeline_asset(meta)
                    or any(a.get(k) for a in (meta,asset) for k in ('nativeHdr10','colorConversion','previewUrl','previewFilename','proxyUrl'))):
                    raise ReadFault('FREI0R_COPY_SCOPE')
                before=witnesses[0][2]
                with os.fdopen(os.open(name,READ_FLAGS,dir_fd=m),'rb') as src:
                    if _signature(os.fstat(src.fileno()))!=_signature(before):raise ReadFault('FREI0R_COPY_INPUT_CHANGED')
                    raw=src.read(MAX_BYTES+1)
                    if len(raw)!=before.st_size or _signature(os.fstat(src.fileno()))!=_signature(before):
                        raise ReadFault('FREI0R_COPY_INPUT_CHANGED')
                if hashlib.sha256(raw).hexdigest()!=digest:raise ReadFault('FREI0R_COPY_DIGEST_MISMATCH')
                with tempfile.TemporaryDirectory(prefix='cut-mcp-strict-frei0r-') as folder:
                    stage=Path(folder);input_file=stage/'source.mp4';output=stage/'inverted.mp4'
                    input_file.write_bytes(raw)
                    clock=frei0r_video.proof(input_file,FFPROBE)
                    if (clock.fps!=saved['fps'] or (clock.width,clock.height)!=fields[3:5]
                        or clock.frames>clock.fps or bool(clock.audio_samples)!=fields[2]
                        or round((clip['sourceIn']+clip['duration'])*clock.fps)>clock.frames):
                        raise ReadFault('FREI0R_COPY_SCOPE')
                    # Native bounded decode, fixed verified Seatbelt worker, exact
                    # RGB inversion and alpha check, native timing/PCM verification.
                    frei0r_video.require_strict()
                    if frei0r_video.derive(input_file,output,stage,FFPROBE,FFMPEG)!=clock:
                        raise ReadFault('FREI0R_COPY_PROOF_FAILED')
                frei0r_video.require_strict();frei0r_local.checked();self._privacy();no_proxy()
                if any(_signature(os.stat(k,dir_fd=fd,follow_symlinks=False))!=_signature(info)
                       for fd,k,info in witnesses):
                    raise ReadFault('FREI0R_COPY_INPUT_CHANGED')
                receipt={'ok':True,'projectId':pid,'revision':rev,'clipId':cid,'trackId':tid,
                         'sourceFrameCount':clock.frames,'strictSeatbeltRequired':True,'sourceDigestPinned':True,
                         'workerVerified':True,'createsDerivedMedia':False}
                result,payload=_validated_result(clip_fields_copy(saved,receipt,uuid4().hex,
                    {'frei0rVideoInvert':{'enabled':True,'requiredSourceSha256':digest}},'approved_strict_frei0r_video_copy'))
                self._publish(payload,result['projectId'],pid,rev)
                return {k:v for k,v in result.items() if k!='project'}
            except ReadFault:raise
            except (ToneError,ValueError,OSError,KeyError,TypeError,OverflowError):
                raise ReadFault('FREI0R_STRICT_PROOF_UNAVAILABLE') from None
