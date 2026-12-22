"""Explicitly approved read-only native waveform envelope for one short clip."""
import os
from pathlib import Path
import tempfile

import audio_wave
from mcp_approved_audio_import import DIGEST, _fingerprint, pcm_layout
from mcp_approved_render import _copy_bytes, _private
from mcp_range_plan_store import _ordinary, _signature, _source_metadata, _technical_fields
from mcp_read_store import FPS, MAX_SECONDS, READ_FLAGS, REVISION, ProjectStore, ReadFault, _id

FFMPEG='/opt/homebrew/bin/ffmpeg'
MAX_BYTES=600_000
SAMPLE_RATE=48_000
MAX_SOURCE_SAMPLES=2*SAMPLE_RATE


class ApprovedWaveformStore(ProjectStore):
    def __init__(self,root,approval):
        pid,cid,aid,start,end,revision,digest=approval
        for ident in (pid,cid,aid):_id(ident)
        if (type(start) is not int or type(end) is not int
            or not 0<=start<end<=MAX_SECONDS*max(FPS) or end-start>max(FPS)
            or not isinstance(revision,str) or not REVISION.fullmatch(revision)
            or not isinstance(digest,str) or not DIGEST.fullmatch(digest)):
            raise ReadFault('INVALID_WAVEFORM_APPROVAL')
        super().__init__(root,pin_media=True)
        try:self._privacy()
        except ReadFault:
            self.close()
            raise
        self.approval=approval
        self.used=False

    def _privacy(self):
        if not _private(self._fd) or not _private(self._media_fd):
            raise ReadFault('WAVEFORM_ROOT_NOT_PRIVATE')

    def _stage(self,asset,path,digest):
        fd=self._media_fd
        aid=asset['id']
        row=_source_metadata(fd,aid)
        kind,duration,has_audio,_,_=_technical_fields(row)
        samples=row.get('nativeWavSamples')
        if (_technical_fields(asset)!=_technical_fields(row) or kind!='audio' or not has_audio
            or type(samples) is not int or not 0<samples<=MAX_SOURCE_SAMPLES
            or asset.get('nativeWavSamples')!=samples or abs(duration-samples/SAMPLE_RATE)>1e-6
            or row.get('filename')!=aid+'.wav' or row.get('previewFilename')):
            raise ReadFault('WAVEFORM_SOURCE_UNSUPPORTED')
        name=aid+'.wav'
        before=os.stat(name,dir_fd=fd,follow_symlinks=False)
        if not _ordinary(before) or before.st_uid!=os.geteuid() or before.st_size>MAX_BYTES:
            raise ReadFault('WAVEFORM_SOURCE_UNAVAILABLE')
        with os.fdopen(os.open(name,READ_FLAGS,dir_fd=fd),'rb') as src,path.open('xb') as copy:
            if _signature(os.fstat(src.fileno()))!=_signature(before):
                raise ReadFault('WAVEFORM_SOURCE_CHANGED')
            _copy_bytes(src,copy,before.st_size,MAX_BYTES)
            if _signature(os.fstat(src.fileno()))!=_signature(before):
                raise ReadFault('WAVEFORM_SOURCE_CHANGED')
        if _signature(os.stat(name,dir_fd=fd,follow_symlinks=False))!=_signature(before) or _source_metadata(fd,aid)!=row:
            raise ReadFault('WAVEFORM_SOURCE_CHANGED')
        if _fingerprint(path)!=digest:
            raise ReadFault('WAVEFORM_DIGEST_MISMATCH')
        try: actual,*_=pcm_layout(path)
        except ReadFault:
            raise ReadFault('WAVEFORM_SOURCE_UNSUPPORTED') from None
        if actual!=samples:
            raise ReadFault('WAVEFORM_SOURCE_UNSUPPORTED')
        return duration

    def get_approved_clip_waveform(self,project_id,clip_id,start_frame,end_frame_exclusive,expected_revision):
        pid,cid,aid,start,end,revision,digest=self.approval
        if (type(start_frame) is not int or type(end_frame_exclusive) is not int
            or (project_id,clip_id,start_frame,end_frame_exclusive,expected_revision)!=(pid,cid,start,end,revision)):
            raise ReadFault('WAVEFORM_NOT_APPROVED')
        with self._lock:
            if self.used:raise ReadFault('APPROVAL_ALREADY_USED')
            self._privacy()
            summary,_,clips,project=self._read(pid,include_project=True)
            if summary['revision']!=revision:
                raise ReadFault('REVISION_MISMATCH')
            fps=summary['fps']
            canonical=[c for c in clips if c['clipId']==cid]
            raw=[c for c in project['clips'] if c['id']==cid]
            assets=[a for a in project.get('assets',[]) if isinstance(a,dict) and a.get('id')==aid]
            if (len(raw)!=1 or len(canonical)!=1 or len(assets)!=1 or canonical[0]['kind']!='audio'
                or raw[0].get('assetId')!=aid or (canonical[0]['startFrame'],canonical[0]['endFrameExclusive'])!=(start,end)
                or end-start>fps or any(raw[0].get(k) for k in ('audioDetached','avPeerId','audioFromVideo',
                    'avOriginId','reverseVideo','speedCurve'))
                or raw[0].get('ratePercent',100)!=100 or raw[0].get('freezeAt') is not None):
                raise ReadFault('WAVEFORM_CLIP_SCOPE')
            # This reflects static browser source envelope geometry, not post-fader
            # peaks. Native clip values are milliseconds rounded before the request.
            start_ms=round(canonical[0]['sourceInFrame']*1000/fps)
            duration_ms=round((end-start)*1000/fps)
            if (abs(raw[0].get('sourceIn',0)-canonical[0]['sourceInFrame']/fps)>1e-6
                or abs(raw[0]['duration']-(end-start)/fps)>1e-6):
                raise ReadFault('WAVEFORM_CLIP_SCOPE')
            self.used=True
            try:
                with tempfile.TemporaryDirectory(prefix='cut-mcp-waveform-',dir='/tmp') as temporary:
                    path=Path(temporary)/'source.wav'
                    duration=self._stage(assets[0],path,digest)
                    if start_ms/1000>=duration or (canonical[0]['sourceInFrame']+end-start)/fps>duration+1e-6:
                        raise ReadFault('WAVEFORM_CLIP_SCOPE')
                    from server import file_input
                    envelope=audio_wave.waveform({'hasAudio':True,'type':'audio','duration':duration},
                        path,FFMPEG,file_input('.wav')+['-max_alloc','16777216'],
                        {'start':[f'{start_ms/1000:.3f}'],'duration':[f'{duration_ms/1000:.3f}']})
                    self._privacy()
                    if self._read(pid)[0]['revision']!=revision:
                        raise ReadFault('REVISION_MISMATCH')
            except ReadFault:raise
            except (ValueError,OSError,TypeError,KeyError):
                raise ReadFault('WAVEFORM_ANALYSIS_UNAVAILABLE') from None
            peaks=envelope.get('peaks')
            if (envelope.get('state')!='complete' or not isinstance(peaks,list) or not 0<len(peaks)<=320
                or any(type(p) is not tuple or len(p)!=2 or any(type(v) is not int for v in p)
                       or not -1000<=p[0]<=p[1]<=1000 for p in peaks)
                or not 0<envelope['duration']<=1 or not 0<envelope['step']<=1):
                raise ReadFault('WAVEFORM_ANALYSIS_UNAVAILABLE')
            return {'kind':'approved_clip_waveform','startFrame':start,'endFrameExclusive':end,'fps':fps,
                    'sourceStartSeconds':start_ms/1000,'durationSeconds':envelope['duration'],
                    'binStepSeconds':envelope['step'],'peaks':peaks,'basis':'native_source_audio_envelope'}
