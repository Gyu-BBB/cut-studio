"""One-shot local render proof with pinned native input and output directories."""
from dataclasses import dataclass
from fractions import Fraction
import json
import math
import os
from pathlib import Path
import stat
import subprocess
import tempfile
import threading
from uuid import uuid4
from zipfile import BadZipFile, ZIP_STORED, ZipFile

import png_sequence

from mcp_range_plan_store import RangePlanStore, _ordinary, _signature, _source_metadata, _technical_fields
from mcp_read_store import ProjectStore, ReadFault, READ_FLAGS
from render_preflight import APPROVED_MP4_1080, PRIVATE_MP4_1080_FRAMES, PRIVATE_PRORES_RANGE_FRAMES, PRORES422_PRESET, PRORES4444_ALPHA_PRESET, WAV_PCM24_PRESET, plan_range_render

@dataclass(frozen=True)
class RenderProofLimits:
    project_frames: int
    range_frames: int
    asset_seconds: int
    width: int=1280
    height: int=720
    simple1080: bool=False

    @property
    def asset_video_packets(self):
        return self.asset_seconds*60

    @property
    def asset_audio_packets(self):
        return self.asset_seconds*100


SYNC_LIMITS=RenderProofLimits(project_frames=90,range_frames=60,asset_seconds=6)
JOB_LIMITS=RenderProofLimits(project_frames=360,range_frames=300,asset_seconds=12)

HD_LIMITS=RenderProofLimits(project_frames=90,range_frames=PRIVATE_MP4_1080_FRAMES,asset_seconds=3,
                            width=1920,height=1080,simple1080=True)
MAX_HD_ASSET_BYTES=8*1024**2
MAX_ASSET_BYTES = 16*1024**2
MAX_OUTPUT_BYTES = 16*1024**2
MAX_ASSETS = 3
PROBE_TIMEOUT = 4
FFPROBE = '/opt/homebrew/bin/ffprobe'
FRAME_PNG_PRESET='framePng'
JOB_FORMATS={'mp4':'.mp4',APPROVED_MP4_1080:'.mp4',PRORES422_PRESET:'.mov',PRORES4444_ALPHA_PRESET:'.mov',WAV_PCM24_PRESET:'.wav',FRAME_PNG_PRESET:'.png'}
MAX_FRAME_PNG_BYTES=1280*720*5+65536


def _private(fd):
    info=os.fstat(fd)
    return info.st_uid==os.geteuid() and stat.S_IMODE(info.st_mode)==0o700


def _bounded_project(project,limits):
    tracks=project['tracks']
    clips=project['clips']
    assets=project.get('assets')
    if ((project['width'],project['height'],project['fps'])!=(limits.width,limits.height,30)
        or not isinstance(assets,list) or not 1<=len(assets)<=MAX_ASSETS
        or not 1<=len(tracks)<=2 or not 1<=len(clips)<=4
        or any(t['type']!='visual' or t.get('role')=='caption' for t in tracks)):
        raise ReadFault('RENDER_PROTOTYPE_SCOPE')
    if limits.simple1080 and (len(assets)!=1 or len(tracks)!=1 or len(clips)>2):
        raise ReadFault('RENDER_PROTOTYPE_SCOPE')
    blocked=('transition','effects','lutId','maskKeys','maskSimilarity','maskPath','maskCompound','trackMatte','stabilization','motionKeys','transformKeys',
             'audioFX','audioCrossfade','avPeerId','audioDetached','audioFromVideo','avOriginId')
    for clip in clips:
        if (clip['kind']!='video' or any(clip.get(key) for key in blocked)
            or clip.get('maskShape','none')!='none' or clip.get('scale',1)!=1
            or any(clip.get(k) for k in ('maskFeather','maskInvert','rotation','fadeIn','fadeOut','audioFadeIn','audioFadeOut'))
            or any(clip.get(k) is not None for k in ('endX','endY'))
            or round((clip['start']+clip['duration'])*30)>limits.project_frames):
            raise ReadFault('RENDER_PROTOTYPE_SCOPE')


def _copy_bytes(src, target, expected, cap):
    if not 0<expected<=cap:
        raise ReadFault('RENDER_FILE_SIZE_LIMIT')
    count=0
    while True:
        data=src.read(min(65536,cap+1-count))
        if not data:
            break
        count+=len(data)
        if count>expected:
            raise ReadFault('RENDER_FILE_CHANGED')
        target.write(data)
    if count!=expected:
        raise ReadFault('RENDER_FILE_CHANGED')


