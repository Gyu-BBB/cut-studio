"""Publish an ordinary long VFR proxy only after its native clocks match."""
import json
import subprocess
from fractions import Fraction

import long_source_clock

MAX_VIDEO_PACKETS=25_000
MAX_AUDIO_PACKETS=36_000
MAX_INPUT_BYTES=160*1024**2
ERROR='긴 원본의 영상 시각 또는 오디오 패킷을 보존하지 못해 프록시를 만들지 않았어요.'


def candidate(asset,path):
    return (asset.get('integerVfrSeek') is True and not asset.get('colorConversion')
            and path.suffix.lower() in long_source_clock.CONTAINER
            and asset['width']*asset['height']<=640*360 and path.stat().st_size<=MAX_INPUT_BYTES
            and all(row.get('codec')=='aac' for row in asset.get('sourceMetadata',{}).get('audio',[])))


def audio(stream,rows):
    unit,stop=long_source_clock.clock(stream)
    if (stream.get('codec_name')!='aac' or stream.get('profile')!='LC'
            or stream.get('channels') not in (1,2) or stream.get('sample_rate') not in ('44100','48000')
            or unit!=Fraction(1,int(stream['sample_rate']))):
        raise ValueError(ERROR)
    position=0
    signature=[]
    for i,p in enumerate(rows):
        pts,dts,count=[int(p[k]) for k in ('pts','dts','duration')]
        trim=p.get('side_data_list',[])
        if pts!=dts or count<=0:raise ValueError(ERROR)
        if pts<0 and i==0:
            if pts+count!=0 or trim!=[{'side_data_type':'Skip Samples','skip_samples':-pts,'discard_padding':0}]:
                raise ValueError(ERROR)
        else:
            if pts!=position or trim:raise ValueError(ERROR)
            position+=count
        signature.append((p['data_hash'],pts,count,trim))
    if position!=stop:raise ValueError(ERROR)
    return unit,stop,stream['channels'],stream.get('channel_layout'),tuple(signature)


def inspect(path,ffprobe,file_input):
    base=[ffprobe,'-v','error','-threads','1',*file_input(path.suffix.lower()),
          '-enable_drefs','0','-use_absolute_path','0']
    def probe(*args):
        job=subprocess.run([*base,*args,'-of','json',str(path)],capture_output=True,check=True,timeout=14)
        if job.stderr or len(job.stdout)>9*1024**2:raise ValueError(ERROR)
        return json.loads(job.stdout)
    try:
        meta=probe('-show_streams','-show_format')
        streams=meta['streams'];fmt=meta['format']
        if ([a['codec_type'] for a in streams] not in (['video'],['video','audio'])
                or Fraction(fmt['start_time'])!=0 or streams[0].get('side_data_list')
                or streams[0]['codec_name'] not in ('h264','hevc')):
            raise ValueError(ERROR)
        unit,stop=long_source_clock.clock(streams[0])
        if unit.numerator!=1 or not 1000<=unit.denominator<=1_000_000:raise ValueError(ERROR)
        data=probe('-select_streams','v:0','-read_intervals',f'%+#{MAX_VIDEO_PACKETS}',
                   '-show_entries','packet=pts,duration')['packets']
        if not 0<len(data)<MAX_VIDEO_PACKETS:raise ValueError(ERROR)
        times=tuple(sorted(int(p['pts']) for p in data))
        # MP4 may omit duration on reordered packets. The checked track end
        # defines its final display span independently of decode order.
        tail=stop-times[-1]
        if times[0]!=0 or any(a>=b for a,b in zip(times,times[1:])) or not 0<tail*unit<=2:
            raise ValueError(ERROR)
        sound=None
        if len(streams)==2:
            rows=probe('-select_streams','a:0','-read_intervals',f'%+#{MAX_AUDIO_PACKETS}',
                '-show_entries','packet=pts,dts,duration,data_hash:packet_side_data=side_data_type,skip_samples,discard_padding',
                '-show_data_hash','sha256')['packets']
            if not 0<len(rows)<MAX_AUDIO_PACKETS:raise ValueError(ERROR)
            sound=audio(streams[1],rows)
        return unit,times,tail,sound
    except (KeyError,TypeError,ValueError,OSError,ZeroDivisionError,subprocess.SubprocessError) as exc:
        raise ValueError(ERROR) from exc


def mux_args(info):
    unit,pts,tail,sound=info
    # Preserve input PTS and the exact display duration of the last frame.
    # Proxy deliberately uses no B-frames so packet N is in presentation order.
    return ['-fps_mode:v','passthrough','-bf','0','-enc_time_base:v',f'1:{unit.denominator}',
            '-video_track_timescale',str(unit.denominator),
            '-bsf:v',f"setts=duration='if(eq(N,{len(pts)-1}),{tail},DURATION)'",
            '-c:a','copy','-avoid_negative_ts','disabled','-use_editlist','1']
