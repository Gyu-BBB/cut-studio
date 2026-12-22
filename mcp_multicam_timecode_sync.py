"""One operator-approved private native non-drop MOV sync suggestion."""
import json
import os
from pathlib import Path
import subprocess
import tempfile

import multicam_timecode
from mcp_approved_render import FFPROBE, _copy_bytes, _private
from mcp_approved_video_import import DIGEST, _fingerprint
from mcp_range_plan_store import _ordinary, _signature, _source_metadata, _technical_fields
from mcp_read_store import ProjectStore, READ_FLAGS, REVISION, ReadFault, _id

MAX_BYTES=4*1024**2
MAX_SECONDS=5
MOV_INPUT=['-protocol_whitelist','file','-f','mov','-enable_drefs','0','-use_absolute_path','0','-max_alloc','16777216']


def _timecode(asset):
    tags=asset.get('sourceMetadata')
    return tags.get('timecode') if type(tags) is dict else None


def _container_matches(path,row,fps):
    """Attest the actual native tmcd track instead of trusting sidecar timecode."""
    try:
        result=subprocess.run([FFPROBE,'-v','error',*MOV_INPUT,'-max_streams','2',
            '-show_entries','stream=codec_type,codec_name,codec_tag_string,width,height:stream_tags=timecode:format=duration:format_tags=major_brand,timecode',
            '-of','json',str(path)],capture_output=True,check=True,timeout=5)
        if len(result.stdout)>8192 or result.stderr:
            raise ValueError()
        info=json.loads(result.stdout)
        streams=info['streams']
        picture=[s for s in streams if s.get('codec_type')=='video']
        clocks=[s for s in streams if s.get('codec_type')=='data' and s.get('codec_tag_string')=='tmcd']
        if (len(streams)!=2 or len(picture)!=1 or len(clocks)!=1 or picture[0].get('codec_name')!='prores'
            or (picture[0]['width'],picture[0]['height'])!=(row['width'],row['height'])
            or info['format'].get('tags',{}).get('major_brand')!='qt  '
            or not 0<float(info['format']['duration'])<=MAX_SECONDS
            or abs(float(info['format']['duration'])-row['duration'])>1e-5):
            raise ValueError()
        timecode=clocks[0]['tags']['timecode']
        values=[s.get('tags',{}).get('timecode') for s in (picture[0],info['format'])]
        if (multicam_timecode.start_frame(timecode,fps) is None or timecode!=_timecode(row)
            or any(v is not None and v!=timecode for v in values)):
            raise ReadFault('MULTICAM_TIMECODE_SOURCE_CLOCK_MISMATCH')
    except ReadFault:raise
    except (OSError,subprocess.SubprocessError,ValueError,KeyError,TypeError):
        raise ReadFault('MULTICAM_TIMECODE_SOURCE_UNSUPPORTED') from None