def _verify_staged_mp4(path,row,limits):
    """Do not pass sidecar claims alone to the decoder."""
    meta=path.with_suffix('.probe.json')
    try:
        with meta.open('x+b') as ffout:
            subprocess.run([FFPROBE,'-v','error','-max_alloc','67108864',
                '-protocol_whitelist','file','-f','mov','-enable_drefs','0','-use_absolute_path','0',
                '-count_packets','-show_entries',
                'stream=codec_type,codec_name,width,height,r_frame_rate,avg_frame_rate,duration,nb_read_packets,sample_rate,channels,pix_fmt,color_transfer:format=duration',
                '-of','json',str(path)],stdin=subprocess.DEVNULL,stdout=ffout,stderr=subprocess.DEVNULL,
                timeout=PROBE_TIMEOUT,check=True)
            ffout.seek(0)
            raw=ffout.read(8193)
        if len(raw)>8192:
            raise ReadFault('RENDER_SOURCE_UNSUPPORTED')
        probe=json.loads(raw)
        streams=probe['streams']
        video=[stream for stream in streams if stream['codec_type']=='video']
        audio=[stream for stream in streams if stream['codec_type']=='audio']
        if len(video)!=1 or len(audio)!=int(row['hasAudio']) or len(streams)!=len(video)+len(audio):
            raise ReadFault('RENDER_SOURCE_UNSUPPORTED')
        v=video[0]
        rate=Fraction(v['avg_frame_rate'])
        duration=float(probe['format']['duration'])
        vd=float(v['duration'])
        packets=int(v['nb_read_packets'])
        if (v['codec_name']!='h264' or (v['width'],v['height'])!=(row['width'],row['height'])
            or not 1<=rate<=60 or not 1<=packets<=limits.asset_video_packets
            or not math.isfinite(duration) or not math.isfinite(vd)
            or not 0<vd<=limits.asset_seconds+.05 or not 0<duration<=limits.asset_seconds+.05 or abs(duration-row['duration'])>.04):
            raise ReadFault('RENDER_SOURCE_UNSUPPORTED')
        if limits.simple1080 and (v['pix_fmt']!='yuv420p' or rate!=30 or Fraction(v['r_frame_rate'])!=30
                                or v.get('color_transfer') in ('smpte2084','arib-std-b67')):
            raise ReadFault('RENDER_SOURCE_UNSUPPORTED')
        if audio:
            a=audio[0]
            ad=float(a['duration'])
            if (a['codec_name']!='aac' or not 1<=int(a['nb_read_packets'])<=limits.asset_audio_packets
                or int(a['sample_rate']) not in (44100,48000) or a['channels'] not in (1,2)
                or not math.isfinite(ad) or not 0<ad<=limits.asset_seconds+.05):
                raise ReadFault('RENDER_SOURCE_UNSUPPORTED')
    except subprocess.TimeoutExpired:
        raise ReadFault('RENDER_SOURCE_PROBE_TIMEOUT') from None
    except (OSError,subprocess.CalledProcessError,ValueError,TypeError,KeyError,ZeroDivisionError) as exc:
        if isinstance(exc,ReadFault):raise
        raise ReadFault('RENDER_SOURCE_UNSUPPORTED') from None


