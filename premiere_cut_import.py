"""Strict portable Cut Studio picture cuts import, not a .prproj reader."""
import json
import re
import subprocess
import threading
import time
import unicodedata
from fractions import Fraction

FORMAT = '지원하는 Premiere UXP 영상 컷 JSON이 아니에요. Premiere 프로젝트(.prproj)는 열 수 없어요.'
MATCH = '각 원본에 현재 프로젝트의 서로 다른 영상 파일을 직접 연결해 주세요.'
MEDIA = '선택한 영상의 고정 프레임, 크기 또는 원본 구간을 확인할 수 없어요.'
SCHEMA = 'cut-studio-premiere-picture-cuts-v1'
TICKS = 254016000000
TICK_RATES = {TICKS // rate: rate for rate in (24, 25, 30, 50, 60)}
SIZES = {(1920,1080),(1080,1920),(1080,1080),(1280,720),(720,1280),(720,720),(3840,2160),(2160,3840)}
EXCLUSIONS = ['audio', 'captions', 'markers', 'effects', 'transforms', 'color', 'source-paths']
MAX_JSON = 256 * 1024
MAX_SOURCE_FRAMES = 10800
ID = re.compile(r'[a-zA-Z0-9_-]{1,64}')
_NO_PATH = re.compile(r'[\\/:\x00-\x1f\x7f]')
_SCAN = threading.BoundedSemaphore(1)


def _keys(obj, expected):
    if type(obj) is not dict or obj.keys() != set(expected.split()):
        raise ValueError(FORMAT)


def _unique(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError(FORMAT)
    return obj


def parse(raw):
    if type(raw) is not str or len(raw) > MAX_JSON:
        raise ValueError(FORMAT)
    try:
        if len(raw.encode('utf-8')) > MAX_JSON:
            raise ValueError(FORMAT)
        obj = json.loads(raw, object_pairs_hook=_unique)
    except (ValueError, RecursionError):
        raise ValueError(FORMAT) from None
    _keys(obj, 'schema ticksPerSecond ticksPerFrame width height sources cuts exclusions')
    clock, step, width, height = (obj[k] for k in ('ticksPerSecond', 'ticksPerFrame', 'width', 'height'))
    if (obj['schema'] != SCHEMA or obj['exclusions'] != EXCLUSIONS
            or any(type(x) is not int for x in (clock, step, width, height))
            or clock != TICKS or step not in TICK_RATES or (width, height) not in SIZES):
        raise ValueError(FORMAT)
    sources, cuts = obj['sources'], obj['cuts']
    if type(sources) is not list or not 1 <= len(sources) <= 8 or type(cuts) is not list or not 1 <= len(cuts) <= 300:
        raise ValueError(FORMAT)
    names, ids, used = set(), set(), set()
    for index, source in enumerate(sources, 1):
        _keys(source, 'id name')
        name = source['name']
        if (source['id'] != f'src{index}' or type(name) is not str or not 1 <= len(name) <= 160
                or _NO_PATH.search(name) or any(unicodedata.category(c) in ('Cs','Cf') for c in name)
                or not name.lower().endswith(('.mp4','.mov'))):
            raise ValueError(FORMAT)
        key = unicodedata.normalize('NFC', name).casefold()
        if key in names:
            raise ValueError(FORMAT)
        names.add(key)
        ids.add(source['id'])
    end = 0
    frames = []
    for cut in cuts:
        _keys(cut, 'sourceId start end sourceIn sourceOut')
        aid = cut['sourceId']
        ticks = [cut[k] for k in ('start','end','sourceIn','sourceOut')]
        if (type(aid) is not str or aid not in ids
                or any(type(x) is not int or not 0 <= x <= TICKS * 1800 or x % step for x in ticks)):
            raise ValueError(FORMAT)
        a,b,c,d = (x // step for x in ticks)
        if a < end or b <= a or b-a != d-c:
            raise ValueError(FORMAT)
        frames.append((aid,a,b,c,d))
        end = b
        used.add(aid)
    if used != ids:
        raise ValueError(FORMAT)
    return TICK_RATES[step], width, height, sources, frames


def summarize(raw):
    fps,w,h,sources,cuts = parse(raw)
    return dict(fps=fps,width=w,height=h,sources=sources,cuts=len(cuts),frames=cuts[-1][2],exclusions=EXCLUSIONS)


def media_capacity(asset, path, probe, packets, fps, width, height):
    if asset.get('type') != 'video' or path.suffix.lower() not in ('.mp4','.mov'):
        raise ValueError(MEDIA)
    try:
        streams = probe(path)['streams']
        video = [s for s in streams if s.get('codec_type') == 'video' and not s.get('disposition',{}).get('attached_pic')]
        if len(video) != 1 or any(s.get('codec_type') != 'audio' for s in streams if s is not video[0]):
            raise ValueError(MEDIA)
        v = video[0]
        count = int(v['nb_frames'])
        step = 1 / (fps * Fraction(v['time_base']))
        if (not 1 <= count <= MAX_SOURCE_FRAMES or step.denominator != 1 or v['start_pts'] != 0
                or v['duration_ts'] != count * step or v['avg_frame_rate'] != f'{fps}/1' or v['r_frame_rate'] != f'{fps}/1'
                or (v['width'],v['height']) != (width,height) or v.get('sample_aspect_ratio') not in (None,'1:1')
                or v.get('field_order') not in (None,'progressive') or v.get('side_data_list')
                or v.get('codec_name') not in ('h264','prores')):
            raise ValueError(MEDIA)
        rows = sorted(tuple(map(int,line.split(b','))) for line in packets(path).splitlines())
        if len(rows) != count or any(row != (i*int(step),int(step)) for i,row in enumerate(rows)):
            raise ValueError(MEDIA)
        return count
    except (OSError, ValueError, TypeError, KeyError, ZeroDivisionError, subprocess.SubprocessError):
        raise ValueError(MEDIA) from None


def _probe(path, ffprobe, deadline, options):
    timeout = min(5, deadline-time.monotonic())
    if timeout <= 0:
        raise ValueError(MEDIA)
    result = subprocess.run([ffprobe,'-v','error','-protocol_whitelist','file','-enable_drefs','0',
        '-use_absolute_path','0',*options,str(path)],capture_output=True,check=True,timeout=timeout)
    if len(result.stdout)>512*1024:
        raise ValueError(MEDIA)
    return result.stdout


def stream_probe(path, ffprobe, deadline):
    return json.loads(_probe(path,ffprobe,deadline,['-show_streams','-of','json']))


def packet_probe(path, ffprobe, deadline):
    return _probe(path,ffprobe,deadline,['-read_intervals',f'%+#{MAX_SOURCE_FRAMES+1}','-select_streams','v:0',
        '-show_entries','packet=pts,duration','-of','csv=p=0'])


def preview(payload, read_asset, probe, packets, validate):
    _keys(payload, 'manifest mapping assetIds acknowledged')
    if payload['acknowledged'] is not True:
        raise ValueError(MATCH)
    fps,w,h,sources,cuts = parse(payload['manifest'])
    mapping, ids = payload['mapping'], payload['assetIds']
    valid_id = lambda x: isinstance(x,str) and ID.fullmatch(x)
    if (type(ids) is not list or len(ids)>500 or any(not valid_id(a) for a in ids) or len(set(ids))!=len(ids)
            or type(mapping) is not dict or mapping.keys()!={s['id'] for s in sources}
            or any(not valid_id(a) or a not in ids for a in mapping.values())
            or len(set(mapping.values()))!=len(mapping)):
        raise ValueError(MATCH)
    if not _SCAN.acquire(blocking=False):
        raise ValueError(MEDIA)
    try:
        capacities = {}
        for aid in mapping.values():
            asset,path = read_asset(aid)
            capacities[aid] = media_capacity(asset,path,probe,packets,fps,w,h)
    except FileNotFoundError:
        raise ValueError(MATCH) from None
    finally:
        _SCAN.release()
    clips = []
    for i,(src,a,b,c,d) in enumerate(cuts):
        aid = mapping[src]
        if d>capacities[aid]:
            raise ValueError(MEDIA)
        clips.append(dict(id=f'picture-{i+1}',trackId='v1',kind='video',assetId=aid,start=a/fps,
                          sourceIn=c/fps,duration=(b-a)/fps,volume=0))
    project=validate(dict(version=1,name='Premiere 영상 컷',width=w,height=h,fps=fps,
        tracks=[dict(id='v1',name='V1',type='visual')], clips=clips, assets=[dict(id=a) for a in capacities]))
    if ((project['width'],project['height'],project['fps'])!=(w,h,fps)
            or len(project['clips'])!=len(clips)
            or any(any(before[k]!=after[k] for k in ('assetId','start','sourceIn','duration','volume'))
                   for before,after in zip(clips,project['clips']))):
        raise ValueError(MEDIA)
    return dict(project=project)
