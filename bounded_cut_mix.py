"""Low-memory graph for a strictly certified sequence of small, full CFR AV cuts.

The normal renderer keeps every scaled foreground and per-clip audio delay alive.
This optimization concatenates at source resolution before the shared spatial
conversion, and uses one contiguous sample stream instead of N delay rings.
Anything outside this narrow proof remains on the original graph.
"""
import json
from fractions import Fraction

from rec709_export import NEUTRAL, CLIP_KEYS
from multicam_timecode import contiguous_frames
from native_aac_clock import contiguous as contiguous_audio

PROJECT_KEYS={'version','id','name','width','height','fps','tracks','assets','clips','markers','exportRange','mediaBin','binMetadata','binSubclips'}

def candidate(project):
    if set(project)-PROJECT_KEYS or project['fps']!=30 or not 3<=len(project['clips'])<=60:
        return None
    clips=sorted(project['clips'],key=lambda c:c['start'])
    tracks={t['id']:t for t in project['tracks']}
    assets={a['id']:a for a in project['assets']}
    track=tracks[clips[0]['trackId']]
    if (track['type']!='visual' or track['muted'] or track.get('audioGainDb')
        or any(t.get('audioSolo') or t.get('role') for t in tracks.values())):
        return None
    source_size=None; end=0; seen=set()
    for c in clips:
        a=assets.get(c.get('assetId'),{})
        d=c['duration']
        if (c['kind']!='video' or c['trackId']!=track['id'] or c['sourceIn']!=0
            or c['start']!=end or not 0<d<=15 or d!=int(d)
            or set(c)-CLIP_KEYS or any(c.get(k)!=v for k,v in NEUTRAL.items())
            or a.get('id') in seen or a.get('type')!='video' or not a.get('hasAudio')
            or a.get('duration')!=d or a.get('nativeAacSamples')!=d*48000
            or a.get('reverseSource')!={'fps':30,'frames':d*30}
            or a.get('colorConversion') or a.get('previewUrl')):
            return None
        dims=(a.get('width',0),a.get('height',0))
        if not (16<=min(dims) and max(dims)<=640 and dims[0]*dims[1]<=307200
                and dims[0]%2==dims[1]%2==0):return None
        if source_size is None:source_size=dims
        if source_size!=dims:return None
        seen.add(a['id']);end+=d
    return clips,source_size

def stream_signature(info, count, dims):
    try:
        streams=info['streams']
        if len(streams)!=1:return None
        v=streams[0]
        if (v['codec_name']!='h264' or v['pix_fmt']!='yuv420p'
            or (v['width'],v['height'])!=dims or v.get('side_data_list')
            or v.get('field_order')!='progressive'
            or v.get('sample_aspect_ratio') not in ('1:1','N/A',None)
            or contiguous_frames(info,30)!=count):return None
        keys=('pix_fmt','color_range','color_space','color_transfer','color_primaries','chroma_location','sample_aspect_ratio')
        tick=Fraction(1,30)/Fraction(v['time_base'])
        frames=info.get('frames',[])
        if len(frames)!=count or any(
                f.get('best_effort_timestamp')!=i*tick
                or (f.get('width'),f.get('height'))!=dims
                or f.get('interlaced_frame')!=0
                or any(f.get(k)!=v.get(k) for k in keys)
                for i,f in enumerate(frames)):
            return None
        return tuple(v.get(k) for k in keys)
    except (ValueError,TypeError,KeyError,ZeroDivisionError):return None

