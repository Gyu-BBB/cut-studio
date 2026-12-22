"""Verify a bounded embedded drop-frame clock on an original MP4, on demand."""
import json
import re
import subprocess
import threading
from fractions import Fraction

UNAVAILABLE = '원본에 확인 가능한 고정 프레임 속도와 드롭프레임 타임코드 트랙이 없어요.'
RATE = {'30000/1001': 30, '60000/1001': 60}
CAP = 220000
_SCAN_LOCK = threading.BoundedSemaphore(1)
BUSY = '다른 원본의 타임코드를 확인 중이에요. 잠시 후 다시 열어 주세요.'
LABEL = re.compile(r'([0-9]{2}):([0-9]{2}):([0-9]{2});([0-9]{2})')


def label_ok(label, nominal):
    m = LABEL.fullmatch(label) if isinstance(label, str) else None
    if not m:
        return False
    h, minute, sec, frame = map(int,m.groups())
    return h < 24 and minute < 60 and sec < 60 and frame < nominal and (
        sec != 0 or minute % 10 == 0 or frame >= nominal//15)


def verify(path, ffprobe, file_input):
    if not _SCAN_LOCK.acquire(blocking=False):
        raise ValueError(BUSY)
    try:
        return _verify(path, ffprobe, file_input)
    finally:
        _SCAN_LOCK.release()


def _verify(path, ffprobe, file_input):
    if path.suffix.lower() not in {'.mp4','.m4v'}:
        raise ValueError(UNAVAILABLE)
    base = [ffprobe,'-v','error',*file_input(path.suffix.lower()),'-enable_drefs','0','-use_absolute_path','0']
    def call(args):
        return subprocess.run([*base,*args,str(path)],capture_output=True,check=True,timeout=12).stdout

    try:
        info = json.loads(call(['-show_streams','-show_format','-of','json']))
        videos = [s for s in info['streams'] if s['codec_type']=='video']
        clocks = [s for s in info['streams'] if s.get('codec_type')=='data' and s.get('codec_tag_string')=='tmcd']
        if len(videos)!=1 or len(clocks)!=1:
            raise ValueError(UNAVAILABLE)
        v,t = videos[0],clocks[0]
        n = RATE[v['avg_frame_rate']]
        count = int(v['nb_frames'])
        step = Fraction(1001,n*1000)/Fraction(v['time_base'])
        label = t.get('tags',{}).get('timecode')
        labels = [s.get('tags',{}).get('timecode') for s in (v,info['format'],t)]
        if (v['codec_name']!='h264' or v.get('pix_fmt') not in {'yuv420p','yuvj420p'}
                or v['r_frame_rate']!=v['avg_frame_rate'] or t['avg_frame_rate']!=v['avg_frame_rate']
                or v['start_pts']!=0 or t['start_pts']!=0
                or not label_ok(label,n) or any(x and x != label for x in labels)
                or Fraction(info['format']['start_time']) != 0
                or not 1<=count<=CAP or step.denominator!=1 or v['duration_ts'] != count*step
                or int(t['nb_frames']) != 1 or Fraction(t['duration_ts'])*Fraction(t['time_base']) != count*Fraction(1001,n*1000)):
            raise ValueError(UNAVAILABLE)
        lines=call(['-read_intervals','%+#1000000','-select_streams','v:0','-show_packets','-show_entries','packet=pts,duration','-of','csv=p=0']).splitlines()
        # PTS is presentation order even with B-frames; each packet must cover
        # exactly one frame on the rational lattice. Duration without PTS is
        # insufficient: it could hide holes or duplicate presentation times.
        if len(lines)!=count:
            raise ValueError(UNAVAILABLE)
        ticks=step.numerator
        seen=bytearray(count)
        for line in lines:
            p,d = map(int,line.split(b','))
            index,remainder=divmod(p,ticks)
            if d!=ticks or remainder or not 0<=index<count or seen[index]:
                raise ValueError(UNAVAILABLE)
            seen[index]=1
        return {'nominal':n,'frameCount':count,'start':label}
    except (OSError,subprocess.SubprocessError,KeyError,ValueError,TypeError,ZeroDivisionError) as exc:
        raise ValueError(UNAVAILABLE) from exc
