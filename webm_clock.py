"""Narrow local VP9/Opus WebM source clock and normal cut budget."""
from fractions import Fraction
import json
import subprocess

MAX_DURATION=30
MAX_PIXELS=640*360
MAX_PREFIX_PIXELS=300_000_000
TIMEBASE=3_000_000  # divisible by WebM millisecond and every project frame rate


def eligible_audio(info,ext):
    if ext!='.webm':return False
    try:
        streams=info['streams'];fmt=info['format']
        return (set(fmt['format_name'].split(','))=={'matroska','webm'}
                and 0<Fraction(fmt['duration'])<=MAX_DURATION
                and [s['codec_type'] for s in streams] in [['audio'],['video','audio']]
                and _audio_params(streams[-1],Fraction(fmt['start_time'])))
    except (KeyError,TypeError,ValueError,ZeroDivisionError):return False


def _audio_params(a,origin):
    return (a['codec_name']=='opus' and a['sample_rate']=='48000' and a['channels'] in (1,2)
            and a['time_base']=='1/1000' and ((a['start_pts'],origin) in ((-7,Fraction(-7,1000)),(0,0))))


def audio_trim(source_frame,count,fps):
    # Current project FPS choices divide the native 48-kHz sample clock.
    start=round(Fraction(source_frame*48000,fps))
    end=round(Fraction((source_frame+count)*48000,fps))
    return f'atrim=start_sample={start}:end_sample={end},asetpts=N/SR/TB,'


def eligible(info,ext):
    if ext!='.webm':return False
    try:
        streams=info['streams'];fmt=info['format']
        if set(fmt['format_name'].split(','))!={'matroska','webm'} or not 0 < Fraction(fmt['duration']) <= MAX_DURATION:
            return False
        if [s['codec_type'] for s in streams] not in [['video'],['video','audio']]:return False
        v=streams[0]
        if (v['codec_name']!='vp9' or v['profile']!='Profile 0' or v['pix_fmt']!='yuv420p'
                or v['color_space']!='bt709' or v['color_range']!='tv'
                or v.get('color_primaries','bt709')!='bt709' or v.get('color_transfer','bt709')!='bt709'
                or v['time_base']!='1/1000' or v.get('start_pts')!=0
                or not 0<Fraction(v['r_frame_rate'])<=240
                or v['width']*v['height']>MAX_PIXELS or v.get('side_data_list')):
            return False
        origin=Fraction(fmt['start_time'])
        if len(streams)==1:return origin==0
        return _audio_params(streams[1],origin)
    except (KeyError,TypeError,ValueError,ZeroDivisionError):return False


def _scan(path,probe,demux,*args):
    command=[probe,'-v','error','-threads','1',*demux,*args,'-of','json',str(path)]
    r=subprocess.run(command,capture_output=True,check=True,timeout=9)
    if r.stderr or len(r.stdout)>2_000_000:raise ValueError('WebM clock')
    return json.loads(r.stdout)


def audio_starts_at_zero(path,ffprobe,demux):
    """Check decoded Opus time before cutting by sample numbers."""
    try:
        d=_scan(path,ffprobe,demux,'-select_streams','a:0','-show_frames',
                '-show_entries','frame=best_effort_timestamp,nb_samples')
        frames=d['frames']
        if not 1<=len(frames)<=15000 or frames[0].get('best_effort_timestamp')!=0:return False
        count=0
        for f in frames:
            # Least spacing of the real WebM clock is a millisecond; allow
            # rounding of the original integral 48 kHz sample position.
            if abs(int(f['best_effort_timestamp'])*48-count)>48 or not 1<=f['nb_samples']<=5760:
                return False
            count+=f['nb_samples']
        return True
    except (OSError,subprocess.SubprocessError,KeyError,TypeError,ValueError):return False


def verify_video_preview(source,preview,probe,file_input):
    """Compare bounded VP9 and no-B-frame derivative packet clocks."""
    def timestamps(path):
        d=_scan(path,probe,file_input(path.suffix.lower()),'-select_streams','v:0','-show_packets',
                '-show_streams','-show_entries','packet=pts:stream=time_base,start_pts')
        if len(d['streams'])!=1 or d['streams'][0]['time_base']!='1/1000' or d['streams'][0].get('start_pts')!=0:
            raise ValueError('WebM timebase')
        times=[int(p['pts']) for p in d['packets']]
        if not 1<=len(times)<=7200 or times[0]!=0 or any(a>=b for a,b in zip(times,times[1:])):
            raise ValueError('WebM timestamps')
        return times
    try:return timestamps(source)==timestamps(preview)
    except (OSError,subprocess.SubprocessError,KeyError,TypeError,ValueError):return False


def timing_args():
    return ['-fps_mode:v','passthrough','-enc_time_base:v','1:1000','-video_track_timescale','1000',
            '-movie_timescale','48000']


def video_trim(src,fps,start_frame,source_frame,count):
    source_ticks=source_frame*(TIMEBASE//fps)
    return [f'{src}settb=1/{TIMEBASE}',f'setpts=PTS-STARTPTS-{source_ticks}',
            f'fps={fps}:start_time=0:round=up',f'trim=end_frame={count}',f'setpts=PTS+{start_frame}']