class ApprovedMulticamTimecodeStore(ProjectStore):
    def __init__(self,root,approval):
        pid,first,first_hash,second,second_hash,revision=approval
        for ident in (pid,first,second):_id(ident)
        if (first==second or not isinstance(revision,str) or not REVISION.fullmatch(revision)
            or any(not isinstance(digest,str) or not DIGEST.fullmatch(digest) for digest in (first_hash,second_hash))):
            raise ReadFault('INVALID_MULTICAM_TIMECODE_APPROVAL')
        super().__init__(root,pin_media=True)
        try:self._privacy()
        except ReadFault:
            self.close()
            raise
        self.approval=approval
        self.used=False

    def _privacy(self):
        if not _private(self._fd) or not _private(self._media_fd):
            raise ReadFault('MULTICAM_TIMECODE_ROOT_NOT_PRIVATE')

    def _stage(self,asset,digest,staged,fps):
        aid=asset['id']
        fd=self._media_fd
        row=_source_metadata(fd,aid)
        kind,duration,audio,width,height=_technical_fields(row)
        if (_technical_fields(asset)!=_technical_fields(row) or kind!='video' or audio is not False
            or not 0<duration<=MAX_SECONDS or not (2<=width<=640 and 2<=height<=360)
            or row.get('filename')!=aid+'.mov'):
            raise ReadFault('MULTICAM_TIMECODE_SOURCE_UNSUPPORTED')
        clock=_timecode(row)
        if not clock:raise ReadFault('MULTICAM_TIMECODE_SOURCE_CLOCK_MISSING')
        if clock!=_timecode(asset) or multicam_timecode.start_frame(clock,fps) is None:
            raise ReadFault('MULTICAM_TIMECODE_SOURCE_CLOCK_MISMATCH')
        name=aid+'.mov'
        before=os.stat(name,dir_fd=fd,follow_symlinks=False)
        if not _ordinary(before) or before.st_uid!=os.geteuid() or before.st_size>MAX_BYTES:
            raise ReadFault('MULTICAM_TIMECODE_SOURCE_UNAVAILABLE')
        with os.fdopen(os.open(name,READ_FLAGS,dir_fd=fd),'rb') as source,staged.open('xb') as copy:
            if _signature(os.fstat(source.fileno()))!=_signature(before):
                raise ReadFault('MULTICAM_TIMECODE_SOURCE_CHANGED')
            _copy_bytes(source,copy,before.st_size,MAX_BYTES)
            if _signature(os.fstat(source.fileno()))!=_signature(before):
                raise ReadFault('MULTICAM_TIMECODE_SOURCE_CHANGED')
        if _signature(os.stat(name,dir_fd=fd,follow_symlinks=False))!=_signature(before) or _source_metadata(fd,aid)!=row:
            raise ReadFault('MULTICAM_TIMECODE_SOURCE_CHANGED')
        if _fingerprint(staged)!=digest:
            raise ReadFault('MULTICAM_TIMECODE_DIGEST_MISMATCH')
        return {**{k:row[k] for k in ('id','type','duration','width','height')},
                'sourceMetadata':{'timecode':clock}},staged

    def get_approved_multicam_timecode_sync(self,project_id,expected_revision):
        pid,first,first_hash,second,second_hash,revision=self.approval
        if (project_id,expected_revision)!=(pid,revision):
            raise ReadFault('MULTICAM_TIMECODE_NOT_APPROVED')
        with self._lock:
            if self.used:raise ReadFault('APPROVAL_ALREADY_USED')
            self._privacy()
            summary,_,_,project=self._read(pid,include_project=True)
            if summary['revision']!=revision:raise ReadFault('REVISION_MISMATCH')
            fps=summary['fps']
            assets=project.get('assets')
            if not isinstance(assets,list) or len(assets)>500:raise ReadFault('MULTICAM_TIMECODE_SCOPE')
            ordered=(first,second)
            chosen={}
            for asset in assets:
                if isinstance(asset,dict) and asset.get('id') in ordered:
                    aid=asset['id']
                    if aid in chosen:raise ReadFault('MULTICAM_TIMECODE_SCOPE')
                    chosen[aid]=asset
            if len(chosen)!=2:raise ReadFault('MULTICAM_TIMECODE_SCOPE')
            self.used=True
            try:
                with tempfile.TemporaryDirectory(prefix='cut-mcp-multicam-tc-',dir='/tmp') as temporary:
                    folder=Path(temporary)
                    staged={aid:self._stage(chosen[aid],digest,folder/(str(i)+'.mov'),fps)
                            for i,(aid,digest) in enumerate(zip(ordered,(first_hash,second_hash)))}
                    for row,path in staged.values():_container_matches(path,row,fps)
                    result=multicam_timecode.suggest({'assetIds':list(ordered),'fps':fps},staged.__getitem__,FFPROBE,
                                                    lambda ext:MOV_INPUT if ext=='.mov' else ())
                    self._privacy()
                    if self._read(pid)[0]['revision']!=revision:raise ReadFault('REVISION_MISMATCH')
            except ReadFault:raise
            except (OSError,ValueError,TypeError,KeyError):
                raise ReadFault('MULTICAM_TIMECODE_UNAVAILABLE') from None
            if result.get('ok') is not True:
                faults={'tcUnsupported':'MULTICAM_TIMECODE_SOURCE_UNSUPPORTED',
                    'tcNoOverlap':'MULTICAM_TIMECODE_NO_OVERLAP','busy':'MULTICAM_TIMECODE_BUSY'}
                raise ReadFault(faults.get(result.get('reason'),'MULTICAM_TIMECODE_UNAVAILABLE'))
            offsets,ends=result['offsetFrames'],result['sourceEndFrames']
            common=result['commonStartFrame']
            if (type(offsets) is not list or type(ends) is not list or len(offsets)!=2 or len(ends)!=2
                or type(common) is not int or not 0<=common<24*3600*fps
                or any(type(o) is not int or type(n) is not int or not 0<=o<n<=MAX_SECONDS*fps
                       for o,n in zip(offsets,ends)) or min(offsets)!=0):
                raise ReadFault('MULTICAM_TIMECODE_UNAVAILABLE')
            return {'kind':'approved_multicam_timecode_sync','fps':fps,'offsetFrames':offsets,'sourceEndFrames':ends,
                    'commonStartFrame':common,'sharedFrames':min(n-o for o,n in zip(offsets,ends))}
