"""Bounded local MOV-family display-frame seek preparation for normal cuts."""
from dataclasses import dataclass, field
from fractions import Fraction
import math
import json
import subprocess
import time

import hdr_color

MAX_FRAMES = 512              # read_intervals bounds demuxed packets, not timeline length
MAX_ATTEMPTS = 16             # per export (cuts with identical source coordinates reuse a probe)
MAX_PROBE_SECONDS = 1.5       # wall time for one eligible cut
MAX_TOTAL_SECONDS = 5.0       # aggregate probe wait in this render
MAX_PREDECESSOR_AGE = 2.0     # do not expand seek work beyond a bounded interval
SEEK_GUARD = .002              # seek just before the known source PTS, not a guessed older window
EPSILON = .000001
FORMATS = {'.mp4', '.m4v', '.mov'}


def observed_seek(data, source, ordinary):
    """Return earlier seek only when decoded PTS prove a missing predecessor."""
    try:
        streams = data['streams']
        if len(streams) != 1:
            return None
        stream = streams[0]
        hevc = stream['codec_name'] == 'hevc'
        if (stream['codec_name'] != 'h264' and not (hevc and
                stream.get('codec_tag_string') in {'hvc1','hev1'}
                and stream.get('profile') == 'Main'
                and hdr_color.key(stream) == hdr_color.SDR
                and not hdr_color.hdr_flag(stream))):
            return None
        if float(streams[0]['start_time']) != 0 or float(data['format']['start_time']) != 0:
            return None
        formats = set(data['format']['format_name'].split(','))
        if not {'mov','mp4'} <= formats:
            return None
        frames = data['frames']
        if not 2 <= len(frames) <= MAX_FRAMES:
            return None
        if hevc and any(hdr_color.key(f) != hdr_color.SDR or hdr_color.hdr_flag(f) for f in frames):
            return None
        times = [float(f['best_effort_timestamp_time']) for f in frames]
    except (KeyError, TypeError, ValueError, OverflowError):
        return None
    if any(not math.isfinite(t) or t<0 for t in times) or any(a>=b for a,b in zip(times,times[1:])):
        return None
    prev = None
    for t in times:
        if t > source + EPSILON:
            if prev is None:
                return None
            if ordinary+EPSILON < source-prev <= MAX_PREDECESSOR_AGE:
                return max(0.0, prev-SEEK_GUARD)
            return None
        prev=t
    # Never extrapolate after the last decoded timestamp of a bounded probe.
    return None


@dataclass
class PredecessorProbes:
    ffprobe: str
    attempts: int = 0
    elapsed: float = 0.0
    cache: dict = field(default_factory=dict)

    def seek(self, path, source, ordinary, demux_opts):
        if path.suffix.lower() not in FORMATS or source<=ordinary+EPSILON:
            return None
        key=(path,source,ordinary)
        if key in self.cache:
            return self.cache[key]
        budget=min(MAX_PROBE_SECONDS,MAX_TOTAL_SECONDS-self.elapsed)
        if self.attempts>=MAX_ATTEMPTS or budget<=.05:
            return None
        self.attempts+=1
        self.cache[key]=None
        start=time.monotonic()
        try:
            result=subprocess.run([
                self.ffprobe,'-v','error','-threads','1',*demux_opts,'-enable_drefs','0','-use_absolute_path','0','-select_streams','v:0',
                '-read_intervals',f'{source:.6f}%+#{MAX_FRAMES}',
                '-show_entries',('stream=codec_name,codec_tag_string,profile,start_time,color_range,color_space,color_primaries,color_transfer,pix_fmt'
                 ':stream_side_data=side_data_type:format=start_time,format_name'
                 ':frame=best_effort_timestamp_time,color_range,color_space,color_primaries,color_transfer,pix_fmt'
                 ':frame_side_data=side_data_type'),
                '-of','json',str(path)],capture_output=True,timeout=budget,check=True)
            if not result.stderr.strip() and len(result.stdout)<1024**2:
                self.cache[key]=observed_seek(json.loads(result.stdout),source,ordinary)
        except (OSError,subprocess.SubprocessError,ValueError):
            pass
        finally:
            self.elapsed+=time.monotonic()-start
        return self.cache[key]


def integer_seek_candidate(info,ext):
    """Support a strictly zero-origin ordinary MOV clock, not a proxy."""
    try:
        fmt=info['format']
        video=[s for s in info['streams'] if s['codec_type']=='video']
        if (ext not in FORMATS or not 300<=Fraction(fmt['duration'])<=720
                or Fraction(fmt['start_time'])!=0 or not {'mov','mp4'}<=set(fmt['format_name'].split(','))
                or len(video)!=1 or video[0].get('disposition',{}).get('attached_pic')):
            return False
        v=video[0]
        tb=Fraction(v['time_base'])
        return (v['codec_name'] in ('h264','hevc') and not hdr_color.hdr_flag(v)
                and 0<int(v['width'])*int(v['height'])<=1920*1080
                and v.get('start_pts')==0 and tb.numerator==1 and tb.denominator>=1000)
    except (KeyError,ValueError,TypeError,ZeroDivisionError):return False


def integer_video_seek(source,ordinary,observed):
    # A first frame just before the integer seek can still be held. Take
    # one extra second of context locally, never decode a long prefix.
    prior=min(source-ordinary,observed) if observed is not None else source-ordinary
    return max(0,math.floor(prior)-1)


def integer_video_filter(src,fps,start_frame,source_frame,count,seek):
    lead=source_frame-seek*fps
    if lead<0:raise ValueError('원본 프레임 범위를 검사하지 못했어요.')
    return [f'{src}fps={fps}:start_time=0:round=up',
            f'trim=start_frame={lead}:end_frame={lead+count}',f'setpts=PTS-{lead}+{start_frame}']
