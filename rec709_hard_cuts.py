"""Optional archival export of bounded hard cuts without converting pixel levels."""
import json
import re
import subprocess
from fractions import Fraction

import hdr_color
import rec709_export

PRESET = 'rec709HardCuts'
UNSUPPORTED = ('Rec.709 컷 보존은 720p 25/30fps의 Rec.709 영상 두 개를 빈틈 없이 배치한 '
               '단일 트랙만 지원해요. 효과, 전환, 음량 편집, 구간·출력 설정 변경은 지원하지 않아요.')
SOURCE = '원본 두 개의 Rec.709 제한 범위, 고정 프레임 속도 또는 소리 규격을 확인하지 못했어요.'
FAILED = 'Rec.709 컷 보존 출력의 프레임이나 소리 규격을 확인하지 못해 저장하지 않았어요.'
DIMS = (1280, 720)

# Reject project rendering controls conservatively, even when a supplied field is neutral.
ALLOWED = {'version', 'id', 'name', 'width', 'height', 'fps', 'tracks', 'assets', 'clips',
           'markers', 'exportRange', 'edlExchange', 'mediaBin', 'binMetadata', 'binSubclips'}


def choose(d, request, route, read_asset):
    if (route != '/api/render' or set(d) - ALLOWED
            or (d['width'], d['height']) != DIMS or d['fps'] not in (25, 30)
            or any(request.get(k) is not None for k in (
                'outputSize', 'outputFps', 'videoBitrateKbps', 'audioBitrateKbps',
                'loudnessTarget', 'loudnessPeak'))
            or request.get('encodeAcceleration', 'auto') != 'auto'
            or len(d['clips']) != 2 or any(t.get('audioSolo') for t in d['tracks'])):
        raise ValueError(UNSUPPORTED)
    clips = sorted(d['clips'], key=lambda c: c['start'])
    fps = d['fps']
    track = next(t for t in d['tracks'] if t['id'] == clips[0]['trackId'])
    if track['muted'] or track.get('audioGainDb') or track.get('role'):
        raise ValueError(UNSUPPORTED)
    bounds = []
    end = 0
    for c in clips:
        a, path = read_asset(c['assetId']) if c['kind'] == 'video' else ({}, None)
        if (path is None or c['trackId'] != track['id'] or round(c['start'] * fps) != end
                or set(c) - rec709_export.CLIP_KEYS
                or any(c.get(k) != v for k, v in rec709_export.NEUTRAL.items())
                or path.suffix.lower() not in ('.mp4', '.mov')
                or path.stat().st_size > 64 * 1024**2
                or (a.get('width'), a.get('height')) != DIMS):
            raise ValueError(UNSUPPORTED)
        start, count = round(c['sourceIn'] * fps), round(c['duration'] * fps)
        bounds.append((c['assetId'], start, count))
        end += count
    if end > fps * 4:
        raise ValueError(UNSUPPORTED)
    return fps, bounds


def verify_coded_color(path, ffmpeg, file_input, error):
    # MOV colr can hide an unknown or conflicting AVC SPS from ordinary demuxed
    # stream inspection. Require each coded SPS to independently declare BT.709.
    p = subprocess.run([ffmpeg, '-nostats','-hide_banner','-loglevel','info',
                        '-nostdin','-xerror', *file_input(path.suffix.lower()), '-i',str(path),
                        '-map','0:v:0','-c:v','copy','-bsf:v','filter_units=pass_types=7,trace_headers',
                        '-f','null','-'], capture_output=True, check=True, timeout=15)
    lines = [line.split('] ', 1)[-1] for line in p.stderr.decode('utf-8','replace').splitlines()
             if line.startswith('[trace_headers @ ')]
    groups = []
    for line in lines:
        if line == 'Sequence Parameter Set':
            groups.append({})
        elif groups:
            match = re.match(r'\d+\s+(video_full_range_flag|colour_description_present_flag|colour_primaries|'
                             r'transfer_characteristics|matrix_coefficients)\s+[01]+\s+=\s+(\d+)$', line)
            if match:
                groups[-1][match.group(1)] = int(match.group(2))
    expected = dict(video_full_range_flag=0, colour_description_present_flag=1, colour_primaries=1,
                    transfer_characteristics=1, matrix_coefficients=1)
    if not groups or any(g != expected for g in groups):
        raise ValueError(error)


