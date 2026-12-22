"""Exact full-clip HDR10 Main10 MP4 lane; ordinary project preview remains SDR."""

import hashlib
import json
from fractions import Fraction
from math import lcm
import os
import re
import stat
import subprocess
import threading

import hdr_color
import pq_hdr10
import rec709_export
from hlg_container import plain_visual_entry, UnsupportedHLGContainer

MODE='pq-hdr10-retain-with-sdr-v1'
PRESET='hdr10SourceCopy'
ROOT='hdr10-originals'
MAX_SIZE=48*1024**2
MAX_ARCHIVE=512*1024**2
DIMS=(1280,720)
FPS=30
LOCK=threading.BoundedSemaphore(1)
SETTINGS='HDR10 원본 내보내기는 구간이나 출력 설정 변경을 지원하지 않아요.'
PROJECT='HDR10 원본 내보내기는 편집하지 않은 720p30 HDR10 보존 클립 전체 하나만 지원해요.'
SOURCE='정적 HDR10 Main10 MP4와 정확한 720p30 영상·AAC 시간 정보를 확인하지 못했어요.'
OUTPUT='HDR10 영상·음성 또는 표시 정보가 원본과 달라 파일을 저장하지 않았어요.'


def choose(project,request,path,read_asset):
    if request.get('stemsMasterReference') or path!='/api/render':
        raise ValueError(SETTINGS)
    if (project['width'],project['height'],project['fps'])!=(*DIMS,FPS) or project.get('trackAdjustment') or project.get('trackColorAdjustment'):
        raise ValueError(PROJECT)
    try:
        spec=rec709_export.choose(project,request,path,read_asset)
    except ValueError as exc:
        raise ValueError(SETTINGS if str(exc)==rec709_export.SETTINGS else PROJECT) from exc
    asset,_=read_asset(spec[0])
    native=asset.get('nativeHdr10')
    if not isinstance(native,dict) or native.get('frameCount')!=spec[2]:
        raise ValueError(PROJECT)
    return spec


def digest(path):
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    with os.fdopen(fd,'rb') as source:
        st=os.fstat(source.fileno())
        if not stat.S_ISREG(st.st_mode) or not 0<st.st_size<=MAX_SIZE:
            raise ValueError(SOURCE)
        return hashlib.file_digest(source,'sha256').hexdigest()


def locate(root,asset):
    ident=asset.get('id','')
    registration=asset.get('nativeHdr10')
    if not re.fullmatch(r'[a-f0-9]{32}',ident) or not isinstance(registration,dict) or root.is_symlink():
        raise ValueError(SOURCE)
    source=root/(ident+'.mp4')
    if digest(source)!=registration.get('digest'):
        raise ValueError(SOURCE)
    return source


def inspect(path,ffprobe,file_input,*,pcm=False,edited_crop=False):
    def probe(*args):
        job=subprocess.run([ffprobe,'-v','error','-threads','1',*file_input('.mp4'),
             '-enable_drefs','0','-use_absolute_path','0',*args,'-of','json',str(path)],
             capture_output=True,check=True,timeout=12)
        if job.stderr or len(job.stdout)>4*1024**2:raise ValueError(SOURCE)
        return json.loads(job.stdout)
    try:
        plain_visual_entry(path)
        raw=probe('-show_streams','-show_format','-show_data_hash','sha256')
        streams=raw['streams']
        v=streams[0]
        audio=streams[1:]
        if ([s['codec_type'] for s in streams] not in (['video'],['video','audio'])
                or not {'mov','mp4'}<=set(raw['format']['format_name'].split(','))
                or Fraction(raw['format']['start_time'])!=0
                or not 0<Fraction(raw['format']['duration'])<=30
                or (v.get('width'),v.get('height'))!=DIMS or v.get('codec_tag_string')!='hvc1'
                or hdr_color.key(v)!=hdr_color.PQ
                or pcm and not audio or audio and (audio[0].get('codec_name')!=('pcm_f32le' if pcm else 'aac') or audio[0].get('channels') not in (1,2)
                              or str(audio[0].get('sample_rate')) not in ('44100','48000'))):
            raise ValueError(SOURCE)
        frames=probe('-select_streams','v:0','-show_frames','-show_entries',
                     'frame=best_effort_timestamp,key_frame,width,height,color_range,color_space,color_primaries,color_transfer,pix_fmt,interlaced_frame'+pq_hdr10.SIDEDATA_QUERY)['frames']
        scale,pts,duration=hdr_color._clock(v,frames)
        n=len(pts)
        if (duration!=Fraction(n,FPS) or not frames[0]['key_frame']
                or any(t!=Fraction(i,FPS) or hdr_color.key(f)!=hdr_color.PQ or (f['width'],f['height'])!=DIMS
                       for i,(f,t) in enumerate(zip(frames,pts)))):
            raise ValueError(SOURCE)
        mastering=pq_hdr10.verify(v,frames,allow_unknown=edited_crop)
        if not mastering:
            raise ValueError(SOURCE)
        half=Fraction(1,scale)
        raw_packets=probe('-select_streams','v:0','-show_packets','-show_entries',
                          'packet=data_hash,pts,dts,duration,flags','-show_data_hash','sha256')['packets']
        if len(raw_packets)!=n:
            raise ValueError(SOURCE)
        packets=tuple((p['data_hash'],*(int(p[k])*half for k in ('pts','dts','duration')),p['flags'])
                      for p in raw_packets)
        sound=hdr_color._audio_clock(audio,path,'.mp4',ffprobe,file_input)
        if sound and sound[3]!=duration:
            raise ValueError(SOURCE)
        mux=lcm(scale,int(audio[0]['sample_rate'])) if audio else scale
        if mux>1_000_000_000:
            raise ValueError(SOURCE)
        return {'frames':n,'scale':scale,'mux':mux,'duration':duration,'mastering':mastering,
                'codecHash':v['extradata_hash'],'packets':packets,'audio':sound,
                'audioCodecHash':audio[0].get('extradata_hash') if pcm and audio else audio[0]['extradata_hash'] if audio else None}
    except (ValueError, OSError, subprocess.SubprocessError, UnsupportedHLGContainer,
            KeyError, TypeError, IndexError, ZeroDivisionError) as exc:
        raise ValueError(SOURCE) from exc


def command(ffmpeg,source,output,info,file_input):
    return [ffmpeg,'-hide_banner','-loglevel','error','-nostdin','-xerror','-copyts',
            *file_input('.mp4'),'-enable_drefs','0','-use_absolute_path','0','-i',str(source),
            '-map','0:v:0','-map','0:a:0?','-c','copy','-map_metadata','-1','-map_chapters','-1',
            '-video_track_timescale',str(info['scale']),'-movie_timescale',str(info['mux']),
            '-avoid_negative_ts','disabled','-use_editlist','1','-movflags','+write_colr+faststart',str(output)]
