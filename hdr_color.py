"""Explicit, bounded reference HDR to Rec.709 copies, not project HDR."""
import json
import subprocess
from fractions import Fraction
from math import lcm

import pq_hdr10

COLOR_KEYS = ('color_primaries', 'color_transfer', 'color_space', 'color_range', 'pix_fmt')
HLG = ('bt2020', 'arib-std-b67', 'bt2020nc', 'tv', 'yuv420p10le')
PQ = ('bt2020', 'smpte2084', 'bt2020nc', 'tv', 'yuv420p10le')
SDR = ('bt709', 'bt709', 'bt709', 'tv', 'yuv420p')
MODE = 'pq-bt2020-to-sdr-bt709-mobius-v1'
HLG_MODE = 'hlg-bt2020-reference-to-sdr-bt709-mobius-v1'
MODES = {MODE:PQ, HLG_MODE:HLG}
# zscale converts into linear light at 100 cd/m² reference white. These
# override peaks use the selected reference recipe, not measured MaxCLL.
_PQ_FILTER = ('zscale=matrixin=2020_ncl:primariesin=2020:transferin=smpte2084:rangein=limited:'
          'transfer=linear:range=full:npl=100,format=gbrpf32le,'
          'zscale=primaries=709:rangein=full:range=full,tonemap=mobius:param=0.3:desat=0:peak={peak},'
          'zscale=transfer=709:rangein=full:primaries=709:matrix=709:range=limited:dither=ordered,'
          'format=yuv420p,limiter=min=16:max=235:planes=1,limiter=min=16:max=240:planes=6,sidedata=mode=delete')
FILTER = _PQ_FILTER.format(peak=10)
FILTER_PQ_4000 = _PQ_FILTER.format(peak=40)


# BT.2100 HLG nominal 1000-nit display, black zero, gamma 1.2.
# agamma=0 plus specified primaries forces zimg's display-referred,
# luminance-dependent RGB OOTF, not its per-channel approximation.
HLG_FILTER=(
    'zscale=matrixin=2020_ncl:primariesin=2020:transferin=arib-std-b67:rangein=limited:'
    'transfer=linear:range=full:npl=100:agamma=0,format=gbrpf32le,'
    'zscale=primariesin=2020:transferin=linear:primaries=709:transfer=linear:rangein=full:range=full:agamma=0,'
    'tonemap=mobius:param=0.3:desat=0:peak=10,'
    'zscale=transferin=linear:transfer=709:rangein=full:primaries=709:matrix=709:range=limited:dither=ordered:agamma=0,'
    'format=yuv420p,limiter=min=16:max=235:planes=1,limiter=min=16:max=240:planes=6,sidedata=mode=delete'
)
TIMING = 'HDR 원본의 프레임과 오디오 시간 또는 길이를 정확히 보존할 수 없어요.'
HLG_SOURCE = ('HLG SDR 사본은 회전·Dolby Vision·표시 메타데이터 없는 단일 10비트 '
              'BT.2020 HLG 영상만 지원해요 (30초, 최대 1920×1080).')


def tags(v):
    return {k: v[k] for k in COLOR_KEYS if isinstance(v.get(k), str)
            and 0 < len(v[k]) <= 32 and v[k].isascii() and v[k].replace('_', '').replace('-', '').isalnum()
            and v[k] not in {'unknown', 'unspecified', 'reserved'}}


def hdr_flag(v):
    return v.get('color_transfer') in {'smpte2084', 'arib-std-b67'} or any(
        any(label in str(s.get('side_data_type', '')).lower()
            for label in ('dovi', 'dolby vision', 'mastering display', 'content light', 'hdr dynamic'))
        for s in v.get('side_data_list', [])
    )


def key(v):
    return tuple(v.get(k) for k in COLOR_KEYS)


def _clock(v,frames):
    tb=Fraction(v['time_base'])
    if (tb.numerator!=1 or not 24<=tb.denominator<=1_000_000
            or v.get('start_pts')!=0 or not 1<=len(frames)<=1800):
        raise ValueError(TIMING)
    duration=int(v['duration_ts'])*tb
    pts=tuple(int(f['best_effort_timestamp'])*tb for f in frames)
    if pts[0]!=0 or duration<=pts[-1] or any(a>=b for a,b in zip(pts,pts[1:])):
        raise ValueError(TIMING)
    return tb.denominator,pts,duration