class ApprovedRangeRenderStore(RangePlanStore):
    limits=SYNC_LIMITS
    allowed_presets=frozenset(('mp4',))

    def __init__(self, data_root, approval, *, pin_media_import=False):
        pid,start,end,preset,rev=approval
        from mcp_read_store import _id, REVISION
        _id(pid)
        if (type(start) is not int or type(end) is not int
            or not 0<=start<end<=self.limits.project_frames or end-start>self.limits.range_frames
            or type(preset) is not str or preset not in self.allowed_presets or not isinstance(rev,str) or not REVISION.fullmatch(rev)):
            raise ReadFault('INVALID_RENDER_APPROVAL')
        if (preset==FRAME_PNG_PRESET and end-start!=1
            or preset in PRIVATE_PRORES_RANGE_FRAMES and end-start>PRIVATE_PRORES_RANGE_FRAMES[preset]):
            raise ReadFault('INVALID_RENDER_APPROVAL')
        ProjectStore.__init__(self,data_root,pin_media=True,pin_render_output=True,pin_media_import=pin_media_import)
        if not all(_private(fd) for fd in (self._fd,self._media_fd,self._render_output_fd)):
            self.close()
            raise ReadFault('RENDER_ROOT_NOT_PRIVATE')
        self.approval=approval
        self.used=False
        self._receipt=None

    def _require_approved_request(self, project_id, start, end, preset, expected_revision):
        if (type(start) is not int or type(end) is not int or
            (project_id,start,end,preset,expected_revision)!=self.approval):
            raise ReadFault('RENDER_NOT_APPROVED')

    def _current_approved_project(self, project_id, expected_revision):
        if not all(_private(fd) for fd in (self._fd,self._media_fd,self._render_output_fd)):
            raise ReadFault('RENDER_ROOT_NOT_PRIVATE')
        summary,_,_,project=self._read(project_id,include_project=True)
        if summary['revision']!=expected_revision:
            raise ReadFault('REVISION_MISMATCH')
        _bounded_project(project,self.limits)
        return project

    def get_approved_range_render_status(self, project_id, start_frame, end_frame_exclusive, preset, expected_revision):
        self._require_approved_request(project_id,start_frame,end_frame_exclusive,preset,expected_revision)
        with self._lock:
            self._current_approved_project(project_id,expected_revision)
            state=('published' if self._receipt else
                   'consumed_without_receipt' if self.used else 'not_consumed')
            return {'ok':True,'kind':'approved_range_render_status','projectId':project_id,
                    'revision':expected_revision,'state':state,'startFrame':start_frame,
                    'endFrameExclusive':end_frame_exclusive,'preset':preset,
                    'receipt':dict(self._receipt) if self._receipt else None}

    def render_approved_range(self, project_id, start_frame, end_frame_exclusive, preset, expected_revision):
        self._require_approved_request(project_id,start_frame,end_frame_exclusive,preset,expected_revision)
        with self._lock:
            if self.used:
                raise ReadFault('APPROVAL_ALREADY_USED')
            project=self._current_approved_project(project_id,expected_revision)
            try:
                with tempfile.TemporaryDirectory(prefix='cut-mcp-render-',dir='/tmp') as stage:
                    stage=Path(stage)
                    assets=self._stage_inputs(project['assets'],stage)
                    plan=plan_range_render(project,
                        {'projectId':project_id,'expectedRevision':expected_revision,'startFrame':start_frame,
                         'endFrameExclusive':end_frame_exclusive,'preset':preset},verified_asset_ids=set(assets))
                    if not plan['ok']:
                        raise ReadFault(plan['error']['code'])
                    if self._read(project_id)[0]['revision']!=expected_revision:
                        raise ReadFault('REVISION_MISMATCH')
                    self.used=True
                    output=stage/'rendered.mp4'
                    self._encode(project,assets,(start_frame,end_frame_exclusive),output)
                    output_id,size=self._publish(output,project_id,expected_revision)
                    self._receipt={'outputId':output_id,'sizeBytes':size}
            except OSError:
                raise ReadFault('LOCAL_RENDER_IO_FAILED') from None
            return {'ok':True,'kind':'approved_range_render','projectId':project_id,'revision':expected_revision,
                    'range':plan['range'],'outputId':output_id,'output':plan['output'],'sizeBytes':size}

    def _stage_inputs(self, assets, stage, checkpoint=lambda:None):
        resolved={}
        fd=self._media_fd
        cap=MAX_HD_ASSET_BYTES if self.limits.simple1080 else MAX_ASSET_BYTES
        for asset in assets:
            checkpoint()
            from mcp_read_store import _id
            if not isinstance(asset,dict):
                raise ReadFault('BAD_SNAPSHOT')
            ident=_id(asset.get('id'))
            if ident in resolved:
                raise ReadFault('BAD_SNAPSHOT')
            try:
                row=_source_metadata(fd,ident)
                if _technical_fields(row)!=_technical_fields(asset):
                    raise ReadFault('SOURCE_METADATA_MISMATCH')
                name=ident+'.mp4'
                if (row.get('filename')!=name or row['type']!='video' or row['duration']>self.limits.asset_seconds
                    or not 1<=row['width']<=self.limits.width or not 1<=row['height']<=self.limits.height):
                    raise ReadFault('RENDER_PROTOTYPE_SCOPE')
                before=os.stat(name,dir_fd=fd,follow_symlinks=False)
                if not _ordinary(before):
                    raise ReadFault('MISSING_SOURCE')
                if before.st_size>cap:
                    raise ReadFault('RENDER_FILE_SIZE_LIMIT')
                path=stage/name
                with os.fdopen(os.open(name,READ_FLAGS,dir_fd=fd),'rb') as src:
                    if _signature(os.fstat(src.fileno()))!=_signature(before):
                        raise ReadFault('RENDER_FILE_CHANGED')
                    with path.open('xb') as target:
                        _copy_bytes(src,target,before.st_size,cap)
                    if _signature(os.fstat(src.fileno()))!=_signature(before):
                        raise ReadFault('RENDER_FILE_CHANGED')
                if _signature(os.stat(name,dir_fd=fd,follow_symlinks=False))!=_signature(before):
                    raise ReadFault('RENDER_FILE_CHANGED')
                _verify_staged_mp4(path,row,self.limits)
                checkpoint()
                resolved[ident]=({k:row[k] for k in ('id','type','width','height','duration','hasAudio')},path)
            except FileNotFoundError:
                raise ReadFault('MISSING_SOURCE') from None
        return resolved

    def _encode(self, project, assets, region, output):
        import server
        token=uuid4().hex
        try:
            with server.LOCK:
                server.TASKS[token]={'state':'queued','percent':0}
            self._encode_with_token(project,assets,region,output,token)
        finally:
            with server.LOCK:
                server.TASKS.pop(token,None)

    def _native_render_options(self):
        return {}

    def _encode_with_token(self,project,assets,region,output,token):
        import server
        try:
            validated=server.validate(project,isolated_assets=assets)
            # Seal prototype destinations and ensure native normalization preserved timeline geometry.
            if [(c['id'],c['start'],c['duration'],c['sourceIn']) for c in validated['clips']] != [
                (c['id'],c['start'],c['duration'],c['sourceIn']) for c in project['clips']]:
                raise ReadFault('RENDER_NATIVE_MISMATCH')
            preset=self.approval[3]
            export_format={FRAME_PNG_PRESET:png_sequence.PRESET,APPROVED_MP4_1080:'mp4'}.get(preset,preset)
            server.render(validated,token,region,export_format,isolated_assets=assets,private_result=output,**self._native_render_options())
            with server.LOCK:
                if server.TASKS[token]['state']!='complete':
                    raise ReadFault('LOCAL_RENDER_FAILED')
        except (ValueError, KeyError, TypeError, OverflowError) as exc:
            if isinstance(exc,ReadFault):raise
            raise ReadFault('LOCAL_RENDER_FAILED') from None

    def _publish(self, output, project_id, expected_revision, *, check_inputs=None):
        fd=self._render_output_fd
        final_id=uuid4().hex
        tmp='.'+uuid4().hex+'.pending'
        temp_fd=os.open(tmp,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW|os.O_CLOEXEC,0o600,dir_fd=fd)
        try:
            with os.fdopen(temp_fd,'wb') as target, output.open('rb') as src:
                size=os.fstat(src.fileno()).st_size
                _copy_bytes(src,target,size,MAX_OUTPUT_BYTES)
                target.flush()
                os.fsync(target.fileno())
            if not _private(fd):
                raise ReadFault('RENDER_ROOT_NOT_PRIVATE')
            if self._read(project_id)[0]['revision']!=expected_revision:
                raise ReadFault('REVISION_MISMATCH')
            if check_inputs is not None:check_inputs()
            os.link(tmp,final_id+JOB_FORMATS[self.approval[3]],src_dir_fd=fd,dst_dir_fd=fd,follow_symlinks=False)
        finally:
            os.unlink(tmp,dir_fd=fd)
        return final_id,size


