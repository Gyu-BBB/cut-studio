"""Opt-in exact one-layer PSD v1 rectangle vector-mask export.

Only already-transparent, zero-RGB exterior pixels are admitted. No pixels
are reconstructed, exposed, changed, flattened from a composite, or guessed.
"""
import hashlib
import json
import math
import os
from pathlib import Path
import re
import stat
import struct
import threading
import time
import zlib
from contextlib import ExitStack, contextmanager

from psd_io import HEADER, PSD_MIME
from psd_layers import Reader
import psd_vector_rectangle as rectangle

WIDTH,HEIGHT=rectangle.DIMS
UNIT=rectangle.UNIT
MAX_REQUEST=2*1024**2
MAX_PROJECT=2*1024**2
MAX_META=64*1024
WALL=15
MAX_PNG=5*1024**2
LIMIT=rectangle.LIMIT
ERROR='Requires one ordinary 720p RGBA PNG with an exact non-inverted binary rectangle mask and already-zero exterior pixels.'
GATE=threading.BoundedSemaphore(1)
IDENT=re.compile(r'[A-Za-z0-9_-]{1,64}\Z')
DIGEST=re.compile(r'[a-f0-9]{64}\Z')
PROJECT_KEYS={'version','id','name','width','height','fps','tracks','assets','clips','markers','exportRange'}
TRACK_KEYS={'id','name','type','muted','locked','syncRipple','audioGainDb','audioSolo','editOff','insertTarget'}
ASSET_KEYS={'id','name','type','duration','width','height','hasAudio','url'}
OPTIONAL_ASSET={'sourceColor','sourceMetadata'}
CLIP_KEYS={'id','trackId','assetId','kind','start','duration','sourceIn','maskShape','maskX','maskY','maskWidth','maskHeight'}
DEFAULTS={'x':.5,'y':.5,'endX':None,'endY':None,'scale':1,'rotation':0,'opacity':1,'brightness':0,
          'volume':1,'contrast':1,'saturation':1,'cropLeft':0,'cropRight':0,'cropTop':0,'cropBottom':0,
          'fadeIn':0,'fadeOut':0,'audioFadeIn':0,'audioFadeOut':0,'maskFeather':0,'maskInvert':False,
          'ratePercent':100,'blendMode':'normal','effects':[],'motionKeys':[],'transformKeys':{}}
TRACK_DEFAULTS={'muted':False,'locked':False,'syncRipple':False,'audioGainDb':0,'audioSolo':False}
LABEL=b'Vector rectangle'
PNG=b'\x89PNG\r\n\x1a\n'


def need(ok):
    if not ok:raise ValueError(ERROR)


def unique(rows):
    obj=dict(rows);need(len(obj)==len(rows));return obj


def same(a,b):
    return (type(a) in (int,float) and type(b) in (int,float) and a==b) or (type(a) is type(b) and a==b)


def identity(v):
    return type(v) is str and IDENT.fullmatch(v) is not None


def number(v):
    need(type(v) in (int,float) and math.isfinite(v));return v


def frame(v,fps):
    n=number(v)*fps;rounded=round(n)
    need(0<=rounded<=1800*fps and abs(n-rounded)<=1e-7)
    return rounded


def bounds(c):
    need(c.get('maskShape')=='rectangle')
    x,y,w,h=(number(c[k]) for k in ('maskX','maskY','maskWidth','maskHeight'))
    need(0<w<=1 and 0<h<=1 and 0<=x<=1 and 0<=y<=1)
    edges=(x-w/2,y-h/2,x+w/2,y+h/2)
    fixed=tuple(round(a*UNIT) for a in edges)
    need(all(a==n/UNIT and 0<=n<=UNIT for a,n in zip(edges,fixed)))
    left,top,right,bottom=fixed
    need(right-left>=rectangle.MIN_EXTENT and bottom-top>=rectangle.MIN_EXTENT)
    need(all(n*d%UNIT==0 for n,d in zip(fixed,(WIDTH,HEIGHT,WIDTH,HEIGHT))))
    return fixed


