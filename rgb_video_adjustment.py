"""Prove and check bounded source timing for the optional SDR video RGB pass."""
import json
import subprocess

from adjustment_layers import active, targets
from multicam_timecode import contiguous_frames

FPS=(24,25,30)
MAX_SOURCE_SECONDS=15
MAX_SIDE=640
MAX_PIXELS=307_200
MAX_CLIP_FRAMES=180
MAX_RENDER_PIXELS=48_000_000
INVALID='RGB 영상 보정은 같은 FPS의 검증된 짧은 BT.709 H.264 원본과 정속·시작점 0·정수 픽셀 배치의 일반 컷만 지원해요.'
BUDGET='RGB 영상 보정 계산량을 넘었어요. 적용할 영상 구간이나 그룹을 줄이세요.'

def proof(path, stream, asset, reverse_info, video_count, ffprobe, file_input):
    if (not reverse_info or reverse_info['fps'] not in FPS or video_count!=1
        or stream.get('pix_fmt')!='yuv420p' or stream.get('color_range')!='tv'
        or any(stream.get(k)!='bt709' for k in ('color_space','color_transfer','color_primaries'))
        or stream.get('field_order')!='progressive' or stream.get('sample_aspect_ratio')!='1:1'
        or stream.get('side_data_list') or not 0<asset['duration']<=MAX_SOURCE_SECONDS
        or max(asset['width'],asset['height'])>MAX_SIDE or asset['width']*asset['height']>MAX_PIXELS):
        return None
    fps=reverse_info['fps']
    try:
        r=subprocess.run([ffprobe,'-v','error',*file_input(path.suffix.lower()),
             '-read_intervals',f'%+{MAX_SOURCE_SECONDS+1}','-select_streams','V:0','-show_packets','-show_streams',
             '-show_entries','stream=start_pts,avg_frame_rate,r_frame_rate,time_base:packet=pts,duration',
             '-of','json',str(path)],capture_output=True,check=True,timeout=3)
        if r.stderr or len(r.stdout)>256*1024:return None
        frames=contiguous_frames(json.loads(r.stdout),fps)
        if frames==reverse_info['frames'] and frames<=MAX_SOURCE_SECONDS*fps:
            return {'fps':fps,'frames':frames}
    except (ValueError,KeyError,TypeError,ZeroDivisionError,OSError,subprocess.SubprocessError):
        return None
    return None

def fitted(c,a,w,h):
    if not a:return None
    f=min(w/a['width'],h/a['height'])*c['scale']
    dw,dh=a['width']*f,a['height']*f
    cw,ch=round(dw),round(dh)
    left,top=c['x']*w-dw/2,c['y']*h-dh/2
    if (any(abs(v-round(v))>1e-6 for v in (dw,dh,left,top)) or cw%2 or ch%2
        or not 2<=min(cw,ch)<=max(cw,ch)<=MAX_SIDE or cw*ch>MAX_PIXELS):
        return None
    return cw,ch

def eligible(c, a, fps, outgoing):
    info=a.get('rgbVideoSource') if a else None
    length=round(c['duration']*fps)
    return bool(info and info['fps']==fps and 1<=length<=min(MAX_CLIP_FRAMES,info['frames'])
        and c.get('sourceIn')==0 and not a.get('previewUrl') and c['id'] not in outgoing
        and c.get('ratePercent',100)==100 and c.get('freezeAt') is None and not c.get('reverseVideo')
        and c.get('opacity',1)==1 and c.get('maskShape','none')=='none' and c.get('brightness',0)==0
        and c.get('contrast',1)==1 and c.get('saturation',1)==1
        and not any(c.get(k) for k in ('transition','multicamGroup','stabilization','avPeerId','audioDetached',
          'maskCompound','maskKeys','maskFrameEdits','maskSimilarity','trackMatte','transformKeys','motionKeys','lutId',
          'rotation','cropLeft','cropRight','cropTop','cropBottom','fadeIn','fadeOut'))
        and all(c.get(key) in (None,c[k]) for key,k in (('endX','x'),('endY','y')))
        and not any(f.get('enabled') for f in c.get('effects',[])))

def plan(project, region=None, excluded=()):
    rgb=active(project,'trackColorAdjustment')
    if not rgb or not rgb.get('includeVideo'):return set()
    assets={a['id']:a for a in project['assets']}; fps=project['fps']
    muted={t['id'] for t in project['tracks'] if t['muted']}|set(excluded)
    visible=[c for c in project['clips'] if c['trackId'] not in muted]
    outgoing={c['transition'].get('fromId') for c in visible if c.get('transition')}
    result=set();cost=0
    for c in visible:
        if c['kind']!='video' or c['trackId'] not in targets(rgb):continue
        first=round(c['start']*fps); count=round(c['duration']*fps)
        if region and (first>=region[1] or first+count<=region[0]):continue
        a=assets.get(c['assetId'])
        box=fitted(c,a,project['width'],project['height'])
        if not box or not eligible(c,a,fps,outgoing):raise ValueError(INVALID)
        cost+=box[0]*box[1]*count
        if cost>MAX_RENDER_PIXELS:raise ValueError(BUDGET)
        result.add(c['id'])
    return result
