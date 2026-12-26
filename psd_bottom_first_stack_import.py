"""Explicit canonical bottom-first raster stack -> registered PNG sources.

Separate ingress: does not reinterpret legacy/top-first PSD or change a timeline.
"""
import hashlib,io,json,os,re,stat,struct,uuid,zlib
from contextlib import ExitStack

import psd_bottom_first_stack as stack
import psd_bottom_first_stack_opacity as opacity
import psd_icc
from psd_layers import chunk
from psd_normal_matte import decode_bytes
import psd_smart_exact as smart

PROFILE='bottom-first-raster-stack-import-v1'
HEADER='X-PSD-Stack-Import-Profile'
DIGEST='X-PSD-Stack-Import-Digest'
ERROR='Unsupported exact bottom-first raster stack.'
require=smart.require

def inspect(body,capacity):
    require(type(capacity)is int and 2<=capacity<=8)
    w,h,layers=opacity.read(body)
    require(len(layers)<=capacity and opacity.write(w,h,layers)==body)
    ops=[o for _,_,o in layers]
    report={'profile':PROFILE,'width':w,'height':h,'layerCount':len(layers),'wireOrder':'bottom-to-top',
            'sourceProfile':stack.PROFILE if all(o==255 for o in ops) else opacity.PROFILE,
            'names':[n for n,_,_ in layers],'opacityBytes':ops,'normalBlend':True,'binaryAlphaOnly':True}
    return report,layers

def identity(s):
    return (s.st_dev,s.st_ino,s.st_uid,s.st_mode)

def stable(s):
    return identity(s)+(s.st_nlink,s.st_size,s.st_mtime_ns,s.st_ctime_ns)

def png_bytes(w,h,raw):
    # Exact application-shaped PNG entirely in memory. No stage pathname,
    # external decoder, registry writer or recursive cleanup.
    out=io.BytesIO();out.write(b'\x89PNG\r\n\x1a\n')
    chunk(out,b'IHDR',struct.pack('>IIBBBBB',w,h,8,6,0,0,0))
    chunk(out,b'iCCP',psd_icc.png_profile_payload(psd_icc.srgb()))
    chunk(out,b'IDAT',zlib.compress(b''.join(b'\0'+raw[4*y*w:4*(y+1)*w] for y in range(h))))
    chunk(out,b'IEND',b'');encoded=out.getvalue()
    require(0<len(encoded)<=smart.PNG_CAP and decode_bytes(encoded,w,h)==raw)
    return encoded

def prepared(w,h,layers):
    rows=[];files={};encoded_size=0
    for i,(name,raw,opacity_byte) in enumerate(layers):
        ident=uuid.uuid4().hex;filename=ident+'.png';encoded=png_bytes(w,h,raw)
        encoded_size+=len(encoded);require(encoded_size<=stack.MAX_ENCODED_BYTES)
        asset={'id':ident,'name':f'PSD layer {i+1:02d}.png','type':'image','duration':5.0,
               'width':w,'height':h,'hasAudio':False,'url':'/media/'+ident}
        meta=json.dumps({**asset,'filename':filename},ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False).encode()
        require(filename not in files and ident+'.json' not in files and 0<len(meta)<=65536)
        files[filename]=encoded;files[ident+'.json']=meta
        rows.append({'originalLayerIndex':i,'name':name,'opacityByte':opacity_byte,'asset':asset,
                     'visible':True,'sourceSha256':hashlib.sha256(encoded).hexdigest()})
    return rows,files

def verify_leaf(directory,name,fd,raw):
    before=os.fstat(fd);require(stat.S_ISREG(before.st_mode) and before.st_uid==os.geteuid() and stat.S_IMODE(before.st_mode)==0o600
                              and before.st_nlink==1 and before.st_size==len(raw))
    require(stable(before)==stable(os.stat(name,dir_fd=directory,follow_symlinks=False)))
    os.lseek(fd,0,os.SEEK_SET);data=bytearray()
    while len(data)<=len(raw):
        c=os.read(fd,min(65536,len(raw)+1-len(data)))
        if not c:break
        data.extend(c)
    require(bytes(data)==raw and stable(before)==stable(os.fstat(fd))==stable(os.stat(name,dir_fd=directory,follow_symlinks=False)))
    return stable(before)

