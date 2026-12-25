"""One ordinary RGB8 PSD raster layer with an independent full-canvas user mask."""
import json
import shutil
import struct
import subprocess
import tempfile
import threading
import zlib

import psd_icc
import psd_export_layers as psd
from psd_io import HEADER, PSD_MIME
from srgb_still import NEUTRAL, UNSUPPORTED

ERROR='PSD raster mask export requires one unmodified full-canvas RGBA PNG and a separate full-canvas alpha PNG matte.'
MAX_PNG=18*1024**2
LOCK=threading.BoundedSemaphore(1)


def plan(project,frame):
    w,h,fps=(project[k] for k in ('width','height','fps'))
    if (type(frame) is not int or frame<0 or not 1<=w*h<=4_000_000
        or project.get('trackAdjustment') or project.get('trackColorAdjustment')
        or any(c.get('transition') for c in project['clips'])):
        raise ValueError(ERROR)
    tracks={t['id']:t for t in project['tracks']}
    if any('positionedMaskDefault' in t.get('psdRaster',{}) for t in tracks.values()):raise ValueError(ERROR)
    active=[c for c in project['clips'] if not tracks[c['trackId']]['muted'] and
            round(c['start']*fps)<=frame<round((c['start']+c['duration'])*fps)]
    if len(active)!=1 or active[0].get('trackMatte',{}).get('mode')!='alpha':
        raise ValueError(ERROR)
    base=active[0]
    matte_id=base['trackMatte']['track']
    matte=[c for c in project['clips'] if c['trackId']==matte_id]
    if (len(matte)!=1 or not tracks[matte_id]['muted'] or
        not round(matte[0]['start']*fps)<=frame<round((matte[0]['start']+matte[0]['duration'])*fps)):
        raise ValueError(ERROR)
    for c in (base,matte[0]):
        if (c['kind']!='image' or (c.get('x'),c.get('y'))!=(.5,.5) or
            any(c.get(k,default)!=default for k,default in NEUTRAL.items()) or
            any(c.get(k) for k in UNSUPPORTED if k!='trackMatte') or
            c.get('freezeAt') is not None or c is matte[0] and c.get('trackMatte')):
            raise ValueError(ERROR)
    return w,h,tracks[base['trackId']]['name'],base['assetId'],matte[0]['assetId']


def decode(asset,path,ffmpeg,w,h,profile):
    if (asset.get('type')!='image' or path.suffix.lower()!='.png' or
        (asset.get('width'),asset.get('height'))!=(w,h)):
        raise ValueError(ERROR)
    with path.open('rb') as f:
        data=f.read(MAX_PNG+1)
    if len(data)>MAX_PNG or not data.startswith(b'\x89PNG\r\n\x1a\n'):
        raise ValueError(ERROR)
    r=memoryview(data)
    at=8
    kinds=[]
    while at+12<=len(r) and len(kinds)<4096:
        n,key=struct.unpack_from('>I4s',r,at)
        end=at+12+n
        if end>len(r) or key not in (b'IHDR',b'iCCP',b'IDAT',b'IEND'):
            raise ValueError(ERROR)
        payload=r[at+8:end-4]
        if zlib.crc32(r[at+4:end-4])!=struct.unpack_from('>I',r,end-4)[0]:
            raise ValueError(ERROR)
        if key==b'IHDR':
            if kinds or bytes(payload)!=struct.pack('>IIBBBBB',w,h,8,6,0,0,0):
                raise ValueError(ERROR)
        elif not kinds:
            raise ValueError(ERROR)
        if key==b'iCCP':
            x=bytes(payload)
            cut=x.find(b'\0')
            if kinds!=[b'IHDR'] or not 1<=cut<=79 or x[cut+1:cut+2]!=b'\0' or n>psd_icc.MAX_PROFILE:
                raise ValueError(ERROR)
            try:
                d=zlib.decompressobj()
                decoded=d.decompress(x[cut+2:],psd_icc.MAX_PROFILE+1)
            except zlib.error as e:
                raise ValueError(ERROR) from e
            if decoded!=profile or not d.eof or d.unused_data or d.unconsumed_tail:
                raise ValueError(ERROR)
        if key==b'IEND':
            if n or end!=len(r) or b'IDAT' not in kinds:
                raise ValueError(ERROR)
            break
        kinds.append(key)
        at=end
    else:
        raise ValueError(ERROR)
    try:
        result=subprocess.run([ffmpeg,'-v','error','-xerror','-nostdin','-protocol_whitelist','pipe',
          '-threads','1','-f','png_pipe','-i','pipe:0','-frames:v','1','-pix_fmt','rgba',
          '-threads','1','-f','rawvideo','pipe:1'],input=data,capture_output=True,timeout=10)
    except subprocess.TimeoutExpired as e:
        raise ValueError(ERROR) from e
    if result.returncode or len(result.stdout)!=w*h*4:
        raise ValueError(ERROR)
    return result.stdout