def _verify_job_output(path,frame_count):
    """Verify the exact private render's stream contract before any publication."""
    try:
        if not 0<path.stat().st_size<=MAX_OUTPUT_BYTES:
            raise ValueError
        with path.with_suffix('.output-probe.json').open('x+b') as ffout:
            subprocess.run([FFPROBE,'-v','error','-max_alloc','67108864',
                '-protocol_whitelist','file','-f','mov','-enable_drefs','0','-use_absolute_path','0',
                '-count_packets','-show_entries',
                'stream=codec_type,codec_name,width,height,avg_frame_rate,duration,nb_read_packets',
                '-of','json',str(path)],stdin=subprocess.DEVNULL,stdout=ffout,stderr=subprocess.DEVNULL,
                timeout=PROBE_TIMEOUT,check=True)
            ffout.seek(0)
            raw=ffout.read(8193)
        if len(raw)>8192:raise ValueError
        streams=json.loads(raw)['streams']
        video=[s for s in streams if s['codec_type']=='video']
        audio=[s for s in streams if s['codec_type']=='audio']
        if len(streams)!=2 or len(video)!=1 or len(audio)!=1 or audio[0]['codec_name']!='aac':
            raise ValueError
        v=video[0]
        if ((v['codec_name'],v['width'],v['height'])!=('h264',1280,720)
            or Fraction(v['avg_frame_rate'])!=30 or int(v['nb_read_packets'])!=frame_count
            or abs(Fraction(v['duration'])-Fraction(frame_count,30))>=Fraction(1,60)):
            raise ValueError
    except (OSError,subprocess.SubprocessError,KeyError,TypeError,ValueError,ZeroDivisionError):
        raise ReadFault('RENDER_OUTPUT_VERIFICATION_FAILED') from None