def plan(p,index):
    # Raw authored graph check BEFORE native normalization or registry access.
    # Unknown editing fields are refused rather than silently flattened.
    need(type(p) is dict and not p.keys()-PROJECT_KEYS and type(p.get('version')) is int and p['version']==1
         and identity(p.get('id')) and type(p.get('name')) is str and len(p['name'])<=80
         and type(p.get('width')) is int and type(p.get('height')) is int and (p['width'],p['height'])==(WIDTH,HEIGHT)
         and type(p.get('fps')) is int and p['fps'] in (24,25,30,50,60)
         and type(p.get('markers',[])) is list and not p.get('markers') and type(p.get('exportRange',{})) is dict and not p.get('exportRange'))
    fps=p['fps'];need(type(index) is int and 0<=index<1800*fps)
    tracks=p['tracks'];clips=p['clips'];assets=p['assets']
    need(type(tracks) is list and 1<=len(tracks)<=16 and type(clips) is list and len(clips)==1 and
         type(assets) is list and len(assets)==1 and type(assets[0]) is dict and identity(assets[0].get('id')))
    seen=set()
    for t in tracks:
        need(type(t) is dict and not t.keys()-TRACK_KEYS and identity(t.get('id')) and t['id'] not in seen
             and t.get('type') in ('audio','visual') and type(t.get('name')) is str and len(t['name'])<=80
             and all(same(t.get(k,v),v) for k,v in TRACK_DEFAULTS.items()))
        seen.add(t['id'])
    c=clips[0];need(type(c) is dict and CLIP_KEYS<=c.keys() and not c.keys()-CLIP_KEYS-DEFAULTS.keys()
        and identity(c['id']) and c['trackId'] in seen and c['kind']=='image' and c['assetId']==assets[0]['id']
        and next(t['type'] for t in tracks if t['id']==c['trackId'])=='visual'
        and all(same(c.get(k,v),v) for k,v in DEFAULTS.items()))
    start,length,source=(frame(c[k],fps) for k in ('start','duration','sourceIn'))
    need(source==0 and length>0 and start<=index<start+length<=1800*fps)
    return c['assetId'],bounds(c),index,fps,start,length


def _stamp(st):
    return (st.st_dev,st.st_ino,st.st_uid,st.st_mode,st.st_nlink,st.st_size,st.st_mtime_ns,st.st_ctime_ns)


def canonical(obj):
    # Browser JSON has one Number type; preserve the boolean distinction but
    # normalize exact integer-valued floats in the same way as the existing
    # saved-frame copy contract. No omission of any authored fields.
    def norm(v):
        if type(v) is float and v.is_integer():return int(v)
        if type(v) is list:return [norm(x) for x in v]
        if type(v) is dict:return {k:norm(x) for k,x in v.items()}
        return v
    return json.dumps(norm(obj),ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False).encode()


def decode(raw):
    return json.loads(raw.decode('utf-8'),object_pairs_hook=unique,parse_constant=lambda _:need(False))


@contextmanager
def root_descriptor(path,deadline):
    # Both directory paths originate exclusively from server constants.
    # Check their named and held identity; no caller-supplied path resolution.
    path=Path(path);before=path.lstat()
    need(path.is_absolute() and stat.S_ISDIR(before.st_mode) and before.st_uid==os.geteuid() and
         not before.st_mode&0o022 and path.resolve(strict=True)==path)
    def key(st):return (st.st_dev,st.st_ino,st.st_uid,st.st_mode)
    fd=os.open(path,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW|os.O_CLOEXEC)
    try:
        def check():
            need(time.monotonic()<deadline and key(before)==key(os.fstat(fd))==key(path.lstat()) and
                 path.resolve(strict=True)==path)
        check();yield fd,key(before),check;check()
    finally:os.close(fd)


@contextmanager
def captured(directory,name,limit,deadline):
    # Same held-descriptor pattern as native migration: no-follow regular
    # owner file, exactly bounded bytes, identity/stamp before and after,
    # nonblocking open and a shared wall deadline. Read only the one named
    # project, one registration record and the one registered source.
    before=os.stat(name,dir_fd=directory,follow_symlinks=False)
    need(stat.S_ISREG(before.st_mode) and before.st_uid==os.geteuid() and before.st_nlink==1 and
         not before.st_mode&0o022 and 0<before.st_size<=limit)
    fd=os.open(name,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK|os.O_CLOEXEC,dir_fd=directory)
    try:
        def stamp_check():
            need(time.monotonic()<deadline and
                 _stamp(before)==_stamp(os.fstat(fd))==_stamp(os.stat(name,dir_fd=directory,follow_symlinks=False)))
        def read(keep):
            stamp_check();os.lseek(fd,0,os.SEEK_SET);digest=hashlib.sha256();remaining=before.st_size;chunks=[]
            while remaining:
                need(time.monotonic()<deadline);part=os.read(fd,min(remaining,1024*1024));need(part)
                digest.update(part);remaining-=len(part)
                if keep:chunks.append(part)
            need(not os.read(fd,1));stamp_check()
            return digest.hexdigest(),b''.join(chunks)
        digest,data=read(True);need(len(data)==before.st_size)
        def verify():
            again,_=read(False);need(again==digest)
        yield data,digest,_stamp(before),verify
        stamp_check()
    finally:os.close(fd)


