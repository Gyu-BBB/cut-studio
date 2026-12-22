"""sRGB timeline proof for bounded opaque stills and one or two straight-alpha stills."""
import struct
import subprocess
import threading
import zlib

import color_proof
import psd_icc


MESSAGE = ('sRGB 프루프 PNG는 색 프로필이 확인된 sRGB·Display P3 불투명 PNG만 '
           '지원해요. 가로 720p 프로젝트의 원본 크기, 정수 위치, 효과 없는 프레임을 선택하세요.')
ALPHA_MESSAGE=('투명 sRGB 프루프는 색 프로필이 확인된 sRGB·Display P3 RGBA PNG를 두 장까지 지원해요. '
               '가로 720p 프로젝트의 원본 크기, 정수 위치, 효과 없는 프레임을 선택하세요.')
LOCK=threading.BoundedSemaphore(1)
MAX_CLIPS=4


NEUTRAL={'scale':1,'opacity':1,'rotation':0,'brightness':0,'contrast':1,'saturation':1,
         'cropLeft':0,'cropRight':0,'cropTop':0,'cropBottom':0,'maskShape':'none',
         'fadeIn':0,'fadeOut':0,'maskFeather':0,'maskInvert':False,'endX':None,'endY':None}
UNSUPPORTED=('effects','transition','motionKeys','transformKeys','maskCompound','maskKeys','maskSimilarity',
             'maskFrameEdits','frei0rStillInvert','frei0rVideoInvert','trackMatte','stabilization','layerShadow','layerOutline','layerGloss',
             'stampDocument','linkedSource','fillDocument','brushDocument','vectorDocument','regionDocument',
             'lutId','blendMode','ratePercent','reverseVideo','speedCurve','frameInterpolation')


def plan(project,frame,*,transparent=False,linear16=False):
    message=ALPHA_MESSAGE if transparent else MESSAGE
    w,h,fps=(project[k] for k in ('width','height','fps'))
    if (type(frame) is not int or not 0<=frame<60*fps or (w,h)!=(1280,720)
            or project.get('trackAdjustment') or project.get('trackColorAdjustment')
            or any(c.get('trackMatte') or c.get('transition') for c in project['clips'])):
        raise ValueError(message)
    order={t['id']:i for i,t in enumerate(project['tracks']) if not t['muted']}
    clips=sorted((c for c in project['clips'] if c['trackId'] in order and c['kind']!='audio' and
                  round(c['start']*fps)<=frame<round((c['start']+c['duration'])*fps)),
                 key=lambda c:order[c['trackId']])
    if not 1<=len(clips)<=MAX_CLIPS or len({c['trackId'] for c in clips})!=len(clips):
        raise ValueError(message)
    output=[]
    for c in clips:
        if (c['kind']!='image' or any(c.get(k,v)!=v for k,v in NEUTRAL.items() if not (linear16 and k=='opacity'))
                or any(c.get(k) for k in UNSUPPORTED) or c.get('freezeAt') is not None):
            raise ValueError(message)
        dx,dy=(c['x']-.5)*w,(c['y']-.5)*h
        if abs(dx-round(dx))>1e-8 or abs(dy-round(dy))>1e-8:
            raise ValueError(message)
        entry=(c['assetId'],round(dx),round(dy))
        if linear16:
            opacity=c.get('opacity',1)
            if type(opacity) not in (int,float) or not 0<=opacity<=1:raise ValueError(message)
            entry+= (opacity,)
        output.append(entry)
    # The base proof must actually cover every output pixel, not fill
    # uncovered/unknown values with a newly tagged matte.
    if (transparent and not linear16 and len(output)>2) or (not transparent and output[0][1:]!=(0,0)):
        raise ValueError(message)
    return w,h,output


def _managed_raster(asset,path,ffmpeg,w,h):
    if asset.get('type')!='image' or asset.get('hasAudio') is not False or path.suffix.lower()!='.png':
        raise ValueError(MESSAGE)
    with path.open('rb') as f:
        data=f.read(color_proof.MAX_BYTES+1)
    icc,sw,sh,pieces=color_proof.inspect(data)
    if (sw,sh)!=(w,h) or not icc:
        raise ValueError(MESSAGE)
    # Source sanitization removes EXIF from the proof path. Do not use
    # geometry that differs from the ordinary editor's orientation handling.
    at=8
    while at<len(data):
        length,tag=struct.unpack_from('>I4s',data,at)
        if tag==b'eXIf':raise ValueError(MESSAGE)
        at+=12+length
    dest=color_proof.profile_bytes(color_proof.PROFILES['sRGB'])
    if dest is None:raise ValueError(MESSAGE)
    if icc==dest:
        png=b''.join(pieces)
    elif icc==color_proof.profile_bytes(color_proof.PROFILES['Display P3']):
        png=color_proof.convert(w,h,pieces,'.png')
    else:raise ValueError(MESSAGE)
    proof,dw,dh,_=color_proof.inspect(png)
    if proof!=dest or (dw,dh)!=(w,h):raise ValueError(MESSAGE)
    return _decode(png,ffmpeg,w,h,3,MESSAGE)


def _decode(png,ffmpeg,w,h,channels,message):
    job=subprocess.run([ffmpeg,'-hide_banner','-loglevel','error','-xerror','-nostdin','-protocol_whitelist','pipe',
                        '-f','png_pipe','-i','pipe:0','-frames:v','1','-pix_fmt','rgba' if channels==4 else 'rgb24',
                        '-threads','1','-f','rawvideo','pipe:1'],input=png,capture_output=True,timeout=12)
    if job.returncode or len(job.stdout)!=w*h*channels:raise ValueError(message)
    return job.stdout


