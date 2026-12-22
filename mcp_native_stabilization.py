"""One bounded native stabilization analysis and a new private project copy."""
import os
from pathlib import Path
import subprocess
import tempfile
from uuid import uuid4

from clip_opacity_edit import ordinary_visual_error
from clip_volume_edit import _checked_clip,clip_fields_copy
from edit_preflight import _frame,_number
from mcp_approved_render import RenderProofLimits,_copy_bytes,_private,_verify_staged_mp4
from mcp_approved_video_import import DIGEST,_fingerprint,_probe
from mcp_range_plan_store import _ordinary,_signature,_source_metadata,_technical_fields
from mcp_read_store import ProjectStore,READ_FLAGS,REVISION,ReadFault,_id
from mcp_split_copy_store import PrivateApprovedCopyPublisher,_validated_result
import multicam_timecode
import stabilization

_FIELDS={'projectId','clipId','trackId','expectedRevision'}
_LIMITS=RenderProofLimits(project_frames=60,range_frames=60,asset_seconds=2)
_CAP=2*1024*1024


def _review(project,request):
    state,error=_checked_clip(project,request,_FIELDS)
    if error:raise ReadFault(error['error']['code'])
    saved,revision,clip,track,clips,assets=state
    if error:=ordinary_visual_error(saved,clip,track,clips,assets,kinds=('video',)):
        raise ReadFault(error['error']['code'])
    neutral={'x':.5,'y':.5,'scale':1,'rotation':0,'opacity':1,'brightness':0,'contrast':1,'saturation':1,
             'cropLeft':0,'cropRight':0,'cropTop':0,'cropBottom':0}
    if (len(assets)!=1 or len(clips)!=1 or len(saved['tracks'])!=1 or track.get('hidden') or track.get('muted')
        or clip.get('stabilization') is not None or clip.get('frameInterpolation')
        or any(saved.get(k) for k in ('nestedSequences','multicamGroups'))
        or any(not _number(clip.get(k,v)) or clip.get(k,v)!=v for k,v in neutral.items())):
        raise ReadFault('NATIVE_STABILIZATION_SCOPE')
    asset=assets[clip['assetId']]
    kind,duration,audio,w,h=_technical_fields(asset)
    fps=saved['fps']
    proof=asset.get('reverseSource')
    start,length,source=(_frame(clip.get(k),fps) for k in ('start','duration','sourceIn'))
    if (fps not in stabilization.RATES or kind!='video' or audio or not 0<duration<=2
        or not 2<=w<=640 or not 2<=h<=360 or asset.get('nativeHdr10') or asset.get('colorConversion')
        or asset.get('previewFilename') or asset.get('proxyFilename')
        or type(proof) is not dict or proof.get('fps')!=fps or type(proof.get('frames')) is not int
        or not 1<=proof['frames']<=2*fps or abs(proof['frames']-duration*fps)>.05):
        raise ReadFault('NATIVE_STABILIZATION_SOURCE_UNSUPPORTED')
    if start is None or length is None or source is None or not .5*fps<=length<=2*fps or source+length>proof['frames']:
        raise ReadFault('NATIVE_STABILIZATION_RANGE_UNSUPPORTED')
    return saved,revision,clip,track,asset,length


