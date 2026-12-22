"""Explicit passthrough lane for a single complete, already verified SDR copy."""
import json
import subprocess
from fractions import Fraction

import hdr_color

PRESET = 'rec709Copy'
PROJECT = 'Rec.709 원본 보존은 해상도와 프레임 속도가 같은 PQ 변환 SDR 사본 한 클립 전체만 지원해요. 자르기·효과·합성·음량 수정은 기본 내보내기를 사용하세요.'
SETTINGS = 'Rec.709 원본 보존에서는 구간과 내보내기 설정 변경을 지원하지 않아요.'
SOURCE = 'Rec.709 원본 보존에 필요한 영상의 색상 태그 또는 프레임 타이밍을 확인하지 못했어요.'
OUTPUT = '출력의 Rec.709 태그와 스트림 타이밍이 유지되지 않아 파일을 내보내지 않았어요.'

NEUTRAL = dict(x=.5, y=.5, scale=1, opacity=1, rotation=0, volume=1, brightness=0,
               cropLeft=0, cropRight=0, cropTop=0, cropBottom=0, maskShape='none',
               maskFeather=0, maskInvert=False, maskX=.5, maskY=.5, maskWidth=.7,
               maskHeight=.7, contrast=1, saturation=1, fadeIn=0, fadeOut=0,
               audioFadeIn=0, audioFadeOut=0, endX=None, endY=None)
CLIP_KEYS = set(NEUTRAL) | {'id','trackId','kind','start','duration','sourceIn','assetId'}


def choose(project, request, path, read_asset):
    if path != '/api/render' or any(request.get(k) is not None for k in (
            'outputSize','outputFps','videoBitrateKbps','audioBitrateKbps','loudnessTarget','loudnessPeak'
            )) or request.get('encodeAcceleration','auto') != 'auto':
        raise ValueError(SETTINGS)
    if len(project['clips']) != 1:
        raise ValueError(PROJECT)
    clip = project['clips'][0]
    track = next(t for t in project['tracks'] if t['id'] == clip['trackId'])
    if (clip['kind'] != 'video' or track['muted'] or clip['start'] or clip['sourceIn']
            or track.get('audioGainDb') or any(t.get('audioSolo') for t in project['tracks'])
            or set(clip) - CLIP_KEYS or any(clip.get(k) != val for k,val in NEUTRAL.items())):
        raise ValueError(PROJECT)
    a, p = read_asset(clip['assetId'])
    color = a.get('colorConversion', {})
    if (a.get('type') != 'video' or color.get('mode') != hdr_color.MODE
            or hdr_color.key(color.get('input', {})) != hdr_color.PQ
            or hdr_color.key(a.get('sourceColor', {})) != hdr_color.SDR
            or p.suffix.lower() != '.mp4' or (a.get('width'),a.get('height')) != (project['width'],project['height'])
            or abs(clip['duration'] - a.get('duration',0)) > 1e-6):
        raise ValueError(PROJECT)
    return clip['assetId'], project['fps'], round(clip['duration'] * project['fps']), (project['width'], project['height'])


def verify(filepath, spec, ffprobe, file_input):
    _, fps, count, dims = spec
    command = [ffprobe, '-v','error',*file_input('.mp4')]
    try:
        def probe(*args):
            result = subprocess.run([*command,*args,'-of','json',str(filepath)],
                                    capture_output=True, check=True, timeout=15)
            return json.loads(result.stdout)
        streams = probe('-show_streams')['streams']
        v = streams[0]
        if (len(streams) not in (1,2) or any(s.get('codec_type') != k for s,k in zip(streams,('video','audio')))
                or v.get('codec_name') != 'h264' or hdr_color.key(v) != hdr_color.SDR or hdr_color.hdr_flag(v)
                or (v.get('width'),v.get('height')) != dims
                or v.get('sample_aspect_ratio','1:1') not in ('1:1','N/A')
                or v.get('side_data_list') or Fraction(v['start_pts'])*Fraction(v['time_base']) != 0
                or Fraction(v['duration_ts'])*Fraction(v['time_base']) != Fraction(count,fps)):
            raise ValueError(SOURCE)
        a = streams[1] if len(streams)==2 else None
        if a and (a.get('codec_name')!='aac' or a.get('channels') not in (1,2)
                  or Fraction(a['start_pts'])*Fraction(a['time_base']) != 0
                  or Fraction(a['duration_ts'])*Fraction(a['time_base']) != Fraction(count,fps)):
            raise ValueError(SOURCE)
        frames = probe('-select_streams','v:0','-show_frames','-show_entries',
                       'frame=best_effort_timestamp,color_range,color_space,color_primaries,color_transfer,pix_fmt:frame_side_data=side_data_type')['frames']
        timebase = Fraction(v['time_base'])
        if len(frames)!=count or any(
            Fraction(f['best_effort_timestamp'])*timebase!=Fraction(i,fps)
            or hdr_color.key(f)!=hdr_color.SDR or hdr_color.hdr_flag(f) for i,f in enumerate(frames)):
            raise ValueError(SOURCE)
        return None if not a else (a.get('sample_rate'),a.get('channels'))
    except (OSError,subprocess.SubprocessError,ValueError,KeyError,IndexError,TypeError,ZeroDivisionError) as e:
        raise ValueError(SOURCE) from e
