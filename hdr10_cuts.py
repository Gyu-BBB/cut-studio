"""Two or three verified native HDR10 cuts, never a project HDR compositor."""

from fractions import Fraction

import hdr10_copy
import hdr10_trim
import rec709_export

PRESET='hdr10HardCuts'
FPS=hdr10_copy.FPS
MAX_OUTPUT_FRAMES=120
MAX_TOTAL_SOURCE_FRAMES=240
SETTINGS='HDR10 컷 연결은 별도 구간이나 출력 설정 변경을 지원하지 않아요.'
AUDIO='HDR10 컷 연결은 모두 무음이거나, 같은 채널 구성의 검증된 48kHz 음성이 필요해요.'
PROJECT='HDR10 컷 연결은 같은 영상 트랙에서 빈틈 없이 연결한 720p30 클립 2~3개만 지원해요.'
MATCH='HDR10 원본의 코덱 구성, 표시 정보 또는 시간 단위가 서로 달라 컷을 연결할 수 없어요.'
OUTPUT='HDR10 컷을 선택한 프레임과 시간 그대로 연결하지 못했어요.'


def choose(project,request,path,read_asset):
    if (path!='/api/render' or request.get('stemsMasterReference')
            or request.get('encodeAcceleration','auto')!='auto'
            or any(request.get(k) is not None for k in (
                'outputSize','outputFps','videoBitrateKbps','audioBitrateKbps','loudnessTarget','loudnessPeak'))):
        raise ValueError(SETTINGS)
    clips=sorted(project['clips'],key=lambda c:c['start'])
    if ((project['width'],project['height'],project['fps'])!=(*hdr10_copy.DIMS,FPS)
            or project.get('trackAdjustment') or project.get('trackColorAdjustment')
            or not 2<=len(clips)<=3 or len({c['trackId'] for c in clips})!=1):
        raise ValueError(PROJECT)
    track=next(t for t in project['tracks'] if t['id']==clips[0]['trackId'])
    if track['muted'] or track.get('audioGainDb') or any(t.get('audioSolo') for t in project['tracks']):
        raise ValueError(PROJECT)
    cursor=0
    bounds=[]
    for clip in clips:
        if (clip['kind']!='video' or clip['start']!=cursor/FPS or set(clip)-rec709_export.CLIP_KEYS
                or any(clip.get(k)!=v for k,v in rec709_export.NEUTRAL.items())):
            raise ValueError(PROJECT)
        a,p=read_asset(clip['assetId'])
        total=a.get('nativeHdr10',{}).get('frameCount')
        start,count=[round(clip[x]*FPS) for x in ('sourceIn','duration')]
        if (type(total) is not int or not 1<=total<=hdr10_trim.MAX_SOURCE_FRAMES
                or not 0<=start<start+count<=total
                or a.get('type')!='video' or p.suffix.lower()!='.mp4' or (a.get('width'),a.get('height'))!=hdr10_copy.DIMS):
            raise ValueError(PROJECT)
        bounds.append((a['id'],start,count,total))
        cursor+=count
    if cursor>MAX_OUTPUT_FRAMES or sum(dict((aid,total) for aid,_,_,total in bounds).values())>MAX_TOTAL_SOURCE_FRAMES:
        raise ValueError(PROJECT)
    return tuple(bounds)


def common_audio(infos):
    first=infos[0]['audio']
    for info in infos:
        sound=info['audio']
        if ((first is None)!=(sound is None) or
                sound is not None and (not hdr10_trim.sound_ok(sound) or sound[:3]!=first[:3])):
            raise ValueError(AUDIO)
    return first


def combined_info(infos):
    if not 2<=len(infos)<=3:
        raise ValueError(PROJECT)
    first=infos[0]
    keys=('codecHash','mastering','scale','mux')
    common_audio(infos)
    if any(any(info[k]!=first[k] for k in keys) for info in infos):
        raise ValueError(MATCH)
    frames=0
    packets=[]
    for info in infos:
        offset=Fraction(frames,FPS)
        packets.extend((digest,p+offset,d+offset,m,flags) for digest,p,d,m,flags in info['packets'])
        frames+=info['frames']
    return {**first,'frames':frames,'duration':Fraction(frames,FPS),'packets':tuple(packets),'audio':None,'audioCodecHash':None}


def command(ffmpeg,playlist,output,info,pcm=None,layout=None):
    each=Fraction(info['scale'],FPS)
    if each.denominator!=1:
        raise ValueError(MATCH)
    exact=each.numerator
    # The concat demuxer works on generated local files only. Parts have
    # matching time base and exact verified payload. Rebase integers from N
    # rather than concatenating rounded microsecond durations.
    return [ffmpeg,'-hide_banner','-loglevel','error','-nostdin','-xerror','-copyts','-protocol_whitelist','file',
            '-f','concat','-safe','1','-auto_convert','0','-i',str(playlist),
            *(['-f','f32le','-ar','48000','-channel_layout',layout,'-i',str(pcm),'-map','0:v:0',
               '-map','1:a:0','-c:a','pcm_f32le'] if pcm is not None else ['-map','0:v:0','-an']),
            '-c:v','copy','-bsf:v',f'setts=pts=N*{exact}:dts=N*{exact}:duration={exact}',
            '-map_metadata','-1','-map_chapters','-1','-video_track_timescale',str(info['scale']),
            '-movie_timescale',str(info['mux']),'-avoid_negative_ts','disabled','-use_editlist','1',
            '-movflags','+write_colr+faststart',str(output)]
