"""Experimental, isolated fractional cuts with a rational native timeline."""
from fractions import Fraction as F
from math import lcm
from pathlib import Path
import json
import os
import re
import subprocess
import stat
import tempfile
import threading
import uuid

import fractional_audio
import clip_retime
import native_aac_clock
import source_df

PROFILE='30000/1001'
PROFILES={rate:source_df.RATE[rate] for rate in (PROFILE,'24000/1001','60000/1001')}


def clock_spec(rate):
    if type(rate) is not str or rate not in PROFILES:raise ValueError(ERROR)
    nominal,mode,drop=PROFILES[rate]
    return nominal,mode,drop,F(1001,nominal*1000),'00:00:00;00' if drop else '00:00:00:00'
FORM='cut-studio-fractional-v1'
ROOT='fractional-projects-v1'
MAX_FRAMES=120
MAX_SOURCE=240
MAX_BYTES=24*1024*1024
MAX_OUTPUT=12*1024*1024
MAX_PROJECTS=40
DIMS={(320,180),(640,360),(1280,720)}
MODE='CUT_STUDIO_EXPERIMENTAL_FRACTIONAL'
ERROR='실험 편집기는 23.976/29.97/59.94 fps Rec.709 영상의 단일 컷 트랙만 지원해요.'
MEDIA='검증된 프로젝트와 같은 프레임 속도의 Rec.709 정속 H.264 MP4 원본을 사용하세요.'
AUDIO='소리는 0에서 시작하는 48 kHz 스테레오 AAC만 지원해요. 소리 편집점은 정수 샘플로 맞춰야 해요 (29.97/59.94 fps는 5프레임 단위).'
PCM_RATE=48000
PCM_BYTES=6


def samples(frames, rate):
    result=frames*clock_spec(rate)[3]*PCM_RATE
    if result.denominator!=1:raise ValueError(AUDIO)
    return int(result)

STALE='다른 편집에서 이미 저장했어요. 다시 열고 수정하세요.'
BUSY='다른 실험 프로젝트를 확인하거나 출력 중이에요.'
UPPER='위 영상 트랙은 현재 시퀀스 안에서 겹치지 않는 무음 원본 컷만 지원해요.'
ID=re.compile(r'[a-f0-9]{32}')
ASSET=re.compile(r'[A-Za-z0-9_-]{1,64}')
REEL=re.compile(r'[A-Z0-9_][A-Z0-9_.-]{0,7}')
LOCK=threading.RLock()
WORK=threading.BoundedSemaphore(1)


def _id(value,pattern):
    return type(value) is str and pattern.fullmatch(value) is not None


def has_gaps(project):
    return bool(project.get('tailGapFrames') or any(c.get('gapBeforeFrames') for c in project['cuts']))


def gap_bound(value):
    return type(value) is int and 0<=value<=MAX_FRAMES


