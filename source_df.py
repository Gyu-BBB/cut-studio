"""Verify bounded fractional-rate embedded source clocks, on demand."""
import json
import re
import subprocess
import threading
from fractions import Fraction

UNAVAILABLE = '원본에 확인 가능한 고정 프레임 속도와 지원되는 타임코드 트랙이 없어요.'
RATE = {'24000/1001': (24,'23976-ndf',0), '30000/1001': (30,'2997-df',2), '60000/1001': (60,'5994-df',4)}
CAP = 220000
_SCAN_LOCK = threading.BoundedSemaphore(1)
BUSY = '다른 원본의 타임코드를 확인 중이에요. 잠시 후 다시 열어 주세요.'
LABEL = re.compile(r'([0-9]{2}):([0-9]{2}):([0-9]{2})([:;])([0-9]{2})')


def label_ok(label, nominal, drop):
    m = LABEL.fullmatch(label) if isinstance(label, str) else None
    if not m:
        return False
    h, minute, sec, frame = (int(m[i]) for i in (1,2,3,5))
    return m[4] == (';' if drop else ':') and h < 24 and minute < 60 and sec < 60 and frame < nominal and (
        not drop or sec != 0 or minute % 10 == 0 or frame >= drop)


def original_mov_candidate(ext, info):
    # Import-time shape hint only. No packet-level assertion is made until
    # the monitor preflight. The timeline compatibility file stays in place.
    if ext != '.mov':
        return False
    streams = info.get('streams', [])
    videos = [s for s in streams if s.get('codec_type')=='video']
    clocks = [s for s in streams if s.get('codec_type')=='data' and s.get('codec_tag_string')=='tmcd']
    audio = [s for s in streams if s.get('codec_type')=='audio']
    if len(videos)!=1 or len(clocks)!=1 or len(audio)>1 or len(streams)!=2+len(audio):
        return False
    v,t=videos[0],clocks[0]
    label=t.get('tags',{}).get('timecode')
    rate=v.get('avg_frame_rate')
    spec=RATE.get(rate)
    if not spec:return False
    nominal,_,drop=spec
    return (v.get('codec_name')=='h264' and v.get('codec_tag_string')=='avc1'
            and v.get('pix_fmt') in {'yuv420p','yuvj420p'}
            and v.get('r_frame_rate')==t.get('avg_frame_rate')==rate
            and v.get('start_pts')==t.get('start_pts')==0 and t.get('nb_frames')=='1'
            and label_ok(label,nominal,drop) and v.get('tags',{}).get('timecode')==label
            and all(a.get('codec_name')=='aac' and a.get('profile')=='LC' and a.get('channels') in (1,2) for a in audio))



def verify(path, ffprobe, file_input):
    if not _SCAN_LOCK.acquire(blocking=False):
        raise ValueError(BUSY)
    try:
        return _verify(path, ffprobe, file_input)
    finally:
        _SCAN_LOCK.release()


def _verify(path, ffprobe, file_input):
    ext=path.suffix.lower()
    if ext not in {'.mp4','.m4v','.mov'}:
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
        n,mode,drop = RATE[v['avg_frame_rate']]
        if ext=='.mov' and not original_mov_candidate(ext, info):
            raise ValueError(UNAVAILABLE)
        count = int(v['nb_frames'])
        step = Fraction(1001,n*1000)/Fraction(v['time_base'])
        label = t.get('tags',{}).get('timecode')
        labels = [s.get('tags',{}).get('timecode') for s in (v,info['format'],t)]
        if (v['codec_name']!='h264' or v.get('pix_fmt') not in {'yuv420p','yuvj420p'}
                or v['r_frame_rate']!=v['avg_frame_rate'] or t['avg_frame_rate']!=v['avg_frame_rate']
                or v['start_pts']!=0 or t['start_pts']!=0
                or not label_ok(label,n,drop) or labels[0]!=label or any(x and x != label for x in labels)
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
        return {'nominal':n,'frameCount':count,'start':label,'mode':mode,'drop':drop}
    except (OSError,subprocess.SubprocessError,KeyError,ValueError,TypeError,ZeroDivisionError) as exc:
        raise ValueError(UNAVAILABLE) from exc
