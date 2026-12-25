"""Guarded OpenTimelineIO JSON export of one silent plain video track."""
import json
import math
from pathlib import Path
from exchange import _project_origin

TRACKS='OTIO는 효과와 오디오가 없는 단일 영상 트랙의 하드 컷만 지원해요.'
FX='OTIO에서 효과·크기·위치·마커·범위 또는 트랙 설정을 보존할 수 없어요.'
MEDIA='OTIO는 프로젝트와 해상도·정수 FPS가 같은 무음 로컬 MP4/MOV 원본만 지원해요.'
INTERVAL='OTIO에서 컷이 겹치거나 소스 프레임 범위를 넘을 수 없어요.'
ORIGIN='OTIO 시퀀스 시작 프레임은 같은 날의 24/25/30fps 정수 논드롭 범위만 보존할 수 있어요.'
BINDING='시작 타임코드와 AAF 원본 식별자가 함께 있는 프로젝트는 이 OTIO 형식에 정확히 보존할 수 없어요.'
PLAIN_KEYS={'id','trackId','kind','start','duration','sourceIn','assetId'}
DEFAULTS={
    'x':.5,'y':.5,'opacity':1,'scale':1,'rotation':0,'brightness':0,'volume':1,
    'cropLeft':0,'cropRight':0,'cropTop':0,'cropBottom':0,'maskShape':'none',
    'maskFeather':0,'maskInvert':False,'maskX':.5,'maskY':.5,'maskWidth':.7,'maskHeight':.7,
    'contrast':1,'saturation':1,'fadeIn':0,'fadeOut':0,'audioFadeIn':0,'audioFadeOut':0,
    'endX':None,'endY':None,
}

def _time(value,fps):
    return {'OTIO_SCHEMA':'RationalTime.1','rate':float(fps),'value':float(value)}

def _range(start,length,fps):
    return {'OTIO_SCHEMA':'TimeRange.1','start_time':_time(start,fps),'duration':_time(length,fps)}

def _item(schema,name='',source_range=None,**extra):
    return {'OTIO_SCHEMA':schema,'metadata':{},'name':name,'source_range':source_range,
            'effects':[],'markers':[],'enabled':True,'color':None,**extra}

def _frame(seconds,fps):
    if type(seconds) not in (int,float) or not math.isfinite(seconds) or seconds<0:
        raise ValueError(INTERVAL)
    frames=round(seconds*fps)
    if abs(frames-seconds*fps)>1e-5:
        raise ValueError(INTERVAL)
    return frames

def _origin(project, duration):
    # Match the native sequence-clock contract shared with FCP7/AAF. A nonzero
    # global_start_time is metadata; it never shifts timeline/trim ranges.
    try:
        origin=_project_origin(project,duration)
    except ValueError:
        raise ValueError(ORIGIN) from None
    if origin and 'aafReferenceBinding' in project:
        # A native AAF binding may refer to an unused audio asset. OTIO only
        # represents file URLs, not those authored material/source identities.
        raise ValueError(BINDING)
    return origin


def _source(asset,path,probe,fps,width,height):
    path=Path(path)
    if (not path.is_absolute() or path.suffix.lower() not in ('.mp4','.mov')
            or asset.get('type')!='video' or asset.get('hasAudio') is not False):
        raise ValueError(MEDIA)
    result=probe(path)
    streams=result.get('streams',[])
    if len(streams)!=1 or streams[0].get('codec_type')!='video':
        raise ValueError(MEDIA)
    stream=streams[0]
    if (stream.get('width')!=width or stream.get('height')!=height or stream.get('sample_aspect_ratio') not in (None,'1:1')
            or stream.get('field_order') not in (None,'progressive') or stream.get('start_time') not in (None,'0.000000')
            or stream.get('avg_frame_rate')!=f'{fps}/1' or stream.get('r_frame_rate')!=f'{fps}/1'
            or stream.get('codec_name') not in ('h264','prores') or stream.get('side_data_list')):
        raise ValueError(MEDIA)
    value=stream.get('nb_frames','')
    if not isinstance(value,str) or not value.isascii() or not value.isdecimal() or len(value)>8:
        raise ValueError(MEDIA)
    frames=int(value)
    if frames<1:raise ValueError(MEDIA)
    return {'OTIO_SCHEMA':'ExternalReference.1','metadata':{},'name':'',
            'available_range':_range(0,frames,fps),'available_image_bounds':None,'target_url':path.as_uri()},frames

def export_otio(project,read_asset,probe):
    """Use only normalized project clips and app-owned original media paths."""
    fps=project['fps'];w=project['width'];h=project['height']
    clips=project['clips']
    if fps not in (24,25,30) or not clips or any(c['kind']!='video' for c in clips):
        raise ValueError(TRACKS)
    tracks={c['trackId'] for c in clips}
    if len(tracks)!=1:raise ValueError(TRACKS)
    track=next(t for t in project['tracks'] if t['id'] in tracks)
    if track.get('type')!='visual' or track.get('role')=='caption' or track.get('muted'):
        raise ValueError(TRACKS)
    if (project.get('markers') or project.get('exportRange') or project.get('trackAdjustment')
            or project.get('trackColorAdjustment') or track.get('audioGainDb') or track.get('audioSolo')
            or track.get('locked') or track.get('syncRipple') or 'psdRaster' in track):
        raise ValueError(FX)
    if any(set(c)-PLAIN_KEYS-DEFAULTS.keys() or any(c.get(k,v)!=v for k,v in DEFAULTS.items()) for c in clips):
        raise ValueError(FX)
    if len({c['assetId'] for c in clips})>24:raise ValueError(MEDIA)
    # Validate the entire record range and same-day origin before media lookup.
    timed=[];cursor=0
    for clip in sorted(clips,key=lambda c:c['start']):
        start,length,source=(_frame(clip[key],fps) for key in ('start','duration','sourceIn'))
        if start<cursor or length<1:raise ValueError(INTERVAL)
        timed.append((clip,start,length,source))
        cursor=start+length
    origin=_origin(project,cursor)
    children=[];sources={};cursor=0
    for clip,start,length,source in timed:
        aid=clip['assetId']
        if aid not in sources:
            asset,path=read_asset(aid)
            ref,cap=_source(asset,path,probe,fps,w,h)
            sources[aid]=(ref,cap,asset.get('name',''))
        ref,cap,name=sources[aid]
        if source+length>cap:raise ValueError(INTERVAL)
        if start>cursor:children.append(_item('Gap.1',source_range=_range(0,start-cursor,fps)))
        children.append(_item('Clip.2',name,_range(source,length,fps),
                             media_references={'DEFAULT_MEDIA':ref},active_media_reference_key='DEFAULT_MEDIA'))
        cursor=start+length
    video=_item('Track.1',track.get('name','V1'),children=children,kind='Video')
    timeline={'OTIO_SCHEMA':'Timeline.1','metadata':{},'name':project['name'],'global_start_time':_time(origin,fps),
              'tracks':_item('Stack.1','tracks',children=[video])}
    return {'otio':json.dumps(timeline,ensure_ascii=False,allow_nan=False),'cuts':len(clips),'localPaths':True}