def selected_asset(public,record,aid):
    # Ordinary registry load() checks a stable path symlink then opens JSON,
    # but is not descriptor-bound and has no size/owner/stamp/duplicate bound.
    # This route does not use it or read_asset/asset_public. The real exact
    # private record must match the saved public metadata plus filename.
    need(type(public) is dict and ASSET_KEYS<=public.keys()<=ASSET_KEYS|OPTIONAL_ASSET and
         public.get('id')==aid and public.get('type')=='image' and public.get('hasAudio') is False and
         (public.get('width'),public.get('height'))==(WIDTH,HEIGHT) and
         all(type(public.get(k)) is int for k in ('width','height')) and
         same(public.get('duration'),5) and public.get('url')=='/media/'+aid and
         type(public.get('name')) is str and 0<len(public['name'])<=80)
    need(type(record) is dict and canonical(record)==canonical({**public,'filename':aid+'.png'}))



def decode_png(data):
    need(type(data) is bytes and 0<len(data)<=MAX_PNG and data.startswith(PNG))
    r=Reader(data[8:]);chunks=[]
    for i in range(4096):
        n,key=r.unpack('I4s');part=bytes(r.take(n));need(r.n('I')==zlib.crc32(part,zlib.crc32(key)))
        if i==0:need(key==b'IHDR' and part==struct.pack('>IIBBBBB',WIDTH,HEIGHT,8,6,0,0,0))
        elif key==b'IDAT':chunks.append(part)
        elif key==b'IEND':
            need(n==0 and chunks and not r.remaining());break
        else:need(False)
    else:need(False)
    stride=WIDTH*4+1;expected=stride*HEIGHT
    try:
        d=zlib.decompressobj();raw=d.decompress(b''.join(chunks),expected+1)
    except zlib.error:raise ValueError(ERROR) from None
    need(len(raw)==expected and d.eof and not d.unused_data and not d.unconsumed_tail and not any(raw[::stride]))
    return b''.join(raw[y*stride+1:(y+1)*stride] for y in range(HEIGHT))


