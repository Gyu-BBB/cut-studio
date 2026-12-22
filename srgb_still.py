"""Actual sRGB timeline proof composition for bounded opaque stills."""
import struct
import subprocess
import threading
import zlib

import color_proof
import psd_icc


MESSAGE = ('sRGB 프루프 PNG는 색 프로필이 확인된 sRGB·Display P3 불투명 PNG만 '
           '지원해요. 가로 720p 프로젝트의 원본 크기, 정수 위치, 효과 없는 프레임을 선택하세요.')
LOCK=threading.BoundedSemaphore(1)
MAX_CLIPS=4


NEUTRAL={'scale':1,'opacity':1,'rotation':0,'brightness':0,'contrast':1,'saturation':1,
         'cropLeft':0,'cropRight':0,'cropTop':0,'cropBottom':0,'maskShape':'none',
         'fadeIn':0,'fadeOut':0,'maskFeather':0,'maskInvert':False,'endX':None,'endY':None}
UNSUPPORTED=('effects','transition','motionKeys','transformKeys','maskCompound','maskKeys','maskSimilarity',
             'maskFrameEdits','trackMatte','stabilization','layerShadow','layerOutline','layerGloss',
             'stampDocument','linkedSource','fillDocument','brushDocument','vectorDocument','regionDocument',
             'lutId','blendMode','ratePercent','reverseVideo','speedCurve','frameInterpolation')


def plan(project,frame):
    w,h,fps=(project[k] for k in ('width','height','fps'))
    if (type(frame) is not int or not 0<=frame<60*fps or (w,h)!=(1280,720)
            or project.get('trackAdjustment') or project.get('trackColorAdjustment')
            or any(c.get('trackMatte') or c.get('transition') for c in project['clips'])):
        raise ValueError(MESSAGE)
    order={t['id']:i for i,t in enumerate(project['tracks']) if not t['muted']}
    clips=sorted((c for c in project['clips'] if c['trackId'] in order and c['kind']!='audio' and
                  round(c['start']*fps)<=frame<round((c['start']+c['duration'])*fps)),
                 key=lambda c:order[c['trackId']])
    if not 1<=len(clips)<=MAX_CLIPS or len({c['trackId'] for c in clips})!=len(clips):
        raise ValueError(MESSAGE)
    output=[]
    for c in clips:
        if (c['kind']!='image' or any(c.get(k,v)!=v for k,v in NEUTRAL.items())
                or any(c.get(k) for k in UNSUPPORTED) or c.get('freezeAt') is not None):
            raise ValueError(MESSAGE)
        dx,dy=(c['x']-.5)*w,(c['y']-.5)*h
        if abs(dx-round(dx))>1e-8 or abs(dy-round(dy))>1e-8:
            raise ValueError(MESSAGE)
        output.append((c['assetId'],round(dx),round(dy)))
    # The base proof must actually cover every output pixel, not fill
    # uncovered/unknown values with a newly tagged matte.
    if output[0][1:]!=(0,0):
        raise ValueError(MESSAGE)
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
    job=subprocess.run([ffmpeg,'-hide_banner','-loglevel','error','-xerror','-nostdin','-protocol_whitelist','pipe',
                        '-f','png_pipe','-i','pipe:0','-frames:v','1','-pix_fmt','rgb24',
                        '-threads','1','-f','rawvideo','pipe:1'],input=png,capture_output=True,timeout=12)
    if job.returncode or len(job.stdout)!=w*h*3:raise ValueError(MESSAGE)
    return job.stdout


def _chunk(tag,data):
    return struct.pack('>I',len(data))+tag+data+struct.pack('>I',zlib.crc32(data,zlib.crc32(tag)))


def compose(project,frame,read_asset,ffmpeg):
    w,h,layers=plan(project,frame)
    if not LOCK.acquire(blocking=False):
        raise ValueError('다른 sRGB 프루프가 처리 중이에요.')
    try:
        dest=color_proof.profile_bytes(color_proof.PROFILES['sRGB'])
        if not dest:raise ValueError(MESSAGE)
        rasters={}
        line=w*3
        result=bytearray(line*h)
        for aid,dx,dy in layers:
            if aid not in rasters:
                asset,path=read_asset(aid)
                rasters[aid]=_managed_raster(asset,path,ffmpeg,w,h)
            image=rasters[aid]
            x0,x1=max(0,dx),min(w,w+dx)
            y0,y1=max(0,dy),min(h,h+dy)
            for y in range(y0,y1):
                dst=y*line+x0*3;src=(y-dy)*line+(x0-dx)*3;n=(x1-x0)*3
                result[dst:dst+n]=image[src:src+n]
        raw=b''.join(b'\0'+result[y*line:(y+1)*line] for y in range(h))
        return (color_proof.PNG+_chunk(b'IHDR',struct.pack('>IIBBBBB',w,h,8,2,0,0,0))
                +_chunk(b'iCCP',psd_icc.png_profile_payload(dest))
                +_chunk(b'IDAT',zlib.compress(raw,3))+_chunk(b'IEND',b''))
    except (OSError,subprocess.SubprocessError,color_proof.ProofError) as error:
        raise ValueError(MESSAGE) from error
    finally:LOCK.release()
