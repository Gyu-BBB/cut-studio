"""Structural native MOV clocks; does not infer acquired event synchronization."""
from bisect import bisect_right
from fractions import Fraction
import json
import subprocess
import threading

CONTAINER={'.mp4','.mov','.m4v'}
MAX_BYTES=512*1024**2
MAX_SECONDS=720
MAX_PACKETS=140_000
LOCK=threading.BoundedSemaphore(1)
ERROR='이 원본의 전체 패킷 시간축을 제한 안에서 검증하지 못했어요.'


def public_time(value):
    return str(value)


def clock(stream):
    unit=Fraction(stream['time_base'])
    samples=int(stream['duration_ts'])
    if not 0<unit<=1 or not 0<samples*unit<=MAX_SECONDS or stream['start_pts']!=0:
        raise ValueError(ERROR)
    return unit,samples


def inspect_clocks(video,audio,packet_rows):
    vu,ve=clock(video)
    au,ae=clock(audio)
    if (video['codec_name'] not in ('h264','hevc') or audio['codec_name']!='aac'
            or int(audio['sample_rate']) not in (44100,48000)
            or au!=Fraction(1,int(audio['sample_rate'])) or audio['channels'] not in (1,2)
            or ve*vu<300):
        raise ValueError(ERROR)
    buckets={int(video['index']):[],int(audio['index']):[]}
    for row in packet_rows:
        idx,p,d,length=map(int,(row['stream_index'],row['pts'],row['dts'],row['duration']))
        if idx not in buckets or length<=0:raise ValueError(ERROR)
        buckets[idx].append((p,d,length))
    vp,ap=buckets[video['index']],buckets[audio['index']]
    if not vp or not ap or any(q[1]<=p[1] for p,q in zip(vp,vp[1:])):
        raise ValueError(ERROR)
    ordered=sorted(vp,key=lambda row:row[0])
    pts=[row[0] for row in ordered]
    if pts[0]!=0 or any(a>=b for a,b in zip(pts,pts[1:])) or pts[-1]+ordered[-1][2]!=ve:
        raise ValueError(ERROR)
    durations=[b-a for a,b in zip(pts,pts[1:])]
    if not durations:raise ValueError(ERROR)
    cursor=0
    priming=0
    for i,(p,d,length) in enumerate(ap):
        if p!=d:raise ValueError(ERROR)
        if i==0 and p<0:
            if p+length!=0 or p< -4096:raise ValueError(ERROR)
            priming=-p
            continue
        if p!=cursor:raise ValueError(ERROR)
        cursor+=length
    if cursor!=ae:raise ValueError(ERROR)
    audio_pts=[p for p,_,_ in ap if p>=0]
    limit=min(vu*ve,au*ae)
    span=[0,limit/2,max(Fraction(),limit-Fraction(1,10))]
    points=[]
    for t in span:
        i=bisect_right(pts,t/vu)-1
        j=bisect_right(audio_pts,t/au)-1
        sample=t//au
        points.append({'requested':public_time(t),'videoFrame':i,'videoPts':public_time(pts[i]*vu),
                       'videoNext':public_time((pts[i+1] if i+1<len(pts) else ve)*vu),
                       'audioPacketPts':public_time(audio_pts[j]*au),'audioSample':sample})
    return {'videoFrames':len(pts),'variable':min(durations)!=max(durations),
            'videoDuration':public_time(vu*ve),'audioDuration':public_time(au*ae),
            'minFrameInterval':public_time(min(durations)*vu),'maxFrameInterval':public_time(max(durations)*vu),
            'audioRate':int(audio['sample_rate']),'audioChannels':audio['channels'],
            'audioSamples':ae,'packetPrerollSamples':priming,'points':points}


def inspect(asset,path,ffprobe,file_input):
    if (asset.get('type')!='video' or asset.get('colorConversion') or path.suffix.lower() not in CONTAINER
            or path.stat().st_size>MAX_BYTES):
        raise ValueError(ERROR)
    if not LOCK.acquire(blocking=False):raise ValueError('다른 원본 시간축을 검사하고 있어요.')
    try:
        base=[ffprobe,'-v','error','-threads','1',*file_input(path.suffix.lower()),
          '-enable_drefs','0','-use_absolute_path','0']
        def probe(args,kind):
            job=subprocess.run([*base,*args,'-of',kind,str(path)],capture_output=True,timeout=12,check=True)
            if job.stderr or len(job.stdout)>16*1024**2:raise ValueError(ERROR)
            return job.stdout
        meta=json.loads(probe(['-show_entries',
            'stream=index,codec_type,codec_name,start_pts,duration_ts,time_base,sample_rate,channels:format=start_time,format_name'],'json'))
        videos=[s for s in meta['streams'] if s['codec_type']=='video']
        sounds=[s for s in meta['streams'] if s['codec_type']=='audio']
        if (len(videos)!=1 or len(sounds)!=1 or len(meta['streams'])!=2
                or not {'mov','mp4'}<=set(meta['format']['format_name'].split(','))
                or Fraction(meta['format']['start_time'])!=0):
            raise ValueError(ERROR)
        for stream in (videos[0],sounds[0]):clock(stream)
        payload=probe(['-read_intervals',f'%+#{MAX_PACKETS}','-show_entries',
                       'packet=stream_index,pts,dts,duration'],'compact=p=0:nk=0')
        lines=[line for line in payload.decode('ascii').splitlines() if line]
        if not 0<len(lines)<MAX_PACKETS:raise ValueError(ERROR)
        rows=[dict(part.split('=',1) for part in line.split('|') if '=' in part) for line in lines]
        return inspect_clocks(videos[0],sounds[0],rows)
    except (KeyError,TypeError,ZeroDivisionError,OSError,ValueError,subprocess.SubprocessError) as exc:
        raise ValueError(ERROR) from exc
    finally:
        LOCK.release()