def _managed_alpha(asset,path,ffmpeg,w,h,dest):
    if asset.get('type')!='image' or asset.get('hasAudio') is not False or path.suffix.lower()!='.png':
        raise ValueError(ALPHA_MESSAGE)
    with path.open('rb') as f:data=f.read(color_proof.MAX_BYTES+1)
    profile,sw,sh,pieces=color_proof.inspect(data,straight_alpha=True)
    if not profile or profile not in (dest,color_proof.profile_bytes(color_proof.PROFILES['Display P3'])) or (sw,sh)!=(w,h):
        raise ValueError(ALPHA_MESSAGE)
    at=8
    while at<len(data):
        length,tag=struct.unpack_from('>I4s',data,at)
        if tag==b'eXIf':raise ValueError(ALPHA_MESSAGE)
        at+=12+length
    rgba=_decode(b''.join(pieces),ffmpeg,w,h,4,ALPHA_MESSAGE)
    if profile==dest:
        return rgba
    # Convert straight RGB independently from alpha to preserve both alpha
    # and hidden colors, without premultiplication or matte assumptions.
    rgb=bytearray(w*h*3)
    for dst,src in enumerate((0,1,2)):rgb[dst::3]=rgba[src::4]
    unassociated=_encode(rgb,w,h,3,profile)
    checked,out_w,out_h,chunks=color_proof.inspect(unassociated)
    if checked!=profile or (out_w,out_h)!=(w,h):raise ValueError(ALPHA_MESSAGE)
    converted=color_proof.convert(w,h,chunks,'.png')
    checked,out_w,out_h,_=color_proof.inspect(converted)
    if checked!=dest or (out_w,out_h)!=(w,h):raise ValueError(ALPHA_MESSAGE)
    rgb=_decode(converted,ffmpeg,w,h,3,ALPHA_MESSAGE)
    result=bytearray(rgba)
    for dst,src in enumerate((0,1,2)):result[dst::4]=rgb[src::3]
    return result


def _chunk(tag,data):
    return struct.pack('>I',len(data))+tag+data+struct.pack('>I',zlib.crc32(data,zlib.crc32(tag)))


def _encode(raster,w,h,channels,profile):
    line=w*channels
    raw=b''.join(b'\0'+raster[y*line:(y+1)*line] for y in range(h))
    return (color_proof.PNG+_chunk(b'IHDR',struct.pack('>IIBBBBB',w,h,8,6 if channels==4 else 2,0,0,0))
            +_chunk(b'iCCP',psd_icc.png_profile_payload(profile))
            +_chunk(b'IDAT',zlib.compress(raw,3))+_chunk(b'IEND',b''))


def _source_over(raster, layer, dst, src, width):
    """Composite encoded sRGB with unassociated RGBA and exact 8-bit rounding."""
    limit=width*4
    for i in range(0,limit,4):
        bg=dst+i;fg=src+i
        da,sa=raster[bg+3],layer[fg+3]
        if not sa:
            # When both covered pixels are fully transparent, the straight
            # color is undefined; normalize that intersection to zero.
            if not da:raster[bg:bg+4]=b'\0'*4
            continue
        if sa==255 or not da:
            raster[bg:bg+4]=layer[fg:fg+4]
            continue
        a_front=sa*255
        a_back=da*(255-sa)
        alpha=a_front+a_back
        for j in (0,1,2):
            raster[bg+j]=(layer[fg+j]*a_front+raster[bg+j]*a_back+alpha//2)//alpha
        raster[bg+3]=(alpha+127)//255


def compose(project,frame,read_asset,ffmpeg,*,transparent=False):
    w,h,layers=plan(project,frame,transparent=transparent)
    message=ALPHA_MESSAGE if transparent else MESSAGE
    if not LOCK.acquire(blocking=False):
        raise ValueError('다른 sRGB 프루프가 처리 중이에요.')
    try:
        dest=color_proof.profile_bytes(color_proof.PROFILES['sRGB'])
        if not dest:raise ValueError(message)
        rasters={}
        channels=4 if transparent else 3
        line=w*channels
        result=bytearray(line*h)
        lower=None
        for aid,dx,dy in layers:
            if aid not in rasters:
                asset,path=read_asset(aid)
                rasters[aid]=(_managed_alpha(asset,path,ffmpeg,w,h,dest) if transparent
                              else _managed_raster(asset,path,ffmpeg,w,h))
            image=rasters[aid]
            x0,x1=max(0,dx),min(w,w+dx)
            y0,y1=max(0,dy),min(h,h+dy)
            for y in range(y0,y1):
                def copy(left,right):
                    if left>=right:return
                    dst=y*line+left*channels;src=(y-dy)*line+(left-dx)*channels
                    result[dst:dst+(right-left)*channels]=image[src:src+(right-left)*channels]
                if lower is not None and lower[1]<=y<lower[3]:
                    overlap0,overlap1=max(x0,lower[0]),min(x1,lower[2])
                    if overlap0<overlap1:
                        copy(x0,overlap0)
                        dst=y*line+overlap0*channels;src=(y-dy)*line+(overlap0-dx)*channels
                        _source_over(result,image,dst,src,overlap1-overlap0)
                        copy(overlap1,x1)
                        continue
                copy(x0,x1)
            if transparent:lower=(x0,y0,x1,y1)
        return _encode(result,w,h,channels,dest)
    except (OSError,subprocess.SubprocessError,color_proof.ProofError) as error:
        raise ValueError(message) from error
    finally:LOCK.release()
