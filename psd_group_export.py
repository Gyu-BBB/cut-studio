"""One-level Pass Through PSD folder records over exact editable RGB8 rasters."""
import json
import shutil
import struct
import tempfile
import threading

from psb_layers import composite_rows
from psd_export_layers import label_bytes
from psd_folder_spec import name_ok
from psd_icc import srgb, resource_bytes
from psd_io import HEADER, PSD_MIME
from psd_matte_export import decode
from srgb_still import NEUTRAL, UNSUPPORTED

LIMIT=1_000_000
MAX_LAYERS=8
ACTIVE=threading.BoundedSemaphore(1)
ERROR='Grouped PSD export needs an opaque unmodified base and contiguous one-level Pass Through folder raster tracks.'


def plan(project,frame):
    w,h,fps=(project[k] for k in ('width','height','fps'))
    if (type(frame) is not int or frame<0 or not 1<=w*h<=LIMIT or project.get('trackAdjustment')
            or project.get('trackColorAdjustment') or any(c.get('transition') for c in project['clips'])):
        raise ValueError(ERROR)
    order={t['id']:i for i,t in enumerate(project['tracks'])}
    clips=sorted([c for c in project['clips'] if not project['tracks'][order[c['trackId']]]['muted'] and
                  round(c['start']*fps)<=frame<round((c['start']+c['duration'])*fps)],
                 key=lambda c:order[c['trackId']])
    if not 1<=len(clips)<=MAX_LAYERS or len({c['trackId'] for c in clips})!=len(clips):
        raise ValueError(ERROR)
    if any(t['muted'] and t.get('psdRaster') for t in project['tracks']):
        raise ValueError(ERROR)
    used=0;stack=[];f=None;seen=set()
    for c in clips:
        t=project['tracks'][order[c['trackId']]]
        origin=t.get('psdRaster')
        if (t['type']!='visual' or t.get('role')=='caption' or not origin or 'folder' not in origin or not name_ok(t['name'])
            or c['kind']!='image' or (c['x'],c['y'])!=(.5,.5)
            or any(c.get(k,v)!=v for k,v in NEUTRAL.items() if k!='opacity')
            or any(c.get(k) for k in UNSUPPORTED) or c.get('freezeAt') is not None):
            raise ValueError(ERROR)
        op=round(c['opacity']*255)
        if abs(c['opacity']-op/255)>1e-10:raise ValueError(ERROR)
        step=origin['folder']
        if step!=f:
            if step:
                if step['id'] in seen:raise ValueError(ERROR)
                seen.add(step['id'])
            f=step
        bounds=tuple(origin['bounds'])
        used+=bounds[2]*bounds[3]*4
        stack.append((t['name'],c['assetId'],op,bounds,step))
    if (not seen or stack[0][3]!=(0,0,w,h) or stack[0][2]!=255
            or used+w*h*3>24*1024**2
            or {t['id'] for t in project['tracks'] if t.get('psdRaster')}!={c['trackId'] for c in clips}):
        raise ValueError(ERROR)
    return w,h,stack


def cut(raw,w,h,bounds):
    l,t,sw,sh=bounds
    if len(raw)!=w*h*4:
        raise ValueError(ERROR)
    if bounds==(0,0,w,h):
        return raw
    out=bytearray(sw*sh*4)
    for y in range(h):
        row=raw[y*w*4:(y+1)*w*4]
        if t<=y<t+sh:
            right=(l+sw)*4
            if any(row[:l*4]) or any(row[right:]):raise ValueError(ERROR)
            out[(y-t)*sw*4:(y-t+1)*sw*4]=row[l*4:right]
        elif any(row):
            raise ValueError(ERROR)
    return out


def block(data):
    return struct.pack('>I',len(data))+data


def write(out,w,h,rows,profile):
    base=rows[0][1]
    if base[3::4]!=b'\xff'*(w*h):
        raise ValueError(ERROR)

    def record(n,rect,opacity,flag,tag=b''):
        x,y,sw,sh=rect
        planes=b''.join(struct.pack('>hI',k,2+sw*sh) for k in (0,1,2,-1))
        return (struct.pack('>iiiiH',y,x,y+sh,x+sw,4)+planes+
                b'8BIMnorm'+bytes((opacity,0,flag,0))+block(bytes(8)+label_bytes(n)+tag))
    def marker(n,k):
        data=struct.pack('>I',k)+(b'' if k==3 else b'8BIMpass')
        return record(n,(0,0,0,0),255,24,b'8BIMlsct'+block(data)),b''
    parts=[];folder=None
    for name,pixels,opacity,rect,f in rows:
        if f!=folder:
            if folder:
                parts.append(marker(folder['name'],2 if folder['closed'] else 1))
            if f:
                parts.append(marker('</Layer group>',3))
            folder=f
        parts.append((record(name,rect,opacity,8),pixels))
    if folder:
        parts.append(marker(folder['name'],2 if folder['closed'] else 1))
    info=struct.pack('>h',len(parts))+b''.join(row for row,pixels in parts)
    length=len(info)+sum(8+len(pixels) for _,pixels in parts)
    pad=length%2
    out.write(HEADER.pack(b'8BPS',1,bytes(6),3,h,w,8,3)+bytes(4)+block(resource_bytes(profile)))
    out.write(struct.pack('>II',length+pad+8,length+pad)+info)
    for _,pixels in parts:
        for k in range(4):
            out.write(bytes(2));out.write(pixels[k::4])
    out.write(bytes(pad+4+2))
    for row in composite_rows([{'bounds':rect,'opacity':opacity,
                                'channels':{k:memoryview(raw)[i::4] for i,k in enumerate((0,1,2,-1))}}
                               for _,raw,opacity,rect,_ in rows],w,h):
        out.write(row)


def dispatch(handler,validate,read_asset,ffmpeg):
    req=json.loads(handler.data(2*1024**2))
    if type(req) is not dict or req.keys()!={'project','frame'}:
        raise ValueError(ERROR)
    w,h,stack=plan(validate(req['project']),req['frame'])
    profile=srgb()
    if not profile or not ACTIVE.acquire(blocking=False):raise ValueError(ERROR)
    try:
        rows=[]
        for name,asset,opacity,rect,f in stack:
            raw=decode(*read_asset(asset),ffmpeg,w,h,profile)
            rows.append((name,cut(raw,w,h,rect),opacity,rect,f))
        with tempfile.TemporaryFile(prefix='cut-studio-folders-') as out:
            write(out,w,h,rows,profile)
            length=out.tell();out.seek(0)
            handler.send_response(200);handler.safety()
            handler.send_header('Content-Type',PSD_MIME)
            handler.send_header('Content-Disposition','attachment; filename="cut-studio-folders.psd"')
            handler.send_header('Content-Length',str(length));handler.end_headers()
            shutil.copyfileobj(out,handler.wfile,length=1024**2)
    finally:
        ACTIVE.release()
