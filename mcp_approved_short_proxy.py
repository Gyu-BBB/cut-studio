"""One exact operator-approved short proxy; no changes to projects or media metadata."""
from fractions import Fraction
from pathlib import Path
import json
import os
import re
import stat
import subprocess
import tempfile
from uuid import uuid4

from mcp_approved_render import _copy_bytes, _private
from mcp_approved_video_import import _fingerprint
from mcp_read_store import READ_FLAGS, REVISION, SUFFIX, ProjectStore, ReadFault, _id
from mcp_range_plan_store import _ordinary, _signature, _source_metadata, _technical_fields

MAX_BYTES=1024**2
MAX_TIME=10
DIGEST=re.compile(r'[0-9a-f]{64}')


def _ffprobe(path,args):
    from server import FFPROBE, private_mp4_input
    result=subprocess.run([FFPROBE,'-v','error',*private_mp4_input('.mp4'),'-max_streams','2',
                           *args,'-of','json',str(path)],capture_output=True,timeout=MAX_TIME)
    if result.returncode or len(result.stdout)>65536:
        raise ReadFault('SHORT_PROXY_PROBE_FAILED')
    return json.loads(result.stdout)


def _inspect(path):
    from server import browser_aac
    import hdr_color
    raw=_ffprobe(path,['-show_streams','-show_format'])
    streams=raw['streams']
    video=[s for s in streams if s.get('codec_type')=='video']
    audio=[s for s in streams if s.get('codec_type')=='audio']
    if len(video)!=1 or len(audio)>1 or len(streams)!=len(video)+len(audio):
        raise ReadFault('SHORT_PROXY_SCOPE')
    v=video[0]
    n=int(v['nb_frames'])
    if (v.get('codec_name')!='h264' or v.get('pix_fmt')!='yuv420p'
        or (v.get('width'),v.get('height'))!=(320,180)
        or v.get('avg_frame_rate')!='30/1' or v.get('r_frame_rate')!='30/1'
        or not 1<=n<=30 or Fraction(v['start_time'])!=0 or hdr_color.hdr_flag(v)
        or v.get('sample_aspect_ratio') not in (None,'1:1') or v.get('side_data_list')
        or abs(Fraction(v['duration'])-Fraction(n,30))>Fraction(1,100000)
        or not 0<Fraction(raw['format']['duration'])<=1
        or (audio and (not browser_aac(audio[0]) or Fraction(audio[0]['start_time'])!=0))):
        raise ReadFault('SHORT_PROXY_SCOPE')
    decoded=_ffprobe(path,['-select_streams','v:0','-show_frames','-show_entries','frame=best_effort_timestamp_time'])
    stamps=decoded['frames']
    if (len(stamps)!=n or any(abs(Fraction(row['best_effort_timestamp_time'])-Fraction(i,30))>
            Fraction(1,100000) for i,row in enumerate(stamps))):
        raise ReadFault('SHORT_PROXY_CLOCK')
    if audio:
        a=audio[0]
        if Fraction(a['duration'])<=0 or abs(Fraction(a['duration'])-Fraction(n,30))>Fraction(1,40):
            raise ReadFault('SHORT_PROXY_CLOCK')
    return (n, bool(audio))


def _owned(info):
    return _ordinary(info) and info.st_uid==os.geteuid() and not info.st_mode&(stat.S_IWGRP|stat.S_IWOTH)