def _verify_job_hd_output(path,frame_count):
    """Decode the whole bounded native HD result; AAC trailing padding is not content."""
    try:
        if not 1<=frame_count<=PRIVATE_MP4_1080_FRAMES or not 0<path.stat().st_size<=MAX_OUTPUT_BYTES:
            raise ValueError
        with path.with_suffix('.output-probe.json').open('x+b') as ffout:
            child=subprocess.run([FFPROBE,'-v','error','-threads','1','-max_alloc','67108864',
                '-protocol_whitelist','file','-f','mov','-enable_drefs','0','-use_absolute_path','0',
                '-show_streams','-show_frames','-show_entries',
                'stream=index,codec_type,codec_name,profile,codec_tag_string,pix_fmt,width,height,avg_frame_rate,'
                'time_base,start_pts,duration_ts,nb_frames,sample_rate,channels,channel_layout:'
                'frame=media_type,stream_index,best_effort_timestamp,duration,nb_samples,pix_fmt',
                '-of','json',str(path)],stdin=subprocess.DEVNULL,stdout=ffout,stderr=subprocess.PIPE,
                timeout=PROBE_TIMEOUT,check=True)
            ffout.seek(0)
            raw=ffout.read(32769)
        if child.stderr or len(raw)>32768:raise ValueError
        probe=json.loads(raw)
        streams=probe['streams']
        video=[s for s in streams if s['codec_type']=='video']
        audio=[s for s in streams if s['codec_type']=='audio']
        if len(streams)!=2 or len(video)!=1 or len(audio)!=1:raise ValueError
        v,a=video[0],audio[0]
        tb=Fraction(v['time_base']);period=Fraction(1,30);wanted=1600*frame_count
        if ((v['codec_name'],v['codec_tag_string'],v['pix_fmt'],v['width'],v['height'])!=('h264','avc1','yuv420p',1920,1080)
            or tb<=0 or Fraction(v['avg_frame_rate'])!=30 or v['start_pts']!=0
            or int(v['nb_frames'])!=frame_count or tb*v['duration_ts']!=period*frame_count
            or (a['codec_name'],a['profile'],a['sample_rate'],a['channels'],a.get('channel_layout'),
                a['time_base'],a['start_pts'],a['duration_ts'])!=('aac','LC','48000',2,'stereo','1/48000',0,wanted)):
            raise ValueError
        picture=sample=0
        for f in probe['frames']:
            if f['media_type']=='video' and f['stream_index']==v['index']:
                if (f['pix_fmt']!='yuv420p' or tb*f['best_effort_timestamp']!=picture*period
                    or tb*f['duration']!=period):raise ValueError
                picture+=1
            elif f['media_type']=='audio' and f['stream_index']==a['index']:
                if (f['best_effort_timestamp']!=sample or not 1<=f['nb_samples']<=1024
                    or f['duration']!=min(f['nb_samples'],wanted-sample)):raise ValueError
                sample+=f['nb_samples']
            else:raise ValueError
        if picture!=frame_count or not wanted<=sample<wanted+1024:raise ValueError
    except (OSError,subprocess.SubprocessError,KeyError,TypeError,ValueError,ZeroDivisionError):
        raise ReadFault('RENDER_OUTPUT_VERIFICATION_FAILED') from None


