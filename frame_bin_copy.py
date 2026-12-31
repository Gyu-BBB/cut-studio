"""Explicit saved-project copy with one bounded native transparent sRGB capture.

The existing proof compositor admits only tagged stills at 720p; no video,
title, high-depth or arbitrary graph rendering is introduced here.
"""
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import struct
import tempfile
import threading
import time
import uuid
import zlib

import color_proof
import psd_icc
import srgb_still

ERROR = '저장된 일반 720p sRGB 프루프 프레임만 새 사본의 미디어에 추가할 수 있어요.'
MAX_PROJECT = 2 * 1024**2
MAX_PNG = color_proof.MAX_BYTES
MAX_ASSETS = 8
MAX_META = 65536
MAX_PENDING = 128
MAX_COMPLETE = 1024
TTL = 120
PENDING = {}
COMPLETE = {}
OP = re.compile(r"[0-9a-f]{32}")
HEX = re.compile(r"[0-9a-f]{64}")
UNCERTAIN = "프레임 사본 저장 결과를 확인하지 못했어요. 같은 작업을 다시 실행하지 마세요."


class PublicationUncertain(ValueError):
    pass
GATE = threading.Lock()
KEYS = {'project', 'frame'}
IDENT = re.compile(r'[a-zA-Z0-9_-]{1,64}')


def need(condition):
    if not condition:
        raise ValueError(ERROR)


def canonical(value):
    # Browser JSON has one Number type; preserve boolean distinction while
    # accepting exact integer-valued floats as the same wire number.
    def normal(v):
        if type(v)is float and v.is_integer():return int(v)
        if type(v)is list:return [normal(x) for x in v]
        if type(v)is dict:return {k:normal(x) for k,x in v.items()}
        return v
    return json.dumps(normal(value),ensure_ascii=False,allow_nan=False,sort_keys=True,
                      separators=(',', ':')).encode('utf-8')


def read_exact(path, limit):
    """Bounded ordinary file, stable descriptor and named inode, no links."""
    def fingerprint(st):
        return (st.st_dev, st.st_ino, st.st_mode, st.st_nlink, st.st_size,
                st.st_mtime_ns, st.st_ctime_ns)
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        before = os.fstat(fd)
        need(stat.S_ISREG(before.st_mode) and before.st_nlink == 1 and
             before.st_uid == os.geteuid() and not before.st_mode & 0o022 and
             0 < before.st_size <= limit)
        with os.fdopen(fd, 'rb', closefd=False) as f:
            data = f.read(before.st_size + 1)
        need(len(data) == before.st_size and
             fingerprint(before) == fingerprint(os.fstat(fd)) == fingerprint(path.lstat()))
        return data
    finally:
        os.close(fd)


def png_raster(data, width, height, profile):
    """Exact output of the native proof encoder; no extra ancillary chunks."""
    need(type(data) is bytes and 0 < len(data) <= MAX_PNG and profile is not None)
    got, w, h, _ = color_proof.inspect(data, straight_alpha=True)
    need((w, h, got) == (width, height, profile))
    pos = 8
    chunks = []
    while pos < len(data):
        size, tag = struct.unpack_from('>I4s', data, pos)
        payload = data[pos+8:pos+8+size]
        chunks.append((tag, payload))
        pos += 12 + size
        need(len(chunks) <= 4)
    need([tag for tag, _ in chunks] == [b'IHDR', b'iCCP', b'IDAT', b'IEND'])
    need(chunks[1][1] == psd_icc.png_profile_payload(profile))
    stride = width*4 + 1
    try:
        dec = zlib.decompressobj()
        raw = dec.decompress(chunks[2][1], stride*height+1)
        need(dec.eof and not dec.unused_data and not dec.unconsumed_tail and
             len(raw) == stride*height and all(raw[i] == 0 for i in range(0, len(raw), stride)))
    except zlib.error:
        raise ValueError(ERROR) from None
    return b''.join(raw[i+1:i+stride] for i in range(0,len(raw),stride))


def png_profile(data,width,height,profile):
    png_raster(data,width,height,profile)
    return hashlib.sha256(data).hexdigest()


def decode(raw):
    def unique(rows):
        result=dict(rows)
        need(len(result)==len(rows))
        return result
    return json.loads(raw, object_pairs_hook=unique,
                      parse_constant=lambda _:need(False))


