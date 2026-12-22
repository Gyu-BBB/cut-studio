"""Closed HDR10 packet and decoded PCM trim with an independent decoded frame proof."""

from fractions import Fraction
import re
import subprocess

import hdr10_copy
import rec709_export

PRESET='hdr10SourceTrim'
MAX_SOURCE_FRAMES=120
SETTINGS='HDR10 키프레임 구간에서는 타임라인의 클립을 자른 뒤 내보내세요. 별도 구간·출력 설정은 지원하지 않아요.'
PROJECT='HDR10 키프레임 구간은 4초 이하의 720p30 원본 한 클립과 편집 효과 없는 구간만 지원해요.'
BOUNDARY='HDR10 구간 시작을 키프레임에 맞춰 주세요. 재정렬되는 B 프레임이나 검증되지 않은 음성 시간축이 있는 원본은 지원하지 않아요.'
OUTPUT='선택한 HDR10 원본 구간을 프레임과 메타데이터 손실 없이 저장하지 못했어요.'


def choose(project,request,path,read_asset):
    if (path!='/api/render' or request.get('stemsMasterReference')
            or request.get('encodeAcceleration','auto')!='auto'
            or any(request.get(k) is not None for k in (
                'outputSize','outputFps','videoBitrateKbps','audioBitrateKbps','loudnessTarget','loudnessPeak'))):
        raise ValueError(SETTINGS)
    if ((project['width'],project['height'],project['fps'])!=(*hdr10_copy.DIMS,hdr10_copy.FPS)
            or project.get('trackAdjustment') or project.get('trackColorAdjustment') or len(project['clips'])!=1):
        raise ValueError(PROJECT)
    clip=project['clips'][0]
    track=next(t for t in project['tracks'] if t['id']==clip['trackId'])
    if (clip['kind']!='video' or clip['start'] or track['muted'] or track.get('audioGainDb')
            or any(t.get('audioSolo') for t in project['tracks'])
            or set(clip)-rec709_export.CLIP_KEYS or any(clip.get(k)!=v for k,v in rec709_export.NEUTRAL.items())):
        raise ValueError(PROJECT)
    a,p=read_asset(clip['assetId'])
    native=a.get('nativeHdr10',{})
    total=native.get('frameCount')
    start,count=[round(clip[x]*hdr10_copy.FPS) for x in ('sourceIn','duration')]
    if (type(total) is not int or not 1<=total<=MAX_SOURCE_FRAMES or not 0<=start<start+count<=total
            or a.get('type')!='video' or p.suffix.lower()!='.mp4'
            or (a.get('width'),a.get('height'))!=hdr10_copy.DIMS or (start==0 and count==total)):
        raise ValueError(PROJECT)
    return clip['assetId'],start,count,total


def sound_ok(audio):
    if audio is None:return True
    rate,channels,layout,duration,rows=audio
    if str(rate)!='48000' or (channels,layout) not in ((1,'mono'),(2,'stereo')):
        return False
    cursor=0
    for i,(_,pts,dts,length,side) in enumerate(rows):
        if pts!=dts or length<=0:return False
        if i==0:
            if (pts!=-Fraction(1024,48000) or length!=Fraction(1024,48000) or side!=[
                {'side_data_type':'Skip Samples','skip_samples':1024,'discard_padding':0}]):
                return False
        else:
            if pts!=cursor or side or length>Fraction(1024,48000):return False
            if i!=len(rows)-1 and length!=Fraction(1024,48000):return False
            cursor+=length
    return cursor==duration


def pcm_ok(audio,source_audio,duration):
    if not audio or audio[:3]!=source_audio[:3] or audio[3]!=duration:
        return False
    cursor=0
    for _,pts,dts,length,side in audio[4]:
        if (pts!=cursor or dts!=pts or length<=0 or side or (length*48000).denominator!=1):
            return False
        cursor+=length
    return cursor==duration


def starts(info,*,allow_audio=False):
    packets=info['packets']
    duration=Fraction(1,hdr10_copy.FPS)
    if ((not sound_ok(info['audio']) if allow_audio else info['audio'] is not None) or len(packets)>MAX_SOURCE_FRAMES
            or any(p!=i*duration or d!=p or length!=duration for i,(_,p,d,length,_) in enumerate(packets))):
        return []
    return [i for i,p in enumerate(packets) if p[-1].startswith('K')]