def publish(media,files,progress):
    # Every output byte was generated and checked before any live write.
    # Held exact directory and exclusive regular leaf FDs, never reopen a
    # pathname for writes. PNGs are complete before any JSON registration.
    # No deletion or rollback; failures after creation are uncertain.
    flags=os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW|os.O_CLOEXEC
    owner=media.lstat();require(stat.S_ISDIR(owner.st_mode) and owner.st_uid==os.geteuid() and not owner.st_mode&0o022 and media.resolve()==media)
    with ExitStack() as held:
        directory=os.open(media,flags);held.callback(os.close,directory)
        def current():
            require(identity(owner)==identity(os.fstat(directory))==identity(media.lstat()))
        current()
        require(type(files)is dict and 4<=len(files)<=16 and len(files)%2==0)
        for name,raw in files.items():
            require(re.fullmatch('[0-9a-f]{32}\\.(?:png|json)',name) is not None and type(raw)is bytes and 0<len(raw)<=smart.PNG_CAP)
            require((name[:-4]+'.json' if name.endswith('.png') else name[:-5]+'.png') in files)
            require(not name.endswith('.json') or len(raw)<=65536)
            try:os.stat(name,dir_fd=directory,follow_symlinks=False)
            except FileNotFoundError:pass
            else:raise ValueError(ERROR)
        opened={}
        for name in sorted(files,key=lambda n:(n.endswith('.json'),n)):
            current();raw=files[name]
            if name.endswith('.json'):
                for n,(old_fd,old) in opened.items():require(verify_leaf(directory,n,old_fd,files[n])==old)
            fd=os.open(name,os.O_RDWR|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW|os.O_NONBLOCK|os.O_CLOEXEC,0o600,dir_fd=directory)
            progress[0]=True;held.callback(os.close,fd)
            before=os.fstat(fd);require(stat.S_ISREG(before.st_mode) and before.st_uid==os.geteuid() and stat.S_IMODE(before.st_mode)==0o600 and before.st_nlink==1 and before.st_size==0)
            require(stable(before)==stable(os.stat(name,dir_fd=directory,follow_symlinks=False)))
            current()
            if name.endswith('.json'):
                # No valid metadata bytes yet. Recheck held PNG leaves and
                # directory again after the exclusive JSON creation.
                current()
                for n,(old_fd,old) in opened.items():require(verify_leaf(directory,n,old_fd,files[n])==old)
            view=memoryview(raw)
            while view:
                wrote=os.write(fd,view);require(wrote>0);view=view[wrote:]
            os.fsync(fd);mark=verify_leaf(directory,name,fd,raw)
            require(mark[:4]==identity(before));opened[name]=(fd,mark)
            current()
            # Before any metadata publication verify that every completed
            # PNG still names its exact held inode and verified bytes.
            if name.endswith('.png') and all(n in opened for n in files if n.endswith('.png')):
                for n,(old_fd,old) in opened.items():require(verify_leaf(directory,n,old_fd,files[n])==old)
        for name,(fd,mark) in opened.items():require(verify_leaf(directory,name,fd,files[name])==mark)
        current()

def dispatch_import(handler,media):
    if not smart.GATE.acquire(blocking=False):return handler.payload(429,{'error':ERROR})
    progress=[False]
    try:
        try:
            require(handler.headers.get(HEADER)==PROFILE and not handler.headers.get('Range'))
            cap=handler.headers.get('X-PSD-Max-Layers');require(type(cap)is str and re.fullmatch('[2-8]',cap) is not None)
            consent=handler.headers.get('X-PSD-Confirm-Loss');supplied=handler.headers.get(DIGEST)
            require((consent,supplied)==(None,None) or consent=='1' and type(supplied)is str and re.fullmatch('[0-9a-f]{64}',supplied) is not None)
            body=handler.data(smart.LIMIT);report,layers=inspect(body,int(cap))
            digest=hashlib.sha256(body).hexdigest()
            if not consent:return handler.payload(409,{'digest':digest,'report':report})
            require(supplied==digest)
            rows,files=prepared(report['width'],report['height'],layers)
            publish(media,files,progress)
            return handler.payload(201,{'mode':PROFILE,'report':report,'digest':digest,'layers':rows})
        except (ValueError,OSError,TypeError,KeyError,RecursionError,ArithmeticError):
            if progress[0]:
                return handler.payload(500,{'error':'Stack asset publication uncertain; inspect media before retrying.','publicationUncertain':True})
            return handler.payload(422,{'error':ERROR,'publicationUncertain':False})
    finally:smart.GATE.release()