def verify(project, read_asset, ffprobe, file_input, reader):
    selected=candidate(project)
    if not selected:return None
    clips,dims=selected
    signature=None
    for c in clips:
        a,p=read_asset(c['assetId'])
        if p.suffix.lower()!='.mp4' or a.get('filename')!=p.name:return None
        command=[ffprobe,'-v','error',*file_input('.mp4'),'-enable_drefs','0','-use_absolute_path','0',
                 '-threads','1','-read_intervals','%+16',
                 '-show_packets','-show_frames','-show_streams',
                 '-show_entries','stream=index,codec_type,codec_name,profile,sample_rate,channels,channel_layout,duration_ts,pix_fmt,width,height,field_order,sample_aspect_ratio,color_range,color_space,color_transfer,color_primaries,chroma_location,avg_frame_rate,r_frame_rate,time_base,start_pts:stream_side_data=side_data_type:packet=stream_index,pts,duration:frame=media_type,stream_index,nb_samples,best_effort_timestamp,width,height,pix_fmt,interlaced_frame,color_range,color_space,color_transfer,color_primaries,chroma_location,sample_aspect_ratio',
                 '-of','json',str(p)]
        try:
            raw=reader(command)
            if raw is None or len(raw)>2*1024**2:return None
            info=json.loads(raw)
            if 'packets_and_frames' in info:
                combined=info.pop('packets_and_frames')
                info['packets']=[x for x in combined if x.get('type')=='packet']
                info['frames']=[x for x in combined if x.get('type')=='frame']
            streams=info['streams']
            if [s.get('codec_type') for s in streams]!=['video','audio']:return None
            video,audio=streams
            samples=round(c['duration']*48000)
            if (audio.get('codec_name')!='aac' or audio.get('profile')!='LC'
                or audio.get('sample_rate')!='48000' or audio.get('time_base')!='1/48000'
                or audio.get('start_pts')!=0 or audio.get('duration_ts')!=samples
                or audio.get('channels') not in (1,2) or audio.get('channel_layout') not in ('mono','stereo')
                or audio.get('side_data_list')
                or not contiguous_audio([f for f in info['frames'] if f.get('stream_index')==audio['index']],samples)):
                return None
            info={'streams':[video],'packets':[x for x in info['packets'] if x.get('stream_index')==video['index']],
                  'frames':[x for x in info['frames'] if x.get('stream_index')==video['index']]}
            current=stream_signature(info,round(c['duration']*30),dims)
        except (OSError,ValueError,TypeError,KeyError,IndexError):return None
        if current is None or signature is not None and current!=signature:return None
        signature=current
    # Black overlay discards color primaries/transfer from tagged input.
    # Only fully untagged color sources may bypass it without changing output
    # metadata; all tagged/mixed/aspect-mismatched cases keep the proven graph.
    direct_opaque=untagged_opaque_signature(signature)
    return (*selected,direct_opaque)

def untagged_opaque_signature(signature):
    return all(v is None for v in signature[1:5])

def graph_filters(clips,dims,w,h,inputs,graph,*,direct_opaque=False):
    """Source-sized concat, then exactly the default opaque compositor."""
    for i,c in enumerate(clips):
        j=inputs[i]
        frames=round(c['duration']*30); samples=round(c['duration']*48000)
        graph.extend([f'[{j}:v]trim=end_frame={frames},settb=1/30,setpts=N[smallv{i}]',
                      f'[{j}:a]atrim=duration={c["duration"]:.6f},asetpts=PTS-STARTPTS,'
                      f'aformat=sample_rates=48000:channel_layouts=stereo,apad,atrim=end_sample={samples},asetpts=N/SR/TB[smalla{i}]'])
    n=len(clips)
    graph.extend([''.join(f'[smallv{i}]' for i in range(n))+f'concat=n={n}:v=1:a=0,settb=1/30,setpts=N[boundedv]',
                  ''.join(f'[smalla{i}]' for i in range(n))+f'concat=n={n}:v=0:a=1,asetpts=N/SR/TB[boundeda]'])
    fit=min(w/dims[0],h/dims[1]);cw=max(2,round(dims[0]*fit/2)*2);ch=max(2,round(dims[1]*fit/2)*2)
    if direct_opaque and dims[0]*h==dims[1]*w and (cw,ch)==(w,h):
        graph.append(f'[boundedv]scale={cw}:{ch}:flags=bicubic,setsar=1,format=rgba[boundedcanvas]')
        return True
    graph.extend([f'[boundedv]scale={cw}:{ch}:flags=bicubic,setsar=1,format=rgba,colorchannelmixer=aa=1.000000[boundedclip]',
                  "[0:v][boundedclip]overlay=x='(main_w*0.5-overlay_w/2)':y='(main_h*0.5-overlay_h/2)':eof_action=pass:repeatlast=0:format=auto[boundedcanvas]"])
    return False