def encode(f,w,h,name,base,alpha_mask,profile):
    pixels=w*h
    if not 1<=pixels<=4_000_000 or len(base)!=pixels*4 or len(alpha_mask)!=pixels or not profile:
        raise ValueError(ERROR)
    keys=(0,1,2,-1,-2)
    extra=psd.SIZE.pack(20)+struct.pack('>iiiiBBH',0,0,h,w,0,0,0)+bytes(4)+psd.label_bytes(name)
    record=struct.pack('>hiiiiH',1,0,0,h,w,5)+b''.join(struct.pack('>hI',k,pixels+2) for k in keys)
    record+=b'8BIMnorm\xff\0\0\0'+psd.SIZE.pack(len(extra))+extra
    n=len(record)+5*(pixels+2)
    pad=n%2
    resource=psd_icc.resource_bytes(profile)
    f.write(HEADER.pack(b'8BPS',1,bytes(6),3,h,w,8,3))
    f.write(bytes(4)+psd.SIZE.pack(len(resource))+resource)
    f.write(psd.SIZE.pack(8+n+pad)+psd.SIZE.pack(n+pad)+record)
    for c in range(4):
        f.write(bytes(2)+base[c::4])
    f.write(bytes(2)+alpha_mask+bytes(pad+4))
    # The document composite is opaque RGB over black, just like ordinary
    # layered PSD output; both original alpha and stencil survive separately.
    alpha=bytes((a*m+127)//255 for a,m in zip(base[3::4],alpha_mask))
    f.write(bytes(2))
    for c in range(3):
        f.write(bytes((v*a+127)//255 for v,a in zip(base[c::4],alpha)))


def dispatch(handler,validate,read_asset,ffmpeg):
    body=json.loads(handler.data(2*1024**2))
    if not isinstance(body,dict):
        raise ValueError(ERROR)
    w,h,name,base_id,matte_id=plan(validate(body.get('project')),body.get('frame'))
    profile=psd_icc.srgb()
    if not profile or not LOCK.acquire(blocking=False):
        raise ValueError(ERROR)
    try:
        base,matte=(decode(*read_asset(id_),ffmpeg,w,h,profile) for id_ in (base_id,matte_id))
        with tempfile.TemporaryFile(prefix='cut-psd-raster-mask-') as out:
            encode(out,w,h,name,base,matte[3::4],profile)
            size=out.tell();out.seek(0)
            handler.send_response(200)
            handler.send_header('Content-Type',PSD_MIME)
            handler.send_header('Content-Disposition','attachment; filename="cut-studio-raster-mask.psd"')
            handler.send_header('Cache-Control','no-store')
            handler.send_header('X-Content-Type-Options','nosniff')
            handler.send_header('Content-Length',str(size))
            handler.end_headers()
            shutil.copyfileobj(out,handler.wfile,length=1024**2)
    finally:
        LOCK.release()