def root_ok(folder):
    st=folder.lstat()
    need(folder.resolve(strict=True)==folder and stat.S_ISDIR(st.st_mode) and
         st.st_uid==os.geteuid() and not st.st_mode&0o022)
    return st.st_dev,st.st_ino


def stamp_path(path):
    st=path.lstat()
    need(stat.S_ISREG(st.st_mode) and st.st_nlink==1 and
         st.st_uid==os.geteuid() and not st.st_mode&0o022 and 0<st.st_size<=MAX_PNG)
    return st.st_dev,st.st_ino,st.st_size,st.st_mtime_ns,st.st_ctime_ns


def publish(files):
    """Exclusive new paths (project last); attempt every owned rollback."""
    created=[]
    try:
        for src,dst in files:
            os.link(src,dst,follow_symlinks=False)
            created.append((src,dst))
    except Exception:
        uncertain=False
        for src,dst in reversed(created):
            try:
                b=dst.lstat()
                try:a=src.lstat()
                except FileNotFoundError:
                    uncertain=True;continue
                if (a.st_dev,a.st_ino)!=(b.st_dev,b.st_ino):
                    uncertain=True
                    continue
                dst.unlink()
            except FileNotFoundError:
                pass
            except OSError:
                uncertain=True
        if uncertain:
            raise PublicationUncertain(UNCERTAIN) from None
        raise


# Refuse all optional clip/track fields, not merely known current effects.
GRAPH={'version','id','name','width','height','fps','tracks','assets','clips','markers','exportRange','mediaBin'}
TRACK={'id','name','type','locked','muted','syncRipple','editOff','insertTarget'}
CLIP={'id','trackId','kind','assetId','start','duration','sourceIn','x','y','scale','opacity','rotation',
      'volume','brightness','cropLeft','cropRight','cropTop','cropBottom','maskShape','maskFeather','maskInvert',
      'maskX','maskY','maskWidth','maskHeight','contrast','saturation','fadeIn','fadeOut','audioFadeIn','audioFadeOut','endX','endY'}
ASSET={'id','name','type','duration','width','height','hasAudio','url'}
OPTIONAL_ASSET={'sourceColor','sourceMetadata','mcpApprovedImageImport'}


def scope(graph):
    need(type(graph) is dict and set(graph)-{'binMetadata','binSubclips'}<=GRAPH and
         type(graph.get('version')) is int and graph['version']==1 and
         (graph.get('width'),graph.get('height'))==(1280,720) and
         type(graph.get('fps')) is int and graph['fps'] in (24,25,30,50,60))
    pid=graph.get('id')
    need(type(pid) is str and bool(IDENT.fullmatch(pid)))
    for key,maximum in (('assets',MAX_ASSETS),('tracks',4),('clips',16)):
        need(type(graph.get(key)) is list and 0<len(graph[key])<=maximum)
    for t in graph['tracks']:
        need(type(t)is dict and t.keys()<=TRACK and t.get('type')=='visual')
    for c in graph['clips']:
        need(type(c)is dict and c.keys()<=CLIP and c.get('kind')=='image')
    return pid


def public_metadata(asset,media):
    need(type(asset)is dict and ASSET<=asset.keys()<=ASSET|OPTIONAL_ASSET)
    aid=asset.get('id')
    need(type(aid)is str and IDENT.fullmatch(aid) and asset.get('type')=='image' and
         asset.get('hasAudio') is False and (asset.get('width'),asset.get('height'))==(1280,720) and
         asset.get('duration')==5.0 and asset.get('url')=='/media/'+aid)
    meta=media/(aid+'.json')
    raw=read_exact(meta,MAX_META)
    record=decode(raw)
    need(type(record)is dict and canonical(record)==canonical({**asset,'filename':aid+'.png'}))
    path=media/(aid+'.png')
    return raw,path,stamp_path(path)