def trimmed_info(info,start,count,*,allow_audio=False):
    packets=info['packets']
    duration=Fraction(1,hdr10_copy.FPS)
    if not 0<=start<start+count<=len(packets) or start not in starts(info,allow_audio=allow_audio):
        raise ValueError(BOUNDARY)
    offset=Fraction(start,hdr10_copy.FPS)
    return {**info,'frames':count,'duration':count*duration,
            'packets':tuple((digest,p-offset,d-offset,m,flag) for digest,p,d,m,flag in packets[start:start+count])}


def command(ffmpeg,source,output,info,start,count,file_input,pcm=None,*,video_only=False):
    ticks=Fraction(start*info['scale'],hdr10_copy.FPS)
    if ticks.denominator!=1:
        raise ValueError(BOUNDARY)
    # Packet selector changes no payload bytes. Input already has exactly
    # one presentation-ordered video packet per frame, verified separately.
    selector=f"noise=amount=0:drop='lt(n,{start})+gte(n,{start+count})',setts=pts=PTS-{ticks.numerator}:dts=DTS-{ticks.numerator}"
    args=hdr10_copy.command(ffmpeg,source,output,info,file_input)
    if pcm is None:return args[:-1]+(['-an'] if video_only else [])+['-bsf:v',selector,args[-1]]
    _,channels,layout,_,_=info['audio']
    at=args.index('-map')
    return args[:at]+['-f','f32le','-ar','48000','-ac',str(channels),'-channel_layout',layout,'-i',str(pcm),
             '-map','0:v:0','-map','1:a:0','-c:v','copy','-c:a','pcm_f32le',*args[at+6:-1],'-bsf:v',selector,args[-1]]


def decode_pcm(path,ffmpeg,file_input,channels,duration,*,allow_tail=False):
    # Decode from source zero to retain AAC priming and take the exact
    # sample interval from the resulting float PCM, never re-encode AAC.
    n=duration*48000
    if n.denominator!=1 or not 0<n<=MAX_SOURCE_FRAMES*1600:raise ValueError(OUTPUT)
    cmd=[ffmpeg,'-v','error','-nostdin','-xerror','-threads','1',*file_input('.mp4'),
         '-enable_drefs','0','-use_absolute_path','0','-i',str(path),'-map','0:a:0','-vn',
         '-c:a','pcm_f32le','-threads','1','-f','f32le','pipe:1']
    try:
        result=subprocess.run(cmd,capture_output=True,check=True,timeout=10)
        size=int(n)*channels*4
        if result.stderr or not size<=len(result.stdout)<=size+(1023*channels*4 if allow_tail else 0):
            raise ValueError(OUTPUT)
        return result.stdout[:size]
    except (OSError,subprocess.SubprocessError) as exc:
        raise ValueError(OUTPUT) from exc


def decoded_hashes(path,ffmpeg,file_input,start,count):
    cmd=[ffmpeg,'-v','error','-nostdin','-xerror','-threads','2',*file_input('.mp4'),
         '-enable_drefs','0','-use_absolute_path','0','-i',str(path),
         '-map','0:v:0','-an','-vf',f'trim=start_frame={start}:end_frame={start+count}',
         '-pix_fmt','yuv420p10le','-c:v','rawvideo','-fps_mode','passthrough','-threads','1',
         '-hash','sha256','-f','framehash','pipe:1']
    try:
        decoded=subprocess.run(cmd,capture_output=True,check=True,timeout=15)
        frames=tuple(line.rsplit(b',',1)[-1].strip() for line in decoded.stdout.splitlines() if line.strip() and not line.startswith(b'#'))
        if decoded.stderr or len(frames)!=count or any(not re.fullmatch(b'[0-9a-f]{64}',x) for x in frames):
            raise ValueError(OUTPUT)
        return frames
    except (OSError,subprocess.SubprocessError) as exc:
        raise ValueError(OUTPUT) from exc
