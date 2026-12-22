"""One approved native SDR render, exposing only aggregate RGB histogram bins."""
import os
from pathlib import Path
import subprocess
import tempfile

from mcp_approved_audio_import import DIGEST, _fingerprint
from mcp_approved_render import (FRAME_PNG_PRESET, ApprovedRangeRenderStore, RenderProofLimits, _bounded_project,
    _copy_bytes, _private, _verify_job_frame_png, _verify_staged_mp4)
from mcp_range_plan_store import _ordinary, _signature, _source_metadata, _technical_fields
from mcp_read_store import ProjectStore, READ_FLAGS, REVISION, ReadFault, _id

FFMPEG='/opt/homebrew/bin/ffmpeg'
CAP_BYTES=2*1024**2
COLS,ROWS=180,100
WIDTH,HEIGHT=1280,720


def _read_opaque_rgba(image, fault_prefix):
    """Decode one locally generated native opaque PNG, never returning pixels over MCP."""
    try:
        outcome=subprocess.run([FFMPEG,'-v','error','-nostdin','-max_alloc','16777216','-threads','1',
            '-protocol_whitelist','file','-f','png_pipe','-c:v','png','-i',str(image),
            '-map','0:v:0','-an','-sn','-dn','-frames:v','1','-threads','1',
            '-pix_fmt','rgba','-f','rawvideo','pipe:1'],capture_output=True,timeout=5,check=True)
    except (OSError,subprocess.SubprocessError):
        raise ReadFault(fault_prefix+'_SAMPLE_UNAVAILABLE') from None
    raw=outcome.stdout
    if len(raw)!=WIDTH*HEIGHT*4 or any(a!=255 for a in raw[3::4]):
        raise ReadFault(fault_prefix+'_REQUIRES_OPAQUE_COMPOSITE')
    return raw


