"""Bounded actual trims/crops in known limited-range Rec.709 YUV."""
import hdr_color
import rec709_export

PRESET='rec709TrimCrop'
PROJECT='Rec.709 자르기 출력은 같은 트랙의 효과 없는 720p30 Rec.709 8비트 영상 1~2클립만 지원해요.'
GEOMETRY='Rec.709 자르기 출력은 색차 픽셀 경계에 맞는 짝수 픽셀 자르기만 지원해요.'
AUDIO='Rec.709 자르기 출력은 모두 무음이거나 동일 구성의 48kHz AAC를 지원해요.'
CROP=('cropLeft','cropRight','cropTop','cropBottom')
DIMS=(1280,720)
FPS=30
MAX_FRAMES=120


def choose(project,request,path,read_asset):
    if (path!='/api/render' or request.get('encodeAcceleration','auto')!='auto'
            or request.get('stemsMasterReference') or any(request.get(k) is not None for k in (
                'outputSize','outputFps','videoBitrateKbps','audioBitrateKbps','loudnessTarget','loudnessPeak'))):
        raise ValueError(rec709_export.SETTINGS)
    clips=sorted(project['clips'],key=lambda c:c['start'])
    if ((project['width'],project['height'],project['fps'])!=(*DIMS,FPS)
            or not 1<=len(clips)<=2 or len({c['trackId'] for c in clips})!=1
            or project.get('trackAdjustment') or project.get('trackColorAdjustment')):
        raise ValueError(PROJECT)
    track=next(t for t in project['tracks'] if t['id']==clips[0]['trackId'])
    if track['muted'] or track.get('audioGainDb') or any(t.get('audioSolo') for t in project['tracks']):
        raise ValueError(PROJECT)
    cursor=0
    output=[]
    for c in clips:
        if (c['kind']!='video' or c['start']!=cursor/FPS or set(c)-rec709_export.CLIP_KEYS
                or any(c.get(k)!=v for k,v in rec709_export.NEUTRAL.items() if k not in CROP)):
            raise ValueError(PROJECT)
        a,p=read_asset(c['assetId'])
        start,count=map(lambda key:round(c[key]*FPS),('sourceIn','duration'))
        native=round(a.get('duration',0)*FPS)
        if (a.get('type')!='video' or hdr_color.key(a.get('sourceColor',{}))!=hdr_color.SDR
                or (a.get('width'),a.get('height'))!=DIMS or p.suffix.lower()!='.mp4'
                or not 0<=start<start+count<=native<=MAX_FRAMES):
            raise ValueError(PROJECT)
        crop=tuple(round(c[k]*size) for k,size in zip(CROP,(1280,1280,720,720)))
        l,r,t,b=crop
        if any(x%2 for x in crop) or l+r>=DIMS[0] or t+b>=DIMS[1]:
            raise ValueError(GEOMETRY)
        if len(clips)==1 and (start,count)==(0,native) and not any(crop):raise ValueError(PROJECT)
        output.append((a['id'],start,count,native,crop))
        cursor+=count
    if cursor>MAX_FRAMES:raise ValueError(PROJECT)
    return tuple(output)


def common_audio(items):
    if not items or any(a!=items[0] for a in items):raise ValueError(AUDIO)
    sound=items[0]
    if sound and (str(sound[0])!='48000' or sound[1] not in (1,2)):raise ValueError(AUDIO)
    return sound


def command(ffmpeg,paths,result,spec,audio,file_input):
    w,h=DIMS
    args=[ffmpeg,'-v','error','-xerror','-nostdin','-filter_complex_threads','1']
    graph=[]
    for i,(_,start,count,_,(l,r,t,b)) in enumerate(spec):
        args+=['-threads','1',*file_input('.mp4'),'-enable_drefs','0','-use_absolute_path','0','-i',str(paths[i])]
        vf=f'[{i}:v:0]trim=start_frame={start}:end_frame={start+count},settb=1/{FPS},setpts=N'
        if l or r or t or b:vf+=f',crop={w-l-r}:{h-t-b}:{l}:{t}:exact=1,pad={w}:{h}:{l}:{t}:color=black'
        graph.append(f'{vf}[v{i}]')
        if audio:
            graph.append(f'[{i}:a:0]atrim=start_sample={start*1600}:end_sample={(start+count)*1600},asetpts=N/SR/TB[a{i}]')
    n=len(spec)
    multi=''.join(f'[v{i}]' for i in range(n))
    graph.append(f'{multi}concat=n={n}:v=1:a=0,settb=1/{FPS},setpts=N[outv]')
    if audio:
        multi=''.join(f'[a{i}]' for i in range(n))
        graph.append(f'{multi}concat=n={n}:v=0:a=1,asetpts=N/SR/TB[outa]')
    args+=['-filter_complex',';'.join(graph),'-map','[outv]']
    if audio:args+=['-map','[outa]','-c:a','aac','-b:a','192k']
    return args+['-c:v','libx264','-threads','1','-preset','fast','-crf','12','-x264-params','colorprim=bt709:transfer=bt709:colormatrix=bt709',
            '-bf','0','-enc_time_base:v','1:30','-bsf:v','setts=duration=1','-fps_mode:v','passthrough','-pix_fmt','yuv420p',
            '-colorspace','bt709','-color_primaries','bt709','-color_trc','bt709','-color_range','tv',
            '-map_metadata','-1','-map_chapters','-1','-movflags','+write_colr+faststart',
            '-video_track_timescale','30000','-movie_timescale','48000',str(result)]