def validate(raw):
    keys={'schema','id','name','frameRate','width','height','revision','cuts'}
    if (type(raw) is not dict or set(raw)-{'startTimecode','edlReels','tailGapFrames','audioClips','audioMixer','upperCuts'}!=keys
        or raw['schema']!=FORM or not _id(raw['id'],ID)
        or type(raw['name']) is not str or not 1<=len(raw['name'])<=60 or any(ord(c)<32 or ord(c)==127 for c in raw['name'])
        or type(raw['width']) is not int or type(raw['height']) is not int
        or (raw['width'],raw['height']) not in DIMS or type(raw['revision']) is not int
        or not 1<=raw['revision']<2_000_000_000 or type(raw['cuts']) is not list or len(raw['cuts'])>4):
        raise ValueError(ERROR)
    nominal,_,drop,_,_=clock_spec(raw['frameRate'])
    if 'startTimecode' in raw and not source_df.label_ok(raw['startTimecode'],nominal,drop):raise ValueError(ERROR)
    tail=raw.get('tailGapFrames',0)
    if not gap_bound(tail) or tail and not raw['cuts']:raise ValueError(ERROR)
    length=tail
    for c in raw['cuts']:
        if (type(c) is not dict or set(c)-{'gapBeforeFrames'}!={'assetId','sourceInFrame','lengthFrames'}
            or not gap_bound(c.get('gapBeforeFrames',0)) or not _id(c['assetId'],ASSET)
            or type(c['sourceInFrame']) is not int or type(c['lengthFrames']) is not int
            or not 0<=c['sourceInFrame']<MAX_SOURCE or not 1<=c['lengthFrames']<=MAX_FRAMES
            or c['sourceInFrame']+c['lengthFrames']>MAX_SOURCE):
            raise ValueError(ERROR)
        length+=c.get('gapBeforeFrames',0)+c['lengthFrames']
    if length>MAX_FRAMES:raise ValueError(ERROR)
    upper=raw.get('upperCuts',[])
    if type(upper) is not list or len(upper)>4 or upper and not raw['cuts']:raise ValueError(UPPER)
    upper_ranges=[]
    for c in upper:
        if (type(c) is not dict or set(c)!={'assetId','sourceInFrame','timelineFrame','lengthFrames'}
            or not _id(c['assetId'],ASSET) or type(c['sourceInFrame']) is not int or not 0<=c['sourceInFrame']<MAX_SOURCE
            or not gap_bound(c['timelineFrame']) or not gap_bound(c['lengthFrames']) or not c['lengthFrames']
            or c['sourceInFrame']+c['lengthFrames']>MAX_SOURCE or c['timelineFrame']+c['lengthFrames']>length):
            raise ValueError(UPPER)
        upper_ranges.append((c['timelineFrame'], c['timelineFrame']+c['lengthFrames']))
    upper_ranges.sort()
    if any(a[1]>b[0] for a,b in zip(upper_ranges,upper_ranges[1:])):raise ValueError(UPPER)
    if 'audioMixer' in raw:fractional_audio.checked_mixer(raw['audioMixer'])
    overlay=raw.get('audioClips',[])
    if type(overlay) is not list or len(overlay)>4 or overlay and not raw['cuts']:
        raise ValueError(fractional_audio.ALIGN)
    ranges=[]
    if overlay:samples(length,raw['frameRate'])
    for a in overlay:
        if (type(a) is not dict or set(a)!={'assetId','sourceInFrame','timelineFrame','lengthFrames'}
            or not _id(a['assetId'],ASSET) or type(a['sourceInFrame']) is not int
            or not 0<=a['sourceInFrame']<MAX_SOURCE or not gap_bound(a['timelineFrame'])
            or not gap_bound(a['lengthFrames']) or not a['lengthFrames']
            or a['sourceInFrame']+a['lengthFrames']>MAX_SOURCE
            or a['timelineFrame']+a['lengthFrames']>length):
            raise ValueError(fractional_audio.ALIGN)
        for frame in (a['sourceInFrame'],a['timelineFrame'],a['lengthFrames']):samples(frame,raw['frameRate'])
        ranges.append((a['timelineFrame'],a['timelineFrame']+a['lengthFrames']))
    ranges.sort()
    if any(a[1]>b[0] for a,b in zip(ranges,ranges[1:])):raise ValueError(fractional_audio.ALIGN)
    if 'edlReels' in raw:
        reels=raw['edlReels']
        ids={c['assetId'] for c in raw['cuts']}
        if (raw['frameRate']!=PROFILE or not isinstance(reels,dict) or not 1<=len(reels)<=4
            or set(reels)!=ids or any(not _id(r,REEL) or r in ('BL','BLACK') for r in reels.values())
            or len(set(reels.values()))!=len(reels)):raise ValueError(ERROR)
    return raw


def path_for(data, identifier):
    if not _id(identifier,ID):raise ValueError(ERROR)
    root=data/ROOT
    p=root/(identifier+'.json')
    if root.is_symlink() or p.is_symlink():raise ValueError(ERROR)
    return p