def _verify_job_prores_output(path,frame_count,*,preset=PRORES422_PRESET):
    """Read back every decoded picture and PCM sample timestamp in local MOV."""
    try:
        if not 1<=frame_count<=PRIVATE_PRORES_RANGE_FRAMES[preset] or not 0<path.stat().st_size<=MAX_OUTPUT_BYTES:
            raise ValueError
        with path.with_suffix('.output-probe.json').open('x+b') as ffout:
            child=subprocess.run([FFPROBE,'-v','error','-max_alloc','67108864',
                '-protocol_whitelist','file','-f','mov','-enable_drefs','0','-use_absolute_path','0',
                '-show_streams','-show_frames','-show_entries',
                'stream=index,codec_type,codec_name,profile,codec_tag_string,pix_fmt,width,height,avg_frame_rate,'
                'time_base,start_pts,duration_ts,nb_frames,sample_rate,channels,channel_layout,bits_per_sample:'
                'frame=media_type,stream_index,best_effort_timestamp,duration,nb_samples,pix_fmt',
                '-of','json',str(path)],stdin=subprocess.DEVNULL,stdout=ffout,stderr=subprocess.PIPE,
                timeout=PROBE_TIMEOUT,check=True)
            ffout.seek(0)
            raw=ffout.read(65537)
        if child.stderr or len(raw)>65536:raise ValueError
        probe=json.loads(raw)
        streams=probe['streams']
        video=[s for s in streams if s['codec_type']=='video']
        audio=[s for s in streams if s['codec_type']=='audio']
        if len(streams)!=2 or len(video)!=1 or len(audio)!=1:raise ValueError
        v,a=video[0],audio[0]
        tb=Fraction(v['time_base']);period=Fraction(1,30)
        alpha=preset==PRORES4444_ALPHA_PRESET
        profile,tag,formats=(('4444','ap4h',{'yuva444p12le','yuva444p10le'}) if alpha else
                             ('Standard','apcn',{'yuv422p10le'}))
        if ((v['codec_name'],v['profile'],v['codec_tag_string'],v['width'],v['height'])
                !=('prores',profile,tag,1280,720) or v['pix_fmt'] not in formats
            or tb<=0 or Fraction(v['avg_frame_rate'])!=30 or v['start_pts']!=0
            or int(v['nb_frames'])!=frame_count or tb*v['duration_ts']!=period*frame_count
            or (a['codec_name'],a['sample_rate'],a['channels'],a.get('channel_layout'),a['bits_per_sample'],
                a['time_base'],a['start_pts'],a['duration_ts'])
                !=('pcm_s24le','48000',2,'stereo',24,'1/48000',0,frame_count*1600)):
            raise ValueError
        picture_count=sample_count=0
        for f in probe['frames']:
            if f['media_type']=='video' and f['stream_index']==v['index']:
                if (f['pix_fmt']!=v['pix_fmt'] or tb*f['best_effort_timestamp']!=picture_count*period
                        or tb*f['duration']!=period):raise ValueError
                picture_count+=1
            elif f['media_type']=='audio' and f['stream_index']==a['index']:
                if (f['best_effort_timestamp']!=sample_count or f['nb_samples']<=0
                        or f['duration']!=f['nb_samples']):raise ValueError
                sample_count+=f['nb_samples']
            else:raise ValueError
        if (picture_count,sample_count)!=(frame_count,frame_count*1600):raise ValueError
    except (OSError,subprocess.SubprocessError,KeyError,TypeError,ValueError,ZeroDivisionError):
        raise ReadFault('RENDER_OUTPUT_VERIFICATION_FAILED') from None


def _verify_job_wav_output(path,frame_count):
    """Validate actual opaque PCM24 stereo WAV, down to exact sample duration."""
    try:
        if not 0<path.stat().st_size<=MAX_OUTPUT_BYTES:
            raise ValueError
        with path.with_suffix('.output-probe.json').open('x+b') as ffout:
            subprocess.run([FFPROBE,'-v','error','-max_alloc','67108864',
                '-protocol_whitelist','file','-f','wav',
                '-show_entries','stream=codec_type,codec_name,sample_rate,channels,bits_per_sample,time_base,duration_ts',
                '-of','json',str(path)],stdin=subprocess.DEVNULL,stdout=ffout,stderr=subprocess.DEVNULL,
                timeout=PROBE_TIMEOUT,check=True)
            ffout.seek(0)
            raw=ffout.read(8193)
        if len(raw)>8192:raise ValueError
        expected={'codec_type':'audio','codec_name':'pcm_s24le','sample_rate':'48000','channels':2,
                  'bits_per_sample':24,'time_base':'1/48000','duration_ts':frame_count*1600}
        streams=json.loads(raw)['streams']
        if len(streams)!=1 or any(streams[0].get(key)!=value for key,value in expected.items()):
            raise ValueError
    except (OSError,subprocess.SubprocessError,KeyError,TypeError,ValueError):
        raise ReadFault('RENDER_OUTPUT_VERIFICATION_FAILED') from None