class ApprovedShortNativeVideoStore(PrivateApprovedCopyPublisher):
    """Shared private staging for one exact short native video approval."""
    approval_prefix = 'NATIVE_STABILIZATION'
    def __init__(self,root,approval):
        pid,cid,tid,revision,digest=approval
        for ident in (pid,cid,tid):_id(ident)
        if (type(revision) is not str or not REVISION.fullmatch(revision)
            or type(digest) is not str or not DIGEST.fullmatch(digest)):
            raise ReadFault('INVALID_'+self.approval_prefix+'_APPROVAL')
        ProjectStore.__init__(self,root,pin_media=True)
        try:self._ensure_publisher_private()
        except ReadFault:
            self.close()
            raise
        self._approval=tuple(approval)
        self._used=False

    def _ensure_publisher_private(self):
        super()._ensure_publisher_private()
        if not _private(self._media_fd):
            raise ReadFault(self.approval_prefix+'_ROOT_NOT_PRIVATE')

    def _stage(self,asset,path,digest):
        fd=self._media_fd
        aid=asset['id']
        row=_source_metadata(fd,aid)
        name=aid+'.mp4'
        if (_technical_fields(asset)!=_technical_fields(row) or row.get('filename')!=name
            or row.get('reverseSource')!=asset.get('reverseSource')
            or any(row.get(k) for k in ('nativeHdr10','colorConversion','previewFilename','proxyFilename'))):
            raise ReadFault(self.approval_prefix+'_SOURCE_UNSUPPORTED')
        before=os.stat(name,dir_fd=fd,follow_symlinks=False)
        if not _ordinary(before) or before.st_uid!=os.geteuid() or not 0<before.st_size<=_CAP:
            raise ReadFault(self.approval_prefix+'_SOURCE_UNAVAILABLE')
        with os.fdopen(os.open(name,READ_FLAGS,dir_fd=fd),'rb') as src,path.open('xb') as out:
            if _signature(os.fstat(src.fileno()))!=_signature(before):
                raise ReadFault(self.approval_prefix+'_SOURCE_CHANGED')
            _copy_bytes(src,out,before.st_size,_CAP)
            if _signature(os.fstat(src.fileno()))!=_signature(before):
                raise ReadFault(self.approval_prefix+'_SOURCE_CHANGED')
        if _fingerprint(path)!=digest:
            raise ReadFault(self.approval_prefix+'_DIGEST_MISMATCH')
        with path.open('rb') as src:
            if src.read(8)[4:]!=b'ftyp':
                raise ReadFault(self.approval_prefix+'_SOURCE_UNSUPPORTED')
        return name,before,row

class ApprovedNativeStabilizationStore(ApprovedShortNativeVideoStore):
    """Fixed native stabilization of digest-pinned source bytes."""
    def apply_approved_native_stabilization(self,project_id,clip_id,track_id,expected_revision,source_sha256):
        if (project_id,clip_id,track_id,expected_revision,source_sha256)!=self._approval:
            raise ReadFault('NATIVE_STABILIZATION_NOT_APPROVED')
        with self._lock:
            if self._used:raise ReadFault('APPROVAL_ALREADY_USED')
            self._ensure_publisher_private()
            summary,_,_,project=self._read(project_id,include_project=True)
            if summary['revision']!=expected_revision:raise ReadFault('REVISION_MISMATCH')
            saved,revision,clip,track,asset,length=_review(project,{'projectId':project_id,'clipId':clip_id,
                'trackId':track_id,'expectedRevision':expected_revision})
            fps=saved['fps']
            try:
                with tempfile.TemporaryDirectory(prefix='cut-mcp-stabilize-',dir='/tmp') as temporary:
                    media=Path(temporary)/'source.mp4'
                    name,before,row=self._stage(asset,media,source_sha256)
                    _probe(media)
                    _verify_staged_mp4(media,row,_LIMITS)
                    from server import FFMPEG,FFPROBE,private_mp4_input
                    options=private_mp4_input('.mp4')
                    packets=multicam_timecode.inspect(media,FFPROBE,private_mp4_input,fps)
                    if packets!=asset['reverseSource']['frames']:
                        raise ReadFault('NATIVE_STABILIZATION_CLOCK_MISMATCH')
                    offsets=stabilization.analyze(FFMPEG,media,[*options,'-max_alloc','67108864','-threads','1','-c:v','h264'],
                                                  clip['sourceIn'],clip['duration'],fps)
                    patch=stabilization.normalize({'assetId':asset['id'],'sourceIn':clip['sourceIn'],
                                                   'fps':fps,'offsets':offsets},clip,fps)
                    if (_signature(os.stat(name,dir_fd=self._media_fd,follow_symlinks=False))!=_signature(before)
                        or _source_metadata(self._media_fd,asset['id'])!=row):
                        raise ReadFault('NATIVE_STABILIZATION_SOURCE_CHANGED')
            except ReadFault:raise
            except (OSError,ValueError,TypeError,KeyError,subprocess.SubprocessError):
                raise ReadFault('NATIVE_STABILIZATION_ANALYSIS_REFUSED') from None
            receipt={'ok':True,'kind':'native_stabilization_copy','projectId':saved['id'],'revision':revision,
                     'clipId':clip['id'],'trackId':track['id'],'fps':fps,'frames':length,
                     'offsets':patch['offsets'],'analysisWidth':stabilization.W,'analysisHeight':stabilization.H,
                     'sourceVerified':True}
            result,payload=_validated_result(clip_fields_copy(saved,receipt,uuid4().hex,
                                             {'stabilization':patch},'native_stabilization_copy'))
            self._publish(payload,result['projectId'],project_id,expected_revision)
            return {key:value for key,value in result.items() if key!='project'}
