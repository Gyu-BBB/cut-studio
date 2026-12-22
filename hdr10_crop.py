"""Bounded native 10-bit crop/re-encode with bit-exact decoded-plane verification."""
from fractions import Fraction
import json
import subprocess

import hdr10_copy
import hdr10_trim
import pq_hdr10
import rec709_export

PRESET='hdr10NativeCrop'
PROJECT='HDR10 10비트 자르기는 보존된 무음 720p30 HDR10 원본 한 클립, 최대 12프레임만 지원해요.'
GEOMETRY='HDR10 자르기 영역은 색차 격자에 맞는 짝수 픽셀 경계로 맞추세요.'
OUTPUT='HDR10 10비트 픽셀, 시간 또는 정적 표시 정보가 보존되지 않아 내보내지 않았어요.'
CROP=('cropLeft','cropRight','cropTop','cropBottom')
MAX_OUTPUT=12


def choose(project,request,path,read_asset):
    if (path!='/api/render' or request.get('stemsMasterReference')
            or request.get('encodeAcceleration','auto')!='auto'
            or any(request.get(k) is not None for k in (
                'outputSize','outputFps','videoBitrateKbps','audioBitrateKbps','loudnessTarget','loudnessPeak'))):
        raise ValueError(hdr10_trim.SETTINGS)
    if ((project['width'],project['height'],project['fps'])!=(*hdr10_copy.DIMS,hdr10_copy.FPS)
            or project.get('trackAdjustment') or project.get('trackColorAdjustment') or len(project['clips'])!=1):
        raise ValueError(PROJECT)
    c=project['clips'][0]
    track=next(t for t in project['tracks'] if t['id']==c['trackId'])
    if (c['kind']!='video' or c['start'] or track['muted'] or track.get('audioGainDb')
            or any(t.get('audioSolo') for t in project['tracks']) or set(c)-rec709_export.CLIP_KEYS
            or any(c.get(k)!=v for k,v in rec709_export.NEUTRAL.items() if k not in CROP)):
        raise ValueError(PROJECT)
    a,p=read_asset(c['assetId'])
    native=a.get('nativeHdr10',{}).get('frameCount')
    start,count=[round(c[k]*hdr10_copy.FPS) for k in ('sourceIn','duration')]
    if (a.get('type')!='video' or a.get('hasAudio') is not False
            or (a.get('width'),a.get('height'))!=hdr10_copy.DIMS or p.suffix.lower()!='.mp4'
            or type(native) is not int or not 0<=start<start+count<=native<=hdr10_trim.MAX_SOURCE_FRAMES
            or count>MAX_OUTPUT):
        raise ValueError(PROJECT)
    w,h=hdr10_copy.DIMS
    crop=tuple(round(c[k]*size) for k,size in zip(CROP,(w,w,h,h)))
    l,r,t,b=crop
    if any(v%2 for v in crop) or l+r>=w or t+b>=h or not any(crop):raise ValueError(GEOMETRY)
    return a['id'],start,count,native,crop


def mastering_args(meta):
    rx,ry,gx,gy,bx,by,wx,wy=pq_hdr10.RGBW[meta['primaries']]
    peak=meta['peakNits']*10000
    black=round(meta['minimumNits']*10000)
    return f'G({gx},{gy})B({bx},{by})R({rx},{ry})WP({wx},{wy})L({peak},{black})'


def command(ffmpeg,source,result,spec,meta,file_input):
    _,start,count,_,(l,r,t,b)=spec
    w,h=hdr10_copy.DIMS
    # Set the matte in native code words. The generic RGB-black pad
    # maps 8-bit chroma 128 to 514 on this 10-bit route, not neutral 512.
    def plane(name,div,black):
        left,right,top,bottom=(l//div,(w-r)//div,t//div,(h-b)//div)
        outside=f'lt(X,{left})+gte(X,{right})+lt(Y,{top})+gte(Y,{bottom})'
        return f"{name}='if({outside},{black},{name}(X,Y))'"
    native_matte='geq='+':'.join(plane(name,div,black) for name,div,black in
                               [('lum',1,64),('cb',2,512),('cr',2,512)])+':interpolation=nearest'
    vf=(f'trim=start_frame={start}:end_frame={start+count},settb=1/30,setpts=N,'
        f'format=yuv420p10le,{native_matte},sidedata=mode=delete')
    x265=('pools=1:frame-threads=1:log-level=error:lossless=1:bframes=0:colorprim=9:transfer=16:colormatrix=9:'
          f'range=limited:chromaloc=0:hdr10=1:cll=1:max-cll=0,0:master-display={mastering_args(meta)}')
    return [ffmpeg,'-v','error','-nostdin','-xerror','-filter_threads','1','-threads','1',*file_input('.mp4'),'-enable_drefs','0',
            '-use_absolute_path','0','-i',str(source),'-map','0:v:0','-an','-vf',vf,
            '-c:v','libx265','-threads','1','-preset','ultrafast','-profile:v','main10','-x265-params',x265,
            '-pix_fmt','yuv420p10le','-color_range','tv','-color_primaries','bt2020','-color_trc','smpte2084','-colorspace','bt2020nc',
            '-tag:v','hvc1','-fps_mode:v','passthrough','-enc_time_base:v','1:30','-bsf:v','setts=duration=1',
            '-video_track_timescale','30000','-movie_timescale','30000',
            '-map_metadata','-1','-map_chapters','-1','-movflags','+write_colr+faststart',str(result)]


def chroma(path,ffprobe,file_input):
    result=subprocess.run([ffprobe,'-v','error',*file_input('.mp4'),'-enable_drefs','0','-use_absolute_path','0',
                           '-select_streams','v:0','-show_entries','stream=chroma_location','-of','json',str(path)],
                          capture_output=True,check=True,timeout=7)
    if result.stderr or json.loads(result.stdout).get('streams')!=[{'chroma_location':'left'}]:
        raise ValueError(OUTPUT)


def raw(path,ffmpeg,file_input,start,count):
    w,h=hdr10_copy.DIMS
    result=subprocess.run([ffmpeg,'-v','error','-nostdin','-xerror','-threads','1',*file_input('.mp4'),
                           '-enable_drefs','0','-use_absolute_path','0','-i',str(path),
                           '-an','-map','0:v:0','-vf',f'trim=start_frame={start}:end_frame={start+count}',
                           '-fps_mode:v','passthrough','-pix_fmt','yuv420p10le','-c:v','rawvideo','-threads','1',
                           '-f','rawvideo','pipe:1'],capture_output=True,check=True,timeout=15)
    if result.stderr or len(result.stdout)!=w*h*3*count:raise ValueError(OUTPUT)
    return memoryview(result.stdout)


def exact_crop(before,after,count,crop,dims):
    # Independent native-plane receipt, not a second invocation of the
    # renderer's crop filter. Compare every 10-bit sample as two bytes.
    w,h=dims
    if len(before)!=w*h*3*count or len(after)!=len(before):return False
    for f in range(count):
        offset=3*w*h*f
        for div,c in [(1,64),(2,512),(2,512)]:
            pw,ph=w//div,h//div
            l,r,t,b=[x//div for x in crop]
            black=c.to_bytes(2,'little')
            for y in range(ph):
                j=offset+2*pw*y
                if t<=y<ph-b:
                    left=j+2*l;right=j+2*(pw-r)
                    if (after[j:left]!=black*l or after[left:right]!=before[left:right]
                            or after[right:j+2*pw]!=black*r):return False
                elif after[j:j+2*pw]!=black*pw:return False
            offset+=2*pw*ph
    return True