def _verify_job_frame_png(archive_path,image_path,start_frame):
    """Copy exactly one verified private app-generated archive entry, not a user ZIP."""
    try:
        if not 0<archive_path.stat().st_size<=MAX_FRAME_PNG_BYTES+4096:
            raise ValueError
        with ZipFile(archive_path,'r',allowZip64=False) as archive:
            entries=archive.infolist()
            if len(entries)!=1:raise ValueError
            info=entries[0]
            if (info.filename!=png_sequence.filename(start_frame) or info.compress_type!=ZIP_STORED
                or info.compress_size!=info.file_size or not 33<=info.file_size<=MAX_FRAME_PNG_BYTES
                or info.flag_bits&1):
                raise ValueError
            # Reading to EOF also checks CRC. Never extract by filename.
            with archive.open(info,'r') as src,image_path.open('xb') as target:
                _copy_bytes(src,target,info.file_size,MAX_FRAME_PNG_BYTES)
        with image_path.with_suffix('.output-probe.json').open('x+b') as ffout:
            subprocess.run([FFPROBE,'-v','error','-max_alloc','67108864',
                '-protocol_whitelist','file','-f','png_pipe','-count_frames','-show_entries',
                'stream=codec_name,codec_type,width,height,pix_fmt,nb_read_frames','-of','json',str(image_path)],
                stdin=subprocess.DEVNULL,stdout=ffout,stderr=subprocess.DEVNULL,timeout=PROBE_TIMEOUT,check=True)
            ffout.seek(0)
            raw=ffout.read(8193)
        if len(raw)>8192:raise ValueError
        streams=json.loads(raw)['streams']
        expected={'codec_name':'png','codec_type':'video','width':1280,'height':720,
                  'pix_fmt':'rgba','nb_read_frames':'1'}
        if len(streams)!=1 or any(streams[0].get(key)!=value for key,value in expected.items()):
            raise ValueError
    except (BadZipFile,OSError,subprocess.SubprocessError,KeyError,TypeError,ValueError):
        raise ReadFault('RENDER_OUTPUT_VERIFICATION_FAILED') from None


