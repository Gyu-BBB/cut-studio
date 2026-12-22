"""Native audio-sync suggestion from two operator-approved short originals."""
import math
import os
from pathlib import Path
import tempfile

import multicam_sync
from mcp_approved_render import RenderProofLimits, _copy_bytes, _private, _verify_staged_mp4
from mcp_approved_video_import import DIGEST, _fingerprint
from mcp_range_plan_store import _ordinary, _signature, _source_metadata, _technical_fields
from mcp_read_store import ProjectStore, READ_FLAGS, REVISION, ReadFault, _id

FFMPEG='/opt/homebrew/bin/ffmpeg'
LIMITS=RenderProofLimits(project_frames=150,range_frames=150,asset_seconds=5)
MAX_BYTES=2*1024**2
# Local private copies only; do not follow MOV references or open other formats.
MOV_INPUT=['-protocol_whitelist','file','-f','mov','-enable_drefs','0','-use_absolute_path','0','-max_alloc','16777216']


class ApprovedMulticamAudioSyncStore(ProjectStore):
    def __init__(self,root,approval):
        pid,first,first_hash,second,second_hash,revision=approval
        for ident in (pid,first,second):_id(ident)
        if (first==second or not isinstance(revision,str) or not REVISION.fullmatch(revision)
            or any(not isinstance(digest,str) or not DIGEST.fullmatch(digest) for digest in (first_hash,second_hash))):
            raise ReadFault('INVALID_MULTICAM_AUDIO_SYNC_APPROVAL')
        super().__init__(root,pin_media=True)
        try:self._privacy()
        except ReadFault:
            self.close()
            raise
        self.approval=approval
        self.used=False

    def _privacy(self):
        if not _private(self._fd) or not _private(self._media_fd):
            raise ReadFault('MULTICAM_AUDIO_SYNC_ROOT_NOT_PRIVATE')

    def _copy_source(self,asset,digest,staged):
        aid=asset['id']
        fd=self._media_fd
        row=_source_metadata(fd,aid)
        kind,duration,audio,width,height=_technical_fields(row)
        if (_technical_fields(asset)!=_technical_fields(row) or kind!='video' or audio is not True
            or not 1.6<=duration<=LIMITS.asset_seconds or not (2<=width<=640 and 2<=height<=360)
            or row.get('filename')!=aid+'.mp4'):
            raise ReadFault('MULTICAM_AUDIO_SYNC_SOURCE_UNSUPPORTED')
        name=aid+'.mp4'
        before=os.stat(name,dir_fd=fd,follow_symlinks=False)
        if not _ordinary(before) or before.st_uid!=os.geteuid() or before.st_size>MAX_BYTES:
            raise ReadFault('MULTICAM_AUDIO_SYNC_SOURCE_UNAVAILABLE')
        with os.fdopen(os.open(name,READ_FLAGS,dir_fd=fd),'rb') as source,staged.open('xb') as target:
            if _signature(os.fstat(source.fileno()))!=_signature(before):
                raise ReadFault('MULTICAM_AUDIO_SYNC_SOURCE_CHANGED')
            _copy_bytes(source,target,before.st_size,MAX_BYTES)
            if _signature(os.fstat(source.fileno()))!=_signature(before):
                raise ReadFault('MULTICAM_AUDIO_SYNC_SOURCE_CHANGED')
        if _signature(os.stat(name,dir_fd=fd,follow_symlinks=False))!=_signature(before) or _source_metadata(fd,aid)!=row:
            raise ReadFault('MULTICAM_AUDIO_SYNC_SOURCE_CHANGED')
        if _fingerprint(staged)!=digest:
            raise ReadFault('MULTICAM_AUDIO_SYNC_DIGEST_MISMATCH')
        return {k:row[k] for k in ('id','type','duration','hasAudio','width','height')},staged

    def get_approved_multicam_audio_sync(self,project_id,expected_revision):
        pid,first,first_hash,second,second_hash,revision=self.approval
        if (project_id,expected_revision)!=(pid,revision):
            raise ReadFault('MULTICAM_AUDIO_SYNC_NOT_APPROVED')
        with self._lock:
            if self.used:raise ReadFault('APPROVAL_ALREADY_USED')
            self._privacy()
            summary,_,_,project=self._read(pid,include_project=True)
            if summary['revision']!=revision:raise ReadFault('REVISION_MISMATCH')
            assets=project.get('assets')
            if not isinstance(assets,list) or len(assets)>500:raise ReadFault('MULTICAM_AUDIO_SYNC_SCOPE')
            approved_ids=(first,second)
            chosen={}
            for item in assets:
                if isinstance(item,dict) and item.get('id') in approved_ids:
                    aid=item['id']
                    if aid in chosen:raise ReadFault('MULTICAM_AUDIO_SYNC_SCOPE')
                    chosen[aid]=item
            if len(chosen)!=2:raise ReadFault('MULTICAM_AUDIO_SYNC_SCOPE')
            self.used=True
            try:
                with tempfile.TemporaryDirectory(prefix='cut-mcp-audio-sync-',dir='/tmp') as temporary:
                    folder=Path(temporary)
                    staged={aid:self._copy_source(chosen[aid],digest,folder/(str(i)+'.mp4'))
                            for i,(aid,digest) in enumerate(zip(approved_ids,(first_hash,second_hash)))}
                    # Do not invoke any decoder until both approvals have been verified.
                    for row,path in staged.values():_verify_staged_mp4(path,row,LIMITS)
                    suggestion=multicam_sync.suggest({'assetIds':list(approved_ids)},staged.__getitem__,
                                                    FFMPEG,lambda ext:MOV_INPUT if ext=='.mp4' else ())
                    self._privacy()
                    if self._read(pid)[0]['revision']!=revision:raise ReadFault('REVISION_MISMATCH')
            except (OSError,ValueError,KeyError,TypeError) as exc:
                if isinstance(exc,ReadFault):raise
                raise ReadFault('MULTICAM_AUDIO_SYNC_UNAVAILABLE') from None
            if suggestion.get('ok') is not True:
                mapped={'silence':'MULTICAM_AUDIO_SYNC_SILENCE','uncertain':'MULTICAM_AUDIO_SYNC_UNCERTAIN',
                        'busy':'MULTICAM_AUDIO_SYNC_BUSY'}
                raise ReadFault(mapped.get(suggestion.get('reason'),'MULTICAM_AUDIO_SYNC_UNAVAILABLE'))
            offsets=suggestion.get('offsets')
            scores=suggestion.get('confidence')
            if (type(offsets) is not list or len(offsets)!=2
                or any(type(v) not in (int,float) or not math.isfinite(v) or not 0<=v<=5 for v in offsets)
                or min(offsets)!=0
                or type(scores) is not list or len(scores)!=1 or type(scores[0]) not in (int,float)
                or not math.isfinite(scores[0]) or not .63<=scores[0]<=1):
                raise ReadFault('MULTICAM_AUDIO_SYNC_UNAVAILABLE')
            fps=summary['fps']
            frames=[math.floor(v*fps+.5) for v in offsets] # native browser Math.round
            if any(f>=math.floor(chosen[aid]['duration']*fps+1e-7) for aid,f in zip(approved_ids,frames)):
                raise ReadFault('MULTICAM_AUDIO_SYNC_UNCERTAIN')
            return {'kind':'approved_multicam_audio_sync','fps':fps,'offsetFrames':frames,'confidence':scores[0]}