def snapshot(request,projects,media,validate,save_lock):
    """Bound exact saved graph and registry metadata, pixels only for active sources."""
    need(type(request)is dict and set(request)==KEYS and type(request['frame'])is int)
    graph=request['project'];pid=scope(graph)
    roots=root_ok(projects),root_ok(media)
    saved_path=projects/(pid+'.cutstudio.json')
    with save_lock:
        saved_bytes=read_exact(saved_path,MAX_PROJECT)
        saved=decode(saved_bytes)
        need(canonical(saved)==canonical(graph))
        existing={};registry={}
        for a in saved['assets']:
            raw,path,stamp=public_metadata(a,media)
            need(a['id'] not in existing)
            existing[a['id']]=(a,path)
            registry[a['id']]=(hashlib.sha256(raw).hexdigest(),stamp)
        normalized=validate(saved,isolated_assets=existing)
        need(canonical(normalized)==canonical(saved))
    need(len(normalized['assets'])<MAX_ASSETS)
    width,height,layers=srgb_still.plan(normalized,request['frame'],transparent=True)
    profile=color_proof.profile_bytes(color_proof.PROFILES['sRGB'])
    whose={}
    for aid,*_ in layers:
        if aid in whose:continue
        need(aid in existing)
        asset,path=existing[aid]
        source_bytes=read_exact(path,MAX_PNG)
        pixels=png_raster(source_bytes,width,height,profile)
        need(all(pixels[i+3] or not any(pixels[i:i+3]) for i in range(0,len(pixels),4)))
        need(stamp_path(path)==registry[aid][1])
        whose[aid]=source_bytes
    binding=hashlib.sha256(canonical({'projectSha':hashlib.sha256(saved_bytes).hexdigest(),
            'frame':request['frame'],'roots':roots,'registry':registry,
            'active':{aid:hashlib.sha256(raw).hexdigest() for aid,raw in whose.items()}})).hexdigest()
    return normalized,existing,whose,profile,binding


def offer(binding,now=None,create=None):
    now=time.monotonic() if now is None else now
    for op,(_,expires) in tuple(PENDING.items()):
        if expires<=now:del PENDING[op]
    need(len(PENDING)<MAX_PENDING and len(COMPLETE)<MAX_COMPLETE)
    op=uuid.uuid4().hex if create is None else create()
    need(type(op)is str and OP.fullmatch(op) and op not in PENDING and op not in COMPLETE)
    PENDING[op]=(binding,now+TTL)
    return op


def consume(op,digest,now=None):
    now=time.monotonic() if now is None else now
    pending=PENDING.pop(op,None)
    need(pending is not None and pending[0]==digest and pending[1]>now)


def asset_id(op):
    return hashlib.sha256(('frame-bin-copy:'+op).encode('ascii')).hexdigest()[:32]


def preview(request,projects,media,validate,save_lock):
    need(GATE.acquire(blocking=False))
    try:
        normalized,_,_,_,binding=snapshot(request,projects,media,validate,save_lock)
        op=offer(binding)
        return {'operationId':op,'digest':binding,'frame':request['frame'],
                'sourceProject':normalized['id'],'copyName':'Frame capture '+op[:8],'copyOnly':True}
    finally:GATE.release()


def compose_captured(normalized,frame,whose,profile):
    # Reuse the exact native sRGB proof planner, source-over arithmetic and
    # encoder for the strict app-generated unfiltered PNG profile. No process.
    width,height,layers=srgb_still.plan(normalized,frame,transparent=True)
    raster=bytearray(width*height*4);line=width*4
    images={aid:png_raster(raw,width,height,profile) for aid,raw in whose.items()}
    for aid,dx,dy in layers:
        img=images[aid]
        x0,x1=max(0,dx),min(width,width+dx)
        y0,y1=max(0,dy),min(height,height+dy)
        for y in range(y0,y1):
            if x0<x1:
                dst=y*line+x0*4;src=(y-dy)*line+(x0-dx)*4
                srgb_still._source_over(raster,img,dst,src,x1-x0)
    return srgb_still._encode(raster,width,height,4,profile)