class ApprovedRangeRenderJobStore(ApprovedRangeRenderStore):
    """One bounded approved worker; cancellation and publication are mutually exclusive."""

    limits=JOB_LIMITS
    allowed_presets=frozenset(JOB_FORMATS)

    def __init__(self,data_root,approval):
        if approval[3]==APPROVED_MP4_1080:self.limits=HD_LIMITS
        self._worker=None
        self._job_id=None
        self._state=None
        self._cancel_requested=False
        self._stop_requested=False
        super().__init__(data_root,approval)

    def close(self):
        with self._lock:
            self._stop_requested=True
            if self._state in ('queued','staging','encoding','verifying','cancelling'):
                self._request_cancel()
            worker=self._worker
        # Source and final probes have wall limits. The native encoder has its
        # own deadline and the existing child stop path (terminate then kill).
        if worker is not None:worker.join()
        super().close()

    def _response(self):
        pid,start,end,preset,revision=self.approval
        percent=None
        if self._state=='encoding':
            import server
            with server.LOCK:
                native=server.TASKS.get(self._job_id,{})
                percent=max(0,min(98,native.get('percent',0)))
        elif self._state=='verifying':percent=99
        elif self._state=='published':percent=100
        elif self._state in ('queued','staging'):percent=0
        return {'ok':True,'kind':'approved_range_render_job','projectId':pid,'revision':revision,
                'jobId':self._job_id,'startFrame':start,'endFrameExclusive':end,'preset':preset,
                'state':self._state,'percent':percent,
                'failureCode':self._failure,'receipt':dict(self._receipt) if self._receipt else None}

    def start_approved_range_render_job(self,project_id,start_frame,end_frame_exclusive,preset,expected_revision):
        self._require_approved_request(project_id,start_frame,end_frame_exclusive,preset,expected_revision)
        import server
        with self._lock:
            if self.used or self._stop_requested:raise ReadFault('APPROVAL_ALREADY_USED')
            project=self._current_approved_project(project_id,expected_revision)
            self._job_id=uuid4().hex
            with server.LOCK:
                server.TASKS[self._job_id]={'state':'queued','percent':0}
            self.used=True
            self._state='queued'
            self._failure=None
            self._worker=threading.Thread(target=self._run_job,args=(project,),name='cut-mcp-approved-render')
            try:
                self._worker.start()
            except RuntimeError:
                with server.LOCK:
                    server.TASKS.pop(self._job_id,None)
                self._state='failed'
                self._worker=None
                self._failure='LOCAL_RENDER_JOB_UNAVAILABLE'
            return self._response()

    def _require_job(self,job_id):
        if self._job_id is None or job_id!=self._job_id:raise ReadFault('RENDER_JOB_NOT_FOUND')

    def get_approved_range_render_job(self,project_id,start_frame,end_frame_exclusive,preset,expected_revision,job_id):
        self._require_approved_request(project_id,start_frame,end_frame_exclusive,preset,expected_revision)
        with self._lock:
            self._require_job(job_id)
            return self._response()

    def _request_cancel(self):
        import server
        if self._state in ('queued','staging','encoding','verifying'):
            self._cancel_requested=True
            self._state='cancelling'
            server.cancel_render({'id':self._job_id})

    def cancel_approved_range_render_job(self,project_id,start_frame,end_frame_exclusive,preset,expected_revision,job_id):
        self._require_approved_request(project_id,start_frame,end_frame_exclusive,preset,expected_revision)
        with self._lock:
            self._require_job(job_id)
            self._request_cancel()
            return self._response()

    def _checkpoint(self,state=None):
        with self._lock:
            if self._cancel_requested:raise ReadFault('RENDER_JOB_CANCELLED')
            if state:self._state=state

    def _run_job(self,project):
        import server
        pid,start,end,preset,revision=self.approval
        failure='LOCAL_RENDER_FAILED'
        try:
            self._checkpoint('staging')
            with tempfile.TemporaryDirectory(prefix='cut-mcp-render-job-',dir='/tmp') as tmp:
                stage=Path(tmp)
                assets=self._stage_inputs(project['assets'],stage,self._checkpoint)
                plan=plan_range_render(project,{'projectId':pid,'expectedRevision':revision,
                    'startFrame':start,'endFrameExclusive':end,'preset':PRORES422_PRESET if preset==PRORES422_PRESET else 'mp4'},verified_asset_ids=set(assets))
                if not plan['ok']:raise ReadFault(plan['error']['code'])
                # Same trusted layout/inventory planner; WAV adds a distinct
                # audibility prerequisite and the native audio-only preset.
                if (preset==WAV_PCM24_PRESET or self._native_render_options()) and not plan['potentialAudioClipCount']:
                    raise ReadFault('RENDER_AUDIO_RANGE_EMPTY')
                if preset in (FRAME_PNG_PRESET,PRORES4444_ALPHA_PRESET,APPROVED_MP4_1080) and not plan['potentialVisualClipCount']:
                    raise ReadFault('RENDER_PICTURE_RANGE_EMPTY')
                with self._lock:
                    self._current_approved_project(pid,revision)
                self._checkpoint('encoding')
                output=stage/('rendered'+JOB_FORMATS[preset])
                staging=stage/'rendered-frame.zip' if preset==FRAME_PNG_PRESET else output
                self._encode_with_token(project,assets,(start,end),staging,self._job_id)
                self._checkpoint('verifying')
                if preset==FRAME_PNG_PRESET:
                    _verify_job_frame_png(staging,output,start)
                elif preset==APPROVED_MP4_1080:
                    _verify_job_hd_output(output,end-start)
                elif preset in PRIVATE_PRORES_RANGE_FRAMES:
                    _verify_job_prores_output(output,end-start,preset=preset)
                else:
                    verifier=_verify_job_wav_output if preset==WAV_PCM24_PRESET else _verify_job_output
                    verifier(output,end-start)
                with self._lock:
                    if self._cancel_requested:raise ReadFault('RENDER_JOB_CANCELLED')
                    output_id,size=self._publish(output,pid,revision)
                    self._receipt={'outputId':output_id,'sizeBytes':size}
                    self._state='published'
        except ReadFault as exc:
            failure=str(exc)
        except OSError:
            failure='LOCAL_RENDER_IO_FAILED'
        finally:
            with self._lock:
                with server.LOCK:
                    server.TASKS.pop(self._job_id,None)
                if self._state!='published':
                    self._state='cancelled' if self._cancel_requested else 'failed'
                    self._failure=None if self._cancel_requested else failure


class ApprovedLoudnessRenderJobStore(ApprovedRangeRenderJobStore):
    """Separate operator mode: normalization policy is part of the exact approval."""

    limits=RenderProofLimits(project_frames=360,range_frames=180,asset_seconds=8)
    allowed_presets=frozenset(('mp4',))

    def __init__(self,data_root,approval,target,true_peak):
        from loudness_export import PEAKS, TARGETS
        if type(target) is not int or target not in TARGETS or type(true_peak) is not int or true_peak not in PEAKS:
            raise ReadFault('INVALID_RENDER_APPROVAL')
        self.target=target
        self.true_peak=true_peak
        super().__init__(data_root,approval)

    def _native_render_options(self):
        return {'loudness_target':self.target,'loudness_peak':self.true_peak}

    def _response(self):
        return {**super()._response(),'loudnessTargetLUFS':self.target,'maximumTruePeakDBTP':self.true_peak}