def _rgb_histogram(image):
    raw=_read_opaque_rgba(image,'HISTOGRAM')
    counts=[[0]*256 for _ in range(3)]
    for y in range(ROWS):
        row=((2*y+1)*HEIGHT//(2*ROWS))*WIDTH
        for x in range(COLS):
            pos=(row+(2*x+1)*WIDTH//(2*COLS))*4
            for channel in range(3):counts[channel][raw[pos+channel]]+=1
    # Python max, like scopes.js, resolves a tie to the first (lowest) bin.
    return counts,[max(range(256),key=c.__getitem__) for c in counts]


class ApprovedOpaqueFrameAnalysisStore(ApprovedRangeRenderStore):
    """Uses existing private frame renderer, never its publication path."""

    fault_prefix=None
    limits=RenderProofLimits(project_frames=60,range_frames=1,asset_seconds=2)

    def __init__(self,root,approval):
        pid,frame,aid,revision,digest=approval
        for ident in (pid,aid):_id(ident)
        if (type(frame) is not int or not 0<=frame<self.limits.project_frames
            or not isinstance(revision,str) or not REVISION.fullmatch(revision)
            or not isinstance(digest,str) or not DIGEST.fullmatch(digest)):
            raise ReadFault('INVALID_'+self.fault_prefix+'_APPROVAL')
        ProjectStore.__init__(self,root,pin_media=True)
        try:self._privacy()
        except ReadFault:
            self.close()
            raise
        self.scope_approval=approval
        self.approval=(pid,frame,frame+1,FRAME_PNG_PRESET,revision)
        self.used=False

    def _privacy(self):
        if not _private(self._fd) or not _private(self._media_fd):
            raise ReadFault(self.fault_prefix+'_ROOT_NOT_PRIVATE')

    def _stage(self,asset,path,digest):
        fd=self._media_fd
        aid=asset['id']
        row=_source_metadata(fd,aid)
        kind,duration,has_audio,w,h=_technical_fields(row)
        if (_technical_fields(asset)!=_technical_fields(row) or kind!='video' or has_audio
            or not 0<duration<=2 or (w,h)!=(WIDTH,HEIGHT) or row.get('filename')!=aid+'.mp4'
            or row.get('previewFilename') or row.get('colorConversion')):
            raise ReadFault(self.fault_prefix+'_SOURCE_UNSUPPORTED')
        name=aid+'.mp4'
        before=os.stat(name,dir_fd=fd,follow_symlinks=False)
        if not _ordinary(before) or before.st_uid!=os.geteuid() or before.st_size>CAP_BYTES:
            raise ReadFault(self.fault_prefix+'_SOURCE_UNAVAILABLE')
        with os.fdopen(os.open(name,READ_FLAGS,dir_fd=fd),'rb') as src,path.open('xb') as copy:
            if _signature(os.fstat(src.fileno()))!=_signature(before):
                raise ReadFault(self.fault_prefix+'_SOURCE_CHANGED')
            _copy_bytes(src,copy,before.st_size,CAP_BYTES)
            if _signature(os.fstat(src.fileno()))!=_signature(before):
                raise ReadFault(self.fault_prefix+'_SOURCE_CHANGED')
        if _signature(os.stat(name,dir_fd=fd,follow_symlinks=False))!=_signature(before) or _source_metadata(fd,aid)!=row:
            raise ReadFault(self.fault_prefix+'_SOURCE_CHANGED')
        if _fingerprint(path)!=digest:
            raise ReadFault(self.fault_prefix+'_DIGEST_MISMATCH')
        from mcp_approved_video_import import _probe
        _probe(path)

        _verify_staged_mp4(path,row,self.limits)
        return {k:row[k] for k in ('id','type','width','height','duration','hasAudio')},path

    def _analyze(self,project_id,timeline_frame,expected_revision):
        pid,frame,aid,revision,digest=self.scope_approval
        if type(timeline_frame) is not int or (project_id,timeline_frame,expected_revision)!=(pid,frame,revision):
            raise ReadFault(self.fault_prefix+'_NOT_APPROVED')
        with self._lock:
            if self.used:raise ReadFault('APPROVAL_ALREADY_USED')
            self._privacy()
            summary,tracks,clips,project=self._read(pid,include_project=True)
            if summary['revision']!=revision:
                raise ReadFault('REVISION_MISMATCH')
            _bounded_project(project,self.limits)
            if (len(project['assets'])!=1 or not isinstance(project['assets'][0],dict) or project['assets'][0].get('id')!=aid
                or len(clips)!=1 or len(tracks)!=1 or tracks[0]['muted']
                or not clips[0]['startFrame']<=frame<clips[0]['endFrameExclusive']
                or project['clips'][0].get('assetId')!=aid
                or any(project.get(k) for k in ('trackColorAdjustment','trackAdjustment','nestedSequences','multicamGroups'))
                or any(project['clips'][0].get(k) for k in ('reverseVideo','freezeAt','speedCurve','frameInterpolation'))
                or project['clips'][0].get('ratePercent',100)!=100 or project['clips'][0].get('opacity',1)!=1):
                raise ReadFault(self.fault_prefix+'_PROJECT_SCOPE')
            self.used=True
            try:
                with tempfile.TemporaryDirectory(prefix='cut-mcp-frame-scope-',dir='/tmp') as temporary:
                    folder=Path(temporary)
                    staged=self._stage(project['assets'][0],folder/'source.mp4',digest)
                    archive=folder/'frame.zip'
                    self._encode(project,{aid:staged},(frame,frame+1),archive)
                    image=folder/'frame.png'
                    _verify_job_frame_png(archive,image,frame)
                    result=self._measure(image,frame)
                    self._privacy()
                    if self._read(pid)[0]['revision']!=revision:
                        raise ReadFault('REVISION_MISMATCH')
            except ReadFault:raise
            except (ValueError,OSError,TypeError,KeyError):
                raise ReadFault(self.fault_prefix+'_SAMPLE_UNAVAILABLE') from None
            return result


class ApprovedHistogramStore(ApprovedOpaqueFrameAnalysisStore):
    fault_prefix='HISTOGRAM'

    def get_approved_frame_histogram(self,project_id,timeline_frame,expected_revision):
        return self._analyze(project_id,timeline_frame,expected_revision)

    def _measure(self,image,frame):
        counts,dominant=_rgb_histogram(image)
        return {'kind':'approved_frame_rgb_histogram','timelineFrame':frame,'fps':30,
                'sampleWidth':COLS,'sampleHeight':ROWS,'dominantRGB':dominant,
                'rgbCounts':counts,'basis':'native_opaque_sdr_composite_8bit'}