def capture(request,projects,media,validate,write_json,save_lock):
    """One-use explicit preview token; never retry an uncertain operation."""
    need(type(request)is dict and set(request)==KEYS|{'operationId','digest','approve'} and
         request['approve'] is True and type(request['operationId'])is str and
         OP.fullmatch(request['operationId']) and type(request['digest'])is str and HEX.fullmatch(request['digest']))
    need(GATE.acquire(blocking=False))
    op=request['operationId'];aid=asset_id(op);publishing=False
    try:
        consume(op,request['digest'])
        need(len(COMPLETE)<MAX_COMPLETE)
        selector={k:request[k] for k in KEYS}
        with tempfile.TemporaryDirectory(prefix='.cut-frame-copy-',dir=media.parent) as tmp:
            stage=Path(tmp)
            normalized,existing,whose,profile,binding=snapshot(selector,projects,media,validate,save_lock)
            need(binding==request['digest'] and len(normalized['assets'])<MAX_ASSETS)
            roots=root_ok(projects),root_ok(media)
            data=compose_captured(normalized,request['frame'],whose,profile)
            width,height=normalized['width'],normalized['height']
            digest=png_profile(data,width,height,profile)
            label=f'Frame-{request["frame"]:06d}.png'
            asset={'id':aid,'name':label,'type':'image','duration':5.0,'width':width,'height':height,
                   'hasAudio':False,'url':'/media/'+aid}
            image,metadata=stage/(aid+'.png'),stage/(aid+'.json')
            with image.open('xb') as f:f.write(data)
            write_json(metadata,{**asset,'filename':image.name})
            need(read_exact(image,MAX_PNG)==data and
                 canonical(decode(read_exact(metadata,MAX_META)))==canonical({**asset,'filename':image.name}))
            need(aid not in existing and op!=normalized['id'])
            existing[aid]=(asset,image)
            copy=decode(canonical(normalized))
            copy['id']=op;copy['name']='Frame capture '+op[:8];copy['assets'].append(asset)
            checked=validate(copy,isolated_assets=existing)
            need(canonical(checked)==canonical(copy))
            new_project=stage/(op+'.cutstudio.json')
            write_json(new_project,checked)
            project_bytes=read_exact(new_project,MAX_PROJECT);media_bytes=read_exact(metadata,MAX_META)
            need(canonical(decode(project_bytes))==canonical(copy))
            # Bind the exact saved bytes and root/asset identities under the
            # save lock immediately before publication.
            with save_lock:
                need((root_ok(projects),root_ok(media))==roots and
                     canonical(decode(read_exact(projects/(normalized['id']+'.cutstudio.json'),MAX_PROJECT)))==canonical(normalized))
                # snapshot internally checks source bytes and metadata, but an
                # intervening save can still preserve canonical bytes. Rebind
                # the exact file digest and active records using the same helper
                # in the locked interval (non-reentrant lock adapter).
                from contextlib import nullcontext
                _,_,_,_,locked=snapshot(selector,projects,media,validate,nullcontext())
                need(locked==binding)
                publishing=True
                publish(((image,media/image.name),(metadata,media/metadata.name),(new_project,projects/new_project.name)))
            result={'project':checked,'asset':asset,'frame':request['frame'],'pngSha256':digest,
                    'sourceProject':normalized['id'],'copyOnly':True,'operationId':op}
        COMPLETE[op]=(hashlib.sha256(project_bytes).hexdigest(),hashlib.sha256(media_bytes).hexdigest(),
                      digest,request['frame'],normalized['id'])
        return result
    except Exception:
        # Once exclusive publication starts, even a cleanup exception is
        # classed as uncertain rather than claiming a clean failed operation.
        if publishing:raise PublicationUncertain(UNCERTAIN) from None
        raise
    finally:GATE.release()


def recover(request,projects,media):
    """Read exact successful process-local evidence only; no writes or render."""
    need(type(request)is dict and set(request)=={'operationId','approve'} and request['approve'] is True and
         type(request['operationId'])is str and OP.fullmatch(request['operationId']))
    need(GATE.acquire(blocking=False))
    try:
        op=request['operationId'];aid=asset_id(op);expected=COMPLETE.get(op)
        need(expected is not None);root_ok(projects);root_ok(media)
        p=read_exact(projects/(op+'.cutstudio.json'),MAX_PROJECT)
        m=read_exact(media/(aid+'.json'),MAX_META)
        image=read_exact(media/(aid+'.png'),MAX_PNG)
        need(tuple(hashlib.sha256(x).hexdigest() for x in (p,m,image))==expected[:3])
        graph=decode(p);record=decode(m);asset={k:v for k,v in record.items() if k!='filename'}
        need(graph['id']==op and record['id']==aid and asset in graph['assets'])
        return {'project':graph,'asset':asset,'frame':expected[3],'pngSha256':expected[2],
                'sourceProject':expected[4],'copyOnly':True,'operationId':op}
    finally:GATE.release()