def verify(path, fps, ffmpeg, ffprobe, file_input, *, output=False, minimum=1, expected_frames=None):
    """Certify actual frames, not the asset catalog; return decoded stream audio shape."""
    error = FAILED if output else SOURCE
    try:
        def probe(*args):
            p = subprocess.run([ffprobe, '-v', 'error', *file_input(path.suffix.lower()),
                                *args, '-of', 'json', str(path)],
                               capture_output=True, check=True, timeout=15)
            if p.stderr:
                raise ValueError(error)
            return json.loads(p.stdout)
        streams = probe('-show_streams')['streams']
        if [s.get('codec_type') for s in streams] not in [['video'], ['video','audio']]:
            raise ValueError(error)
        v = streams[0]
        if ((v['width'], v['height']) != DIMS or v.get('codec_name') != 'h264'
                or hdr_color.key(v) != hdr_color.SDR or hdr_color.hdr_flag(v)
                or v.get('side_data_list') or v.get('field_order') != 'progressive'
                or v.get('chroma_location') != 'left' or v.get('sample_aspect_ratio') != '1:1'
                or Fraction(v['start_pts']) or Fraction(v['avg_frame_rate']) != fps):
            raise ValueError(error)
        frame_count = Fraction(v['duration_ts']) * Fraction(v['time_base']) * fps
        if (frame_count.denominator != 1 or not minimum <= frame_count <= 10 * fps
                or (expected_frames is not None and frame_count != expected_frames)):
            raise ValueError(error)
        frames = probe('-select_streams', 'v:0', '-show_frames', '-show_entries',
                       'frame=best_effort_timestamp,width,height,sample_aspect_ratio,interlaced_frame,color_range,color_space,color_primaries,color_transfer,pix_fmt,chroma_location:frame_side_data=side_data_type')['frames']
        tb = Fraction(v['time_base'])
        if len(frames) != frame_count or any(
                Fraction(f['best_effort_timestamp']) * tb != Fraction(i, fps)
                or (f.get('width'),f.get('height')) != DIMS
                or f.get('sample_aspect_ratio') != '1:1' or f.get('interlaced_frame') != 0
                or f.get('chroma_location') != 'left' or hdr_color.key(f) != hdr_color.SDR
                or any(sd.get('side_data_type') != 'H.26[45] User Data Unregistered SEI message'
                       for sd in f.get('side_data_list', [])) for i, f in enumerate(frames)):
            raise ValueError(error)
        verify_coded_color(path, ffmpeg, file_input, error)
        if len(streams) == 1:
            return None
        a = streams[1]
        layout = a.get('channel_layout')
        if (a.get('codec_name') not in ({'pcm_s24le'} if output else {'aac', 'pcm_s24le'})
                or a.get('sample_rate') != '48000' or layout not in ('mono','stereo')
                or a.get('channels') != (1 if layout == 'mono' else 2)
                or Fraction(a['start_pts']) or a.get('side_data_list')
                or Fraction(a['duration_ts']) * Fraction(a['time_base']) != frame_count / fps):
            raise ValueError(error)
        audio = probe('-select_streams','a:0','-show_frames','-show_entries',
                      'frame=best_effort_timestamp,nb_samples,channels,channel_layout')['frames']
        units = Fraction(a['time_base']) * 48000
        samples = 0
        for f in audio:
            if (Fraction(f['best_effort_timestamp']) * units != samples
                    or f['channels'] != a['channels'] or f['channel_layout'] != layout
                    or not 1 <= f['nb_samples'] <= 16384):
                raise ValueError(error)
            samples += f['nb_samples']
        needed = frame_count * 48000 / fps
        if not needed <= samples <= needed + (1023 if a['codec_name'] == 'aac' else 0):
            raise ValueError(error)
        return layout
    except (OSError, subprocess.SubprocessError, ValueError, TypeError, IndexError, KeyError, ZeroDivisionError) as exc:
        raise ValueError(error) from exc


def command(ffmpeg, paths, bounds, fps, audio, result, file_input):
    args = [ffmpeg, '-hide_banner', '-loglevel', 'error', '-nostdin', '-xerror', '-y']
    filters = []
    for i, (path, (_, start, count)) in enumerate(zip(paths, bounds)):
        args += ['-threads', '1', *file_input(path.suffix.lower()), '-i', str(path)]
        filters.append(f'[{i}:v:0]trim=start_frame={start}:end_frame={start+count},setpts=PTS-STARTPTS[v{i}]')
        if audio:
            unit = 48000 // fps
            filters.append(f'[{i}:a:0]atrim=start_sample={start*unit}:end_sample={(start+count)*unit},'
                           f'asetpts=N/SR/TB[a{i}]')
    filters.append(f'[v0][v1]concat=n=2:v=1:a=0,settb=1/30000,setpts=N*{30000//fps}[v]')
    if audio:
        filters.append('[a0][a1]concat=n=2:v=0:a=1,asetpts=N/SR/TB[a]')
    # No RGB conversion, scaling, matrix/range change, or lossy coding. MOV stores
    # sample-accurate 24-bit PCM; H.264 lossless is an archival profile, not delivery.
    return args + ['-filter_complex_threads', '1', '-filter_complex', ';'.join(filters),
                   '-map', '[v]', *(['-map','[a]','-c:a','pcm_s24le','-channel_layout',audio] if audio else []),
                   '-c:v','libx264','-threads','2','-preset','ultrafast','-qp','0','-pix_fmt','yuv420p',
                   '-color_primaries','bt709','-color_trc','bt709','-colorspace','bt709','-color_range','tv',
                   '-x264-params','colorprim=bt709:transfer=bt709:colormatrix=bt709',
                   '-chroma_sample_location','left','-r',str(fps),'-fps_mode','cfr',
                   '-video_track_timescale','30000','-map_metadata','-1','-map_chapters','-1',
                   '-movflags','+write_colr+faststart',str(result)]