def pixels_ok(rgba,fixed):
    need(type(rgba) is bytes and len(rgba)==WIDTH*HEIGHT*4)
    l,t,r,b=(n*d//UNIT for n,d in zip(fixed,(WIDTH,HEIGHT,WIDTH,HEIGHT)))
    expected=b'\xff'*(r-l)
    for y in range(HEIGHT):
        row=rgba[y*WIDTH*4:(y+1)*WIDTH*4]
        if t<=y<b:
            need(not any(row[:l*4]) and not any(row[r*4:]) and row[l*4+3:r*4:4]==expected)
        else:need(not any(row))
    return l,t,r,b


def section(data):return struct.pack('>I',len(data))+data


def write(rgba,fixed):
    pixels_ok(rgba,fixed)
    l,t,r,b=fixed;pixels=WIDTH*HEIGHT
    vmsk=(struct.pack('>II',3,0)+struct.pack('>H24s',6,bytes(24))+
          struct.pack('>HH22s',8,0,bytes(22))+struct.pack('>HH22s',0,4,bytes(22)))
    for x,y in ((l,t),(r,t),(r,b),(l,b)):
        vmsk+=struct.pack('>H6i',2,y,x,y,x,y,x)
    need(rectangle.rectangle(vmsk)==fixed)
    label=bytes((len(LABEL),))+LABEL+bytes((-(1+len(LABEL)))%4)
    extra=bytes(8)+label+b'8BIMvmsk'+section(vmsk)+bytes(len(vmsk)%2)
    rec=(struct.pack('>iiiiH',0,0,HEIGHT,WIDTH,4)+b''.join(struct.pack('>hI',k,pixels+2) for k in (0,1,2,-1))+
         b'8BIMnorm'+bytes((255,0,0,0))+section(extra))
    planes=[rgba[k::4] for k in range(4)]
    info=struct.pack('>h',1)+rec+b''.join(bytes(2)+p for p in planes)
    info+=bytes(len(info)%2)
    result=(HEADER.pack(b'8BPS',1,bytes(6),3,HEIGHT,WIDTH,8,3)+bytes(8)+
            section(section(info)+bytes(4))+bytes(2)+b''.join(planes[:3]))
    need(len(result)<=LIMIT)
    # Independently admit through the existing exact vector import reader.
    rows=rectangle.read_native(result,(WIDTH,HEIGHT))
    need(len(rows)==1 and bounds(rows[0]['nativeMask'])==fixed
         and all(rows[0]['planes'][k]==p for k,p in zip((0,1,2,-1),planes)))
    return result


def prepare(raw,projects,media,validate,save_lock,*,confirmed=False):
    need(type(raw) is bytes and 0<len(raw)<=MAX_REQUEST and type(confirmed) is bool)
    req=decode(raw)
    need(type(req) is dict and req.keys()==({'project','frame','digest','acknowledged'} if confirmed else {'project','frame'}))
    if confirmed:need(req['acknowledged'] is True and type(req['digest']) is str and DIGEST.fullmatch(req['digest']))
    p,index=req['project'],req['frame'];planned=plan(p,index)
    aid,fixed,*_=planned;pid=p['id']
    deadline=time.monotonic()+WALL
    # Do not wait on another save or permit publication of stale state. All
    # capture and recomputation occur under the same ordinary project lock;
    # release before HTTP transfer (no slow-client lock retention).
    need(save_lock.acquire(blocking=False))
    try:
        with ExitStack() as stack:
            projfd,projroot,projcheck=stack.enter_context(root_descriptor(projects,deadline))
            mediafd,mediaroot,mediacheck=stack.enter_context(root_descriptor(media,deadline))
            need(projroot[:2]!=mediaroot[:2])
            savedraw,savedsha,savedstamp,savedcheck=stack.enter_context(captured(projfd,pid+'.cutstudio.json',MAX_PROJECT,deadline))
            saved=decode(savedraw);savedcanonical=canonical(saved)
            need(savedcanonical==canonical(p) and plan(saved,index)==planned)
            metaraw,metasha,metastamp,metacheck=stack.enter_context(captured(mediafd,aid+'.json',MAX_META,deadline))
            metadata=decode(metaraw);public=saved['assets'][0]
            selected_asset(public,metadata,aid)
            # Strict raw scope was checked before validation. No native
            # read_asset fallback: feed the one descriptor-verified asset
            # as isolated metadata, and prove full normalization equality.
            checked=validate(saved,isolated_assets={aid:(dict(public),Path(media)/(aid+'.png'))})
            need(plan(checked,index)==planned and canonical(checked)==savedcanonical and canonical(saved)==savedcanonical)
            projcheck();mediacheck();savedcheck();metacheck()
            png,pngsha,pngstamp,pngcheck=stack.enter_context(captured(mediafd,aid+'.png',MAX_PNG,deadline))
            rgba=decode_png(png);output=write(rgba,fixed);pixel_bounds=list(pixels_ok(rgba,fixed))
            # Bind exact saved bytes, exact registration, source and output
            # bytes plus descriptor/path stamps. Even a same-byte rewritten
            # source or saved record after preview invalidates confirmation.
            binding={'savedSha256':savedsha,'metadataSha256':metasha,'sourceSha256':pngsha,
                     'outputSha256':hashlib.sha256(output).hexdigest(),'frame':index,
                     'roots':(projroot,mediaroot),'stamps':(savedstamp,metastamp,pngstamp)}
            digest=hashlib.sha256(b'vector-mask-export/v1\0'+canonical(binding)).hexdigest()
            if confirmed:need(digest==req['digest'])
            # Recheck exact bytes, descriptors and directory identities
            # immediately before returning either receipt or output.
            savedcheck();metacheck();pngcheck();projcheck();mediacheck()
            if confirmed:return output
            return {'digest':digest,'width':WIDTH,'height':HEIGHT,'bounds':pixel_bounds,
                    'byteLength':len(output),'sourceVerified':True,'projectWritten':False,'photoshopHostVerified':False}
    finally:save_lock.release()



def dispatch(handler,projects,media,validate,save_lock,*,confirmed=False):
    if not GATE.acquire(blocking=False):return handler.payload(429,{'error':ERROR})
    try:
        try:result=prepare(handler.data(MAX_REQUEST),projects,media,validate,save_lock,confirmed=confirmed)
        except (ValueError,TypeError,KeyError,OSError,ArithmeticError,RecursionError,struct.error):
            return handler.payload(422,{'error':ERROR})
        if not confirmed:return handler.payload(200,result)
        handler.send_response(200);handler.safety()
        handler.send_header('Content-Type',PSD_MIME)
        handler.send_header('Content-Disposition','attachment; filename="cut-studio-vector-mask.psd"')
        handler.send_header('Content-Length',str(len(result)));handler.end_headers();handler.wfile.write(result)
    finally:GATE.release()
