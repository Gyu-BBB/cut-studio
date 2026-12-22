"""One approved source thumbnail from an isolated, hash-pinned fixture."""
from fractions import Fraction
import hashlib
import json
import os
from pathlib import Path
import re
import struct
import subprocess
import tempfile

from mcp_approved_render import _copy_bytes, _private
from mcp_frame_source_address import _source_frame
from mcp_range_plan_store import _ordinary, _signature, _source_metadata, _technical_fields
from mcp_read_store import ProjectStore, READ_FLAGS, REVISION, ReadFault, _id

MAX_SOURCE_BYTES = 1024 ** 2
MAX_IMAGE_BYTES = 48 * 1024
MAX_FRAMES = 60
FPS = 30
SIZE = (160, 90)
FFMPEG = '/opt/homebrew/bin/ffmpeg'
FFPROBE = '/opt/homebrew/bin/ffprobe'
# Inputs are hash-pinned, staged, and always decoded as local MP4 with external
# data references and implicit absolute paths disabled.
MOV = ('-protocol_whitelist','file','-f','mov','-enable_drefs','0','-use_absolute_path','0')


def _output(command, stage, cap, timeout):
    # Each command restricts media streams/frames and max_alloc as well.
    # File-backed stdout avoids unbounded captured memory.
    try:
        with tempfile.TemporaryFile(dir=stage) as out:
            subprocess.run(command, cwd=stage, stdin=subprocess.DEVNULL, stdout=out,
                           stderr=subprocess.DEVNULL, timeout=timeout, check=True)
            out.seek(0)
            data=out.read(cap+1)
    except subprocess.TimeoutExpired:
        raise ReadFault('THUMBNAIL_TIMEOUT') from None
    except (OSError, subprocess.CalledProcessError):
        raise ReadFault('THUMBNAIL_DECODER_FAILED') from None
    if not 0<len(data)<=cap:
        raise ReadFault('THUMBNAIL_OUTPUT_LIMIT')
    return data


def _prove(staged, frames, width, height):
    raw=_output([FFPROBE,'-v','error','-max_alloc','33554432','-threads','1',*MOV,
                 '-show_entries','stream=codec_name,codec_type,width,height,pix_fmt,sample_aspect_ratio,avg_frame_rate,r_frame_rate,time_base,start_pts:stream_side_data=rotation:frame=best_effort_timestamp',
                 '-show_frames','-of','json',str(staged)],staged.parent,12*1024,4)
    try:
        proof=json.loads(raw)
        streams=proof['streams']
        if len(streams)!=1:raise ValueError()
        stream=streams[0]
        if (stream.get('codec_name')!='h264' or stream.get('codec_type')!='video'
                or (stream.get('width'),stream.get('height'))!=(width,height)
                or stream.get('pix_fmt')!='yuv420p'
                or stream.get('sample_aspect_ratio') not in (None,'1:1')
                or stream.get('start_pts')!=0
                or stream.get('side_data_list') or stream.get('avg_frame_rate')!='30/1'
                or stream.get('r_frame_rate')!='30/1'):
            raise ValueError()
        timebase=stream.get('time_base','')
        if not isinstance(timebase,str) or not re.fullmatch(r'1/[1-9][0-9]{0,6}',timebase):
            raise ValueError()
        step=Fraction(timebase)*FPS
        pts=[f['best_effort_timestamp'] for f in proof['frames']]
        if len(pts)!=frames or any(type(t) is not int or t*step!=i for i,t in enumerate(pts)):
            raise ValueError()
    except (KeyError,TypeError,ValueError,ZeroDivisionError):
        raise ReadFault('THUMBNAIL_SOURCE_UNSUPPORTED') from None


def _png(staged, frame):
    # Count presentation-order frames, rather than seeking by a rounded time.
    # Both interpolating and duplicate-frame synthesis are disabled.
    video=f"select=eq(n\\,{frame}),scale=160:90:flags=area,format=rgb24"
    payload=_output([FFMPEG,'-hide_banner','-v','error','-nostdin','-max_alloc','33554432',
                     '-threads','1',*MOV,'-noautorotate','-c:v','h264','-i',str(staged),
                     '-map','0:v:0','-an','-sn','-dn','-vf',video,'-frames:v','1','-threads','1',
                     '-fps_mode','passthrough','-c:v','png','-f','image2pipe','pipe:1'],
                     staged.parent,MAX_IMAGE_BYTES,4)
    if (len(payload)<33 or payload[:16]!=b'\x89PNG\r\n\x1a\n\x00\x00\x00\x0dIHDR'
            or struct.unpack_from('>II',payload,16)!=SIZE
            or not payload.endswith(b'\x00\x00\x00\x00IEND\xaeB\x60\x82')):
        raise ReadFault('THUMBNAIL_OUTPUT_INVALID')
    return payload


