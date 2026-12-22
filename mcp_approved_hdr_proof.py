"""Exact private retained HDR10/SDR still-independent reference-copy report."""
from fractions import Fraction
import json
import os
from pathlib import Path
import subprocess
import tempfile

import hdr10_copy
import hdr_color
from mcp_approved_render import FFPROBE, _copy_bytes, _private
from mcp_approved_video_import import DIGEST, _fingerprint
from mcp_range_plan_store import _ordinary, _signature, _source_metadata, _technical_fields
from mcp_read_store import DIR_FLAGS, ProjectStore, READ_FLAGS, REVISION, ReadFault, _id

FFMPEG='/opt/homebrew/bin/ffmpeg'
MAX_BYTES=2*1024**2
MAX_FRAMES=12
MOV_INPUT=['-protocol_whitelist','file','-f','mov','-max_alloc','67108864']


def _file_input(ext):
    if ext!='.mp4':raise ReadFault('HDR_PROOF_SOURCE_UNSUPPORTED')
    return MOV_INPUT


def _bound(path,expected_frames):
    """Limit packet decode scope before calling the native reference process."""
    try:
        result=subprocess.run([FFPROBE,'-v','error','-threads','1',*MOV_INPUT,
            '-enable_drefs','0','-use_absolute_path','0','-max_streams','2','-count_packets','-show_entries',
            'stream=codec_type,nb_read_packets:format=duration','-of','json',str(path)],
            capture_output=True,check=True,timeout=4)
        if len(result.stdout)>4096 or result.stderr:raise ValueError()
        probe=json.loads(result.stdout)
        streams=probe['streams']
        if ([s['codec_type'] for s in streams] not in (['video'],['video','audio'])
            or not 0<Fraction(probe['format']['duration'])<=Fraction(MAX_FRAMES,30)
            or not 1<=expected_frames<=MAX_FRAMES or int(streams[0]['nb_read_packets'])!=expected_frames
            or len(streams)==2 and not 1<=int(streams[1]['nb_read_packets'])<=25):
            raise ValueError()
    except (ValueError,TypeError,KeyError,OSError,subprocess.SubprocessError):
        raise ReadFault('HDR_PROOF_SOURCE_UNSUPPORTED') from None


def _copy(fd,name,target,digest):
    before=os.stat(name,dir_fd=fd,follow_symlinks=False)
    if not _ordinary(before) or before.st_uid!=os.geteuid() or before.st_size>MAX_BYTES:
        raise ReadFault('HDR_PROOF_SOURCE_UNAVAILABLE')
    with os.fdopen(os.open(name,READ_FLAGS,dir_fd=fd),'rb') as source,target.open('xb') as output:
        if _signature(os.fstat(source.fileno()))!=_signature(before):
            raise ReadFault('HDR_PROOF_SOURCE_CHANGED')
        _copy_bytes(source,output,before.st_size,MAX_BYTES)
        if _signature(os.fstat(source.fileno()))!=_signature(before):
            raise ReadFault('HDR_PROOF_SOURCE_CHANGED')
    if _signature(os.stat(name,dir_fd=fd,follow_symlinks=False))!=_signature(before):
        raise ReadFault('HDR_PROOF_SOURCE_CHANGED')
    if _fingerprint(target)!=digest:
        raise ReadFault('HDR_PROOF_DIGEST_MISMATCH')