class ApprovedShortProxyStore(ProjectStore):
    def __init__(self,root,approval):
        pid,aid,revision,digest=approval
        _id(pid);_id(aid)
        if not REVISION.fullmatch(revision) or not DIGEST.fullmatch(digest):
            raise ReadFault('INVALID_SHORT_PROXY_APPROVAL')
        super().__init__(root,pin_media=True)
        try:self._privacy()
        except ReadFault:
            self.close()
            raise
        self._approval=approval
        self._used=False

    def _privacy(self):
        if not _private(self._fd) or not _private(self._media_fd):
            raise ReadFault('SHORT_PROXY_ROOT_NOT_PRIVATE')

    def apply_approved_short_proxy(self,project_id,asset_id,expected_revision):
        pid,aid,revision,digest=self._approval
        if (project_id,asset_id,expected_revision)!=(pid,aid,revision):
            raise ReadFault('SHORT_PROXY_NOT_APPROVED')
        with self._lock:
            if self._used:raise ReadFault('APPROVAL_ALREADY_USED')
            self._privacy()
            try:
                original_project=os.stat(pid+SUFFIX,dir_fd=self._fd,follow_symlinks=False)
                if not _owned(original_project):raise ReadFault('SHORT_PROXY_SOURCE_UNAVAILABLE')
                summary,_,_,project=self._read(pid,include_project=True)
                if summary['revision']!=revision:raise ReadFault('REVISION_MISMATCH')
                assets=project.get('assets')
                if type(assets) is not list or len(assets)>32:raise ReadFault('SHORT_PROXY_SCOPE')
                matches=[row for row in assets if isinstance(row,dict) and row.get('id')==aid]
                if len(matches)!=1 or not any(c.get('kind')=='video' and c.get('assetId')==aid for c in project['clips']):
                    raise ReadFault('SHORT_PROXY_SCOPE')
                fd=self._media_fd
                meta_name,asset_name,output=aid+'.json',aid+'.mp4',aid+'.proxy.mp4'
                try:os.stat(output,dir_fd=fd,follow_symlinks=False)
                except FileNotFoundError:pass
                else:raise ReadFault('SHORT_PROXY_ALREADY_EXISTS')
                meta=os.stat(meta_name,dir_fd=fd,follow_symlinks=False)
                before=os.stat(asset_name,dir_fd=fd,follow_symlinks=False)
                if not _owned(meta) or not _owned(before) or before.st_size>MAX_BYTES:
                    raise ReadFault('SHORT_PROXY_SOURCE_UNAVAILABLE')
                record=_source_metadata(fd,aid)
                if (record.get('filename')!=asset_name or _technical_fields(record)!=_technical_fields(matches[0])
                    or record.get('type')!='video' or (record.get('width'),record.get('height'))!=(320,180)
                    or record.get('previewFilename') or record.get('previewUrl') or record.get('nativeHdr10')
                    or record.get('colorConversion') or record.get('duration',0)>1):
                    raise ReadFault('SHORT_PROXY_SCOPE')
                with tempfile.TemporaryDirectory(prefix='cut-mcp-proxy-') as stage:
                    directory=Path(stage); original=directory/'source.mp4'; proxy=directory/'proxy.mp4'
                    with os.fdopen(os.open(asset_name,READ_FLAGS,dir_fd=fd),'rb') as stream, original.open('xb') as out:
                        if _signature(os.fstat(stream.fileno()))!=_signature(before):
                            raise ReadFault('SHORT_PROXY_SOURCE_CHANGED')
                        _copy_bytes(stream,out,before.st_size,MAX_BYTES)
                        if _signature(os.fstat(stream.fileno()))!=_signature(before):
                            raise ReadFault('SHORT_PROXY_SOURCE_CHANGED')
                    if _fingerprint(original)!=digest:raise ReadFault('SHORT_PROXY_DIGEST_MISMATCH')
                    proof=_inspect(original)
                    if proof[1]!=record['hasAudio']:raise ReadFault('SHORT_PROXY_SCOPE')
                    from server import FFMPEG,private_mp4_input,standard_proxy_codec_args
                    rc=subprocess.run([FFMPEG,'-v','error','-nostdin','-n','-filter_threads','1','-threads','1',
                                       *private_mp4_input('.mp4'),'-i',str(original),*standard_proxy_codec_args(1),
                                       '-fps_mode','passthrough','-c:a','aac','-b:a','128k','-movflags','+faststart',
                                       str(proxy)],capture_output=True,timeout=MAX_TIME)
                    if (rc.returncode or not proxy.is_file() or not 1000<=proxy.stat().st_size<=MAX_BYTES
                        or _inspect(proxy)!=proof):
                        raise ReadFault('SHORT_PROXY_OUTPUT_UNVERIFIED')
                    self._publish(proxy,output,((self._fd,pid+SUFFIX,original_project),
                                                 (fd,asset_name,before),(fd,meta_name,meta)))
            except ReadFault:raise
            except (OSError,ValueError,KeyError,TypeError,ZeroDivisionError,subprocess.SubprocessError):
                raise ReadFault('SHORT_PROXY_UNSUPPORTED_OR_UNAVAILABLE') from None
            return {'ok':True,'kind':'approved_short_proxy','assetId':aid,'width':320,'height':180,
                    'frames':proof[0],'published':True}

    def _publish(self,proxy,output,witnesses):
        fd=self._media_fd
        temp='.cutstudio-mcp-proxy-'+uuid4().hex+'.pending'
        staged=False
        try:
            handle=os.open(temp,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW|os.O_CLOEXEC,0o600,dir_fd=fd)
            staged=True
            with os.fdopen(handle,'wb') as out, proxy.open('rb') as origin:
                _copy_bytes(origin,out,proxy.stat().st_size,MAX_BYTES)
                out.flush()
                os.fsync(out.fileno())
            self._privacy()
            if any(_signature(os.stat(name,dir_fd=base,follow_symlinks=False))!=_signature(old)
                   for base,name,old in witnesses):
                raise ReadFault('SHORT_PROXY_SOURCE_CHANGED')
            os.link(temp,output,src_dir_fd=fd,dst_dir_fd=fd,follow_symlinks=False)
            self._used=True
        except FileExistsError:
            raise ReadFault('SHORT_PROXY_ALREADY_EXISTS') from None
        finally:
            if staged:
                try:os.unlink(temp,dir_fd=fd)
                except OSError:pass
