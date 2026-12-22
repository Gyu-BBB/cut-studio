"""Bounded local MP4/H.264 display-frame seek preparation for normal cuts."""
from dataclasses import dataclass, field
import math
import json
import subprocess
import time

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
        if len(streams) != 1 or streams[0]['codec_name'] != 'h264':
            return None
        if float(streams[0]['start_time']) != 0 or float(data['format']['start_time']) != 0:
            return None
        formats = set(data['format']['format_name'].split(','))
        if not {'mov','mp4'} <= formats:
            return None
        frames = data['frames']
        if not 2 <= len(frames) <= MAX_FRAMES:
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
                '-show_entries','stream=codec_name,start_time:format=start_time,format_name:frame=best_effort_timestamp_time',
                '-of','json',str(path)],capture_output=True,timeout=budget,check=True)
            if not result.stderr.strip() and len(result.stdout)<1024**2:
                self.cache[key]=observed_seek(json.loads(result.stdout),source,ordinary)
        except (OSError,subprocess.SubprocessError,ValueError):
            pass
        finally:
            self.elapsed+=time.monotonic()-start
        return self.cache[key]
