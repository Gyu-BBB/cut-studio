"""Experimental, isolated 29.97 DF cuts with a rational native timeline."""
from fractions import Fraction as F
from pathlib import Path
import json
import re
import subprocess
import tempfile
import threading
import uuid

PROFILE='30000/1001'
FRAME_DURATION=F(1001,30000)
FORM='cut-studio-fractional-v1'
ROOT='fractional-projects-v1'
MAX_FRAMES=120
MAX_SOURCE=240
MAX_BYTES=24*1024*1024
MAX_OUTPUT=12*1024*1024
MAX_PROJECTS=40
DIMS={(320,180),(640,360),(1280,720)}
MODE='CUT_STUDIO_EXPERIMENTAL_FRACTIONAL'
ERROR='실험 편집기는 29.97 fps Rec.709 무음 영상의 단일 컷 트랙만 지원해요.'
MEDIA='검증된 무음 Rec.709 30000/1001 정속 H.264 MP4 원본을 사용하세요.'
STALE='다른 편집에서 이미 저장했어요. 다시 열고 수정하세요.'
BUSY='다른 실험 프로젝트를 확인하거나 출력 중이에요.'
ID=re.compile(r'[a-f0-9]{32}')
ASSET=re.compile(r'[A-Za-z0-9_-]{1,64}')
LOCK=threading.RLock()
WORK=threading.BoundedSemaphore(1)


def _id(value,pattern):
    return type(value) is str and pattern.fullmatch(value) is not None


def validate(raw):
    if (type(raw) is not dict or set(raw)!={'schema','id','name','frameRate','width','height','revision','cuts'}
        or raw['schema']!=FORM or not _id(raw['id'],ID)
        or type(raw['name']) is not str or not 1<=len(raw['name'])<=60 or any(ord(c)<32 or ord(c)==127 for c in raw['name'])
        or raw['frameRate']!=PROFILE or type(raw['width']) is not int or type(raw['height']) is not int
        or (raw['width'],raw['height']) not in DIMS or type(raw['revision']) is not int
        or not 1<=raw['revision']<2_000_000_000 or type(raw['cuts']) is not list or len(raw['cuts'])>4):
        raise ValueError(ERROR)
    length=0
    for c in raw['cuts']:
        if (type(c) is not dict or set(c)!={'assetId','sourceInFrame','lengthFrames'} or not _id(c['assetId'],ASSET)
            or type(c['sourceInFrame']) is not int or type(c['lengthFrames']) is not int
            or not 0<=c['sourceInFrame']<MAX_SOURCE or not 1<=c['lengthFrames']<=MAX_FRAMES
            or c['sourceInFrame']+c['lengthFrames']>MAX_SOURCE):
            raise ValueError(ERROR)
        length+=c['lengthFrames']
    if length>MAX_FRAMES:raise ValueError(ERROR)
    return raw


def path_for(data, identifier):
    if not _id(identifier,ID):raise ValueError(ERROR)
    root=data/ROOT
    p=root/(identifier+'.json')
    if root.is_symlink() or p.is_symlink():raise ValueError(ERROR)
    return p


def open_project(data, identifier):
    path=path_for(data,identifier)
    if path.stat().st_size>8192:raise ValueError(ERROR)
    with path.open(encoding='utf-8') as f:return validate(json.load(f))


def new_project(data, raw, write):
    if type(raw) is not dict or set(raw)!={'name','width','height'}:raise ValueError(ERROR)
    candidate=validate({**raw,'schema':FORM,'id':uuid.uuid4().hex,'frameRate':PROFILE,'revision':1,'cuts':[]})
    with LOCK:
        p=path_for(data,candidate['id'])
        if not p.parent.exists():p.parent.mkdir(mode=0o700)
        if sum(1 for _ in p.parent.glob('*.json'))>=MAX_PROJECTS:raise ValueError(ERROR)
        write(p,candidate,sync_before_publish=True)
    return candidate


def probe(path, ffprobe, file_input, dims, needed=None):
    if (path.suffix.lower()!='.mp4' or path.is_symlink() or not path.is_file()
            or not 1<=path.stat().st_size<=(MAX_BYTES if needed is None else MAX_OUTPUT)):raise ValueError(MEDIA)
    base=[ffprobe,'-v','error',*file_input('.mp4'),'-enable_drefs','0','-use_absolute_path','0']
    def read(args):
        result=subprocess.run([*base,*args,'-of','json',str(path)],check=True,capture_output=True,timeout=8)
        if result.stderr or len(result.stdout)>1_000_000:raise ValueError(MEDIA)
        return json.loads(result.stdout)
    try:
        streams=read(['-show_streams'])['streams']
        if len(streams)!=1:raise ValueError(MEDIA)
        v=streams[0]
        data=(v.get('codec_type'),v.get('codec_name'),v.get('codec_tag_string'),v.get('pix_fmt'),
              v.get('sample_aspect_ratio'),v.get('color_range'),v.get('color_space'),
              v.get('color_primaries'),v.get('color_transfer'),v.get('field_order'))
        if (data!=('video','h264','avc1','yuv420p','1:1','tv','bt709','bt709','bt709','progressive')
            or (v['width'],v['height'])!=dims or v.get('disposition',{}).get('attached_pic')
            or v.get('side_data_list') or v['avg_frame_rate']!=PROFILE or v['r_frame_rate']!=PROFILE
            or v['start_pts']!=0):raise ValueError(MEDIA)
        frames=int(v['nb_frames']);tb=F(v['time_base'])
        if (not 1<=frames<=MAX_SOURCE or tb<=0 or F(v['duration_ts'])*tb!=frames*FRAME_DURATION
            or needed is not None and frames!=needed):raise ValueError(MEDIA)
        records=read(['-read_intervals',f'%+#{MAX_SOURCE+5}','-select_streams','v:0',
                      '-show_frames','-show_entries','frame=best_effort_timestamp,duration'])['frames']
        if len(records)!=frames or any(F(row['best_effort_timestamp'])*tb!=i*FRAME_DURATION
            or F(row['duration'])*tb!=FRAME_DURATION for i,row in enumerate(records)):
            raise ValueError(MEDIA)
        return frames
    except (KeyError,TypeError,ValueError,ZeroDivisionError,subprocess.SubprocessError,OSError):
        raise ValueError(MEDIA) from None