def _audio_clock(stream,path,suffix,ffprobe,file_input):
    if not stream:return None
    a=stream[0]
    tb=Fraction(a['time_base'])
    duration=Fraction(a['duration_ts'])*tb
    if a.get('start_pts')!=0 or duration<=0 or tb<=0:
        raise ValueError(TIMING)
    result=subprocess.run([ffprobe,'-v','error',*file_input(suffix),'-enable_drefs','0','-use_absolute_path','0',
        '-select_streams','a:0','-show_packets','-show_entries','packet=pts,dts,duration,data_hash:packet_side_data=side_data_type,skip_samples,discard_padding',
        '-show_data_hash','sha256','-of','json',str(path)],capture_output=True,check=True,timeout=10)
    if result.stderr or len(result.stdout)>3*1024**2:raise ValueError(TIMING)
    packets=json.loads(result.stdout)['packets']
    if not 1<=len(packets)<=6000:raise ValueError(TIMING)
    packet_clock=tuple((p['data_hash'],*(int(p[k])*tb for k in ('pts','dts','duration')),
                        p.get('side_data_list',[])) for p in packets)
    return a.get('sample_rate'),a.get('channels'),a.get('channel_layout'),duration,packet_clock


def convert(source, output, ext, ffmpeg, ffprobe, file_input, mode=MODE):
    gamut=MODES.get(mode)
    if gamut is None:raise ValueError('알 수 없는 색상 변환 방식이에요.')
    hlg=mode==HLG_MODE
    def probe(path, suffix):
        result = subprocess.run([ffprobe, '-v', 'error', *file_input(suffix), '-enable_drefs','0','-use_absolute_path','0','-show_streams',
                                 '-show_format', '-of', 'json', str(path)],
                                capture_output=True, check=True, timeout=10)
        if result.stderr:raise ValueError(TIMING)
        return json.loads(result.stdout)

    try:
        info = probe(source, ext)
        streams = info['streams']
        videos = [v for v in streams if v.get('codec_type') == 'video']
        v = videos[0]
        a = [s for s in streams if s.get('codec_type') == 'audio']
        duration = float(info.get('format', {}).get('duration', 0))
        w, h = v.get('width', 0), v.get('height', 0)
    except (OSError, subprocess.SubprocessError, ValueError, KeyError, IndexError) as e:
        raise ValueError('HDR 원본 정보를 확인하지 못했어요.') from e
    if (ext not in {'.mp4', '.mov', '.m4v'} or len(videos) != 1
            or any(s.get('codec_type') not in {'video', 'audio'} for s in streams)
            or len(a) > 1 or any(s.get('codec_name') != 'aac' or s.get('channels') not in (1,2) for s in a)
            or v.get('codec_name') not in {'hevc', 'h264'} or key(v) != gamut
            or (hlg and v.get('side_data_list')) or not 0 < duration <= 30
            or not 2 <= w <= 1920 or not 2 <= h <= 1080 or w % 2 or h % 2):
        if hlg:raise ValueError(HLG_SOURCE)
        raise ValueError('SDR 사본은 30초 이내의 지원되는 단일 10비트 BT.2020 PQ 영상만 가져올 수 있어요.')
    if hlg:
        from hlg_container import plain_visual_entry, UnsupportedHLGContainer
        try:plain_visual_entry(source)
        except (OSError,UnsupportedHLGContainer) as error:raise ValueError(HLG_SOURCE) from error
        if (v.get('sample_aspect_ratio','1:1') not in ('1:1','N/A')
                or v.get('field_order','progressive') not in ('progressive','unknown')):
            raise ValueError(HLG_SOURCE)
    try:
        # Require every decoded frame to declare the same unambiguous parameters.
        def frames_of(path,suffix):
            scan=subprocess.run([ffprobe, '-v', 'error', *file_input(suffix), '-enable_drefs','0','-use_absolute_path','0','-select_streams', 'v:0',
                                 '-show_frames', '-show_entries',
                                 'frame=best_effort_timestamp,width,height,color_range,color_space,color_primaries,color_transfer,pix_fmt,interlaced_frame'+pq_hdr10.SIDEDATA_QUERY,
                                 '-of', 'json', str(path)],capture_output=True,check=True,timeout=12)
            if scan.stderr:raise ValueError(TIMING)
            return json.loads(scan.stdout)['frames']
        frames=frames_of(source,ext)
        if (not frames or len(frames)>1800 or any(key(f)!=gamut or (f.get('width'),f.get('height'))!=(w,h)
                or hlg and (f.get('interlaced_frame')!=0 or any(row.get('side_data_type') not in pq_hdr10.LEGACY_SIDE
                    for row in f.get('side_data_list',[]))) for f in frames)):
            raise ValueError('프레임별 HDR 색상 태그가 일치하지 않거나 추가 HDR 메타데이터가 있어요.')
        mastering=None if hlg else pq_hdr10.verify(v,frames)
        if mastering:
            from hlg_container import plain_visual_entry, UnsupportedHLGContainer
            # Only one source of static declarations is accepted: the
            # matching in-band SEI across decoded frames, not MOV boxes.
            try:plain_visual_entry(source)
            except (OSError,UnsupportedHLGContainer) as error:raise ValueError(pq_hdr10.UNSUPPORTED) from error
        reference=mastering['peakNits'] if mastering else 1000
        conversion_filter=HLG_FILTER if hlg else FILTER_PQ_4000 if reference==4000 else FILTER
        if Fraction(info['format']['start_time'])!=0:raise ValueError(TIMING)
        scale,times,video_duration=_clock(v,frames)
        original_audio=_audio_clock(a,source,ext,ffprobe,file_input)
        intervals={q-p for p,q in zip(times,(*times[1:],video_duration))}
        irregular=len(intervals)>1
        timing_options=[]
        mux_scale=lcm(scale,int(a[0]['sample_rate'])) if a else scale
        if mux_scale>1_000_000_000:raise ValueError(TIMING)
        if irregular:
            # Structural duration must include the last displayed VFR frame.
            # Emit decode/presentation order together so the only packet
            # without a successor gets the exact original tail duration.
            tail=int((video_duration-times[-1])*scale)
            timing_options=['-bf','0','-bsf:v',f"setts=duration='if(eq(N,{len(times)-1}),{tail},DURATION)'"]
        subprocess.run([ffmpeg, '-hide_banner', '-loglevel', 'error', '-nostdin', '-xerror', '-y',
                        '-filter_threads', '2', *file_input(ext), '-enable_drefs','0','-use_absolute_path','0','-i', str(source),
                        '-map', '0:v:0', '-map', '0:a:0?', '-map_metadata', '-1', '-map_chapters', '-1',
                        '-vf', conversion_filter, '-fps_mode', 'passthrough',
                        '-enc_time_base:v',f'1:{scale}','-video_track_timescale',str(scale),'-c:v', 'libx264',
                        '-pix_fmt', 'yuv420p', '-preset', 'fast', '-crf', '16', '-threads', '2',
                        '-x264-params','colorprim=bt709:transfer=bt709:colormatrix=bt709',
                        '-color_primaries', 'bt709', '-color_trc', 'bt709', '-colorspace', 'bt709',
                        '-color_range', 'tv', *timing_options, '-c:a', 'copy','-movie_timescale',str(mux_scale),
                        '-movflags', '+write_colr+faststart', str(output)],
                       capture_output=True, check=True, timeout=90)
        checked=probe(output,'.mp4')
        out=next(s for s in checked['streams'] if s.get('codec_type')=='video')
        delivered=frames_of(output,'.mp4')
        if (key(out)!=SDR or hdr_flag(out) or (out.get('width'),out.get('height'))!=(w,h)
                or any(key(f)!=SDR or hdr_flag(f) or (f.get('width'),f.get('height'))!=(w,h) for f in delivered)):
            raise ValueError('SDR 사본의 Rec.709 색상 태그를 확인하지 못했어요.')
        output_audio=[s for s in checked['streams'] if s.get('codec_type')=='audio']
        if (_clock(out,delivered)!=(scale,times,video_duration)
                or _audio_clock(output_audio,output,'.mp4',ffprobe,file_input)!=original_audio):
            raise ValueError(TIMING)
    except (OSError, subprocess.SubprocessError, KeyError, StopIteration, ZeroDivisionError, TypeError) as e:
        if hlg:raise ValueError('HLG를 SDR로 변환하지 못했어요. FFmpeg zscale 및 tonemap 지원을 확인하세요.') from e
        raise ValueError('PQ를 SDR로 변환하지 못했어요. FFmpeg zscale 및 tonemap 지원을 확인하세요.') from e
    return {'mode':mode,'input':tags(v),**({'mastering':mastering,'referencePeakNits':reference} if mastering else {})}