def open_project(data, identifier):
    path=path_for(data,identifier)
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    with os.fdopen(fd,'rb') as f:
        info=os.fstat(f.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_nlink!=1 or not 0<info.st_size<=8192:raise ValueError(ERROR)
        raw=f.read(8193)
        if len(raw)>8192:raise ValueError(ERROR)
        document=validate(json.loads(raw.decode('utf-8')))
        if document['id']!=identifier:raise ValueError(ERROR)
        return document


def list_projects(data):
    root=data/ROOT
    with LOCK:
        if not root.exists() and not root.is_symlink():return []
        if root.is_symlink() or not root.is_dir():raise ValueError(ERROR)
        rows=[]
        with os.scandir(root) as entries:
            for i,entry in enumerate(entries):
                # The store supports at most MAX_PROJECTS; cap corrupt or foreign entries too.
                if i>=MAX_PROJECTS*4:break
                if not entry.name.endswith('.json') or not entry.is_file(follow_symlinks=False):continue
                identifier=entry.name[:-5]
                if not _id(identifier,ID):continue
                try:project=open_project(data,identifier)
                except (ValueError,OSError):continue
                rows.append({k:project[k] for k in ('id','name','frameRate','width','height','revision')})
                if len(rows)==MAX_PROJECTS:break
        return sorted(rows,key=lambda p:(p['name'].casefold(),p['id']))


def new_project(data, raw, write):
    if type(raw) is not dict or set(raw)-{'frameRate'}!={'name','width','height'}:raise ValueError(ERROR)
    candidate=validate({**raw,'schema':FORM,'id':uuid.uuid4().hex,'frameRate':raw.get('frameRate',PROFILE),'revision':1,'cuts':[]})
    with LOCK:
        p=path_for(data,candidate['id'])
        if not p.parent.exists():p.parent.mkdir(mode=0o700)
        if sum(1 for _ in p.parent.glob('*.json'))>=MAX_PROJECTS:raise ValueError(ERROR)
        write(p,candidate,sync_before_publish=True)
    return candidate


def timecode_index(label,nominal,drop):
    if not source_df.label_ok(label,nominal,drop):raise ValueError(MEDIA)
    h,m,s,f=map(int,re.split('[:;]',label))
    minute=h*60+m
    return (minute*60+s)*nominal+f-drop*(minute-minute//10)


def verify_timecode(track, video, frames, read, rate):
    nominal,_,drop,step,_=clock_spec(rate)
    label=track.get('tags',{}).get('timecode')
    expected=timecode_index(label,nominal,drop)
    tb=F(track['time_base'])
    if (video.get('tags',{}).get('timecode')!=label or track['avg_frame_rate']!=rate
            or track['start_pts']!=0 or track['nb_frames']!='1' or tb<=0
            or F(track['duration_ts'])*tb!=frames*step):
        raise ValueError(MEDIA)
    packets=read(['-read_intervals','%+#2','-select_streams','d:0','-show_packets','-show_data',
                  '-show_entries','packet=pts,dts,duration,size,data'])['packets']
    if len(packets)!=1:raise ValueError(MEDIA)
    packet=packets[0]
    raw=re.match(r'\n00000000: ([0-9a-f]{4}) ([0-9a-f]{4}) +',packet['data'])
    if (packet['pts']!=0 or packet['dts']!=0 or packet['size']!='4'
            or F(packet['duration'])*tb!=frames*step
            or raw is None or int(''.join(raw.groups()),16)!=expected):
        raise ValueError(MEDIA)
    return label


def probe(path, ffprobe, file_input, dims, rate, needed=None, output_audio=False, output_clock=None):
    _,_,_,step,_=clock_spec(rate)
    suffix='.mov' if output_audio else '.mp4'
    if (path.suffix.lower()!=suffix or path.is_symlink() or not path.is_file()
            or not 1<=path.stat().st_size<=(MAX_BYTES if needed is None else MAX_OUTPUT)):raise ValueError(MEDIA)
    base=[ffprobe,'-v','error',*file_input(suffix),'-enable_drefs','0','-use_absolute_path','0']
    def read(args):
        result=subprocess.run([*base,*args,'-of','json',str(path)],check=True,capture_output=True,timeout=8)
        if result.stderr or len(result.stdout)>1_000_000:raise ValueError(MEDIA)
        return json.loads(result.stdout)
    try:
        streams=read(['-show_streams'])['streams']
        videos=[v for v in streams if v.get('codec_type')=='video']
        audios=[a for a in streams if a.get('codec_type')=='audio']
        clocks=[t for t in streams if t.get('codec_type')=='data' and t.get('codec_tag_string')=='tmcd']
        if (len(videos)!=1 or len(audios)>1 or len(clocks)>1 or len(streams)!=1+len(audios)+len(clocks)
            or needed is not None and (len(clocks)!=1 or bool(audios)!=output_audio)):
            raise ValueError(MEDIA)
        v=videos[0]
        data=(v.get('codec_type'),v.get('codec_name'),v.get('codec_tag_string'),v.get('pix_fmt'),
              v.get('sample_aspect_ratio'),v.get('color_range'),v.get('color_space'),
              v.get('color_primaries'),v.get('color_transfer'),v.get('field_order'))
        if (data!=('video','h264','avc1','yuv420p','1:1','tv','bt709','bt709','bt709','progressive')
            or (v['width'],v['height'])!=dims or v.get('disposition',{}).get('attached_pic')
            or v.get('side_data_list') or v['avg_frame_rate']!=rate or v['r_frame_rate']!=rate
            or v['start_pts']!=0):raise ValueError(MEDIA)
        frames=int(v['nb_frames']);tb=F(v['time_base'])
        if (not 1<=frames<=MAX_SOURCE or tb<=0 or F(v['duration_ts'])*tb!=frames*step
            or needed is not None and frames!=needed):raise ValueError(MEDIA)
        records=read(['-read_intervals',f'%+#{MAX_SOURCE+5}','-select_streams','v:0',
                      '-show_frames','-show_entries','frame=best_effort_timestamp,duration'])['frames']
        if len(records)!=frames or any(F(row['best_effort_timestamp'])*tb!=i*step
            or F(row['duration'])*tb!=step for i,row in enumerate(records)):
            raise ValueError(MEDIA)
        clock=None
        if clocks:
            clock=verify_timecode(clocks[0],v,frames,read,rate)
        elif v.get('tags',{}).get('timecode'):
            # A label without a verified native track is not source clock proof.
            raise ValueError(MEDIA)
        if needed is not None and clock!=output_clock:raise ValueError(MEDIA)
        audio_samples=0
        if audios:
            a=audios[0]
            if (a.get('codec_type')!='audio' or a.get('channels')!=2 or a.get('channel_layout')!='stereo'
                or a.get('sample_rate')!='48000' or a.get('time_base')!='1/48000' or a.get('start_pts')!=0
                or type(a.get('duration_ts')) is not int):
                raise ValueError(AUDIO)
            audio_samples=a['duration_ts']
            if output_audio:
                if a.get('codec_name')!='pcm_s24le' or audio_samples!=samples(frames,rate):raise ValueError(AUDIO)
            else:
                if (clip_retime.reverse_audio_source_info(a)!=audio_samples or a.get('codec_tag_string')!='mp4a'
                    or not 0<audio_samples<=PCM_RATE*11):
                    raise ValueError(AUDIO)
                packets=read(['-read_intervals','%+#540','-select_streams','a:0','-show_packets',
                    '-show_entries','packet=pts,duration:packet_side_data=side_data_type,skip_samples,discard_padding'])
                if (not clip_retime.reverse_audio_packets(packets['packets'],audio_samples)
                    or native_aac_clock.verify(path,{'streams':streams},ffprobe,file_input('.mp4'))!=audio_samples):
                    raise ValueError(AUDIO)
        return frames,audio_samples,clock
    except (KeyError,TypeError,ValueError,ZeroDivisionError,subprocess.SubprocessError,OSError) as exc:
        raise ValueError(AUDIO if str(exc)==AUDIO else MEDIA) from None


def inspect_source(raw, read_asset, ffprobe, file_input):
    if (type(raw) is not dict or set(raw)-{'frameRate'}!={'assetId','width','height'} or not _id(raw['assetId'],ASSET)
        or type(raw['width']) is not int or type(raw['height']) is not int
        or (raw['width'],raw['height']) not in DIMS):
        raise ValueError(MEDIA)
    rate=raw.get('frameRate',PROFILE)
    clock_spec(rate)
    if not WORK.acquire(blocking=False):raise ValueError(BUSY)
    try:
        try:a,path=read_asset(raw['assetId'])
        except (FileNotFoundError,ValueError):raise ValueError(MEDIA) from None
        if a.get('type')!='video':raise ValueError(MEDIA)
        n,audio,clock=probe(path,ffprobe,file_input,(raw['width'],raw['height']),rate)
        if bool(a.get('hasAudio'))!=bool(audio):raise ValueError(AUDIO)
        return {'assetId':raw['assetId'],'frameRate':rate,'frameCount':n,'startTimecode':clock,'hasAudio':bool(audio)}
    finally:WORK.release()


def inspect_audio(raw, read_asset, ffprobe, file_input):
    if type(raw) is not dict or set(raw)!={'assetId'} or not _id(raw['assetId'],ASSET):
        raise ValueError(fractional_audio.SOURCE)
    if not WORK.acquire(blocking=False):raise ValueError(BUSY)
    try:
        _,count=fractional_audio.probe(raw['assetId'],read_asset,ffprobe,file_input)
        return {'assetId':raw['assetId'],'samples':count}
    finally:WORK.release()


def audio_sources(project,read_asset,ffprobe,file_input):
    result={}
    for clip in project.get('audioClips',[]):
        aid=clip['assetId']
        if aid not in result:result[aid]=fractional_audio.probe(aid,read_asset,ffprobe,file_input)
        if samples(clip['sourceInFrame']+clip['lengthFrames'],project['frameRate'])>result[aid][1]:
            raise ValueError(fractional_audio.ALIGN)
    return result


def sources(project, read_asset, ffprobe, file_input):
    result={}
    rate=project['frameRate']
    for clip in project['cuts']:
        aid=clip['assetId']
        if aid not in result:
            try:asset,path=read_asset(aid)
            except (FileNotFoundError,ValueError):raise ValueError(MEDIA) from None
            if asset.get('type')!='video':raise ValueError(MEDIA)
            frame_count,audio_samples,_=probe(path,ffprobe,file_input,(project['width'],project['height']),rate)
            if bool(asset.get('hasAudio'))!=bool(audio_samples):raise ValueError(AUDIO)
            result[aid]=(path,frame_count,audio_samples)
        end=clip['sourceInFrame']+clip['lengthFrames']
        if end>result[aid][1]:raise ValueError(MEDIA)
        if result[aid][2] and samples(end,rate)>result[aid][2]:raise ValueError(AUDIO)
        if result[aid][2]:samples(clip['sourceInFrame'],rate)
    if any(row[2] for row in result.values()):
        samples(project.get('tailGapFrames',0),rate)
        for clip in project['cuts']:
            samples(clip.get('gapBeforeFrames',0),rate)
            samples(clip['lengthFrames'],rate)
    return result


def upper_sources(project, read_asset, ffprobe, file_input):
    result={}
    for clip in project.get('upperCuts',[]):
        aid=clip['assetId']
        if aid not in result:
            try:asset,path=read_asset(aid)
            except (OSError,ValueError):raise ValueError(UPPER) from None
            if asset.get('type')!='video' or asset.get('hasAudio'):raise ValueError(UPPER)
            count,audio,_=probe(path,ffprobe,file_input,(project['width'],project['height']),project['frameRate'])
            if audio:raise ValueError(UPPER)
            result[aid]=(path,count,0)
        if clip['sourceInFrame']+clip['lengthFrames']>result[aid][1]:raise ValueError(UPPER)
    return result


def picture_spans(project):
    # All rectangles are opaque and full frame. Select the visible source
    # at integer timeline boundaries, never round a filter's seconds clock.
    base=[]
    pos=0
    for c in project['cuts']:
        gap=c.get('gapBeforeFrames',0)
        if gap:base.append((pos,pos+gap,None,0));pos+=gap
        n=c['lengthFrames']
        base.append((pos,pos+n,c['assetId'],c['sourceInFrame']));pos+=n
    tail=project.get('tailGapFrames',0)
    if tail:base.append((pos,pos+tail,None,0));pos+=tail
    top=[(c['timelineFrame'],c['timelineFrame']+c['lengthFrames'],c['assetId'],c['sourceInFrame'])
         for c in project.get('upperCuts',[])]
    marks=sorted({x for span in base+top for x in span[:2]})
    pieces=[]
    for start,end in zip(marks,marks[1:]):
        lo,_,aid,source=next(span for span in top+base if span[0]<=start<span[1])
        first=source+start-lo if aid is not None else 0
        if pieces and pieces[-1][0]==aid:
            a,b,n=pieces[-1]
            if aid is None or b+n==first:
                pieces[-1]=(a,b,n+end-start)
                continue
        pieces.append((aid,first,end-start))
    return pieces


def save(data, candidate, write, read_asset, ffprobe, file_input):
    p=validate(candidate)
    if not WORK.acquire(blocking=False):raise ValueError(BUSY)
    try:
        sources(p,read_asset,ffprobe,file_input)
        audio_sources(p,read_asset,ffprobe,file_input)
        upper_sources(p,read_asset,ffprobe,file_input)
        with LOCK:
            prev=open_project(data,p['id'])
            if prev['revision']!=p['revision']:raise ValueError(STALE)
            if (prev['width'],prev['height'],prev['frameRate'])!=(p['width'],p['height'],p['frameRate']):raise ValueError(ERROR)
            p=validate({**p,'revision':p['revision']+1})
            write(path_for(data,p['id']),p,sync_before_publish=True)
            return p
    finally:WORK.release()


def pcm(ffmpeg,path,file_input,count):
    # Trim decoded AAC padding after opening at stream zero. PCM MOV output
    # must decode to the exact requested extent without truncating anything.
    ext=path.suffix.lower()
    filters=['-af',f'atrim=end_sample={count}'] if ext=='.mp4' else []
    safe=['-enable_drefs','0','-use_absolute_path','0'] if ext in ('.mp4','.mov') else []
    try:
        result=subprocess.run([ffmpeg,'-v','error','-nostdin','-threads','1',*file_input(ext),
            *safe,'-i',str(path),'-map','0:a:0','-vn',
            *filters,'-c:a','pcm_s24le','-f','s24le','-'],capture_output=True,check=True,timeout=8)
    except (OSError,subprocess.SubprocessError):raise ValueError(AUDIO) from None
    if result.stderr or len(result.stdout)!=count*PCM_BYTES:raise ValueError(AUDIO)
    return result.stdout


def render(data, raw, read_asset, ffprobe, ffmpeg, file_input):
    if type(raw) is not dict or set(raw)!={'id','revision'} or type(raw['revision']) is not int:
        raise ValueError(ERROR)
    if not WORK.acquire(blocking=False):raise ValueError(BUSY)
    try:
        project=open_project(data,raw['id'])
        rate=project['frameRate']
        nominal,_,_,_,zero=clock_spec(rate)
        ticks=nominal*1000
        clock=project.get('startTimecode',zero)
        if raw['revision']!=project['revision']:raise ValueError(STALE)
        if not project['cuts']:raise ValueError(ERROR)
        media=sources(project,read_asset,ffprobe,file_input)
        overlay=audio_sources(project,read_asset,ffprobe,file_input)
        pictures={**media,**upper_sources(project,read_asset,ffprobe,file_input)}
        dims=project['width'],project['height']
        args=[ffmpeg,'-v','error','-nostdin','-filter_complex_threads','1']
        clips=project['cuts'];parts=[];names=[];frames=0;inputs=0
        for i,(aid,first,length) in enumerate(picture_spans(project)):
            name=f'c{i}'
            if aid is None:
                chain=f'color=c=black:s={dims[0]}x{dims[1]}:r={rate},format=yuv420p,setsar=1,trim=end_frame={length}'
            else:
                fp=pictures[aid][0]
                args.extend([*file_input('.mp4'),'-enable_drefs','0','-use_absolute_path','0','-threads','1','-i',str(fp)])
                chain=f'[{inputs}:v]trim=start_frame={first}:end_frame={first+length}'
                inputs+=1
            parts.append(f'{chain},setpts=PTS-STARTPTS[{name}]')
            names.append(f'[{name}]');frames+=length
        labels=''.join(names)
        if len(names)>1:
            parts.append(f'{labels}concat=n={len(names)}:v=1:a=0[v]')
            labels='[v]'
        parts.append(f'{labels}settb=1/{ticks},setpts=N*1001[out]')
        with tempfile.TemporaryDirectory(prefix='cut-fractional-') as directory:
            embedded=any(row[2] for row in media.values())
            audible=embedded or bool(overlay)
            result=Path(directory)/('preview.mov' if audible else 'preview.mp4')
            audio_args=['-an'];expected=b''
            if embedded:
                pcm_by_id={}
                blocks=[]
                for c in clips:
                    gap=samples(c.get('gapBeforeFrames',0),rate)
                    if gap:blocks.append(bytes(gap*PCM_BYTES))
                    aid=c['assetId'];fp,_,count=media[aid]
                    take=samples(c['lengthFrames'],rate)
                    if count:
                        if aid not in pcm_by_id:pcm_by_id[aid]=pcm(ffmpeg,fp,file_input,count)
                        start=samples(c['sourceInFrame'],rate)
                        block=pcm_by_id[aid][start*PCM_BYTES:(start+take)*PCM_BYTES]
                        if len(block)!=take*PCM_BYTES:raise ValueError(AUDIO)
                    else:block=bytes(take*PCM_BYTES)
                    blocks.append(block)
                tail=samples(project.get('tailGapFrames',0),rate)
                if tail:blocks.append(bytes(tail*PCM_BYTES))
                expected=b''.join(blocks)
                if len(expected)!=samples(frames,rate)*PCM_BYTES:raise ValueError(AUDIO)
            mixer=project.get('audioMixer')
            use_mixer=audible and fractional_audio.has_mixer(mixer)
            track=[]
            if overlay:
                wav={}
                for c in project['audioClips']:
                    aid=c['assetId'];fp,count=overlay[aid]
                    if aid not in wav:wav[aid]=pcm(ffmpeg,fp,file_input,count)
                    start=samples(c['sourceInFrame'],rate)*PCM_BYTES
                    take=samples(c['lengthFrames'],rate)*PCM_BYTES
                    fraction=wav[aid][start:start+take]
                    if len(fraction)!=take:raise ValueError(AUDIO)
                    track.append((samples(c['timelineFrame'],rate),fraction))
            if use_mixer:
                expected=fractional_audio.weighted(samples(frames,rate),expected,track,mixer)
            elif track:
                mixed=bytearray(expected) if embedded else bytearray(samples(frames,rate)*PCM_BYTES)
                for at,body in track:fractional_audio.mix(mixed,at,body)
                expected=bytes(mixed)
            if audible:
                pcm_input=Path(directory)/'cuts.s24'
                pcm_input.write_bytes(expected)
                args.extend(['-f','s24le','-ar','48000','-ac','2','-channel_layout','stereo','-i',str(pcm_input)])
                audio_args=['-map',f'{inputs}:a:0','-c:a','pcm_s24le']
            try:
                subprocess.run([*args,'-filter_complex',';'.join(parts),'-map','[out]',*audio_args,'-sn','-dn',
                    '-map_metadata','-1','-map_chapters','-1','-write_tmcd','1','-timecode',clock,'-c:v','libx264','-threads','1',
                    '-preset','ultrafast','-crf','14','-pix_fmt','yuv420p','-color_range','tv','-colorspace','bt709',
                    '-color_primaries','bt709','-color_trc','bt709',
                    '-x264-params','colorprim=bt709:transfer=bt709:colormatrix=bt709','-frames:v',str(frames),'-r',rate,
                    '-fps_mode','cfr','-video_track_timescale',str(ticks),'-movie_timescale',str(lcm(ticks,PCM_RATE) if audible else ticks),
                    '-fs',str(MAX_OUTPUT),'-movflags','+faststart+write_colr',str(result)],capture_output=True,check=True,timeout=25)
            except (subprocess.SubprocessError,OSError):
                raise ValueError('정확한 프레임 속도의 실험 출력을 만들지 못했어요.') from None
            probe(result,ffprobe,file_input,dims,rate,needed=frames,output_audio=audible,output_clock=clock)
            if audible and pcm(ffmpeg,result,file_input,samples(frames,rate))!=expected:raise ValueError(AUDIO)
            suffix={24:'23976',30:'2997',60:'5994'}[nominal]
            return f'fractional-{suffix}{result.suffix}',result.read_bytes()
    finally:WORK.release()