class ApprovedThumbnailStore(ProjectStore):
    """Private catalog only. A matching approval may make one fixture attempt."""

    def __init__(self, root, approval):
        pid,track,frame,asset,source,revision,digest=approval
        for value in (pid,track,asset):_id(value)
        if (type(frame) is not int or not 0<=frame<MAX_FRAMES or type(source) is not int or not 0<=source<MAX_FRAMES
                or not isinstance(revision,str) or not REVISION.fullmatch(revision)
                or not isinstance(digest,str) or not re.fullmatch(r'[a-f0-9]{64}',digest)):
            raise ReadFault('INVALID_THUMBNAIL_APPROVAL')
        super().__init__(root,pin_media=True)
        if not self._private_roots():
            self.close()
            raise ReadFault('THUMBNAIL_ROOT_NOT_PRIVATE')
        self.approval=approval
        self.used=False

    def _private_roots(self):
        return _private(self._fd) and _private(self._media_fd)

    def approved_source_thumbnail(self, project_id, track_id, timeline_frame, expected_revision):
        pid,track,frame,asset_id,source,rev,digest=self.approval
        if (project_id,track_id,timeline_frame,expected_revision)!=(pid,track,frame,rev) or type(timeline_frame) is not int:
            raise ReadFault('THUMBNAIL_NOT_APPROVED')
        with self._lock:
            if self.used:raise ReadFault('APPROVAL_ALREADY_USED')
            if not self._private_roots():raise ReadFault('THUMBNAIL_ROOT_NOT_PRIVATE')
            summary,tracks,clips,project=self._read(project_id,include_project=True)
            if summary['revision']!=rev:raise ReadFault('REVISION_MISMATCH')
            if (summary['fps']!=FPS or len(tracks)!=1 or len(clips)!=1
                    or tracks[0]['trackId']!=track_id or tracks[0]['type']!='visual'
                    or tracks[0]['muted'] or project['tracks'][0].get('role')=='caption'):
                raise ReadFault('THUMBNAIL_PROTOTYPE_SCOPE')
            raw=project['clips'][0]; clip=clips[0]; assets=project.get('assets')
            if (clip['kind']!='video' or raw.get('assetId')!=asset_id or
                    not clip['startFrame']<=timeline_frame<clip['endFrameExclusive']<=MAX_FRAMES
                    or not isinstance(assets,list) or len(assets)!=1 or not isinstance(assets[0],dict)
                    or assets[0].get('id')!=asset_id):
                raise ReadFault('THUMBNAIL_PROTOTYPE_SCOPE')
            a=assets[0]
            state,expected=_source_frame(raw,a,clip['sourceInFrame']+timeline_frame-clip['startFrame'],FPS)
            kind,duration,audio,w,h=_technical_fields(a)
            frames=(a.get('reverseSource') or {}).get('frames') if state=='source_frame' else None
            if (state!='source_frame' or expected!=source or kind!='video' or audio or not frames
                    or not 1<=frames<=MAX_FRAMES or (w,h) not in (SIZE,(320,180))
                    or abs(duration-frames/FPS)>0.00001):
                raise ReadFault('THUMBNAIL_PROTOTYPE_SCOPE')
            # Spend the one exact matching attempt before reading any source bytes.
            self.used=True
            try:
                with tempfile.TemporaryDirectory(prefix='cut-mcp-thumb-',dir='/tmp') as temporary:
                    stage=Path(temporary)
                    staged=self._stage(stage,a,digest)
                    _prove(staged,frames,w,h)
                    png=_png(staged,source)
                    if not self._private_roots():raise ReadFault('THUMBNAIL_ROOT_NOT_PRIVATE')
                    if self._read(project_id)[0]['revision']!=rev:raise ReadFault('REVISION_MISMATCH')
            except FileNotFoundError:
                raise ReadFault('THUMBNAIL_SOURCE_UNAVAILABLE') from None
            except OSError:
                raise ReadFault('THUMBNAIL_IO_FAILED') from None
        return {'kind':'approved_source_thumbnail','projectId':pid,'revision':rev,'trackId':track,
                'timelineFrame':frame,'sourceFrame':source,'width':SIZE[0],'height':SIZE[1],
                'fps':FPS,'basis':'decoded_original_source'},png

    def _stage(self, stage, asset, digest):
        name=asset['id']+'.mp4'
        fd=self._media_fd
        row=_source_metadata(fd,asset['id'])
        if row.get('filename')!=name or _technical_fields(row)!=_technical_fields(asset):
            raise ReadFault('THUMBNAIL_SOURCE_UNAVAILABLE')
        before=os.stat(name,dir_fd=fd,follow_symlinks=False)
        if not _ordinary(before) or before.st_uid!=os.geteuid() or before.st_size>MAX_SOURCE_BYTES:
            raise ReadFault('THUMBNAIL_SOURCE_UNAVAILABLE')
        target=stage/'input.mp4'
        with os.fdopen(os.open(name,READ_FLAGS,dir_fd=fd),'rb') as src:
            if _signature(os.fstat(src.fileno()))!=_signature(before):
                raise ReadFault('THUMBNAIL_SOURCE_CHANGED')
            with target.open('xb') as output:
                _copy_bytes(src,output,before.st_size,MAX_SOURCE_BYTES)
            if _signature(os.fstat(src.fileno()))!=_signature(before):
                raise ReadFault('THUMBNAIL_SOURCE_CHANGED')
        if _signature(os.stat(name,dir_fd=fd,follow_symlinks=False))!=_signature(before):
            raise ReadFault('THUMBNAIL_SOURCE_CHANGED')
        if hashlib.sha256(target.read_bytes()).hexdigest()!=digest:
            raise ReadFault('THUMBNAIL_SOURCE_DIGEST_MISMATCH')
        return target