class ApprovedNativeHdrProofStore(ProjectStore):
    def __init__(self,root,approval):
        pid,aid,revision,source_hash,copy_hash=approval
        _id(pid);_id(aid)
        if (not isinstance(revision,str) or not REVISION.fullmatch(revision)
            or any(not isinstance(x,str) or not DIGEST.fullmatch(x) for x in (source_hash,copy_hash))):
            raise ReadFault('INVALID_HDR_PROOF_APPROVAL')
        self._hdr_fd=None
        super().__init__(root,pin_media=True)
        try:
            fd=os.open(root,DIR_FLAGS)
            try:self._hdr_fd=os.open(hdr10_copy.ROOT,DIR_FLAGS,dir_fd=fd)
            finally:os.close(fd)
            self._privacy()
        except ReadFault:
            self.close()
            raise
        except OSError:
            self.close()
            raise ReadFault('HDR_PROOF_ROOT_UNAVAILABLE') from None
        self.approval=approval
        self.used=False

    def close(self):
        if self._hdr_fd is not None:
            os.close(self._hdr_fd)
            self._hdr_fd=None
        super().close()

    def _privacy(self):
        if not all(_private(fd) for fd in (self._fd,self._media_fd,self._hdr_fd)):
            raise ReadFault('HDR_PROOF_ROOT_NOT_PRIVATE')

    def get_approved_native_hdr_proof(self,project_id,expected_revision):
        pid,aid,revision,source_hash,copy_hash=self.approval
        if (project_id,expected_revision)!=(pid,revision):raise ReadFault('HDR_PROOF_NOT_APPROVED')
        with self._lock:
            if self.used:raise ReadFault('APPROVAL_ALREADY_USED')
            self._privacy()
            summary,_,_,project=self._read(pid,include_project=True)
            if summary['revision']!=revision:raise ReadFault('REVISION_MISMATCH')
            assets=project.get('assets')
            if not isinstance(assets,list) or len(assets)>500:raise ReadFault('HDR_PROOF_SOURCE_SCOPE')
            matched=[asset for asset in assets if isinstance(asset,dict) and asset.get('id')==aid]
            if len(matched)!=1:raise ReadFault('HDR_PROOF_SOURCE_SCOPE')
            asset=matched[0]
            self.used=True
            if not hdr10_copy.LOCK.acquire(blocking=False):raise ReadFault('HDR_PROOF_BUSY')
            try:
                row=_source_metadata(self._media_fd,aid)
                native=row.get('nativeHdr10')
                conversion=row.get('colorConversion')
                kind,duration,has_audio,w,h=_technical_fields(row)
                if (kind!='video' or (w,h)!=hdr10_copy.DIMS or _technical_fields(asset)!=_technical_fields(row)
                    or row.get('filename')!=aid+'.mp4' or type(native) is not dict or type(conversion) is not dict
                    or asset.get('nativeHdr10')!=native or asset.get('colorConversion')!=conversion
                    or conversion.get('mode')!=hdr_color.MODE or hdr_color.key(row.get('sourceColor') or {})!=hdr_color.SDR
                    or asset.get('sourceColor')!=row.get('sourceColor')
                    or native.get('digest')!=source_hash or type(native.get('frameCount')) is not int
                    or not 1<=native['frameCount']<=MAX_FRAMES or abs(duration-native['frameCount']/30)>1e-6):
                    raise ReadFault('HDR_PROOF_SOURCE_SCOPE')
                with tempfile.TemporaryDirectory(prefix='cut-mcp-hdr-pair-',dir='/tmp') as temporary:
                    folder=Path(temporary)
                    source=folder/'source.mp4'
                    sdr=folder/'registered.mp4'
                    made=folder/'reproduced.mp4'
                    _copy(self._hdr_fd,aid+'.mp4',source,source_hash)
                    _copy(self._media_fd,aid+'.mp4',sdr,copy_hash)
                    if _source_metadata(self._media_fd,aid)!=row:
                        raise ReadFault('HDR_PROOF_SOURCE_CHANGED')
                    frames=native['frameCount']
                    _bound(source,frames)
                    _bound(sdr,frames)
                    original=hdr10_copy.inspect(source,FFPROBE,_file_input)
                    if (original['frames']!=frames or bool(original['audio'])!=has_audio
                        or original['mastering']!=conversion.get('mastering')):
                        raise ReadFault('HDR_PROOF_PROFILE_UNVERIFIED')
                    reproduced=hdr_color.convert(source,made,'.mp4',FFMPEG,FFPROBE,_file_input,hdr_color.MODE)
                    if _fingerprint(made)!=copy_hash or reproduced!=conversion:
                        raise ReadFault('HDR_PROOF_COPY_NOT_EQUIVALENT')
                    self._privacy()
                    if self._read(pid)[0]['revision']!=revision:raise ReadFault('REVISION_MISMATCH')
            except ReadFault:raise
            except (OSError,ValueError,KeyError,TypeError):
                raise ReadFault('HDR_PROOF_UNAVAILABLE') from None
            finally:
                hdr10_copy.LOCK.release()
            mastering=original['mastering']
            return {'kind':'approved_native_hdr_proof','width':w,'height':h,'fps':30,'frameCount':frames,
                    'sourceProfile':'BT.2020 PQ HDR10 Main10','copyProfile':'Rec.709 SDR 8-bit',
                    'masteringPeakNits':mastering['peakNits'],'maxContentNits':mastering['maxContentNits'],
                    'maxAverageNits':mastering['maxAverageNits'],'referencePeakNits':conversion['referencePeakNits'],
                    'hasAudio':has_audio,'nativeCopyByteMatch':True}