def sources(project, read_asset, ffprobe, file_input):
    result={}
    for clip in project['cuts']:
        aid=clip['assetId']
        if aid not in result:
            try:asset,path=read_asset(aid)
            except (FileNotFoundError,ValueError):raise ValueError(MEDIA) from None
            if asset.get('type')!='video' or asset.get('hasAudio'):raise ValueError(MEDIA)
            result[aid]=(path,probe(path,ffprobe,file_input,(project['width'],project['height'])))
        if clip['sourceInFrame']+clip['lengthFrames']>result[aid][1]:raise ValueError(MEDIA)
    return result


def save(data, candidate, write, read_asset, ffprobe, file_input):
    p=validate(candidate)
    if not WORK.acquire(blocking=False):raise ValueError(BUSY)
    try:
        sources(p,read_asset,ffprobe,file_input)
        with LOCK:
            prev=open_project(data,p['id'])
            if prev['revision']!=p['revision']:raise ValueError(STALE)
            if (prev['width'],prev['height'])!=(p['width'],p['height']):raise ValueError(ERROR)
            p=validate({**p,'revision':p['revision']+1})
            write(path_for(data,p['id']),p,sync_before_publish=True)
            return p
    finally:WORK.release()


def render(data, raw, read_asset, ffprobe, ffmpeg, file_input):
    if type(raw) is not dict or set(raw)!={'id','revision'} or type(raw['revision']) is not int:
        raise ValueError(ERROR)
    if not WORK.acquire(blocking=False):raise ValueError(BUSY)
    try:
        project=open_project(data,raw['id'])
        if raw['revision']!=project['revision']:raise ValueError(STALE)
        if not project['cuts']:raise ValueError(ERROR)
        media=sources(project,read_asset,ffprobe,file_input)
        dims=project['width'],project['height']
        args=[ffmpeg,'-v','error','-nostdin','-filter_complex_threads','1']
        clips=project['cuts'];parts=[];frames=0
        for i,c in enumerate(clips):
            fp=media[c['assetId']][0]
            args.extend([*file_input('.mp4'),'-enable_drefs','0','-use_absolute_path','0','-threads','1','-i',str(fp)])
            start,last=c['sourceInFrame'],c['sourceInFrame']+c['lengthFrames']
            parts.append(f'[{i}:v]trim=start_frame={start}:end_frame={last},setpts=PTS-STARTPTS[c{i}]')
            frames+=c['lengthFrames']
        labels=''.join(f'[c{i}]' for i in range(len(clips)))
        if len(clips)>1:
            parts.append(f'{labels}concat=n={len(clips)}:v=1:a=0[v]')
            labels='[v]'
        parts.append(f'{labels}settb=1/30000,setpts=N*1001[out]')
        with tempfile.TemporaryDirectory(prefix='cut-fractional-') as directory:
            result=Path(directory)/'preview.mp4'
            try:
                subprocess.run([*args,'-filter_complex',';'.join(parts),'-map','[out]','-an','-sn','-dn',
                    '-map_metadata','-1','-map_chapters','-1','-write_tmcd','0','-c:v','libx264','-threads','1',
                    '-preset','ultrafast','-crf','14','-pix_fmt','yuv420p','-color_range','tv','-colorspace','bt709',
                    '-color_primaries','bt709','-color_trc','bt709',
                    '-x264-params','colorprim=bt709:transfer=bt709:colormatrix=bt709','-frames:v',str(frames),'-r',PROFILE,
                    '-fps_mode','cfr','-video_track_timescale','30000','-movie_timescale','30000',
                    '-fs',str(MAX_OUTPUT),'-movflags','+faststart+write_colr',str(result)],capture_output=True,check=True,timeout=25)
            except (subprocess.SubprocessError,OSError):
                raise ValueError('29.97 fps 실험 출력을 만들지 못했어요.') from None
            probe(result,ffprobe,file_input,dims,needed=frames)
            return result.read_bytes()
    finally:WORK.release()
